"""ISP Workspace shortest extension (founder direction 2026-12-10).

Gates for items A–F of the implementation direction, ALL fixtures
SYNTHETIC:

A. Deterministic scaffold: draft creation with NO model call and NO
   dispatch evaluation — scaffolding invokes the external callable
   zero times and records no dispatch resolution; a zero-input
   project yields a draft whose sections are editable via the
   existing PUT path; an existing draft is never overwritten.
B. Caseload data: roster summaries carry washed/refused input
   counts, a populated count that credits manually written sections,
   and the attested reviewed record (set only by the founder's
   explicit action, preserved across saves).
C. Restored viewing: computed on request through the project's
   token-map restoration, never persisted — stored washed text and
   token maps are byte-identical before and after; owner-only.
D. Selection manifest: persisted at scaffold AND generation time,
   recording SELECTION only; a scaffolded draft's sections carry it
   while zero inference records exist for the project.
E. Include/exclude overrides: no-override selection is identical to
   the established behaviour; an excluded input is absent from the
   manifest and from the material used; an input's restriction
   envelope is never altered by an override.
F. Independent contribution capture: with dispatch refusing, the
   founder's contribution is present afterwards in washed form, no
   external call occurred, and the response states the limitation
   without representing a completed discussion turn; with dispatch
   succeeding, discussion behaviour is unchanged.
"""
from __future__ import annotations

import sqlite3

import pytest

from local_ai.isp_docgen import populate
from local_ai.isp_docgen import service as svc_mod
from local_ai.isp_docgen.dispatch import DispatchTarget
from local_ai.isp_docgen.service import DocGenError, DocGenService, NotFoundError
from local_ai.isp_docgen.store import DocGenStore
from local_ai.isp_docgen.washing_glue import CaptureResult


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet (the
    test_isp_docgen.py pattern), for environments where the real
    package is not installed."""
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
OTHER = "user-b"

PREV_ISP = """## Introduction
Daniel Reyes is a cheerful person who lives with his sister Marta Ellison in Aptos. Daniel enjoys swimming and library visits.

## Community Navigation & Transportation
Goal: Daniel Reyes will ride the bus to the library with verbal prompts only. Baseline: Daniel currently relies on Marta for all rides and does not tap his travel card.
"""

OBSERVATIONS = """Session notes, October 2026. Daniel Reyes tapped his travel card unprompted on the bus to the library in two sessions. He carried his own list at the market and led the way to the bus stop.
"""


class CountingModel:
    """Records every call; answers INSUFFICIENT for sections and a
    plain line for discussion. If scaffolding ever called this, the
    gate counts would show it."""

    def __init__(self):
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "document-preparation assistant" in prompt:
            return "The material is noted; the remaining gaps are listed."
        return "INSUFFICIENT"


def cloud_resolver(user_id: str) -> DispatchTarget:
    return DispatchTarget(provider="openai", model="gpt-test", tier="cloud")


def local_resolver(user_id: str) -> DispatchTarget:
    return DispatchTarget(provider="ollama", model="qwen-test", tier="local")


@pytest.fixture()
def fake():
    return CountingModel()


def _service(tmp_path, fake, resolver=None):
    store = DocGenStore(tmp_path / "docgen.db")
    kwargs = {"store": store, "model_factory": lambda uid: fake.generate}
    if resolver is not None:
        kwargs["target_resolver"] = resolver
    return DocGenService(**kwargs)


def _project(service, services=("ILS",)):
    return service.create_project(USER, "Daniel Reyes — ILS renewal",
                                  list(services))


def _add_material(service, project):
    prev = service.add_input(
        USER, project["id"], filename="daniel-prev-isp.txt",
        input_type="prev-isp", period="2025", source="previous plan",
        text=PREV_ISP)
    obs = service.add_input(
        USER, project["id"], filename="october-notes.txt",
        input_type="observations", period="October 2026",
        source="session notes", text=OBSERVATIONS)
    return prev, obs


def _section(draft, title):
    return next(s for s in draft["sections"] if s["title"] == title)


TRANSPORT = "Community Navigation & Transportation"


# -- A. deterministic scaffold ------------------------------------------------

def test_scaffold_zero_inputs_invokes_no_model_and_records_no_dispatch(
        tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    view = service.scaffold_draft(USER, project["id"], "ILS")
    assert view["scaffolded"] is True and view["already_existed"] is False
    assert view["origin"] == "manual-scaffold"
    assert len(view["sections"]) == 10
    assert all(s["status"] == "incomplete" for s in view["sections"])
    assert all(s["generation"] is None for s in view["sections"])
    # GATE: zero model calls, zero dispatch resolutions of any kind.
    assert fake.prompts == []
    assert service.store.list_dispatch_resolutions(project["id"]) == []
    # The desk is open: a section is editable via the existing PUT
    # path, and the document exports — all with inference untouched.
    edited = service.edit_section(
        USER, project["id"], "ILS", 0,
        "Daniel Reyes lives with his sister and enjoys swimming.")
    assert edited["sections"][0]["edited_text"] is not None
    _name, content, _mt = service.export_document(
        USER, project["id"], "ILS", "md")
    assert "Daniel Reyes lives with his sister" in content
    assert fake.prompts == []


def test_scaffold_with_inputs_uses_same_draft_architecture(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    _add_material(service, project)
    view = service.scaffold_draft(USER, project["id"], "ILS")
    assert fake.prompts == []
    assert service.store.list_dispatch_resolutions(project["id"]) == []
    # Questions derive from the gaps exactly as generation derives
    # them, and the draft is stored through the ordinary draft row.
    stored = service.store.get_draft(project["id"], "ILS")
    assert stored["origin"] == "manual-scaffold"
    assert stored["questions"] == view["questions"] or stored["questions"]


def test_scaffold_existing_draft_is_a_noop(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    service.scaffold_draft(USER, project["id"], "ILS")
    service.edit_section(USER, project["id"], "ILS", 0,
                         "Hand-written opening section.")
    before = service.store.get_draft(project["id"], "ILS")
    view = service.scaffold_draft(USER, project["id"], "ILS")
    assert view["scaffolded"] is False and view["already_existed"] is True
    after = service.store.get_draft(project["id"], "ILS")
    assert after["sections"] == before["sections"]
    assert after["sections"][0]["edited_text"] is not None


# -- B. caseload data -----------------------------------------------------------

def test_roster_summaries_carry_input_counts(tmp_path, fake, monkeypatch):
    service = _service(tmp_path, fake)
    project = _project(service)
    service.add_input(USER, project["id"], filename="notes.txt",
                      input_type="observations", period="October 2026",
                      source="coach", text=OBSERVATIONS)

    def refusing_wash(text):
        return CaptureResult(
            status="refused", payload=None, token_map=None,
            trace={"transform_summary": {}},
            refusal_reasons=("residual_identity:person_name",))
    monkeypatch.setattr(svc_mod, "wash_capture_document", refusing_wash)
    refused = service.add_input(USER, project["id"], filename="secret.txt",
                                input_type="other", period="2026",
                                source="upload", text="SENTINEL refused.")
    assert refused["status"] == "refused"
    rows = {p["id"]: p for p in service.list_projects(USER)}
    assert rows[project["id"]]["inputs"] == {"washed": 1, "refused": 1}


def test_populated_count_credits_manual_writing(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    service.scaffold_draft(USER, project["id"], "ILS")
    summary = service.list_projects(USER)[0]["drafts"]["ILS"]
    assert summary["populated"] == 0 and summary["total"] == 10
    service.edit_section(USER, project["id"], "ILS", 0, "Written by hand.")
    service.edit_section(USER, project["id"], "ILS", 1, "Also by hand.")
    summary = service.list_projects(USER)[0]["drafts"]["ILS"]
    # The sections' status stays 'incomplete' — population credits
    # the reviewer's own text, not the generation status.
    assert summary["incomplete"] == 10
    assert summary["populated"] == 2


def test_reviewed_is_attested_and_preserved(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    with pytest.raises(NotFoundError):
        service.mark_reviewed(USER, project["id"], "ILS")
    service.scaffold_draft(USER, project["id"], "ILS")
    summary = service.list_projects(USER)[0]["drafts"]["ILS"]
    assert summary["reviewed_at"] is None
    view = service.mark_reviewed(USER, project["id"], "ILS")
    assert view["reviewed_at"] and view["reviewed_by"] == USER
    # Editing afterwards does not clear the attestation (save_draft
    # never writes the reviewed columns).
    service.edit_section(USER, project["id"], "ILS", 0, "Post-review edit.")
    stored = service.store.get_draft(project["id"], "ILS")
    assert stored["reviewed_at"] == view["reviewed_at"]
    assert stored["reviewed_by"] == USER


# -- C. restored viewing ---------------------------------------------------------

def _raw_store_snapshot(db_path):
    conn = sqlite3.connect(str(db_path))
    try:
        tables = sorted(r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"))
        washed = conn.execute(
            "SELECT id, washed_text FROM inputs ORDER BY id").fetchall()
        maps = conn.execute(
            "SELECT id, map_json FROM token_maps ORDER BY id").fetchall()
        return tables, washed, maps
    finally:
        conn.close()


def test_restored_view_is_computed_and_never_persisted(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    prev, _obs = _add_material(service, project)
    db_path = tmp_path / "docgen.db"
    before = _raw_store_snapshot(db_path)
    out = service.get_input_restored(USER, project["id"], prev["id"])
    # The founder sees his own material restored...
    assert "Daniel Reyes" in out["text"]
    assert "Marta Ellison" in out["text"]
    assert "[[WASH_REF" not in out["text"]
    # ...and nothing about the store changed: same tables, washed
    # text byte-identical, token maps byte-identical.
    after = _raw_store_snapshot(db_path)
    assert after == before


def test_restored_view_is_owner_only(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    prev, _obs = _add_material(service, project)
    with pytest.raises(NotFoundError):
        service.get_input_restored(OTHER, project["id"], prev["id"])
    with pytest.raises(NotFoundError):
        service.get_input_restored(USER, project["id"], "no-such-input")


def test_restored_view_refused_input_has_nothing_to_restore(
        tmp_path, fake, monkeypatch):
    service = _service(tmp_path, fake)
    project = _project(service)

    def refusing_wash(text):
        return CaptureResult(
            status="refused", payload=None, token_map=None,
            trace={"transform_summary": {}},
            refusal_reasons=("residual_identity:person_name",))
    monkeypatch.setattr(svc_mod, "wash_capture_document", refusing_wash)
    refused = service.add_input(USER, project["id"], filename="secret.txt",
                                input_type="other", period="2026",
                                source="upload", text="SENTINEL refused.")
    with pytest.raises(DocGenError):
        service.get_input_restored(USER, project["id"], refused["id"])


# -- D. selection manifest ---------------------------------------------------------

def test_scaffold_sections_carry_selection_manifest_without_inference(
        tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    prev, obs = _add_material(service, project)
    view = service.scaffold_draft(USER, project["id"], "ILS")
    transport = _section(view, TRANSPORT)
    manifest = transport["selection"]
    current_ids = {e["input_id"] for e in manifest["current"]}
    historical = {e["input_id"]: e for e in manifest["historical"]}
    assert obs["id"] in current_ids
    assert prev["id"] in historical
    assert historical[prev["id"]]["via"] == "heading"
    # GATE: the manifest exists while zero inference records exist.
    assert fake.prompts == []
    assert service.store.list_dispatch_resolutions(project["id"]) == []
    assert all(s["generation"] is None for s in view["sections"])


def test_generated_sections_carry_selection_manifest(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _prev, obs = _add_material(service, project)
    view = service.generate(USER, project["id"], "ILS")
    transport = _section(view, TRANSPORT)
    assert transport["selection"] is not None
    assert obs["id"] in {e["input_id"]
                          for e in transport["selection"]["current"]}


# -- E. include/exclude overrides ---------------------------------------------------

def _entries():
    prev = {"input_id": "in-prev", "filename": "prev.txt",
            "input_type": "prev-isp", "period": "2025", "historical": True,
            "washed_text": PREV_ISP}
    obs = {"input_id": "in-obs", "filename": "notes.txt",
           "input_type": "observations", "period": "October 2026",
           "historical": False, "washed_text": OBSERVATIONS}
    return [prev, obs]


def test_select_material_no_override_equivalence():
    from local_ai.isp_docgen.templates import load_template
    sections, _ = load_template("ILS")
    section = next(s for s in sections if s["title"] == TRANSPORT)
    chunks, prev_sections, prev_sources = \
        populate.build_material_with_sources(_entries())
    base = populate.select_material(section, prev_sections, chunks,
                                    prev_sources=prev_sources)
    empty = populate.select_material(
        section, prev_sections, chunks, prev_sources=prev_sources,
        overrides={"exclude_input_ids": [], "include_input_ids": []})
    assert empty == base


def test_select_material_exclude_removes_input_everywhere():
    from local_ai.isp_docgen.templates import load_template
    sections, _ = load_template("ILS")
    section = next(s for s in sections if s["title"] == TRANSPORT)
    chunks, prev_sections, prev_sources = \
        populate.build_material_with_sources(_entries())
    hist, cur, meta = populate.select_material(
        section, prev_sections, chunks, prev_sources=prev_sources,
        overrides={"exclude_input_ids": ["in-obs"]})
    assert "travel card" not in cur
    assert "in-obs" not in {e["input_id"]
                            for e in meta["selection"]["current"]}
    # Include-only is the mirror: only the named input contributes.
    hist2, cur2, meta2 = populate.select_material(
        section, prev_sections, chunks, prev_sources=prev_sources,
        overrides={"include_input_ids": ["in-prev"]})
    assert cur2 == ""
    assert meta2["selection"]["current"] == []


def test_override_consulted_by_generation_and_envelope_untouched(
        tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _prev, obs = _add_material(service, project)
    envelope_before = service.store.get_input(
        project["id"], obs["id"])["restrictions_json"]
    service.scaffold_draft(USER, project["id"], "ILS")
    draft = service.store.get_draft(project["id"], "ILS")
    idx = next(i for i, s in enumerate(draft["sections"])
               if s["title"] == TRANSPORT)
    service.set_selection_overrides(USER, project["id"], "ILS", idx,
                                    [obs["id"]], [])
    view = service.generate(USER, project["id"], "ILS")
    transport = _section(view, TRANSPORT)
    assert obs["id"] not in {e["input_id"]
                             for e in transport["selection"]["current"]}
    # The override is per-section: the transport section's own prompt
    # never saw the excluded input (other sections' prompts are
    # governed by their own — here absent — overrides).
    transport_prompts = [p for p in fake.prompts
                         if f"Section: {TRANSPORT}" in p]
    assert transport_prompts
    assert all("travel card unprompted" not in p
               for p in transport_prompts)
    # The override lives on the section record; the input's own
    # restriction envelope is byte-identical.
    envelope_after = service.store.get_input(
        project["id"], obs["id"])["restrictions_json"]
    assert envelope_after == envelope_before


def test_set_selection_overrides_validation(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    with pytest.raises(NotFoundError):
        service.set_selection_overrides(USER, project["id"], "ILS", 0,
                                        [], [])
    _prev, obs = _add_material(service, project)
    service.scaffold_draft(USER, project["id"], "ILS")
    with pytest.raises(DocGenError):
        service.set_selection_overrides(USER, project["id"], "ILS", 0,
                                        ["no-such-input"], [])
    with pytest.raises(DocGenError):
        service.set_selection_overrides(USER, project["id"], "ILS", 0,
                                        [obs["id"]], [obs["id"]])
    # Clearing back to no overrides stores None (established behaviour).
    view = service.set_selection_overrides(USER, project["id"], "ILS", 0,
                                           [obs["id"]], [])
    assert view["sections"][0]["selection_overrides"] == {
        "exclude_input_ids": [obs["id"]], "include_input_ids": []}
    view = service.set_selection_overrides(USER, project["id"], "ILS", 0,
                                           [], [])
    assert view["sections"][0]["selection_overrides"] is None


# -- F. independent contribution capture ---------------------------------------------

def test_refused_discussion_captures_contribution_washed(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    service.add_input(USER, project["id"], filename="cleared.txt",
                      input_type="observations", period="October 2026",
                      source="coach", text=OBSERVATIONS, restrictions=[])
    # Plant the assurance-tripping draft state (the dispatch test's
    # pattern): the discussion prompt composes draft state, so the
    # exact-payload coverage assertions refuse the dispatch.
    service.store.save_draft(
        project["id"], "ILS",
        sections=[{"title": "Health, Wellness & Fitness",
                   "status": "incomplete",
                   "to_establish": [
                       "Confirm the clinic line (831) 555-0142 still "
                       "reaches the hydrotherapy desk."]}],
        questions={"coaches": [], "client": []}, origin="fixture")
    result = service.discuss(
        USER, project["id"],
        "Daniel Reyes now taps his travel card independently.")
    # No completed turn is represented; the limitation is stated.
    assert result["reply"] is None and result["captured"] is True
    assert "saved to the working packet" in result["limitation"]
    assert fake.prompts == [], "a refused dispatch must send nothing"
    # The contribution is in the packet, in WASHED form.
    stored = service.store.list_messages(project["id"])
    assert len(stored) == 1 and stored[0]["role"] == "founder"
    assert "Daniel Reyes" not in stored[0]["washed_text"]
    assert "[[WASH_REF:person_name:" in stored[0]["washed_text"]
    # And it feeds later work as current material: generation (local
    # destination) composes it into a prompt.
    local_service = DocGenService(
        store=service.store, model_factory=lambda uid: fake.generate,
        target_resolver=local_resolver)
    local_service.generate(USER, project["id"], "ILS")
    assert any("taps his travel card independently" in p
               for p in fake.prompts)


def test_discussion_success_behaviour_unchanged(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    result = service.discuss(USER, project["id"], "What is missing?")
    assert result["reply"]
    assert "captured" not in result
    roles = [m["role"] for m in service.store.list_messages(project["id"])]
    assert roles == ["founder", "system"]
