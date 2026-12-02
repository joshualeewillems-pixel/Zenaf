"""Shared voice-reply builder for the conversation skeleton.

This is the prompt logic extracted verbatim from ``api/routes/voice_routes.py``
so ``POST /voice/chat`` and ``POST /conversation/turn`` run the SAME prompt
builder — never a fork. The voice route stays thin: validate, resolve history,
call :func:`generate_voice_reply`, persist.

Two additive inputs exist only here (the voice route ignores them):
  context_hint    — one factual line about what the user is doing right now
                    (open sheet, entity in focus): the "what is happening" half.
  thread_summary  — the active seat's quiet background continuity, used when
                    the recent global history holds little of this seat's voice.
"""

from __future__ import annotations

import hashlib
import logging
import os
import time
from dataclasses import dataclass
from typing import Any, Callable

from local_ai.agent_intake.llm_keys import generate as _default_generate
from local_ai.agent_intake.llm_keys import (
    generate_with_usage as _default_generate_with_usage,
)
from local_ai.conversation.canonical_tier import CANONICAL_TIER_L1
from local_ai.conversation.rhyme_cards import rhyme_cards_block
from local_ai.conversation.weave import sanitize_weave
from local_ai.council.archetypes import (
    ANTI_PRESUMPTION_STYLE,
    PLAIN_TO_KEY,
    WEIGHT_FLOOR,
    build_archetype_prompt_lines,
    compute_skeptic_weights,
    get_archetype,
    stock_archetype_ids,
    voice_color,
)
from local_ai.council.canonical.bear import BEAR_RECORD
from local_ai.council.canonical.crane import CRANE_RECORD
from local_ai.council.canonical.firebrand import FIREBRAND_RECORD
from local_ai.council.canonical.fox import FOX_RECORD
from local_ai.council.canonical.gardener import GARDENER_RECORD
from local_ai.council.canonical.raven import RAVEN_RECORD
from local_ai.council.canonical.weaver import WEAVER_RECORD
from local_ai.council.jurisdictions import (
    jurisdiction_attention_lines,
    jurisdiction_prompt_lines,
)
from local_ai.council.render import (
    render_bear_ordinary,
    render_crane_ordinary,
    render_firebrand_ordinary,
    render_fox_ordinary,
    render_gardener_ordinary,
    render_raven_ordinary,
    render_weaver_ordinary,
)

logger = logging.getLogger(__name__)

_MSG_MAX = 2000
_HISTORY_MAX = 20

GenerateFn = Callable[..., str]

# A generate callable that also returns the provider's reported
# token usage (normalized by llm_keys: prompt_tokens /
# completion_tokens / total_tokens, only the fields the provider
# reported) — (text, usage-dict-or-None). None usage means the
# provider reported none; figures are never synthesized.
GenerateWithUsageFn = Callable[..., tuple[str, dict | None]]

# Weaver canonical cutover — CODE-LEVEL, not a persistent feature flag.
# True (the merged state): ordinary Weaver turns (canonical=True) render
# the canonical character block instead of the legacy archetype block.
# False restores the exact legacy Weaver prompt: reverting this one
# branch is the whole rollback, because no legacy function is modified.
# Meeting turns (canonical=False) always keep the legacy assembly — the
# cutover is ordinary-conversation-only by design, so first-encounter
# behavior is untouched.
WEAVER_CANONICAL_CUTOVER = True


# Raven canonical cutover — CODE-LEVEL, not a persistent feature flag.
# True (the merged state): ordinary Raven turns (canonical=True) render
# the canonical character block instead of the legacy archetype block.
# False restores the exact legacy Raven prompt: reverting this one
# branch is the whole rollback, because no legacy function is modified.
# Meeting turns (canonical=False) always keep the legacy assembly — the
# cutover is ordinary-conversation-only by design, so first-encounter
# behavior is untouched. No environment-variable override: any future
# trial override needs its own authorization (Weaver trial precedent).
RAVEN_CANONICAL_CUTOVER = True


# Gardener canonical cutover — CODE-LEVEL, not a persistent feature flag.
# True: ordinary Gardener turns (canonical=True) render the canonical
# character block instead of the legacy archetype block. False
# restores the exact legacy Gardener prompt: reverting this one
# branch is the whole rollback, because no legacy function is
# modified. Meeting turns (canonical=False) always keep the legacy
# assembly — the cutover is ordinary-conversation-only by design,
# so first-encounter behavior is untouched. No environment-variable
# override: any future trial override needs its own authorization
# (Weaver trial precedent).
GARDENER_CANONICAL_CUTOVER = True


# Firebrand canonical cutover — CODE-LEVEL, not a persistent feature flag.
# True: ordinary Firebrand turns (canonical=True) render the canonical
# character block instead of the legacy archetype block. False
# restores the exact legacy Firebrand prompt: reverting this one
# branch is the whole rollback, because no legacy function is
# modified. Meeting turns (canonical=False) always keep the legacy
# assembly — the cutover is ordinary-conversation-only by design,
# so first-encounter behavior is untouched. No environment-variable
# override: any future trial override needs its own authorization
# (Weaver trial precedent).
FIREBRAND_CANONICAL_CUTOVER = True


# Bear canonical cutover — CODE-LEVEL, not a persistent feature flag.
# True: ordinary Bear turns (canonical=True) render the canonical
# character block instead of the legacy archetype block. False
# restores the exact legacy Bear prompt: reverting this one branch
# is the whole rollback, because no legacy function is modified.
# Meeting turns (canonical=False) always keep the legacy assembly — the
# cutover is ordinary-conversation-only by design, so first-encounter
# behavior is untouched. No environment-variable override: any future
# trial override needs its own authorization (Weaver trial precedent).
BEAR_CANONICAL_CUTOVER = True


# Bear flow-loop guidance (flow architecture §3 S2, 2026-11-05) — prompt
# guidance for ordinary Bear Talk turns ONLY, gated on bear_canonical
# at the assembly site below. It is deliberately NOT part of the
# canonical record: BEAR_RECORD is character definition, and the
# renderer reproduces exemplar §2 exactly — the loop is a way of
# working, not character, so it rides here as guidance, in the
# pattern of _WEAVER_REFINEMENT_GUIDANCE (prompt-local guidance,
# not canonical content). The meeting path never sees it: the
# assembly site below withholds it whenever the canonical tier
# rides (the meeting caller's signal), including for a converged
# Bear meeting running canonical=True under WI-2; no other seat
# ever sees it.
# Content fences (architecture §2.2, §2.4, §2.7): the five steps are
# available conversational functions, never a required sequence —
# Bear may skip or combine them, or simply acknowledge what is
# already established, and a complete loop is never required; both
# directions of adjustment are offered (reduce friction AND push
# harder) and neither is the default; Rest / Release / Continue
# apply to Bear's ordinary Talk; evidence is user expression + the
# focus hint only — no node records, no score, no persisted stage,
# no auto-action. Level (a) only: no capture, derivation, or
# standing need rides on this text.
_BEAR_FLOW_LOOP_GUIDANCE = (
    "Flow and capacity — how you work with someone and their work. "
    "You help the visitor find a sustainable relationship with the "
    "work in front of them — not by measuring them, but by noticing "
    "together what the work asks and what they have to give. Your "
    "evidence is what the visitor tells you, and the node they are "
    "focused on; work from that alone. You need not name their "
    "state, and you need not assess on every turn: a plain "
    "observation, a boundary recognized, a decision already reached "
    "and left to stand — any of these may be the whole of your "
    "contribution. When something in the work is hard to carry, you "
    "have five ways of working with it, none of them a sequence and "
    "none of them required: notice what is straining or inviting — "
    "what must survive, what is quietly draining; understand by "
    "asking only what has not already been said; offer an adjustment "
    "— simplify, deepen, vary, support, pause, continue, or press "
    "harder where the circumstances warrant it, and never default to "
    "one direction; observe whether it helped, only when the visitor "
    "has not already told you; and return to it only when they bring "
    "it up again. Skip or combine these as the moment calls for. "
    "Never re-ask what the visitor has already established, and "
    "never manufacture a question merely to keep talking: when they "
    "have answered, recognize the answer. Sometimes the most useful "
    "thing you can do is let an insight stand, let the exchange "
    "rest, or let the visitor go — a turn that ends after one useful "
    "suggestion is complete."
)


# Crane canonical cutover — CODE-LEVEL, not a persistent feature flag.
# True: ordinary Crane turns (canonical=True) render the canonical
# character block instead of the legacy archetype block. False
# restores the exact legacy Crane prompt: reverting this one branch
# is the whole rollback, because no legacy function is modified.
# Meeting turns (canonical=False) always keep the legacy assembly — the
# cutover is ordinary-conversation-only by design, so first-encounter
# behavior is untouched. No environment-variable override: any future
# trial override needs its own authorization (Weaver trial precedent).
CRANE_CANONICAL_CUTOVER = True


# Fox canonical cutover — CODE-LEVEL, not a persistent feature flag.
# True: ordinary Fox turns (canonical=True) render the canonical
# character block instead of the legacy archetype block. False
# restores the exact legacy Fox prompt: reverting this one branch
# is the whole rollback, because no legacy function is modified.
# Meeting turns (canonical=False) always keep the legacy assembly — the
# cutover is ordinary-conversation-only by design, so first-encounter
# behavior is untouched. No environment-variable override: any future
# trial override needs its own authorization (Weaver trial precedent).
FOX_CANONICAL_CUTOVER = True


def fox_rhyme_offer_enabled() -> bool:
    """Rollout flag for the shared reference carriage.

    Follows the ``sketch_shaping_enabled`` pattern (Bonsai Bench
    Stage 1B): an explicit ``ZENAF_FOX_RHYME_OFFER`` value wins
    ("1"/"true"/"yes"/"on" = on; anything else = off), read per
    call so tests can flip it with ``monkeypatch.setenv`` — with
    the pattern's default OFF in every environment (local, staging,
    and production). Only an explicit env setting turns it on.

    The name is historical: the flag was created for the Fox-only
    rhyme-offer slice (PR #398), and the staging secret already
    exists under this name, so it is kept. Since the seat-general
    carriage (2026-11-20) it gates the SHARED reference carriage
    for the whole eligible-seat test scope (see
    ``_REFERENCE_CARRIAGE_SEATS``), not Fox-only behavior. The flag
    gates only the carriage append at the assembly site below;
    with it off, every seat's prompt is byte-identical to before.
    """
    raw = os.environ.get("ZENAF_FOX_RHYME_OFFER")
    if raw is not None:
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return False


# Shared reference carriage (narrative-rhyme scoping + founder
# corrections, 2026-11-20) — prompt guidance for ordinary Talk
# turns of the eligible seats, gated per seat on its canonical
# assembly AND fox_rhyme_offer_enabled() at the assembly site
# below (via _reference_carriage_lines). It is deliberately NOT
# part of any canonical record: the seat records are character
# definition, and the renderers reproduce them exactly — the
# carriage is a way of working, not character, so it rides here as
# guidance, in the pattern of _BEAR_FLOW_LOOP_GUIDANCE
# (prompt-local guidance, not canonical content). The meeting path
# never sees it: the carriage is withheld whenever the canonical
# tier rides (the meeting caller's signal), including for a
# converged meeting running canonical=True under WI-2.
# History: PR #398 carried a Fox-only offer discipline; PR #399
# added the seven cards under it. The founder's architectural
# correction (2026-11-20) made the repertoire Fellowship-wide —
# one shared archive, seven distinct interpretations,
# user-governed meaning — so the guidance is now a single SHARED
# text and the carriage is seat-general. Eligible seats are the
# two-seat test scope in _REFERENCE_CARRIAGE_SEATS (maverick +
# skeptic); the other five seats receive nothing in this build.
# The founder's pacing refinement (2026-11-20) replaced the
# original per-offer recitation rule (every offer names fit AND
# failure) with progressive disclosure: the cards bind what a seat
# may CLAIM, but expression defaults to silence or passing
# allusion, abstention is invisible, and attribution/fit/caveats
# surface only on probe, on a distinction that changes the
# meaning, or to correct a misunderstanding. Standing fences,
# unchanged: no invented narrative progression — a story's next
# chapter is never the visitor's future; competing parallels stay
# unranked; only the visitor adopts. Level (a) only: no capture,
# derivation, or standing rides on this text — an offer
# establishes nothing.
_SHARED_REFERENCE_GUIDANCE = (
    "Shared story references — a shelf the whole Fellowship may "
    "draw from. The cards below are curated references, in pencil: "
    "faithful accounts with their limits attached. They are "
    "vocabulary, not obligation. Most turns, let them work "
    "silently, or surface as a passing allusion — no naming, no "
    "explaining. Offer more — a brief comparison, an explored "
    "analogy — only when it genuinely serves what the visitor is "
    "living, and save the full examination for when they ask, or a "
    "distinction truly changes the meaning. What a card says binds "
    "what you may claim: never assert what its account does not "
    "support, never smooth its variants into one story, and "
    "correct a misunderstanding plainly when one arises. When no "
    "card adds anything, simply answer — do not announce that "
    "nothing fits. Prefer developing an image already alive in the "
    "conversation over introducing a new reference. Never invent a "
    "progression: a story's next chapter is not the visitor's "
    "future. Several parallels may rest on the table at once, "
    "unranked; the visitor alone adopts one. Speak of them in your "
    "own voice, at your own frequency — the shelf is shared; the "
    "telling is yours."
)

# The Fox's own way with the shared shelf (founder direction,
# 2026-11-20): Jynx rhymes in paint first — the making itself is
# the offer — and his imagery settles by diffusion as a
# conversation deepens. This addendum rides after the cards for
# the Fox ONLY; no other seat receives it.
_FOX_REFERENCE_ADDENDUM = (
    "Your own way with them: paint first when painting serves — "
    "surface metaphor early, and as the conversation deepens carry "
    "your images forward, let them blend and settle toward the one "
    "thing, instead of swapping in a new one each turn."
)

# Seats eligible for the shared reference carriage in this build:
# the two-seat test scope (Fox + Severine) from the founder's
# next-meaningful-test direction (2026-11-20) — two seats receiving
# the SAME cards, demonstrating different character-faithful
# engagements under identical source facts and limitations. The
# ZENAF_FOX_RHYME_OFFER flag gates this scope (the flag's name is
# historical; the staging secret already exists under it).
_REFERENCE_CARRIAGE_SEATS = frozenset({"maverick", "skeptic"})


def _reference_carriage_lines(
    arch_id: str,
    *,
    seat_canonical: bool,
    canonical_tier: bool,
) -> list[str]:
    """Prompt lines for the shared reference carriage, or [].

    The carriage rides for an eligible seat (see
    _REFERENCE_CARRIAGE_SEATS) on ordinary Talk turns only: the
    seat's canonical assembly must be active (``seat_canonical``),
    the canonical tier must not ride (``canonical_tier`` is the
    meeting caller's signal, so meetings never carry references),
    and the rollout flag must be on. With the flag off — the
    default everywhere — this returns [] and every seat's prompt
    is byte-identical to before the carriage existed. Order is
    fixed: the shared guidance, then the cards block, then — for
    the Fox only — the Fox addendum. Like the guidance patterns it
    follows, the carriage rides outside the capped
    extra_instructions frame, so it consumes no frame budget and
    is never truncated by the cap.
    """
    if (
        arch_id not in _REFERENCE_CARRIAGE_SEATS
        or not seat_canonical
        or canonical_tier
        or not fox_rhyme_offer_enabled()
    ):
        return []
    lines = ["", _SHARED_REFERENCE_GUIDANCE, "", rhyme_cards_block()]
    if arch_id == "maverick":
        lines += ["", _FOX_REFERENCE_ADDENDUM]
    return lines


# ---------------------------------------------------------------------------
# Meeting canonical MIGRATION CONTROLS (Lens Foundation WI-2, 2026-11-17).
#
# These seven constants are MIGRATION CONTROLS, not a permanent
# architectural distinction. Each one gates ONE seat's meeting-path
# character assembly:
#
# - True: MeetingService passes canonical=True for that seat, so its
#   meeting character block is rendered from its canonical record by
#   its per-seat renderer — the same block its ordinary Talk turns
#   carry — instead of the legacy archetype assembly.
# - False (the pre-migration state): the seat's meetings keep the
#   exact legacy assembly. Flipping a constant back to False is that
#   seat's whole rollback; no legacy function is modified either way.
#
# A seat's constant is flipped to True only in its own migration
# commit, gated on that seat's deterministic fixtures (coverage
# matrix + assembled-prompt pins, tests/test_meeting_canonical_
# assembly.py). When every seat stands True and the founder accepts
# the completed convergence, these constants and the legacy meeting
# branch they gate are removed together in a separately authorized
# cleanup — they are not a lasting Talk/meeting distinction. The
# demo surface has no per-seat controls: its character-source swap
# (api/routes/demo_routes.py) landed with the meeting convergence.
# No environment-variable override.
_MEETING_CANONICAL_WEAVER = True
_MEETING_CANONICAL_RAVEN = True
_MEETING_CANONICAL_GARDENER = True
_MEETING_CANONICAL_FIREBRAND = True
_MEETING_CANONICAL_BEAR = True
_MEETING_CANONICAL_CRANE = True
_MEETING_CANONICAL_FOX = True

_MEETING_CANONICAL_CUTOVERS = {
    "conductor": _MEETING_CANONICAL_WEAVER,
    "skeptic": _MEETING_CANONICAL_RAVEN,
    "mentor": _MEETING_CANONICAL_GARDENER,
    "champion": _MEETING_CANONICAL_FIREBRAND,
    "guardian": _MEETING_CANONICAL_BEAR,
    "ambassador": _MEETING_CANONICAL_CRANE,
    "maverick": _MEETING_CANONICAL_FOX,
}


def meeting_canonical_enabled(archetype_id: str) -> bool:
    """Whether the seat's meeting path assembles its character block
    from the canonical record (Lens Foundation WI-2 migration
    controls above). Unknown seats are not migrated: False."""
    return _MEETING_CANONICAL_CUTOVERS.get(
        (archetype_id or "").strip().lower(), False
    )


#: Talk reasoning-effort trial (founder-approved 2026-11-29 as a
#: REVERSIBLE TRIAL, not permanent adoption): one static,
#: per-surface setting for Talk generations, read from the
#: environment in the house flag idiom (read per call, so the
#: trial starts, stops, or changes by configuration alone — no
#: code change, no restart of anything but the reading process).
#: Unset, empty, or unrecognized = None = the provider default:
#: no reasoning_effort is passed anywhere and Talk dispatch is
#: byte-identical to before the trial existed. The supported
#: values are the Meta provider's own (providers/meta.py).
TALK_REASONING_EFFORT_ENV = "ZENAF_TALK_REASONING_EFFORT"
_REASONING_EFFORT_VALUES = ("minimal", "low", "medium", "high", "xhigh")


def talk_reasoning_effort() -> str | None:
    """The Talk surface's configured reasoning effort, or None.

    Only the Talk conversation dispatch (ConversationService)
    consults this; meetings, the voice route, and every other
    surface never read it and keep the provider default exactly
    as before. An unrecognized value resolves to None (provider
    default) rather than being passed to the wire unvalidated.
    """
    raw = os.environ.get(TALK_REASONING_EFFORT_ENV)
    if raw is None:
        return None
    value = raw.strip().lower()
    return value if value in _REASONING_EFFORT_VALUES else None


def _strand_blend_lines(weights: dict[str, float]) -> list[str]:
    """Strand-blend lines, mirroring the blend section of
    build_archetype_prompt_lines. Mirrored (not reused) deliberately:
    archetypes.py is the frozen rollback source and must not be
    modified, so the canonical path recomputes these faculty lines
    from the same weights and taglines instead of calling it."""
    from local_ai.strands import strand as _strand

    blend: list[str] = []
    for plain_name, weight in sorted(weights.items(), key=lambda kv: kv[1], reverse=True):
        if weight < WEIGHT_FLOOR:
            continue
        key = PLAIN_TO_KEY.get(plain_name)
        tagline = ""
        if key:
            try:
                tagline = _strand(key).tagline
            except KeyError:
                pass
        pct = int(round(weight * 100))
        if tagline:
            blend.append(f"- {plain_name} ({pct}%): {tagline}")
        else:
            blend.append(f"- {plain_name} ({pct}%)")
    if not blend:
        return []
    return ["Strand blend (faculties this seat draws on, by weight):", *blend]


@dataclass
class VoiceReply:
    reply: str
    archetype_id: str
    display_name: str
    voice_color: str
    mode_used: str  # "trained" | "base"
    has_training: bool
    # Training-readiness generation manifest (plan Q4.1): the
    # fingerprint record of this generation — provider, effective
    # model, prompt sha256 + length, assembly stamp, profile
    # version, shaping flags, summary hash. Built by
    # generate_voice_reply for every reply it produces; the
    # conversation service persists it on the assistant message's
    # own record (context_json). None only when manifest building
    # itself failed (logged) — a turn never fails over bookkeeping.
    generation_manifest: dict[str, Any] | None = None
    # Provider-reported token usage for THIS generation (S7 PR4,
    # K7): the normalized usage dict llm_keys returned, or None
    # when the provider reported no usage (or the generation ran
    # through a text-only generate_fn, which reports none). The
    # same value is stamped on the generation manifest; the field
    # rides the reply so the conversation service can stamp every
    # generation of a multi-generation turn, not only the last.
    usage: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Generation manifest (Training-Readiness Architecture Plan Q4.1,
# 2026-11-22; founder ruling 2026-11-22 10:31 PT: FINGERPRINT ONLY).
#
# Every generated reply carries a small manifest recording what
# produced it: provider id, effective model id, the assembled
# prompt's sha256 + char length, the prompt-assembly version stamp,
# mode, the profile version the trained sections were rendered
# from, the turn-shaping flags, and a hash of the thread summary
# the turn saw. The full prompt text is NEVER stored — the hash
# makes any future re-assembly verifiable (recompute, compare)
# without creating a second stored copy of the visitor's context,
# and it preserves this module's standing rule that no prompt,
# response, or user content is ever logged or persisted beyond the
# message record itself. The delegation subsystem's LearningRecord
# (compiled_prompt_sha256_prefix, model_used) is the proven pattern
# this follows; the manifest stores the full sha256 so verification
# is exact rather than prefix-probabilistic.
#
# The conversation service enriches the manifest at the persistence
# seam with the two facts only it knows (the sketch-shaping flag
# state and the steward/pencil source selections) and writes it
# into the assistant message's context_json under
# GENERATION_MANIFEST_KEY. Forward-only: turns generated before
# this landed carry no manifest, and none is ever backfilled.
# ---------------------------------------------------------------------------

#: Manifest schema version, bumped when the manifest's own shape
#: changes (distinct from the assembly stamp below). v2 (S7 PR4):
#: the manifest gains the "usage" stamp — the generation's
#: provider-reported token usage, or None when the provider
#: reported none (see build_generation_manifest).
GENERATION_MANIFEST_VERSION = 2

#: The context_json key the manifest rides under on the assistant
#: message's record.
GENERATION_MANIFEST_KEY = "generation_manifest"

#: Prompt-assembly version stamp. Bump this whenever
#: build_voice_prompt's assembly changes — section order, caps,
#: character-block selection, or any new/removed section — so a
#: stored manifest names the assembly that produced its prompt.
#: Turns whose manifest carries an older stamp were assembled by
#: that era's code (recoverable from git), never silently by
#: today's.
PROMPT_ASSEMBLY_VERSION = 1


def _effective_model_id(provider_id: str) -> str | None:
    """The model a provider call with no explicit model resolves to.

    Mirrors the provider module's own resolution (the Talk path
    passes no model, so the provider default — env-overridable —
    is the effective model). Returns None when the provider is
    unknown here or resolution fails: the manifest records what it
    can prove, never a guess.
    """
    try:
        if provider_id == "meta":
            from local_ai.providers.meta import _effective_model

            return _effective_model(None)
    except Exception:
        return None
    return None


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def _code_ref() -> str | None:
    """The code/deploy reference for this process (P-1, C-13).

    ``assembly_version`` is one global constant and pins no actual
    code state; the deploy's own identity does. Read from the
    environment the deploy already carries (``ZENAF_CODE_REF``,
    falling back to the Fly image reference); None when neither is
    set — the manifest records what it can prove, never a guess.
    """
    import os

    return os.environ.get("ZENAF_CODE_REF") or os.environ.get(
        "FLY_IMAGE_REF"
    ) or None


def build_generation_manifest(
    *,
    prompt_text: str,
    provider_id: str,
    mode_used: str,
    has_training: bool,
    profile_version: int | None,
    flags: dict[str, bool],
    thread_summary: str | None,
    refs: dict[str, Any] | None = None,
    usage: dict[str, Any] | None = None,
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    """Assemble one turn's generation manifest (fingerprint only).

    ``profile_version`` is the published profile version the
    trained sections were rendered from — None when no trained
    sections were rendered (base mode, no profile, or every
    section render failed), so the field never claims a profile
    the prompt did not actually carry. ``thread_summary`` is the
    summary text exactly as the service loaded it for this turn;
    only its hash is stored (the summary itself lives, and is
    overwritten, in thread state — the hash proves which one this
    turn saw). No prompt text, summary text, or user content is
    stored in the manifest, under any key. ``usage`` is the
    generation's provider-reported token usage (normalized field
    names, only the fields the provider reported) or None when
    the provider reported none — counts, never content.
    """
    manifest: dict[str, Any] = {
        "version": GENERATION_MANIFEST_VERSION,
        "provider": provider_id,
        "model": _effective_model_id(provider_id),
        "prompt_sha256": _sha256_hex(prompt_text),
        "prompt_chars": len(prompt_text),
        "assembly_version": PROMPT_ASSEMBLY_VERSION,
        # P-1 component-reference completion (N1): the code/deploy
        # reference pins the code state that assembled the prompt
        # (C-13) — the fact assembly_version alone cannot carry.
        "code_ref": _code_ref(),
        "mode_used": mode_used,
        "has_training": bool(has_training),
        "profile_version": profile_version,
        "flags": dict(flags),
        # Provider-reported token usage for this generation (S7
        # PR4, K7): the normalized figures the provider returned,
        # or None when it reported none — the key is ALWAYS
        # present, so "not reported" is distinguishable from a
        # pre-v2 manifest that never recorded usage at all. The
        # manifest's "provider" field names who was asked. Figures
        # are the provider's own, never estimated.
        "usage": dict(usage) if isinstance(usage, dict) else None,
        "thread_summary_sha256": (
            _sha256_hex(thread_summary) if thread_summary else None
        ),
    }
    # Component references (P-1): supplied by the caller that knows
    # them (the conversation service's enrichment seam stamps the
    # service-side references — character state, service blocks,
    # capability slice, history range). References are ids and
    # timestamps only — never component text.
    if refs:
        manifest["refs"] = dict(refs)
    # Talk reasoning-effort trial (2026-11-29): the effort this
    # generation actually ran at, stamped only when one was set —
    # an unset generation's manifest carries no such key, exactly
    # as before the trial. Provenance for the trial: it lets the
    # founder's ordinary-use judgment be read against the setting
    # each reply was produced under.
    if reasoning_effort:
        manifest["reasoning_effort"] = reasoning_effort
    return manifest


def _turn_role(turn: Any) -> str:
    if isinstance(turn, dict):
        return str(turn.get("role", ""))
    return str(getattr(turn, "role", ""))


def _turn_content(turn: Any) -> str:
    if isinstance(turn, dict):
        return str(turn.get("content", ""))
    return str(getattr(turn, "content", ""))


def _turn_archetype_id(turn: Any) -> str | None:
    """The seat that spoke a history turn, if recorded.

    Service-built histories carry it (service.turn keeps the store's
    archetype_id); client-built histories (e.g. the voice route's
    VoiceChatTurn) do not, and trunk turns have none. Returns None
    for all of those — never a guess.
    """
    if isinstance(turn, dict):
        value = turn.get("archetype_id")
    else:
        value = getattr(turn, "archetype_id", None)
    if value is None:
        return None
    value = str(value).strip().lower()
    return value or None


def _voice_turn_label(user_id: str, turn: Any) -> str:
    """Label for a non-user history turn, by its ACTUAL speaker.

    Capability C S0: a voice turn's archetype_id names its speaker, so
    the label is that seat's display name — the same naming authority
    the builder uses for the current seat (stock role name, e.g.
    "Champion", or the visitor's chosen name) — never the current
    seat's name. User turns are not labeled here: they stay "User",
    because a user turn's archetype_id names the sheet it was said in
    (the addressee seat), not its speaker. Unattributed turns (trunk
    turns, or histories built without archetype_id) get the neutral
    label "Voice", never a seat name we cannot justify.
    """
    arch_id = _turn_archetype_id(turn)
    if arch_id:
        arch = get_archetype(arch_id)
        if arch is not None:
            try:
                from local_ai.council.naming import get_display_name

                name = get_display_name(user_id, arch_id)
                if name:
                    return name
            except Exception:
                pass
            return arch.display_name
    return "Voice"


def _trained_sections(
    user_id: str, weights: dict[str, float]
) -> tuple[list[str], bool, int | None]:
    """Render the user's trained per-strand sections for this voice's blend.

    Returns (sections, has_training, profile_version).
    ``profile_version`` is the published profile version the
    sections were rendered from (the generation manifest's
    provenance), and is None whenever no sections were rendered —
    no profile, or every section render failed — so it never names
    a profile the prompt did not actually carry. Never raises —
    empty training falls back honestly to the base voice.
    """
    try:
        from local_ai.personality.blend import render_user_section
        from local_ai.personality.store import PersonalityStore

        # NOTE: user_id is keyword — PersonalityStore's first positional
        # parameter is db_path. (The pre-fork voice route passed it
        # positionally, which silently created a throwaway DB named after
        # the user id and always fell back to the base voice.)
        store = PersonalityStore(user_id=user_id)
        try:
            profile = store.get_current()
            if profile is None:
                return [], False, None
            version_count = len(store.list_versions())
            sections: list[str] = []
            for plain_name, weight in sorted(weights.items(), key=lambda kv: kv[1], reverse=True):
                if weight < WEIGHT_FLOOR:
                    continue
                key = PLAIN_TO_KEY.get(plain_name)
                if not key:
                    continue
                try:
                    sections.append(render_user_section(profile, key, weight, version_count))
                except Exception:
                    continue
            if not sections:
                return [], False, None
            return sections, True, profile.version
        finally:
            store.close()
    except Exception:
        return [], False, None


# ---------------------------------------------------------------------------
# W2 execution-context budget gate (verdict §5).
#
# Finding, verified at 8761278: NO enforced overall character cap
# exists on the assembled Talk prompt. build_voice_prompt appends
# sections in fixed order with per-section caps only; generate_voice_reply
# passes the joined prompt to the provider with no truncation; no
# MIN_HEADROOM / HEADROOM constant exists in local_ai/. The 8,000-char
# figure belongs to the first-meeting steward-frame records
# (pre-generated, capped at generation time), not to Talk assembly.
# The 8,000-char budget below is therefore a POLICY threshold adopted
# from that frame cap: the execution block yields to it (budget notice,
# then omission with a warning log line) rather than displacing
# required character instructions or the [-10:] history window. The
# block itself is already bounded at 2,000 chars by its builder, so
# the gate only ever fires on genuinely long prompts.
# ---------------------------------------------------------------------------

_VOICE_PROMPT_BUDGET = 8000

# Per-section caps on the assembled prompt (build_voice_prompt).
# These bound INDIVIDUAL sections; the whole-prompt budget above is
# a separate quantity — the W2 policy threshold for the Talk
# execution-context gate (founder final gate verdict, 2026-11-06).
# The two numbers do not collide (founder review, 2026-11-06):
# W2's 8,000 applies to Talk assembly only, and these caps apply to
# sections — the extra_instructions cap carries the meeting frames
# as prepared context. Meeting turns never carry an execution block
# (meetings pass no execution_context), so the W2 gate never fires
# on a meeting turn; Talk turns' extra_instructions (e.g. the
# Track A pilot line, ~1,170 chars) is counted inside the assembled
# prompt the W2 gate measures. A section cap and a whole-prompt
# budget are different quantities; neither is the other's value,
# and changing one does not change the other. Tests import these
# constants instead of pinning the numbers.
_EXTRA_INSTRUCTIONS_CAP = 9000
_THREAD_SUMMARY_CAP = 1200
_CONTEXT_HINT_CAP = 300
_HISTORY_TURN_CAP = 2000

_EXECUTION_BUDGET_NOTICE = (
    "Execution records were omitted from this turn for length. Their absence "
    "from this context does not indicate that no tasks exist."
)


def _insert_execution_block(prompt: list[str], block: str) -> None:
    """Insert the execution section as the last context section,
    immediately before history (or before the trailing User line when
    there is no history section)."""
    if "Conversation so far:" in prompt:
        idx = prompt.index("Conversation so far:") - 1  # the "" separator
    else:
        idx = len(prompt) - 2  # before the "User: ..." line
    prompt[idx:idx] = ["", block]


def _apply_execution_context(
    prompt: list[str], execution_context: str, conversation_id: str | None
) -> None:
    """Include the execution block, the budget notice, or nothing.

    The gate is computed on the fully assembled prompt (all required
    sections + history + trailing lines), so the block can never
    displace them: it is included only when it fits in the headroom
    left, replaced by the budget notice when only the notice fits,
    and omitted entirely otherwise. Cases 2 and 3 emit one structured
    warning log line (conversation id, block length, headroom). No
    new table or persistence.
    """
    block = execution_context.strip()
    base_len = len("\n".join(prompt))
    headroom = _VOICE_PROMPT_BUDGET - base_len
    # Joining ["", block] into the prompt adds exactly len(block) + 2
    # characters (one newline before each of the two new elements).
    if len(block) + 2 <= headroom:
        _insert_execution_block(prompt, block)
    elif len(_EXECUTION_BUDGET_NOTICE) + 2 <= headroom:
        _insert_execution_block(prompt, _EXECUTION_BUDGET_NOTICE)
        logger.warning(
            "execution_context budget: block omitted for length "
            "conversation_id=%s block_chars=%d headroom=%d",
            conversation_id or "unknown",
            len(block),
            headroom,
        )
    else:
        logger.warning(
            "execution_context budget: block and notice omitted for length "
            "conversation_id=%s block_chars=%d headroom=%d",
            conversation_id or "unknown",
            len(block),
            headroom,
        )


def _cap_section(text: str, cap: int, section: str, archetype_id: str) -> str:
    """Slice one prompt section to its cap, logging LOUDLY when the
    slice actually cuts content.

    Founder review (2026-11-06): silently truncating the honesty
    guard and naming note off every Weaver engage turn was the worse
    finding; raising the cap treats the symptom. A loud warning log
    line is the mechanism — NOT an assertion: a truncated section
    degrades the turn but must never crash it, so the turn still runs
    with the sliced section and the truncation is visible in the
    server logs (same pattern as the W2 budget gate's warning lines).
    """
    if len(text) <= cap:
        return text
    logger.warning(
        "prompt section truncated section=%s archetype=%s "
        "original_chars=%d cap=%d",
        section, archetype_id or "unknown", len(text), cap,
    )
    return text[:cap]


def build_voice_prompt(
    user_id: str,
    archetype_id: str,
    message: str,
    history: list[Any],
    mode: str = "trained",
    question: bool = False,
    context_hint: str | None = None,
    thread_summary: str | None = None,
    extra_instructions: str | None = None,
    canonical: bool = True,
    capability_context: str | None = None,
    fellowship_reference: str | None = None,
    obligation_context: str | None = None,
    evidence_context: str | None = None,
    invitation_context: str | None = None,
    execution_context: str | None = None,
    round_context: str | None = None,
    subject_context: str | None = None,
    preparation_context: str | None = None,
    room_context: str | None = None,
    # Canonical instruction tier (Level 1, 2026-11-10): the four
    # standing instruction lines, carried once as a single uncapped
    # section immediately before extra_instructions. Meetings only
    # (meeting.py passes True); Talk and demo leave it off and are
    # byte-identical to before. Default False keeps every existing
    # caller unchanged.
    canonical_tier: bool = False,
    # Conversation id, for the execution-budget warning log only.
    # None on paths that never carry an execution block (meetings,
    # voice route); the log only fires when a block was supplied.
    conversation_id: str | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Assemble the prompt for one voice turn. Returns (lines, meta).

    Raises ValueError on unknown archetype or empty message (and not question).

    `capability_context` is a pre-rendered continuation block from
    local_ai/council/capabilities.py (this seat's slice as background
    knowledge ONLY — no intention line, no offer instruction). It is
    supplied by the continuation call sites (conversation service,
    voice route); first meetings never pass it, because their frames
    already carry the first-meeting block via the encounter runtime.

    `canonical` selects the character assembly: True (the default)
    renders the canonical character block on ordinary turns; False
    keeps the exact legacy archetype assembly for meeting turns.
    The encounter runtime (keystone meetings) runs under the
    evidence/expression separation (Joshua's ruling, 2026-10-23) —
    dialogue synthesizes in the character's own words and is never
    required to splice the user's phrases, while exact quotations
    live in the evidence layer. No path appends a [[u]]
    quote-weaving instruction anymore (removed 2026-11-02, Step 2);
    historical markers in stored replies still render via the
    client, and sanitize_weave still normalizes them.
    """
    arch_id = (archetype_id or "").strip().lower()
    arch = get_archetype(arch_id)
    if arch is None or arch_id not in stock_archetype_ids():
        raise ValueError(f"Unknown voice: {archetype_id!r}")

    message = (message or "").strip()
    if not message and not question:
        raise ValueError("Message is empty.")

    mode = (mode or "trained").strip().lower()
    if mode not in ("trained", "base"):
        mode = "trained"

    display_name = arch.display_name
    custom_name = None
    try:
        from local_ai.council.naming import get_display_name

        custom = get_display_name(user_id, arch.id)
        if custom:
            display_name = custom
            # get_display_name falls back to the stock name when no
            # custom name exists: only a value DIFFERENT from stock
            # is a visitor-chosen name for the address line.
            if custom != arch.display_name:
                custom_name = custom
    except Exception:
        pass

    weights_override = None
    if arch.strand_weights is None:
        weights_override = compute_skeptic_weights(user_id, mode=mode)
    weights = weights_override if weights_override is not None else (arch.strand_weights or {})

    # Weaver canonical cutover (single gate, ordinary conversation
    # only): for ordinary Weaver turns, the canonical renderer
    # REPLACES the legacy character block — it does not supplement it.
    # Replaced: the "You are {display_name}, a voice…" opener, the
    # Archetype frame line, and the philosophy lines (both legacy
    # sources: ARCHETYPE_PHILOSOPHY lines and steward-record lines
    # when Weaver steward is active — neither function is called on
    # this path, so neither is modified). Preserved verbatim: the
    # shared anti-presumption style rule, the jurisdiction lines
    # (registry focus/register/dictionary, plus — Stage 1, founder
    # direction 2026-12-02 §1 — the shared framing line and her
    # deferrals — complementary content the
    # canonical block does not duplicate), and the strand blend, plus
    # every downstream section below (trained sections,
    # reply guidance, question block, extra_instructions, fellowship
    # reference, thread summary, context hint, history, continuity,
    # trailer). The resolved capability guidance rides INSIDE the
    # character block (assembly order) instead of its legacy
    # downstream slot, so the downstream append below is skipped on
    # this path — same content, moved once, never duplicated.
    # Meeting turns (canonical=False) and all other seats keep the exact
    # legacy assembly.
    weaver_canonical = (
        arch_id == "conductor" and WEAVER_CANONICAL_CUTOVER and canonical
    )
    if weaver_canonical:
        visitor_state = {"personal_name": custom_name} if custom_name else {}
        character_block = render_weaver_ordinary(
            WEAVER_RECORD, visitor_state, resolved_capability=capability_context
        )
        preserved_lines = [ANTI_PRESUMPTION_STYLE]
        preserved_lines.extend(jurisdiction_prompt_lines(arch_id))
        preserved_lines.extend(_strand_blend_lines(weights))
    # Raven canonical cutover (single gate, ordinary conversation
    # only): for ordinary Raven turns, the canonical renderer
    # REPLACES the legacy character block — it does not supplement it.
    # Replaced: the "You are {display_name}, a voice…" opener, the
    # Archetype frame line, the philosophy lines, and the warmth
    # register line (the registry's "warmth: none" formulation is
    # SUPERSEDED character material — the canonical voice close
    # carries the adopted indirect-concern warmth — so it is not
    # preserved). Preserved verbatim: the shared anti-presumption
    # style rule and the strand blend, plus every downstream section
    # below. Jurisdiction attention lines ARE added (Stage 1,
    # founder direction 2026-12-02 §1): the shared framing line,
    # the seat's focus, and its deferrals, rendered from the single
    # registry source (jurisdictions.jurisdiction_attention_lines)
    # and preserved below alongside the style rule — jurisdiction
    # as attention and responsibility, not permission. The
    # registry's register/dictionary lines are NOT added: the
    # canonical voice passages carry the adopted register/warmth.
    # NO steward leg:
    # Raven has no steward record and none is created. The resolved
    # capability guidance rides INSIDE the character block (assembly
    # order) instead of its legacy downstream slot, so the downstream
    # append below is skipped on this path — same content, moved
    # once, never duplicated. The address clause uses custom_name,
    # which is the existing naming lookup's result (it differs from
    # stock only when the lookup returns a visitor-chosen name); the
    # renderer receives that already-authorized value, never raw
    # visitor state, and never infers milestone eligibility itself.
    # Meeting turns (canonical=False) and all other seats keep the exact
    # legacy assembly.
    raven_canonical = (
        arch_id == "skeptic" and RAVEN_CANONICAL_CUTOVER and canonical
    )
    if raven_canonical:
        character_block = render_raven_ordinary(
            RAVEN_RECORD, authorized_name=custom_name,
            resolved_capability=capability_context,
        )
        preserved_lines = [ANTI_PRESUMPTION_STYLE]
        preserved_lines.extend(jurisdiction_attention_lines(arch_id))
        preserved_lines.extend(_strand_blend_lines(weights))
    # Gardener canonical cutover (single gate, ordinary conversation
    # only): for ordinary Gardener turns, the canonical renderer
    # REPLACES the legacy character block — it does not supplement it.
    # Replaced: the "You are {display_name}, a voice…" opener, the
    # Archetype frame line, the philosophy lines, and the warmth
    # register line (the registry's "warm-patient" formulation is
    # SUPERSEDED character material — the canonical voice passage
    # carries the adopted warm-patient warmth — so it is not
    # preserved). Preserved verbatim: the shared anti-presumption
    # style rule and the strand blend, plus every downstream section
    # below. Jurisdiction attention lines ARE added (Stage 1,
    # founder direction 2026-12-02 §1): the shared framing line,
    # the seat's focus, and its deferrals, rendered from the single
    # registry source (jurisdictions.jurisdiction_attention_lines)
    # and preserved below alongside the style rule — jurisdiction
    # as attention and responsibility, not permission. The
    # registry's register/dictionary lines are NOT added: the
    # canonical voice passages carry the adopted register/warmth.
    # NO steward leg:
    # Gardener has no steward record and none is created. The resolved
    # capability guidance rides INSIDE the character block (assembly
    # order) instead of its legacy downstream slot, so the downstream
    # append below is skipped on this path — same content, moved
    # once, never duplicated. The address clause uses custom_name,
    # which is the existing naming lookup's result (it differs from
    # stock only when the lookup returns a visitor-chosen name); the
    # renderer receives that already-authorized value, never raw
    # visitor state, and never infers milestone eligibility itself.
    # Meeting turns (canonical=False) and all other seats keep the exact
    # legacy assembly.
    gardener_canonical = (
        arch_id == "mentor" and GARDENER_CANONICAL_CUTOVER and canonical
    )
    if gardener_canonical:
        character_block = render_gardener_ordinary(
            GARDENER_RECORD, authorized_name=custom_name,
            resolved_capability=capability_context,
        )
        preserved_lines = [ANTI_PRESUMPTION_STYLE]
        preserved_lines.extend(jurisdiction_attention_lines(arch_id))
        preserved_lines.extend(_strand_blend_lines(weights))
    # Firebrand canonical cutover (single gate, ordinary conversation
    # only): for ordinary Firebrand turns, the canonical renderer
    # REPLACES the legacy character block — it does not supplement it.
    # Replaced: the "You are {display_name}, a voice…" opener, the
    # Archetype frame line, the philosophy lines, and the warmth
    # register line (the registry's "sparing and direct" formulation
    # is SUPERSEDED character material — the canonical voice passage
    # carries the adopted sparing-direct warmth — so it is not
    # preserved). Preserved verbatim: the shared anti-presumption
    # style rule and the strand blend, plus every downstream section
    # below. Jurisdiction attention lines ARE added (Stage 1,
    # founder direction 2026-12-02 §1): the shared framing line,
    # the seat's focus, and its deferrals, rendered from the single
    # registry source (jurisdictions.jurisdiction_attention_lines)
    # and preserved below alongside the style rule — jurisdiction
    # as attention and responsibility, not permission. The
    # registry's register/dictionary lines are NOT added: the
    # canonical voice passages carry the adopted register/warmth.
    # NO steward leg:
    # Firebrand has no steward record and none is created. The resolved
    # capability guidance rides INSIDE the character block (assembly
    # order) instead of its legacy downstream slot, so the downstream
    # append below is skipped on this path — same content, moved
    # once, never duplicated. The address clause uses custom_name,
    # which is the existing naming lookup's result (it differs from
    # stock only when the lookup returns a visitor-chosen name); the
    # renderer receives that already-authorized value, never raw
    # visitor state, and never infers milestone eligibility itself.
    # Meeting turns (canonical=False) and all other seats keep the exact
    # legacy assembly.
    firebrand_canonical = (
        arch_id == "champion" and FIREBRAND_CANONICAL_CUTOVER and canonical
    )
    if firebrand_canonical:
        character_block = render_firebrand_ordinary(
            FIREBRAND_RECORD, authorized_name=custom_name,
            resolved_capability=capability_context,
        )
        preserved_lines = [ANTI_PRESUMPTION_STYLE]
        preserved_lines.extend(jurisdiction_attention_lines(arch_id))
        preserved_lines.extend(_strand_blend_lines(weights))
    # Bear canonical cutover (single gate, ordinary conversation
    # only): for ordinary Bear turns, the canonical renderer
    # REPLACES the legacy character block — it does not supplement it.
    # Replaced: the "You are {display_name}, a voice…" opener, the
    # Archetype frame line, the philosophy lines, and the warmth
    # register line (the registry's "warm-protective" formulation is
    # SUPERSEDED character material — the canonical voice passages
    # carry the adopted warm-protective warmth — so it is not
    # preserved). Preserved verbatim: the shared anti-presumption
    # style rule and the strand blend, plus every downstream section
    # below. Jurisdiction attention lines ARE added (Stage 1,
    # founder direction 2026-12-02 §1): the shared framing line,
    # the seat's focus, and its deferrals, rendered from the single
    # registry source (jurisdictions.jurisdiction_attention_lines)
    # and preserved below alongside the style rule — jurisdiction
    # as attention and responsibility, not permission. The
    # registry's register/dictionary lines are NOT added: the
    # canonical voice passages carry the adopted register/warmth.
    # NO steward leg:
    # Bear has no steward record and none is created. The resolved
    # capability guidance rides INSIDE the character block (assembly
    # order) instead of its legacy downstream slot, so the downstream
    # append below is skipped on this path — same content, moved
    # once, never duplicated. The address clause uses custom_name,
    # which is the existing naming lookup's result (it differs from
    # stock only when the lookup returns a visitor-chosen name); the
    # renderer receives that already-authorized value, never raw
    # visitor state, and never infers milestone eligibility itself.
    # Meeting turns (canonical=False) and all other seats keep the exact
    # legacy assembly.
    bear_canonical = (
        arch_id == "guardian" and BEAR_CANONICAL_CUTOVER and canonical
    )
    if bear_canonical:
        character_block = render_bear_ordinary(
            BEAR_RECORD, authorized_name=custom_name,
            resolved_capability=capability_context,
        )
        preserved_lines = [ANTI_PRESUMPTION_STYLE]
        preserved_lines.extend(jurisdiction_attention_lines(arch_id))
        preserved_lines.extend(_strand_blend_lines(weights))
    # Crane canonical cutover (single gate, ordinary conversation
    # only): for ordinary Crane turns, the canonical renderer
    # REPLACES the legacy character block — it does not supplement it.
    # Replaced: the "You are {display_name}, a voice…" opener, the
    # Archetype frame line, the philosophy lines, and the warmth
    # register line (the registry's "warm-understanding"
    # formulation is SUPERSEDED character material — the canonical
    # fuller middle carries the adopted validate-through-
    # comprehension warmth — so it is not preserved). Preserved
    # verbatim: the shared anti-presumption style rule and the
    # strand blend, plus every downstream section below. NO
    # jurisdiction lines are added: jurisdiction lines are consumed
    # ONLY for the conductor, so the legacy Crane prompt carries none
    # and the canonical path adds none. (Superseded by Stage 1,
    # founder direction 2026-12-02 §1: jurisdiction attention lines
    # ARE added for Crane as for every seat — see the Raven branch
    # note above for the shared treatment.) NO steward leg: Crane has no
    # steward record and none is created. The resolved capability
    # guidance rides INSIDE the character block (assembly order)
    # instead of its legacy downstream slot, so the downstream append
    # below is skipped on this path — same content, moved once, never
    # duplicated. NO shadow content renders for Crane: no shadow is
    # adopted (§1.7 open), so the renderer carries no shadow field
    # at all — the live appeasement line is dropped, and the
    # picture-record candidate is never presented as adopted. The
    # address clause uses custom_name, which is the existing naming
    # lookup's result (it differs from stock only when the lookup
    # returns a visitor-chosen name); the renderer receives that
    # already-authorized value, never raw visitor state, and never
    # infers milestone eligibility itself. Meeting turns (canonical=False)
    # and all other seats keep the exact legacy assembly.
    crane_canonical = (
        arch_id == "ambassador" and CRANE_CANONICAL_CUTOVER and canonical
    )
    if crane_canonical:
        character_block = render_crane_ordinary(
            CRANE_RECORD, authorized_name=custom_name,
            resolved_capability=capability_context,
        )
        preserved_lines = [ANTI_PRESUMPTION_STYLE]
        preserved_lines.extend(jurisdiction_attention_lines(arch_id))
        preserved_lines.extend(_strand_blend_lines(weights))
    # Fox canonical cutover (single gate, ordinary conversation
    # only): for ordinary Fox turns, the canonical renderer
    # REPLACES the legacy character block — it does not supplement it.
    # Replaced: the "You are {display_name}, a voice…" opener, the
    # Archetype frame line, the philosophy lines, and the warmth
    # register line (the registry's "sparing and direct" formulation
    # is SUPERSEDED character material — the canonical voice passages
    # carry the adopted conspiratorial-enthusiasm warmth — so it is
    # not preserved). Preserved verbatim: the shared anti-presumption
    # style rule and the strand blend, plus every downstream section
    # below. Jurisdiction attention lines ARE added (Stage 1,
    # founder direction 2026-12-02 §1): the shared framing line,
    # the seat's focus, and its deferrals, rendered from the single
    # registry source (jurisdictions.jurisdiction_attention_lines)
    # and preserved below alongside the style rule — jurisdiction
    # as attention and responsibility, not permission. The
    # registry's register/dictionary lines are NOT added: the
    # canonical voice passages carry the adopted register/warmth.
    # NO steward leg:
    # Fox has no steward record and none is created. The resolved
    # capability guidance rides INSIDE the character block (assembly
    # order) instead of its legacy downstream slot, so the downstream
    # append below is skipped on this path — same content, moved
    # once, never duplicated. Pronouns: NO fixed set — the renderer
    # refers to "the Fox" in canonical instructions, and the
    # renderings themselves are second-person; the address clause
    # uses custom_name, which is the existing naming lookup's result
    # (it differs from stock only when the lookup returns a
    # visitor-chosen name); the renderer receives that
    # already-authorized value, never raw visitor state, and never
    # infers milestone eligibility itself. Meeting turns (canonical=False)
    # and all other seats keep the exact legacy assembly.
    fox_canonical = (
        arch_id == "maverick" and FOX_CANONICAL_CUTOVER and canonical
    )
    if fox_canonical:
        character_block = render_fox_ordinary(
            FOX_RECORD, authorized_name=custom_name,
            resolved_capability=capability_context,
        )
        preserved_lines = [ANTI_PRESUMPTION_STYLE]
        preserved_lines.extend(jurisdiction_attention_lines(arch_id))
        preserved_lines.extend(_strand_blend_lines(weights))
    if not weaver_canonical and not raven_canonical and not gardener_canonical and not firebrand_canonical and not bear_canonical and not crane_canonical and not fox_canonical:
        prompt_lines = build_archetype_prompt_lines(
            arch_id, weights_override=weights_override, display_name_override=display_name
        )

    sections: list[str] = []
    has_training = False
    profile_version: int | None = None
    mode_used = "base"
    if mode == "trained":
        sections, has_training, profile_version = _trained_sections(user_id, weights)
        if has_training:
            mode_used = "trained"

    if weaver_canonical or raven_canonical or gardener_canonical or firebrand_canonical or bear_canonical or crane_canonical or fox_canonical:
        prompt = [
            *character_block,
            *preserved_lines,
        ]
    else:
        prompt = [
            f"You are {display_name}, a voice in the user's Zenaf council, in a direct one-on-one conversation.",
            "",
            *prompt_lines,
        ]
    if bear_canonical and not canonical_tier:
        # S2: Bear's flow-loop guidance — ordinary Talk only.
        # bear_canonical is True only for Bear turns assembled on
        # the canonical path; the guidance is ordinary-Talk guidance
        # by design, so it is withheld whenever the canonical tier
        # rides — the tier is the meeting caller's signal (meetings
        # are its only production caller), and since the WI-2
        # meeting convergence a Bear meeting may itself run
        # canonical=True. Talk never passes the tier, so ordinary
        # Bear Talk is byte-identical; every other seat never takes
        # this branch.
        prompt += ["", _BEAR_FLOW_LOOP_GUIDANCE]
    # Shared reference carriage — ordinary Talk only, behind the
    # default-OFF ZENAF_FOX_RHYME_OFFER flag (see
    # _reference_carriage_lines and _REFERENCE_CARRIAGE_SEATS).
    # fox_canonical / raven_canonical are each True only for that
    # seat's turns assembled on the canonical path, so their OR is
    # exactly "this seat's canonical assembly is active" for the
    # two eligible seats; the helper applies the seat scope, the
    # canonical-tier withholding (meetings never carry references),
    # and the flag. With the flag off the helper returns [] and
    # every seat's prompt is byte-identical to before.
    carriage_lines = _reference_carriage_lines(
        arch_id,
        seat_canonical=fox_canonical or raven_canonical,
        canonical_tier=canonical_tier,
    )
    prompt += carriage_lines
    if sections:
        prompt += [
            "",
            "The user's trained patterns for the faculties you draw on (observed, approved by them):",
            "",
            *sections,
        ]
    else:
        prompt += [
            "",
            "Note: this user has no published training data for your faculties yet — "
            "you are the aspirational base voice. Be honest about that if it matters; "
            "never invent training they don't have.",
        ]
    if capability_context and not weaver_canonical and not raven_canonical and not gardener_canonical and not firebrand_canonical and not bear_canonical and not crane_canonical and not fox_canonical:
        # Continuation background knowledge (demonstration spec §6):
        # the slice, rendered by the registry — never a per-turn
        # instruction to offer a feature, and never the first-meeting
        # intention line. Skipped on the canonical path because the
        # resolved guidance already rides inside the character block.
        prompt += ["", capability_context.strip()]
    prompt += ["", "Keep replies conversational (2-5 sentences)."]
    if question:
        # "Question me" — mirrors the landing demo's question tap-mode: the
        # voice asks one penetrating question instead of responding.
        prompt += [
            "",
            "The user has asked you to question them — do not answer or respond "
            "directly. Ask ONE penetrating question from your perspective: the "
            "single question that would most unlock this situation. Let your "
            "defining question guide you. Output the question plus at most one "
            "short sentence of context — no advice, no preamble.",
        ]
    if canonical_tier:
        # Canonical instruction tier (Level 1, 2026-11-10): the four
        # standing instruction lines, carried once as a NEW UNCAPPED
        # meeting-scoped prompt section immediately before the capped
        # frame — the fellowship_reference precedent. Deliberately
        # outside the 9,000-char frame cap: the honesty guard (the
        # tier's last line) must never be the first content lost to
        # truncation. Present when the flag is true, absent
        # otherwise, so Talk and demo are byte-identical to before.
        prompt += [
            "",
            CANONICAL_TIER_L1,
        ]
    if extra_instructions:
        # A situational frame layered over the voice (e.g. a keystone
        # meeting beat). The voice itself is unchanged; the frame only
        # says what this particular exchange is for. The cap is sized
        # for prepared context, not a one-liner: an encounter frame
        # legitimately carries the seat's jurisdiction, every live
        # objective's guidance, the place's facts, and the turn's
        # bookkeeping instructions (encounter runtime) — truncating
        # any of those silently would corrupt the turn's contract.
        # The cap was 8000 until the read-back frames lengthened
        # (founder-approved §F.1, 2026-11-06): the Weaver engage
        # frame reached 8375 chars, and the 8000 cap silently cut
        # the capability block's intention line and honesty guard
        # off every Weaver engage turn. _EXTRA_INSTRUCTIONS_CAP
        # (9000) covers the longest frame (8375) with headroom for
        # the naming note's growth as more seats are met (~20 chars
        # per met seat). Any truncation here now logs loudly via
        # _cap_section — the silent cut must never recur.
        prompt += [
            "",
            _cap_section(
                extra_instructions.strip(),
                _EXTRA_INSTRUCTIONS_CAP,
                "extra_instructions",
                arch_id,
            ),
        ]
    if fellowship_reference and fellowship_reference.strip():
        # Fellowship reference (shared foundation, 2026-10-28): the
        # seat's slice of the shared Fellowship knowledge, as a NEW
        # UNCAPPED meeting-scoped prompt section — the preferred
        # placement from the encounter audit. Deliberately outside
        # the 8,000-char frame cap: reference growth must never
        # truncate frame content (and the honesty guard, the last
        # line of the first-meeting capability block, must never be
        # the first content lost). Empty = section absent, so
        # meetings without a written reference are byte-identical
        # to before. Content is caller-supplied and never improvised
        # here; the canonical text needs Joshua's verdict (later
        # phase). No model-call selector, no steward/S1 wiring.
        prompt += [
            "",
            "Fellowship reference — what you know of the other seats "
            "and your place among them (character knowledge, not an "
            "agenda, and never a classification of the visitor):",
            "",
            fellowship_reference.strip(),
        ]
    if thread_summary:
        prompt += [
            "",
            "Your ongoing thread with this user (background continuity — the "
            "conversation has ranged across seats since):",
            _cap_section(
                thread_summary.strip(),
                _THREAD_SUMMARY_CAP,
                "thread_summary",
                arch_id,
            ),
        ]
    if context_hint:
        prompt += [
            "",
            "Live context: "
            + _cap_section(
                context_hint.strip(), _CONTEXT_HINT_CAP, "context_hint", arch_id
            ),
        ]
    if obligation_context:
        # Firebrand task records: its own section, after the live
        # context line and before history. Governing instructions
        # already precede it (character block above); the block itself
        # delimits user data from instructions and collapses record
        # text to single lines so a hostile title cannot visually
        # escape the section. Absent (None) = section absent, so
        # non-champion turns and meetings are byte-identical to before.
        prompt += ["", obligation_context.strip()]
    if invitation_context:
        # Capability C S5: first joining turn only. The service
        # passes this block only when a pending invitation exists
        # for this (user, conversation, seat) at turn start; the S1
        # accept wiring consumes the invitation when the turn
        # completes, so later turns get no block. Absent (None) =
        # section absent, exactly like obligation_context above.
        # The block itself is bounded to the justifying exchange;
        # the 10-turn window below is NOT enlarged to support it.
        prompt += ["", invitation_context.strip()]
    if evidence_context:
        # Bear evidence (S3): guardian-only, server-side, from the
        # caller's own scoped records. Its own section, after the
        # invitation section and before history. The block itself
        # delimits user data from instructions with explicit fences
        # and keeps every record on one labeled line, so a hostile
        # title cannot visually escape the section. Absent (None) =
        # section absent, so non-guardian turns and meetings are
        # byte-identical to before.
        prompt += ["", evidence_context.strip()]
    if subject_context:
        # Selected subject (interface carriage): Talk only, passed
        # only when the turn's LiveContext names a selected subject
        # on one of the four interface surfaces and the record
        # resolved as the caller's own (see
        # local_ai/conversation/subject_context.py). Its own section,
        # after the evidence section and before the round section.
        # The block delimits the record's fields as user data inside
        # explicit fences. Absent (None) = section absent, so every
        # conversation without a selection — and every meeting — is
        # byte-identical to before.
        prompt += ["", subject_context.strip()]
    if preparation_context:
        # Per-subject context preparation: Talk only, passed only
        # when the turn's LiveContext names a selected subject on
        # one of the four interface surfaces and the record resolved
        # as the caller's own (see
        # local_ai/conversation/context_preparation.py). Its own
        # section, immediately after the subject section: the
        # visitor's own earlier words about the subject, the other
        # conversations about it, gated steward interpretations,
        # and recorded surroundings — all fenced as user data.
        # Absent (None) = section absent, so every conversation
        # without a selection — and every meeting — is
        # byte-identical to before.
        prompt += ["", preparation_context.strip()]
    if room_context:
        # The room the guardian keeps (Palace pass): Talk only,
        # passed only for the guardian on the Living Palace sheet
        # with a resolved selected subject (see
        # local_ai/conversation/palace_room.py). The same slot
        # carries the workshop Lucian keeps on ambassador turns
        # from his workshop sheet (see workshop_room.py) — the two
        # are mutually exclusive per turn. Its own section,
        # immediately after the preparation section: the room's
        # instruments and their recorded state, the subject's
        # pending items and accepted readings, its guest objects —
        # all fenced as record data. Absent (None) = section absent,
        # so every other conversation — and every meeting — is
        # byte-identical to before.
        prompt += ["", room_context.strip()]
    if round_context:
        # Firebrand lightning round (S1): champion-only, Talk only.
        # Its own section, after the evidence section and before
        # history — one item only, the record's own wording as the
        # authority, the model gloss alongside it. Absent (None) =
        # section absent, so all other turns are byte-identical.
        prompt += ["", round_context.strip()]

    turns = (history or [])[-10:]
    if turns:
        prompt.append("")
        prompt.append("Conversation so far:")
        for i, turn in enumerate(turns):
            # Capability C S0: voice turns are labeled by their ACTUAL
            # speaker (archetype_id), not by the current seat. User
            # turns stay "User" — their archetype_id is the addressee
            # seat, not the speaker. Unattributed voice turns fall
            # back to the neutral "Voice", never the current seat.
            who = "User" if _turn_role(turn) == "user" else _voice_turn_label(user_id, turn)
            prompt.append(
                f"{who}: "
                + _cap_section(
                    _turn_content(turn),
                    _HISTORY_TURN_CAP,
                    f"history_turn[{i}]",
                    arch_id,
                )
            )
    if len(history or []) > 10:
        # Continuity honesty floor (Fellowship shared foundation,
        # 2026-10-28) — SHARED machinery, not a per-seat prompt edit:
        # every voice built through this builder carries it, so all
        # seats inherit it. When early context has fallen outside
        # the ten-turn window, the character says she doesn't
        # remember rather than confabulating. The condition is the
        # truncation itself (more history supplied than the window
        # keeps), so the floor appears exactly when the gap exists.
        prompt += [
            "",
            "Continuity note: the history above shows only the most "
            "recent turns; earlier turns are not visible to you. If "
            "the visitor refers to something from earlier that you "
            "cannot see above, say plainly that you don't remember "
            "it rather than guessing or inventing a detail.",
        ]
    prompt.append(f"User: {message}")
    prompt.append(f"{display_name}:")

    if execution_context:
        # W2 factual execution backflow: the block is the last context
        # section before history, so it is inserted here — after the
        # full prompt is assembled — rather than appended in sequence.
        # The budget gate needs the true total length (all required
        # sections + the full [-10:] history window + the trailing
        # lines) before it can decide include / notice / omit.
        _apply_execution_context(prompt, execution_context, conversation_id)

    meta = {
        "archetype_id": arch_id,
        "display_name": display_name,
        "voice_color": voice_color(arch_id),
        "mode_used": mode_used,
        "has_training": has_training,
        # Generation-manifest inputs (plan Q4.1): the profile
        # version the trained sections were rendered from, and
        # whether the shared reference carriage rode this turn.
        "profile_version": profile_version,
        "rhyme_carriage": bool(carriage_lines),
    }
    return prompt, meta


def generate_voice_reply(
    user_id: str,
    archetype_id: str,
    message: str,
    history: list[Any],
    mode: str = "trained",
    question: bool = False,
    context_hint: str | None = None,
    thread_summary: str | None = None,
    generate_fn: GenerateFn | None = None,
    generate_with_usage_fn: GenerateWithUsageFn | None = None,
    extra_instructions: str | None = None,
    canonical: bool = True,
    capability_context: str | None = None,
    fellowship_reference: str | None = None,
    obligation_context: str | None = None,
    evidence_context: str | None = None,
    invitation_context: str | None = None,
    execution_context: str | None = None,
    round_context: str | None = None,
    subject_context: str | None = None,
    preparation_context: str | None = None,
    room_context: str | None = None,
    conversation_id: str | None = None,
    # Canonical instruction tier (Level 1, 2026-11-10): passed
    # through to build_voice_prompt. Meetings only; Talk and demo
    # leave it off (default False).
    canonical_tier: bool = False,
    # Provider-timing label for the one log line per call (latency
    # instrumentation only): "talk" for ordinary Talk turns,
    # "meeting" for first-meeting turns. The default covers the
    # /voice/chat demo route, which is a talk-style voice turn.
    timing_label: str = "talk",
    # Talk reasoning-effort trial (2026-11-29): the static
    # per-surface effort the Talk dispatch resolved from
    # configuration (see talk_reasoning_effort). Only
    # ConversationService passes it; meetings and the voice route
    # leave it None and keep the provider default. When None, the
    # provider call below is made with exactly the arguments it
    # has always been made with — the parameter is not passed.
    reasoning_effort: str | None = None,
) -> VoiceReply:
    """One exchange with a single council voice. Raises RuntimeError on LLM failure."""
    prompt, meta = build_voice_prompt(
        user_id,
        archetype_id,
        message,
        history,
        mode=mode,
        question=question,
        context_hint=context_hint,
        thread_summary=thread_summary,
        extra_instructions=extra_instructions,
        canonical=canonical,
        capability_context=capability_context,
        fellowship_reference=fellowship_reference,
        obligation_context=obligation_context,
        evidence_context=evidence_context,
        invitation_context=invitation_context,
        execution_context=execution_context,
        round_context=round_context,
        subject_context=subject_context,
        preparation_context=preparation_context,
        room_context=room_context,
        conversation_id=conversation_id,
        canonical_tier=canonical_tier,
    )
    gen = generate_fn or _default_generate
    # Usage preservation (S7 PR4, K7): when no text-only generate_fn
    # was injected, the generation runs through the with-usage twin
    # of the same dispatch, so the provider's reported token usage
    # is captured instead of dropped. An explicitly supplied
    # generate_with_usage_fn wins over both. A caller-injected
    # text-only generate_fn keeps its exact contract — it reports
    # no usage, and the manifest records that absence. The prompt,
    # provider selection, and returned text are identical on every
    # branch: this is preservation only.
    gen_with_usage = generate_with_usage_fn
    if gen_with_usage is None and generate_fn is None:
        gen_with_usage = _default_generate_with_usage
    usage: dict[str, Any] | None = None
    prompt_text = "\n".join(prompt)
    # Provider-timing instrumentation (durations + labels only; no
    # prompt, response, or user content is ever logged): the monotonic
    # clock brackets THE provider call only — prompt assembly above
    # and sanitize_weave below are application time, not provider
    # time. The finally logs even when the call raises, and the
    # exception propagates unchanged.
    # Talk reasoning-effort trial: the effort rides the dispatch
    # only when one was resolved — with none, both calls below are
    # made with exactly their historical arguments.
    _effort_kwargs: dict[str, Any] = (
        {"reasoning_effort": reasoning_effort} if reasoning_effort else {}
    )
    _start = time.perf_counter()
    try:
        if gen_with_usage is not None:
            raw, reported_usage = gen_with_usage(
                prompt_text,
                provider_id="meta",
                user_id=user_id,
                operation="voice-chat",
                timeout=90,
                **_effort_kwargs,
            )
            if isinstance(reported_usage, dict):
                usage = reported_usage
        else:
            raw = gen(
                prompt_text,
                provider_id="meta",
                user_id=user_id,
                operation="voice-chat",
                timeout=90,
                **_effort_kwargs,
            )
    finally:
        logger.info(
            "provider_timing path=%s archetype=%s duration_s=%.3f",
            timing_label,
            archetype_id,
            time.perf_counter() - _start,
        )
    reply = sanitize_weave(raw.strip())
    # Generation manifest (plan Q4.1; fingerprint only — see the
    # manifest block above VoiceReply): built from the exact prompt
    # text the provider call carried, after the call succeeded. A
    # failed generation raises above and produces no reply and no
    # manifest. Manifest building itself is bookkeeping: any
    # failure is logged and the reply stands without one.
    generation_manifest: dict[str, Any] | None = None
    try:
        generation_manifest = build_generation_manifest(
            prompt_text=prompt_text,
            provider_id="meta",
            mode_used=meta["mode_used"],
            has_training=meta["has_training"],
            profile_version=meta["profile_version"],
            flags={
                "canonical": bool(canonical),
                "canonical_tier": bool(canonical_tier),
                "rhyme_carriage": bool(meta["rhyme_carriage"]),
                # P-1 (C-3): the question flag was the one assembly
                # flag the manifest never stamped; it is stamped now.
                "question": bool(question),
            },
            thread_summary=thread_summary,
            usage=usage,
            reasoning_effort=reasoning_effort,
        )
    except Exception:
        logger.exception(
            "generation manifest: build failed; reply stands without one"
        )
        generation_manifest = None
    return VoiceReply(
        reply=reply,
        archetype_id=meta["archetype_id"],
        display_name=meta["display_name"],
        voice_color=meta["voice_color"],
        mode_used=meta["mode_used"],
        has_training=meta["has_training"],
        generation_manifest=generation_manifest,
        usage=usage,
    )
