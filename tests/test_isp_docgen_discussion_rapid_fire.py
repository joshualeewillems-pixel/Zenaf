"""Discussion style: rapid-fire numbered questions.

Founder direction 2026-12-11 17:24 PT: the document-preparation
assistant's discussion replies were daunting — long dense messages
ending in compound "(a) ... and (b) ..." double questions. The
founder's direction: considerably less daunting and more
conversational; answers may be thorough, but QUESTIONS go rapid-fire
— open with the count in plain words ("after reviewing everything
there are five things that need to be resolved"), then (1 of 5),
the user's response, (2 of 5), and so on.

The change belongs in the instruction layer (DISCUSSION_INSTRUCTIONS
in service.py) — not in washing, dispatch or proposals. These tests
pin:

- the protocol's operative phrases are present VERBATIM in the
  composed discussion instructions (the count opener, the (n of N)
  label, the one-question rule, the no-compound rule, the re-count
  rule, the completion summary, the thoroughness carve-out, the
  conversational register);
- a stubbed multi-turn discussion shows the instructions discuss()
  actually sends ARE the composed protocol — the prompt handed to
  the model on every turn carries it, ahead of the material and the
  conversation history.

Behavioural compliance is the model's: these tests verify the
protocol is instructed and prompt-delivered, not that a live model
obeys it. (ALL fixtures SYNTHETIC.)
"""
from __future__ import annotations

import pytest

from local_ai.isp_docgen.service import (
    DISCUSSION_INSTRUCTIONS,
    DocGenService,
)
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


class ScriptedModel:
    """Discussion replies come from a script (one per discussion
    call, in order) and every prompt is recorded, so a test can show
    exactly what discuss() sent. Section prompts answer
    INSUFFICIENT, as a disciplined model with nothing to add does."""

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


# -- the protocol is in the composed instructions, verbatim ---------------------

#: The operative phrases of the founder's rapid-fire protocol, as
#: composed in DISCUSSION_INSTRUCTIONS. If the wording is ever
#: revised, revise it here too — these pins are what make the
#: founder's direction a tested property of the prompt, not a hope.
PROTOCOL_PHRASES = [
    # the section itself
    "HOW TO ASK QUESTIONS — ONE AT A TIME, NUMBERED",
    # the count opener, in plain words (the founder's own example)
    "After reviewing everything, there are five things that need to be resolved.",
    "ask exactly ONE question, labelled (1 of 5)",
    # one question per reply, labelled (n of N)
    "Ask one question per reply, labelled (n of N)",
    # no compound questions; none buried at the end of an analysis
    'Never combine two questions into one — no compound "(a) ... and (b) ..." questions',
    "never bury a question at the end of a long analysis",
    # acknowledge, then the next question; the sequence is tracked
    "briefly acknowledge the professional's previous answer, then ask the next numbered question",
    # re-count openly when the list changes
    "re-count openly",
    "That adds one — this is now (3 of 6)",
    # completion: say so, and summarise what was resolved
    "say plainly that the list is complete and briefly summarise what was resolved",
    # thoroughness is preserved for informing; the constraint is on asking
    "This protocol governs how you ASK, not how much you may say when informing",
    # conversational register
    "Keep the register plain, warm and conversational throughout",
]


@pytest.mark.parametrize("phrase", PROTOCOL_PHRASES)
def test_rapid_fire_protocol_is_in_the_discussion_instructions(phrase):
    assert phrase in DISCUSSION_INSTRUCTIONS


def test_governance_instructions_survive_the_style_change():
    """The style protocol rides ALONGSIDE the standing governance —
    honest identity and the standing refusals are still instructed,
    word for word where they were."""
    assert ("You are an interim document-preparation assistant — not a "
            "member of the Council") in DISCUSSION_INSTRUCTIONS
    assert "Never invent facts" in DISCUSSION_INSTRUCTIONS
    assert "decline what you must decline" in DISCUSSION_INSTRUCTIONS


# -- the composed prompt is what discuss() sends ---------------------------------

def test_discuss_sends_the_rapid_fire_protocol(tmp_path):
    """A stubbed multi-turn discussion: every prompt discuss() hands
    the model opens with the full composed instructions — protocol
    included — ahead of the material and the history."""
    model = ScriptedModel([
        "After reviewing everything, there are two things that need "
        "to be resolved. (1 of 2) Did the October sessions happen at "
        "the library, or somewhere else?",
        "Thanks — that's the library confirmed. (2 of 2) Was anyone "
        "else present at those sessions?",
    ])
    service = _service(tmp_path, model)
    project = _project(service)

    service.discuss(USER, project["id"], "What is still missing?")
    service.discuss(USER, project["id"], "The library.")

    discussion_prompts = [
        p for p in model.prompts if "document-preparation assistant" in p]
    assert len(discussion_prompts) == 2
    for prompt in discussion_prompts:
        # the composed instructions lead the prompt, verbatim
        assert prompt.startswith(DISCUSSION_INSTRUCTIONS)
        assert "(n of N)" in prompt
        assert "re-count openly" in prompt
    # and the second turn's prompt carries the history the model
    # counts the sequence from
    assert "The library." in discussion_prompts[1]
    assert "DISCUSSION SO FAR:" in discussion_prompts[1]
