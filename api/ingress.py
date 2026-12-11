"""Ingress bounds for material entering the application.

The protective boundary begins when material enters the system,
including framework-level handling before application processing
(founder determinations 2026-12-10, §II). This module holds the
app-level mechanisms that govern that handling for the three
multipart endpoints (ISP PDF capture, presence ingest,
transcribe), established by the ingress confidentiality
examination of 2026-12-10
(isp-ingress-confidentiality-examination-2026-12-10.md):

1. Bounded in-memory multipart spool. Starlette's MultiPartParser
   spools file parts to disk past ``spool_max_size`` (1 MB, a class
   attribute with no public configuration point). At startup the
   threshold is raised above the application's largest in-memory
   upload cap so an accepted upload never touches disk.
2. Pre-parse request-size enforcement for the PDF capture route:
   Starlette imposes no parse-time cap on file parts, and the
   service cap fires only after a full read — an oversize request
   was spooled and read in full before refusal. The middleware
   below refuses it by Content-Length before the parser runs.
3. A concurrency bound on in-memory uploads, held by the same
   middleware across the whole request — parse included — so
   aggregate memory cannot exhaust the host (refusal at
   saturation, never an unbounded queue).
4. Governed temporary storage for the presence-ingest route,
   whose 200 MB payloads are deliberately staged on disk: a
   dedicated 0700 directory on the ephemeral root filesystem,
   with a startup sweep as crash recovery.

Nothing here is a generalized ingestion subsystem: each mechanism
is scoped to the endpoint whose material lifecycle it governs.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Iterable, Tuple

from starlette.formparsers import MultiPartParser
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from local_ai.isp_docgen.service import MAX_PDF_BYTES

# --- 1. Bounded in-memory multipart spool ---------------------------

# Above the 25 MB application cap with headroom for multipart
# framing, so every upload the application would accept is held in
# memory end-to-end by the framework's parser.
SPOOL_MAX_SIZE = 32 * 1024 * 1024


def apply_multipart_spool_bound() -> int:
    """Raise Starlette's multipart spool threshold to SPOOL_MAX_SIZE.

    The threshold is a framework class attribute, not a public
    configuration point; a future Starlette that removes or renames
    it must fail loudly here (and in tests/test_ingress_guard.py)
    rather than silently unbounding ingress. Returns the value set.
    """
    if not hasattr(MultiPartParser, "spool_max_size"):
        raise RuntimeError(
            "starlette.formparsers.MultiPartParser.spool_max_size is "
            "gone — the ingress spool bound cannot be established. "
            "Pin or adapt deliberately; do not boot unbounded."
        )
    MultiPartParser.spool_max_size = SPOOL_MAX_SIZE
    return SPOOL_MAX_SIZE


# --- 2+3. Pre-parse size enforcement and the concurrency gate --------

# Multipart framing (boundaries, part headers, the small form
# fields beside the file) rides on top of the file bytes; the
# Content-Length bound allows this much framing over the file cap.
MULTIPART_FRAMING_ALLOWANCE = 1 * 1024 * 1024

PDF_CONTENT_LENGTH_LIMIT = MAX_PDF_BYTES + MULTIPART_FRAMING_ALLOWANCE
_PDF_PATH = re.compile(r"^/isp-docgen/projects/[^/]+/inputs/pdf$")
_TRANSCRIBE_PATH = re.compile(r"^/api/transcribe$")

# (path pattern, max Content-Length or None, 413 refusal detail).
# Transcribe's limit is None: no size limit for it is established
# anywhere in the dispatch code or configuration (see
# isp-ingress-correction-report-2026-12-10.md), and no number is
# invented here — it is governed by the spool bound and the
# concurrency gate below.
UPLOAD_PATHS: Tuple[Tuple[re.Pattern, int | None, str], ...] = (
    (
        _PDF_PATH,
        PDF_CONTENT_LENGTH_LIMIT,
        "PDF exceeds the 25 MB cap for one upload; split it into parts.",
    ),
    (_TRANSCRIBE_PATH, None, ""),
)


def _upload_concurrency() -> int:
    try:
        return max(
            1, int(os.environ.get("ZENAF_INGRESS_UPLOAD_CONCURRENCY", "3") or 3)
        )
    except ValueError:
        return 3


class _UploadGate:
    """A synchronous in-flight counter bounding concurrent
    in-memory uploads. Check-and-increment happen with no await
    between them, so within the event loop the bound is exact and
    saturation is a refusal, never a queue."""

    def __init__(self) -> None:
        self.in_use = 0

    def try_acquire(self) -> bool:
        if self.in_use >= _upload_concurrency():
            return False
        self.in_use += 1
        return True

    def release(self) -> None:
        self.in_use = max(0, self.in_use - 1)


_UPLOAD_GATE = _UploadGate()

_SATURATION_DETAIL = (
    "Too many uploads are being processed at once — "
    "wait for one to finish and try again."
)


class UploadSizeLimitMiddleware:
    """Pure-ASGI ingress bound for the in-memory upload routes.

    A POST to a registered path is refused BEFORE the application
    — and therefore the multipart parser — is invoked when its
    declared Content-Length exceeds the path's limit (413), or
    when the upload gate is saturated (503): in neither case is
    anything spooled, parsed, or read. A registered request that
    proceeds holds one gate slot for its whole lifetime, parse
    included, released when the application finishes. Requests
    without a parseable Content-Length (e.g. chunked transfer)
    pass the size check; the service-level caps remain the bound
    for those, and the gate still applies.
    """

    def __init__(
        self,
        app: ASGIApp,
        paths: Iterable[Tuple[re.Pattern, int | None, str]] = UPLOAD_PATHS,
    ) -> None:
        self.app = app
        self.paths = tuple(paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http" or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return
        matched = self._match(scope)
        if matched is None:
            await self.app(scope, receive, send)
            return
        _pattern, limit, detail = matched
        if limit is not None:
            refusal = self._size_refusal(scope, limit, detail)
            if refusal is not None:
                await refusal(scope, receive, send)
                return
        if not _UPLOAD_GATE.try_acquire():
            response = JSONResponse(
                {"detail": _SATURATION_DETAIL}, status_code=503)
            await response(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        finally:
            _UPLOAD_GATE.release()

    def _match(self, scope: Scope):
        path = scope.get("path") or ""
        for entry in self.paths:
            if entry[0].match(path):
                return entry
        return None

    @staticmethod
    def _size_refusal(scope: Scope, limit: int, detail: str):
        raw = None
        for name, value in scope.get("headers") or []:
            if name.lower() == b"content-length":
                raw = value.decode("latin-1").strip()
                break
        if raw is None:
            return None
        try:
            length = int(raw)
        except ValueError:
            return None
        if length > limit:
            return JSONResponse({"detail": detail}, status_code=413)
        return None


# --- 4. Governed temporary storage for presence ingest --------------

INGEST_TEMP_DIR_NAME = "zenaf-ingest-uploads"


def ingest_temp_dir() -> Path:
    """The dedicated directory for presence-ingest staging files.

    Under the system temp root — on the staging host that is the
    ephemeral root filesystem, never the persistent volume, so a
    staged original cannot outlive the machine.
    """
    return Path(tempfile.gettempdir()) / INGEST_TEMP_DIR_NAME


def ensure_ingest_temp_dir() -> Path:
    """Create the ingest temp directory with governed permissions.

    Mode 0700: staged exports are unredacted originals until the
    import's capture-time redaction, so the directory is readable
    only by the app uid. mkdir's mode is umask-masked on creation
    and ignored when the directory exists, so the mode is enforced
    explicitly.
    """
    directory = ingest_temp_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass
    return directory


def sweep_ingest_temp_dir() -> int:
    """Startup recovery: remove every file staged in the directory.

    The ingest route's named temp file is crash-survivable by
    construction (created delete=False, unlinked in a finally): a
    process that dies mid-import leaves it standing. The sweep is
    that file's recovery — at startup no import is in flight, so
    anything present is an orphan. Only the dedicated directory is
    touched. Returns the number of files removed.
    """
    directory = ingest_temp_dir()
    if not directory.is_dir():
        return 0
    removed = 0
    for entry in directory.iterdir():
        try:
            if entry.is_file() or entry.is_symlink():
                entry.unlink()
                removed += 1
        except OSError:
            pass
    return removed
