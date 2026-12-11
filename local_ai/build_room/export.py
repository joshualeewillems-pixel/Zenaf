"""Build-room takeout export — a structured READ of the owner's files.

The build room is a file store, not a database: each meeting writes
``meeting_<id>.transcript.json`` and ``meeting_<id>.draft_artifact.json``
(plus, for program runs, ``meeting_<id>.comparison_capture.json``)
into one store directory, and every meeting appends one line to
``usage.jsonl`` in the same directory. The store is owner-only by
construction — the API routes that serve it sit behind the
owner gate (``get_current_owner_user`` in
``api/routes/build_room_routes.py``) and the files carry no
per-user key, so the store directory itself is the owner's scope.

:func:`export_user_material` is this store's takeout source (the
file-store equivalent of ``DevelopmentStore.export_user_material``):
the meetings' transcripts and draft artifacts verbatim (parsed),
the usage log parsed line by line, and per-file metadata (name,
size, sha256) for every exported file. It is strictly read-only —
it never moves, deletes, renames, or rewrites anything, and it
never creates the store directory: a missing directory yields the
stable empty shape. An unreadable or malformed file is reported
in place (``error`` on that meeting / usage entry) rather than
raised, mirroring the migration inventory's discipline.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent

#: The production store directory (mirrors
#: ``api.routes.build_room_routes.get_build_room_store_dir``,
#: duplicated here so this module never imports the API layer).
DEFAULT_STORE_DIR = REPO_ROOT / "data" / "build_room"

_TRANSCRIPT_SUFFIX = ".transcript.json"
_ARTIFACT_SUFFIX = ".draft_artifact.json"
_CAPTURE_SUFFIX = ".comparison_capture.json"
_USAGE_NAME = "usage.jsonl"


def _read_json_file(path: Path) -> tuple[Any, str | None]:
    """Parse one store file. Returns (payload, error): exactly one
    of the two is None. Never raises, never writes."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, f"unreadable: {type(exc).__name__}"
    try:
        return json.loads(raw.decode("utf-8")), None
    except (UnicodeDecodeError, ValueError) as exc:
        return None, f"unparseable: {type(exc).__name__}"


def _file_metadata(path: Path) -> dict[str, Any]:
    """Name / size / sha256 for one exported file, from a single
    read of its bytes."""
    try:
        raw = path.read_bytes()
    except OSError:
        return {"file": path.name, "size_bytes": 0, "sha256": None}
    return {
        "file": path.name,
        "size_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _meeting_ids(store: Path) -> list[str]:
    ids: set[str] = set()
    for suffix in (_TRANSCRIPT_SUFFIX, _ARTIFACT_SUFFIX, _CAPTURE_SUFFIX):
        for path in store.glob(f"meeting_*{suffix}"):
            meeting_id = path.name[len("meeting_") : -len(suffix)]
            if meeting_id:
                ids.add(meeting_id)
    return sorted(ids)


def export_user_material(
    store_dir: Path | str | None = None,
) -> dict[str, Any]:
    """The owner's build-room material, as a shaped section payload.

    Returns ``{"store_dir", "meetings", "usage", "files"}``:

    - ``meetings`` — one entry per meeting id found in the store,
      sorted by meeting id: the parsed transcript, draft artifact,
      and comparison capture (each ``None`` when that file is
      absent, with an ``error`` naming the failure when a present
      file cannot be read or parsed).
    - ``usage`` — the parsed ``usage.jsonl`` lines in file order;
      a line that does not parse is carried as
      ``{"unparsed_line": <verbatim line>}`` so nothing is dropped.
    - ``files`` — metadata (name, size_bytes, sha256) for every
      exported file, sorted by name.

    Read-only and creation-free: a missing store directory returns
    the stable empty shape and is NOT created.
    """
    store = Path(store_dir) if store_dir is not None else DEFAULT_STORE_DIR
    out: dict[str, Any] = {
        "store_dir": str(store),
        "meetings": [],
        "usage": [],
        "files": [],
    }
    if not store.is_dir():
        return out

    exported_paths: list[Path] = []
    for meeting_id in _meeting_ids(store):
        entry: dict[str, Any] = {
            "meeting_id": meeting_id,
            "transcript": None,
            "draft_artifact": None,
            "comparison_capture": None,
        }
        for key, suffix in (
            ("transcript", _TRANSCRIPT_SUFFIX),
            ("draft_artifact", _ARTIFACT_SUFFIX),
            ("comparison_capture", _CAPTURE_SUFFIX),
        ):
            path = store / f"meeting_{meeting_id}{suffix}"
            if not path.is_file():
                continue
            exported_paths.append(path)
            payload, error = _read_json_file(path)
            entry[key] = payload
            if error is not None:
                entry[f"{key}_error"] = error
        out["meetings"].append(entry)

    usage_path = store / _USAGE_NAME
    if usage_path.is_file():
        exported_paths.append(usage_path)
        try:
            usage_text = usage_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            usage_text = ""
        for line in usage_text.splitlines():
            if not line.strip():
                continue
            try:
                out["usage"].append(json.loads(line))
            except ValueError:
                out["usage"].append({"unparsed_line": line})

    out["files"] = [
        _file_metadata(p) for p in sorted(exported_paths, key=lambda p: p.name)
    ]
    return out


# ---------------------------------------------------------------------------
# Scope S store primitives (consolidated erasure correction —
# founder's consolidated determinations 2026-12-10 §I/§VI, the
# Build Room classification establishment of the same date, and
# the owner-conditional mechanism approved in the founder's
# determinations §V). The build room is a covered store under
# the erasure protocol (generation delete:execute/1.10), composed
# by local_ai/identity/erasure.py in the activity store's
# file-store pattern — census / erase / recount / survivor
# audit, here rather than in a SQLite store's pattern.
#
# The store has no per-record user key: the directory itself is
# the owner account's scope (see this module's header). The
# primitives are therefore WHOLE-DIRECTORY over the enumerated
# record classes, and the owner condition lives in the flow
# step, not here: the flow resolves the installation's owner
# through vision_execution.storage.get_owner_user_id() and runs
# these primitives only when the erased account is that owner;
# for every other account the step's census is defined as zero
# and the directory is never touched.
#
# The record classes (the classification establishment §2):
# meeting transcripts, draft artifacts, and comparison captures
# in the store root; the operational usage log; the program
# ledger; and the migration backups under ``backups/`` (byte
# copies of draft artifacts — derivative copies, erased FIRST,
# before the records they copy). The migration lock directory
# is a transient operational artifact, not a record, and is
# never touched. Neither is anything else: the erase is strictly
# scoped to the enumerated classes inside the store directory —
# no glob beyond the class patterns, no traversal, no following
# of links out of the directory — so unrelated files in the
# directory, canonical architecture, and independently governed
# material are outside its reach by construction.
#
# Every primitive is creation-free: a missing store directory
# censuses as zero and is never created by reading, erasing, or
# recounting.
# ---------------------------------------------------------------------------

_LEDGER_NAME = "moneyball_program_ledger.json"
_BACKUPS_DIR_NAME = "backups"
_BACKUP_MANIFEST_NAME = "manifest.json"

#: The erase order (derivative-first, per the classification):
#: copies and derivatives fall before the records they derive
#: from, and the transcripts — the source of truth from which
#: artifacts can be re-derived — fall after the artifacts.
_ERASE_CLASS_ORDER: tuple[str, ...] = (
    "backups",
    "captures",
    "artifacts",
    "transcripts",
    "usage",
    "ledger",
)


def _resolve_store_dir(store_dir: Path | str | None) -> Path:
    return Path(store_dir) if store_dir is not None else DEFAULT_STORE_DIR


def _record_files(store: Path) -> list[dict[str, Any]]:
    """Enumerate the store's record-class files: a list of
    ``{"path", "rel", "class"}`` sorted by relative path. The
    enumeration IS the erase's scope: only the class patterns
    named here, only directly in the store root or one level
    under ``backups/``, only regular files (a symlink to a file
    counts — unlinking it removes the link, never its target).
    Backup subdirectories that are symlinks are never entered.
    A missing directory enumerates as empty."""
    found: list[dict[str, Any]] = []
    if not store.is_dir():
        return found
    for pattern, cls in (
        (f"meeting_*{_TRANSCRIPT_SUFFIX}", "transcripts"),
        (f"meeting_*{_ARTIFACT_SUFFIX}", "artifacts"),
        (f"meeting_*{_CAPTURE_SUFFIX}", "captures"),
    ):
        for path in sorted(store.glob(pattern)):
            if path.is_file():
                found.append(
                    {"path": path, "rel": path.name, "class": cls}
                )
    usage_path = store / _USAGE_NAME
    if usage_path.is_file():
        found.append({"path": usage_path, "rel": _USAGE_NAME, "class": "usage"})
    ledger_path = store / _LEDGER_NAME
    if ledger_path.is_file():
        found.append(
            {"path": ledger_path, "rel": _LEDGER_NAME, "class": "ledger"}
        )
    backups = store / _BACKUPS_DIR_NAME
    if backups.is_dir() and not backups.is_symlink():
        for sub in sorted(backups.iterdir()):
            if sub.is_symlink() or not sub.is_dir():
                continue
            for path in sorted(sub.iterdir()):
                if not path.is_file():
                    continue
                if path.name == _BACKUP_MANIFEST_NAME or (
                    path.name.startswith("meeting_")
                    and path.name.endswith(_ARTIFACT_SUFFIX)
                ):
                    found.append(
                        {
                            "path": path,
                            "rel": f"{_BACKUPS_DIR_NAME}/{sub.name}/{path.name}",
                            "class": "backups",
                        }
                    )
    found.sort(key=lambda entry: entry["rel"])
    return found


def _meeting_id_of(entry: dict[str, Any]) -> str | None:
    """The meeting id a record file names, or None (usage log,
    ledger, backup manifests name no single meeting)."""
    name = entry["path"].name
    for suffix in (_TRANSCRIPT_SUFFIX, _ARTIFACT_SUFFIX, _CAPTURE_SUFFIX):
        if name.startswith("meeting_") and name.endswith(suffix):
            meeting_id = name[len("meeting_") : -len(suffix)]
            return meeting_id or None
    return None


def _usage_line_count(path: Path) -> int:
    """Non-blank lines in the usage log (each appended line is
    one operational event). An unreadable file counts zero —
    the recount and the gate, not the census, carry that
    discrepancy."""
    try:
        raw = path.read_bytes()
    except OSError:
        return 0
    return sum(1 for line in raw.splitlines() if line.strip())


def build_room_erasure_census(
    store_dir: Path | str | None = None,
) -> dict[str, Any]:
    """The build-room store's census for erasure: COUNTS ONLY,
    per record class — transcripts, artifacts, captures, and
    backup files as file counts; the usage log as its line
    count; the ledger as present (1) or absent (0) — plus the
    record-file inventory (relative paths and classes) and the
    meeting ids those files name, which are the classification's
    identifiers (as rowids are for the database stores). Record
    CONTENT is never read or returned. A missing store directory
    censuses as zero and is not created."""
    store = _resolve_store_dir(store_dir)
    files = _record_files(store)
    counts: dict[str, int] = {
        "transcripts": 0,
        "artifacts": 0,
        "captures": 0,
        "backups": 0,
        "usage_lines": 0,
        "ledger": 0,
    }
    meeting_ids: set[str] = set()
    for entry in files:
        cls = entry["class"]
        if cls == "usage":
            counts["usage_lines"] = _usage_line_count(entry["path"])
        elif cls == "ledger":
            counts["ledger"] = 1
        else:
            counts[cls] += 1
        meeting_id = _meeting_id_of(entry)
        if meeting_id:
            meeting_ids.add(meeting_id)
    total = (
        counts["transcripts"]
        + counts["artifacts"]
        + counts["captures"]
        + counts["backups"]
        + counts["usage_lines"]
        + counts["ledger"]
    )
    return {
        **counts,
        "total": total,
        "files": [
            {"path": entry["rel"], "class": entry["class"]}
            for entry in files
        ],
        "meeting_ids": sorted(meeting_ids),
    }


def _delete_file(path: Path) -> None:
    """Delete one enumerated record file. (A named seam: the
    erasure tests inject a per-file failure here to exercise
    the step's interrupted-execution behaviour.)"""
    path.unlink()


def build_room_erase(
    store_dir: Path | str | None = None,
) -> dict[str, Any]:
    """The build-room store's erase: delete the enumerated
    record files in derivative-first order (backups, captures,
    artifacts, transcripts, usage log, ledger). Returns
    per-class deleted counts (the usage log counted in lines,
    as the census counts it), the total, and ``failures`` — one
    entry per file that could not be deleted, collected and
    reported, never silently skipped: a partial erase is a
    reported state, and the caller's recount decides the step.
    Directories the erase itself emptied (backup run
    directories, then ``backups/``) are removed; a directory
    still holding anything is left standing. Nothing outside
    the enumerated classes is touched, and a missing store
    directory erases as zero without being created."""
    store = _resolve_store_dir(store_dir)
    result: dict[str, Any] = {
        "transcripts": 0,
        "artifacts": 0,
        "captures": 0,
        "backups": 0,
        "usage_lines": 0,
        "ledger": 0,
        "total": 0,
        "failures": [],
    }
    if not store.is_dir():
        return result
    files = _record_files(store)
    by_class: dict[str, list[dict[str, Any]]] = {}
    for entry in files:
        by_class.setdefault(entry["class"], []).append(entry)
    usage_lines = (
        _usage_line_count(by_class["usage"][0]["path"])
        if "usage" in by_class
        else 0
    )
    for cls in _ERASE_CLASS_ORDER:
        for entry in by_class.get(cls, []):
            try:
                _delete_file(entry["path"])
            except OSError as exc:
                result["failures"].append(
                    {"file": entry["rel"], "error": str(exc)}
                )
                continue
            if cls == "usage":
                result["usage_lines"] = usage_lines
            elif cls == "ledger":
                result["ledger"] = 1
            else:
                result[cls] += 1
    # Remove the directories this erase emptied (backup run
    # directories, then backups/ itself). rmdir refuses a
    # non-empty directory, which is exactly the discipline:
    # anything still held — an unrelated file, a failed
    # deletion — keeps its directory standing.
    backups = store / _BACKUPS_DIR_NAME
    if backups.is_dir() and not backups.is_symlink():
        for sub in sorted(backups.iterdir()):
            if sub.is_dir() and not sub.is_symlink():
                try:
                    sub.rmdir()
                except OSError:
                    pass
        try:
            backups.rmdir()
        except OSError:
            pass
    result["total"] = (
        result["transcripts"]
        + result["artifacts"]
        + result["captures"]
        + result["backups"]
        + result["usage_lines"]
        + result["ledger"]
    )
    return result


def build_room_erasure_recount(
    store_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Independent recount of everything the erase covers: the
    census re-run. A fully executed erase recounts zero in
    every class and in total."""
    return build_room_erasure_census(store_dir)


def build_room_audit_survivors(
    store_dir: Path | str | None = None,
    erased_meeting_ids: Any = (),
) -> dict[str, Any]:
    """The build-room store's survivor audit (the activity
    audit's semantics, one store over): no record-class file
    may remain anywhere under the store directory — the
    migration backups included — and no surviving file may
    reference an erased meeting id. Survivors are REPORTED as
    failures, never deleted here: the audit names residue, the
    erase is the only deleter. Returns ``{"checked", "failures"}``
    where checked counts the surviving files scanned for
    references."""
    import os

    store = _resolve_store_dir(store_dir)
    failures: list[str] = []
    for entry in _record_files(store):
        failures.append(
            f"build room record file remains: {entry['rel']}"
        )
    checked = 0
    needles = {
        str(meeting_id).encode("utf-8")
        for meeting_id in erased_meeting_ids
        if meeting_id
    }
    if store.is_dir() and needles:
        for root, _dirnames, filenames in os.walk(store):
            for name in filenames:
                path = Path(root) / name
                checked += 1
                try:
                    data = path.read_bytes()
                except OSError:
                    continue
                for needle in needles:
                    if needle in data:
                        failures.append(
                            "surviving file "
                            f"{path.relative_to(store).as_posix()} "
                            "references erased meeting "
                            f"{needle.decode('utf-8')}"
                        )
                        break
    return {"checked": checked, "failures": failures}
