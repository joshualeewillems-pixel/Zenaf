"""Store-side erasure / takeout primitives for Agent Intake (DEC-4).

Founder ruling DEC-4 (2026-12-07): field-grain disposition for the
agent-intake footprint. Authorship, origin, custody, independent
ownership and retention authority are distinct questions. An external
agent's authorship of conversational responses does NOT by itself
establish an independent legitimate holding Zenaf must preserve:
material imported as part of the visitor's private conversational
record — including external AI responses — may be erased with that
holding where no independent retention basis exists. The A3/A4/P2
hold doctrine of the 2026-11-15 Joint Erasure verdict applies only to
joint provenance artifacts in the provenance registry; it is NOT
extended by analogy to imported conversational records.

This module is store-side only. Scope S generation binding lives in
``local_ai/identity/erasure.py`` (a later integration phase binds
these primitives into a new generation); nothing here is wired into
that flow yet.

Footprint, as found in code (2026-12-07):

- ``agents.db`` (``store.AgentStore``): ``connected_agents`` +
  ``review_claims``. Mined payloads persist ONLY here
  (``connected_agents.mined_payload``) and in render jobs
  (``render_jobs.result_mined``) — ``insight_miner.py`` /
  ``project_miner.py`` write no files of their own.
- Out-of-volume stores/sidecars under ``~/.zenaf/`` — see
  ``OUT_OF_VOLUME_MANIFEST``.

Independent-third-party-holding finding: NONE exists in this
footprint. ``connected_agents`` has no credential, registration, or
third-party account record: every column is the visitor's imported,
redacted-at-capture material (``pipeline.py`` redacts at capture;
``schema.py``: "Raw user content never enters the store"), keyed by
the visitor's ``user_id``. Render jobs are the visitor's own jobs.
The corrections sidecar is legacy (``signals.py``: "the sidecar is
dead"; its only remaining reader is the one-time import in
``presence_ingest/migrate.py``) and its rows carry NO ``user_id`` —
attribution is possible only through ``agent_id`` (see the
unattributed-line disposition below).
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Paths — every primitive takes explicit path/root parameters; the
# defaults resolve exactly as the existing code resolves them today.
# ---------------------------------------------------------------------------


def default_zenaf_root() -> Path:
    return Path.home() / ".zenaf"


def default_agents_db_path() -> Path:
    from .store import DEFAULT_DB_PATH

    return DEFAULT_DB_PATH


def _resolve(
    *,
    agents_db_path: Path | str | None = None,
    zenaf_root: Path | str | None = None,
    render_jobs_db_path: Path | str | None = None,
    corrections_log_path: Path | str | None = None,
    usage_log_path: Path | str | None = None,
) -> dict[str, Path]:
    root = Path(zenaf_root) if zenaf_root else default_zenaf_root()
    return {
        "agents_db": Path(agents_db_path) if agents_db_path else default_agents_db_path(),
        "render_jobs_db": Path(render_jobs_db_path)
        if render_jobs_db_path
        else root / "agent_intake_render_jobs.db",
        "corrections_log": Path(corrections_log_path)
        if corrections_log_path
        else root / "agent_intake_corrections.jsonl",
        "usage_log": Path(usage_log_path)
        if usage_log_path
        else root / "agent_intake_usage.jsonl",
    }


# ---------------------------------------------------------------------------
# Out-of-volume manifest — the integration phase binds this constant
# into the erasure generation manifest; it is its source.
# ---------------------------------------------------------------------------

#: Every agent-intake store/sidecar that lives OUTSIDE the repo data
#: volume, under ``~/.zenaf/``, with its disposition class.
OUT_OF_VOLUME_MANIFEST: tuple[dict[str, Any], ...] = (
    {
        "name": "agent_intake_render_jobs_db",
        "file": "agent_intake_render_jobs.db",
        "location": "~/.zenaf",
        "kind": "sqlite_store",
        "tables": ("render_jobs",),
        "disposition_class": "erase_visitor_rows__detach_cross_owner_references",
        "notes": (
            "RenderJobStore default (render_jobs.py _db_path). Holds "
            "rendered transcripts of the visitor's conversations with "
            "external agents (visitor + third-party words interleaved) "
            "and mined payloads (result_mined)."
        ),
    },
    {
        "name": "agent_intake_corrections_log",
        "file": "agent_intake_corrections.jsonl",
        "location": "~/.zenaf",
        "kind": "jsonl_sidecar",
        "tables": (),
        "disposition_class": "erase_attributed_lines__retain_unattributed_lines",
        "notes": (
            "pipeline.DEFAULT_CORRECTIONS_LOG. Legacy: signals.py "
            "records the sidecar as dead (canonical writers go to the "
            "presence store); the only remaining reader is the "
            "one-time import in presence_ingest/migrate.py. Rows "
            "carry agent_id but NO user_id, so lines are attributed "
            "to a visitor only through a known agent_id."
        ),
    },
    {
        "name": "agent_intake_usage_log",
        "file": "agent_intake_usage.jsonl",
        "location": "~/.zenaf",
        "kind": "jsonl_sidecar",
        "tables": (),
        "disposition_class": "erase_visitor_lines",
        "notes": (
            "llm_keys._USAGE_LOG. Metering lines carry user_id, "
            "provider, key_source, operation, ts — no content."
        ),
    },
)

#: The full intake footprint, in-volume store first.
INTAKE_STORE_MANIFEST: tuple[dict[str, Any], ...] = (
    {
        "name": "agent_intake_agents_db",
        "file": "agents.db",
        "location": "data/agent_intake (repo volume)",
        "kind": "sqlite_store",
        "tables": ("connected_agents", "review_claims"),
        "disposition_class": "erase_visitor_rows__detach_cross_owner_references",
        "notes": (
            "AgentStore default (store.DEFAULT_DB_PATH). "
            "connected_agents.mined_payload is the miners' only "
            "persistence alongside render_jobs.result_mined."
        ),
    },
) + OUT_OF_VOLUME_MANIFEST


# ---------------------------------------------------------------------------
# Five-distinction bases (DEC-4: authorship / origin / custody /
# independent ownership / retention authority), recorded per entry.
# ---------------------------------------------------------------------------

_BASIS_IMPORTED_RECORD = {
    "authorship": (
        "mixed: external-agent-authored responses and visitor-pasted "
        "material, redacted at capture"
    ),
    "origin": "imported by the visitor as their private conversational record",
    "custody": "Zenaf holds it solely as the visitor's intake record",
    "independent_ownership": (
        "none recorded: no credential, registration, or third-party "
        "account record exists in this footprint"
    ),
    "retention_authority": "the visitor alone",
}

_BASIS_VISITOR_FIELDS = {
    "authorship": "the visitor (their own words / verdict)",
    "origin": "given by the visitor in review of the imported record",
    "custody": "Zenaf holds it as part of the visitor's intake record",
    "independent_ownership": "none: separable visitor material",
    "retention_authority": "the visitor alone",
}

_BASIS_CLAIM_CORE = {
    "authorship": (
        "system/external derivation from the imported transcript "
        "(evidence quotes the imported conversation verbatim)"
    ),
    "origin": "derived from the visitor's imported conversational record",
    "custody": "Zenaf holds it as part of the visitor's intake record",
    "independent_ownership": "none recorded",
    "retention_authority": "the visitor alone",
}

_BASIS_OTHER_USER = {
    "authorship": "another user / their imported agents",
    "origin": "another user's private record",
    "custody": "Zenaf holds it for that other user",
    "independent_ownership": "yes: the other user's own holding",
    "retention_authority": "that other user — not the requesting visitor",
}

_BASIS_UNATTRIBUTED = {
    "authorship": "not recorded in the row",
    "origin": "not recorded in the row",
    "custody": "Zenaf holds the line, unattributed",
    "independent_ownership": "cannot be determined from the existing record",
    "retention_authority": (
        "cannot be determined from the existing record: the row "
        "carries no user_id and no known agent_id, so the DEC-4 "
        "distinctions cannot be applied to it"
    ),
}


# ---------------------------------------------------------------------------
# Snapshots (pure reads; missing files/tables read as empty)
# ---------------------------------------------------------------------------


def _read_sqlite(path: Path, table: str) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    try:
        tables = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if table not in tables:
            return []
        return [dict(r) for r in conn.execute(f"SELECT * FROM {table}").fetchall()]
    finally:
        conn.close()


def _read_jsonl(path: Path) -> list[tuple[str, dict[str, Any] | None]]:
    """(raw_line_without_newline, parsed-or-None) per non-empty line."""
    if not path.exists():
        return []
    out: list[tuple[str, dict[str, Any] | None]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = None
        out.append((raw, parsed if isinstance(parsed, dict) else None))
    return out


def _snapshot(paths: dict[str, Path]) -> dict[str, Any]:
    return {
        "agents": _read_sqlite(paths["agents_db"], "connected_agents"),
        "claims": _read_sqlite(paths["agents_db"], "review_claims"),
        "render_jobs": _read_sqlite(paths["render_jobs_db"], "render_jobs"),
        "corrections": _read_jsonl(paths["corrections_log"]),
        "usage": _read_jsonl(paths["usage_log"]),
    }


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------


def classify_for_erasure(user_id: str, **path_kwargs: Any) -> dict[str, Any]:
    """Classify every intake record touching ``user_id`` at field
    grain under DEC-4. Pure read; entries carry the disposition and
    the five-distinction basis it rests on."""
    paths = _resolve(**path_kwargs)
    snap = _snapshot(paths)

    visitor_agents = {
        a["agent_id"] for a in snap["agents"] if (a.get("user_id") or "") == user_id
    }
    other_agents = {
        a["agent_id"] for a in snap["agents"] if (a.get("user_id") or "") != user_id
    }

    entries: list[dict[str, Any]] = []

    def _entry(rid, kind, store, disposition, basis, fields=None):
        e: dict[str, Any] = {
            "id": rid,
            "kind": kind,
            "store": store,
            "disposition": disposition,
            "basis": dict(basis),
        }
        if fields is not None:
            e["fields"] = list(fields)
        entries.append(e)

    # connected_agents: the visitor's imported record erases WITH the
    # holding — external-agent authorship alone is not a hold (DEC-4;
    # the A3/A4/P2 doctrine is not extended by analogy).
    for aid in sorted(visitor_agents):
        _entry(aid, "connected_agent", "agents_db", "erase", _BASIS_IMPORTED_RECORD)

    # review_claims, field grain: the claim core (derived from the
    # imported transcript) and the visitor's separable fields
    # (user_note, read-back response/outcome fields they supplied)
    # are separate entries; both erase with the visitor's holding.
    visitor_claim_ids: set[str] = set()
    for c in snap["claims"]:
        cid = c["claim_id"]
        owner = c.get("user_id") or ""
        if owner == user_id or (not owner and c["agent_id"] in visitor_agents):
            visitor_claim_ids.add(cid)
            _entry(cid, "review_claim", "agents_db", "erase", _BASIS_CLAIM_CORE)
            _entry(
                f"{cid}#visitor_fields",
                "review_claim_visitor_fields",
                "agents_db",
                "erase",
                _BASIS_VISITOR_FIELDS,
                fields=(
                    "user_note",
                    "readback_visitor_response",
                ),
            )
        elif c["agent_id"] in visitor_agents:
            # Another user's claim row standing on the visitor's
            # agent: the row is that user's holding (RETAIN class) —
            # detach it from the erased agent and redact the
            # visitor-derived material quoted in it.
            _entry(cid, "review_claim_reference", "agents_db", "detach",
                   _BASIS_OTHER_USER, fields=("agent_id",))
            _entry(
                f"{cid}#visitor_material",
                "review_claim_visitor_material",
                "agents_db",
                "redact",
                _BASIS_CLAIM_CORE,
                fields=("evidence", "inference"),
            )

    # render_jobs: the visitor's own jobs erase (transcript and mined
    # payload included). Another user's job that references the
    # visitor's agent detaches; the job itself is retained.
    visitor_job_ids: set[str] = set()
    detached_job_ids: set[str] = set()
    for j in snap["render_jobs"]:
        jid = j["id"]
        if (j.get("user_id") or "") == user_id or (
            not (j.get("user_id") or "") and j.get("agent_id") in visitor_agents
        ):
            visitor_job_ids.add(jid)
            _entry(jid, "render_job", "render_jobs_db", "erase",
                   _BASIS_IMPORTED_RECORD)
        elif j.get("agent_id") in visitor_agents or \
                j.get("result_agent_id") in visitor_agents:
            detached_job_ids.add(jid)
            _entry(jid, "render_job_reference", "render_jobs_db", "detach",
                   _BASIS_OTHER_USER,
                   fields=("agent_id", "result_agent_id", "result_mined"))

    # corrections sidecar (legacy, no user_id): attribution only via
    # agent_id. Attributed to the visitor -> erase; attributed to
    # another user -> retain; unattributable -> retain, with the
    # basis naming exactly why the distinctions cannot be applied.
    corrections_erase: list[int] = []
    corrections_retained = 0
    for idx, (_raw, row) in enumerate(snap["corrections"]):
        agent_ref = str(row.get("agent_id", "")) if row else ""
        if agent_ref and agent_ref in visitor_agents:
            corrections_erase.append(idx)
            _entry(f"line:{idx}", "corrections_line", "corrections_log",
                   "erase", _BASIS_IMPORTED_RECORD)
        elif agent_ref and agent_ref in other_agents:
            corrections_retained += 1
            _entry(f"line:{idx}", "corrections_line", "corrections_log",
                   "retain", _BASIS_OTHER_USER)
        else:
            corrections_retained += 1
            _entry(f"line:{idx}", "corrections_line", "corrections_log",
                   "retain", _BASIS_UNATTRIBUTED)

    # usage sidecar: lines carry user_id.
    usage_erase: list[int] = []
    for idx, (_raw, row) in enumerate(snap["usage"]):
        if row and (row.get("user_id") or "") == user_id:
            usage_erase.append(idx)
            _entry(f"line:{idx}", "usage_line", "usage_log", "erase",
                   _BASIS_VISITOR_FIELDS)

    entries.sort(key=lambda e: (e["kind"], e["id"], e["disposition"]))
    counts = {
        "agents": len(visitor_agents),
        "claims": len(visitor_claim_ids),
        "render_jobs": len(visitor_job_ids),
        "render_jobs_detached": len(detached_job_ids),
        "claims_detached": sum(
            1 for e in entries
            if e["kind"] == "review_claim_reference" and e["disposition"] == "detach"
        ),
        "fields_redacted": sum(
            1 for e in entries if e["disposition"] == "redact"
        ),
        "corrections_lines": len(corrections_erase),
        "corrections_lines_retained": corrections_retained,
        "usage_lines": len(usage_erase),
        "retained_entries": sum(
            1 for e in entries if e["disposition"] == "retain"
        ),
    }
    return {
        "entries": entries,
        "counts": counts,
        "erased_agent_ids": sorted(visitor_agents),
        "erased_claim_ids": sorted(visitor_claim_ids),
        "erased_render_job_ids": sorted(visitor_job_ids),
        "detached_render_job_ids": sorted(detached_job_ids),
        "corrections_erase_lines": corrections_erase,
        "usage_erase_lines": usage_erase,
    }


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------


def _rewrite_jsonl_without(path: Path, drop_indexes: set[int]) -> int:
    """Remove the given parsed-line indexes, preserving every other
    line byte-for-byte (JSONL line discipline). Returns lines removed."""
    if not path.exists() or not drop_indexes:
        return 0
    kept: list[str] = []
    removed = 0
    idx = -1
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            kept.append(raw)
            continue
        idx += 1
        if idx in drop_indexes:
            removed += 1
            continue
        kept.append(raw)
    text = "\n".join(kept)
    if kept:
        text += "\n"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return removed


def erase_for_user(user_id: str, **path_kwargs: Any) -> dict[str, Any]:
    """Execute the determinate dispositions of the classification.
    Retained rows are never written (a detach/redact touches only
    the reference / visitor-derived fields of another user's row)."""
    paths = _resolve(**path_kwargs)
    plan = classify_for_erasure(user_id, **path_kwargs)
    out = {
        "agents": 0,
        "claims": 0,
        "render_jobs": 0,
        "render_jobs_detached": 0,
        "claims_detached": 0,
        "fields_redacted": 0,
        "corrections_lines": 0,
        "usage_lines": 0,
    }

    if paths["agents_db"].exists():
        conn = sqlite3.connect(str(paths["agents_db"]))
        try:
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "review_claims" in tables:
                for e in plan["entries"]:
                    if e["kind"] == "review_claim_reference":
                        conn.execute(
                            "UPDATE review_claims SET agent_id = '', "
                            "evidence = '', inference = '' "
                            "WHERE claim_id = ?",
                            (e["id"],),
                        )
                        out["claims_detached"] += 1
                        out["fields_redacted"] += 1
                for cid in plan["erased_claim_ids"]:
                    cur = conn.execute(
                        "DELETE FROM review_claims WHERE claim_id = ?", (cid,)
                    )
                    out["claims"] += cur.rowcount
            if "connected_agents" in tables:
                for aid in plan["erased_agent_ids"]:
                    cur = conn.execute(
                        "DELETE FROM connected_agents WHERE agent_id = ?", (aid,)
                    )
                    out["agents"] += cur.rowcount
            conn.commit()
        finally:
            conn.close()

    if paths["render_jobs_db"].exists():
        conn = sqlite3.connect(str(paths["render_jobs_db"]))
        try:
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if "render_jobs" in tables:
                erased_agents = set(plan["erased_agent_ids"])
                for jid in plan["detached_render_job_ids"]:
                    row = conn.execute(
                        "SELECT agent_id, result_agent_id FROM render_jobs "
                        "WHERE id = ?",
                        (jid,),
                    ).fetchone()
                    if row is None:
                        continue
                    sets, args = [], []
                    if row[0] in erased_agents:
                        sets.append("agent_id = NULL")
                    if row[1] in erased_agents:
                        sets.append("result_agent_id = NULL")
                        sets.append("result_mined = NULL")
                    if sets:
                        conn.execute(
                            f"UPDATE render_jobs SET {', '.join(sets)} WHERE id = ?",
                            (jid,),
                        )
                        out["render_jobs_detached"] += 1
                for jid in plan["erased_render_job_ids"]:
                    cur = conn.execute(
                        "DELETE FROM render_jobs WHERE id = ?", (jid,)
                    )
                    out["render_jobs"] += cur.rowcount
            conn.commit()
        finally:
            conn.close()

    out["corrections_lines"] = _rewrite_jsonl_without(
        paths["corrections_log"], set(plan["corrections_erase_lines"])
    )
    out["usage_lines"] = _rewrite_jsonl_without(
        paths["usage_log"], set(plan["usage_erase_lines"])
    )
    return out


def erasure_recount(user_id: str, **path_kwargs: Any) -> dict[str, int]:
    """Independent recount: determinate entries (erase / detach /
    redact) must be zero for the footprint to verify. Retained
    entries recount as retained, never as residue."""
    plan = classify_for_erasure(user_id, **path_kwargs)
    determinate = sum(
        1
        for e in plan["entries"]
        if e["disposition"] in ("erase", "detach", "redact")
    )
    counts = dict(plan["counts"])
    counts["determinate_entries"] = determinate
    return counts


# ---------------------------------------------------------------------------
# Takeout
# ---------------------------------------------------------------------------


def export_user_material(user_id: str, **path_kwargs: Any) -> dict[str, list]:
    """The visitor's own intake material, store-shaped, for takeout.
    Another user's rows are never read into the export; sidecar lines
    are included only where they attribute to the visitor (usage by
    user_id; corrections by a known agent_id of the visitor's)."""
    paths = _resolve(**path_kwargs)
    snap = _snapshot(paths)
    visitor_agents = {
        a["agent_id"] for a in snap["agents"] if (a.get("user_id") or "") == user_id
    }
    agents = [a for a in snap["agents"] if a["agent_id"] in visitor_agents]
    claims = [
        c
        for c in snap["claims"]
        if (c.get("user_id") or "") == user_id
        or (not (c.get("user_id") or "") and c["agent_id"] in visitor_agents)
    ]
    jobs = [
        j
        for j in snap["render_jobs"]
        if (j.get("user_id") or "") == user_id
        or (not (j.get("user_id") or "") and j.get("agent_id") in visitor_agents)
    ]
    corrections = [
        row
        for _raw, row in snap["corrections"]
        if row and str(row.get("agent_id", "")) in visitor_agents
    ]
    usage = [
        row for _raw, row in snap["usage"] if row and (row.get("user_id") or "") == user_id
    ]
    return {
        "connected_agents": agents,
        "review_claims": claims,
        "render_jobs": jobs,
        "corrections": corrections,
        "usage": usage,
    }
