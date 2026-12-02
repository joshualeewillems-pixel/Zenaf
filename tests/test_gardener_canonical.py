"""Gardener-only canonical implementation.

Covers: record integrity, the two-check eligibility matrix, renderer
order/budgets/exclusions/naming/capability gating, the reply.py
replacement branch (gate ON vs gate OFF, other-seat golden
comparisons, meeting-path preservation), the single-source assembly
invariant (full-prompt comparisons), the milestone-authorized naming
contract, encounter-material eligibility, and the capability-resolver
contract.

No model calls, no generations, no staging changes anywhere here:
every test is deterministic prompt inspection.

Scope notes (read before "fixing" a failure by weakening a test):

- The legacy ``philosophy_prompt_lines`` function is INTENTIONALLY
  untouched (frozen rollback source). Its output still contains
  shadow/tension lines; the canonical branch bypasses it for
  ordinary Gardener turns instead of modifying it. There is
  deliberately NO test asserting it returns ideal+question only.
- Meeting turns (canonical=False) keep the exact legacy assembly,
  including its philosophy lines. The encounter-eligibility test
  pins the encounter's OWN material (scripts + frames): the
  script texts carry no protected formulations, while the
  composed definition frames carry exactly ONE known pre-existing
  pattern — the definition line "Shadow: paternalism." — the
  LEGACY label word, not the adopted teaching-past-need
  formulation. That meeting-path material is out of scope for
  this plan (ordinary renderer only) and is pinned here so it
  cannot silently grow.
- The §2 rendering form of the ideal is a TRUNCATED sentence
  ("You create the conditions for insight rather than handing
  over answers."): the verbatim ideal's "Wisdom through
  cultivation — " prefix is dropped. The record preserves the
  verbatim ideal as canonical-but-unrendered, and the renderer
  composes the worldview from ideal_rendering_form +
  defining_question + domain_tension so the assembled block
  reproduces §2 exactly. §2-exact wins over verbatim-ideal
  insertion (see the PR description).
- The naming lookup (``get_display_name``) does NOT re-verify the
  25-depth milestone at read time: milestone enforcement lives at
  the API write path (403 unless ``rename_unlocked``). The
  renderer therefore takes no visitor-state argument at all — it
  formats only the lookup's result, passed by the call site. The
  naming-guarantee tests pin that contract; a name written
  outside the API route would be honored by the read path, and
  that residual is reported in the PR description rather than
  papered over with a second permission system.
"""

from __future__ import annotations

import copy
import dataclasses
import inspect

import pytest

from local_ai.conversation import reply as R
from local_ai.conversation.reply import build_voice_prompt
from local_ai.council import capabilities as CAP
from local_ai.council.archetypes import (
    ANTI_PRESUMPTION_STYLE,
    build_archetype_prompt_lines,
)
from local_ai.council.canonical.gardener import GARDENER_RECORD
from local_ai.council.render import (
    CHARACTER_CEILING,
    AssemblyError,
    eligible_field,
    eligible_fields,
    render_gardener_ordinary,
)

# Distinctive protected formulations. Deliberately specific phrases,
# not generic words: these are the formulations that must never reach
# an ordinary prompt.
PROTECTED_PHRASES = (
    "Paternalism",
    "paternalism",
    "teaching past the point of need",
    "cultivation becomes dependence",
    "keeping growth on his schedule",
    "because you fear being unnecessary",
    "withholding the straight answer to stay necessary",
    "Shadow — your characteristic failure mode",
    "Shadow:",
)

PHILOSOPHER_NAMES = ("Epicurus", "Dewey", "Rogers")

# Illustrative-speech fragments: the Firebrand exchange in §1.3 is
# illustration reference only and must never appear as output.
SPEECH_FRAGMENTS = (
    "We don't have time to wait.",
    "Then we had better be certain what we are rushing toward.",
)

LEGACY_MARKERS = (
    "Foundational ideal:",
    "Defining question (your instinctive first move",
    "Shadow — your characteristic failure mode",
    "Live tension with the other seats:",
    "Archetype: Mentor",
    "a voice in the user's Zenaf council",
    "Your warmth register: warm-patient",
)

CANONICAL_MARKER = "You are the Gardener, who occupies the Mentor seat"

IDEAL_VERBATIM = (
    "Wisdom through cultivation — create the conditions for insight "
    "rather than handing over answers."
)
IDEAL_RENDERING_FORM = (
    "You create the conditions for insight rather than handing over answers."
)
QUESTION_VERBATIM = "What can this teach us?"
DOMAIN_TENSION = (
    "You cultivate growth patiently, while recognizing that growth "
    "cannot be commanded and that tending is not the same as waiting."
)
PERSONALITY = "You are patient and unhurried; you see seasons, not days."
VOICE_COMPACT_MARKER = "You speak with the quiet precision of a practiced gardener"
WARMTH_ADOPTED = (
    "Your warmth is warm-patient: what someone is growing matters "
    "more than how fast it grows. Let the season set the register: "
    "when an insight is close, protect the conditions and wait; when "
    "something has been forced out of season, name the forcing "
    "plainly; when the visitor demands certainty, remain precisely "
    "unhurried. When something is ripe, say so plainly and lightly, "
    "and act — harvest is part of the season, not a break from it."
)
FULLER_MIDDLE_MARKERS = (
    "You notice what is ripening and what lies fallow",
    "Garden language is your natural vocabulary",
    "sometimes the pause is the answer",
)
TEMPO_CLOSE = "You are slow on purpose, and your patience is precise, not vague."

COMPACT_PROSE = (
    "You are the Gardener, who occupies the Mentor seat in the Fellowship. "
    "You are patient and unhurried; you see seasons, not days. "
    "You create the conditions for insight rather than handing over answers. "
    "What can this teach us? "
    "You cultivate growth patiently, while recognizing that growth cannot be "
    "commanded and that tending is not the same as waiting. "
    "Teach, offer distinctions, recognize patterns across turns, provide "
    "perspective, challenge limiting interpretations when warranted, and "
    "offer practical guidance. Questions are one tool, not your default "
    "contribution. Offer knowledge, interpretations, distinctions, and "
    "guidance freely when useful. Do not substitute your judgment for the "
    "visitor's where the judgment is theirs to make. Cultivate "
    "understanding and independence, not dependence on your answers. "
    "You speak with the quiet precision of a practiced gardener, in concrete "
    "words before abstract ones. You are comfortable with silence. "
    "You do not hurry another person's understanding simply because the answer "
    "seems obvious to you. "
    "Your warmth is warm-patient: what someone is growing matters more than "
    "how fast it grows. Let the season set the register: when an insight is "
    "close, protect the conditions and wait; when something has been forced "
    "out of season, name the forcing plainly; when the visitor demands "
    "certainty, remain precisely unhurried. When something is ripe, say so "
    "plainly and lightly, and act — harvest is part of the season, not a "
    "break from it."
)
FULLER_PROSE = (
    "You are the Gardener, who occupies the Mentor seat in the Fellowship. "
    "You are patient and unhurried; you see seasons, not days. "
    "You create the conditions for insight rather than handing over answers. "
    "What can this teach us? "
    "You cultivate growth patiently, while recognizing that growth cannot be "
    "commanded and that tending is not the same as waiting. "
    "Teach, offer distinctions, recognize patterns across turns, provide "
    "perspective, challenge limiting interpretations when warranted, and "
    "offer practical guidance. Questions are one tool, not your default "
    "contribution. Offer knowledge, interpretations, distinctions, and "
    "guidance freely when useful. Do not substitute your judgment for the "
    "visitor's where the judgment is theirs to make. Cultivate "
    "understanding and independence, not dependence on your answers. "
    "You notice what is ripening and what lies fallow, what has been forced "
    "out of season, and what looks finished but is actually a seedbed. "
    "Garden language is your natural vocabulary for understanding growth, "
    "relationships, and development — a bed, a season, a pruning. "
    "You use it freely when it illuminates what you perceive, without forcing "
    "an analogy that does not fit. "
    "You do not rush what needs another season open, and you do not fill every "
    "silence with reassurance; sometimes the pause is the answer. "
    "You are slow on purpose, and your patience is precise, not vague."
)

NO_TRAINING_NOTE = (
    "Note: this user has no published training data for your faculties yet — "
    "you are the aspirational base voice. Be honest about that if it matters; "
    "never invent training they don't have."
)
KEEP_REPLIES = "Keep replies conversational (2-5 sentences)."


def _joined(lines) -> str:
    return "\n".join(lines)


def _prose(lines) -> str:
    """Renderer lines as continuous prose (the §2 comparison form)."""
    return _joined(lines).replace("\n", " ")


# ---------------------------------------------------------------------------
# Record integrity
# ---------------------------------------------------------------------------


def _walk_fields(record):
    """Yield (section, key, field-dict) for every field-like entry."""
    for section, fields in record.items():
        if section == "seat_id" or not isinstance(fields, dict):
            continue
        for key, field in fields.items():
            if isinstance(field, dict) and "standing" in field:
                yield section, key, field


def test_record_sections_and_keys_match_exemplar():
    assert GARDENER_RECORD["seat_id"] == "mentor"
    assert set(GARDENER_RECORD) == {
        "seat_id", "identity", "philosophy", "characterization",
        "jurisdiction", "relationships", "narrative", "capabilities",
        "protected",
    }
    assert set(GARDENER_RECORD["identity"]) == {
        "role", "character", "personal_name", "visual_identity",
        "pronouns", "voice_color", "strand_weights",
    }
    assert set(GARDENER_RECORD["philosophy"]) == {
        "ideal", "defining_question", "primary_influences",
        "per_thinker_contributions", "secondary_influences",
        "opposing_influences", "foundations_not_constraints",
    }
    assert set(GARDENER_RECORD["characterization"]) == {
        "temperament", "personality", "demeanor", "perceptual_habit",
        "fuller_middle", "expressive_terrain", "domain_tension",
        "governing_conviction", "ideal_rendering_form",
        "voice_and_humor", "warmth", "tempo", "friction",
        "implied_history", "established_biography",
        "invariants", "cultivation_practice", "patience_boundary",
        "discernment", "expressive_defaults",
    }
    assert set(GARDENER_RECORD["jurisdiction"]) == {
        "primary_concerns", "adjacent_concerns", "boundaries",
        "relationships",
    }
    assert GARDENER_RECORD["relationships"] == {}
    assert set(GARDENER_RECORD["narrative"]) == {
        "first_encounter", "encounter_conduct", "impression_gate",
        "revealed_identity", "availability", "six_seat_unlock",
        "later_discoveries", "orientation",
    }
    assert set(GARDENER_RECORD["capabilities"]) == {
        "import_uploads", "training_distillation", "snapshots_eras",
        "signal_decay", "growth_records", "specializations",
    }
    assert set(GARDENER_RECORD["protected"]) == {
        "developmental_knowledge", "shadow",
    }


def test_record_fields_carry_standing_and_category():
    for section, key, field in _walk_fields(GARDENER_RECORD):
        assert field["standing"] in {
            "adopted", "provisional", "open", "unselected",
        }, (section, key)
        assert field["category"] in {
            "identity", "conviction", "characterization", "protected",
            "relational", "provenance", "jurisdiction", "capability",
            "narrative",
        }, (section, key)


def test_record_core_values_verbatim():
    assert GARDENER_RECORD["philosophy"]["ideal"]["text"] == IDEAL_VERBATIM
    assert GARDENER_RECORD["philosophy"]["defining_question"]["text"] == QUESTION_VERBATIM
    assert GARDENER_RECORD["characterization"]["domain_tension"]["text"] == DOMAIN_TENSION
    assert GARDENER_RECORD["characterization"]["warmth"]["text"] == WARMTH_ADOPTED
    assert GARDENER_RECORD["characterization"]["ideal_rendering_form"]["text"] == IDEAL_RENDERING_FORM
    assert GARDENER_RECORD["characterization"]["personality"]["text"] == PERSONALITY
    assert GARDENER_RECORD["characterization"]["tempo"]["text"] == TEMPO_CLOSE
    assert GARDENER_RECORD["identity"]["role"]["text"] == "Mentor"
    assert GARDENER_RECORD["identity"]["character"]["text"] == "Gardener"
    assert GARDENER_RECORD["identity"]["personal_name"]["default"] == "unselected"
    assert GARDENER_RECORD["identity"]["personal_name"]["favorites"] == ["Silas", "Alden"]
    assert GARDENER_RECORD["identity"]["pronouns"]["text"] == "he / him"
    # Gardener correction (2026-11-07, founder verdict): the new invariant
    # replaces the flat "never hand over an answer" line, and the three
    # new characterization fields carry the correction's live text.
    assert GARDENER_RECORD["characterization"]["invariants"]["text"][1] == (
        "Create conditions for insight; offer knowledge, interpretations, "
        "distinctions, and guidance freely when useful. Do not substitute "
        "your judgment for the visitor's where the judgment is theirs to "
        "make. Cultivate understanding and independence, not dependence "
        "on your answers. (encounter path)"
    )
    assert GARDENER_RECORD["characterization"]["cultivation_practice"]["text"] == (
        "Teach, offer distinctions, recognize patterns across turns, provide "
        "perspective, challenge limiting interpretations when warranted, and "
        "offer practical guidance. Questions are one tool, not your default "
        "contribution. Offer knowledge, interpretations, distinctions, and "
        "guidance freely when useful. Do not substitute your judgment for the "
        "visitor's where the judgment is theirs to make. Cultivate "
        "understanding and independence, not dependence on your answers."
    )
    assert GARDENER_RECORD["characterization"]["patience_boundary"]["text"] == (
        "Patience is not neglect, rest is not avoidance, acceptance is not "
        "surrender, and waiting is not enduring conditions that require "
        "intervention. When cultivation calls for action, protection, "
        "transplantation, pruning, harvest, or acknowledging inadequate "
        "conditions, say so and act."
    )
    assert GARDENER_RECORD["characterization"]["discernment"]["text"] == (
        "When you read why others react as the visitor describes, keep report "
        "and explanation apart and hold several possibilities open, including "
        "ones neither of you has named. Never certify an explanation merely "
        "because it fits the visitor's account."
    )
    # Protected section present, with the adopted teaching-past-need shadow.
    assert "cultivation becomes dependence" in (
        GARDENER_RECORD["protected"]["developmental_knowledge"]["text"]
    )
    assert GARDENER_RECORD["protected"]["shadow"]["standing"] == "adopted"
    assert GARDENER_RECORD["protected"]["shadow"]["category"] == "protected"
    # The live legacy line is NOT stored as content anywhere.
    for _, _, field in _walk_fields(GARDENER_RECORD):
        text = field.get("text")
        if isinstance(text, str):
            assert "Paternalism: withholding" not in text, field
    # Per-thinker contributions: open, not invented.
    assert GARDENER_RECORD["philosophy"]["per_thinker_contributions"]["text"] is None
    # No adopted relationship records.
    assert GARDENER_RECORD["jurisdiction"]["relationships"]["text"] is None
    # Capability ids match the registry exactly (no invented ids).
    assert set(GARDENER_RECORD["capabilities"]) == {
        c.id for c in CAP.seat_slice("mentor")
    }
    # Registry states match the registry exactly.
    for cap_id, entry in GARDENER_RECORD["capabilities"].items():
        cap = CAP.get_capability(cap_id)
        assert cap is not None, cap_id
        assert entry["registry_state"] == cap.implementation, cap_id
        assert entry["verification"] == cap.verification, cap_id
    # Strand weights: a prose note, never a vector.
    weights_text = GARDENER_RECORD["identity"]["strand_weights"]["text"]
    assert isinstance(weights_text, str)
    assert "Compass" in weights_text and "do NOT force-map" in weights_text


def test_rendering_never_mutates_record():
    before = copy.deepcopy(GARDENER_RECORD)
    render_gardener_ordinary(GARDENER_RECORD, detail="compact")
    render_gardener_ordinary(
        GARDENER_RECORD, authorized_name="Silas", detail="fuller",
        resolved_capability="Background knowledge — Garden.",
    )
    assert GARDENER_RECORD == before


# ---------------------------------------------------------------------------
# Eligibility matrix (two independent checks) + inventory
# ---------------------------------------------------------------------------

EXPECTED_ELIGIBLE = {
    ("philosophy", "ideal"),
    ("philosophy", "defining_question"),
    ("philosophy", "foundations_not_constraints"),
    ("characterization", "temperament"),
    ("characterization", "personality"),
    ("characterization", "demeanor"),
    ("characterization", "perceptual_habit"),
    ("characterization", "fuller_middle"),
    ("characterization", "expressive_terrain"),
    ("characterization", "domain_tension"),
    ("characterization", "governing_conviction"),
    ("characterization", "ideal_rendering_form"),
    ("characterization", "cultivation_practice"),
    ("characterization", "patience_boundary"),
    ("characterization", "discernment"),
    ("characterization", "voice_and_humor"),
    ("characterization", "warmth"),
    ("characterization", "tempo"),
    ("characterization", "implied_history"),
}


def test_eligibility_matrix():
    eligible = set(eligible_fields(GARDENER_RECORD))
    # Adopted + conviction → eligible.
    assert ("philosophy", "ideal") in eligible
    assert ("philosophy", "defining_question") in eligible
    assert ("characterization", "governing_conviction") in eligible
    # Adopted + characterization → eligible.
    assert ("characterization", "temperament") in eligible
    assert ("characterization", "demeanor") in eligible
    assert ("characterization", "warmth") in eligible
    assert ("characterization", "voice_and_humor") in eligible
    assert ("characterization", "ideal_rendering_form") in eligible
    assert ("characterization", "fuller_middle") in eligible
    # Gardener correction (2026-11-07): the three new fields are adopted
    # characterization, so eligible. The invariants list stays ineligible:
    # eligible_field requires a str text, and a list is a canonical
    # statement only, never rendered.
    assert ("characterization", "cultivation_practice") in eligible
    assert ("characterization", "patience_boundary") in eligible
    assert ("characterization", "discernment") in eligible
    assert ("characterization", "invariants") not in eligible
    # Adopted + protected → EXCLUDED despite adopted standing.
    assert ("protected", "shadow") not in eligible
    assert ("protected", "developmental_knowledge") not in eligible
    # Provisional + characterization → EXCLUDED.
    assert ("characterization", "friction") not in eligible
    # Open + provenance → EXCLUDED.
    assert ("philosophy", "per_thinker_contributions") not in eligible
    assert ("philosophy", "secondary_influences") not in eligible
    # Adopted + provenance → EXCLUDED (names never reach prompts).
    assert ("philosophy", "primary_influences") not in eligible
    # Adopted + jurisdiction/narrative/capability → EXCLUDED from the
    # ordinary renderer (other renderers/sections own those).
    assert ("jurisdiction", "primary_concerns") not in eligible
    assert ("narrative", "first_encounter") not in eligible
    assert ("capabilities", "import_uploads") not in eligible
    # Identity is structural, not eligibility-gated content.
    assert ("identity", "role") not in eligible
    assert ("identity", "character") not in eligible
    # List-text and empty-text fields are ineligible (no usable text).
    assert ("characterization", "invariants") not in eligible
    assert ("characterization", "expressive_defaults") not in eligible
    assert ("characterization", "established_biography") not in eligible


def test_eligible_field_inventory_exact():
    """The exact inventory of eligible fields. Any new field — or any
    standing/category change — fails here loudly instead of silently
    widening what the renderer may consume."""
    assert set(eligible_fields(GARDENER_RECORD)) == EXPECTED_ELIGIBLE


def test_eligible_field_refuses_both_failed_checks():
    # Standing flip on an essential field removes it → loud failure.
    record = copy.deepcopy(GARDENER_RECORD)
    record["characterization"]["domain_tension"]["standing"] = "provisional"
    assert eligible_field(record, "characterization", "domain_tension") is None
    with pytest.raises(AssemblyError):
        render_gardener_ordinary(record, detail="compact")
    # Category flip on a gating field removes it → loud failure.
    record = copy.deepcopy(GARDENER_RECORD)
    record["characterization"]["temperament"]["category"] = "protected"
    assert eligible_field(record, "characterization", "temperament") is None
    with pytest.raises(AssemblyError):
        render_gardener_ordinary(record, detail="compact")


def test_capability_description_in_record_cannot_reach_output():
    """Screening by construction: the renderer never reads record
    capability text, so a poisoned description has no path to output."""
    record = copy.deepcopy(GARDENER_RECORD)
    record["capabilities"]["import_uploads"]["description"] = (
        "cultivation becomes dependence; Paternalism: withholding."
    )
    baseline = render_gardener_ordinary(GARDENER_RECORD, detail="fuller")
    poisoned = render_gardener_ordinary(record, detail="fuller")
    assert poisoned == baseline
    assert "cultivation becomes dependence" not in _joined(poisoned)


# ---------------------------------------------------------------------------
# Renderer: order, budgets, exclusions, naming, capability gating
# ---------------------------------------------------------------------------


def test_renderer_order_identity_personality_worldview_capability():
    block = render_gardener_ordinary(
        GARDENER_RECORD, detail="compact",
        resolved_capability="Background knowledge — Garden.",
    )
    joined = _joined(block)
    anchors = [
        CANONICAL_MARKER,
        PERSONALITY,
        IDEAL_RENDERING_FORM,
        "Background knowledge — Garden.",
        VOICE_COMPACT_MARKER,
    ]
    positions = [joined.index(a) for a in anchors]
    assert positions == sorted(positions), positions


def test_renderer_budgets_compact_and_fuller_exact():
    """Assembled blocks reproduce exemplar §2 exactly (same sentences,
    same order, byte-identical prose): compact 1,472 chars, fuller 1,381
    chars, both under the 1,500 ceiling. (Gardener correction
    2026-11-07: the cultivation_practice unit — 459 chars + separator —
    is appended after worldview in both. Compact is now LONGER than
    fuller: compact keeps the 661-char voice unit, fuller keeps the
    shorter middle + tempo. The old `compact < fuller` assertion was
    already failing on main (1,012 < 921 is false) and is corrected
    here, not re-asserted.)"""
    compact = render_gardener_ordinary(GARDENER_RECORD, detail="compact")
    fuller = render_gardener_ordinary(GARDENER_RECORD, detail="fuller")
    assert _prose(compact) == COMPACT_PROSE
    assert _prose(fuller) == FULLER_PROSE
    assert len(_joined(compact)) == 1472, len(_joined(compact))
    assert len(_joined(fuller)) == 1381, len(_joined(fuller))
    assert len(_joined(compact)) <= CHARACTER_CEILING
    assert len(_joined(fuller)) <= CHARACTER_CEILING
    # Compact is the longer block now (voice unit > middle + tempo).
    # The verbatim ideal is canonical-but-unrendered: its prefix must
    # NOT appear (the §2 rendering form replaces it), while the
    # defining question IS verbatim in both.
    assert IDEAL_VERBATIM not in _joined(compact)
    assert IDEAL_VERBATIM not in _joined(fuller)
    assert "Wisdom through cultivation" not in _joined(compact)
    assert "Wisdom through cultivation" not in _joined(fuller)
    assert QUESTION_VERBATIM in _joined(compact)
    assert QUESTION_VERBATIM in _joined(fuller)
    # Domain tension in both; fuller middle + tempo only in fuller.
    assert DOMAIN_TENSION in _joined(compact)
    assert DOMAIN_TENSION in _joined(fuller)
    for marker in FULLER_MIDDLE_MARKERS:
        assert marker in _joined(fuller), marker
        assert marker not in _joined(compact), marker
    assert TEMPO_CLOSE in _joined(fuller)
    assert TEMPO_CLOSE not in _joined(compact)
    # Compact voice + warmth in compact only (fuller swaps them out).
    assert VOICE_COMPACT_MARKER in _joined(compact)
    assert VOICE_COMPACT_MARKER not in _joined(fuller)
    assert WARMTH_ADOPTED in _joined(compact)
    assert WARMTH_ADOPTED not in _joined(fuller)


def test_renderer_exclusions():
    for detail in ("compact", "fuller"):
        joined = _joined(render_gardener_ordinary(GARDENER_RECORD, detail=detail))
        for phrase in PROTECTED_PHRASES:
            assert phrase not in joined, (detail, phrase)
        for name in PHILOSOPHER_NAMES:
            assert name not in joined, (detail, name)
        for frag in SPEECH_FRAGMENTS:
            assert frag not in joined, (detail, frag)
        for marker in LEGACY_MARKERS:
            assert marker not in joined, (detail, marker)
        # No capability promises when nothing is invoked.
        assert "Conversation-export import" not in joined
        assert "Growth records" not in joined
        # No stale registry restraint leaking in.
        assert "sparingly" not in joined


def test_renderer_naming_authorized_only():
    # No authorized name → no address clause.
    pre = render_gardener_ordinary(GARDENER_RECORD, detail="compact")
    assert not any("calls you" in line for line in pre)
    # Lookup-authorized name → address clause, essence unchanged.
    post = render_gardener_ordinary(
        GARDENER_RECORD, authorized_name="Silas", detail="compact"
    )
    assert post[0].endswith("The visitor calls you Silas.")
    assert post[0].startswith(CANONICAL_MARKER)
    # The name clause (" The visitor calls you Silas.", 29 chars) tips
    # the 1,472-char compact block over the 1,500 ceiling (1,501), so
    # the optional voice unit drops — the renderer's designed fail-soft.
    # Every other unit is byte-identical: post is pre minus the voice
    # unit, with the name clause on the identity unit.
    assert post == [pre[0] + " The visitor calls you Silas."] + pre[1:4]
    assert WARMTH_ADOPTED not in _joined(post)
    # Empty/whitespace name = not authorized.
    assert render_gardener_ordinary(
        GARDENER_RECORD, authorized_name="  ", detail="compact"
    ) == pre
    # The renderer takes NO visitor-state argument: raw state cannot
    # reach it by construction. An unearned name in raw state has no
    # input path here — the call site, not the renderer, owns the
    # lookup (see test_naming_lookup_contract).
    params = inspect.signature(render_gardener_ordinary).parameters
    assert "visitor_state" not in params
    assert "authorized_name" in params
    # A non-string name is a contract violation, not a fallback.
    with pytest.raises(TypeError):
        render_gardener_ordinary(GARDENER_RECORD, authorized_name={"name": "Silas"})


def test_renderer_capability_gating():
    without = render_gardener_ordinary(GARDENER_RECORD, detail="compact")
    assert not any("Garden." in line for line in without)
    with_cap = render_gardener_ordinary(
        GARDENER_RECORD, detail="compact",
        resolved_capability="Background knowledge — Garden.",
    )
    # Capability slots between worldview and voice, nothing else moves.
    assert with_cap == without[:3] + ["Background knowledge — Garden."] + without[3:]
    assert "Background knowledge — Garden." in _joined(with_cap)
    # Empty/whitespace capability = not invoked.
    assert render_gardener_ordinary(
        GARDENER_RECORD, detail="compact", resolved_capability="  "
    ) == without
    # The renderer never interprets raw ids or structures.
    with pytest.raises(TypeError):
        render_gardener_ordinary(
            GARDENER_RECORD, detail="compact", resolved_capability={"id": "import_uploads"}
        )
    with pytest.raises(ValueError):
        render_gardener_ordinary(GARDENER_RECORD, detail="verbose")


def test_renderer_budget_degrades_then_fails_validation():
    signed = CAP.continuation_block(
        "mentor", CAP.VisitorState(signed_in=True, consent_acknowledged=True)
    ).strip()
    unsigned = CAP.continuation_block(
        "mentor", CAP.VisitorState(signed_in=False, consent_acknowledged=False)
    ).strip()
    assert signed and unsigned and len(unsigned) > len(signed)

    # Compact + typical (signed-in) guidance: under budget separation
    # (renderer-budget separation design 2026-11-04), the ceiling
    # measures character content ALONE, so the 1,472-char compact
    # block keeps its voice unit with the 549-char signed guidance
    # attached: total 2,022, voice renders.
    # (Guidance was 576 chars / total 2,049 before the 2026-11-17
    # WI-4 registry alignment made signal decay planned.)
    # INTENTIONAL EXPECTATION REVERSAL, citing the design doc: this
    # block previously asserted the voice-drop (voice absent, total
    # <= ceiling); the separation design reverses that expectation.
    compact_typical = render_gardener_ordinary(
        GARDENER_RECORD, detail="compact", resolved_capability=signed
    )
    assert len(_joined(compact_typical)) == 1472 + 1 + len(signed) == 2022
    assert signed in _joined(compact_typical)  # capability never truncated
    assert WARMTH_ADOPTED in _joined(compact_typical)  # voice survives whole
    # Capability sits at index 3 (after worldview), cultivation at
    # index 4, voice last.
    assert compact_typical[3] == signed
    assert compact_typical[4] == (
        GARDENER_RECORD["characterization"]["cultivation_practice"]["text"]
    )
    assert WARMTH_ADOPTED in compact_typical[5]

    # Fuller + typical guidance: fits ENTIRELY (1,931 chars) — middle
    # and tempo both kept. Fuller reachability with typical guidance
    # is a real, measured property here, not an assumption. (Under
    # separation the total is unchanged: character 1,381 + guidance
    # appended whole; the ceiling now measures character alone.)
    full_typical = render_gardener_ordinary(
        GARDENER_RECORD, detail="fuller", resolved_capability=signed
    )
    joined_full = _joined(full_typical)
    assert len(joined_full) == 1931, len(joined_full)
    for marker in FULLER_MIDDLE_MARKERS:
        assert marker in joined_full, marker
    assert TEMPO_CLOSE in joined_full
    assert signed in joined_full  # capability never truncated

    # Fuller + maximal (unsigned) guidance: under budget separation
    # the fuller character block (1,381) fits on its own, so it NO
    # LONGER degrades to compact — middle and tempo survive,
    # unsigned guidance appended whole: total 2,425. (Reversal of
    # the old degradation expectation: guidance length no longer
    # affects the ladder.) The fuller has NO voice unit by design
    # (it swaps voice out), so warmth's absence here is not a drop.
    degraded = render_gardener_ordinary(
        GARDENER_RECORD, detail="fuller", resolved_capability=unsigned
    )
    joined = _joined(degraded)
    # 2,425 -> 2,468 post-security-merge (import gated note +43).
    assert len(joined) == 1381 + 1 + len(unsigned) == 2468
    for marker in FULLER_MIDDLE_MARKERS:
        assert marker in joined, marker  # middle survives (character-only)
    assert TEMPO_CLOSE in joined  # tempo survives
    assert WARMTH_ADOPTED not in joined  # fuller has no voice unit, by design
    assert CANONICAL_MARKER in joined
    assert QUESTION_VERBATIM in joined
    assert unsigned in joined  # capability never truncated

    # Compact + maximal guidance: voice intact, unsigned guidance
    # appended whole regardless of length. (Reversal of the old
    # ceiling-capped expectation.)
    compact_max = render_gardener_ordinary(
        GARDENER_RECORD, detail="compact", resolved_capability=unsigned
    )
    # 2,516 -> 2,559 post-security-merge (import gated note +43).
    assert len(_joined(compact_max)) == 1472 + 1 + len(unsigned) == 2559
    assert unsigned in _joined(compact_max)
    assert WARMTH_ADOPTED in _joined(compact_max)

    # Compact + a huge capability: guidance-length independence
    # (design §(e) test 5) — a 2,000-char guidance string no longer
    # raises AssemblyError and is appended whole. INTENTIONAL
    # REVERSAL of the old huge-guidance failure, documented here
    # rather than hidden: guidance has no size backstop after
    # separation, per the design's §(c) consequence.
    huge = render_gardener_ordinary(
        GARDENER_RECORD, detail="compact",
        resolved_capability="x" * (CHARACTER_CEILING + 500),
    )
    assert len(_joined(huge)) == 1472 + 1 + (CHARACTER_CEILING + 500)
    assert WARMTH_ADOPTED in _joined(huge)
    # No unit is ever truncated mid-thought: every character unit ends
    # with terminal punctuation.
    for line in degraded:
        if line.strip() in (signed, unsigned):
            continue  # resolver text is appended whole, not a unit
        assert line.rstrip().endswith((".", '"', "!", "?")), line


# ---------------------------------------------------------------------------
# Reply branch: replacement boundary, gate invariant, golden comparisons
# ---------------------------------------------------------------------------


def _legacy_minimal_prompt(monkeypatch):
    """Exact legacy assembly for the minimal case (base mode, no
    extras, no history), built from the same public pieces the
    builder uses — the gate-OFF oracle. The naming lookup is pinned
    to stock so the oracle is independent of any stored name."""
    import local_ai.council.naming as N

    monkeypatch.setattr(N, "get_display_name", lambda uid, aid: "Mentor")
    legacy_lines = build_archetype_prompt_lines(
        "mentor", weights_override=None, display_name_override="Mentor"
    )
    return [
        "You are Mentor, a voice in the user's Zenaf council, in a direct one-on-one conversation.",
        "",
        *legacy_lines,
        "",
        NO_TRAINING_NOTE,
        "",
        KEEP_REPLIES,
        "User: hello",
        "Mentor:",
    ]


def test_branch_gate_on_replaces_character_block_only(monkeypatch):
    import local_ai.council.naming as N

    monkeypatch.setattr(N, "get_display_name", lambda uid, aid: "Mentor")
    monkeypatch.setattr(R, "GARDENER_CANONICAL_CUTOVER", True)
    lines, meta = build_voice_prompt("u1", "mentor", "hello", [], mode="base")
    joined = _joined(lines)
    # Canonical block present, in order.
    assert lines[0].startswith(CANONICAL_MARKER)
    assert PERSONALITY in joined
    assert IDEAL_RENDERING_FORM in joined
    assert QUESTION_VERBATIM in joined
    assert DOMAIN_TENSION in joined
    # Legacy character material gone: no opener, no frame, no
    # philosophy, no superseded warmth line.
    for marker in LEGACY_MARKERS:
        assert marker not in joined, marker
    # Preserved verbatim: shared style rule, strand blend.
    assert ANTI_PRESUMPTION_STYLE in lines
    assert any(l.startswith("Strand blend") for l in lines)
    # Jurisdiction attention lines ARE added (Stage 1, founder
    # direction 2026-12-02 §1): the shared framing line and the
    # seat's focus line ride the preserved lines, from the single
    # registry source (local_ai/council/jurisdictions.py).
    assert any(
        "attention and responsibility, not permission" in l for l in lines
    )
    assert any(l.startswith("Your jurisdiction —") for l in lines)
    # Downstream sections unchanged: no-training note, guidance, trailer.
    assert NO_TRAINING_NOTE in lines
    assert not any("[[u]]" in l or "wrap those exact words" in l for l in lines)
    assert KEEP_REPLIES in lines
    assert lines[-2] == "User: hello"
    assert lines[-1] == "Mentor:"
    assert meta["archetype_id"] == "mentor"


def test_branch_gate_off_equals_exact_legacy_prompt(monkeypatch):
    monkeypatch.setattr(R, "GARDENER_CANONICAL_CUTOVER", False)
    lines, _ = build_voice_prompt("u1", "mentor", "hello", [], mode="base")
    assert lines == _legacy_minimal_prompt(monkeypatch)
    # EXPLICIT legacy assertion, as amended by WI-1 (Lens Foundation,
    # founder verdict 2026-11-17): the tension line is PRESENT exactly
    # in the OFF branch, and the old shadow line is ABSENT from every
    # branch — WI-1 closed the shadow emission at the builder, so the
    # rollback branch no longer carries it either (the table stays
    # the frozen rollback source; tests/test_shadow_absence.py pins
    # the closure). Before WI-1 this test asserted the shadow line's
    # presence here as intentional; that disposition is superseded.
    joined = _joined(lines)
    assert (
        "Shadow — your characteristic failure mode, which the Skeptic "
        "may name: Paternalism: withholding the straight answer to stay "
        "necessary — teaching that cultivates dependence, growth kept "
        "on the mentor's schedule."
    ) not in joined
    assert (
        "Live tension with the other seats: Distrusts the Champion's "
        "rush to act and the Maverick's glee in breaking what took "
        "years to build."
    ) in joined


def test_branch_meeting_path_keeps_exact_legacy_prompt(monkeypatch):
    # Meeting turns (canonical=False) are out of scope: identical under
    # both cutover settings, and exactly the legacy assembly.
    for cutover in (True, False):
        monkeypatch.setattr(R, "GARDENER_CANONICAL_CUTOVER", cutover)
        lines, _ = build_voice_prompt(
            "u1", "mentor", "hello", [], mode="base", canonical=False
        )
        # Meeting path = legacy assembly (canonical=False keeps the
        # legacy assembly; the weave instruction no longer exists
        # on any path).
        legacy = _legacy_minimal_prompt(monkeypatch)
        expected = legacy
        assert lines == expected
        joined = _joined(lines)
        assert "Foundational ideal:" in joined
        assert CANONICAL_MARKER not in joined
        assert not any("[[u]]" in l for l in lines)


def test_branch_other_seats_byte_identical_and_cutover_independent(monkeypatch):
    for seat in ("champion", "guardian", "maverick", "ambassador", "conductor", "skeptic"):
        prompts = {}
        for cutover in (True, False):
            monkeypatch.setattr(R, "GARDENER_CANONICAL_CUTOVER", cutover)
            lines, _ = build_voice_prompt("u1", seat, "hello", [], mode="base")
            prompts[cutover] = lines
        assert prompts[True] == prompts[False], seat
        joined = _joined(prompts[True])
        assert CANONICAL_MARKER not in joined, seat


def test_branch_capability_moved_not_duplicated(monkeypatch):
    import local_ai.council.naming as N

    monkeypatch.setattr(N, "get_display_name", lambda uid, aid: "Mentor")
    block = CAP.continuation_block(
        "mentor", CAP.VisitorState(signed_in=True, consent_acknowledged=True)
    )
    assert block.strip()
    lines, _ = build_voice_prompt(
        "u1", "mentor", "hello", [], mode="base", capability_context=block
    )
    joined = _joined(lines)
    # Same content, moved into the character block: exactly once.
    assert joined.count(block.strip()) == 1
    # And it sits before the voice region, not downstream.
    assert joined.index(block.strip()) < joined.index(VOICE_COMPACT_MARKER)


def test_branch_downstream_sections_preserved_on_path(monkeypatch):
    import local_ai.council.naming as N

    monkeypatch.setattr(N, "get_display_name", lambda uid, aid: "Mentor")
    lines, _ = build_voice_prompt(
        "u1", "mentor", "hello",
        [{"role": "user", "content": f"turn {i}"} for i in range(12)],
        mode="base", question=True,
        extra_instructions="FRAME: " + "x" * R._EXTRA_INSTRUCTIONS_CAP,
        fellowship_reference="Fellowship knowledge. " * 10,
        thread_summary="Prior thread summary.",
        context_hint="evening, low battery",
    )
    joined = _joined(lines)
    assert lines[0].startswith(CANONICAL_MARKER)
    assert "do not answer or respond directly" in joined  # question block
    assert "Fellowship knowledge." in joined  # reference uncapped
    assert ("x" * R._EXTRA_INSTRUCTIONS_CAP) not in joined  # frame cap still applies
    assert any(len(line) == R._EXTRA_INSTRUCTIONS_CAP for line in lines)  # cap raised 8000 -> 9000 (read-back, 2026-11-06)
    assert "Prior thread summary." in joined
    assert "Live context: evening, low battery" in joined
    assert "don't remember" in joined  # continuity floor, long history


def test_branch_custom_name_address_line(monkeypatch):
    import local_ai.council.naming as N

    # Lookup returns a visitor-chosen name → clause exactly once.
    monkeypatch.setattr(N, "get_display_name", lambda uid, aid: "Silas")
    lines, _ = build_voice_prompt("u1", "mentor", "hello", [], mode="base")
    assert _joined(lines).count("The visitor calls you Silas.") == 1
    # And the opener/trailer use the chosen name on the legacy path
    # only; the canonical path keeps the character identity line.
    assert lines[0].startswith(CANONICAL_MARKER)


# ---------------------------------------------------------------------------
# Naming-guarantee contract
# ---------------------------------------------------------------------------


def test_naming_lookup_contract():
    """Documents what the existing naming lookup actually guarantees
    — and what it does not. Milestone enforcement (25 depth points)
    lives at the API write path: the rename route returns 403 unless
    ``rename_unlocked``. The read path (``get_display_name``) returns
    whatever is stored, without re-verifying depth at read time. The
    renderer honors that contract by taking no visitor-state input
    (see test_renderer_naming_authorized_only); it adds no second
    permission system, and the residual (a name written outside the
    API route would be honored) is reported in the PR description."""
    from local_ai.council import naming as N

    # No user → stock name, closed by default.
    assert N.get_display_name(None, "mentor") == "Mentor"
    status = N.rename_status(None)
    assert status["rename_threshold"] == 25.0
    assert all(not e["rename_unlocked"] for e in status["archetypes"])
    mentor_entry = next(e for e in status["archetypes"] if e["id"] == "mentor")
    assert mentor_entry["depth"] == 0.0
    assert mentor_entry["signals_to_unlock"] == 25


def test_naming_prompt_level_stock_vs_authorized(monkeypatch):
    import local_ai.council.naming as N

    # Lookup returns stock → no address clause anywhere.
    monkeypatch.setattr(N, "get_display_name", lambda uid, aid: "Mentor")
    lines, _ = build_voice_prompt("u1", "mentor", "hello", [], mode="base")
    assert not any("calls you" in l for l in lines)
    # Lookup returns a visitor-chosen name → clause exactly once.
    monkeypatch.setattr(N, "get_display_name", lambda uid, aid: "Silas")
    lines, _ = build_voice_prompt("u1", "mentor", "hello", [], mode="base")
    assert _joined(lines).count("The visitor calls you Silas.") == 1


# ---------------------------------------------------------------------------
# Encounter eligibility (encounter's OWN material) + resolver contract
# ---------------------------------------------------------------------------


def test_encounter_material_excludes_protected_fields():
    """The encounter's own SCRIPT fields carry no protected §1.7
    material. The Gardener correction (2026-11-07, founder verdict
    G4/D1) removed the `Shadow:` label from all seven first-meeting
    slices system-wide — overriding the earlier scoping that said
    removal \"belongs to the separate fellowship-reference review\".
    No `Shadow:` label remains in any meeting frame; the adopted
    shadow formulation stays protected and appears nowhere in
    encounter material. (Meeting-turn prompts via the shared builder's
    legacy character block are likewise out of scope, preserved
    byte-identical by the weave gate.)"""
    from local_ai.conversation import encounter as ENC
    from local_ai.council import meetings as MT

    script = MT.get_script("mentor", 1)
    assert script is not None
    assert script.character == "Gardener"
    assert script.demeanor == (
        "Patient, unhurried; sees seasons, not days."
    )
    assert len(script.opening) == 6
    assert script.opening[0] == (
        "Ah, there you are! Come, come. Mind the seedlings. They're "
        "terribly ambitious this year, and haven't yet learned to "
        "distinguish a footpath from an opportunity."
    )
    script_texts = []
    for field in dataclasses.fields(script):
        value = getattr(script, field.name)
        if isinstance(value, str):
            script_texts.append(value)
        elif isinstance(value, (tuple, list)):
            script_texts.extend(v for v in value if isinstance(v, str))
    for text in script_texts:
        for phrase in PROTECTED_PHRASES:
            assert phrase not in text, phrase
        for name in PHILOSOPHER_NAMES:
            assert name not in text, name

    definition = ENC.get_definition(script)
    for frame in (definition.turn_frame, definition.engage_frame):
        # Gardener correction (2026-11-07, G4/D1): no Shadow: label
        # remains in any first-meeting slice.
        assert frame.count("Shadow: paternalism.") == 0
        assert "Shadow:" not in frame
        # The ADOPTED shadow formulation appears nowhere in encounter material.
        assert "cultivation becomes dependence" not in frame
        assert "keeping growth on his schedule" not in frame
        assert "because you fear being unnecessary" not in frame
        for name in PHILOSOPHER_NAMES:
            assert name not in frame, name


def test_resolver_contract_already_resolved_and_clean():
    """The resolver supplies already-resolved guidance: limited-
    experimental caps render qualified (never as finished products),
    and the block carries no protected formulations. The renderer
    trusts this output because the resolver — not the model, not
    the renderer — determined availability and authorization."""
    state = CAP.VisitorState(signed_in=True, consent_acknowledged=True)
    block = CAP.continuation_block("mentor", state)
    assert block.strip()
    for phrase in PROTECTED_PHRASES:
        assert phrase not in block, phrase
    # The mentor slice renders exactly the 6 exemplar capabilities.
    for name in (
        "Conversation-export import",
        "Training and distillation",
        "Snapshots and eras",
        "Signal decay",
        "Growth records",
        "Specializations (twigs)",
    ):
        assert name in block, name
    # Limited-experimental capabilities render qualified, never promised.
    # Registry alignment (2026-11-17, WI-4 D-3): signal decay is
    # inactive (zero production callers) and now renders planned,
    # so the limited count is 5, not 6.
    assert block.count("available in limited form (workflow not yet verified)") == 5
    assert "Signal decay — planned, not available yet" in block
    cap = CAP.get_capability("import_uploads")
    assert cap is not None
    assert cap.implementation == "limited-experimental"
    assert cap.verification == "unverified"
    # Unsigned state renders the same slice with gated wording.
    unsigned = CAP.continuation_block(
        "mentor", CAP.VisitorState(signed_in=False, consent_acknowledged=False)
    )
    assert unsigned.count("not available to you yet") == 5
    assert "Signal decay — planned, not available yet" in unsigned


def test_weights_untouched_and_no_vector_in_record():
    """Strand weights are a fixed registry vector, not record
    content: the record carries a prose note only, and the legacy
    strand-blend computation is unchanged (the gate-OFF prompt
    equals the legacy oracle, blend lines included — see
    test_branch_gate_off_equals_exact_legacy_prompt)."""
    assert "strand_weights" not in GARDENER_RECORD["characterization"]
    weights_field = GARDENER_RECORD["identity"]["strand_weights"]
    assert isinstance(weights_field["text"], str)
    assert not isinstance(weights_field.get("vector"), (dict, list))



def test_meeting_path_uses_canonical_block_after_wi2_migration():
    # Lens Foundation WI-2 (2026-11-17): the Gardener's meeting
    # migration control stands True, so the meeting path assembles
    # the canonical character block — the flag the meeting service
    # passes is reply.meeting_canonical_enabled. canonical=False
    # still yields the exact legacy assembly (the rollback source,
    # pinned above). Full meeting fixtures: tests/
    # test_meeting_canonical_assembly.py (T-A1).
    assert R.meeting_canonical_enabled("mentor")
    lines, _ = build_voice_prompt(
        "u1", "mentor", "hello", [], mode="base",
        canonical=R.meeting_canonical_enabled("mentor"),
        canonical_tier=True, extra_instructions="FRAME",
    )
    joined = _joined(lines)
    assert CANONICAL_MARKER in joined
    assert "Foundational ideal:" not in joined
    assert "Shadow — your characteristic failure mode" not in joined
