"""Delivered-document letterhead (founder direction 2026-12-11
20:52 PT: "Please make sure the header and logo are also on it",
with the original document as evidence).

Pins, on SYNTHETIC material only:

- The canonical export opens with its letterhead: the Conserved
  line, the Date written line (indented, as in the original), the
  Cali Project logo, then the Program line and the #678 format
  unchanged — for TDS and for ILS, in markdown and in HTML.
- The logo actually travels with the delivered files: the data URI
  in each form decodes to the bundled asset's exact bytes, and
  those bytes decode as the logo image. The HTML form carries it
  as a right-aligned <img> above the Program line.
- Conserved and Date written are header facts with the same
  treatment as every other header field: editable through
  edit_header, applicable through an accepted discussion proposal,
  named in the discussion instructions, counted in header
  completeness and in the to-establish list, preserved through
  generation, and part of the substantive fingerprint.
- The logo is none of that: program branding, rendered from the
  bundled asset at export time. It is stored nowhere, enters no
  fingerprint, and exporting never disturbs review standing.
"""
from __future__ import annotations

import base64
import copy
import io
import json
import re

import pytest

from local_ai.isp_docgen import populate
from local_ai.isp_docgen.dispatch import DispatchTarget
from local_ai.isp_docgen.service import (
    DISCUSSION_INSTRUCTIONS, DocGenError, DocGenService)
from local_ai.isp_docgen.store import DocGenStore


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet (the
    test_isp_docgen_canonical.py pattern), for environments where
    the real package is not installed."""
    import hashlib
    import sys
    import types

    class InvalidToken(Exception):
        pass

    class _FakeFernet:
        def __init__(self, key):
            raw = base64.urlsafe_b64decode(key)
            if len(raw) != 32:
                raise ValueError("Fernet key must be 32 url-safe base64 bytes")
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

OBSERVATIONS = """Session notes, October 2026. Daniel Reyes tapped his travel card unprompted on the bus to the library in two sessions. He carried his own list at the market and led the way to the bus stop.
"""

GOAL_REPLY = """[GOAL] Ride the bus to the library with verbal prompts only.
[BASELINE] Tapped his travel card unprompted on the bus to the library in two sessions and carried his own list at the market.
[INDICATOR] Taps the travel card without prompting on most rides.
[INDICATOR] Leads the way to the bus stop."""


class StubModel:
    def __init__(self, goal_reply: str = GOAL_REPLY):
        self.goal_reply = goal_reply

    def generate(self, prompt: str) -> str:
        if "elements of this goal" in prompt:
            return self.goal_reply
        return "INSUFFICIENT"


def local_resolver(user_id: str) -> DispatchTarget:
    return DispatchTarget(provider="ollama", model="qwen-test",
                          tier="local")


def _service(tmp_path, model):
    store = DocGenStore(tmp_path / "docgen.db")
    return DocGenService(
        store=store, model_factory=lambda uid: model.generate,
        target_resolver=local_resolver)


HEADER = {
    "conserved": "No", "date_written": "11/26",
    "uci": "1234567", "name": "Daniel Reyes", "dob": "03/04/1995",
    "age": "31", "email": "family@example.org",
    "phone": "831-555-0100", "parents": "Ana and Tomas Reyes",
    "address": "12 Ocean Ave, Santa Cruz, CA 95062",
    "service_coordinator": "Sam Ortiz",
    "service_coordinator_email": "sam@sarc.example",
}


def _build_document(service, project, svc):
    service.scaffold_draft(USER, project["id"], svc, canonical=True)
    service.edit_header(USER, project["id"], svc, HEADER)
    service.add_goal(USER, project["id"], svc,
                     "Community Navigation & Exploration Goals",
                     "Independent Travel")
    service.edit_element(USER, project["id"], svc, 1, "goal",
                         text="Ride the bus to the library weekly.")
    service.edit_element(
        USER, project["id"], svc, 1, "baseline",
        text="Currently taps his travel card unprompted on most rides.")
    service.edit_element(USER, project["id"], svc, 1, "indicators",
                         lines=["Taps the travel card without prompting."])


def _nonblank(md: str) -> list:
    return [ln for ln in md.splitlines() if ln.strip()]


def _logo_bytes_from_md(md: str) -> bytes:
    match = re.search(r"!\[The Cali Project\]\(data:image/jpeg;base64,"
                      r"([A-Za-z0-9+/=]+)\)", md)
    assert match, "the markdown export carries the logo as a data URI"
    return base64.b64decode(match.group(1))


def _logo_bytes_from_html(html_text: str) -> bytes:
    match = re.search(r'<img src="data:image/jpeg;base64,'
                      r'([A-Za-z0-9+/=]+)"', html_text)
    assert match, "the HTML export carries the logo as a data URI"
    return base64.b64decode(match.group(1))


# -- the letterhead in the delivered document ----------------------------------

@pytest.mark.parametrize("svc", ["TDS", "ILS"])
def test_export_opens_with_the_letterhead(tmp_path, svc):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, f"Synthetic — {svc}", [svc])
    _build_document(service, project, svc)
    _name, content, _mt = service.export_document(
        USER, project["id"], svc, "canonical-md")
    assert _nonblank(content) == [
        "Conserved No",
        "  Date written 11/26",
        populate.cali_project_logo_line(),
        f"Program {svc}",
        "UCI # 1234567",
        "Name Daniel Reyes  D.O.B 03/04/1995  Age 31",
        "Email family@example.org",
        "Phone 831-555-0100",
        "Mother and Father Ana and Tomas Reyes",
        "Address: 12 Ocean Ave, Santa Cruz, CA 95062",
        "Service Coordinator Sam Ortiz",
        "Email: sam@sarc.example",
        f"{svc} Goals",
        "## Community Navigation & Exploration Goals",
        "### Goal 1: Independent Travel",
        "Goal: Ride the bus to the library weekly.",
        "Baseline: Currently taps his travel card unprompted on "
        "most rides.",
        "Progress Indicators:",
        "Taps the travel card without prompting.",
    ]


@pytest.mark.parametrize("svc", ["TDS", "ILS"])
def test_html_export_carries_the_logo_above_the_program_line(
        tmp_path, svc):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, f"Synthetic — {svc} html",
                                     [svc])
    _build_document(service, project, svc)
    _name, html_text, _mt = service.export_document(
        USER, project["id"], svc, "canonical-html")
    # The letterhead lines lead, in order...
    assert "<p>Conserved No</p>" in html_text
    assert "<p>Date written 11/26</p>" in html_text
    assert html_text.index("Conserved No") < html_text.index("<img")
    # ...the logo renders as a right-aligned image...
    img = re.search(r'<p style="text-align: right;"><img [^>]+></p>',
                    html_text)
    assert img, "the logo is a right-aligned <img> in the HTML export"
    assert 'alt="The Cali Project"' in img.group(0)
    # ...above the Program line.
    assert html_text.index("<img") < html_text.index(f"Program {svc}")


def test_letterhead_lines_absent_when_unvalued_logo_remains(tmp_path):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — sparse", ["TDS"])
    service.scaffold_draft(USER, project["id"], "TDS", canonical=True)
    service.edit_header(USER, project["id"], "TDS",
                        {"name": "Daniel Reyes"})
    _name, content, _mt = service.export_document(
        USER, project["id"], "TDS", "canonical-md")
    assert _nonblank(content) == [
        populate.cali_project_logo_line(),
        "Program TDS", "Name Daniel Reyes", "TDS Goals"]
    assert "Conserved" not in content
    assert "Date written" not in content


def test_letterhead_lines_render_independently(tmp_path):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — partial", ["TDS"])
    service.scaffold_draft(USER, project["id"], "TDS", canonical=True)
    service.edit_header(USER, project["id"], "TDS",
                        {"date_written": "11/26"})
    _name, content, _mt = service.export_document(
        USER, project["id"], "TDS", "canonical-md")
    lines = _nonblank(content)
    assert lines[0] == "  Date written 11/26"
    assert lines[1] == populate.cali_project_logo_line()
    assert "Conserved" not in content


# -- the logo actually travels with the file ------------------------------------

def test_logo_data_uri_is_the_bundled_asset_and_decodes(tmp_path):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — logo", ["TDS"])
    _build_document(service, project, "TDS")
    _n, md, _m = service.export_document(
        USER, project["id"], "TDS", "canonical-md")
    _n2, html_text, _m2 = service.export_document(
        USER, project["id"], "TDS", "canonical-html")
    asset = populate.CALI_PROJECT_LOGO_PATH.read_bytes()
    # The resource each delivered form carries is the bundled asset
    # itself, byte for byte...
    assert _logo_bytes_from_md(md) == asset
    assert _logo_bytes_from_html(html_text) == asset
    # ...and those bytes decode as the logo image (the resource a
    # renderer receives is intact, not a reference or a placeholder).
    from PIL import Image
    with Image.open(io.BytesIO(asset)) as img:
        assert img.format == "JPEG"
        assert img.size == (320, 320)
        img.load()


def test_md_to_html_never_loads_an_external_image():
    # An image line pointing at a URL — the shape washed draft text
    # could contain — stays literal text: the converter introduces
    # no fetching into any export form.
    html_text = populate.md_to_html(
        "![chart](https://example.invalid/chart.png)\n\nProgram TDS",
        "t")
    assert "<img" not in html_text
    assert "example.invalid" in html_text


# -- Conserved / Date written as header facts -----------------------------------

def test_new_fields_editable_and_unknown_fields_still_refused(tmp_path):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — fields", ["TDS"])
    service.scaffold_draft(USER, project["id"], "TDS", canonical=True)
    view = service.edit_header(USER, project["id"], "TDS",
                               {"conserved": "Yes",
                                "date_written": "12/01"})
    fields = view["sections"][0]["header_fields"]
    assert fields["conserved"] == "Yes"
    assert fields["date_written"] == "12/01"
    with pytest.raises(DocGenError):
        service.edit_header(USER, project["id"], "TDS",
                            {"not_a_field": "x"})


def test_new_fields_named_in_to_establish_and_counted(tmp_path):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — gaps", ["TDS"])
    view = service.scaffold_draft(USER, project["id"], "TDS",
                                  canonical=True)
    header = view["sections"][0]
    assert "Header field: Conserved" in header["to_establish"]
    assert "Header field: Date written" in header["to_establish"]
    # Every OTHER field filled is not a complete header any more:
    # the two letterhead facts count like all the rest.
    rest = {k: "x" for k in populate.HEADER_FIELD_KEYS
            if k not in ("conserved", "date_written")}
    view = service.edit_header(USER, project["id"], "TDS", rest)
    assert view["sections"][0]["status"] == "preliminary-only"
    view = service.edit_header(USER, project["id"], "TDS",
                               {"conserved": "No",
                                "date_written": "11/26"})
    assert view["sections"][0]["status"] == "complete"
    assert view["sections"][0]["to_establish"] == []


def test_discussion_may_propose_the_new_fields(tmp_path):
    # The instructions name the fields as proposable...
    assert "conserved|date_written|" in DISCUSSION_INSTRUCTIONS
    # ...and an accepted proposal lands, through the same path as
    # every header value.
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — proposal",
                                     ["TDS"])
    service.scaffold_draft(USER, project["id"], "TDS", canonical=True)
    view = service.apply_proposal(USER, project["id"], "TDS", {
        "service": "TDS", "target": "header", "field": "conserved",
        "value": "No"})
    assert view["sections"][0]["header_fields"]["conserved"] == "No"
    view = service.apply_proposal(USER, project["id"], "TDS", {
        "service": "TDS", "target": "header", "field": "date_written",
        "value": "11/26"})
    assert view["sections"][0]["header_fields"]["date_written"] \
        == "11/26"


def test_letterhead_survives_generation(tmp_path):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — regen", ["TDS"])
    service.add_input(USER, project["id"],
                      filename="october-notes.txt",
                      input_type="observations",
                      period="October 2026", source="session notes",
                      text=OBSERVATIONS)
    service.scaffold_draft(USER, project["id"], "TDS", canonical=True)
    service.edit_header(USER, project["id"], "TDS",
                        {"conserved": "No", "date_written": "11/26"})
    draft = service.store.get_draft(project["id"], "TDS")
    block = populate.new_goal_block("Community Access", "")
    block["selection"] = populate.goal_block_selection(block, {}, [])
    populate.refresh_canonical_block(block)
    service.store.save_draft(
        project["id"], "TDS",
        sections=draft["sections"] + [block],
        questions=draft["questions"], origin=draft["origin"],
        restrictions_json=draft.get("restrictions_json") or "",
        resolution_json="")
    service.generate(USER, project["id"], "TDS")
    _name, content, _mt = service.export_document(
        USER, project["id"], "TDS", "canonical-md")
    lines = _nonblank(content)
    assert lines[0] == "Conserved No"
    assert lines[1] == "  Date written 11/26"
    assert lines[2] == populate.cali_project_logo_line()


# -- the logo is branding, never content -----------------------------------------

def test_new_fields_are_substantive_logo_is_not():
    def doc(conserved):
        header = populate.new_header_block()
        header["header_fields"]["conserved"] = conserved
        header["header_fields"]["date_written"] = "11/26"
        return [header]
    # The fields are content: a different Conserved value is a
    # different document for review standing, like any header fact.
    assert (populate.substantive_fingerprint(doc("No"))
            != populate.substantive_fingerprint(doc("Yes")))
    # The logo is in no serialization the fingerprint covers.
    serialized = json.dumps(populate.substantive_document(doc("No")))
    assert "data:image" not in serialized
    assert "CALI" not in serialized


def test_rendering_is_pure_and_export_keeps_review_standing(tmp_path):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — standing",
                                     ["TDS"])
    _build_document(service, project, "TDS")
    stored = service.store.get_draft(project["id"], "TDS")
    before = copy.deepcopy(stored["sections"])
    # Rendering (both forms) does not mutate the stored document:
    # the letterhead exists only in the delivered artifact.
    service.export_document(USER, project["id"], "TDS", "canonical-md")
    service.export_document(USER, project["id"], "TDS",
                            "canonical-html")
    assert service.store.get_draft(
        project["id"], "TDS")["sections"] == before
    # And an attested document stays attested across exports: the
    # branding on the delivered copy is not a content change.
    service.mark_reviewed(USER, project["id"], "TDS")
    service.export_document(USER, project["id"], "TDS", "canonical-md")
    service.export_document(USER, project["id"], "TDS",
                            "canonical-html")
    summary = service.list_projects(USER)[0]["drafts"]["TDS"]
    assert summary["review_current"] is True
