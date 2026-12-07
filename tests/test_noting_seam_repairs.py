"""Noting seam repairs — diagnostics observability + symbolic citation.

Pins the two structural repairs to the V1 noting seam:

- Parse diagnostics are never silent: a malformed trailer is
  logged at the hand-off (the chalk carriage's discipline) and its
  count is stamped on the turn's generation manifest; a dropped
  objection citation is logged the same way.
- The objection citation is satisfiable from what the seat is
  shown: the delivered instruction teaches the symbolic citation
  (``CURRENT_MESSAGE_CITATION``), which the seam resolves
  deterministically to the current visitor message and validates
  exactly like an explicit id — the note lands as a held note with
  the real message as its evidence.

Every generation is a recorded output driven through the real
``ConversationService.turn`` (the test_noting_capture discipline) —
zero live model calls.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from local_ai.conversation.noting import (
    CURRENT_MESSAGE_CITATION,
    NOTING_INSTRUCTION,
    parse_noting_trailer,
)
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.narrative.noting import NotingCaptureWriter
from local_ai.narrative.store import NarrativeStore

USER = "u-noting-repair"
CONVO = "noting-repair-convo"
CHAMPION = "champion"
SERVICE_LOGGER = "local_ai.conversation.service"


# -- fixtures (the test_noting_capture shapes) ---------------------------------


class RecordedGen:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    def __call__(self, prompt, **kw):
        if kw.get("operation") == "conversation-thread-summary":
            return "Rolling summary of the thread."
        self.prompts.append(prompt)
        if self.outputs:
            return self.outputs.pop(0)
        return "Recorded reply with nothing left queued."


class FakeSink:
    def __init__(self):
        self.event_ids: dict[str, str] = {}

    def __call__(self, **kw):
        message_id = kw["payload"]["message_id"]
        event_id = f"evt-{message_id}"
        self.event_ids[message_id] = event_id
        return SimpleNamespace(id=event_id)


@pytest.fixture()
def conv_store(tmp_path):
    store = ConversationStore(db_path=tmp_path / "conv.db")
    yield store
    store.close()


@pytest.fixture()
def narrative_store(tmp_path):
    return NarrativeStore(tmp_path / "narrative.db")


@pytest.fixture()
def sink():
    return FakeSink()


@pytest.fixture()
def capture_on(monkeypatch):
    monkeypatch.setenv("ZENAF_NOTING_CAPTURE_SEATS", "champion")


def make_service(conv_store, gen, sink, narrative_store):
    writer = NotingCaptureWriter(
        narrative_store,
        event_resolver=lambda u, c, m: sink.event_ids.get(m),
    )
    return ConversationService(
        conv_store,
        generate_fn=gen,
        event_sink=sink,
        noting_writer=writer,
        # Consent-gated capture (2026-12-07): the harness visitor
        # holds steward-derivation consent.
        noting_consent_reader=lambda uid: uid == USER,
    )


def _manifest_flags(conv_store):
    hist = conv_store.history(USER, CONVO)
    voices = [m for m in hist if m["role"] == "voice"]
    assert voices, "expected a persisted voice message"
    manifest = voices[-1]["context"]["generation_manifest"]
    return manifest.get("flags") or {}


# -- the symbolic citation -------------------------------------------------------


def test_instruction_teaches_the_symbolic_citation():
    """The citation form the grammar accepts symbolically is the
    exact form the delivered instruction teaches — a seat following
    the instruction literally produces a survivable objection."""
    assert f"[[note:objection|{CURRENT_MESSAGE_CITATION}]]" in NOTING_INSTRUCTION


def test_parser_accepts_symbolic_citation():
    result = parse_noting_trailer(
        f"Reply.\n[[note:objection|{CURRENT_MESSAGE_CITATION}]]"
    )
    assert result.status == "ok"
    assert result.body == "Reply."
    assert [(n.kind, n.message_id) for n in result.notes] == [
        ("objection", CURRENT_MESSAGE_CITATION)
    ]


def test_symbolic_objection_lands_as_held_note(
    conv_store, narrative_store, sink, capture_on
):
    """The acceptance shape: a well-formed objection trailer that
    follows the delivered instruction lands as a held note, citing
    THIS turn's visitor message, with that message's turn event as
    its evidence."""
    gen = RecordedGen(
        [f"Answer.\n[[note:objection|{CURRENT_MESSAGE_CITATION}]]"]
    )
    svc = make_service(conv_store, gen, sink, narrative_store)
    result = svc.turn(
        USER, CHAMPION, "That is not what I said.", conversation_id=CONVO
    )
    assert result.reply.reply == "Answer."

    held = narrative_store.held_notes_for(USER)
    objections = [h for h in held if h["kind"] == "objection"]
    assert len(objections) == 1
    assert objections[0]["cited_message_id"] == result.user_message["id"]
    assert objections[0]["evidence_ref_kind"] == "event"
    assert objections[0]["evidence_ref_id"] == f"evt-{result.user_message['id']}"


# -- diagnostics are never silent -------------------------------------------------


def test_malformed_trailer_logs_diagnostic_and_stamps_manifest(
    conv_store, narrative_store, sink, capture_on, caplog
):
    """A malformed note attempt produces no note — and is
    observable twice over: the log line at the hand-off and the
    diagnostics count on the turn's generation manifest."""
    gen = RecordedGen(["Answer.\n[[note:recognition|unterminated"])
    svc = make_service(conv_store, gen, sink, narrative_store)
    with caplog.at_level(logging.INFO, logger=SERVICE_LOGGER):
        result = svc.turn(USER, CHAMPION, "Tell me.", conversation_id=CONVO)

    assert result.reply.reply == "Answer."
    assert narrative_store.held_notes_for(USER, include_expired=True) == []
    noting_logs = [
        r.getMessage()
        for r in caplog.records
        if r.name == SERVICE_LOGGER and "noting seam" in r.getMessage()
    ]
    assert any("drop: unterminated note span" in m for m in noting_logs)
    flags = _manifest_flags(conv_store)
    assert flags.get("noting_capture") is True
    assert flags.get("noting_diagnostics") == 1


def test_unresolvable_citation_drops_observably(
    conv_store, narrative_store, sink, capture_on, caplog
):
    """A well-shaped citation to a message that does not exist
    still drops — but the drop is logged, not silent."""
    gen = RecordedGen(["Answer.\n[[note:objection|deadbeefdeadbeef]]"])
    svc = make_service(conv_store, gen, sink, narrative_store)
    with caplog.at_level(logging.INFO, logger=SERVICE_LOGGER):
        svc.turn(USER, CHAMPION, "Tell me.", conversation_id=CONVO)

    assert narrative_store.held_notes_for(USER, include_expired=True) == []
    noting_logs = [
        r.getMessage()
        for r in caplog.records
        if r.name == SERVICE_LOGGER and "noting seam" in r.getMessage()
    ]
    assert any(
        "drop: objection citation did not resolve" in m for m in noting_logs
    )


def test_clean_recognition_turn_stamps_no_diagnostics(
    conv_store, narrative_store, sink, capture_on, caplog
):
    """The discipline cuts both ways: a clean turn's manifest
    carries no diagnostics stamp and no noting-seam log line — the
    observability appears only when something was dropped. The
    recognition itself lands exactly as before the repairs."""
    gen = RecordedGen(["Answer.\n[[note:recognition|A recognition formed]]"])
    svc = make_service(conv_store, gen, sink, narrative_store)
    with caplog.at_level(logging.INFO, logger=SERVICE_LOGGER):
        svc.turn(USER, CHAMPION, "Tell me.", conversation_id=CONVO)

    held = narrative_store.held_notes_for(USER)
    assert [h["statement"] for h in held] == ["A recognition formed"]
    flags = _manifest_flags(conv_store)
    assert flags.get("noting_capture") is True
    assert "noting_diagnostics" not in flags
    assert not [
        r
        for r in caplog.records
        if r.name == SERVICE_LOGGER and "noting seam" in r.getMessage()
    ]
