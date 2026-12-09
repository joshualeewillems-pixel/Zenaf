"""The founder's ISP formats, ported into the app.

The section structure comes from the two template files the founder's
provided examples produced (2026-12-08): ``templates/ils.md`` (10
sections) and ``templates/tds.md`` (11 sections), kept beside this
module and parsed — headings are read from the files, never hardcoded,
exactly as the local prototype's ``load_template`` did. Editing a
template file changes the generator's formats; the files carry their
own provenance notes (working skeletons, not ratified forms).
"""
from __future__ import annotations

import re
from pathlib import Path

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

SERVICES = ("ILS", "TDS")


def load_template(service: str) -> tuple[list[dict], str]:
    """Parse sections for a service. Each section: title, purpose,
    key_questions. Raises ValueError for an unknown service or a
    template with no parseable sections."""
    svc = (service or "").strip().upper()
    if svc not in SERVICES:
        raise ValueError(f"unknown service {service!r}; expected one of {SERVICES}")
    path = TEMPLATE_DIR / f"{svc.lower()}.md"
    text = path.read_text(encoding="utf-8", errors="replace")
    sections, cur = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            if cur:
                sections.append(cur)
            cur = {"title": line[3:].strip(), "purpose": "", "key_questions": []}
        elif cur is not None:
            s = line.strip()
            if s.lower().startswith("purpose:"):
                cur["purpose"] = s.split(":", 1)[1].strip()
            elif s.lower().startswith("key questions:"):
                cur["key_questions"] = [q.strip() for q in
                                        s.split(":", 1)[1].split(";") if q.strip()]
    if cur:
        sections.append(cur)
    if not sections:
        raise ValueError(f"no '## ' sections parsed from {path.name}")
    return sections, path.name


def norm_title(title: str) -> str:
    t = re.sub(r"^\s*\d+[.)]\s*", "", (title or "").lower())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()
