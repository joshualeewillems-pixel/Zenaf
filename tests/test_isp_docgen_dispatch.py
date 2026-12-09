"""Strict dispatch composition for the ISP Document Generator.

Founder direction 2026-12-09: the production pipeline is local wash ->
larger model over the washed representation -> local reintegration, and
the generator's model dispatch is governed by the washing programme's
protections. These tests pin that composition (ALL fixtures SYNTHETIC):

- material-carried restrictions are recorded at capture; unknown
  provenance is NOT unrestricted;
- at dispatch, only material eligible for the ACTUAL destination is
  composed into a prompt — no_external / local_only / unattested
  material is withheld from a cloud dispatch, counted and surfaced,
  never silently dropped and never silently sent;
- the exact outbound payload passes the release evaluation (destination
  gate, material re-verification, independent coverage assertions)
  before the model is called; a refusal dispatches nothing;
- every dispatch outcome is recorded as a resolution (destination,
  detector identity, assertion count, restrictions honoured) stored
  with the draft/discussion record;
- a generated draft inherits the union of its composed material's
  restrictions.
"""
from __future__ import annotations

import pytest

from local_ai.isp_docgen.dispatch import DispatchTarget
from local_ai.isp_docgen.service import DocGenError, DocGenService
from local_ai.isp_docgen.store import DocGenStore

USER = "user-a"

CLEARED_TEXT = (
    "Session notes, October 2026. Daniel Reyes practised kayaking "
    "strokes at the pool and carried his own towel to the bench."
)
RESTRICTED_TEXT = (
    "Session notes, October 2026. Daniel Reyes attended hydrotherapy "
    "at the clinic pool and practised supported standing in the water."
)
UNKNOWN_TEXT = (
    "Session notes, October 2026. Daniel Reyes sanded a woodworking "
    "project at the community bench and swept the shavings himself."
)


class FakeModel:
    """Records every prompt it is handed; answers INSUFFICIENT for
    section prompts and a plain line for discussion prompts. If a
    prompt never reaches this callable, nothing was dispatched."""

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
    return FakeModel()


def _service(tmp_path, fake, resolver=None):
    store = DocGenStore(tmp_path / "docgen.db")
    kwargs = {"store": store, "model_factory": lambda uid: fake.generate}
    if resolver is not None:
        kwargs["target_resolver"] = resolver
    return DocGenService(**kwargs)


def _project(service):
    return service.create_project(USER, "Daniel Reyes — ILS renewal", ["ILS"])


def _add(service, project, filename, text, restrictions="ABSENT"):
    kwargs = {}
    if restrictions != "ABSENT":
        kwargs["restrictions"] = restrictions
    return service.add_input(
        USER, project["id"], filename=filename, input_type="observations",
        period="October 2026", source="coach", text=text, **kwargs)


# -- capture: restrictions recorded, unknown is not unrestricted ----------------

def test_capture_records_attested_restrictions(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    cleared = _add(service, project, "a.txt", CLEARED_TEXT, restrictions=[])
    assert cleared["restrictions"]["provenance"] == "established"
    assert cleared["restrictions"]["constraints"] == []
    barred = _add(service, project, "b.txt", RESTRICTED_TEXT,
                  restrictions=["no_external"])
    assert barred["restrictions"]["provenance"] == "established"
    assert barred["restrictions"]["constraints"] == ["no_external"]


def test_capture_default_is_unknown_provenance(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    view = _add(service, project, "a.txt", UNKNOWN_TEXT)
    assert view["restrictions"]["provenance"] == "unknown"


def test_capture_rejects_unknown_constraint_names(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    with pytest.raises(DocGenError):
        _add(service, project, "a.txt", CLEARED_TEXT,
             restrictions=["send_anywhere"])


# -- eligibility at dispatch ------------------------------------------------------

def test_no_external_input_withheld_from_cloud_generation(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    _add(service, project, "cleared.txt", CLEARED_TEXT, restrictions=[])
    barred = _add(service, project, "barred.txt", RESTRICTED_TEXT,
                  restrictions=["no_external"])
    view = service.generate(USER, project["id"], "ILS")
    assert fake.prompts, "the cleared material should have dispatched"
    assert all("hydrotherapy" not in p for p in fake.prompts)
    assert any("kayaking" in p for p in fake.prompts)
    withheld_ids = [w["id"] for w in view["withheld_inputs"]]
    assert barred["id"] in withheld_ids
    record = view["dispatch"]
    assert record["destination"] == "external"
    assert record["outcome"] == "dispatched"
    assert [w["id"] for w in record["withheld"]] == withheld_ids
    stored = service.store.list_dispatch_resolutions(project["id"])
    assert any(r["kind"] == "generation" and r["record"]["outcome"] == "dispatched"
               for r in stored)


def test_no_external_input_withheld_from_cloud_discussion(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    _add(service, project, "cleared.txt", CLEARED_TEXT, restrictions=[])
    barred = _add(service, project, "barred.txt", RESTRICTED_TEXT,
                  restrictions=["no_external"])
    result = service.discuss(USER, project["id"], "What is established so far?")
    assert fake.prompts and all("hydrotherapy" not in p for p in fake.prompts)
    assert any("kayaking" in p for p in fake.prompts)
    assert [w["id"] for w in result["withheld_inputs"]] == [barred["id"]]
    assert result["dispatch"]["destination"] == "external"
    assert result["dispatch"]["outcome"] == "dispatched"


def test_unknown_provenance_withheld_from_cloud(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    unknown = _add(service, project, "mystery.txt", UNKNOWN_TEXT)
    view = service.generate(USER, project["id"], "ILS")
    assert all("woodworking" not in p for p in fake.prompts)
    assert [w["id"] for w in view["withheld_inputs"]] == [unknown["id"]]
    assert "provenance" in view["withheld_inputs"][0]["reason"]


def test_no_external_input_included_for_local_dispatch(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _add(service, project, "barred.txt", RESTRICTED_TEXT,
         restrictions=["no_external"])
    view = service.generate(USER, project["id"], "ILS")
    assert any("hydrotherapy" in p for p in fake.prompts)
    assert view["withheld_inputs"] == []
    assert view["dispatch"]["destination"] == "local"


# -- recorded resolution on a clean cloud dispatch --------------------------------

def test_unrestricted_input_dispatches_with_recorded_resolution(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    _add(service, project, "cleared.txt", CLEARED_TEXT, restrictions=[])
    view = service.generate(USER, project["id"], "ILS")
    assert fake.prompts
    record = view["dispatch"]
    assert record["outcome"] == "dispatched"
    assert record["destination"] == "external"
    assert record["provider"] == "openai"
    assert record["detector_identity"] == "identity_wash_v5"
    assert record["assurance_version"] == "coverage_assurance_v1"
    assert record["assertion_count"] == 0
    assert record["restrictions"]["provenance"] == "established"


# -- restriction inheritance onto derived material ---------------------------------

def test_draft_inherits_composed_restrictions(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _add(service, project, "barred.txt", RESTRICTED_TEXT,
         restrictions=["no_training"])
    view = service.generate(USER, project["id"], "ILS")
    assert view["restrictions"]["provenance"] == "established"
    assert view["restrictions"]["constraints"] == ["no_training"]


# -- the release evaluation refuses, and nothing is dispatched ----------------------

def test_assurance_tripping_draft_state_refuses_discussion(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    _add(service, project, "cleared.txt", CLEARED_TEXT, restrictions=[])
    # A surviving identifier shape planted in the draft state (as a
    # corrupted or legacy record could carry): the discussion prompt
    # composes draft state, so the exact-payload coverage assertions
    # must refuse the dispatch.
    service.store.save_draft(
        project["id"], "ILS",
        sections=[{"title": "Health, Wellness & Fitness",
                   "status": "incomplete",
                   "to_establish": [
                       "Confirm the clinic line (831) 555-0142 still "
                       "reaches the hydrotherapy desk."]}],
        questions={"coaches": [], "client": []}, origin="fixture")
    with pytest.raises(DocGenError) as excinfo:
        service.discuss(USER, project["id"], "What remains to establish?")
    assert "coverage_assertion:phone_shaped" in str(excinfo.value)
    assert fake.prompts == [], "a refused dispatch must send nothing"
    assert service.store.list_messages(project["id"]) == []
    stored = service.store.list_dispatch_resolutions(project["id"])
    assert stored and stored[-1]["record"]["outcome"] == "refused"
    assert ("coverage_assertion:phone_shaped"
            in stored[-1]["record"]["refusal_reasons"])


def test_dirty_stored_material_refuses_generation(tmp_path, fake):
    """A stored payload that fails re-verification at dispatch (legacy
    or corrupted record) refuses every section — no fallback to an
    unevaluated send, and the sections say so plainly."""
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    service.store.add_input(
        project["id"], filename="legacy.txt", input_type="observations",
        period="October 2026", source="coach", historical=False,
        status="washed", refusal_reasons=[],
        washed_text="Health note: the clinic phone line for medication "
                    "questions is (831) 555-0142, noted at intake.",
        map_id=None, trace={},
        restrictions_json='{"v": 1, "provenance": "established",'
                          ' "constraints": [], "via": null}')
    view = service.generate(USER, project["id"], "ILS")
    assert fake.prompts == []
    assert view["dispatch_refusals"] > 0
    assert view["dispatch"]["outcome"] == "refused"
    refused = [s for s in view["sections"]
               if (s.get("generation") or {}).get("dispatch_refused")]
    assert refused, "refused sections must be marked as dispatch refusals"
    assert all(s["to_establish"][0].startswith("Dispatch refused")
               for s in refused)
