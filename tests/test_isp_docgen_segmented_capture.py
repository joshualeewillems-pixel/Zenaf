"""Segmented capture for the ISP Document Generator (founder
direction 2026-12-11).

The whole-document wash remains the primary capture path. When it
refuses, capture retries per segment: washed segments are stored,
refused segments become content-free gap markers (ordinal, character
count, reason codes — never text, never a hash). Fail-closed is
preserved at segment granularity: every stored segment passed the
unchanged capability gate on its own, and a document whose segments
all refuse is refused whole, exactly as before.

ALL material here is SYNTHETIC (invented people, invented details).
The ambiguous segments use the name-variant shape the production
washer refuses with remediation_overlap_ambiguity (established
against identity_wash_v6 while building this suite): a labelled full
name, a title + surname mention, and the reversed "Surname, First"
form in one patch.
"""
from __future__ import annotations

import pytest

from local_ai.isp_docgen.service import DocGenService
from local_ai.isp_docgen.store import DocGenStore
from local_ai.isp_docgen.washing_glue import (
    split_segments,
    wash_capture,
    wash_capture_document,
)


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet — the
    test_isp_docgen.py pattern, for environments where the real
    package (a production dependency) is not installed."""
    import base64
    import hashlib
    import sys
    import types

    class InvalidToken(Exception):
        pass

    class _FakeFernet:
        def __init__(self, key):
            raw = base64.urlsafe_b64decode(key)
            if len(raw) != 32:
                raise ValueError(
                    "Fernet key must be 32 url-safe base64 bytes")
            self._raw = raw

        @classmethod
        def generate_key(cls):
            return base64.urlsafe_b64encode(
                hashlib.sha256(b"docgen-test-fernet-key").digest())

        def _stream(self, n):
            out, counter = b"", 0
            while len(out) < n:
                out += hashlib.sha256(
                    self._raw + counter.to_bytes(4, "big")).digest()
                counter += 1
            return out

        def encrypt(self, data):
            stream = self._stream(len(data))
            body = bytes(b ^ s for b, s in zip(data, stream))
            return (b"FAKEFERNET1"
                    + hashlib.sha256(self._raw).digest()[:8] + body)

        def decrypt(self, token):
            head = b"FAKEFERNET1"
            fingerprint = hashlib.sha256(self._raw).digest()[:8]
            if not token.startswith(head) or \
                    token[len(head):len(head) + 8] != fingerprint:
                raise InvalidToken("bad token")
            body = token[len(head) + 8:]
            stream = self._stream(len(body))
            return bytes(b ^ s for b, s in zip(body, stream))

    pkg = types.ModuleType("cryptography")
    pkg.__path__ = []
    sub = types.ModuleType("cryptography.fernet")
    sub.Fernet = _FakeFernet
    sub.InvalidToken = InvalidToken
    monkeypatch.setitem(sys.modules, "cryptography", pkg)
    monkeypatch.setitem(sys.modules, "cryptography.fernet", sub)


@pytest.fixture(autouse=True)
def _docgen_settings_key(monkeypatch):
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _install_fake_fernet(monkeypatch)
        from cryptography.fernet import Fernet
    monkeypatch.setenv("ZENAF_SETTINGS_ENCRYPTION_KEY",
                       Fernet.generate_key().decode())
    from local_ai.vision_execution import storage as _ve_storage
    monkeypatch.setattr(_ve_storage, "_settings_key_cache", None)


USER = "user-a"

SEG_CLEAN_1 = (
    "Previous Individual Service Plan for Jacob Rovegno, prepared for "
    "the annual review. Jacob Rovegno receives services through the "
    "regional center, consumer number 7654321.")
SEG_AMBIGUOUS = (
    "Name: Jacob Rovegno\n"
    "Jacob Rovegno lives with his mother. Mr. Rovegno attends a day "
    "program. Rovegno, Jacob was assessed on March 3, 2025.")
SEG_CLEAN_2 = (
    "Jacob Rovegno's date of birth is March 22, 1995. He can be "
    "reached through his mother at 831-555-0147. Jacob Rovegno "
    "currently attends a community day program five days per week.")
SEG_AMBIGUOUS_2 = (
    "Name: Tomas Rovegno\n"
    "Tomas Rovegno lives with his mother. Mr. Rovegno attends a day "
    "program. Rovegno, Tomas was assessed on March 3, 2025.")

DOCUMENT = SEG_CLEAN_1 + "\n\n" + SEG_AMBIGUOUS + "\n\n" + SEG_CLEAN_2

# Strings that occur ONLY in the ambiguous segment.
GAP_ONLY_STRINGS = (
    "Rovegno, Jacob",
    "March 3, 2025",
    "Mr. Rovegno",
    "lives with his mother",
)


@pytest.fixture()
def service(tmp_path):
    store = DocGenStore(tmp_path / "docgen.db")
    return DocGenService(
        store=store, model_factory=lambda uid: (lambda prompt: "INSUFFICIENT"))


@pytest.fixture()
def project(service):
    return service.create_project(USER, "Jacob R — ILS renewal", ["ILS"])


def _add_document(service, project, text=DOCUMENT):
    return service.add_input(
        USER, project["id"], filename="jacob-prev-isp.txt",
        input_type="prev-isp", period="2025", source="previous plan",
        text=text)


# --- segmentation -------------------------------------------------------------

def test_split_segments_paragraphs_and_line_runs():
    assert split_segments("one paragraph") == ["one paragraph"]
    assert split_segments("a\n\nb") == ["a", "b"]
    assert split_segments("a\n\n\n\nb\n") == ["a", "b"]
    assert split_segments("  \n\n") == []
    long_block = "\n".join(f"line {i} " + "x" * 100 for i in range(40))
    segments = split_segments(long_block)
    assert len(segments) > 1
    assert all(len(s) <= 1500 for s in segments)
    # No content is lost or reordered by the line-run splitting.
    assert "\n".join(segments) == long_block
    # A single line longer than the cap stays whole (lines are atomic).
    giant = "y" * 4000
    assert split_segments(giant) == [giant]


# --- the glue-level document wash ----------------------------------------------

def test_whole_document_refusal_is_the_premise():
    # The unsegmented wash refuses this document outright — the defect
    # segmented capture corrects.
    result = wash_capture(DOCUMENT)
    assert result.status == "refused"
    assert result.refusal_reasons == ("remediation_overlap_ambiguity",)


def test_document_wash_stores_clean_segments_and_marks_the_gap():
    result = wash_capture_document(DOCUMENT)
    assert result.status == "washed"
    assert result.refusal_reasons == ()
    assert result.gaps == ({
        "ordinal": 2,
        "chars": len(SEG_AMBIGUOUS),
        "reasons": ["remediation_overlap_ambiguity"],
    },)
    payload = result.payload
    for identifier in ("Jacob", "Rovegno", "7654321", "831-555-0147",
                       "March 22, 1995", "March 3, 2025"):
        assert identifier not in payload
    assert "[[WASH_REF:person_name:" in payload
    segments = result.trace["capture_segments"]
    assert segments["total"] == 3 and segments["stored"] == 2
    assert segments["gaps"] == [dict(result.gaps[0])]
    # Restoration across the merged map returns the stored segments'
    # own text — and nothing of the refused segment.
    restored = result.token_map.restore(payload).text
    assert "Jacob Rovegno receives services" in restored
    assert "March 22, 1995" in restored
    for gap_text in GAP_ONLY_STRINGS:
        assert gap_text not in restored


def test_document_wash_clean_document_behaves_as_before():
    result = wash_capture_document(SEG_CLEAN_1)
    assert result.status == "washed"
    assert result.gaps == ()
    assert "capture_segments" not in result.trace


def test_document_wash_single_ambiguous_segment_refuses_unchanged():
    result = wash_capture_document(SEG_AMBIGUOUS)
    assert result.status == "refused"
    assert result.refusal_reasons == ("remediation_overlap_ambiguity",)
    assert result.payload is None and result.token_map is None


def test_document_wash_all_segments_refusing_refuses_whole():
    result = wash_capture_document(SEG_AMBIGUOUS + "\n\n" + SEG_AMBIGUOUS_2)
    assert result.status == "refused"
    assert result.refusal_reasons == ("remediation_overlap_ambiguity",)
    assert result.payload is None


# --- the service seam -----------------------------------------------------------

def test_segmented_capture_at_the_service_seam(service, project):
    view = _add_document(service, project)
    assert view["status"] == "washed"
    assert view["capture_gaps"] == [{
        "ordinal": 2,
        "chars": len(SEG_AMBIGUOUS),
        "reasons": ["remediation_overlap_ambiguity"],
    }]
    washed = view["washed_text"]
    for identifier in ("Jacob", "Rovegno", "7654321", "831-555-0147",
                       "March 22, 1995"):
        assert identifier not in washed
    assert "[[WASH_REF:person_name:" in washed
    row = service.store.get_input(project["id"], view["id"])
    assert row["trace"]["capture_segments"]["total"] == 3
    assert row["trace"]["capture_segments"]["stored"] == 2


def test_refused_segment_content_nowhere_in_the_store_bytes(
        service, project, tmp_path):
    _add_document(service, project)
    raw = (tmp_path / "docgen.db").read_bytes()
    # The refused segment was never stored: none of its text — and
    # none of the stored segments' identifier originals either (token
    # maps are encrypted at rest) — appears in the database bytes.
    for text in GAP_ONLY_STRINGS + (
            "Jacob Rovegno", "7654321", "831-555-0147", "March 22, 1995"):
        assert text.encode() not in raw
    # Sanity: the washed payload itself IS stored, tokens and all.
    assert b"[[WASH_REF:person_name:" in raw
    # The gap marker in the stored trace is content-free: ordinal,
    # character count, reason codes only.
    assert b"remediation_overlap_ambiguity" in raw


def test_segmented_input_restores_clean_segments_only(service, project):
    view = _add_document(service, project)
    restored = service.get_input_restored(USER, project["id"], view["id"])
    assert "Jacob Rovegno receives services" in restored["text"]
    assert "March 22, 1995" in restored["text"]
    for gap_text in GAP_ONLY_STRINGS:
        assert gap_text not in restored["text"]
    assert restored["unresolved_tokens"] == []


def test_gap_content_reaches_no_model_facing_context(service, project):
    _add_document(service, project)
    row = service._project(USER, project["id"])
    context = service._discussion_context(row)
    for gap_text in GAP_ONLY_STRINGS:
        assert gap_text not in context
    assert "[[WASH_REF:" in context


def test_every_segment_refusing_still_refuses_whole(service, project):
    view = _add_document(
        service, project, text=SEG_AMBIGUOUS + "\n\n" + SEG_AMBIGUOUS_2)
    assert view["status"] == "refused"
    assert view["washed_text"] is None
    assert view["refusal_reasons"] == ["remediation_overlap_ambiguity"]
    assert view["capture_gaps"] == []


# --- the PDF path (same seam, via extraction) ------------------------------------
#
# Synthetic PDFs are built in-test as minimal hand-constructed files —
# the test_isp_docgen.py pattern. pypdf extraction joins lines with
# single newlines (no blank lines), so a long document segments into
# runs of lines: the ambiguous patch lands inside one run, which
# becomes the gap, and the runs around it are stored.

def _pdf_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _make_pdf(pages_text: list[str]) -> bytes:
    objects: list[bytes] = []
    n_pages = len(pages_text)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n_pages))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(
        f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, text in enumerate(pages_text):
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> "
            f"/Contents {5 + 2 * i} 0 R >>".encode())
        stream_lines = ["BT /F1 12 Tf 72 720 Td 16 TL"]
        for j, line in enumerate(text.split("\n")):
            if j:
                stream_lines.append("T*")
            stream_lines.append(f"({_pdf_escape(line)}) Tj")
        stream_lines.append("ET")
        stream = "\n".join(stream_lines).encode("latin-1")
        objects.append(b"<< /Length " + str(len(stream)).encode()
                       + b" >>\nstream\n" + stream + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    n = len(objects) + 1
    out += f"xref\n0 {n}\n".encode() + b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {n} /Root 1 0 R >>\nstartxref\n"
            f"{xref_pos}\n%%EOF\n").encode()
    return bytes(out)


def test_pdf_capture_segments_at_line_runs(service, project, tmp_path):
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
            "Saturday", "Sunday"] * 2
    before = [
        f"Jacob Rovegno attended the community program on {day} and "
        "practiced his travel training goals with staff support."
        for day in days]
    after = [
        "Jacob Rovegno's date of birth is March 22, 1995. He can be "
        "reached through his mother at 831-555-0147."] + [
        f"Jacob Rovegno worked on his budgeting goals on {day} and "
        "recorded each purchase in his notebook."
        for day in days]
    page = "\n".join(before + SEG_AMBIGUOUS.split("\n") + after)
    view = service.add_input_pdf(
        USER, project["id"], filename="jacob-prev-isp.pdf",
        input_type="prev-isp", period="2025", source="previous plan",
        data=_make_pdf([page]))
    assert view["status"] == "washed"
    assert view["capture"]["format"] == "pdf"
    gaps = view["capture_gaps"]
    assert len(gaps) == 1
    assert gaps[0]["reasons"] == ["remediation_overlap_ambiguity"]
    assert "Jacob Rovegno" not in view["washed_text"]
    raw = (tmp_path / "docgen.db").read_bytes()
    for text in GAP_ONLY_STRINGS:
        assert text.encode() not in raw
