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
