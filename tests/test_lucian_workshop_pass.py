"""Lucian's Workshop pass — the kintsugi build (founder direction
2026-11-29 20:59 PT; build authorized 2026-11-30 under the
Standing Delegation Protocol).

Pins:

* The workshop block: composed for the ambassador on the workshop
  sheet — the amendment's framing (the break examined honestly
  before gold; the gold is the visitor's own words and choices;
  the visitor decides whether anything needs mending; a tap is
  not consent to mend) — and absent for other seats, other
  sheets, and no sheet. Capped at the subject block's 2,000
  chars, fenced as record data.
* Tentative population: workshop_focus validates against the
  closed kinds (the same three ids the frontend's workshopLogic
  carries — the two sets are pinned to each other by their
  suites), an invalid value is scrubbed before the message
  snapshot, a valid one rides the snapshot and the block's
  staged line.
* No record of the workshop's own is read and nothing is
  advertised: the block asserts no facts about the visitor and
  names only conversational capability. A subject the visitor
  carries in (2026-12-02 ruling) is named as an arrival here; its
  record itself rides the shared subject block, pinned in
  tests/test_subject_context_carriage.py.

Conventions mirror tests/test_palace_pass.py: ALICE = "u1". No
real model generation: service turns use a capturing fake
generate_fn.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from local_ai.conversation import workshop_room as WR
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore

ALICE = "u1"

WORKSHOP_CONTEXT = {"sheet_type": "lucian_workshop"}


@pytest.fixture()
def conv_store(tmp_path: Path):
    store = ConversationStore(db_path=tmp_path / "conv.db")
    yield store
    store.close()


# ---------------------------------------------------------------------------
# The closed focus set
# ---------------------------------------------------------------------------


def test_focus_validation_closed_set():
    assert WR.validated_workshop_focus("broken_bowl") == "broken_bowl"
    assert WR.validated_workshop_focus(" seamed_vessel ") == "seamed_vessel"
    assert WR.validated_workshop_focus("WHOLE_VESSEL") == "whole_vessel"
    # The tools are painted, not tappable — never valid foci.
    assert WR.validated_workshop_focus("loose_shards") is None
    assert WR.validated_workshop_focus("gold_dish") is None
    assert WR.validated_workshop_focus("brushes") is None
    # The Palace's kinds do not leak into the workshop's set.
    assert WR.validated_workshop_focus("vessel") is None
    assert WR.validated_workshop_focus("guest:ambassador") is None
    assert WR.validated_workshop_focus("../../../etc") is None
    assert WR.validated_workshop_focus("") is None
    assert WR.validated_workshop_focus(None) is None
    assert WR.validated_workshop_focus(42) is None


# ---------------------------------------------------------------------------
# The workshop block
# ---------------------------------------------------------------------------


def test_block_only_on_the_workshop_sheet():
    assert WR.build_workshop_state_context(ALICE, None) is None
    assert WR.build_workshop_state_context(ALICE, {}) is None
    assert WR.build_workshop_state_context(ALICE, {"sheet_type": "living_palace"}) is None
    assert WR.build_workshop_state_context("", WORKSHOP_CONTEXT) is None
    block = WR.build_workshop_state_context(ALICE, WORKSHOP_CONTEXT)
    assert block is not None
    assert block.startswith(WR.BEGIN_FENCE)
    assert block.endswith(WR.END_FENCE)


def test_block_carries_the_amendment_framing():
    block = WR.build_workshop_state_context(ALICE, WORKSHOP_CONTEXT)
    assert block is not None
    # Coach Mode reframed: the break examined honestly before gold.
    assert "examined honestly" in block
    # The gold rule: the visitor's own words; a seam filled with
    # his words instead of theirs is a failed mend.
    assert "the visitor's own words and choices" in block
    assert "failed mend" in block
    # Two Hands as corrected: he helps examine seams; the visitor
    # decides whether anything needs mending at all.
    assert "The visitor decides whether anything needs mending" in block
    # Turning the piece survives, renamed.
    assert "turned in the hands" in block
    # Disagreement preserved; no mend is a complete outcome.
    assert "choose no mend at all" in block
    # Capability honesty: only conversation is advertised.
    assert "What you can do here is converse" in block
    assert "no mending is performed or kept" in block


def test_block_names_a_carried_subjects_arrival():
    # Subject carriage (founder ruling 2026-12-02): a subject the
    # visitor brought in is named as an arrival — placed in
    # Lucian's attention, settling nothing, not consent to mend.
    block = WR.build_workshop_state_context(
        ALICE, {**WORKSHOP_CONTEXT, "entity_type": "task", "entity_id": "t-1"}
    )
    assert block is not None
    assert "brought a task with them to the bench" in block
    assert "not consent to mend" in block
    # An entity type outside the shared subject set names nothing,
    # and a type with no id names nothing.
    for extra in (
        {"entity_type": "garden_feature", "entity_id": "x"},
        {"entity_type": "task"},
        {"entity_id": "t-1"},
    ):
        plain = WR.build_workshop_state_context(ALICE, {**WORKSHOP_CONTEXT, **extra})
        assert plain is not None
        assert "brought a" not in plain


def test_block_cap_and_fences():
    block = WR.build_workshop_state_context(
        ALICE, {**WORKSHOP_CONTEXT, "workshop_focus": "broken_bowl"}
    )
    assert block is not None
    inner = block[len(WR.BEGIN_FENCE) + 1 : -len(WR.END_FENCE) - 1]
    assert len(inner) <= 2000


def test_block_focus_line_only_for_a_valid_focus():
    plain = WR.build_workshop_state_context(ALICE, WORKSHOP_CONTEXT)
    assert plain is not None
    assert "has just tapped" not in plain

    staged = WR.build_workshop_state_context(
        ALICE, {**WORKSHOP_CONTEXT, "workshop_focus": "seamed_vessel"}
    )
    assert staged is not None
    assert "tapped the vessel with the gold seam" in staged
    assert "not consent to mend" in staged
    assert "settles nothing" in staged

    invalid = WR.build_workshop_state_context(
        ALICE, {**WORKSHOP_CONTEXT, "workshop_focus": "gold_dish"}
    )
    assert invalid is not None
    assert "has just tapped" not in invalid


# ---------------------------------------------------------------------------
# Tentative population at the service seam
# ---------------------------------------------------------------------------


_turn_counter = {"n": 0}


def _turn(conv_store, user, arch_id, context, message, reply_text):
    seen: dict[str, str] = {}

    def _capture(prompt, **kw):
        seen["prompt"] = prompt
        return reply_text

    _turn_counter["n"] += 1
    svc = ConversationService(conv_store, generate_fn=_capture)
    result = svc.turn(
        user,
        arch_id,
        message,
        conversation_id=f"c-{arch_id}-{_turn_counter['n']}",
        context=context,
    )
    return result, seen.get("prompt", "")


def _user_contexts(store: ConversationStore, user: str, conversation_id: str):
    return [
        m.get("context") or {}
        for m in store.history(user, conversation_id)
        if m.get("role") == "user"
    ]


def test_service_scrubs_invalid_focus_before_snapshot(conv_store):
    result, _prompt = _turn(
        conv_store,
        ALICE,
        "ambassador",
        {**WORKSHOP_CONTEXT, "workshop_focus": "not-a-real-piece"},
        "Hello Lucian",
        "Hello.",
    )
    contexts = _user_contexts(conv_store, ALICE, result.conversation_id)
    assert contexts, "expected a persisted user message"
    assert "workshop_focus" not in contexts[-1]


def test_service_valid_focus_rides_snapshot_and_prompt(conv_store):
    result, prompt = _turn(
        conv_store,
        ALICE,
        "ambassador",
        {**WORKSHOP_CONTEXT, "workshop_focus": "broken_bowl"},
        "Look at this with me",
        "Of course.",
    )
    contexts = _user_contexts(conv_store, ALICE, result.conversation_id)
    assert contexts[-1].get("workshop_focus") == "broken_bowl"
    assert WR.BEGIN_FENCE in prompt
    assert "tapped the broken bowl" in prompt
    assert "not consent to mend" in prompt


def test_workshop_block_absent_for_other_seats_and_sheets(conv_store):
    # Another seat carrying the workshop sheet gets no block.
    _result, prompt = _turn(
        conv_store,
        ALICE,
        "guardian",
        {**WORKSHOP_CONTEXT, "workshop_focus": "broken_bowl"},
        "Hello Maeve",
        "Hello.",
    )
    assert WR.BEGIN_FENCE not in prompt

    # The ambassador off his sheet gets no block.
    _result, prompt = _turn(
        conv_store,
        ALICE,
        "ambassador",
        {"sheet_type": "talk", "workshop_focus": "broken_bowl"},
        "Hello Lucian",
        "Hello.",
    )
    assert WR.BEGIN_FENCE not in prompt
