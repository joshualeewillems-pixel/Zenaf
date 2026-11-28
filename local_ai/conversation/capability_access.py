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

The grammar: a reply may end with ONE invocation line ::

    [[invoke: temporal.hypothetical {"project_id": "<id>", "deltas": {...}}]]

parsed at the ConversationService seam immediately after the noting
trailer is stripped, stripped from the reply before delivery in all
cases, and executed at most once per turn. The result returns to
the seat through a follow-up generation (the service's work); this
module owns the grammar, the registry, and the execution.

The registry is code-declared and READ-ONLY in S3 — the two
temporal capabilities read the deterministic temporal machinery
and persist nothing:

* ``temporal.standing`` — the undertaking's recorded standing:
  the latest diagnosis proposal's stored arrangement summary when
  one exists, else the fold's spans for the project.
* ``temporal.hypothetical`` — a what-if recomputation through
  ``context_preparation.temporal_recompute`` (effort / capacity /
  dependency / priority deltas and toggles); reserves nothing,
  changes nothing.

Shared faculties (founder's ruling §1): the registry is not
seat-gated. Every seat may invoke; jurisdiction shapes a seat's
attention and judgment, not its basic faculties. The invoking seat
is attributed on every record.

Persistence discipline (ruling §2): read-only does not mean
persistence-free, and no new archive is created. An execution's
record rides the assistant message's own context_json in the
existing conversation store (ordinary conversational retention +
operational telemetry), built by :func:`invocation_record` —
capability, a HASH of the args (never the raw args), the seat, the
status, the basis stamps, the duration, and a bounded result
summary. Temporary computation itself persists nothing: neither
capability writes a decision, a proposal, or a canonical record.

This module never raises on text input (the parser) and isolates
every execution failure into a ``failed`` result (the executor):
a broken invocation degrades to a stripped block and a recorded
refusal — never a broken turn, never visitor-visible markup.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger(__name__)

#: The invoke marker — the noting marker's sibling. A span runs
#: from the marker to the first ``]]`` on the same line (the noting
#: grammar's bound; args therefore cannot contain a literal ``]]``).
INVOKE_MARKER = "[[invoke:"

#: Bounds — part of the grammar, like the noting caps.
MAX_SUMMARY_CHARS = 700
MAX_INVOCATIONS_PER_TURN = 1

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
    "- Temporal capability access: when a computed figure would "
    "genuinely inform your answer, you may invoke ONE computation "
    "by ending your reply with a line of the form "
    '[[invoke: temporal.standing {"project_id": "<id>"}]] '
    "(the undertaking's recorded standing) or "
    '[[invoke: temporal.hypothetical {"project_id": "<id>", '
    '"deltas": {"capacity_hours_per_week": 20}}]] '
    "(a what-if recomputation — it reserves and changes nothing). "
    "The result returns to you, stamped with its fold and kernel, "
    "before your answer is delivered. Never present a figure as "
    "computed unless a result came back this turn."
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


def _temporal_standing(user_id: str, project_id: str) -> tuple[str, str, dict, dict | None]:
    """The undertaking's recorded standing: the latest diagnosis
    proposal's stored arrangement summary when one exists, else
    the fold's spans for the project. Reads only."""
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
        detail: dict[str, Any] = {
            "source": "diagnosis_proposal",
            "proposal_state": proposal.get("state"),
            "proposal_version": proposal.get("version"),
            "sustainable_status": target.get("sustainable_status"),
            "feasibility_class": target.get("feasibility_class"),
            "elapsed_weeks": earliest.get("elapsed_weeks"),
            "finish_boundary": earliest.get("finish_boundary"),
            "unresolved_task_ids": len(earliest.get("unresolved_task_ids") or []),
        }
        parts = [
            "Recorded standing for this undertaking: diagnosis "
            f"v{_num(detail['proposal_version'])} ({detail['proposal_state']})"
        ]
        if detail["elapsed_weeks"] is not None:
            parts.append(
                "arrangement earliest found finish in "
                f"{_num(detail['elapsed_weeks'])} weeks"
            )
        else:
            parts.append("no bounded arrangement finish is recorded")
        if detail["sustainable_status"]:
            verdict = f"sustainable verdict: {detail['sustainable_status']}"
            if detail["feasibility_class"]:
                verdict += f" ({detail['feasibility_class']})"
            parts.append(verdict)
        if detail["unresolved_task_ids"]:
            parts.append(
                f"{detail['unresolved_task_ids']} tasks unresolved "
                "(unknown effort or gated)"
            )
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
        f"standing at fold {_num(fold_seq)}: {len(spans)} span(s) — {roles}."
    )
    return "ok", summary, detail, {"fold_seq": fold_seq, "kernel_version": None}


def _temporal_hypothetical(
    user_id: str, project_id: str, args: dict[str, Any]
) -> tuple[str, str, dict, dict | None]:
    """A what-if recomputation over the undertaking's latest
    diagnosis (context_preparation.temporal_recompute). Persists
    nothing; a missing diagnosis is a failed computation the seat
    can report honestly, not an exception."""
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
    result = CP.temporal_recompute(
        user_id, project_id, deltas=deltas, toggles=toggles
    )
    if result is None:
        return (
            "failed",
            "The hypothetical was not computed: no diagnosis is "
            "recorded for this undertaking (or the computation "
            "failed). No figure was produced this turn.",
            {"source": "temporal_recompute"},
            None,
        )
    target = result.get("target") or {}
    earliest = target.get("earliest_found") or {}
    applied = result.get("deltas_applied") or {}
    applied_names = sorted(k for k, v in applied.items() if v)
    displacement = result.get("displacement") or {}
    moved = displacement.get("projects") or displacement.get("per_project") or {}
    detail = {
        "source": "temporal_recompute",
        "elapsed_weeks": earliest.get("elapsed_weeks"),
        "finish_boundary": earliest.get("finish_boundary"),
        "unresolved_task_ids": len(earliest.get("unresolved_task_ids") or []),
        "sustainable_status": result.get("sustainable_status")
        or target.get("sustainable_status"),
        "feasibility_class": target.get("feasibility_class"),
        "deltas_applied": applied_names,
        "displaced_projects": len(moved) if isinstance(moved, dict) else 0,
    }
    parts = ["Hypothetical recomputation (nothing persisted, nothing reserved)"]
    if detail["elapsed_weeks"] is not None:
        parts.append(
            "earliest found finish in "
            f"{_num(detail['elapsed_weeks'])} weeks under the stated settings"
        )
    else:
        parts.append(
            "finish unknown — "
            f"{detail['unresolved_task_ids']} tasks unresolved "
            "(unknown effort or gated)"
        )
    if detail["sustainable_status"]:
        verdict = f"sustainable verdict: {detail['sustainable_status']}"
        if detail["feasibility_class"]:
            verdict += f" ({detail['feasibility_class']})"
        parts.append(verdict)
    if applied_names:
        parts.append("deltas applied: " + ", ".join(applied_names))
    if detail["displaced_projects"]:
        parts.append(
            f"displacement: {detail['displaced_projects']} other project(s) move"
        )
    basis_out = {
        "fold_seq": result.get("fold_seq"),
        "kernel_version": result.get("kernel_version"),
    }
    parts.append(
        f"stamped fold {_num(basis_out['fold_seq'])}, "
        f"kernel {basis_out['kernel_version']}"
    )
    return "ok", "; ".join(parts) + ".", detail, basis_out


#: The code-declared registry (no table, no store): name ->
#: (handler, one-line description for diagnostics). Handlers take
#: (user_id, project_id, args) and return
#: (status, summary_text, detail, basis).
_HANDLERS: dict[str, Callable[..., tuple[str, str, dict, dict | None]]] = {
    "temporal.standing": lambda user_id, project_id, args: _temporal_standing(
        user_id, project_id
    ),
    "temporal.hypothetical": _temporal_hypothetical,
}

#: The capability names, for the seam's known-capability check.
CAPABILITIES = frozenset(_HANDLERS)


def execute_capability(
    user_id: str, seat_id: str, capability: str, args: dict[str, Any] | None
) -> dict[str, Any]:
    """Execute one read-only capability, failure-isolated.

    Returns ``{capability, status, summary_text, detail, basis,
    duration_ms}`` with status ``ok`` | ``refused`` | ``failed``.
    Unknown capabilities and malformed args are refusals; handler
    exceptions are failures with a plain reason. Never raises,
    never writes.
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
    project_id = args.get("project_id")
    if not isinstance(project_id, str) or not project_id.strip():
        return _result(
            "refused",
            f"{capability}: a project_id is required — nothing was computed.",
            {},
            None,
        )
    try:
        status, summary, detail, basis = handler(
            user_id, project_id.strip(), args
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
    return _result(status, summary, detail, basis)


# ---------------------------------------------------------------------------
# the record — conversational retention + telemetry, no new archive
# ---------------------------------------------------------------------------


def args_hash(args: dict[str, Any] | None, raw_args: str = "") -> str:
    """The record's args fingerprint: sha256 of the canonical args
    JSON (or of the raw args text when the args never parsed). The
    raw args themselves are never stored."""
    if isinstance(args, dict):
        canonical = json.dumps(args, sort_keys=True, default=str)
    else:
        canonical = raw_args or ""
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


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
) -> dict[str, Any]:
    """One invocation record, riding the assistant message's
    context_json (the generation manifest's carriage): an id, the
    capability, the args HASH, the invoking seat, the status, the
    basis stamps, the duration, and a bounded result summary."""
    return {
        "id": uuid.uuid4().hex,
        "capability": capability,
        "args_hash": args_hash(args, raw_args),
        "seat_id": seat_id,
        "status": status,
        "basis": basis,
        "duration_ms": int(duration_ms),
        "result_summary": _bound(result_summary),
    }


def refusal_record(
    invocation: Invocation, seat_id: str, reason: str
) -> dict[str, Any]:
    """A record for an invocation that never executed: malformed,
    unknown, out of trailer position, or over the per-turn limit."""
    return invocation_record(
        capability=invocation.capability,
        args=invocation.args,
        raw_args=invocation.raw_args,
        seat_id=seat_id,
        status="refused",
        basis=None,
        duration_ms=0,
        result_summary=reason,
    )


def result_record(
    result: dict[str, Any], invocation: Invocation, seat_id: str
) -> dict[str, Any]:
    """A record for an executed invocation, from its result."""
    return invocation_record(
        capability=result["capability"],
        args=invocation.args,
        raw_args=invocation.raw_args,
        seat_id=seat_id,
        status=result["status"],
        basis=result.get("basis"),
        duration_ms=result.get("duration_ms", 0),
        result_summary=result.get("summary_text", ""),
    )


def result_block(result: dict[str, Any]) -> str:
    """The extra_instructions block carrying an executed result
    into the seat's follow-up generation: the result, its stamps,
    and the honesty discipline for speaking from it."""
    lines = [
        "Computed capability result — you invoked "
        f"{result['capability']} this turn, and the deterministic "
        "machinery answered before your reply is delivered:",
        f"Status: {result['status']}",
        result["summary_text"],
    ]
    basis = result.get("basis") or {}
    if basis.get("fold_seq") is not None or basis.get("kernel_version"):
        lines.append(
            f"Basis: fold {basis.get('fold_seq')}, "
            f"kernel {basis.get('kernel_version')}."
        )
    lines.append(
        "Answer using this result: its figures are computed, and "
        "only its figures may be presented as computed. If the "
        "status is not ok, say plainly that the computation did "
        "not run and answer without computed figures. Do not "
        "append another invocation — one computation per turn."
    )
    return "\n".join(lines)


__all__ = [
    "CAPABILITIES",
    "CAPABILITY_ADVERTISEMENT",
    "INVOKE_MARKER",
    "MAX_INVOCATIONS_PER_TURN",
    "CapabilityParseResult",
    "Invocation",
    "execute_capability",
    "invocation_record",
    "parse_capability_invocations",
    "refusal_record",
    "result_block",
    "result_record",
]
