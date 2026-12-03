"""Remediation S3 — capability access: the invoke trailer, the
registry, and the executor.

The founder's distinction (2026-11-28) governs this module: context
preparation gives a seat knowledge selected BEFORE the response;
capability access lets the seat recognize mid-encounter what
computation it needs and actually obtain it. The conversation
service's provider path is prompt-string-in / text-out with no
structured tool channel (the Build Room's native tool-calling lives
on its separate participant channel), so — per the remediation
proposal's decision rule — access rides the conversation service's
OWN proven pattern: a bookkeeping trailer in the seat's reply, in
the noting trailer's discipline (``noting.py``). Exactly one
mechanism; no provider tools channel is built here.

The grammar: a reply may end with invocation lines ::

    [[invoke: temporal.hypothetical {"project_id": "<id or name>", "deltas": {...}}]]

parsed at the ConversationService seam immediately after the noting
trailer is stripped, and stripped from the reply before delivery in
all cases. Execution is GROUPED (remediation S7 PR3, the founder's
grouping terms, 2026-11-29): at most THREE invocations execute from
one reply, at most ONE of them proposal-writing; grouped reads run
first, against the record as of the turn's start, and the single
write runs last — grouped independent operations, never successive
dependent inquiry. All results return to the seat together through
ONE combined follow-up generation (the service's work); this
module owns the grammar, the registry, the group planner, and the
execution.

The registry is code-declared. S3's two capabilities are
READ-ONLY — they read the deterministic temporal machinery and
persist nothing:

* ``temporal.standing`` — the undertaking's recorded standing:
  the latest diagnosis proposal's stored arrangement summary when
  one exists, else the fold's spans for the project. With NO
  project_id, the whole portfolio's recorded standing (remediation
  F1): the fold's spans for every undertaking plus the capacity
  headline — the same fold, and the same persons summary, the
  ``/temporal/standing`` endpoint serves.
* ``temporal.hypothetical`` — a what-if recomputation through
  ``context_preparation.temporal_recompute`` (effort / capacity /
  dependency / priority deltas and toggles); reserves nothing,
  changes nothing. When no diagnosis is recorded for the
  undertaking, the recompute runs over a TRANSIENT in-memory
  assembly of the current record (remediation S7) — the same
  construction the durable path persists, held only for the
  computation — so an unknown result can inform further inquiry
  (provisional estimates as effort deltas, recomputed) instead
  of terminating it. Still nothing persisted.

Remediation S5 adds two WRITE capabilities — the diagnosis
faculties. They create and correct diagnosis PROPOSALS only (the
governance-registered proposal store): never a VE decision,
never canonical tasks, never establishment — establishment
remains the visitor's act (ruling §1):

* ``temporal.diagnose`` — assemble/compute a scaffold diagnosis
  for an undertaking (record-derived for a recorded project,
  template-scaffolded for a new one). The scaffold and its
  computation return to the seat, which may AUTHOR the diagnosis
  in its follow-up reply via a ``[[diagnosis-patch: {...}]]``
  trailer (see :func:`parse_diagnosis_patch`): the patch lands
  as a new ``seat_authored`` version whose narrative is the
  seat's reply text, verbatim.
* ``temporal.correct`` — apply a correction patch as a
  ``visitor_corrected`` version, the visitor's verbatim words
  carried as evidence, distinct from the patch interpretation.

The Shared Faculty of Discovery (founder direction, 2026-11-29)
adds the investigation step in front of addressing. PR-D1 put
deterministic direct addressing beneath this seam (a project
reference may be the undertaking's id or its name as the visitor
calls it; see ``local_ai/conversation/discovery.py``). PR-D2
adds one seat-general READ capability on the same resolver:

* ``records.discover`` — the candidate records a query matches
  in the caller's own Vision Execution records (title, kind, id,
  and for projects the status and recorded effort), through the
  resolver's own title/containment semantics, with near titles
  as marked suggestions when matches are few or none. Discovery
  results carry ids because they are machine-facing apparatus
  the seat then addresses computations with. Discovery reads
  only and writes nothing — in particular it never touches the
  conversation's selected subject or any subject state: a seat
  may investigate several undertakings in one conversation
  while the interface-selected subject stays as the interface
  set it.

THE ACCUMULATION GATE (founder's ruling, 2026-11-28 10:55 PT;
flip 2026-12-02): durable diagnosis accumulation for ordinary
visitors was gated until the diagnosis governance work was
complete (whole-VE-store erasure coverage + takeout extension —
S4's completion). That precondition is now implemented on main:
``diagnosis_proposals`` sits in ``ERASURE_COVERED_TABLES`` with
its reference columns and wipe order (vision_execution/storage),
and diagnosis proposals are exported in takeout v3
(identity/service ``build_takeout``) — verified first-hand in
the Stage 0(a) reconciliation, 2026-12-02. Per the founder
Seat-Function Direction 2026-12-02 §3, the gate therefore now
defaults OPEN in every environment: both write capabilities sit
behind ``ZENAF_DIAGNOSIS_ACCUMULATION``, and only an explicit
env "0" (or other non-affirmative value) closes it. With the
gate closed they are refused with a plain recorded reason, the
seat keeps its read capabilities and its prose, and nothing is
created. The gate lives HERE, at the conversational write seam;
the library functions (assemble / propose / edit) are unchanged.

Shared faculties (founder's ruling §1): the registry is not
seat-gated. Every seat may invoke; jurisdiction shapes a seat's
attention and judgment, not its basic faculties. The invoking seat
is attributed on every record.

Persistence discipline (ruling §2): read-only does not mean
persistence-free, and no new archive is created. An execution's
record rides the assistant message's own context_json in the
existing conversation store (ordinary conversational retention +
operational telemetry), built by :func:`invocation_record` —
capability, a HASH of the args, the seat, the status, the basis
stamps, the duration, and a bounded result summary. Remediation
S7 K9 (founder-approved 2026-11-29, under the existing content
lifecycle governance) adds the args themselves to the record: a
bounded structured copy alongside the hash, so the chain
intention → attempt → actual → interpretation → correction
stays reconstructable — with two disciplines preserved exactly.
``visitor_words`` stays hash-only (the visitor's words live in
the conversation record itself and, when a correction lands, in
the proposal's governed authorship evidence), and an over-cap
payload stays hash-only with an honest truncation marker. The
carrier does not change: the records ride the conversations
store, which coverage/2 names as outside Scope S erasure, under
ordinary conversational retention — deleted with their
conversation, never exported by takeout, never training
material. Preservation introduces no new store, table, or
retention class, and makes nothing retention-exempt,
export-exempt, or training-eligible that was not before.
Temporary computation itself persists nothing: neither
read capability writes a decision, a proposal, or a canonical
record; the write capabilities write proposal material only,
under the accumulation gate above.

Bounded validation recovery (PR-D5 — the founder's accepted
provision, 2026-11-29: "Validation errors return
mid-conversation; the model self-corrects (one retry, then it
admits failure and offers a handoff)"). A diagnosis/correction
patch refused on validation — the governed grammar's own
refusal type, ``DiagnosisPatchRefused`` — is no longer a dead
end: the refusal result carries the real per-op schema
(``temporal_diagnosis.patch_refusal_schema``: the attempted
ops' shapes, or the full sanctioned grammar when the patch
reached outside it, with the diagnosis's open question ids —
the ids ``questions_resolved`` takes), the write advertisement
carries the compact op schema as machine-facing apparatus, and
the conversation service permits the seat ONE bounded
same-turn retry of the refused write (see the service seam).
Whole-patch validation semantics are unchanged: a refused
patch applies nothing, on either attempt. Gate refusals and
state refusals (conflict / not-found) are not validation
errors and never trigger a retry.

Argument-shape validation (context organization pass,
2026-11-29) extends the same pattern to the invocation's own
arguments. Until this pass, an argument key outside a
capability's grammar was silently ignored — worst at
``temporal.standing``, where a reference written under the
wrong key (``project`` for ``project_id``) silently degraded
the invocation to the portfolio form and the record showed
``ok`` at a different scope than the trailer named. Now the
executor validates args against the capability's sanctioned
keys before anything dispatches: an unrecognized key, or a
``project_id`` of the wrong type, is a VALIDATION refusal in
the D5 shape — the result names what was wrong, its detail
carries ``refusal_kind``/``refusal_schema`` for the record,
the follow-up shows the seat the sanctioned shape, and a
write refused this way earns the same one bounded retry.
Nothing executes on a malformed invocation: no silent scope
change, no silently coerced value, no silently dropped key.
A refusal reports the invocation's outcome only — it is not
evidence about what the record holds (the no-match epistemic
discipline applies to argument refusals exactly as to search
outcomes).

This module never raises on text input (the parser) and isolates
every execution failure into a ``failed`` result (the executor):
a broken invocation degrades to a stripped block and a recorded
refusal — never a broken turn, never visitor-visible markup.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from local_ai.conversation import discovery as _discovery

logger = logging.getLogger(__name__)

#: The invoke marker — the noting marker's sibling. A span runs
#: from the marker to the first ``]]`` on the same line (the noting
#: grammar's bound; args therefore cannot contain a literal ``]]``).
INVOKE_MARKER = "[[invoke:"

#: Bounds — part of the grammar, like the noting caps.
MAX_SUMMARY_CHARS = 700

#: Group bounds (remediation S7 PR3 — the founder's grouping
#: terms, 2026-11-29): at most three invocations execute from one
#: reply; at most one of them may write proposals; exactly one
#: combined follow-up generation carries the group's results.
#: No loop: invocations in the follow-up are refused, as before.
MAX_INVOCATIONS_PER_REPLY = 3
MAX_WRITES_PER_GROUP = 1

#: The bound-refusal reasons, named in the refused member's
#: record and in the follow-up's refused-members note, so a bound
#: refusal is never a silent drop.
GROUP_COUNT_REASON = "group bound: at most three invocations per reply"
GROUP_WRITE_REASON = (
    "group bound: at most one proposal-writing invocation per group"
)

#: The basis marker carried by a grouped read that ran alongside
#: a write: the read was computed against the record as it stood
#: before this turn's write — the group's write is never reflected
#: in a sibling read.
TURN_START_BASIS_NOTE = "record as of this turn's start"

_NAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.-]*")
_SPAN_RE = re.compile(r"\[\[invoke:\s*([A-Za-z][A-Za-z0-9_.-]*)\s*(.*?)\s*\]\]")


# ---------------------------------------------------------------------------
# the advertisement — seat context's honest claim (context_preparation)
# ---------------------------------------------------------------------------

#: The capability advertisement restored by remediation S3 (the S0
#: removal's condition: the advertisement returns only as part of
#: the wiring that makes it executable — this module is that
#: wiring). Seat-general: it names the faculties every seat holds,
#: the exact syntax, and the honesty discipline.
CAPABILITY_ADVERTISEMENT = (
    "- When a computed figure would "
    "inform your answer, end your reply with "
    '[[invoke: temporal.standing {"project_id": "<id or name>"}]] '
    "(a stored arrangement replayed if a diagnosis is recorded, "
    "else spans — it computes nothing, "
    "cannot answer feasibility for an undertaking with no "
    "recorded diagnosis) or "
    '[[invoke: temporal.hypothetical {"project_id": "<id or name>", '
    '"deltas": {"capacity_hours_per_week": 20}}]] '
    "(the only capability that derives a finish or feasibility, "
    "under inputs you state; "
    "reserves nothing). "
    # Direct addressing (Shared Faculty of Discovery, PR-D1):
    # the reference may be the undertaking's name as the visitor
    # calls it; resolution is deterministic, beneath the seam.
    "project_id: an id or its name as the visitor calls it; "
    "an ambiguous name returns its candidates: ask which is "
    "meant, never guess. "
    # Discovery (Shared Faculty of Discovery, PR-D2): the
    # investigation step for a reference the seat cannot yet
    # address — the shared resolver's candidate set, returned
    # with the ids computations are addressed with.
    "To investigate a reference you cannot yet address, "
    '[[invoke: records.discover {"query": "<words>"}]] '
    "returns matching records from the visitor's own record. "
    "Never present a figure as "
    "computed unless a result came back this turn. "
    # The grouping rule (remediation S7 PR3): bounded grouped
    # invocation, machine-facing apparatus — reads against the
    # turn-start record, the one write last, one combined result.
    "Grouped invocations: up to three per reply, at most "
    "one proposal-writing; reads use the turn-start "
    "record; results return together. "
    # The inquiry discipline (remediation S7): an unknown is an
    # inquiry target, and computing needs no recorded diagnosis.
    "temporal.hypothetical also computes with no diagnosis "
    "recorded: it assembles one transiently "
    "— computing records nothing. Unknown finishes and "
    "unresolved tasks are inquiry targets, not "
    "dead ends: the computation names the unresolved tasks; "
    "develop provisional estimates for them from its own "
    "evidence (scope, comparable tasks), "
    "state each basis, "
    "recompute with them as effort "
    'deltas ("deltas": {"effort": {"<task id>": <hours>}}), '
    "and report what remains genuinely unknown. Never present a "
    "provisional figure as established; do not ask the "
    "visitor to supply estimates you can develop. "
    # The portfolio arrangement (Shared Faculty of Discovery,
    # PR-D3): the sibling computed form — the kernel's
    # target-less baseline over the whole portfolio, presented
    # as the computed arrangement it is, distinct from the
    # recorded standing below. Gloss sharpened 2026-11-29
    # (founder-authorized correction): across whole-portfolio
    # samples the seat under-elected this capability against
    # recorded standing, so the two glosses now mirror each
    # other on the one distinction that decides the election —
    # this one COMPUTES (all undertakings, together), the one
    # below only READS what is recorded.
    '[[invoke: temporal.portfolio {}]] '
    "(computes ALL undertakings' arrangement together "
    "if nothing changes — computed, not recorded standing). "
    # The portfolio form (remediation F1): the same capability
    # with no project_id reads the WHOLE portfolio's recorded
    # standing — the fold's spans per undertaking plus the
    # capacity headline. Recorded standing, not an arrangement.
    "Invoke "
    "[[invoke: temporal.standing {}]] (no project_id): the "
    "portfolio's recorded standing (spans, capacity "
    "headline) — recorded, not computed; present it as "
    "recorded standing, never as a schedule, a finish, or "
    "a verdict."
)

#: The compact op schema of the diagnosis patch grammar (PR-D5):
#: the sanctioned operations and their shapes, densely rendered
#: for the write advertisement below — machine-facing apparatus,
#: not visitor prose. The grammar's readable per-op shapes live
#: with the grammar itself
#: (``temporal_diagnosis._PATCH_OP_SCHEMAS``), which is what a
#: validation refusal returns; the two renderings are pinned to
#: each other by the PR-D5 gates (op names + editable fields).
_PATCH_OPS_SCHEMA_TEXT = (
    "tasks{<node id>:{title,effort{kind},dependencies,due_date,"
    "timeframe_commitment,priority,completion_criteria}};"
    "add_tasks[{id task:prop:<name>,title,effort,dependencies}];"
    "questions_resolved[<question id>];"
    "remove_tasks/remove_requirements/remove_assumptions[<id>];"
    "goal{title,brief};"
    "add_requirements[{id req:prop:<name>,title,"
    "acceptance_criteria,effort,dependencies,task_node_ids}];"
    "requirements{<req id>:{title,acceptance_criteria,effort,"
    "dependencies,unlock}};"
    "add_assumptions/set_assumptions[{id,statement,type}];"
    "assumptions{<id>:{statement,type}}"
)

#: The diagnosis-write advertisement (remediation S5): rendered
#: into seat context ONLY while the accumulation gate is open —
#: the S3 honesty rule (an advertisement ships only with the
#: executable access behind it) applies to the gated faculties
#: exactly as it did to the read ones.
DIAGNOSIS_WRITE_ADVERTISEMENT = (
    "- Diagnosis authorship: when this undertaking needs a "
    "diagnosis, end your reply "
    "with "
    '[[invoke: temporal.diagnose {"project_id": "<id or name>", '
    '"undertaking_kind": "<kind>"}]] '
    "(for an undertaking not yet on record, add \"title\" and "
    "\"goal_text\"). A scaffold and its computed "
    "arrangement return to you; AUTHOR it "
    "by ending your follow-up reply with ONE trailer line "
    "[[diagnosis-patch: {...}]] — a valid patch is applied "
    "as a new version authored by you, your reply text "
    "stored verbatim as its narrative. When the "
    "visitor corrects a diagnosis, invoke "
    '[[invoke: temporal.correct {"project_id": "<id or name>", '
    '"patch": {...}, "visitor_words": "<their exact words>"}]] '
    "so the correction lands as a new version, their words "
    "kept as evidence. "
    # The compact op schema (PR-D5): the patch grammar's
    # sanctioned ops and shapes, carried as apparatus so the
    # seat can fill the syntax correctly the first time — and
    # knows a validation refusal is recoverable, once.
    "Shapes: "
    + _PATCH_OPS_SCHEMA_TEXT
    + ". "
    "A validation-refused patch returns with its schema; "
    "re-issue once, corrected. "
    "A scaffold is a starting checklist, not a "
    "conclusion: never present one as your authored "
    "diagnosis, and never claim authorship of a version you did "
    "not author. A diagnosis proposal establishes "
    "nothing — "
    "establishment is the visitor's act."
)


# ---------------------------------------------------------------------------
# the accumulation gate — diagnosis writing, open by default since
# the 2026-12-02 flip; an explicit env "0" still closes it
# ---------------------------------------------------------------------------

#: The env flag gating the WRITE capabilities (founder's ruling,
#: 2026-11-28 10:55 PT; flip 2026-12-02). What opened it: the
#: diagnosis governance completion — whole-VE-store erasure
#: coverage plus the takeout extension (S4's completion) — is
#: implemented on main (``diagnosis_proposals`` in
#: ``ERASURE_COVERED_TABLES``; diagnosis exported in takeout v3),
#: per the Stage 0(a) reconciliation 2026-12-02, and the founder
#: Seat-Function Direction 2026-12-02 §3 the gate now defaults
#: open. An explicit env "0" still closes it, and with it closed,
#: durable diagnosis accumulation for ordinary visitors does not
#: happen.
DIAGNOSIS_ACCUMULATION_ENV = "ZENAF_DIAGNOSIS_ACCUMULATION"

#: The capabilities that write durable proposal material.
WRITE_CAPABILITIES = frozenset({"temporal.diagnose", "temporal.correct"})

#: The capabilities whose args address ONE project by reference
#: (``project_id``: an id or a name — Shared Faculty of
#: Discovery, PR-D1) and therefore pass through the seam's
#: direct-addressing resolution. ``records.discover`` is not
#: among them: its args carry a query, not a project reference,
#: and the resolution step is not its path.
_PROJECT_ADDRESSED_CAPABILITIES = frozenset(
    {
        "temporal.standing",
        "temporal.hypothetical",
        "temporal.diagnose",
        "temporal.correct",
    }
)

#: The sanctioned argument keys per capability (context
#: organization pass, 2026-11-29): the executor refuses an
#: invocation carrying any other key, in the PR-D5 validation
#: shape, before anything dispatches — an unrecognized argument
#: is never silently dropped and never silently changes the
#: invocation's scope. Keys a handler reads conditionally (a
#: diagnose's ``title`` for an unrecorded undertaking) are
#: sanctioned whether or not a given invocation needs them.
_CAPABILITY_ARG_KEYS: dict[str, frozenset[str]] = {
    "temporal.standing": frozenset({"project_id"}),
    "temporal.portfolio": frozenset(),
    "temporal.hypothetical": frozenset({"project_id", "deltas", "toggles"}),
    "temporal.diagnose": frozenset(
        {"project_id", "title", "goal_text", "undertaking_kind", "known_facts"}
    ),
    "temporal.correct": frozenset({"project_id", "patch", "visitor_words"}),
    "records.discover": frozenset({"query", "kind"}),
}

#: The compact sanctioned shape per capability — machine-facing
#: apparatus a malformed-args refusal returns to the seat (the
#: PR-D5 discipline: a refusal carries the real schema, so the
#: correction is made against the grammar, not guessed at).
_CAPABILITY_ARG_SCHEMAS: dict[str, str] = {
    "temporal.standing": (
        '{"project_id": "<id or name>"} — project_id optional; '
        "without it, the portfolio's recorded standing"
    ),
    "temporal.portfolio": "{} — temporal.portfolio takes no arguments",
    "temporal.hypothetical": (
        '{"project_id": "<id or name>", "deltas": {...}, '
        '"toggles": {...}} — project_id required; deltas and '
        "toggles optional objects"
    ),
    "temporal.diagnose": (
        '{"project_id": "<id or name>", "title": "<name>", '
        '"goal_text": "...", "undertaking_kind": "<kind>", '
        '"known_facts": {...}} — a title is required for an '
        "undertaking not yet on record"
    ),
    "temporal.correct": (
        '{"project_id": "<id or name>", "patch": {...}, '
        '"visitor_words": "<their exact words>"} — all three '
        "required"
    ),
    "records.discover": (
        '{"query": "<words>", "kind": "<record kind>"} — query '
        "required; kind optional"
    ),
}


def _args_refusal_detail(
    capability: str, unknown_keys: list[str]
) -> dict[str, Any]:
    """The detail a malformed-args refusal carries (context
    organization pass): its kind (``validation`` — the class the
    service's bounded retry answers, for writes), the sanctioned
    shape the refusal returns to the seat — riding ``seat_text``,
    so the follow-up's result block shows it — the same shape
    under its own key for the record, and the offending keys."""
    schema = _CAPABILITY_ARG_SCHEMAS[capability]
    return {
        "refusal_kind": "validation",
        "refusal_schema": f"{capability} arguments: {schema}",
        "unknown_args": unknown_keys,
        "seat_text": (
            "The sanctioned argument shape, for the corrected "
            f"invocation:\n{capability}: {schema}"
        ),
    }


def diagnosis_accumulation_enabled() -> bool:
    """The diagnosis accumulation gate: an explicit
    ``ZENAF_DIAGNOSIS_ACCUMULATION`` value wins
    ("1"/"true"/"yes"/"on" = on; anything else, including "0"
    and "false", = off), read per call so tests can flip it with
    ``monkeypatch.setenv``; otherwise ON in every environment —
    local, staging, and production — since the 2026-12-02 flip:
    the S4 governance precondition the gate waited on (erasure
    coverage + takeout export for diagnosis) is implemented on
    main, per the Stage 0(a) reconciliation 2026-12-02 and the
    founder Seat-Function Direction 2026-12-02 §3."""
    raw = os.environ.get(DIAGNOSIS_ACCUMULATION_ENV)
    if raw is not None:
        return raw.strip().lower() in ("1", "true", "yes", "on")
    return True


def _accumulation_gate_refusal(capability: str) -> str:
    return (
        f"{capability}: diagnosis writing is closed — durable "
        "diagnosis accumulation is gated until its governance "
        "coverage (whole-store erasure and export) is complete, "
        "so no proposal was created or changed. The recorded "
        "standing and hypothetical recomputation remain available, "
        "and the undertaking can be discussed in prose; do not "
        "say a diagnosis was recorded."
    )


# ---------------------------------------------------------------------------
# the parser — noting discipline: strip-always, trailer-only execution
# ---------------------------------------------------------------------------


@dataclass
class Invocation:
    """One parsed invoke span that named a capability.

    ``args`` is the parsed JSON object, or None when the args did
    not parse as a JSON object (``args_error`` says why). ``raw_args``
    is the args text exactly as written — hashed for the record,
    never stored. ``in_trailer`` marks spans in the reply's trailer
    region (nothing after them but whitespace and other invoke
    spans): only a trailer span may execute.
    """

    capability: str
    args: dict[str, Any] | None
    raw_args: str = ""
    args_error: str | None = None
    in_trailer: bool = False


@dataclass
class CapabilityParseResult:
    """The seam's outcome: the visible reply (every invoke span
    stripped) and the invocations that named a capability."""

    body: str
    invocations: list[Invocation] = field(default_factory=list)
    diagnostics: list[str] = field(default_factory=list)
    status: str = "absent"  # "absent" | "ok" | "empty"


def _parse_span(span: str) -> Invocation | None:
    """Validate one complete ``[[invoke:...]]`` span; None when no
    capability name can be extracted (the span is stripped and
    diagnosed by the caller, never recorded — a record must name
    its capability)."""
    match = _SPAN_RE.fullmatch(span)
    if match is None:
        return None
    capability, raw_args = match.group(1), match.group(2).strip()
    if not raw_args:
        return Invocation(capability=capability, args={}, raw_args="")
    try:
        parsed = json.loads(raw_args)
    except (json.JSONDecodeError, ValueError):
        return Invocation(
            capability=capability,
            args=None,
            raw_args=raw_args,
            args_error="args are not valid JSON",
        )
    if not isinstance(parsed, dict):
        return Invocation(
            capability=capability,
            args=None,
            raw_args=raw_args,
            args_error="args must be a JSON object",
        )
    return Invocation(capability=capability, args=parsed, raw_args=raw_args)


def _in_trailer(text: str, end: int) -> bool:
    """True when nothing follows offset ``end`` in ``text`` but
    whitespace and further invoke spans (complete or truncated —
    a truncated span swallows the rest of its line)."""
    tail = text[end:]
    while True:
        tail = tail.strip()
        if not tail:
            return True
        match = _SPAN_RE.match(tail)
        if match:
            tail = tail[match.end():]
            continue
        if tail.startswith(INVOKE_MARKER):
            newline = tail.find("\n")
            if newline == -1:
                return True
            tail = tail[newline + 1:]
            continue
        return False


def parse_capability_invocations(text: str) -> CapabilityParseResult:
    """Split a generation into (visible reply, invocations).

    The strip is total, in the noting parser's shape: every
    ``[[invoke:`` span — well-formed, malformed, glued to prose, or
    truncated — is removed from the returned body, so invocation
    markup can never leak into the visible reply. A span yields an
    :class:`Invocation` only when it names a capability; anything
    else degrades to a diagnostic. With no marker at all, the text
    is returned byte-identical.
    """
    if not text or INVOKE_MARKER not in text:
        return CapabilityParseResult(body=text or "", status="absent")
    diagnostics: list[str] = []
    invocations: list[Invocation] = []
    kept_lines: list[str] = []
    found_marker = False
    line_offset = 0
    for line in text.split("\n"):
        original_len = len(line)
        removed_on_line = False
        removed_before = 0  # chars stripped from this line so far
        while INVOKE_MARKER in line:
            found_marker = True
            start = line.index(INVOKE_MARKER)
            end = line.find("]]", start)
            if end == -1:
                diagnostics.append("drop: unterminated invoke span")
                line = line[:start]
                removed_on_line = True
                break
            span = line[start:end + 2]
            invocation = _parse_span(span)
            if invocation is None:
                diagnostics.append("drop: malformed invoke span")
            else:
                invocation.in_trailer = _in_trailer(
                    text, line_offset + removed_before + end + 2
                )
                invocations.append(invocation)
            removed_before += (end + 2) - start
            line = line[:start] + line[end + 2:]
            removed_on_line = True
        if removed_on_line:
            line = line.rstrip()
            if line.strip():
                kept_lines.append(line)
        else:
            kept_lines.append(line)
        line_offset += original_len + 1
    body = "\n".join(kept_lines).rstrip("\n") if found_marker else text
    status = "ok" if invocations else "empty"
    return CapabilityParseResult(
        body=body, invocations=invocations, diagnostics=diagnostics,
        status=status,
    )


# ---------------------------------------------------------------------------
# the registry + executor — read-only capabilities, failure-isolated
# ---------------------------------------------------------------------------


def _bound(text: str, cap: int = MAX_SUMMARY_CHARS) -> str:
    text = " ".join(str(text or "").split())
    if len(text) <= cap:
        return text
    return text[:cap].rstrip() + " […]"


def _num(value: Any) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


#: The identity bound (remediation S7): result detail names the
#: computation's unresolved tasks (and the tasks a turn's
#: provisional estimates cover) so inquiry can aim at them; the
#: count fields always carry the full numbers.
MAX_IDENTITIES = 12


def _task_identities(
    user_id: str,
    task_ids: Any,
    diagnosis: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Resolve computation task ids to ``{id, title}`` pairs
    (remediation S7): diagnosis nodes first — they cover proposed
    work the canonical record does not hold — then the record
    itself. Capped at MAX_IDENTITIES; an id that resolves nowhere
    keeps its id with an empty title rather than vanishing.
    Never raises: titles are presentation, and a lookup failure
    must not fail the computation's report."""
    ids = [str(t) for t in (task_ids or [])]
    titles: dict[str, str] = {}
    if diagnosis:
        for node in diagnosis.get("tasks") or []:
            title = str(node.get("title") or "")
            if not title:
                continue
            titles.setdefault(str(node.get("id")), title)
            if node.get("ref_task_id"):
                titles.setdefault(str(node["ref_task_id"]), title)
    if any(tid not in titles for tid in ids):
        try:
            from local_ai.vision_execution import storage as S

            for task in S.list_tasks(user_id):
                titles.setdefault(
                    str(task["id"]), str(task.get("title") or "")
                )
        except Exception:
            pass
    return [
        {"id": tid, "title": titles.get(tid, "")}
        for tid in ids[:MAX_IDENTITIES]
    ]


def _named(identities: list[dict[str, str]], cap: int = 3) -> str:
    """Up to ``cap`` identity names for summary prose: the title
    when known, else the bare id."""
    return ", ".join(
        f"'{i['title']}'" if i["title"] else i["id"]
        for i in identities[:cap]
    )


def _recorded_effort(user_id: str, project_id: str) -> dict[str, Any] | None:
    """The undertaking's recorded effort, from its task records —
    the same storage list (and the same ``estimated_hours`` field)
    the diagnosis assembler and the subject context read, so the
    standing result states the effort the computation works from.
    None when the read fails: a standing answer must not fall
    with its effort line."""
    try:
        from local_ai.vision_execution import storage as S

        tasks = S.list_tasks(user_id, project_id=project_id)
    except Exception:
        return None
    estimated = [
        float(t["estimated_hours"])
        for t in tasks
        if isinstance(t.get("estimated_hours"), (int, float))
    ]
    return {
        "estimated_tasks": len(estimated),
        "total_hours": sum(estimated),
        "unestimated_tasks": len(tasks) - len(estimated),
    }


def _recorded_effort_line(effort: dict[str, Any]) -> str:
    return (
        f"recorded effort: {effort['estimated_tasks']} task(s) estimated, "
        f"{_num(effort['total_hours'])}h total; "
        f"{effort['unestimated_tasks']} without estimates"
    )


def _recorded_capacity(
    user_id: str, project_id: str
) -> dict[str, Any] | None:
    """The recorded capacity context for one undertaking's
    standing (founder-authorized correction, 2026-11-29): the
    capacity person's recorded weekly figure, when a profile
    exists for them. The person is resolved exactly as the
    temporal assembler resolves them — the project's owner,
    else the account's single person (remediation S7 PR1's
    capacity parity, shared with the subject context's capacity
    line) — and the figure is read from the profile itself.

    A RECORDED figure, labelled as such wherever it is
    presented: context for interpreting the undertaking's
    recorded standing, kept distinct from any computed
    arrangement (a stored diagnosis's standing carries its own
    capacity — the figure its computation ran against, read
    from its frozen basis; this line serves the fold path,
    which had no capacity context at all). None when no person
    resolves or no profile is recorded: a standing answer must
    not fall with its capacity line, and must not invent one."""
    try:
        from local_ai.vision_execution import storage as S
        from local_ai.vision_execution import temporal_diagnosis as TD

        project = S.get_project(project_id, user_id)
        if project is None:
            return None
        person_id = project.get("owner_id") or TD.single_person_id(
            user_id
        )
        if not person_id:
            return None
        profile = S.get_capacity_profile(str(person_id), user_id)
        if profile is None:
            return None
        hours = profile.get("weekly_capacity_hours")
        if not isinstance(hours, (int, float)) or isinstance(
            hours, bool
        ):
            return None
        person = S.get_person(str(person_id), user_id)
        return {
            "person_id": str(person_id),
            "person_name": (
                str(person.get("name") or "") if person else ""
            ),
            "hours_per_week": float(hours),
        }
    except Exception:
        return None


def _capacity_from_basis(basis: dict[str, Any] | None) -> float | None:
    """The capacity a stored computation actually ran against,
    read from its own frozen basis — the entity version vector's
    capacity entry carries the profile's weekly hours (remediation
    S7 PR2). Not a fresh read of the profile: the figure is the
    computation's input, so it cannot disagree with the figures
    it produced."""
    vector = (basis or {}).get("entity_version_vector") or {}
    for key, entry in vector.items():
        if not str(key).startswith("capacity:"):
            continue
        if not isinstance(entry, dict):
            continue
        hours = entry.get("weekly_capacity_hours")
        if isinstance(hours, (int, float)) and not isinstance(hours, bool):
            return float(hours)
    return None


def _project_titles(user_id: str, project_ids: list[str]) -> dict[str, str]:
    """Resolve project ids to titles from the record; an id that
    resolves nowhere is simply absent (callers fall back to the
    id). Never raises — titles are presentation."""
    titles: dict[str, str] = {}
    wanted = {str(pid) for pid in project_ids}
    if not wanted:
        return titles
    try:
        from local_ai.vision_execution import storage as S

        for project in S.list_projects(user_id):
            pid = str(project["id"])
            if pid in wanted:
                titles[pid] = str(project.get("title") or "")
    except Exception:
        pass
    return titles


def _displacement_entries(
    user_id: str, displacement: Any
) -> tuple[list[dict[str, Any]], int]:
    """The displaced projects of one arrangement, named
    (remediation S7 PR2): the kernel's per-project displacement
    (hours shifted, finish slip) with titles resolved from the
    record. The count and the names come from the same mapping,
    so they cannot disagree."""
    if not isinstance(displacement, dict):
        return [], 0
    moved = displacement.get("per_project") or displacement.get("projects") or {}
    if not isinstance(moved, dict) or not moved:
        return [], 0
    titles = _project_titles(user_id, [str(pid) for pid in moved])
    entries: list[dict[str, Any]] = []
    for pid, info in moved.items():
        info = info if isinstance(info, dict) else {}
        entries.append(
            {
                "id": str(pid),
                "title": titles.get(str(pid), ""),
                "hours_shifted": info.get("hours_shifted"),
                "finish_slip_weeks": info.get("finish_slip_weeks"),
            }
        )
    entries.sort(key=lambda e: (e["title"] or e["id"], e["id"]))
    return entries, len(entries)


def _displacement_clause(entries: list[dict[str, Any]], total: int) -> str:
    """Name the displaced projects (bounded like other named
    lists, with the remainder counted) instead of a bare count."""
    named = entries[:3]
    clauses: list[str] = []
    for entry in named:
        label = f"'{entry['title']}'" if entry["title"] else entry["id"]
        extras: list[str] = []
        if entry["hours_shifted"] is not None:
            extras.append(f"{_num(entry['hours_shifted'])}h shifted")
        if entry["finish_slip_weeks"]:
            extras.append(
                f"finish slips {_num(entry['finish_slip_weeks'])} week(s)"
            )
        if extras:
            label += " (" + ", ".join(extras) + ")"
        clauses.append(label)
    text = f"displacement: {total} other project(s) move — " + ", ".join(clauses)
    if total > len(clauses):
        text += f", and {total - len(clauses)} more"
    return text


def _sustainable_clause(
    status: str,
    feasibility_class: str | None,
    sustainable_elapsed: float | None,
    earliest_elapsed: float | None,
    *,
    recorded: bool = False,
) -> str:
    """The sustainable arrangement's verdict, labeled as its own
    pass's (remediation S7 PR2): when the sustainable pass's own
    finish differs from the advancing pass's, it is stated too —
    a finish and a verdict from different passes are never one
    unattributed claim."""
    label = "sustainable arrangement (recorded)" if recorded else "sustainable arrangement"
    clause = f"{label}: verdict {status}"
    if feasibility_class:
        clause += f" ({feasibility_class})"
    if sustainable_elapsed is not None and sustainable_elapsed != earliest_elapsed:
        clause += f"; its own finish is {_num(sustainable_elapsed)} weeks"
    return clause


def _not_applied_clause(
    user_id: str, not_applied: dict[str, Any]
) -> str | None:
    """Name the delta material that was NOT applied (remediation
    S7 PR2): unknown keys, unknown task ids, rates for projects
    outside the assembled world. Bounded like other named lists
    (MAX_IDENTITIES), with any remainder counted — a seat must
    never be able to believe an input ran when it did not."""
    items: list[str] = []
    for key in not_applied.get("unknown_keys") or []:
        items.append(f"unknown key '{key}'")
    for section, ids in (not_applied.get("unknown_task_ids") or {}).items():
        for task_id in ids:
            items.append(f"{section} delta, unknown task '{task_id}'")
    rate_ids = [str(pid) for pid in (not_applied.get("rates_not_applied") or [])]
    if rate_ids:
        titles = _project_titles(user_id, rate_ids)
        for pid in rate_ids:
            label = titles.get(pid) or pid
            items.append(
                f"weekly rate, project '{label}' not in the assembled world"
            )
    if not items:
        return None
    named = items[:MAX_IDENTITIES]
    text = "not applied: " + "; ".join(named)
    if len(items) > len(named):
        text += f"; and {len(items) - len(named)} more not-applied item(s)"
    return text


def _weekly_rate_clauses(user_id: str, detail: dict[str, Any]) -> list[str]:
    """Weekly draw rates in the summary (remediation S7 PR2),
    from the rate extension's detail fields: the rate REQUESTED
    stated as a maximum draw — a cap, never an allocation —
    against the effort actually ACCOMMODATED, per capped project
    (bounded, remainder counted). The sustainable pass's own
    accommodated figure is stated when it differs from the
    advancing pass's for the target."""
    rates = detail.get("weekly_rates") or {}
    if not rates:
        return []
    titles = _project_titles(user_id, [str(pid) for pid in rates])
    clauses: list[str] = []
    pids = sorted(rates, key=lambda p: (titles.get(str(p)) or str(p), str(p)))
    for pid in pids[:3]:
        block = rates[pid] or {}
        label = titles.get(str(pid)) or str(pid)
        clauses.append(
            f"weekly rate cap {_num(block.get('requested_hours_per_week'))}"
            f"h/wk on '{label}' applied as a maximum draw (a cap, "
            "never an allocation): "
            f"{_num(block.get('accommodated_hours_total'))}h "
            f"accommodated over {_num(block.get('weeks_used'))} "
            "week(s), largest weekly draw "
            f"{_num(block.get('max_weekly_draw_observed'))}h"
        )
    if len(pids) > 3:
        clauses.append(
            f"weekly rate caps also applied to {len(pids) - 3} "
            "more project(s)"
        )
    sustainable = detail.get("weekly_rate_sustainable") or {}
    earliest = detail.get("weekly_rate") or {}
    if sustainable and earliest:
        if sustainable.get("accommodated_hours_total") != earliest.get(
            "accommodated_hours_total"
        ):
            clauses.append(
                "the sustainable arrangement accommodated "
                f"{_num(sustainable.get('accommodated_hours_total'))}h "
                "under the same cap"
            )
    return clauses


def _recorded_decisions_clause(decisions: list[dict[str, Any]]) -> str:
    """The seat-text clause summarising recorded decisions in
    scope (Stage 2 prioritization composition, 2026-12-02): each
    decision as its type and its recorded date, bounded by the
    derivation's own limit (5). No snapshot contents — the clause
    says THAT decisions were recorded, of what kind, and when.
    Callers add it ONLY when the list is non-empty: with no
    decisions in scope the standing text stays byte-identical to
    what it was before composition."""
    items = ", ".join(
        f"{d.get('decision_type') or 'decision'} "
        f"({str(d.get('created_at') or '')[:10]})"
        for d in decisions
    )
    return f"Recorded decisions in scope: {items}"


def _temporal_standing(
    user_id: str,
    seat_id: str,
    project_id: str | None,
    args: dict[str, Any],
    conversation_id: str | None,
) -> tuple[str, str, dict, dict | None]:
    """Recorded standing, in two scopes.

    With a project_id: the undertaking's recorded standing — the
    latest diagnosis proposal's stored arrangement summary when
    one exists, else the fold's spans for the project, with the
    recorded effort and the recorded capacity line
    (:func:`_recorded_capacity`) when a profile exists.

    Without one: the whole portfolio's recorded standing — the
    fold's spans for every undertaking plus the capacity headline
    (:func:`_portfolio_standing`). Reads only, either way."""
    if not project_id:
        return _portfolio_standing(user_id)
    from local_ai.vision_execution import temporal_diagnosis as TD
    from local_ai.vision_execution import temporal_standing as TS

    fold = TS.derive_temporal_standing(user_id)
    fold_seq = fold.get("fold_seq")
    proposal = TD.latest_diagnosis_proposal(user_id, project_id)
    if proposal:
        basis = proposal.get("basis") or {}
        arrangement = proposal.get("arrangement") or {}
        target = arrangement.get("target") or {}
        earliest = target.get("earliest_found") or {}
        unresolved_ids = earliest.get("unresolved_task_ids") or []
        # Unresolved identities (remediation S7): the names are
        # the inquiry targets — an unknown the seat can aim at.
        unresolved = _task_identities(
            user_id, unresolved_ids, diagnosis=proposal.get("diagnosis")
        )
        sustainable_finish = (arrangement.get("sustainable") or {}).get(
            "target_finish"
        ) or {}
        disp_entries, disp_total = _displacement_entries(
            user_id, arrangement.get("displacement")
        )
        detail: dict[str, Any] = {
            "source": "diagnosis_proposal",
            "proposal_state": proposal.get("state"),
            "proposal_version": proposal.get("version"),
            "sustainable_status": target.get("sustainable_status"),
            "feasibility_class": target.get("feasibility_class"),
            "elapsed_weeks": earliest.get("elapsed_weeks"),
            "finish_boundary": earliest.get("finish_boundary"),
            "sustainable_elapsed_weeks": sustainable_finish.get("elapsed_weeks"),
            "capacity_hours_per_week": _capacity_from_basis(basis),
            "unresolved_task_ids": len(unresolved_ids),
            "unresolved_tasks": unresolved,
            "displaced_projects": disp_total,
            "displaced": disp_entries,
        }
        parts = [
            "Recorded standing for this undertaking: diagnosis "
            f"v{_num(detail['proposal_version'])} ({detail['proposal_state']})"
        ]
        if detail["capacity_hours_per_week"] is not None:
            parts.append(
                "computed against "
                f"{_num(detail['capacity_hours_per_week'])} h/week "
                "of recorded capacity"
            )
        if detail["elapsed_weeks"] is not None:
            advancing = (
                "advancing arrangement (recorded): earliest found "
                f"finish in {_num(detail['elapsed_weeks'])} weeks "
                "under the recorded settings"
            )
            if disp_total:
                advancing += (
                    " — the target takes capacity first; "
                    "displacement below is this arrangement's"
                )
            parts.append(advancing)
        else:
            parts.append(
                "advancing arrangement (recorded): no bounded "
                "arrangement finish is recorded"
            )
        if detail["sustainable_status"]:
            parts.append(
                _sustainable_clause(
                    detail["sustainable_status"],
                    detail["feasibility_class"],
                    detail["sustainable_elapsed_weeks"],
                    detail["elapsed_weeks"],
                    recorded=True,
                )
            )
        if detail["unresolved_task_ids"]:
            part = (
                f"{detail['unresolved_task_ids']} tasks unresolved "
                "(unknown effort or gated)"
            )
            if unresolved:
                part += f": {_named(unresolved)}"
            parts.append(part)
        effort = _recorded_effort(user_id, project_id)
        if effort is not None:
            detail["recorded_effort"] = effort
            parts.append(_recorded_effort_line(effort))
        if disp_total:
            parts.append(_displacement_clause(disp_entries, disp_total))
        recorded = TD.recorded_decision_summaries(user_id, project_id)
        if recorded:
            detail["recorded_decisions"] = recorded
            parts.append(_recorded_decisions_clause(recorded))
        basis_out = {
            "fold_seq": basis.get("fold_seq", fold_seq),
            "kernel_version": basis.get("kernel_version"),
        }
        return "ok", "; ".join(parts) + ".", detail, basis_out
    pdata = (fold.get("projects") or {}).get(project_id) or {}
    spans = pdata.get("spans") or []
    by_role: dict[str, int] = {}
    by_standing: dict[str, int] = {}
    for span in spans:
        by_role[str(span.get("role"))] = by_role.get(str(span.get("role")), 0) + 1
        by_standing[str(span.get("standing"))] = (
            by_standing.get(str(span.get("standing")), 0) + 1
        )
    detail = {
        "source": "standing_fold",
        "span_count": len(spans),
        "spans_by_role": by_role,
        "spans_by_standing": by_standing,
    }
    roles = ", ".join(f"{k} {v}" for k, v in sorted(by_role.items())) or "none"
    summary = (
        "No diagnosis is recorded for this undertaking. Its temporal "
        f"standing at fold {_num(fold_seq)}: {len(spans)} span(s) — {roles}"
    )
    effort = _recorded_effort(user_id, project_id)
    if effort is not None:
        detail["recorded_effort"] = effort
        summary += f"; {_recorded_effort_line(effort)}"
    # Recorded capacity context (2026-11-29 correction): the
    # portfolio surfaces have always carried the capacity
    # headline; a single undertaking's fold standing carried
    # none, so the seat could state an undertaking's effort
    # with nothing to weigh it against. The line is the
    # portfolio surface's own form ("Capacity — <name>: N
    # h/week recorded") — a recorded figure, whose it is,
    # labelled recorded.
    capacity = _recorded_capacity(user_id, project_id)
    if capacity is not None:
        detail["recorded_capacity"] = capacity
        label = capacity["person_name"] or "the capacity person"
        summary += (
            f"; Capacity — {label}: "
            f"{_num(capacity['hours_per_week'])} h/week recorded"
        )
    recorded = TD.recorded_decision_summaries(user_id, project_id)
    if recorded:
        detail["recorded_decisions"] = recorded
        summary += f"; {_recorded_decisions_clause(recorded)}"
    summary += "."
    return "ok", summary, detail, {"fold_seq": fold_seq, "kernel_version": None}


def _portfolio_standing(
    user_id: str,
) -> tuple[str, str, dict, dict | None]:
    """The whole portfolio's recorded standing (remediation F1):
    the fold's per-project span standing plus the capacity
    headline — the same fold the ``/temporal/standing`` endpoint
    serves (S2), and the same persons summary that endpoint
    returns (``temporal_standing.persons_capacity_summary``), so
    the figures are the endpoint's figures by construction.
    Recorded standing only: no diagnosis is consulted and no
    arrangement is computed. Reads only."""
    from local_ai.vision_execution import storage as S
    from local_ai.vision_execution import temporal_diagnosis as TD
    from local_ai.vision_execution import temporal_standing as TS

    fold = TS.derive_temporal_standing(user_id)
    fold_seq = fold.get("fold_seq")
    titles: dict[str, str] = {}
    names: dict[str, str] = {}
    try:
        for project in S.list_projects(user_id):
            titles[str(project["id"])] = str(project.get("title") or "")
        for person in S.list_persons(user_id):
            names[str(person["id"])] = str(person.get("name") or "")
    except Exception:
        pass
    projects_detail: list[dict[str, Any]] = []
    for pid, pdata in (fold.get("projects") or {}).items():
        spans = pdata.get("spans") or []
        by_standing: dict[str, int] = {}
        for span in spans:
            by_standing[str(span.get("standing"))] = (
                by_standing.get(str(span.get("standing")), 0) + 1
            )
        projects_detail.append(
            {
                "project_id": pid,
                "title": titles.get(pid, ""),
                "span_count": len(spans),
                "spans_by_standing": by_standing,
            }
        )
    projects_detail.sort(
        key=lambda d: (d["title"] or d["project_id"], d["project_id"])
    )
    persons = TS.persons_capacity_summary(user_id, fold)
    detail: dict[str, Any] = {
        "source": "standing_fold_portfolio",
        "project_count": len(projects_detail),
        "projects": projects_detail,
        "persons": persons,
    }
    # Prioritization composition (Stage 2, 2026-12-02): the
    # portfolio scope composes over the owner's recent recorded
    # decisions — the same shared derivation as the project
    # scopes, unfiltered by entity. Guarded like the title/name
    # reads above: a store that cannot answer leaves the standing
    # exactly as it was.
    try:
        recorded = TD.recorded_decision_summaries(user_id, None, limit=5)
    except Exception:
        recorded = []
    if recorded:
        detail["recorded_decisions"] = recorded
    if not projects_detail and not persons:
        text = (
            "Portfolio standing at fold "
            f"{_num(fold_seq)}: nothing is recorded yet — no spans, "
            "no allocations, no capacity profile."
        )
        if recorded:
            text += f" {_recorded_decisions_clause(recorded)}."
        return (
            "ok",
            text,
            detail,
            {"fold_seq": fold_seq, "kernel_version": None},
        )
    parts = [
        "Portfolio standing (the fold's recorded standing at fold "
        f"{_num(fold_seq)}, not a computed arrangement): "
        f"{len(projects_detail)} undertaking(s) with recorded spans."
    ]
    if recorded:
        parts.append(_recorded_decisions_clause(recorded) + ".")
    for person_id in sorted(persons):
        entry = persons[person_id]
        label = names.get(person_id) or person_id
        if entry["capacity_hours"] is None:
            parts.append(
                f"Capacity — {label}: no capacity profile recorded; "
                f"{_num(entry['reserved_hours_current_week'])} h "
                "established this week."
            )
            continue
        part = (
            f"Capacity — {label}: {_num(entry['capacity_hours'])} "
            "h/week recorded, "
            f"{_num(entry['reserved_hours_current_week'])} h "
            "established this week, "
            f"{_num(entry['free_hours_current_week'])} h free "
            "before competing unreserved demand"
        )
        if entry["deficit_hours_current_week"]:
            part += (
                " — over-allocated by "
                f"{_num(entry['deficit_hours_current_week'])} h "
                "(the deficit is preserved, not clamped)"
            )
        parts.append(part + ".")
    # Omission accounting (Shared Faculty of Discovery, PR-D3):
    # the project listing is composed against the delivered
    # bound by the builder — which knows the full list — rather
    # than left to the blind 700-char cut. Projects are added in
    # the existing (title) order while the text, WITH the
    # omission line for whatever would remain, still fits; what
    # does not fit is counted in that line, never silently
    # truncated. When everything fits, no line is added and the
    # summary is exactly what it was before.
    text = " ".join(parts)
    shown = 0
    for project in projects_detail:
        label = project["title"] or project["project_id"]
        standings = ", ".join(
            f"{k} {v}"
            for k, v in sorted(project["spans_by_standing"].items())
        )
        line = (
            f"'{label}': {project['span_count']} span(s)"
            + (f" — {standings}." if standings else ".")
        )
        candidate = text + " " + line
        remaining = len(projects_detail) - shown - 1
        tail = (
            " " + _standing_omission_line(remaining) if remaining else ""
        )
        if len(candidate + tail) > MAX_SUMMARY_CHARS:
            break
        text = candidate
        shown += 1
    omitted = len(projects_detail) - shown
    if omitted:
        text += " " + _standing_omission_line(omitted)
    detail["projects_shown"] = shown
    detail["projects_omitted"] = omitted
    return (
        "ok",
        text,
        detail,
        {"fold_seq": fold_seq, "kernel_version": None},
    )


def _standing_omission_line(omitted: int) -> str:
    """The portfolio standing summary's omission accounting
    (PR-D3): the true count of undertakings the delivered bound
    leaves out, and the routes to any of them — by name, or by
    discovery. Composed by the summary builder, which knows the
    full list, so the count is the record's own count."""
    return (
        f"…and {omitted} more undertaking(s) not shown here — "
        "ask by name or discover for any of them."
    )


def _temporal_portfolio(
    user_id: str,
    seat_id: str,
    project_id: str | None,
    args: dict[str, Any],
    conversation_id: str | None,
) -> tuple[str, str, dict, dict | None]:
    """The portfolio's computed baseline arrangement (Shared
    Faculty of Discovery, PR-D3): the kernel's target-less
    baseline pass over the person's committed world — the
    Ready/Active set competing at the recorded capacity on
    lower-bound recorded efforts, established allocations
    seeded — exposed as its own capability
    (:func:`temporal_diagnosis.compute_portfolio_baseline`).

    A COMPUTED arrangement, presented as one: "if nothing
    changes" over the current record, never as recorded standing
    (that is ``temporal.standing {}``) and never as a forecast.
    The summary states the computation's actual assumptions from
    its own inputs (capacity and whose profile, included and
    excluded work, estimate basis, allocations, horizon),
    selects per-project finishes by significance — incomplete
    first, then the latest finishes — and counts whatever the
    bound omits; the detail carries every project's finish and
    the full assumptions block. An undertaking the baseline
    leaves incomplete is presented incomplete, with its
    unresolved tasks named in the detail — never with a finish
    dressed up from its partial progress. Reads only: the
    computation persists nothing. Takes no project reference:
    ``project_id`` is not this capability's arg (the seam passes
    None) and the args are ``{}``.
    """
    from local_ai.vision_execution import storage as S
    from local_ai.vision_execution import temporal_diagnosis as TD
    from local_ai.vision_execution import temporal_kernel as K

    try:
        computed = TD.compute_portfolio_baseline(user_id)
    except (ValueError, TD.DiagnosisNotFound) as exc:
        return (
            "failed",
            "temporal.portfolio: the portfolio baseline "
            f"arrangement was not computed — {exc} Recorded "
            "standing (temporal.standing) remains available; "
            "no figure was produced this turn.",
            {"source": "portfolio_baseline"},
            None,
        )
    basis_out: dict[str, Any] = {
        "fold_seq": computed["fold_seq"],
        "kernel_version": K.KERNEL_VERSION,
    }
    arrangement = computed["arrangement"]
    if arrangement.get("status") != "ok":
        rejection = arrangement.get("rejection") or {}
        return (
            "failed",
            "temporal.portfolio: the portfolio baseline "
            "arrangement was not computed — the kernel rejected "
            f"the assembled world ({rejection.get('reason') or 'unknown reason'}). "
            "Recorded standing (temporal.standing) remains "
            "available; no figure was produced this turn.",
            {"source": "portfolio_baseline", "rejection": rejection},
            basis_out,
        )
    baseline = arrangement.get("baseline") or {}
    finishes = baseline.get("project_finish") or {}

    person_name = ""
    try:
        person = S.get_person(str(computed["person_id"]), user_id)
        if person:
            person_name = str(person.get("name") or "")
    except Exception:
        person_name = ""
    task_titles: dict[str, str] = {}
    try:
        for task in S.list_tasks(user_id):
            task_titles[str(task["id"])] = str(task.get("title") or "")
    except Exception:
        pass

    unestimated = [
        {
            "id": str(t["id"]),
            "title": task_titles.get(str(t["id"]), ""),
            "project_id": str(t.get("project_id")),
        }
        for t in computed["world_tasks"]
        if (t.get("effort") or {}).get("kind") == "unknown"
    ]

    entries: list[dict[str, Any]] = []
    for proj in computed["included_projects"]:
        pid = str(proj["id"])
        entry: dict[str, Any] = {
            "project_id": pid,
            "title": proj["title"],
            "status": proj["status"],
        }
        fin = finishes.get(pid)
        if fin is None:
            entry.update(
                {
                    "standing": "no_recorded_work",
                    "complete": None,
                    "elapsed_weeks": None,
                    "finish_boundary": None,
                    "known_subgraph_elapsed_weeks": None,
                    "unresolved_task_ids": [],
                    "unresolved_tasks": [],
                    "beyond_horizon_task_ids": [],
                }
            )
        else:
            unresolved_ids = [
                str(i) for i in (fin.get("unresolved_task_ids") or [])
            ]
            entry.update(
                {
                    "standing": (
                        "complete" if fin.get("complete") else "incomplete"
                    ),
                    "complete": bool(fin.get("complete")),
                    "elapsed_weeks": fin.get("elapsed_weeks"),
                    "finish_boundary": fin.get("finish_boundary"),
                    "known_subgraph_elapsed_weeks": fin.get(
                        "known_subgraph_elapsed_weeks"
                    ),
                    "unresolved_task_ids": unresolved_ids,
                    "unresolved_tasks": [
                        {"id": i, "title": task_titles.get(i, "")}
                        for i in unresolved_ids
                    ],
                    "beyond_horizon_task_ids": [
                        str(i)
                        for i in (fin.get("beyond_horizon_task_ids") or [])
                    ],
                }
            )
        entries.append(entry)

    def _selection_key(entry: dict[str, Any]) -> tuple[int, float, str]:
        # Significance (PR-D3): incomplete first, then the
        # latest finishes (the long poles), ties by title;
        # undertakings with no recorded work last.
        label = entry["title"] or entry["project_id"]
        if entry["standing"] == "incomplete":
            return (0, 0.0, label)
        if entry["standing"] == "complete":
            return (1, -(entry["elapsed_weeks"] or 0.0), label)
        return (2, 0.0, label)

    ordered = sorted(entries, key=_selection_key)

    excluded_by_status: dict[str, int] = {}
    for proj in computed["excluded_projects"]:
        key = proj["status"] or "(no status)"
        excluded_by_status[key] = excluded_by_status.get(key, 0) + 1
    excluded_groups = ", ".join(
        f"{status} {count}"
        for status, count in sorted(
            excluded_by_status.items(), key=lambda kv: (-kv[1], kv[0])
        )
    )
    capacity = computed["capacity_hours_per_week"]
    whose = f"{person_name}'s" if person_name else "the recorded"
    fixed = [
        "Portfolio baseline arrangement — computed over the "
        "current record, if nothing changes (not recorded "
        "standing).",
        "Assumptions: "
        f"capacity {_num(capacity)} h/week ({whose} recorded "
        "profile); included: the Ready/Active set, "
        f"{len(entries)} undertaking(s); excluded: "
        f"{len(computed['excluded_projects'])} undertaking(s)"
        + (f" ({excluded_groups})" if excluded_groups else "")
        + "; basis: lower-bound recorded efforts"
        + (
            f"; {len(unestimated)} task(s) without estimates "
            "(their finishes are incomplete)"
            if unestimated
            else "; every included task carries a recorded estimate"
        )
        + "; "
        + (
            "established allocations seeded "
            f"({_num(computed['established_allocation_hours'])}h "
            "recorded)"
            if computed["established_allocations_seeded"]
            else "no established allocations recorded"
        )
        + f"; horizon {computed['horizon_weeks']} weeks.",
    ]
    over_committed = arrangement.get("over_committed_weeks") or []
    if over_committed:
        fixed.append(
            f"Capacity is over-committed in {len(over_committed)} "
            "week(s): established allocations and holds exceed "
            "the recorded capacity."
        )
    if not ordered:
        fixed.append(
            "No undertaking is in the committed set, so the "
            "baseline has no finishes to report."
        )

    def _line(entry: dict[str, Any]) -> str:
        label = entry["title"] or entry["project_id"]
        if entry["standing"] == "complete":
            return (
                f"'{label}': finishes in "
                f"{_num(entry['elapsed_weeks'])} weeks "
                f"(boundary {_num(entry['finish_boundary'])})"
            )
        if entry["standing"] == "incomplete":
            line = (
                f"'{label}': incomplete — "
                f"{len(entry['unresolved_task_ids'])} task(s) "
                "unresolved"
            )
            if entry["beyond_horizon_task_ids"]:
                line += (
                    f", {len(entry['beyond_horizon_task_ids'])} "
                    "task(s) beyond the horizon"
                )
            return line
        return f"'{label}': no recorded tasks in the committed set"

    def _omission(count: int) -> str:
        return (
            f"…and {count} more not shown here — each reachable "
            "by name (temporal.standing, records.discover)."
        )

    named: list[str] = []
    omitted = len(ordered)
    for entry in ordered[:MAX_IDENTITIES]:
        trial_named = named + [_line(entry)]
        trial_omitted = len(ordered) - len(trial_named)
        trial = " ".join(
            fixed
            + trial_named
            + ([_omission(trial_omitted)] if trial_omitted else [])
        )
        if len(trial) > MAX_SUMMARY_CHARS:
            break
        named = trial_named
        omitted = trial_omitted
    parts = fixed + named + ([_omission(omitted)] if omitted else [])
    summary = " ".join(parts)

    detail: dict[str, Any] = {
        "source": "portfolio_baseline",
        "person_id": computed["person_id"],
        "person_name": person_name,
        "capacity_hours_per_week": capacity,
        "start_week": computed["start_week"],
        "horizon_weeks": computed["horizon_weeks"],
        "assumptions": {
            "estimate_basis": "lower-bound recorded efforts",
            "included_projects": computed["included_projects"],
            "included_count": len(entries),
            "excluded_projects": computed["excluded_projects"],
            "excluded_by_status": excluded_by_status,
            "unestimated_tasks": unestimated,
            "unestimated_task_count": len(unestimated),
            "established_allocations_seeded": computed[
                "established_allocations_seeded"
            ],
            "established_allocation_hours": computed[
                "established_allocation_hours"
            ],
            "world_task_count": len(computed["world_tasks"]),
        },
        "projects": ordered,
        "projects_named": len(named),
        "projects_omitted": omitted,
        "over_committed_weeks": over_committed,
    }
    return "ok", summary, detail, basis_out


def _temporal_hypothetical(
    user_id: str,
    seat_id: str,
    project_id: str | None,
    args: dict[str, Any],
    conversation_id: str | None,
) -> tuple[str, str, dict, dict | None]:
    """A what-if recomputation over the undertaking's latest
    diagnosis (context_preparation.temporal_recompute). Persists
    nothing. With no diagnosis recorded, the recompute runs over
    a transient in-memory assembly of the current record
    (remediation S7) and the result says so plainly; a computation
    that cannot run at all (the project is not on record, or no
    capacity can be read for it) is a failed computation the seat
    can report honestly, not an exception."""
    if not project_id:
        return (
            "refused",
            "temporal.hypothetical: a project_id is required — "
            "nothing was computed.",
            {},
            None,
        )
    # Lazy import: context_preparation imports this module for the
    # advertisement; the executor's read of its recompute entry
    # point stays function-level, as throughout the codebase.
    from local_ai.conversation import context_preparation as CP

    deltas = args.get("deltas")
    toggles = args.get("toggles")
    if deltas is not None and not isinstance(deltas, dict):
        return "refused", "temporal.hypothetical: 'deltas' must be an object.", {}, None
    if toggles is not None and not isinstance(toggles, dict):
        return "refused", "temporal.hypothetical: 'toggles' must be an object.", {}, None
    if isinstance(deltas, dict) and deltas.get("project_weekly_rates") is not None:
        # Weekly draw rates (remediation S7 rate extension): a
        # maximum weekly draw per named project, stated explicitly
        # as scenario state — validated here the way the other
        # delta sections are bounded at this boundary.
        raw_rates = deltas["project_weekly_rates"]
        if not isinstance(raw_rates, dict) or any(
            not isinstance(pid, str)
            or not pid
            or isinstance(hours, bool)
            or not isinstance(hours, (int, float))
            or hours <= 0
            for pid, hours in raw_rates.items()
        ):
            return (
                "refused",
                "temporal.hypothetical: 'project_weekly_rates' must "
                "map project ids to hours per week (a number > 0).",
                {},
                None,
            )
    result = CP.temporal_recompute(
        user_id, project_id, deltas=deltas, toggles=toggles
    )
    if result is None:
        return (
            "failed",
            "The hypothetical was not computed: the computation "
            "failed — the project may not be on record, or no "
            "capacity can be read for it. No figure was produced "
            "this turn.",
            {"source": "temporal_recompute"},
            None,
        )
    transient = (result.get("base") or {}).get("kind") == "transient_assembly"
    target = result.get("target") or {}
    earliest = target.get("earliest_found") or {}
    applied = result.get("deltas_applied") or {}
    applied_names = sorted(k for k, v in applied.items() if v)
    displacement = result.get("displacement") or {}
    disp_entries, disp_total = _displacement_entries(user_id, displacement)
    # Not-applied report (remediation S7 PR2): delta material
    # that named nothing — unknown keys, unknown task ids, and
    # weekly rates for projects outside the assembled world —
    # normalized into one detail block the summary names.
    not_applied_raw = result.get("deltas_not_applied") or {}
    not_applied: dict[str, Any] = {
        "unknown_keys": list(not_applied_raw.get("unknown_keys") or []),
        "unknown_task_ids": {
            str(section): [str(i) for i in ids]
            for section, ids in (
                not_applied_raw.get("unknown_task_ids") or {}
            ).items()
        },
        "rates_not_applied": [
            str(pid) for pid in (result.get("rates_not_applied") or [])
        ],
    }
    # Identity resolution (remediation S7): the recorded path's
    # diagnosis names proposed work the record does not hold; the
    # transient path's tasks are all recorded, so the record
    # alone resolves them.
    diagnosis: dict[str, Any] | None = None
    if not transient:
        try:
            from local_ai.vision_execution import temporal_diagnosis as TD

            recorded = TD.latest_diagnosis_proposal(user_id, project_id)
            if recorded:
                diagnosis = recorded.get("diagnosis")
        except Exception:
            diagnosis = None
    unresolved_ids = earliest.get("unresolved_task_ids") or []
    unresolved = _task_identities(user_id, unresolved_ids, diagnosis=diagnosis)
    # Provisional estimates (remediation S7): the tasks this
    # turn's effort deltas supplied values for. Their figures are
    # the seat's provisional estimates, distinct from every
    # recorded figure the computation also used.
    provisional = _task_identities(
        user_id, applied.get("effort") or [], diagnosis=diagnosis
    )
    arrangement = result.get("arrangement") or {}
    sustainable_finish = (arrangement.get("sustainable") or {}).get(
        "target_finish"
    ) or {}
    detail = {
        "source": "transient_assembly" if transient else "temporal_recompute",
        "elapsed_weeks": earliest.get("elapsed_weeks"),
        "finish_boundary": earliest.get("finish_boundary"),
        "sustainable_elapsed_weeks": sustainable_finish.get("elapsed_weeks"),
        "capacity_hours_per_week": result.get("capacity_hours_per_week"),
        "unresolved_task_ids": len(unresolved_ids),
        "unresolved_tasks": unresolved,
        "provisional_estimates": provisional,
        "sustainable_status": result.get("sustainable_status")
        or target.get("sustainable_status"),
        "feasibility_class": target.get("feasibility_class"),
        "deltas_applied": applied_names,
        "displaced_projects": disp_total,
        "displaced": disp_entries,
    }
    if any(not_applied.values()):
        detail["deltas_not_applied"] = not_applied
    effort = _recorded_effort(user_id, project_id)
    if effort is not None:
        detail["recorded_effort"] = effort
    # Weekly draw rates (remediation S7 rate extension): the
    # rates as APPLIED (a rate naming a project outside the
    # assembled world is reported separately, never echoed as
    # applied) and the kernel's accommodated evidence — requested
    # vs accommodated, per pass — ride the detail only; the
    # summary text is unchanged in this pass.
    if applied.get("project_weekly_rates"):
        detail["project_weekly_rates"] = dict(applied["project_weekly_rates"])
    if result.get("rates_not_applied"):
        detail["project_weekly_rates_not_applied"] = list(
            result["rates_not_applied"]
        )
    arrangement = result.get("arrangement") or {}
    if (arrangement.get("target") or {}).get("weekly_rate"):
        detail["weekly_rate"] = arrangement["target"]["weekly_rate"]
    if (arrangement.get("sustainable") or {}).get("weekly_rate"):
        detail["weekly_rate_sustainable"] = arrangement["sustainable"][
            "weekly_rate"
        ]
    if arrangement.get("weekly_rates"):
        detail["weekly_rates"] = arrangement["weekly_rates"]
    # The input ledger (remediation S7 PR2): every computation
    # summary states what it ran against, what was applied and
    # what was not — in both directions, never by omission — and
    # labels each figure with the pass that produced it.
    if transient:
        parts = [
            "Hypothetical recomputation over a transient assembly "
            "of the current record — no diagnosis is recorded; "
            "nothing was recorded"
        ]
    else:
        parts = ["Hypothetical recomputation (nothing persisted, nothing reserved)"]
    if detail["capacity_hours_per_week"] is not None:
        parts.append(
            f"capacity used: {_num(detail['capacity_hours_per_week'])} h/week"
        )
    if effort is not None:
        parts.append(_recorded_effort_line(effort))
    if applied_names:
        settings = "under the settings stated this turn: " + ", ".join(
            applied_names
        )
    else:
        settings = "under the record's settings"
    if detail["elapsed_weeks"] is not None:
        advancing = (
            "advancing arrangement: earliest found finish in "
            f"{_num(detail['elapsed_weeks'])} weeks {settings}"
        )
        if disp_total:
            advancing += (
                " — the target takes capacity first; displacement "
                "below is this arrangement's"
            )
        parts.append(advancing)
        if unresolved:
            parts.append(
                f"{detail['unresolved_task_ids']} task(s) remain "
                f"unresolved: {_named(unresolved)}"
            )
    else:
        part = (
            "advancing arrangement: finish unknown "
            f"{settings} — "
            f"{detail['unresolved_task_ids']} tasks unresolved "
            "(unknown effort or gated)"
        )
        if unresolved:
            part += f": {_named(unresolved)}"
        parts.append(part)
    if detail["sustainable_status"]:
        parts.append(
            _sustainable_clause(
                detail["sustainable_status"],
                detail["feasibility_class"],
                detail["sustainable_elapsed_weeks"],
                detail["elapsed_weeks"],
            )
        )
    if provisional:
        parts.append(
            "provisional estimates (supplied this turn, not "
            f"recorded) applied to {_named(provisional)} — every "
            "other figure is the record's"
        )
    else:
        parts.append("no provisional estimates supplied")
    if applied_names:
        parts.append("deltas applied: " + ", ".join(applied_names))
    else:
        parts.append("no deltas applied — every figure is the record's")
    not_applied_clause = _not_applied_clause(user_id, not_applied)
    if not_applied_clause:
        parts.append(not_applied_clause)
    parts.extend(_weekly_rate_clauses(user_id, detail))
    if disp_total:
        parts.append(_displacement_clause(disp_entries, disp_total))
    basis_out = {
        "fold_seq": result.get("fold_seq"),
        "kernel_version": result.get("kernel_version"),
    }
    if transient:
        basis_out["source"] = "transient_assembly"
    parts.append(
        f"stamped fold {_num(basis_out['fold_seq'])}, "
        f"kernel {basis_out['kernel_version']}"
    )
    return "ok", "; ".join(parts) + ".", detail, basis_out


def _bound_block(text: str, cap: int) -> str:
    """Bound a multi-line block without collapsing its lines
    (``_bound`` is for one-line summaries)."""
    text = str(text or "").strip()
    if len(text) <= cap:
        return text
    return text[:cap].rstrip() + " […]"


def _temporal_diagnose(
    user_id: str,
    seat_id: str,
    project_id: str | None,
    args: dict[str, Any],
    conversation_id: str | None,
) -> tuple[str, str, dict, dict | None]:
    """Create a scaffold diagnosis and compute its arrangement
    (remediation S5). A recorded project scaffolds from its own
    record (``assemble_diagnosis``); an undertaking not yet on
    record scaffolds from its template (``propose_new_diagnosis``)
    and requires a ``title``. The scaffold + computation return
    to the seat in the result's ``seat_text``; the seat may then
    author the diagnosis from its follow-up reply (the
    diagnosis-patch trailer). Writes proposal material only —
    and only reaches here with the accumulation gate open (the
    executor refuses earlier)."""
    from local_ai.vision_execution import storage as S
    from local_ai.vision_execution import temporal_diagnosis as TD
    from local_ai.vision_execution import temporal_scenario as TS

    project = S.get_project(project_id, user_id) if project_id else None
    if project is not None:
        proposal = TD.assemble_diagnosis(user_id, project_id)
        scaffold_source = "the recorded undertaking"
    else:
        title = args.get("title")
        if not isinstance(title, str) or not title.strip():
            return (
                "refused",
                "temporal.diagnose: this undertaking is not on "
                "record — name it with a 'title' so a scaffold can "
                "be authored for it. Nothing was created.",
                {},
                None,
            )
        known_facts = args.get("known_facts")
        if known_facts is not None and not isinstance(known_facts, dict):
            return (
                "refused",
                "temporal.diagnose: 'known_facts' must be an "
                "object. Nothing was created.",
                {},
                None,
            )
        proposal = TS.propose_new_diagnosis(
            user_id,
            title=title.strip(),
            goal_text=str(args.get("goal_text") or ""),
            undertaking_kind=str(args.get("undertaking_kind") or "generic"),
            known_facts=known_facts,
        )
        project_id = proposal["project_id"]
        scaffold_source = "the undertaking template"

    computed: dict[str, Any] | None = None
    compute_note: str | None = None
    try:
        computed = TD.compute_diagnosis_arrangement(user_id, proposal["id"])
    except Exception as exc:  # capacity unavailable names itself
        compute_note = str(exc) or exc.__class__.__name__

    diagnosis = proposal["diagnosis"]
    goal = diagnosis.get("goal") or {}
    title_text = goal.get("title") or project_id
    parts = [
        f"Diagnosis scaffold v{proposal['version']} created for "
        f"'{title_text}' from {scaffold_source} — a template "
        "scaffold (a starting checklist), not yet any seat's "
        "authored diagnosis"
    ]
    basis_out: dict[str, Any] | None = None
    if computed is not None:
        arrangement = computed.get("arrangement") or {}
        target = arrangement.get("target") or {}
        earliest = target.get("earliest_found") or {}
        basis = computed.get("basis") or {}
        capacity = _capacity_from_basis(basis)
        if capacity is not None:
            parts.append(
                f"computed against {_num(capacity)} h/week of "
                "recorded capacity"
            )
        if earliest.get("elapsed_weeks") is not None:
            parts.append(
                "advancing arrangement: earliest found finish in "
                f"{_num(earliest['elapsed_weeks'])} weeks under "
                "the record's settings"
            )
        else:
            parts.append(
                "advancing arrangement computed; its finish is "
                "unknown (unresolved tasks)"
            )
        if target.get("sustainable_status"):
            sustainable_finish = (arrangement.get("sustainable") or {}).get(
                "target_finish"
            ) or {}
            parts.append(
                _sustainable_clause(
                    target["sustainable_status"],
                    target.get("feasibility_class"),
                    sustainable_finish.get("elapsed_weeks"),
                    earliest.get("elapsed_weeks"),
                )
            )
        basis_out = {
            "fold_seq": basis.get("fold_seq"),
            "kernel_version": basis.get("kernel_version"),
        }
    else:
        parts.append(f"no arrangement could be computed yet: {compute_note}")
    summary = "; ".join(parts) + "."

    seat_lines = [
        f"The scaffold's structure (proposal {proposal['id']}, "
        f"project {project_id}):",
        "Requirements:",
    ]
    for requirement in diagnosis.get("requirements") or []:
        marker = " [unknown]" if requirement.get("unknown") else ""
        seat_lines.append(
            f"- {requirement['id']}: {requirement.get('title')}{marker}"
        )
    questions = diagnosis.get("unresolved_questions") or []
    if questions:
        seat_lines.append("Unresolved questions:")
        for question in questions[:6]:
            seat_lines.append(
                f"- {question['id']}: {question.get('question')}"
            )
    seat_lines.append(
        "You may now AUTHOR this diagnosis. If the scaffold is "
        "wrong or incomplete — a requirement it never had, a "
        "wrong goal, an assumption that does not hold — end your "
        "reply with ONE trailer line:\n"
        '[[diagnosis-patch: {"add_requirements": [{"id": '
        '"req:prop:<name>", "title": "..."}], "goal": {"brief": '
        '"..."}}]]\n'
        "Patch operations: tasks / add_tasks / remove_tasks "
        "(task nodes); add_requirements / requirements / "
        "remove_requirements; goal {title, brief}; "
        "add_assumptions / assumptions / remove_assumptions / "
        "set_assumptions; questions_resolved. A valid patch is "
        "applied as a new version authored by you, and your reply "
        "text is stored verbatim as that version's narrative. If "
        "you do not patch, the scaffold stands labeled as a "
        "scaffold — present it as a starting checklist, never as "
        "your own diagnosis."
    )
    detail: dict[str, Any] = {
        "source": "diagnosis_proposal",
        "proposal_id": proposal["id"],
        "project_id": project_id,
        "proposal_version": proposal["version"],
        "scaffold": True,
        "computed": computed is not None,
        "seat_text": _bound_block("\n".join(seat_lines), 3500),
    }
    return "ok", summary, detail, basis_out


def _open_question_ids(proposal: dict[str, Any] | None) -> list[str]:
    """A diagnosis proposal's recorded open question ids — the
    ids ``questions_resolved`` takes (PR-D5: a validation
    refusal names them, connecting the refusal's schema to the
    questions the diagnose result already surfaced)."""
    diagnosis = (proposal or {}).get("diagnosis") or {}
    return [
        str(question["id"])
        for question in diagnosis.get("unresolved_questions") or []
        if question.get("id")
    ]


def _validation_refusal_detail(
    proposal_id: str | None, schema: str
) -> dict[str, Any]:
    """The detail a patch validation refusal carries (PR-D5):
    its kind (the class the service's bounded retry answers),
    the schema the refusal returns to the seat — riding
    ``seat_text``, so the follow-up's result block shows it —
    and the same schema under its own key for the record."""
    detail: dict[str, Any] = {
        "source": "diagnosis_proposal",
        "refusal_kind": "validation",
        "refusal_schema": schema,
        "seat_text": (
            "The sanctioned patch grammar, for the corrected "
            f"re-issue:\n{schema}"
        ),
    }
    if proposal_id:
        detail["proposal_id"] = proposal_id
    return detail


def _temporal_correct(
    user_id: str,
    seat_id: str,
    project_id: str | None,
    args: dict[str, Any],
    conversation_id: str | None,
) -> tuple[str, str, dict, dict | None]:
    """Apply a visitor correction to the undertaking's latest
    diagnosis (remediation S5): the patch lands as a new
    ``visitor_corrected`` version through the governed patch
    path, with the visitor's verbatim words stored as evidence,
    distinct from the patch interpretation. A validation refusal
    returns to the seat in this result — plainly, with the
    proposal unchanged, and (PR-D5) with the real per-op schema
    attached, so the seat can correct the patch against the
    grammar instead of guessing at it."""
    from local_ai.vision_execution import temporal_diagnosis as TD

    if not project_id:
        return (
            "refused",
            "temporal.correct: a project_id is required — "
            "nothing was corrected.",
            {},
            None,
        )
    patch = args.get("patch")
    if not isinstance(patch, dict):
        return (
            "refused",
            "temporal.correct: 'patch' must be a JSON object — "
            "nothing was corrected.",
            _validation_refusal_detail(
                None, TD.patch_refusal_schema(None)
            ),
            None,
        )
    visitor_words = args.get("visitor_words")
    if not isinstance(visitor_words, str) or not visitor_words.strip():
        return (
            "refused",
            "temporal.correct: the visitor's own words "
            "('visitor_words') are required — a correction "
            "carries its evidence. Nothing was corrected.",
            {},
            None,
        )
    proposal = TD.latest_diagnosis_proposal(user_id, project_id)
    if proposal is None:
        return (
            "failed",
            "No diagnosis is recorded for this undertaking — "
            "there is nothing to correct.",
            {"source": "diagnosis_proposal"},
            None,
        )
    authorship = TD.authorship_record(
        "visitor_corrected",
        seat_id=seat_id,
        conversation_id=conversation_id,
        evidence=visitor_words,
    )
    try:
        new_proposal = TD.edit_diagnosis_proposal(
            user_id, proposal["id"], patch, authorship=authorship
        )
    except TD.DiagnosisPatchRefused as exc:
        # A validation refusal (PR-D5): the patch was refused
        # whole by the governed grammar — nothing applied — and
        # the refusal returns the real per-op schema (the
        # attempted ops' shapes, or the full grammar when the
        # patch reached outside it) with the diagnosis's open
        # question ids, so the seat's one retry corrects against
        # the grammar rather than guessing.
        return (
            "refused",
            f"temporal.correct: the correction was refused — {exc}",
            _validation_refusal_detail(
                proposal["id"],
                TD.patch_refusal_schema(
                    patch, _open_question_ids(proposal)
                ),
            ),
            None,
        )
    except (
        TD.DiagnosisConflict,
        TD.DiagnosisNotFound,
    ) as exc:
        return (
            "refused",
            f"temporal.correct: the correction was refused — {exc}",
            {"source": "diagnosis_proposal", "proposal_id": proposal["id"]},
            None,
        )
    basis = new_proposal.get("basis") or {}
    basis_out = (
        {
            "fold_seq": basis.get("fold_seq"),
            "kernel_version": basis.get("kernel_version"),
        }
        if basis
        else None
    )
    if new_proposal.get("arrangement"):
        landed = "its arrangement was recomputed under the correction"
    else:
        landed = "no arrangement is attached to the new version"
    summary = (
        f"Correction recorded as diagnosis v{new_proposal['version']} "
        "for this undertaking (visitor-corrected; the visitor's "
        f"words are kept as evidence on the version); {landed}."
    )
    detail = {
        "source": "diagnosis_proposal",
        "proposal_id": new_proposal["id"],
        "project_id": project_id,
        "proposal_version": new_proposal["version"],
    }
    return "ok", summary, detail, basis_out


#: The no-match epistemic clause (founder's rule, 2026-11-29):
#: a failed search is not evidence that something does not
#: exist. Every search outcome in this module reports the
#: SEARCH's outcome — what the search found — never a claim
#: about what exists; the record may simply hold the thing
#: under other words, and the honest next step is to ask for
#: the name as the visitor knows it.
_NO_MATCH_CLAUSE = (
    "A search that finds no match does not show that the "
    "thing does not exist; it may be recorded under other "
    "words."
)


def _suggestions_suffix(suggestions: list[dict[str, str]]) -> str:
    """The one presentation of unbound suggestions, shared by
    every search outcome that carries them (the seam's
    not-found refusal and records.discover alike, so the seat
    meets the same words whichever surface produced them): the
    near titles are CANDIDATES the seat can offer the visitor —
    titles it can name in the conversation — marked as
    suggestions, never as matches, never bound."""
    return (
        " Suggestions — not matched, offered as candidates to "
        f"put to the visitor: {_named(suggestions, cap=3)} — "
        "near titles only; ask the visitor whether one of "
        "these is meant; a suggestion is not a match and is "
        "never bound."
    )


def _records_discover(
    user_id: str,
    seat_id: str,
    project_id: str | None,
    args: dict[str, Any],
    conversation_id: str | None,
) -> tuple[str, str, dict, dict | None]:
    """Active discovery (Shared Faculty of Discovery, PR-D2):
    the candidate records a query matches in the caller's own
    Vision Execution records, through the shared resolver's
    title/containment semantics (:func:`discovery.discover_records`)
    — the investigation step for a reference the seat cannot yet
    address. Each candidate carries its title, kind, id, and for
    projects its status and recorded effort, so the seat can
    address a computation at it next. Near titles ride along as
    suggestions — marked as suggestions, never as matches.

    Reads only: nothing is written, and the conversation's
    selected subject is never touched. ``project_id`` is not
    this capability's arg (the seam passes None); the args are
    ``{"query": "<text>", "kind": "project"}`` with kind
    optional, defaulting to "project"."""
    query = args.get("query")
    if not isinstance(query, str) or not query.strip():
        return (
            "refused",
            "records.discover: a 'query' — the words of the "
            "reference to investigate — is required; nothing "
            "was retrieved.",
            {},
            None,
        )
    query = query.strip()
    kind = args.get("kind", "project")
    if not isinstance(kind, str) or not kind.strip():
        return (
            "refused",
            "records.discover: 'kind' must name a record kind; "
            "nothing was retrieved.",
            {},
            None,
        )
    kind = kind.strip()
    supported = _discovery.supported_kinds()
    if kind not in supported:
        return (
            "refused",
            f"records.discover: kind '{kind}' is not supported "
            f"— supported kinds: {', '.join(supported)}. "
            "Nothing was retrieved.",
            {},
            None,
        )
    outcome = _discovery.discover_records(user_id, query, kind=kind)
    matches_detail: list[dict[str, Any]] = []
    entries: list[str] = []
    for match in outcome.matches:
        entry: dict[str, Any] = {
            "id": match["id"],
            "title": match["title"],
            "kind": kind,
        }
        facts: list[str] = [f"id {match['id']}"]
        if kind == "project":
            entry["status"] = match.get("status", "")
            if entry["status"]:
                facts.append(f"status {entry['status']}")
            effort = _recorded_effort(user_id, match["id"])
            entry["recorded_effort"] = effort
            if effort is not None:
                facts.append(_recorded_effort_line(effort))
        elif kind == "decision":
            for key in ("decision_type", "entity_type", "entity_id", "created_at"):
                if key in match:
                    entry[key] = match[key]
            facts.append(
                f"{match.get('decision_type', '')} on "
                f"{match.get('entity_type', '')} {match.get('entity_id', '')}"
                f" at {match.get('created_at', '')}"
            )
        elif kind == "development":
            for key in (
                "character_id",
                "act_count",
                "verdict_count",
                "material_count",
                "expression_link_count",
            ):
                if key in match:
                    entry[key] = match[key]
            facts.append(
                f"character {match.get('character_id', '')}: "
                f"{match.get('act_count', 0)} act(s), "
                f"{match.get('verdict_count', 0)} verdict(s), "
                f"{match.get('material_count', 0)} material record(s), "
                f"{match.get('expression_link_count', 0)} expression link(s)"
            )
        matches_detail.append(entry)
        label = match["title"] or match["id"]
        entries.append(f"'{label}' ({'; '.join(facts)})")
    detail: dict[str, Any] = {
        "source": "records_discovery",
        "query": query,
        "kind": kind,
        "matches": matches_detail,
        "matches_total": outcome.matches_total,
        "suggestions": outcome.suggestions,
    }
    if entries:
        summary = (
            f"records.discover: {outcome.matches_total} {kind}(s) "
            f"match '{query}'"
        )
        if outcome.matches_total > len(entries):
            summary += f" — showing the first {len(entries)}"
        summary += f": {'; '.join(entries)}."
    else:
        summary = (
            f"records.discover: the search found no {kind} "
            f"records matching '{query}' — nothing was "
            f"retrieved. {_NO_MATCH_CLAUSE}"
        )
    if outcome.suggestions:
        summary += _suggestions_suffix(outcome.suggestions)
    return "ok", summary, detail, None


#: The code-declared registry (no table, no store): name ->
#: handler. Handlers take (user_id, seat_id, project_id, args,
#: conversation_id) and return (status, summary_text, detail,
#: basis). The write handlers (WRITE_CAPABILITIES) are reached
#: only with the accumulation gate open — the executor refuses
#: them earlier, in one place.
_HANDLERS: dict[str, Callable[..., tuple[str, str, dict, dict | None]]] = {
    "temporal.standing": _temporal_standing,
    "temporal.portfolio": _temporal_portfolio,
    "temporal.hypothetical": _temporal_hypothetical,
    "temporal.diagnose": _temporal_diagnose,
    "temporal.correct": _temporal_correct,
    "records.discover": _records_discover,
}

#: The capability names, for the seam's known-capability check.
CAPABILITIES = frozenset(_HANDLERS)


def execute_capability(
    user_id: str,
    seat_id: str,
    capability: str,
    args: dict[str, Any] | None,
    *,
    conversation_id: str | None = None,
) -> dict[str, Any]:
    """Execute one capability, failure-isolated.

    Returns ``{capability, status, summary_text, detail, basis,
    duration_ms}`` with status ``ok`` | ``refused`` | ``failed`` |
    ``ambiguous`` (a project reference naming more than one of
    the caller's undertakings — nothing dispatched; see the
    direct-addressing block below). A project reference resolved
    beneath the seam adds ``reference`` / ``resolved_project_id``
    / ``resolution`` fields to the result, carried into the
    invocation record. Unknown capabilities and malformed args
    are refusals; handler exceptions are failures with a plain
    reason. Never raises.
    The read capabilities never write; the write capabilities
    (diagnosis authorship) write proposal material only, and only
    with the accumulation gate open — the gate is checked HERE,
    at the conversational write seam, before any handler runs.
    """
    started = time.perf_counter()

    def _result(status: str, summary: str, detail: dict, basis: dict | None):
        return {
            "capability": capability,
            "status": status,
            "summary_text": _bound(summary),
            "detail": detail,
            "basis": basis,
            "duration_ms": int((time.perf_counter() - started) * 1000),
        }

    handler = _HANDLERS.get(capability)
    if handler is None:
        return _result(
            "refused",
            f"Unknown capability '{capability}' — nothing was computed.",
            {},
            None,
        )
    if not isinstance(args, dict):
        return _result(
            "refused",
            f"{capability}: args must be a JSON object — nothing was computed.",
            {},
            None,
        )
    if capability in WRITE_CAPABILITIES and not diagnosis_accumulation_enabled():
        return _result(
            "refused", _accumulation_gate_refusal(capability), {}, None
        )
    # Argument-shape validation (context organization pass,
    # 2026-11-29): the args are validated against the
    # capability's sanctioned keys BEFORE anything dispatches —
    # an unrecognized key, or a project_id present but not a
    # string, refuses the invocation whole, in the PR-D5
    # validation shape (see the module docstring). Until this
    # pass both degraded silently: an ignored key could change
    # the invocation's scope (a standing reference under the
    # wrong key ran the portfolio form and recorded ok), and a
    # non-string project_id was read as no reference at all.
    problems: list[str] = []
    unknown_keys = sorted(
        key for key in args if key not in _CAPABILITY_ARG_KEYS[capability]
    )
    if unknown_keys:
        problems.append(
            "unrecognized argument(s): " + ", ".join(unknown_keys)
        )
    if capability in _PROJECT_ADDRESSED_CAPABILITIES:
        raw_ref = args.get("project_id")
        if raw_ref is not None and not isinstance(raw_ref, str):
            problems.append(
                "'project_id' must be a string — an id or a name"
            )
    if problems:
        return _result(
            "refused",
            f"{capability}: the invocation's arguments are "
            f"malformed — {'; '.join(problems)}. Nothing was "
            "computed or changed: an invocation never executes "
            "at a scope other than the one it names, and an "
            "unrecognized argument is never silently dropped. "
            "The sanctioned arguments are "
            f"{_CAPABILITY_ARG_SCHEMAS[capability]}.",
            _args_refusal_detail(capability, unknown_keys),
            None,
        )
    raw_project_id = (
        args.get("project_id")
        if capability in _PROJECT_ADDRESSED_CAPABILITIES
        else None
    )
    project_id = (
        raw_project_id.strip()
        if isinstance(raw_project_id, str) and raw_project_id.strip()
        else None
    )
    # Direct addressing (Shared Faculty of Discovery, PR-D1):
    # the project_id value may be the undertaking's id OR its
    # name as the visitor calls it. The shared deterministic
    # resolver (local_ai/conversation/discovery.py) runs beneath
    # this seam — the one dispatch every capability passes
    # through — against the caller's own records only:
    #
    # * an existing id dispatches exactly as before (no
    #   resolution fields anywhere);
    # * a uniquely resolved name dispatches against the resolved
    #   record, and the result carries the reference as given,
    #   the resolved id, and the resolution path, so the record
    #   shows what was asked for and what it bound to;
    # * an ambiguous name does NOT dispatch: the result names the
    #   candidates and the seat clarifies with the visitor which
    #   is meant — ambiguity resolved through conversation, not
    #   machinery (status "ambiguous", a distinct non-ok status
    #   the follow-up machinery already tolerates: the result
    #   block prints it and the honesty discipline covers any
    #   non-ok status);
    # * an absent name does not dispatch either — EXCEPT
    #   temporal.diagnose, which owns the prospective-undertaking
    #   path (a title + goal_text for records that do not exist
    #   yet, and its own existence refusal) and receives the args
    #   unchanged, with the not-found outcome noted on its
    #   result. The other capabilities return a not-found refusal
    #   naming the reference and, when present, near titles as
    #   suggestions the seat may put to the visitor — a
    #   suggestion is never bound.
    #
    # An empty/absent project_id attempts no resolution: the
    # portfolio form and the handlers' own required-id refusals
    # stand exactly as before.
    resolution_fields: dict[str, Any] = {}
    if project_id is not None:
        resolution = _discovery.resolve_reference(user_id, project_id)
        if resolution.status == "resolved" and resolution.via != "id":
            resolution_fields = {
                "reference": project_id,
                "resolved_project_id": resolution.record_id,
                "resolution": resolution.via,
            }
            project_id = resolution.record_id
        elif resolution.status == "ambiguous":
            named = _named(resolution.candidates, cap=5)
            remainder = len(resolution.candidates) - 5
            summary = (
                f"{capability}: the name '{project_id}' matches "
                f"more than one undertaking — candidates: "
                f"{named}"
                + (f", and {remainder} more" if remainder > 0 else "")
                + ". Nothing was computed. Ask the visitor which "
                "candidate they mean, then invoke again with that "
                "name or its id."
            )
            result = _result(
                "ambiguous",
                summary,
                {
                    "resolution": "ambiguous",
                    "reference": project_id,
                    "candidates": resolution.candidates,
                },
                None,
            )
            result.update(
                {
                    "reference": project_id,
                    "resolution": "ambiguous",
                    "candidates": resolution.candidates,
                }
            )
            return result
        elif resolution.status == "not_found":
            if capability == "temporal.diagnose":
                resolution_fields = {
                    "reference": project_id,
                    "resolution": "not_found",
                }
            else:
                summary = (
                    f"{capability}: the search found no "
                    f"undertaking matching '{project_id}' — "
                    f"nothing was computed. {_NO_MATCH_CLAUSE}"
                )
                if resolution.suggestions:
                    summary += _suggestions_suffix(
                        resolution.suggestions
                    )
                result = _result(
                    "refused",
                    summary,
                    {
                        "resolution": "not_found",
                        "reference": project_id,
                        "suggestions": resolution.suggestions,
                    },
                    None,
                )
                result.update(
                    {
                        "reference": project_id,
                        "resolution": "not_found",
                        "suggestions": resolution.suggestions,
                    }
                )
                return result
    try:
        status, summary, detail, basis = handler(
            user_id, seat_id, project_id, args, conversation_id
        )
    except Exception:
        logger.exception("capability access: %s failed", capability)
        return _result(
            "failed",
            f"{capability}: the computation failed — no figure was "
            "produced this turn.",
            {},
            None,
        )
    result = _result(status, summary, detail, basis)
    result.update(resolution_fields)
    return result


# ---------------------------------------------------------------------------
# the group planner — bounded grouped invocation (remediation S7 PR3)
# ---------------------------------------------------------------------------


@dataclass
class GroupMember:
    """One parsed invocation's place in its reply's group.

    ``action`` is "execute" or "refuse"; a refusal carries its
    plain ``refusal_reason`` (the existing per-invocation reasons,
    or a group-bound reason naming the bound). ``group_index`` is
    the member's 1-based position among the reply's TRAILER
    invocations (None for a non-trailer span, which is never a
    group member); ``group_size`` is the trailer count.
    ``execution_order`` is the member's 1-based position in the
    execution sequence — reads first, the write last — or None
    when refused. ``turn_start_basis`` marks an executed read in
    a mixed group: it was computed against the record as of the
    turn's start, before the group's write ran."""

    invocation: Invocation
    action: str = "refuse"
    refusal_reason: str | None = None
    group_index: int | None = None
    group_size: int = 0
    execution_order: int | None = None
    turn_start_basis: bool = False

    def record_group(self) -> dict[str, Any] | None:
        """The record's group field, present only on grouped
        turns (more than one trailer invocation): the member's
        position and size, and its execution order (None when it
        did not execute). Single-invocation turns keep the
        pre-grouping record shape exactly."""
        if self.group_size <= 1 or self.group_index is None:
            return None
        return {
            "index": self.group_index,
            "size": self.group_size,
            "execution_order": self.execution_order,
        }


def plan_invocation_group(invocations: list[Invocation]) -> list[GroupMember]:
    """Plan one reply's invocations under the group bounds.

    Pure planning — nothing executes here. The group is the
    reply's trailer invocations, in reply order: the first
    ``MAX_INVOCATIONS_PER_REPLY`` form the group; any beyond are
    refused with the count bound. Within the group, a malformed
    or unknown member is refused individually (the existing
    reasons) and does not poison the rest; the first well-formed
    proposal-writing member is the group's write and any further
    write is refused with the one-write bound. Execution order is
    unambiguous by construction: every read executes first, in
    reply order, against the turn-start record; the single write
    executes last. Non-trailer spans are refused for position, as
    before, and are not group members. Members are returned in
    reply order; the service executes in ``execution_order``.
    """
    group_size = sum(1 for inv in invocations if inv.in_trailer)
    members: list[GroupMember] = []
    trailer_seen = 0
    write_taken = False
    executable: list[GroupMember] = []
    for inv in invocations:
        member = GroupMember(invocation=inv, group_size=group_size)
        if not inv.in_trailer:
            member.refusal_reason = (
                "refused: invocation not in trailer position — "
                "stripped, not executed"
            )
        else:
            trailer_seen += 1
            member.group_index = trailer_seen
            if trailer_seen > MAX_INVOCATIONS_PER_REPLY:
                member.refusal_reason = f"refused: {GROUP_COUNT_REASON}"
            elif inv.args_error is not None:
                member.refusal_reason = (
                    f"refused: malformed invocation ({inv.args_error})"
                )
            elif inv.capability not in CAPABILITIES:
                member.refusal_reason = (
                    f"refused: unknown capability '{inv.capability}'"
                )
            elif inv.capability in WRITE_CAPABILITIES and write_taken:
                member.refusal_reason = f"refused: {GROUP_WRITE_REASON}"
            else:
                member.action = "execute"
                if inv.capability in WRITE_CAPABILITIES:
                    write_taken = True
                executable.append(member)
        members.append(member)
    ordered = [
        m for m in executable if m.invocation.capability not in WRITE_CAPABILITIES
    ] + [
        m for m in executable if m.invocation.capability in WRITE_CAPABILITIES
    ]
    for position, member in enumerate(ordered, start=1):
        member.execution_order = position
    if any(
        m.invocation.capability in WRITE_CAPABILITIES for m in ordered
    ):
        for member in ordered:
            if member.invocation.capability not in WRITE_CAPABILITIES:
                member.turn_start_basis = True
    return members


def annotate_turn_start_basis(result: dict[str, Any]) -> dict[str, Any]:
    """A copy of an executed read's result whose summary carries
    the turn-start basis (remediation S7 PR3): in a mixed group
    the read was computed against the record as of the turn's
    start, and the summary — which rides both the follow-up block
    and the invocation record — says so, so the seat cannot
    present the read as reflecting the group's own write."""
    annotated = dict(result)
    annotated["summary_text"] = (
        f"{result.get('summary_text', '')} "
        f"Basis: {TURN_START_BASIS_NOTE}."
    )
    return annotated


# ---------------------------------------------------------------------------
# the record — conversational retention + telemetry, no new archive
# ---------------------------------------------------------------------------


def args_hash(args: dict[str, Any] | None, raw_args: str = "") -> str:
    """The record's args fingerprint: sha256 of the canonical args
    JSON (or of the raw args text when the args never parsed). The
    hash always covers the FULL original args — before any
    preservation redaction or bound (remediation S7 K9) — so it
    remains the integrity check on exactly what the seat sent."""
    if isinstance(args, dict):
        canonical = json.dumps(args, sort_keys=True, default=str)
    else:
        canonical = raw_args or ""
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


#: The bound on a record's preserved args (remediation S7 K9,
#: founder-approved 2026-11-29): the canonical JSON of the
#: preserved copy may not exceed this many characters. Over the
#: cap the record stays hash-only — as every record was before
#: K9 — and carries the honest marker ``args_truncated``; the
#: truncation is never silent.
MAX_PRESERVED_ARGS_CHARS = 2000

#: The one arg whose VALUE is never preserved: ``visitor_words``
#: carries the visitor's verbatim words as a correction's
#: evidence. It stays hash-only in the preserved args — the
#: words themselves live in the conversation record and, when a
#: correction lands, in the proposal's governed authorship
#: evidence (temporal_diagnosis.authorship_record). References
#: over duplication, per the founder's K9 terms.
VISITOR_WORDS_ARG = "visitor_words"


def _preserved_args(
    args: dict[str, Any],
) -> tuple[dict[str, Any] | None, bool]:
    """A record's bounded structured args (remediation S7 K9):
    the args as the seat gave them, normalized to canonical JSON
    form (sorted keys, JSON values — the same normalization
    :func:`args_hash` fingerprints), with ``visitor_words``
    redacted to its hash. Returns ``(preserved, truncated)``:
    when the redacted canonical form exceeds
    MAX_PRESERVED_ARGS_CHARS the args are not preserved at all
    (None) and truncated is True — the record keeps the hash and
    the marker, never a silent partial copy."""
    redacted = dict(args)
    if VISITOR_WORDS_ARG in redacted:
        words = redacted[VISITOR_WORDS_ARG]
        text = (
            words
            if isinstance(words, str)
            else json.dumps(words, sort_keys=True, default=str)
        )
        redacted[VISITOR_WORDS_ARG] = {
            "hash_only": True,
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }
    canonical = json.dumps(redacted, sort_keys=True, default=str)
    if len(canonical) > MAX_PRESERVED_ARGS_CHARS:
        return None, True
    return json.loads(canonical), False


def invocation_record(
    *,
    capability: str,
    args: dict[str, Any] | None,
    raw_args: str = "",
    seat_id: str,
    status: str,
    basis: dict[str, Any] | None,
    duration_ms: int,
    result_summary: str,
    group: dict[str, Any] | None = None,
    basis_note: str | None = None,
    reference: str | None = None,
    resolved_project_id: str | None = None,
    resolution: str | None = None,
    candidates: list[dict[str, str]] | None = None,
    suggestions: list[dict[str, str]] | None = None,
    refusal_kind: str | None = None,
    refusal_schema: str | None = None,
) -> dict[str, Any]:
    """One invocation record, riding the assistant message's
    context_json (the generation manifest's carriage): an id, the
    capability, the args HASH, the invoking seat, the status, the
    basis stamps, the duration, and a bounded result summary.
    Remediation S7 K9 adds the args preservation, on EVERY
    outcome (executed, refused, ambiguous, not-found, grouped
    members, refused patches): a bounded structured ``args``
    copy alongside the hash — the seat's attempt, reconstructable
    after the fact — with ``visitor_words`` redacted to its hash
    inside the copy. An over-cap payload carries no ``args`` and
    an ``args_truncated`` marker instead (hash-only, as before
    K9, but never silently); args that never parsed as a JSON
    object carry an ``args_unparsed`` marker and no copy (the
    hash covers the raw text). A refused write's operation rides
    the same fields — for a refused diagnosis patch, the patch
    itself is the ``temporal.correct`` args' ``patch`` member
    (or the patch record's args), with the refusal reasons in the
    record's summary. On
    grouped turns (remediation S7 PR3) a member's record also
    carries its ``group`` position/size/execution-order, and a
    mixed-group read carries the turn-start ``basis_note``; both
    fields are absent on single-invocation turns, whose record
    shape is unchanged. When the invocation's project reference
    was resolved beneath the seam (Shared Faculty of Discovery,
    PR-D1) the record also carries the ``reference`` as given and
    its outcome — ``resolved_project_id`` + ``resolution`` (the
    via) for a binding, or the ``candidates`` / ``suggestions``
    an ambiguous / not-found outcome returned unbound; all absent
    when the reference was already a record id or no reference
    was given. A patch refused on validation (PR-D5) also
    carries its ``refusal_kind`` (``"validation"`` — the class
    the bounded same-turn retry answers) and the
    ``refusal_schema`` text the refusal returned to the seat, so
    the record shows exactly what the seat was given to correct
    against; both absent on every other outcome. A retried
    attempt's record and its original's are linked by the
    service (``retry_of`` / ``retried_as``), stamped only when a
    retry actually ran."""
    record: dict[str, Any] = {
        "id": uuid.uuid4().hex,
        "capability": capability,
        "args_hash": args_hash(args, raw_args),
        "seat_id": seat_id,
        "status": status,
        "basis": basis,
        "duration_ms": int(duration_ms),
        "result_summary": _bound(result_summary),
    }
    if isinstance(args, dict):
        preserved, truncated = _preserved_args(args)
        if preserved is not None:
            record["args"] = preserved
        if truncated:
            record["args_truncated"] = True
    elif raw_args:
        record["args_unparsed"] = True
    if group is not None:
        record["group"] = group
    if basis_note is not None:
        record["basis_note"] = basis_note
    if reference is not None:
        record["reference"] = reference
    if resolved_project_id is not None:
        record["resolved_project_id"] = resolved_project_id
    if resolution is not None:
        record["resolution"] = resolution
    if candidates is not None:
        record["candidates"] = candidates
    if suggestions is not None:
        record["suggestions"] = suggestions
    if refusal_kind is not None:
        record["refusal_kind"] = refusal_kind
    if refusal_schema is not None:
        record["refusal_schema"] = refusal_schema
    return record


def refusal_record(
    invocation: Invocation,
    seat_id: str,
    reason: str,
    *,
    group: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A record for an invocation that never executed: malformed,
    unknown, out of trailer position, or over a group bound."""
    return invocation_record(
        capability=invocation.capability,
        args=invocation.args,
        raw_args=invocation.raw_args,
        seat_id=seat_id,
        status="refused",
        basis=None,
        duration_ms=0,
        result_summary=reason,
        group=group,
    )


def result_record(
    result: dict[str, Any],
    invocation: Invocation,
    seat_id: str,
    *,
    group: dict[str, Any] | None = None,
    basis_note: str | None = None,
) -> dict[str, Any]:
    """A record for an executed invocation, from its result —
    including the seam's direct-addressing outcome (reference,
    resolved id, resolution path, or the unbound candidates /
    suggestions) when the result carries one, and a validation
    refusal's kind + returned schema (PR-D5) when the result's
    detail carries them."""
    detail = result.get("detail") or {}
    return invocation_record(
        capability=result["capability"],
        args=invocation.args,
        raw_args=invocation.raw_args,
        seat_id=seat_id,
        status=result["status"],
        basis=result.get("basis"),
        duration_ms=result.get("duration_ms", 0),
        result_summary=result.get("summary_text", ""),
        group=group,
        basis_note=basis_note,
        reference=result.get("reference"),
        resolved_project_id=result.get("resolved_project_id"),
        resolution=result.get("resolution"),
        candidates=result.get("candidates"),
        suggestions=result.get("suggestions"),
        refusal_kind=detail.get("refusal_kind"),
        refusal_schema=detail.get("refusal_schema"),
    )


def _result_body_lines(result: dict[str, Any]) -> list[str]:
    """One executed result's lines for a follow-up block: its
    status, its summary, a handler's fuller seat brief when one
    rides the detail (remediation S5: the diagnose scaffold's
    structure + the authorship invitation), and its basis stamps."""
    lines = [
        f"Status: {result['status']}",
        result["summary_text"],
    ]
    seat_text = (result.get("detail") or {}).get("seat_text")
    if seat_text:
        lines.append(str(seat_text))
    basis = result.get("basis") or {}
    if basis.get("fold_seq") is not None or basis.get("kernel_version"):
        lines.append(
            f"Basis: fold {basis.get('fold_seq')}, "
            f"kernel {basis.get('kernel_version')}."
        )
    return lines


def result_block(result: dict[str, Any]) -> str:
    """The extra_instructions block carrying a single executed
    result into the seat's follow-up generation: the result, its
    stamps, and the honesty discipline for speaking from it.
    Single-invocation turns keep this shape exactly (remediation
    S7 PR3); grouped turns use :func:`group_result_block`."""
    lines = [
        "Computed capability result — you invoked "
        f"{result['capability']} this turn, and the deterministic "
        "machinery answered before your reply is delivered:",
        *_result_body_lines(result),
    ]
    lines.append(
        "Answer using this result: its figures are computed, and "
        "only its figures may be presented as computed. If the "
        "status is not ok, say plainly that the computation did "
        "not run and answer without computed figures. Do not "
        "append another invocation — invocations are not executed "
        "from a follow-up reply."
    )
    return "\n".join(lines)


def group_result_block(
    results: list[dict[str, Any]],
    refused: list[tuple[str, str]],
) -> str:
    """The extra_instructions block carrying a GROUP's results
    into the seat's one follow-up generation (remediation S7
    PR3): every executed result as its own labeled block, in
    execution order (reads first, the write last), then a
    refused-members note naming each member of the reply that did
    not execute and why — so the seat acknowledges them rather
    than claiming them — and the honesty discipline."""
    lines = [
        "Computed capability results — you invoked a group of "
        "capabilities this turn, and the deterministic machinery "
        "answered before your reply is delivered. Grouped reads "
        "were computed against the record as of the turn's start; "
        "the group's write, when one ran, ran last:"
    ]
    for position, result in enumerate(results, start=1):
        lines.append("")
        lines.append(
            f"[Result {position} of {len(results)} — "
            f"{result['capability']}]"
        )
        lines.extend(_result_body_lines(result))
    if refused:
        lines.append("")
        named = "; ".join(
            f"{capability} — {reason}" for capability, reason in refused[:5]
        )
        if len(refused) > 5:
            named += f"; and {len(refused) - 5} more refused member(s)"
        lines.append(
            f"Also in your reply, NOT executed: {named}. Do not "
            "claim these ran."
        )
    lines.append(
        "Answer using these results: their figures are computed, "
        "and only their figures may be presented as computed. If "
        "a status is not ok, say plainly that the computation did "
        "not run and answer without computed figures. Do not "
        "append another invocation — invocations are not executed "
        "from a follow-up reply."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# bounded validation recovery — the retry blocks (PR-D5)
# ---------------------------------------------------------------------------


def validation_retry_note(capability: str) -> str:
    """The retry invitation appended to a follow-up block whose
    write was refused on validation (PR-D5): the refusal result
    (with its schema, carried by the result block above) goes
    back to the seat, and the seat may re-issue the corrected
    invocation ONCE, in this reply's trailer. The service
    executes at most that one re-issue; anything else in the
    reply is refused as a follow-up invocation, as before."""
    return (
        f"The {capability} write above was refused on validation "
        "— nothing was applied. You have ONE retry: if the schema "
        "above lets you correct the patch, end your reply with "
        f"the corrected [[invoke: {capability} ...]] in trailer "
        "position and it will be executed once. If you cannot "
        "correct it, answer plainly that the correction did not "
        "land — do not claim it did."
    )


def retry_admission_note(capability: str) -> str:
    """The closing instruction on the generation that follows a
    spent retry (PR-D5): the retry was refused too, the matter
    is over, and the seat's reply must admit the failure plainly
    and offer a handoff — the founder's provision's second half.
    The system's part is already done: no third attempt is
    possible, and both refusals stand on the record."""
    return (
        f"That was the one permitted retry of the {capability} "
        "write, and it did not land either. Admit plainly in "
        "your reply that the correction could not be recorded, "
        "say what was attempted, and offer to hand the "
        "correction to the visitor in plain words rather than "
        "trying again. Do not append another invocation or "
        "diagnosis patch — none will be executed."
    )


def patch_retry_block(record: dict[str, Any]) -> str:
    """The extra_instructions block for the diagnosis-patch
    retry generation (PR-D5): a follow-up's ``[[diagnosis-patch:]]``
    trailer was refused on validation, so the refusal — its
    reason and the real per-op schema the record carries — goes
    back to the seat mid-conversation, and the seat re-authors
    once against the same proposal. The retry reply is written
    knowing it may fail again: it admits the first refusal
    plainly, phrases the recording as an attempt, and carries
    the correction's substance in its text either way, so a
    second refusal leaves the visitor with the correction in
    plain words (the handoff) rather than a silent dead end."""
    lines = [
        "Your diagnosis patch was refused on validation — "
        "nothing was applied, and the scaffold stands "
        "uncorrected:",
        record.get("result_summary", ""),
    ]
    schema = record.get("refusal_schema")
    if schema:
        lines.append(str(schema))
    lines.append(
        "You have ONE retry. In this reply: say plainly that "
        "the first patch was refused and why, present your "
        "authored diagnosis, and end with ONE corrected "
        "[[diagnosis-patch: {...}]] trailer — if it lands, this "
        "reply's text is stored as the new version's narrative. "
        "Phrase the recording as an attempt, not an "
        "accomplishment: if this patch is refused too, no "
        "further attempt is possible this turn and the refusal "
        "stands on the record — so give the correction's "
        "substance in your reply text either way, where the "
        "visitor can act on it. Do not append an invoke trailer "
        "— invocations are not executed from this reply."
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# the diagnosis-patch trailer — the seat authors from its follow-up
# ---------------------------------------------------------------------------

#: The diagnosis-patch marker: the invoke marker's sibling for
#: the diagnose follow-up. A reply to a successful
#: ``temporal.diagnose`` execution may end with ONE line ::
#:
#:     [[diagnosis-patch: {"add_requirements": [...], ...}]]
#:
#: carrying a governed diagnosis patch (the patch grammar of
#: ``temporal_diagnosis.edit_diagnosis_proposal``). Same trailer
#: discipline as noting/invoke: parsed server-side at the service
#: seam, stripped always, never visitor-visible, executed only in
#: trailer position and only off this turn's diagnose execution.
DIAGNOSIS_PATCH_MARKER = "[[diagnosis-patch:"

_PATCH_SPAN_RE = re.compile(r"\[\[diagnosis-patch:\s*(.*?)\s*\]\]")


@dataclass
class DiagnosisPatchParseResult:
    """The patch seam's outcome: the visible reply (every
    diagnosis-patch span stripped), the candidate patch (the
    FIRST span's JSON object, when it parsed as one), and whether
    that span sat in trailer position."""

    body: str
    patch: dict[str, Any] | None = None
    raw: str = ""
    error: str | None = None
    in_trailer: bool = False
    status: str = "absent"  # "absent" | "ok" | "malformed"
    diagnostics: list[str] = field(default_factory=list)


def _patch_tail_is_spans(text: str, end: int) -> bool:
    """True when nothing follows offset ``end`` but whitespace
    and further trailer-family spans (invoke or diagnosis-patch,
    complete or truncated) — the trailer test, shared grammar."""
    tail = text[end:]
    while True:
        tail = tail.strip()
        if not tail:
            return True
        match = _SPAN_RE.match(tail) or _PATCH_SPAN_RE.match(tail)
        if match:
            tail = tail[match.end():]
            continue
        if tail.startswith(INVOKE_MARKER) or tail.startswith(
            DIAGNOSIS_PATCH_MARKER
        ):
            newline = tail.find("\n")
            if newline == -1:
                return True
            tail = tail[newline + 1:]
            continue
        return False


def parse_diagnosis_patch(text: str) -> DiagnosisPatchParseResult:
    """Split a generation into (visible reply, diagnosis patch).

    The strip is total, in the noting/invoke shape: every
    ``[[diagnosis-patch:`` span — well-formed, malformed, glued
    to prose, or truncated — is removed from the returned body.
    The candidate patch is the FIRST span: its content must parse
    as a JSON object, else the outcome is ``malformed`` and no
    patch is offered for application. Further spans are stripped
    and diagnosed (a reply carries ONE patch). Never raises on
    text input.
    """
    if not text or DIAGNOSIS_PATCH_MARKER not in text:
        return DiagnosisPatchParseResult(body=text or "", status="absent")
    diagnostics: list[str] = []
    kept_lines: list[str] = []
    candidate: dict[str, Any] | None = None
    candidate_raw = ""
    candidate_error: str | None = None
    candidate_in_trailer = False
    seen_span = False
    line_offset = 0
    for line in text.split("\n"):
        original_len = len(line)
        removed_on_line = False
        removed_before = 0
        while DIAGNOSIS_PATCH_MARKER in line:
            start = line.index(DIAGNOSIS_PATCH_MARKER)
            end = line.find("]]", start)
            if end == -1:
                diagnostics.append("drop: unterminated diagnosis-patch span")
                if not seen_span:
                    seen_span = True
                    candidate_error = "unterminated diagnosis-patch span"
                line = line[:start]
                removed_on_line = True
                break
            span = line[start:end + 2]
            match = _PATCH_SPAN_RE.fullmatch(span)
            if not seen_span:
                seen_span = True
                candidate_in_trailer = _patch_tail_is_spans(
                    text, line_offset + removed_before + end + 2
                )
                if match is None:
                    candidate_error = "malformed diagnosis-patch span"
                else:
                    candidate_raw = match.group(1).strip()
                    try:
                        parsed = json.loads(candidate_raw)
                    except (json.JSONDecodeError, ValueError):
                        candidate_error = "patch is not valid JSON"
                    else:
                        if isinstance(parsed, dict):
                            candidate = parsed
                        else:
                            candidate_error = "patch must be a JSON object"
            else:
                diagnostics.append(
                    "drop: extra diagnosis-patch span (one patch per reply)"
                )
            removed_before += (end + 2) - start
            line = line[:start] + line[end + 2:]
            removed_on_line = True
        if removed_on_line:
            line = line.rstrip()
            if line.strip():
                kept_lines.append(line)
        else:
            kept_lines.append(line)
        line_offset += original_len + 1
    body = "\n".join(kept_lines).rstrip("\n")
    if candidate is not None:
        status = "ok"
    elif candidate_error is not None:
        status = "malformed"
    else:
        status = "absent"
    return DiagnosisPatchParseResult(
        body=body,
        patch=candidate,
        raw=candidate_raw,
        error=candidate_error,
        in_trailer=candidate_in_trailer,
        status=status,
        diagnostics=diagnostics,
    )


def process_diagnosis_patch(
    user_id: str,
    seat_id: str,
    conversation_id: str | None,
    executed: dict[str, Any] | None,
    text: str,
) -> tuple[str, dict[str, Any] | None]:
    """The service seam's diagnosis-patch step: strip any
    diagnosis-patch trailer from ``text`` and, when this turn
    executed ``temporal.diagnose`` successfully and a well-formed
    patch rides in trailer position, apply it as a new
    ``seat_authored`` version of that execution's proposal — the
    stripped body becoming the version's authored narrative,
    verbatim.

    Returns ``(body, record)``: the visible reply and an
    invocation-style record of the patch's outcome (applied,
    refused, or failed), or None when no span was present.
    Strip-always: a span on any other reply (no diagnose this
    turn, a failed diagnose, a first generation) is stripped and
    recorded refused. Never raises.
    """

    def _record(
        status: str,
        summary: str,
        patch: Any,
        raw: str,
        *,
        refusal_kind: str | None = None,
        refusal_schema: str | None = None,
    ) -> dict:
        return invocation_record(
            capability="temporal.diagnose",
            args=patch if isinstance(patch, dict) else None,
            raw_args=raw,
            seat_id=seat_id,
            status=status,
            basis=None,
            duration_ms=0,
            result_summary=summary,
            refusal_kind=refusal_kind,
            refusal_schema=refusal_schema,
        )

    try:
        parsed = parse_diagnosis_patch(text)
    except Exception:
        logger.exception("diagnosis patch: parse failed; hygiene strip")
        kept = []
        for line in str(text or "").split("\n"):
            idx = line.find(DIAGNOSIS_PATCH_MARKER)
            if idx != -1:
                line = line[:idx].rstrip()
                if not line:
                    continue
            kept.append(line)
        return "\n".join(kept).rstrip("\n"), _record(
            "refused",
            "refused: diagnosis patch could not be parsed — "
            "stripped, not applied",
            None,
            "",
        )
    if parsed.status == "absent":
        return text, None
    body = parsed.body
    if parsed.patch is None:
        return body, _record(
            "refused",
            f"refused: malformed diagnosis patch ({parsed.error}) — "
            "stripped, not applied; the scaffold stands uncorrected",
            None,
            parsed.raw,
        )
    if (
        executed is None
        or executed.get("capability") != "temporal.diagnose"
        or executed.get("status") != "ok"
    ):
        return body, _record(
            "refused",
            "refused: a diagnosis patch rides only on a successful "
            "temporal.diagnose follow-up — stripped, not applied",
            parsed.patch,
            parsed.raw,
        )
    if not parsed.in_trailer:
        return body, _record(
            "refused",
            "refused: diagnosis patch not in trailer position — "
            "stripped, not applied",
            parsed.patch,
            parsed.raw,
        )
    proposal_id = (executed.get("detail") or {}).get("proposal_id")
    if not proposal_id:
        return body, _record(
            "refused",
            "refused: the diagnose execution named no proposal to "
            "patch — stripped, not applied",
            parsed.patch,
            parsed.raw,
        )
    from local_ai.vision_execution import temporal_diagnosis as TD

    authorship = TD.authorship_record(
        "seat_authored", seat_id=seat_id, conversation_id=conversation_id
    )
    narrative = body.strip() or None
    started = time.perf_counter()
    try:
        new_proposal = TD.edit_diagnosis_proposal(
            user_id,
            str(proposal_id),
            parsed.patch,
            authorship=authorship,
            narrative=narrative,
        )
    except TD.DiagnosisPatchRefused as exc:
        # A validation refusal (PR-D5): the patch was refused
        # whole by the governed grammar — nothing applied — and
        # the record carries the real per-op schema the service's
        # retry generation will hand back to the seat (the
        # attempted ops' shapes, or the full grammar when the
        # patch reached outside it), with the proposal's open
        # question ids.
        question_ids: list[str] = []
        try:
            patched_proposal = TD.get_diagnosis_proposal(
                user_id, str(proposal_id)
            )
            question_ids = _open_question_ids(patched_proposal)
        except Exception:
            question_ids = []
        return body, _record(
            "refused",
            f"diagnosis patch refused — {exc}; the scaffold "
            "stands uncorrected",
            parsed.patch,
            parsed.raw,
            refusal_kind="validation",
            refusal_schema=TD.patch_refusal_schema(
                parsed.patch, question_ids
            ),
        )
    except (
        TD.DiagnosisConflict,
        TD.DiagnosisNotFound,
    ) as exc:
        return body, _record(
            "refused",
            f"diagnosis patch refused — {exc}; the scaffold "
            "stands uncorrected",
            parsed.patch,
            parsed.raw,
        )
    except Exception:
        logger.exception("diagnosis patch: application failed")
        return body, _record(
            "failed",
            "diagnosis patch failed to apply; the scaffold "
            "stands uncorrected",
            parsed.patch,
            parsed.raw,
        )
    record = invocation_record(
        capability="temporal.diagnose",
        args=parsed.patch,
        raw_args=parsed.raw,
        seat_id=seat_id,
        status="ok",
        basis=None,
        duration_ms=int((time.perf_counter() - started) * 1000),
        result_summary=(
            f"Diagnosis patch applied: v{new_proposal['version']} "
            f"authored by {seat_id} supersedes the scaffold; the "
            "reply text is stored as its narrative."
        ),
    )
    return body, record


__all__ = [
    "CAPABILITIES",
    "CAPABILITY_ADVERTISEMENT",
    "DIAGNOSIS_ACCUMULATION_ENV",
    "DIAGNOSIS_PATCH_MARKER",
    "DIAGNOSIS_WRITE_ADVERTISEMENT",
    "INVOKE_MARKER",
    "GROUP_COUNT_REASON",
    "GROUP_WRITE_REASON",
    "MAX_INVOCATIONS_PER_REPLY",
    "MAX_PRESERVED_ARGS_CHARS",
    "MAX_WRITES_PER_GROUP",
    "VISITOR_WORDS_ARG",
    "TURN_START_BASIS_NOTE",
    "WRITE_CAPABILITIES",
    "CapabilityParseResult",
    "DiagnosisPatchParseResult",
    "GroupMember",
    "Invocation",
    "annotate_turn_start_basis",
    "diagnosis_accumulation_enabled",
    "execute_capability",
    "group_result_block",
    "invocation_record",
    "parse_capability_invocations",
    "parse_diagnosis_patch",
    "patch_retry_block",
    "plan_invocation_group",
    "process_diagnosis_patch",
    "refusal_record",
    "result_block",
    "result_record",
    "retry_admission_note",
    "validation_retry_note",
]
