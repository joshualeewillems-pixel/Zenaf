"""Strict dispatch composition for the ISP Document Generator.

Founder direction 2026-12-09: the production pipeline is local wash ->
larger model over the washed representation -> local reintegration, and
the generator's model dispatch is governed by the washing programme's
protections. These tests pin that composition (ALL fixtures SYNTHETIC):

- material-carried restrictions are SYSTEM-determined at capture
  (founder ruling 2026-12-09 07:58 PT — the protection is automatic;
  an override control may tighten or explicitly clear, never as a
  required step); unknown provenance is NOT unrestricted;
- at dispatch, only material eligible for the ACTUAL destination is
  composed into a prompt — no_external / local_only / undetermined
  material is withheld from a cloud dispatch, counted and surfaced,
  never silently dropped and never silently sent; when an authorized
  local tier is configured it takes the work over the full material
  instead, and when none is, the specific limitation is stated;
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
    # Detector identity advanced to v6 by the S6 iterative-remediation
    # build (v1-v5 attribution preserved in the identity HISTORY); the
    # dispatch audit records the identity that actually evaluated the
    # payload, so the pin follows the advance.
    assert record["detector_identity"] == "identity_wash_v6"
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
    # The DISPATCH is refused, exactly as before — nothing is sent and
    # the refusal is recorded. What founder direction 2026-12-10 §V
    # corrected is the capture dependency: the founder's contribution
    # is captured (washed, stored) BEFORE the inference attempt, so a
    # refused turn no longer discards it. The response states the
    # limitation and is not a completed discussion turn.
    result = service.discuss(USER, project["id"], "What remains to establish?")
    assert result["reply"] is None
    assert result["captured"] is True
    assert "coverage_assertion:phone_shaped" in result["limitation"]
    assert "saved to the working packet" in result["limitation"]
    assert fake.prompts == [], "a refused dispatch must send nothing"
    captured = service.store.list_messages(project["id"])
    assert len(captured) == 1 and captured[0]["role"] == "founder"
    assert captured[0]["washed_text"] == "What remains to establish?"
    stored = service.store.list_dispatch_resolutions(project["id"])
    assert stored and stored[-1]["record"]["outcome"] == "refused"
    assert ("coverage_assertion:phone_shaped"
            in stored[-1]["record"]["refusal_reasons"])


def test_capture_no_interaction_records_system_determination(tmp_path, fake):
    """No user interaction at capture: the restriction state is the
    SYSTEM's determination (recorded as such, with the policy it was
    derived from) — unknown provenance, never unrestricted."""
    service = _service(tmp_path, fake)
    project = _project(service)
    view = _add(service, project, "a.txt", UNKNOWN_TEXT)
    assert view["restrictions"]["provenance"] == "unknown"
    det = view["restriction_determination"]
    assert det["determined_by"] == "system"
    assert det["override_applied"] is False
    assert det["policy_version"]
    assert det["provenance"] == "unknown"


def test_override_is_recorded_as_an_override(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    view = _add(service, project, "a.txt", CLEARED_TEXT,
                restrictions=["no_external"])
    det = view["restriction_determination"]
    assert det["determined_by"] == "override"
    assert det["override_applied"] is True
    assert det["constraints"] == ["no_external"]


def test_system_determination_confidential_policy_confines_material(tmp_path, fake):
    """Under a deployment policy that requires local processing, the
    system determines BY ITSELF that captured material cannot leave
    the protected environment — and an explicit-clear override cannot
    loosen that system determination (the merge is tighten-only)."""
    from local_ai.washing.policy import WashingBoundaryPolicy

    policy = WashingBoundaryPolicy(
        require_local=True, profile="confidential",
        require_prose_recognition=True, allow_pattern_only=False)
    store = DocGenStore(tmp_path / "docgen.db")
    service = DocGenService(
        store=store, model_factory=lambda uid: fake.generate,
        target_resolver=cloud_resolver, boundary_policy=policy)
    project = _project(service)
    view = _add(service, project, "a.txt", UNKNOWN_TEXT)
    assert view["restrictions"]["provenance"] == "unknown"
    assert set(view["restrictions"]["constraints"]) == {
        "local_only", "no_external"}
    cleared = _add(service, project, "b.txt", CLEARED_TEXT, restrictions=[])
    assert "local_only" in cleared["restrictions"]["constraints"]
    out = service.generate(USER, project["id"], "ILS")
    withheld_ids = [w["id"] for w in out["withheld_inputs"]]
    assert view["id"] in withheld_ids
    assert out["limitation"] and "a.txt" in out["limitation"]


# -- allocation: local tier takes work the external destination cannot ---------

def _local_factory(local_fake):
    target = DispatchTarget(provider="ollama", model="qwen-local", tier="local")
    return lambda uid: (target, local_fake.generate)


def test_external_ineligible_material_falls_back_to_local_tier(tmp_path, fake):
    """Material the external destination cannot take (here: system-
    determined unknown provenance) is ALLOCATED to the account's
    authorized local tier over the full washed material — the cloud
    model is never called, and the allocation is recorded."""
    local_fake = FakeModel()
    store = DocGenStore(tmp_path / "docgen.db")
    service = DocGenService(
        store=store, model_factory=lambda uid: fake.generate,
        target_resolver=cloud_resolver,
        local_dispatch_factory=_local_factory(local_fake))
    project = _project(service)
    _add(service, project, "mystery.txt", UNKNOWN_TEXT)  # no interaction
    view = service.generate(USER, project["id"], "ILS")
    assert fake.prompts == [], "the external model must not be called"
    assert any("woodworking" in p for p in local_fake.prompts)
    assert view["withheld_inputs"] == []
    assert view["dispatch"]["destination"] == "local"
    assert view["dispatch"]["provider"] == "ollama"
    assert view["allocation"]["mode"] == "local_fallback"
    assert view["allocation"]["external_withheld"][0]["label"] == "mystery.txt"
    assert view["limitation"] is None
    stored = service.store.list_dispatch_resolutions(project["id"])
    assert stored[-1]["record"]["allocation"]["mode"] == "local_fallback"


def test_external_ineligible_discussion_falls_back_to_local_tier(tmp_path, fake):
    local_fake = FakeModel()
    store = DocGenStore(tmp_path / "docgen.db")
    service = DocGenService(
        store=store, model_factory=lambda uid: fake.generate,
        target_resolver=cloud_resolver,
        local_dispatch_factory=_local_factory(local_fake))
    project = _project(service)
    _add(service, project, "barred.txt", RESTRICTED_TEXT,
         restrictions=["no_external"])
    result = service.discuss(USER, project["id"], "What is established so far?")
    assert fake.prompts == []
    assert any("hydrotherapy" in p for p in local_fake.prompts)
    assert result["withheld_inputs"] == []
    assert result["dispatch"]["destination"] == "local"
    assert result["allocation"]["mode"] == "local_fallback"


def test_external_ineligible_without_local_tier_states_specific_limitation(
        tmp_path, fake):
    """No local tier configured: the work proceeds over eligible
    material only, the ineligible material is never sent, and the
    surface states the SPECIFIC limitation — which material cannot
    leave the protected environment, and that no authorized local
    model is configured — with no administration handed to the user."""
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    unknown = _add(service, project, "mystery.txt", UNKNOWN_TEXT)
    view = service.generate(USER, project["id"], "ILS")
    assert all("woodworking" not in p for p in fake.prompts)
    assert [w["id"] for w in view["withheld_inputs"]] == [unknown["id"]]
    limitation = view["limitation"]
    assert limitation is not None
    assert "mystery.txt" in limitation
    assert "cannot leave the protected environment" in limitation
    assert "no authorized local model is configured" in limitation
    assert "attest" not in limitation.lower()
    result = service.discuss(USER, project["id"], "What do we know?")
    assert result["limitation"] is not None
    assert "mystery.txt" in result["limitation"]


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
