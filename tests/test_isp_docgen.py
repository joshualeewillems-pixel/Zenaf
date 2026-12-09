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
from local_ai.isp_docgen.service import DocGenError, DocGenService, NotFoundError
from local_ai.isp_docgen.store import DocGenStore
from local_ai.isp_docgen.templates import load_template
from local_ai.isp_docgen.washing_glue import CaptureResult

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
    monkeypatch.setattr(svc_mod, "wash_capture", refusing_wash)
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
