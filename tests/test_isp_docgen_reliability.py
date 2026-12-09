"""ISP Document Generator — draft reliability: per-section retry,
edited-section preservation, and the draft as an evolving document.

ALL material here is SYNTHETIC (invented people, invented details).
No real client material appears in this build or its tests.

Semantics under test (founder direction 2026-12-09 09:45 PT):
- A failed section is individually retryable: regenerating it leaves
  every other section byte-identical.
- A section the reviewer has EDITED is never silently overwritten by
  any regeneration path: whole-document generate carries edited
  sections over unchanged, and retry on an edited section is refused
  plainly rather than discarding the edit.
- The draft is an evolving document: material or discussion added
  after a draft exists does not reset it; its sections persist until
  individually regenerated or edited.
- Per-section failure isolation is unchanged: one section's failed
  model call leaves the rest of the draft populated and saved.
"""
from __future__ import annotations

import copy
import re

import pytest

from local_ai.isp_docgen.service import DocGenError, DocGenService, NotFoundError
from local_ai.isp_docgen.store import DocGenStore


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet — the
    test_settings_key_persistence.py pattern, copied from
    test_isp_docgen.py (the fixture is file-local there)."""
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
    """Token maps are stored encrypted at rest; pin a test-only key."""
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

PREV_ISP = """## Introduction
Daniel Reyes is a cheerful person who lives with his sister Marta Ellison in Aptos. Daniel enjoys swimming and library visits. His email is daniel.reyes@example.com and his phone is (831) 555-0142.

## Community Navigation & Transportation
Goal: Daniel Reyes will ride the bus to the library with verbal prompts only. Baseline: Daniel currently relies on Marta for all rides and does not tap his travel card.
"""

OBSERVATIONS = """Session notes, October 2026. Daniel Reyes tapped his travel card unprompted on the bus to the library in two sessions. He carried his own list at the market and led the way to the bus stop.
"""

TRANSPORT = "Community Navigation & Transportation"
INTRO = "Introduction"


def _token(prompt: str, cls: str = "person_name") -> str:
    m = re.search(rf"\[\[WASH_REF:{cls}:[0-9a-f]+\]\]", prompt)
    assert m, f"no {cls} token in prompt"
    return m.group(0)


def intro_v1(prompt: str) -> str:
    return (f"[HISTORICAL] {_token(prompt)} is a cheerful person who "
            "lives with his sister in Aptos.")


def intro_v2(prompt: str) -> str:
    return (f"[HISTORICAL] {_token(prompt)} enjoys swimming and "
            "library visits.")


def transport_v1(prompt: str) -> str:
    person = _token(prompt)
    return (
        f"[ESTABLISHED] {person} tapped his travel card unprompted on "
        "the bus to the library in two sessions.\n"
        f"[HISTORICAL] {person} relied on family for all rides and "
        "did not tap his travel card.\n"
        f"[CHANGE] {person} moved from relying on family for all "
        "rides to tapping his travel card unprompted.")


def transport_v2(prompt: str) -> str:
    return (transport_v1(prompt)
            + f"\n[ESTABLISHED] {_token(prompt)} carried his own list "
              "at the market.")


class FlakyModel:
    """Deterministic model stand-in: per-section canned behaviour,
    with a set of section titles whose calls raise (the HTTP 500
    shape) until the test clears them."""

    def __init__(self):
        self.prompts: list[str] = []
        self.fail_titles: set[str] = set()
        self.behaviour = {INTRO: intro_v1, TRANSPORT: transport_v1}

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "document-preparation assistant" in prompt:
            return "Noted — I will work from the material supplied."
        m = re.search(r"Section: (.+)", prompt)
        title = m.group(1).strip() if m else ""
        if title in self.fail_titles:
            raise RuntimeError("HTTP 500 from the model endpoint")
        if title in self.behaviour:
            return self.behaviour[title](prompt)
        return "INSUFFICIENT"


@pytest.fixture()
def model():
    return FlakyModel()


@pytest.fixture()
def service(tmp_path, model):
    store = DocGenStore(tmp_path / "docgen.db")
    return DocGenService(store=store,
                         model_factory=lambda uid: model.generate)


@pytest.fixture()
def project(service):
    proj = service.create_project(USER, "Daniel Reyes — ILS", ["ILS"])
    service.add_input(
        USER, proj["id"], filename="daniel-prev-isp.txt",
        input_type="prev-isp", period="2025", source="previous plan",
        text=PREV_ISP)
    service.add_input(
        USER, proj["id"], filename="october-notes.txt",
        input_type="observations", period="October 2026",
        source="session notes", text=OBSERVATIONS)
    return proj


def _stored_sections(service, project_id):
    draft = service.store.get_draft(project_id, "ILS")
    assert draft is not None
    return draft["sections"]


def _index_of(sections, title):
    return next(i for i, s in enumerate(sections) if s["title"] == title)


# --- failure isolation (unchanged semantics) -----------------------------------

def test_one_failed_section_leaves_the_rest_populated(service, project, model):
    model.fail_titles = {TRANSPORT}
    view = service.generate(USER, project["id"], "ILS")
    sections = view["sections"]
    failed = sections[_index_of(sections, TRANSPORT)]
    assert failed["status"] == "incomplete"
    assert "HTTP 500" in (failed["generation"] or {}).get("error", "")
    intro = sections[_index_of(sections, INTRO)]
    assert intro["status"] == "complete"
    assert view["model_errors"] == 1


# --- per-section retry -----------------------------------------------------------

def test_retry_failed_section_leaves_others_byte_identical(
        service, project, model):
    model.fail_titles = {TRANSPORT}
    service.generate(USER, project["id"], "ILS")
    before = copy.deepcopy(_stored_sections(service, project["id"]))
    idx = _index_of(before, TRANSPORT)

    model.fail_titles = set()
    view = service.regenerate_section(USER, project["id"], "ILS", idx)

    after = _stored_sections(service, project["id"])
    assert len(after) == len(before)
    for i, (old, new) in enumerate(zip(before, after)):
        if i != idx:
            assert new == old, f"section {i} ({old['title']}) changed"
    retried = after[idx]
    assert retried["status"] == "complete"
    assert retried["established"], "retried section carries content"
    assert view["model_errors"] == 0
    # The retry's dispatch is recorded for audit, naming the section.
    resolutions = service.store.list_dispatch_resolutions(project["id"])
    retry_records = [r["record"] for r in resolutions
                     if r["record"].get("retry_section_index") == idx]
    assert len(retry_records) == 1
    assert retry_records[0]["retry_section_title"] == TRANSPORT
    assert retry_records[0]["kind"] == "generation"


def test_retry_without_a_draft_is_a_plain_not_found(service, project):
    with pytest.raises(NotFoundError):
        service.regenerate_section(USER, project["id"], "ILS", 0)


def test_retry_unknown_section_is_a_plain_not_found(service, project):
    service.generate(USER, project["id"], "ILS")
    with pytest.raises(NotFoundError):
        service.regenerate_section(USER, project["id"], "ILS", 999)


# --- edited-section preservation ---------------------------------------------------

def test_edited_section_survives_whole_document_regeneration(
        service, project, model):
    service.generate(USER, project["id"], "ILS")
    intro_idx = _index_of(_stored_sections(service, project["id"]), INTRO)
    service.edit_section(
        USER, project["id"], "ILS", intro_idx,
        "Reviewer's own introduction for Daniel Reyes, written by hand.")
    after_edit = copy.deepcopy(_stored_sections(service, project["id"]))
    edited_before = after_edit[intro_idx]
    assert edited_before["edited_text"] is not None

    # The model would now say something different about BOTH sections.
    model.behaviour = {INTRO: intro_v2, TRANSPORT: transport_v2}
    view = service.generate(USER, project["id"], "ILS")

    after = _stored_sections(service, project["id"])
    # The edited section is carried over byte-identical — edit and all.
    assert after[intro_idx] == edited_before
    assert after[intro_idx]["edited_text"] is not None
    assert view["preserved_edited_sections"] == 1
    # The unedited section really did regenerate to the new content.
    transport = view["sections"][_index_of(view["sections"], TRANSPORT)]
    assert any("carried his own list at the market" in line
               for line in transport["established"])


def test_retry_on_an_edited_section_is_refused_and_changes_nothing(
        service, project, model):
    service.generate(USER, project["id"], "ILS")
    idx = _index_of(_stored_sections(service, project["id"]), TRANSPORT)
    service.edit_section(
        USER, project["id"], "ILS", idx,
        "Reviewer's own wording for this section.")
    before = copy.deepcopy(_stored_sections(service, project["id"]))
    prompts_before = len(model.prompts)
    with pytest.raises(DocGenError):
        service.regenerate_section(USER, project["id"], "ILS", idx)
    assert _stored_sections(service, project["id"]) == before
    assert len(model.prompts) == prompts_before  # no model call was made


# --- the draft as an evolving document ----------------------------------------------

def test_adding_material_and_discussion_does_not_reset_the_draft(
        service, project, model):
    service.generate(USER, project["id"], "ILS")
    draft_before = service.store.get_draft(project["id"], "ILS")
    sections_before = copy.deepcopy(draft_before["sections"])
    questions_before = copy.deepcopy(draft_before["questions"])

    service.add_input(
        USER, project["id"], filename="november-notes.txt",
        input_type="observations", period="November 2026",
        source="session notes",
        text="Session notes, November 2026. Daniel Reyes chose a new "
             "swimming session on Saturdays and asked to keep the "
             "Saturday market trip.")
    service.discuss(USER, project["id"],
                    "What is still missing for the transport section?")

    draft_after = service.store.get_draft(project["id"], "ILS")
    assert draft_after["sections"] == sections_before
    assert draft_after["questions"] == questions_before
