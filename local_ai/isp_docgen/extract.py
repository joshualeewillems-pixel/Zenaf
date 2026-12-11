"""In-process PDF text extraction for the docgen capture path.

Ported from the local sealed intake's extraction behaviour
(~/workspace/isp-intake/intake.py): extract the document's text
locally and deterministically; a PDF that yields no text (e.g. a
scanned image with no text layer) is refused cleanly and nothing is
stored. The intake's primary path shells out to poppler's pdftotext;
the hosted app image (python:3.12-slim) carries no poppler, so here
the intake's designated fallback — pypdf, a declared dependency —
is the path. That is also the stronger fit for this boundary:
extraction runs entirely inside the app process, on the uploaded
bytes in memory. No subprocess, no temp files, no network, no
external OCR or document-processing service ever sees the material.

The extracted text is handed to the SAME capture path as pasted
text (service.add_input -> wash_capture_document). The PDF bytes themselves
are never stored by the application: it stores only the washed
text and its token map, and writes nothing of an original to any
durable location. (How the web framework's multipart processing
handles the upload during its request is stated precisely in the
qualified claim in api/routes/isp_docgen_routes.py.)
"""
from __future__ import annotations

import io


class PdfExtractionError(Exception):
    """The PDF could not be turned into text. The message is plain
    and founder-facing; raising it means nothing was stored."""


def extract_pdf_text(data: bytes) -> tuple[str, int]:
    """Extract a PDF's text in-process. Returns (text, page_count).

    Raises PdfExtractionError — with a plain explanation — when the
    file cannot be read as a PDF or yields no extractable text.
    """
    if not data:
        raise PdfExtractionError(
            "The uploaded PDF is empty — nothing was stored.")
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # fail closed, like the intake
        raise PdfExtractionError(
            "PDF extraction is not available in this environment — "
            "nothing was stored. Paste the document text instead."
        ) from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(page.extract_text() or "") for page in reader.pages]
    except Exception as exc:  # noqa: BLE001 — one clean refusal for
        # every unreadable shape (corrupt, truncated, encrypted
        # without a usable password, not a PDF at all).
        raise PdfExtractionError(
            "This file could not be read as a PDF (it may be corrupt "
            "or password-protected) — nothing was stored."
        ) from exc
    # Pages joined with newlines; form feeds (some extractors emit
    # them as page separators) normalized away — the intake's shape.
    text = "\n".join(pages).replace("\f", "\n")
    if not text.strip():
        raise PdfExtractionError(
            "This PDF has no extractable text — it appears to be a "
            "scanned image with no text layer. Nothing was stored. "
            "Upload a text-based PDF, or paste the document text "
            "instead.")
    return text, len(pages)
