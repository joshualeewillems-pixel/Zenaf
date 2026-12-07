"""Natural resolution — Rest / Release / Continue, shared by all seats.

Reconciliation audit Domain 2 F1 (consensus plan Tranche 2): the full
Rest / Release / Continue doctrine previously existed only inside the
Weaver's (Aria's) first-meeting fellowship reference; the shared
doctrine the other six seats draw from lacked it, and the Bear's
(Maeve's) partial Talk-form version was withheld from meetings — five
seats carried the doctrine in neither path.

What this pins:

- The full doctrine text lives in ONE constant,
  _NATURAL_RESOLUTION_DOCTRINE, extracted verbatim from the Weaver's
  shipped reference (founder doctrine 2026-11-05: Fellowship-wide,
  shared conversational law, no manufactured continuation).
- _FELLOWSHIP_SHARED_DOCTRINE carries it, so the first-meeting
  fellowship reference of every non-Weaver seat includes it.
- The Weaver's own reference still carries it, whole — hers is
  composed from the same constant and is unchanged in substance.
- Maeve's MEETING path includes it: both live generation paths of
  her first meeting (turn frame and engage frame, assembled through
  reply.build_voice_prompt with her definition's fellowship
  reference, exactly as the meeting runtime builds them) carry the
  full doctrine — it is no longer withheld from her meetings.

No model calls anywhere. Deterministic prompt inspection only.
"""

from __future__ import annotations

from local_ai.conversation import encounter as ENC
from local_ai.conversation.encounter import EncounterRuntime, EncounterState
from local_ai.conversation.reply import build_voice_prompt
from local_ai.council import meetings as MT

DOCTRINE = ENC._NATURAL_RESOLUTION_DOCTRINE

#: Every seat's first-meeting definition, by archetype id (the
#: test_weaver_fellowship_reference pattern: the staged Mentor /
#: Ambassador / Skeptic scripts are the module constants).
_ALL_SCRIPTS = {
    "conductor": MT.get_script("conductor", 1),
    "champion": MT.get_script("champion", 1),
    "guardian": MT.get_script("guardian", 1),
    "maverick": MT.get_script("maverick", 1),
    "mentor": MT.MENTOR_FIRST_MEETING,
    "ambassador": MT.AMBASSADOR_FIRST_MEETING,
    "skeptic": MT.SKEPTIC_FIRST_MEETING,
}

_NON_WEAVER = tuple(seat for seat in _ALL_SCRIPTS if seat != "conductor")


def test_doctrine_constant_carries_the_full_three_moves():
    for required in (
        "Conversational rest — how an encounter rests without ending",
        "a resting point permits resolution, it does not require departure",
        "Rest — acknowledge what has emerged and allow it to stand, "
        "without a new question",
        "Release — offer a natural close in your own words",
        "introduce no new obligation",
        "Continue — follow a genuinely interesting or unresolved thread",
        "without manufacturing a need for another answer",
        "Never interrogate an answer the visitor has already established",
        "manufacture uncertainty merely to keep talking",
        "momentum alone is never a reason",
        "simply to let an insight stand",
    ):
        assert required in DOCTRINE, required


def test_shared_doctrine_carries_natural_resolution_once():
    assert ENC._FELLOWSHIP_SHARED_DOCTRINE.count(DOCTRINE) == 1


def test_every_non_weaver_seat_holds_the_doctrine():
    for seat in _NON_WEAVER:
        definition = ENC.get_definition(_ALL_SCRIPTS[seat])
        assert definition.fellowship_reference.count(DOCTRINE) == 1, seat


def test_weaver_reference_still_carries_the_doctrine_whole():
    definition = ENC.get_definition(_ALL_SCRIPTS["conductor"])
    assert definition.fellowship_reference.count(DOCTRINE) == 1
    # Her ceremonial-completion invitation still follows the rest
    # paragraph, separate from it, as shipped.
    ref = definition.fellowship_reference
    assert ref.index(DOCTRINE) < ref.index("Ceremonial completion")


def test_maeve_meeting_path_carries_the_doctrine():
    # Maeve (the Bear, guardian): assemble both live meeting
    # generation paths exactly as the runtime builds them — the
    # doctrine must be present in the assembled prompts, not only
    # in the definition field.
    definition = ENC.build_guardian_k1_definition(MT.GUARDIAN_FIRST_MEETING)
    assert DOCTRINE in definition.fellowship_reference
    rt = EncounterRuntime(definition)
    engage_frame = rt._engage_frame()
    turn_frame, _cue = rt._turn_frame(EncounterState(), "What must be protected here?")
    for frame in (engage_frame, turn_frame):
        lines, _ = build_voice_prompt(
            "u1", "guardian", "What must be protected here?", [],
            mode="base", canonical=False,
            extra_instructions=frame,
            fellowship_reference=definition.fellowship_reference,
        )
        assert DOCTRINE in "\n".join(lines)
