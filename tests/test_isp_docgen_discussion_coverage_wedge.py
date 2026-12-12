"""Discussion coverage wedge: generated replies must not re-trip the
coverage gate; captured material must still refuse.

Founder-hit live 2026-12-11: a discussion dispatch at 16:47 PT passed
the release evaluation with assertion_count 0; at 16:59 PT the next
turn REFUSED (coverage_assertion:digit_run +
coverage_assertion:phone_shaped) and every later turn refused with it
— the project was wedged. The only payload change between the two
dispatches was the assistant's own previous reply entering the
history: generated text that discussed the founder's current report
and carried a phone-shaped string and a digit run it produced from
washed context.

The provenance facts these tests pin (ALL fixtures SYNTHETIC):

- FOUNDER turns are washed at capture (wash_capture, fail-closed):
  a phone number in a founder message is tokenized before storage,
  so founder text can never carry an uncovered shape into a payload.
- ASSISTANT turns are model output over already-dispatched washed
  material. They were never captured material and cannot contain a
  captured identifier the gate has not already passed on (the model
  only ever saw tokens). Asserting coverage over them as if they
  were captured material is a category error — and a permanent one,
  because the history re-enters every later payload.
- CAPTURED material keeps the full guarantee: a stored input whose
  washed payload still carries an uncovered phone-shaped string
  (legacy / corrupted record) refuses discussion dispatch exactly as
  before, and the presence of a tripping assistant reply in the same
  payload does not launder that finding away.
- The generation path never composes assistant turns into its
  payloads (its material records are inputs + founder messages
  only), so it has no history-carryover exposure; its evaluations
  keep the exact-payload assertion scope.
"""
from __future__ import annotations

import pytest

from local_ai.isp_docgen.service import DocGenService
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

OBSERVATIONS = (
    "Session notes, October 2026. Daniel Reyes tapped his travel card "
    "unprompted on the bus to the library in two sessions."
)

# A generated reply carrying the two shapes the live refusal named —
# a phone-shaped string and a >= 7 digit run, both PRODUCED by the
# model from washed context (it never saw a real identifier).
TRIPPING_REPLY = (
    "The current report lists the clinic line (831) 555-0142 and the "
    "consumer record number 7654321 alongside the goal framing, not "
    "the documents, so that distinction stays visible in the record. "
    "Please confirm the token mapping."
)

CLEAN_REPLY = "Noted — the goal framing stands as you confirmed it."


class ScriptedModel:
    """Discussion replies come from a script (one per discussion
    call, in order); section prompts answer INSUFFICIENT. If a prompt
    never reaches this callable, nothing was dispatched."""

    def __init__(self, discussion_replies=()):
        self.prompts: list[str] = []
        self._discussion_replies = list(discussion_replies)

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "document-preparation assistant" in prompt:
            if self._discussion_replies:
                return self._discussion_replies.pop(0)
            return "A further reply grounded in the material."
        return "INSUFFICIENT"


def _service(tmp_path, model):
    store = DocGenStore(tmp_path / "docgen.db")
    return DocGenService(store=store, model_factory=lambda uid: model.generate)


def _project(service):
    project = service.create_project(USER, "Daniel Reyes — ILS renewal", ["ILS"])
    service.add_input(
        USER, project["id"], filename="october-notes.txt",
        input_type="observations", period="October 2026",
        source="session notes", text=OBSERVATIONS)
    return project


def _plant_dirty_input(service, project):
    """A stored input whose washed payload still carries an uncovered
    phone-shaped string — the legacy / corrupted record the dispatch
    re-verification legs exist to catch (the construction the
    dispatch suite's dirty-material tests use)."""
    service.store.add_input(
        project["id"], filename="legacy.txt", input_type="observations",
        period="October 2026", source="coach", historical=False,
        status="washed", refusal_reasons=[],
        washed_text="Health note: the clinic phone line for medication "
                    "questions is (831) 555-0142, noted at intake.",
        map_id=None, trace={},
        restrictions_json='{"v": 1, "provenance": "established",'
                          ' "constraints": [], "via": null}')


def _discussion_records(service, project_id):
    return [r["record"] for r in
            service.store.list_dispatch_resolutions(project_id)
            if r["kind"] == "discussion"]


# -- the wedge: a generated reply must not re-trip the gate ---------------------

def test_generated_reply_in_history_does_not_wedge_discussion(tmp_path):
    model = ScriptedModel([TRIPPING_REPLY, CLEAN_REPLY])
    service = _service(tmp_path, model)
    project = _project(service)
    first = service.discuss(USER, project["id"], "What does the report say?")
    assert first["reply"] == TRIPPING_REPLY
    # The tripping reply is now IN the history. Pre-fix, the next
    # turn's exact-payload assertions refuse on the assistant's own
    # generated shapes and the project wedges permanently.
    second = service.discuss(USER, project["id"], "I confirm the token mapping")
    assert second["reply"] == CLEAN_REPLY
    assert len(model.prompts) == 2, "both turns were dispatched"
    records = _discussion_records(service, project["id"])
    assert [r["outcome"] for r in records] == ["dispatched", "dispatched"]
    # The record is honest about the assertion's provenance scope.
    assert records[-1]["assertion_count"] == 0
    assert records[-1]["assertion_scope"] == "provenance_scoped"


def test_retry_unwedges_a_project_wedged_by_a_stored_reply(tmp_path):
    """A project already carrying a tripping stored assistant reply
    (the founder's live state) recovers through retry_discussion —
    the founder's saved message is answered, not re-captured."""
    model = ScriptedModel([CLEAN_REPLY])
    service = _service(tmp_path, model)
    project = _project(service)
    # Seed the wedged state directly: a stored generated reply with
    # the tripping shapes, then the founder's unanswered message.
    service.store.add_message(
        project["id"], role="system", washed_text=TRIPPING_REPLY)
    service.store.add_message(
        project["id"], role="founder",
        washed_text="I confirm the token mapping")
    result = service.retry_discussion(USER, project["id"])
    assert result["reply"] == CLEAN_REPLY
    assert len(model.prompts) == 1
    stored = service.store.list_messages(project["id"])
    assert [m["role"] for m in stored] == ["system", "founder", "system"]


def test_founder_message_phone_is_washed_at_capture(tmp_path):
    """Founder turns are captured material: the wash tokenizes a
    phone number before storage, so a founder message can never
    carry an uncovered shape into a later payload."""
    model = ScriptedModel([CLEAN_REPLY])
    service = _service(tmp_path, model)
    project = _project(service)
    result = service.discuss(
        USER, project["id"],
        "The clinic line is (831) 555-0142 for questions about the report.")
    assert result["reply"] == CLEAN_REPLY
    stored = service.store.list_messages(project["id"])
    assert "(831) 555-0142" not in stored[0]["washed_text"]
    assert "[[WASH_REF:phone:" in stored[0]["washed_text"]


# -- the captured-material guarantee is unchanged -------------------------------

def test_dirty_captured_material_still_refuses_discussion(tmp_path):
    model = ScriptedModel([CLEAN_REPLY])
    service = _service(tmp_path, model)
    project = _project(service)
    _plant_dirty_input(service, project)
    result = service.discuss(USER, project["id"], "What remains to establish?")
    assert result["reply"] is None
    assert result["captured"] is True
    assert "coverage_assertion:phone_shaped" in result["limitation"]
    assert model.prompts == [], "a refused dispatch must send nothing"
    records = _discussion_records(service, project["id"])
    assert records[-1]["outcome"] == "refused"
    assert ("coverage_assertion:phone_shaped"
            in records[-1]["refusal_reasons"])


def test_generated_reply_does_not_launder_a_captured_finding(tmp_path):
    """Both provenance classes in one payload: the assistant's
    tripping reply in the history AND dirty captured material. The
    scoping excuses only the generated text — the dispatch still
    refuses on the captured material's uncovered shape."""
    model = ScriptedModel([TRIPPING_REPLY])
    service = _service(tmp_path, model)
    project = _project(service)
    first = service.discuss(USER, project["id"], "What does the report say?")
    assert first["reply"] == TRIPPING_REPLY
    _plant_dirty_input(service, project)
    second = service.discuss(USER, project["id"], "And what remains?")
    assert second["reply"] is None
    assert "coverage_assertion:phone_shaped" in second["limitation"]
    assert len(model.prompts) == 1, "the second turn dispatched nothing"


# -- the generation path: no history carryover, exact-payload scope -------------

def test_generation_ignores_assistant_history_and_keeps_exact_scope(tmp_path):
    model = ScriptedModel([TRIPPING_REPLY])
    service = _service(tmp_path, model)
    project = _project(service)
    service.discuss(USER, project["id"], "What does the report say?")
    view = service.generate(USER, project["id"], "ILS")
    assert view["sections"]
    assert view["dispatch"]["outcome"] == "dispatched"
    # Generation payloads never compose assistant turns, and their
    # evaluations keep asserting the exact assembled payload.
    generation_prompts = [p for p in model.prompts
                          if "document-preparation assistant" not in p]
    assert generation_prompts
    assert all(TRIPPING_REPLY not in p for p in generation_prompts)
    records = [r["record"] for r in
               service.store.list_dispatch_resolutions(project["id"])
               if r["kind"] == "generation"]
    assert records and records[-1]["assertion_scope"] == "exact_payload"
