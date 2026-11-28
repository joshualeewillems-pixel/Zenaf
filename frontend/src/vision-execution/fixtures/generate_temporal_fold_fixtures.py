#!/usr/bin/env python3
"""Generate the temporal fold equivalence fixtures (Remediation S2).

Each fixture is one decision stream plus the SERVER fold's output over
it, produced by the production read path itself: rows are inserted
into a fresh in-memory VE database (direct SQL, so ``created_at`` —
including deliberate ties — is exactly what the stream declares), read
back through ``temporal_standing._decision_rows_for_fold`` (which
stamps each row with its rowid as ``seq``), and folded with
``temporal_standing.fold_temporal_standing``.

The streams exist to pin the drift vectors the verification found in
the old dual-fold architecture (report §5): spans of every standing
and role, supersede/withdraw replay, allocation records the client's
project-filtered fetch never saw, multiple rows sharing one
``created_at`` (replay order must follow rowid/seq, never the
timestamp), and a stream longer than the client's 500-decision cap.

Regenerate (from anywhere) with:

    python3 frontend/src/vision-execution/fixtures/generate_temporal_fold_fixtures.py

Consumers:
  - tests/test_temporal_fold_fixtures.py replays every stream through
    the Python fold and asserts the committed ``expected`` JSON.
  - frontend/src/vision-execution/temporalStandingAdapter.test.ts
    feeds each ``expected`` payload through the client adapter and
    asserts the consumer-visible standing matches it exactly.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO_ROOT))

from local_ai.vision_execution import storage as S  # noqa: E402
from local_ai.vision_execution import temporal_standing as T  # noqa: E402

FIXTURES_DIR = Path(__file__).resolve().parent
USER = "fixture-owner"

ASSUMPTIONS = [
    {"id": "alloc-holds", "type": "allocation", "statement": "The recorded allocation holds."},
    {"id": "no-new-work", "type": "commitment", "statement": "No new commitments land."},
]
ASSUMPTION_SET_ID = T.assumption_set_id([a["id"] for a in ASSUMPTIONS])


def span(snap_over: dict | None = None, **snap: object) -> dict:
    base: dict = {
        "start": "2026-10-20",
        "end": "2026-12-01",
        "origin": "evidence-recovered",
        "standing": "evidence-recovered envelope",
        "role": "window",
        "effort": {"kind": "exact", "hours": 12},
        "basis": ["recorded task due dates"],
        "method": "evidence recovery",
    }
    base.update(snap)
    if snap_over:
        base.update(snap_over)
    return base


def row(rid: str, entity_type: str, entity_id: str, dtype: str, snap, created: str) -> dict:
    return {
        "id": rid,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "decision_type": dtype,
        "final_values_snapshot": snap,
        "created_at": created,
    }


def ts(minute: int) -> str:
    return f"2026-11-28T00:{minute:02d}:00"


STREAMS: dict[str, tuple[str, list[dict]]] = {
    "empty": ("No decisions at all: the fold is the zero fold.", []),
    "spans-standings-roles": (
        "Spans of every standing and role, point-role normalization, an "
        "open-ended hold, a valid conditional forecast, and two records "
        "the fold must drop (unknown standing; forged assumption-set id).",
        [
            row("s-env", "project", "p1", T.SPAN_RECORDED, span(), ts(1)),
            row(
                "s-fcst", "project", "p1", T.SPAN_RECORDED,
                span(
                    start="2026-11-05", end="2026-12-10", origin="derived",
                    standing="derived forecast",
                    effort={"kind": "interval", "low_hours": 20, "high_hours": 30},
                    conditionality={
                        "kind": "conditional",
                        "assumption_set_id": ASSUMPTION_SET_ID,
                        "assumptions": ASSUMPTIONS,
                    },
                ),
                ts(2),
            ),
            # Deadline with only an end: the point normalizes to it.
            row(
                "s-deadline", "project", "p1", T.SPAN_RECORDED,
                span(start=None, end="2026-12-03", origin="visitor-recorded",
                     standing="visitor target", role="deadline",
                     effort={"kind": "lower-bound", "hours": 4}),
                ts(3),
            ),
            # Milestone with only a start.
            row(
                "s-milestone", "project", "p1", T.SPAN_RECORDED,
                span(start="2026-11-15", end=None, origin="visitor-recorded",
                     standing="established commitment", role="milestone",
                     effort={"kind": "upper-bound", "hours": 2}),
                ts(4),
            ),
            # Open-ended hold.
            row(
                "s-hold", "project", "p1", T.SPAN_RECORDED,
                span(start="2026-11-20", end=None, origin="visitor-recorded",
                     standing="historical observation", role="hold",
                     effort={"kind": "unknown"}),
                ts(5),
            ),
            row(
                "s-prov", "project", "p2", T.SPAN_RECORDED,
                span(start="2026-12-10", end="2027-02-07", origin="proposed",
                     standing="provisional", effort={"kind": "unknown"}),
                ts(6),
            ),
            # Malformed: unknown standing — dropped.
            row("s-bad", "project", "p1", T.SPAN_RECORDED, span(standing="whenever"), ts(7)),
            # Forged conditional: the set id does not recompute — dropped.
            row(
                "s-forged", "project", "p1", T.SPAN_RECORDED,
                span(conditionality={
                    "kind": "conditional",
                    "assumption_set_id": "0" * 64,
                    "assumptions": ASSUMPTIONS,
                }),
                ts(8),
            ),
        ],
    ),
    "supersede-withdraw": (
        "Supersede replaces, withdrawal removes, withdrawing an unknown "
        "id is a no-op, and a non-temporal decision still advances fold_seq.",
        [
            row("s-a", "project", "p1", T.SPAN_RECORDED, span(end="2026-12-10"), ts(1)),
            row("x-note", "project", "p1", "priority_change", {"priority": "high"}, ts(2)),
            row("s-b", "project", "p1", T.SPAN_RECORDED,
                span(end="2026-12-17", supersedes="s-a"), ts(3)),
            row("w-b", "project", "p1", T.SPAN_WITHDRAWN, {"span_id": "s-b"}, ts(4)),
            row("w-ghost", "project", "p1", T.SPAN_WITHDRAWN, {"span_id": "nope"}, ts(5)),
            row("s-c", "project", "p2", T.SPAN_RECORDED, span(), ts(6)),
        ],
    ),
    "allocations": (
        "The person-week allocation series: Monday normalization of a "
        "mid-week date, summation within a week, a withdrawal, a second "
        "person, and malformed records dropped (negative hours, bad date).",
        [
            # Wednesday 2026-12-02 belongs to the week of Monday 2026-11-30.
            row("a-1", "person", "per-1", T.ALLOCATION_RECORDED,
                {"week_start": "2026-12-02", "hours": 2.5, "project_id": "p1"}, ts(1)),
            row("a-2", "person", "per-1", T.ALLOCATION_RECORDED,
                {"week_start": "2026-11-30", "hours": 5, "project_id": "p1"}, ts(2)),
            row("a-3", "person", "per-1", T.ALLOCATION_RECORDED,
                {"week_start": "2026-12-07", "hours": 8}, ts(3)),
            row("w-a1", "person", "per-1", T.ALLOCATION_WITHDRAWN,
                {"allocation_id": "a-1"}, ts(4)),
            row("a-4", "person", "per-2", T.ALLOCATION_RECORDED,
                {"week_start": "2026-11-30", "hours": 3.25, "project_id": "p2"}, ts(5)),
            row("a-bad-neg", "person", "per-1", T.ALLOCATION_RECORDED,
                {"week_start": "2026-11-30", "hours": -1}, ts(6)),
            row("a-bad-date", "person", "per-1", T.ALLOCATION_RECORDED,
                {"week_start": "not-a-date", "hours": 1}, ts(7)),
            row("w-ghost", "person", "per-1", T.ALLOCATION_WITHDRAWN,
                {"allocation_id": "nope"}, ts(8)),
        ],
    ),
    "tie-order": (
        "Every row shares ONE created_at. Replay must follow recorded "
        "order (seq/rowid): span recorded, superseded, the superseder "
        "withdrawn, a fresh span recorded; an allocation recorded, "
        "withdrawn, and recorded again. Any created_at-ordered replay "
        "that disturbs this sequence resurrects dead records.",
        [
            row("t-1", "project", "p1", T.SPAN_RECORDED, span(end="2026-12-10"), "2026-11-28T00:00:00"),
            row("t-2", "project", "p1", T.SPAN_RECORDED,
                span(end="2026-12-17", supersedes="t-1"), "2026-11-28T00:00:00"),
            row("t-3", "project", "p1", T.SPAN_WITHDRAWN, {"span_id": "t-2"}, "2026-11-28T00:00:00"),
            row("t-4", "project", "p1", T.SPAN_RECORDED, span(end="2026-12-20"), "2026-11-28T00:00:00"),
            row("t-5", "person", "per-1", T.ALLOCATION_RECORDED,
                {"week_start": "2026-11-30", "hours": 6}, "2026-11-28T00:00:00"),
            row("t-6", "person", "per-1", T.ALLOCATION_WITHDRAWN,
                {"allocation_id": "t-5"}, "2026-11-28T00:00:00"),
            row("t-7", "person", "per-1", T.ALLOCATION_RECORDED,
                {"week_start": "2026-11-30", "hours": 1.5}, "2026-11-28T00:00:00"),
        ],
    ),
}


def _over_500_stream() -> list[dict]:
    rows: list[dict] = [
        # The earliest record is a live span: the client's 500-cap would
        # have dropped exactly this one from the board.
        row("early-span", "project", "p1", T.SPAN_RECORDED, span(), "2026-01-01T00:00:00"),
    ]
    for i in range(510):
        rows.append(
            row(f"filler-{i:03d}", "project", "p1", "priority_change",
                {"priority": "high"}, "2026-01-02T00:00:00")
        )
    rows.append(
        row("mid-span", "project", "p1", T.SPAN_RECORDED,
            span(start="2026-11-05", end="2026-12-10", standing="derived forecast",
                 origin="derived"),
            "2026-01-03T00:00:00")
    )
    rows.append(
        row("mid-alloc", "person", "per-1", T.ALLOCATION_RECORDED,
            {"week_start": "2026-11-30", "hours": 4, "project_id": "p1"},
            "2026-01-03T01:00:00")
    )
    rows.append(
        row("mid-span-withdrawn", "project", "p1", T.SPAN_WITHDRAWN,
            {"span_id": "mid-span"}, "2026-01-03T02:00:00")
    )
    rows.append(
        row("late-span", "project", "p2", T.SPAN_RECORDED,
            span(start="2026-12-10", end="2027-02-07", standing="provisional",
                 origin="proposed", effort={"kind": "unknown"}),
            "2026-01-04T00:00:00")
    )
    return rows


STREAMS["over-500"] = (
    "520 decisions: a live span recorded FIRST (the old client's "
    "newest-500 fetch silently dropped it), 510 non-temporal fillers, "
    "then a span recorded and withdrawn and one allocation.",
    _over_500_stream(),
)


def build_fixture(name: str, description: str, declared_rows: list[dict]) -> dict:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    original = S.get_connection
    S.get_connection = lambda: conn  # the fold's read path, pointed here
    try:
        for r in declared_rows:
            conn.execute(
                "INSERT INTO decisions (id, user_id, entity_type, entity_id,"
                " decision_type, ai_proposal_snapshot, final_values_snapshot,"
                " created_at) VALUES (?, ?, ?, ?, ?, NULL, ?, ?)",
                (
                    r["id"], USER, r["entity_type"], r["entity_id"],
                    r["decision_type"],
                    json.dumps(r["final_values_snapshot"]),
                    r["created_at"],
                ),
            )
        conn.commit()
        folded_rows = T._decision_rows_for_fold(USER)
        expected = T.fold_temporal_standing(folded_rows)
    finally:
        S.get_connection = original
        conn.close()
    stream_rows = [
        {
            "seq": r["seq"],
            "id": r["id"],
            "entity_type": r["entity_type"],
            "entity_id": r["entity_id"],
            "decision_type": r["decision_type"],
            "final_values_snapshot": r["final_values_snapshot"],
            "created_at": r["created_at"],
        }
        for r in folded_rows
    ]
    return {
        "name": name,
        "description": description,
        "generated_by": "frontend/src/vision-execution/fixtures/generate_temporal_fold_fixtures.py",
        "rows": stream_rows,
        "expected": expected,
    }


def main() -> int:
    for name, (description, declared) in STREAMS.items():
        fixture = build_fixture(name, description, declared)
        out = FIXTURES_DIR / f"fold-stream-{name}.json"
        out.write_text(json.dumps(fixture, indent=2) + "\n")
        print(f"{out.name}: {len(fixture['rows'])} rows, fold_seq={fixture['expected']['fold_seq']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
