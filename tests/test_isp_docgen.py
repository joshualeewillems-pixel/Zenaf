"""ISP Document Generator — workspace, washing boundary, population
discipline, discussion, editing, export, per-account isolation.

ALL material here is SYNTHETIC (invented people, invented details).
No real client material appears in this build or its tests.

Semantics under test (founder rulings 2026-12-08/09):
- Uploads are washed at capture by the shared washing capability;
  originals are not retained (only washed text + token map + trace).
- Refused material is stored as a refusal record only and reaches no
  downstream consumer (not generation, not discussion context).
- Every model-facing string (population prompts, discussion prompts)
  is built from washed payloads only — identifiers and the project
  label never enter a prompt.
- The population discipline is the prototype's: HISTORICAL vs CURRENT
  provenance, labelled lines, the provenance + existence guards,
  INCOMPLETE sections with "to establish" lists, consultation
  questions from the gaps. Nothing is manufactured.
- Restoration happens server-side into the founder's own views and
  exports only.
"""
from __future__ import annotations

import re

import pytest

from local_ai.isp_docgen import service as svc_mod
from local_ai.isp_docgen.populate import prepare_document
from local_ai.isp_docgen.service import DocGenError, DocGenService, NotFoundError
from local_ai.isp_docgen.store import DocGenStore
from local_ai.isp_docgen.templates import load_template
from local_ai.isp_docgen.washing_glue import CaptureResult


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet, for
    environments where the real package (a production dependency) is
    not installed — the test_settings_key_persistence.py pattern."""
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
    """Token maps are stored encrypted at rest via the app's
    settings-encryption helper (Fernet). Pin a test-only key through
    the env var the helper honours so store writes can encrypt."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _install_fake_fernet(monkeypatch)
        from cryptography.fernet import Fernet
    monkeypatch.setenv("ZENAF_SETTINGS_ENCRYPTION_KEY",
                       Fernet.generate_key().decode())
    from local_ai.vision_execution import storage as _ve_storage
    monkeypatch.setattr(_ve_storage, "_settings_key_cache", None)


USER_A = "user-a"
USER_B = "user-b"

PREV_ISP = """## Introduction
Daniel Reyes is a cheerful person who lives with his sister Marta Ellison in Aptos. Daniel enjoys swimming and library visits. His email is daniel.reyes@example.com and his phone is (831) 555-0142.

## Community Navigation & Transportation
Goal: Daniel Reyes will ride the bus to the library with verbal prompts only. Baseline: Daniel currently relies on Marta for all rides and does not tap his travel card.
"""

OBSERVATIONS = """Session notes, October 2026. Daniel Reyes tapped his travel card unprompted on the bus to the library in two sessions. He carried his own list at the market and led the way to the bus stop.
"""


class FakeModel:
    """Deterministic stand-in for the account's LLM adapter.

    Section prompts: answers from canned behaviour keyed to the
    section, echoing material sentences (tokens intact) the way a
    disciplined model should. Discussion prompts: records the prompt
    and replies with a line carrying a token copied from the context,
    so restoration of replies is exercised.
    """

    def __init__(self, section_behaviour=None):
        self.prompts: list[str] = []
        self.section_behaviour = section_behaviour or {}

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "document-preparation assistant" in prompt:
            m = re.search(r"\[\[WASH_REF:person_name:[0-9a-f]+\]\]", prompt)
            token = m.group(0) if m else "the person"
            return (f"From the material, {token} has current bus travel "
                    "observations. The Diagnosis section still has no "
                    "supplied basis — a documented diagnosis would "
                    "establish it.")
        title_m = re.search(r"Section: (.+)", prompt)
        title = title_m.group(1).strip() if title_m else ""
        if title in self.section_behaviour:
            return self.section_behaviour[title](prompt)
        return "INSUFFICIENT"


def _token_for(prompt: str, cls: str) -> str:
    m = re.search(rf"\[\[WASH_REF:{cls}:[0-9a-f]+\]\]", prompt)
    assert m, f"no {cls} token in prompt"
    return m.group(0)


def transportation_behaviour(prompt: str) -> str:
    person = _token_for(prompt, "person_name")
    return (
        f"[ESTABLISHED] {person} tapped his travel card unprompted on the "
        "bus to the library in two sessions.\n"
        f"[HISTORICAL] {person} relied on family for all rides and did "
        "not tap his travel card.\n"
        f"[CHANGE] {person} moved from relying on family for all rides "
        "to tapping his travel card unprompted."
    )


@pytest.fixture()
def fake():
    return FakeModel(section_behaviour={
        "Community Navigation & Transportation": transportation_behaviour,
    })


@pytest.fixture()
def service(tmp_path, fake):
    store = DocGenStore(tmp_path / "docgen.db")
    return DocGenService(store=store, model_factory=lambda uid: fake.generate)


@pytest.fixture()
def project(service):
    return service.create_project(USER_A, "Daniel Reyes — ILS renewal", ["ILS"])


def _add_material(service, project):
    prev = service.add_input(
        USER_A, project["id"], filename="daniel-prev-isp.txt",
        input_type="prev-isp", period="2025", source="previous plan",
        text=PREV_ISP)
    obs = service.add_input(
        USER_A, project["id"], filename="october-notes.txt",
        input_type="observations", period="October 2026",
        source="session notes", text=OBSERVATIONS)
    return prev, obs


# --- templates -----------------------------------------------------------------

def test_templates_parse_founder_formats():
    ils, ils_name = load_template("ILS")
    tds, tds_name = load_template("TDS")
    assert ils_name == "ils.md" and tds_name == "tds.md"
    assert len(ils) == 10 and len(tds) == 11
    assert ils[0]["title"] == "Individual & Family Information"
    assert ils[-1]["title"] == "Report Authorship & Consultation"
    assert "Volunteer / Job Readiness" in [s["title"] for s in tds]
    assert all(s["purpose"] for s in ils + tds)
    assert all(s["key_questions"] for s in ils + tds)


# --- capture wash ----------------------------------------------------------------

def test_capture_wash_substitutes_and_original_not_retained(service, project):
    prev, _ = _add_material(service, project)
    assert prev["status"] == "washed"
    assert prev["historical"] is True
    washed = prev["washed_text"]
    # Identifiers are substituted in the stored washed text...
    assert "Daniel Reyes" not in washed
    assert "Marta Ellison" not in washed
    assert "daniel.reyes@example.com" not in washed
    assert "(831) 555-0142" not in washed
    assert "[[WASH_REF:person_name:" in washed
    assert prev["substitutions"].get("identity:person_name", 0) >= 1
    # ...the token map is never exposed in the founder-facing view...
    assert "token_map" not in prev and "map_id" not in prev
    # ...and the original document text is not retained anywhere in the
    # inputs record (the map, by design, holds the identifier originals
    # server-side — that is what restoration runs off).
    row = service.store.get_input(project["id"], prev["id"])
    assert row["washed_text"] == washed
    assert "Daniel Reyes" not in row["washed_text"]


def test_refused_material_reaches_no_consumer(service, project, monkeypatch):
    def refusing_wash(text):
        return CaptureResult(status="refused", payload=None, token_map=None,
                             trace={"transform_summary": {}},
                             refusal_reasons=("residual_identity:person_name",))
    monkeypatch.setattr(svc_mod, "wash_capture_document", refusing_wash)
    refused = service.add_input(
        USER_A, project["id"], filename="secret-notes.txt",
        input_type="other", period="2026", source="upload",
        text="SENTINEL refused material about a person.")
    assert refused["status"] == "refused"
    assert refused["washed_text"] is None
    assert refused["refusal_reasons"] == ["residual_identity:person_name"]
    # Generation sees no material from it: every section incomplete.
    draft = service.generate(USER_A, project["id"], "ILS")
    assert all(s["status"] == "incomplete" for s in draft["sections"])


# --- generation ---------------------------------------------------------------------

def test_generate_populates_labels_and_gaps(service, project, fake):
    _add_material(service, project)
    draft = service.generate(USER_A, project["id"], "ILS")
    assert draft["service"] == "ILS"
    assert len(draft["sections"]) == 10
    by_title = {s["title"]: s for s in draft["sections"]}

    transport = by_title["Community Navigation & Transportation"]
    assert transport["status"] == "complete"
    # The founder-facing view is restored: real names, no tokens.
    assert any("Daniel Reyes" in line for line in transport["established"])
    assert any("Daniel Reyes" in line for line in transport["historical"])
    assert any("Daniel Reyes" in line for line in transport["changes"])
    assert "[[WASH_REF:" not in " ".join(transport["established"])

    # A section with no supplied basis stays honestly incomplete.
    diagnosis = by_title["Diagnosis"]
    assert diagnosis["status"] == "incomplete"
    assert diagnosis["to_establish"]

    # Questions arise from the gaps.
    assert draft["questions"]["coaches"]

    # The STORED draft is washed: no identifiers at rest in the draft.
    stored = service.store.get_draft(project["id"], "ILS")
    stored_text = str(stored["sections"])
    assert "Daniel Reyes" not in stored_text
    assert "[[WASH_REF:" in stored_text

    # No generation prompt ever carried an identifier or the label.
    for prompt in fake.prompts:
        assert "Daniel Reyes" not in prompt
        assert "Marta Ellison" not in prompt
        assert "daniel.reyes@example.com" not in prompt
        assert "ILS renewal" not in prompt  # the project label stays out


def test_provenance_guard_retags_historical_as_established(service, project):
    def mislabel(prompt: str) -> str:
        person = _token_for(prompt, "person_name")
        # A historical-only fact (lives with his sister — stated only in
        # the previous ISP) deliberately mislabelled ESTABLISHED.
        return (f"[ESTABLISHED] {person} lives with his sister in Aptos "
                "and enjoys swimming and library visits.")
    fake = FakeModel(section_behaviour={"Introduction": mislabel})
    service._model_factory = lambda uid: fake.generate
    _add_material(service, project)
    draft = service.generate(USER_A, project["id"], "ILS")
    intro = {s["title"]: s for s in draft["sections"]}["Introduction"]
    assert intro["established"] == []
    assert any("lives with his sister" in line for line in intro["historical"])
    stored = service.store.get_draft(project["id"], "ILS")
    stored_intro = {s["title"]: s for s in stored["sections"]}["Introduction"]
    assert stored_intro["generation"]["provenance_guard_retagged"] >= 1


def test_generate_without_material_is_an_honest_scaffold(service, project):
    draft = service.generate(USER_A, project["id"], "ILS")
    assert all(s["status"] == "incomplete" for s in draft["sections"])
    assert draft["questions"]["coaches"]  # the gaps become questions


# --- change guard ----------------------------------------------------------------
# Regression tests for the founder's defect (2026-12-09): a CHANGE line
# asserting a current improvement when the inputs held NO current
# material — the "current" side manufactured from the previous plan's
# own internal progress narrative. A change is a comparison; without
# current evidence distinct from the historical sources, no change
# line may be emitted. All fixtures synthetic.

def _transport_section():
    sections, _ = load_template("ILS")
    return next(s for s in sections
                if s["title"] == "Community Navigation & Transportation")


def _pop_input(input_type, period, historical, washed_text):
    return {"input_type": input_type, "period": period,
            "historical": historical, "washed_text": washed_text}


_PREV_NARRATIVE = (
    "## Community Navigation & Transportation\n"
    "Goal: [[WASH_REF:person_name:aaaa1111bbbb2222]] will ride the bus "
    "to the library with verbal prompts only. Baseline: at the start "
    "of the period she sorted her travel items with full modelling and "
    "made frequent errors. Progress: by the end of the period her "
    "accuracy had increased, she tapped her travel card with fewer "
    "prompts, and errors were rare.\n")

_DIRECTIONS_ONLY = (
    "Directions for the next period: focus on community inclusion and "
    "social reciprocity. Explore new recreation options and build "
    "confidence trying unfamiliar activities.")


def test_change_guard_drops_manufactured_change_without_current_evidence():
    """(a) Previous plan containing an internal progress narrative +
    brief directions (or nothing else): the model restates the
    narrative as a CHANGE. The guard drops it; the historical content
    and the section's consultation questions survive."""
    def model(prompt):
        return ("[HISTORICAL] At the start of the period she sorted "
                "her travel items with full modelling and made "
                "frequent errors.\n"
                "[CHANGE] Her accuracy had increased and she now "
                "tapped her travel card with fewer prompts.")
    prev = _pop_input("prev-isp", "2025", True, _PREV_NARRATIVE)
    directions = _pop_input("other", "2026", False, _DIRECTIONS_ONLY)
    for extra in ([directions], []):
        sections, questions = prepare_document(
            "ILS", [_transport_section()], [prev, *extra], model)
        s = sections[0]
        assert s["changes"] == []
        assert s["generation"]["change_guard_dropped"] == 1
        assert any("full modelling" in line for line in s["historical"])
        assert any(q.startswith("Community Navigation")
                   for q in questions["coaches"] + questions["client"])


def test_change_guard_keeps_change_supported_by_current_observations():
    """(b) Historical baseline + genuine current observations showing
    a real change: the CHANGE line IS emitted — the guard must not
    over-suppress."""
    token = "[[WASH_REF:person_name:cccc3333dddd4444]]"
    prev = _pop_input(
        "prev-isp", "2025", True,
        "## Community Navigation & Transportation\n"
        f"Goal: {token} will ride the bus to the library with verbal "
        f"prompts only. Baseline: {token} relied on her sister for "
        "all rides and did not tap her travel card.\n")
    obs = _pop_input(
        "observations", "October 2026", False,
        f"Session notes, October 2026. {token} tapped her travel card "
        "unprompted on the bus to the library in two sessions. She "
        "carried her own list at the market and led the way to the "
        "bus stop.")

    def model(prompt):
        return (f"[ESTABLISHED] {token} tapped her travel card "
                "unprompted on the bus to the library in two sessions.\n"
                f"[HISTORICAL] {token} relied on her sister for all "
                "rides and did not tap her travel card.\n"
                f"[CHANGE] {token} moved from relying on her sister "
                "for all rides to tapping her travel card unprompted.")
    sections, _ = prepare_document(
        "ILS", [_transport_section()], [prev, obs], model)
    s = sections[0]
    assert s["generation"]["change_guard_dropped"] == 0
    assert len(s["changes"]) == 1 and "unprompted" in s["changes"][0]


def test_change_guard_maintenance_requires_current_support():
    """(c) A maintenance statement is allowed only if current material
    supports it: kept when current observations show the same level,
    dropped when the historical document is all there is."""
    token = "[[WASH_REF:person_name:eeee5555ffff6666]]"
    prev = _pop_input(
        "prev-isp", "2025", True,
        "## Community Navigation & Transportation\n"
        f"Baseline: {token} completes the bus journey to the library "
        "with verbal prompts only.\n")
    obs = _pop_input(
        "observations", "October 2026", False,
        f"Session notes, October 2026. {token} completed the bus "
        "journey to the library with verbal prompts only in three "
        "sessions this month.")
    line = (f"[CHANGE] {token} continues to complete the bus journey "
            "to the library with verbal prompts only, the same level "
            "of support as the historical baseline.")
    sections, _ = prepare_document(
        "ILS", [_transport_section()], [prev, obs], lambda p: line)
    assert sections[0]["changes"]
    assert sections[0]["generation"]["change_guard_dropped"] == 0
    sections, _ = prepare_document(
        "ILS", [_transport_section()], [prev], lambda p: line)
    assert sections[0]["changes"] == []
    assert sections[0]["generation"]["change_guard_dropped"] == 1


def test_change_guard_drops_manufactured_change_end_to_end(service, project):
    """The founder's defect through the real service: a previous ISP
    whose own progress narrative reports improvement, plus brief
    directions and NO current observations. The draft keeps the
    history; the manufactured change never reaches it."""
    service.add_input(
        USER_A, project["id"], filename="priya-prev-isp.txt",
        input_type="prev-isp", period="2025", source="previous plan",
        text=("## Community Navigation & Transportation\n"
              "Goal: Priya Nair will ride the bus to the library with "
              "verbal prompts only. Baseline: at the start of the "
              "period Priya sorted her travel items with full modelling "
              "and made frequent errors. Progress: by the end of the "
              "period her accuracy had increased, she tapped her travel "
              "card with fewer prompts, and errors were rare."))
    service.add_input(
        USER_A, project["id"], filename="directions.txt",
        input_type="other", period="2026", source="founder directions",
        text=_DIRECTIONS_ONLY)

    def behaviour(prompt):
        person = _token_for(prompt, "person_name")
        return (f"[HISTORICAL] {person} sorted her travel items with "
                "full modelling and made frequent errors at the start "
                "of the period.\n"
                f"[CHANGE] {person} has increased accuracy and now "
                "taps her travel card with fewer prompts.")
    fake = FakeModel(section_behaviour={
        "Community Navigation & Transportation": behaviour})
    service._model_factory = lambda uid: fake.generate
    draft = service.generate(USER_A, project["id"], "ILS")
    transport = {s["title"]: s for s in draft["sections"]}[
        "Community Navigation & Transportation"]
    assert transport["changes"] == []
    assert any("full modelling" in line for line in transport["historical"])
    stored = service.store.get_draft(project["id"], "ILS")
    stored_t = {s["title"]: s for s in stored["sections"]}[
        "Community Navigation & Transportation"]
    assert stored_t["generation"]["change_guard_dropped"] >= 1


# --- discussion ---------------------------------------------------------------------

def test_discussion_is_washed_only_and_restores_replies(service, project, fake):
    _add_material(service, project)
    out = service.discuss(
        USER_A, project["id"],
        "What do we still need for Daniel Reyes before the review?")
    # The founder's own message was washed before the model saw it.
    discussion_prompts = [p for p in fake.prompts
                          if "document-preparation assistant" in p]
    assert discussion_prompts
    for prompt in discussion_prompts:
        assert "Daniel Reyes" not in prompt
        assert "daniel.reyes@example.com" not in prompt
    # The reply comes back restored into the founder's own view.
    assert "Daniel Reyes" in out["reply"]
    assert "[[WASH_REF:" not in out["reply"]
    # Both sides of the thread are stored washed.
    stored = service.store.list_messages(project["id"])
    assert len(stored) == 2
    for m in stored:
        assert "Daniel Reyes" not in m["washed_text"]


# --- from scratch: zero document inputs -------------------------------------
# Founder correction 2026-12-09: not every client already has an ISP.
# A project with NO uploaded documents at all — the founder supplies
# what exists in discussion only — must generate in the chosen format
# with honest INCOMPLETE sections and questions, and export. Nothing
# may presume a previous document.

def test_from_scratch_discussion_only_generates_and_exports(tmp_path):
    def behaviour(prompt: str) -> str:
        # What a disciplined model returns when ONLY current material
        # (the discussion) exists: an established line, no history,
        # no change (there is no baseline to change from).
        person = _token_for(prompt, "person_name")
        return (f"[ESTABLISHED] {person} tapped his travel card "
                "unprompted on the bus to the library.")
    fake = FakeModel(section_behaviour={
        "Community Navigation & Transportation": behaviour,
    })
    store = DocGenStore(tmp_path / "docgen.db")
    service = DocGenService(store=store,
                            model_factory=lambda uid: fake.generate)
    project = service.create_project(USER_A, "Sam Whitaker", ["ILS"])
    assert service.get_project(USER_A, project["id"])["inputs"] == []

    out = service.discuss(
        USER_A, project["id"],
        "Sam Whitaker is new to the service and has no previous plan. "
        "He lives with his parents. Last week he tapped his travel "
        "card unprompted on the bus to the library, and he wants to "
        "learn to cook simple meals.")
    # The discussion itself works with zero uploaded documents, and
    # the reply is restored into the founder's own view.
    assert "Sam Whitaker" in out["reply"]
    assert "[[WASH_REF:" not in out["reply"]

    draft = service.generate(USER_A, project["id"], "ILS")
    assert len(draft["sections"]) == 10
    by_title = {s["title"]: s for s in draft["sections"]}

    # The discussion counts as current material for generation.
    transport = by_title["Community Navigation & Transportation"]
    assert transport["status"] == "complete"
    assert any("Sam Whitaker" in line for line in transport["established"])

    # No previous document exists, so nothing anywhere may be framed
    # as history or as a change from a baseline.
    for s in draft["sections"]:
        assert s["historical"] == []
        assert s["changes"] == []

    # Sections the discussion did not establish stay honestly
    # incomplete, with the questions that would establish them.
    diagnosis = by_title["Diagnosis"]
    assert diagnosis["status"] == "incomplete"
    assert diagnosis["to_establish"]
    assert draft["questions"]["coaches"]
    assert draft["questions"]["client"]

    # No generation or discussion prompt carried the person's name.
    for prompt in fake.prompts:
        assert "Sam Whitaker" not in prompt

    # The from-scratch draft exports, restored, gaps visible.
    filename, md, media = service.export_document(
        USER_A, project["id"], "ILS", "md")
    assert filename.endswith("-ILS-isp-draft.md")
    assert "Sam Whitaker" in md
    assert "[[WASH_REF:" not in md
    assert "INCOMPLETE" in md


# --- editing ---------------------------------------------------------------------

def test_edit_section_is_stored_washed_and_restores(service, project):
    _add_material(service, project)
    service.generate(USER_A, project["id"], "ILS")
    edited = service.edit_section(
        USER_A, project["id"], "ILS", 2,
        "Daniel Reyes asked to try the Saturday market run with coach "
        "Peter Lindqvist standing by.")
    section = edited["sections"][2]
    assert section["edited_text"] is not None
    assert "Daniel Reyes" in section["edited_text"]
    assert "Peter Lindqvist" in section["edited_text"]
    stored = service.store.get_draft(project["id"], "ILS")
    stored_section = stored["sections"][2]
    assert "Daniel Reyes" not in stored_section["edited_text"]
    assert "Peter Lindqvist" not in stored_section["edited_text"]
    assert stored["origin"] == "reviewer-edited"


# --- export ---------------------------------------------------------------------

def test_export_restores_identifiers(service, project):
    _add_material(service, project)
    service.generate(USER_A, project["id"], "ILS")
    filename, md, media = service.export_document(
        USER_A, project["id"], "ILS", "md")
    assert filename.endswith("-ILS-isp-draft.md")
    assert "Daniel Reyes" in md
    assert "[[WASH_REF:" not in md
    assert "## Community Navigation & Transportation" in md
    assert "INCOMPLETE" in md  # the Diagnosis gap stays visible
    filename, html_doc, media = service.export_document(
        USER_A, project["id"], "ILS", "html")
    assert filename.endswith(".html")
    assert "<h2>Community Navigation &amp; Transportation</h2>" in html_doc
    assert "Daniel Reyes" in html_doc


# --- isolation / validation ---------------------------------------------------------

def test_per_account_isolation(service, project):
    _add_material(service, project)
    assert service.list_projects(USER_B) == []
    with pytest.raises(NotFoundError):
        service.get_project(USER_B, project["id"])
    with pytest.raises(NotFoundError):
        service.generate(USER_B, project["id"], "ILS")
    with pytest.raises(NotFoundError):
        service.delete_project(USER_B, project["id"])
    # And the owner's project is untouched.
    assert service.get_project(USER_A, project["id"])["id"] == project["id"]


def test_validation(service, project):
    with pytest.raises(DocGenError):
        service.create_project(USER_A, "  ", ["ILS"])
    with pytest.raises(DocGenError):
        service.create_project(USER_A, "Label", ["XX"])
    with pytest.raises(DocGenError):
        service.add_input(USER_A, project["id"], filename="x.txt",
                          input_type="bogus", period="", source="", text="hello world, this is text")
    with pytest.raises(DocGenError):
        service.add_input(USER_A, project["id"], filename="x.txt",
                          input_type="other", period="", source="", text="   ")


# --- PDF ingestion (same protected capture path) ---------------------------------
#
# Synthetic PDFs are built in-test as minimal hand-constructed files
# (base-14 Helvetica, one text block per page, correct xref offsets) —
# invented content only, like everything else in this suite.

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


def test_extract_pdf_text_reads_pages():
    from local_ai.isp_docgen.extract import extract_pdf_text
    text, pages = extract_pdf_text(
        _make_pdf(["Synthetic page one.", "Second page\nwith two lines."]))
    assert pages == 2
    assert "Synthetic page one." in text
    assert "Second page" in text and "with two lines." in text


def test_extract_pdf_text_refuses_garbage_and_textless():
    from local_ai.isp_docgen.extract import (
        PdfExtractionError,
        extract_pdf_text,
    )
    with pytest.raises(PdfExtractionError):
        extract_pdf_text(b"this is not a pdf at all")
    with pytest.raises(PdfExtractionError) as excinfo:
        extract_pdf_text(_make_pdf([""]))
    assert "no extractable text" in str(excinfo.value)


def test_pdf_upload_extracts_washes_and_records_provenance(service, project):
    view = service.add_input_pdf(
        USER_A, project["id"], filename="daniel-prev-isp.pdf",
        input_type="prev-isp", period="2025", source="previous plan",
        data=_make_pdf([PREV_ISP]))
    assert view["status"] == "washed"
    assert view["historical"] is True
    # Provenance: the record shows the material arrived as a PDF.
    assert view["capture"]["format"] == "pdf"
    assert view["capture"]["pages"] == 1
    assert view["capture"]["extracted_chars"] > 0
    washed = view["washed_text"]
    # The extracted text went through the SAME wash as pasted text.
    assert "Daniel Reyes" not in washed
    assert "Marta Ellison" not in washed
    assert "daniel.reyes@example.com" not in washed
    assert "(831) 555-0142" not in washed
    assert "[[WASH_REF:person_name:" in washed
    # The PDF bytes are not retained: the stored record holds only the
    # washed text (+ map + trace), exactly like a text upload.
    row = service.store.get_input(project["id"], view["id"])
    assert row["washed_text"] == washed
    assert row["trace"]["capture"]["format"] == "pdf"
    assert "Daniel Reyes" not in row["washed_text"]


def test_pdf_material_reaches_generation_washed_only(service, project, fake):
    service.add_input_pdf(
        USER_A, project["id"], filename="daniel-prev-isp.pdf",
        input_type="prev-isp", period="2025", source="previous plan",
        data=_make_pdf([PREV_ISP]))
    service.add_input(
        USER_A, project["id"], filename="october-notes.txt",
        input_type="observations", period="October 2026",
        source="session notes", text=OBSERVATIONS)
    draft = service.generate(USER_A, project["id"], "ILS")
    transport = {s["title"]: s for s in draft["sections"]}[
        "Community Navigation & Transportation"]
    assert transport["status"] == "complete"
    for prompt in fake.prompts:
        assert "Daniel Reyes" not in prompt
        assert "Marta Ellison" not in prompt
        assert "daniel.reyes@example.com" not in prompt


def test_pdf_wash_refusal_still_records_provenance(service, project, monkeypatch):
    def refusing_wash(text):
        return CaptureResult(status="refused", payload=None, token_map=None,
                             trace={"transform_summary": {}},
                             refusal_reasons=("residual_identity:person_name",))
    monkeypatch.setattr(svc_mod, "wash_capture_document", refusing_wash)
    view = service.add_input_pdf(
        USER_A, project["id"], filename="secret.pdf",
        input_type="other", period="2026", source="upload",
        data=_make_pdf(["SENTINEL refused material about a person."]))
    assert view["status"] == "refused"
    assert view["washed_text"] is None
    assert view["capture"]["format"] == "pdf"


def test_pdf_without_text_layer_is_refused_and_stores_nothing(service, project):
    with pytest.raises(DocGenError) as excinfo:
        service.add_input_pdf(
            USER_A, project["id"], filename="scanned-plan.pdf",
            input_type="prev-isp", period="2025", source="scan",
            data=_make_pdf([""]))
    assert "no extractable text" in str(excinfo.value)
    # Nothing stored — not even a refusal record.
    assert service.store.list_inputs(project["id"]) == []


def test_pdf_upload_rejects_non_pdf_and_garbage(service, project):
    with pytest.raises(DocGenError):
        service.add_input_pdf(
            USER_A, project["id"], filename="notes.txt",
            input_type="other", period="", source="",
            data=_make_pdf(["hello"]))
    with pytest.raises(DocGenError):
        service.add_input_pdf(
            USER_A, project["id"], filename="broken.pdf",
            input_type="other", period="", source="",
            data=b"definitely not a pdf")
    assert service.store.list_inputs(project["id"]) == []


def test_text_upload_has_no_capture_record(service, project):
    prev, _ = _add_material(service, project)
    assert prev["capture"] is None


def test_pdf_route_round_trip(tmp_path, fake, monkeypatch):
    import asyncio
    import io

    from fastapi import UploadFile

    from api.routes import isp_docgen_routes as routes

    store = DocGenStore(tmp_path / "routes-pdf.db")
    test_service = DocGenService(store=store,
                                 model_factory=lambda uid: fake.generate)
    monkeypatch.setattr(routes, "_svc", lambda: test_service)
    user = {"id": USER_A}

    created = routes.create_project(
        routes.ProjectBody(label="Daniel Reyes — ILS renewal", services=["ILS"]),
        current_user=user)
    upload = UploadFile(filename="prev-isp.pdf",
                        file=io.BytesIO(_make_pdf([PREV_ISP])))
    added = asyncio.run(routes.add_input_pdf(
        created["id"], file=upload, input_type="prev-isp", period="2025",
        source="previous plan", current_user=user))
    assert added["status"] == "washed"
    assert added["capture"]["format"] == "pdf"
    assert "Daniel Reyes" not in added["washed_text"]


# --- routes (direct invocation, service monkeypatched) ------------------------------

def test_routes_round_trip(tmp_path, fake, monkeypatch):
    from api.routes import isp_docgen_routes as routes

    store = DocGenStore(tmp_path / "routes.db")
    test_service = DocGenService(store=store,
                                 model_factory=lambda uid: fake.generate)
    monkeypatch.setattr(routes, "_svc", lambda: test_service)
    user = {"id": USER_A}

    created = routes.create_project(
        routes.ProjectBody(label="Daniel Reyes — ILS renewal", services=["ILS"]),
        current_user=user)
    pid = created["id"]
    added = routes.add_input(
        pid,
        routes.InputBody(filename="prev.txt", input_type="prev-isp",
                         period="2025", source="previous plan", text=PREV_ISP),
        current_user=user)
    assert added["status"] == "washed"
    draft = routes.generate(pid, routes.GenerateBody(service="ILS"),
                            current_user=user)
    assert len(draft["sections"]) == 10
    resp = routes.export_document(pid, "ILS", format="md", current_user=user)
    assert b"Daniel Reyes" in resp.body
    assert b"[[WASH_REF:" not in resp.body
