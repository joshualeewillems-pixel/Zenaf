"""Stage 1 jurisdiction rendering — all seven seats (founder
direction 2026-12-02 §1).

Pins:
  (a) every seat's assembled prompt — the Talk path
      (reply.build_voice_prompt, canonical assembly) and the legacy
      archetype builder — carries that seat's jurisdiction record:
      the shared framing line, its focus, and every one of its
      deferrals, read from the single source
      (local_ai.council.jurisdictions) rather than hardcoded here;
  (b) no seat loses anything it had before Stage 1: each seat's
      canonical renderer units ride its Talk prompt verbatim, the
      shared style rule and strand blend are preserved, the
      conductor's pre-Stage-1 jurisdiction block (focus, diction,
      tempo, metaphor family, dictionary, perspective, warmth) is
      intact, and the legacy builder still carries every seat's
      frame, philosophy lines, and warmth line;
  (c) the dedupe: the canonical records' jurisdiction sections no
      longer carry jurisdiction prose — they hold reference
      pointers to the registry, remain render-ineligible, and their
      pointer text never reaches a prompt. The registry is the one
      hand-maintained source of jurisdiction instructions;
  (d) the framing: jurisdiction renders as attention and
      responsibility, never as permission or exclusivity — the
      framing line says so verbatim in every seat's prompt, and the
      deferral line disclaims compulsory referral.
"""

from __future__ import annotations

from local_ai.council import archetypes as arch
from local_ai.council import jurisdictions as jur
from local_ai.council.canonical.bear import BEAR_RECORD
from local_ai.council.canonical.crane import CRANE_RECORD
from local_ai.council.canonical.firebrand import FIREBRAND_RECORD
from local_ai.council.canonical.fox import FOX_RECORD
from local_ai.council.canonical.gardener import GARDENER_RECORD
from local_ai.council.canonical.raven import RAVEN_RECORD
from local_ai.council.canonical.weaver import WEAVER_RECORD
from local_ai.council.render import (
    eligible_field,
    render_bear_ordinary,
    render_crane_ordinary,
    render_firebrand_ordinary,
    render_fox_ordinary,
    render_gardener_ordinary,
    render_raven_ordinary,
    render_weaver_ordinary,
)
from local_ai.conversation.reply import build_voice_prompt

SEATS = arch.stock_archetype_ids()

RECORDS = {
    "mentor": GARDENER_RECORD,
    "champion": FIREBRAND_RECORD,
    "guardian": BEAR_RECORD,
    "maverick": FOX_RECORD,
    "ambassador": CRANE_RECORD,
    "conductor": WEAVER_RECORD,
    "skeptic": RAVEN_RECORD,
}


def _renderer_units(seat: str) -> list[str]:
    """The seat's canonical renderer output under the exact inputs
    the Talk assembly supplies (no name, no resolved capability)."""
    record = RECORDS[seat]
    if seat == "conductor":
        return render_weaver_ordinary(
            record, visitor_state={}, resolved_capability=None
        )
    fn = {
        "mentor": render_gardener_ordinary,
        "champion": render_firebrand_ordinary,
        "guardian": render_bear_ordinary,
        "ambassador": render_crane_ordinary,
        "skeptic": render_raven_ordinary,
        "maverick": render_fox_ordinary,
    }[seat]
    return fn(record, authorized_name=None, resolved_capability=None)


def _talk_lines(seat: str) -> list[str]:
    lines, _ = build_voice_prompt("u1", seat, "hello", [], mode="base")
    return lines


# --- (a) jurisdiction renders for every seat -----------------------------------


def test_talk_prompt_carries_jurisdiction_for_every_seat():
    for seat in SEATS:
        lines = _talk_lines(seat)
        text = "\n".join(lines)
        rec = jur.get_jurisdiction(seat)
        assert jur.JURISDICTION_FRAMING_LINE in lines, seat
        assert rec.focus in text, seat
        for deferral in rec.conflicts.defers_to:
            assert deferral in text, (seat, deferral)
        # Exactly the registry's attention lines, once each — no
        # second hand-maintained copy feeding the assembly.
        for line in jur.jurisdiction_attention_lines(seat):
            assert lines.count(line) == 1, (seat, line)


def test_legacy_builder_carries_jurisdiction_for_every_seat():
    for seat in SEATS:
        lines = arch.build_archetype_prompt_lines(seat)
        text = "\n".join(lines)
        rec = jur.get_jurisdiction(seat)
        assert jur.JURISDICTION_FRAMING_LINE in lines, seat
        assert rec.focus in text, seat
        for deferral in rec.conflicts.defers_to:
            assert deferral in text, (seat, deferral)


def test_demo_prompt_carries_jurisdiction_for_every_seat():
    from api.routes import demo_routes as dr

    for seat in SEATS:
        prompt = dr._build_demo_prompt(
            seat, [], speak=False, question_mode=False
        )
        rec = jur.get_jurisdiction(seat)
        assert jur.JURISDICTION_FRAMING_LINE in prompt, seat
        assert rec.focus in prompt, seat
        for deferral in rec.conflicts.defers_to:
            assert deferral in prompt, (seat, deferral)


def test_attention_lines_unknown_seat_is_empty():
    assert jur.jurisdiction_attention_lines("nope") == []
    assert jur.jurisdiction_attention_lines("") == []


# --- (b) nothing a seat had is lost ---------------------------------------------


def test_no_seat_loses_its_canonical_character_block():
    for seat in SEATS:
        lines = _talk_lines(seat)
        for unit in _renderer_units(seat):
            assert unit in lines, (seat, unit[:60])
        assert arch.ANTI_PRESUMPTION_STYLE in lines, seat
        assert any(
            line.startswith("Strand blend (faculties this seat draws on")
            for line in lines
        ), seat


def test_conductor_keeps_her_full_pre_stage1_jurisdiction_block():
    # The seven lines the conductor's block carried before Stage 1,
    # rebuilt from the registry record (not hardcoded prose): every
    # one still rides her Talk prompt, and the two Stage 1 lines
    # (framing + deferrals) are additions, not replacements.
    rec = jur.get_jurisdiction("conductor")
    reg, dic = rec.register, rec.dictionary
    pre_stage1_lines = [
        (
            "Your jurisdiction — what naturally draws your attention, "
            f"and the ground you answer for: {rec.focus}"
        ),
        f"Your diction: {reg.diction}",
        f"Your tempo: {reg.tempo}",
        f"Your metaphor family: {reg.metaphor_family}",
        (
            f"Your dictionary — {dic.domain}, the discipline your "
            f"metaphors come from (your ground there: "
            f"{', '.join(dic.jurisdiction_triad)}). Its words are "
            f"available to you when a metaphor genuinely clarifies — "
            f"never owed, never a quota; ordinary speech is your "
            f"default and most of you should live there: "
            f"{', '.join(dic.lexicon)}."
        ),
        (
            "Your distinctive perspective, held under everything "
            f"you say: {dic.perspective}"
        ),
        reg.warmth,
    ]
    lines = _talk_lines("conductor")
    for line in pre_stage1_lines:
        assert line in lines, line[:60]
    # Her warmth still arrives exactly once (registry block only).
    assert lines.count(reg.warmth) == 1


def test_legacy_builder_keeps_frame_philosophy_and_warmth():
    for seat in SEATS:
        lines = arch.build_archetype_prompt_lines(seat)
        assert lines[0].startswith("Archetype: "), seat
        for line in arch.philosophy_prompt_lines(seat):
            assert line in lines, (seat, line[:60])
        if seat == "conductor":
            for line in jur.jurisdiction_prompt_lines("conductor"):
                assert line in lines, line[:60]
        else:
            # Warmth still read from WARMTH_REGISTERS, exactly once.
            assert lines.count(arch.WARMTH_REGISTERS[seat]) == 1, seat


# --- (c) the dedupe ---------------------------------------------------------------


def test_canonical_records_hold_pointers_not_jurisdiction_prose():
    for seat in SEATS:
        record = RECORDS[seat]
        rec = jur.get_jurisdiction(seat)
        section = record["jurisdiction"]
        assert set(section) == {
            "primary_concerns",
            "adjacent_concerns",
            "boundaries",
            "relationships",
        }, seat
        for key, attr in (
            ("primary_concerns", "focus"),
            ("adjacent_concerns", "periphery"),
            ("boundaries", "conflicts.defers_to"),
        ):
            field = section[key]
            # A reference to the single source, not a prose copy.
            assert f"SEAT_JURISDICTIONS['{seat}'].{attr}" in field["text"], (
                seat,
                key,
            )
            # Still render-ineligible: category jurisdiction never
            # passes the eligibility rule, pointers included.
            assert eligible_field(record, "jurisdiction", key) is None, (
                seat,
                key,
            )
        # None of the registry's jurisdiction prose is duplicated
        # anywhere in the record's jurisdiction section.
        section_text = " ".join(
            str(field.get("text") or "")
            for field in section.values()
            if isinstance(field, dict)
        )
        assert rec.focus not in section_text, seat
        for item in rec.periphery:
            assert item not in section_text, seat
        for deferral in rec.conflicts.defers_to:
            assert deferral not in section_text, seat
        # And the pointer text itself never reaches a prompt.
        assert "Reference only" not in "\n".join(_talk_lines(seat)), seat


def test_gardener_crane_deferral_migrated_into_the_registry():
    # The one piece of jurisdiction content that existed ONLY in a
    # canonical duplicate (the Gardener's boundaries field) before
    # the dedupe: it lives in the single source now, so removing
    # the duplicate lost nothing.
    mentor = jur.get_jurisdiction("mentor")
    assert any(
        "Crane" in d and "struggling" in d for d in mentor.conflicts.defers_to
    )


# --- (d) the framing ----------------------------------------------------------------


def test_framing_states_attention_not_permission():
    framing = jur.JURISDICTION_FRAMING_LINE
    assert "attention and responsibility, not permission" in framing
    assert "intellectual exclusivity" in framing
    assert "remain fully yours to exercise" in framing
    for seat in SEATS:
        lines = _talk_lines(seat)
        assert framing in lines, seat
        deferral_lines = [
            line for line in lines if line.startswith("Your deferrals — ")
        ]
        assert len(deferral_lines) == 1, seat
        # Deferrals are recognition, explicitly not compulsory
        # referrals — the disclaimer rides in the line itself.
        assert "not as referrals you must make" in deferral_lines[0], seat
