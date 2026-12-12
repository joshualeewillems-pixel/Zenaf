"""Document population — the prototype's discipline, ported.

Deterministic machinery (this module): template section parsing,
provenance classification (previous ISP / prior period = HISTORICAL;
recent material = CURRENT), per-section material selection, the
provenance guard (re-tags model lines marked ESTABLISHED when their
content sits almost entirely in the historical material), the existence
guard (drops ESTABLISHED lines asserting a subject the material never
mentions), the change guard (drops CHANGE lines with no support in
current material distinct from the historical sources), draft
scaffolding and rendering, INCOMPLETE sections with a "To establish:"
list, and consultation-question lists.

Model (the caller's governed LLM adapter): per section, organises ONLY
the supplied material relevant to that section, returning lines tagged
ESTABLISHED / HISTORICAL / PRELIMINARY / CHANGE. Where material is
insufficient it returns INSUFFICIENT and the section stays INCOMPLETE.
Nothing is manufactured to fill a section.

WASHED-MATERIAL ADAPTATION: unlike the local prototype (which worked
on raw local text), every text this module touches is a WASHED payload
— names and identifying details appear as opaque wash tokens
([[WASH_REF:...]]). The prompt instructs the model to keep those
tokens exactly as written and never guess what they stand for;
restoration happens later, server-side, at display/export. The
person's name is never placed in a prompt: the project label is the
founder's own metadata and is applied at render time only.
"""
from __future__ import annotations

import base64
import datetime
import hashlib
import html
import json
import re
from pathlib import Path
from typing import Callable, Optional

from .templates import norm_title

STOPWORDS = set("""the and for with from this that are was were has have had
their them they what when where which while been being into about over under
each other more most such any all can will would should there these those
than then also only just not but per via etc""".split())

# Extra match terms per template-section theme (deterministic relevance
# heuristic for selecting which supplied chunks a section call sees).
# The template's own vocabulary is formal ("transportation",
# "navigation"); the material professionals actually supply — session
# notes, discussion answers — is written in ordinary words ("bus",
# "travel card", "cook simple meals"). These hints bridge that gap:
# without them, genuinely relevant current material scores zero
# against a section and the section reports INCOMPLETE despite the
# fact having been supplied (the from-scratch failure: a project with
# discussion-only material populated almost nothing). The heuristic
# only decides what a section call SEES; the model still answers
# INSUFFICIENT for material that is not about the section, and the
# guards still arbitrate every line it returns.
_TRANSPORT_WORDS = ["bus", "travel", "travels", "travelled", "traveled",
                    "fare", "trip", "trips", "ride", "rides", "riding",
                    "drive", "drives", "driving", "walk", "walks",
                    "walking", "card", "transit", "route", "taxi",
                    "train", "transport"]
SECTION_HINTS = [
    ("family", ["parents", "parent", "mother", "father", "sister", "brother",
                "family", "lives", "living", "home", "household", "guardian",
                "spouse", "children"]),
    ("introduction", ["lives", "living", "enjoys", "interests", "personality",
                      "cheerful", "quiet", "friendly", "joined", "hobbies"]),
    ("transportation", _TRANSPORT_WORDS),
    ("navigation", _TRANSPORT_WORDS),
    ("community access", ["library", "market", "shop", "shopping", "store",
                          "stores", "park", "class", "classes", "outing",
                          "outings", "visit", "visits", "visited", "event",
                          "events", "church", "group", "groups", "club",
                          "recreation"]),
    ("vocational", ["job", "jobs", "work", "works", "working", "volunteer",
                    "volunteering", "employment", "workplace", "career"]),
    ("fitness", ["exercise", "exercises", "gym", "swimming", "swim", "swims",
                 "sport", "sports", "active", "activity", "activities",
                 "stretching", "yoga", "dance", "hiking"]),
    ("domestic", ["cook", "cooks", "cooking", "meal", "meals", "laundry",
                  "cleaning", "cleans", "dishes", "grocery", "groceries",
                  "hygiene", "shower", "dressing", "chores"]),
    ("money", ["money", "cash", "budget", "budgets", "pay", "pays", "paid",
               "price", "prices", "change", "coins", "bills", "bank",
               "counting", "counts"]),
    ("education", ["reading", "reads", "read", "books", "book", "letters",
                   "writing", "writes", "school", "class", "classes",
                   "learning", "learns", "learned", "study"]),
    ("diagnosis", ["diagnosed", "condition", "conditions", "disability",
                   "autism", "developmental", "intellectual", "syndrome"]),
    ("preference", ["prefer", "prefers", "enjoy", "enjoys", "likes", "wants",
                    "chose", "chooses", "said", "asked for"]),
    ("profile", ["lives", "enjoys", "prefers", "family", "sister", "brother"]),
    ("abilit", ["independently", "without prompting", "without assistance",
                "verbal prompt", "prompts only", "standing by", "completed",
                "herself", "himself", "themselves", "managed"]),
    ("support", ["support", "prompt", "prompts", "assistance", "supervision",
                 "standing by", "modelling", "modeling", "alongside", "1:1",
                 "staffing", "help"]),
    ("health", ["health", "allergy", "allergies", "medication", "risk",
                "doctor", "safety", "seizure", "diabetes", "asthma"]),
    ("safety", ["health", "allergy", "allergies", "medication", "risk",
                "doctor", "safety"]),
    ("previous objectives", ["objective", "goal", "outcome", "achieved",
                             "progress"]),
    ("baseline", ["currently", "now", "independently", "prompt"]),
    ("prospective", ["objective", "goal", "next", "wants to learn",
                     "would like", "suggested", "proposed", "try"]),
    ("services", ["session", "weekly", "attends", "service", "schedule",
                  "tuesday", "wednesday", "thursday", "friday", "monday",
                  "saturday", "sunday"]),
    ("schedule", ["session", "weekly", "attends", "service", "schedule"]),
    ("consultation", ["coach", "consulted", "family", "sister", "brother",
                      "asked", "conversation", "spoke"]),
    ("contacts", ["coach", "consulted", "family", "sister", "brother",
                  "asked", "conversation", "spoke"]),
]

INPUT_TYPES = ("prev-isp", "observations", "coach-note", "client-info", "other")


def is_historical(entry: dict) -> bool:
    """Provenance classification (deterministic): a previous ISP is always
    historical; so is any input whose stated period marks it as prior
    (previous/prior/historical/last year, or a year before the current one)."""
    if entry.get("input_type") == "prev-isp":
        return True
    period = (entry.get("period") or "").lower()
    if any(w in period for w in ("previous", "prior", "historical", "last year")):
        return True
    years = [int(y) for y in re.findall(r"(?:19|20)\d\d", period)]
    return bool(years) and max(years) < datetime.date.today().year


# --- material selection -------------------------------------------------------

def chunk_text(text: str) -> list[str]:
    blocks = []
    for para in re.split(r"\n\s*\n", text or ""):
        lines = [ln.strip() for ln in para.splitlines() if ln.strip()]
        bullets = [ln[2:].strip() for ln in lines if ln.startswith("- ")]
        if bullets and len(bullets) == len(lines):
            blocks.extend(b for b in bullets if len(b) >= 15)
        else:
            joined = " ".join(lines)
            if len(joined) >= 15:
                blocks.append(joined)
    return blocks


def parse_headed_sections(text: str) -> dict:
    """Split a document (e.g. a previous ISP) by its '## ' headings."""
    out, cur, buf = {}, None, []
    for line in (text or "").splitlines():
        if line.startswith("## "):
            if cur is not None:
                out[cur] = "\n".join(buf).strip()
            cur, buf = norm_title(line[3:]), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf).strip()
    return out


def section_terms(section: dict) -> set:
    words = set()
    for src in (section["title"], section["purpose"]):
        words |= {w for w in re.findall(r"[a-z][a-z\-/]{3,}", src.lower())
                  if w not in STOPWORDS}
    ntitle = norm_title(section["title"])
    for key, hints in SECTION_HINTS:
        if key in ntitle:
            words |= set(hints)
    return words


def score_chunk(chunk: str, terms: set) -> int:
    low = chunk.lower()
    return sum(1 for t in terms
               if re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", low))


def _override_sets(overrides: Optional[dict]) -> tuple[frozenset, frozenset]:
    """Normalise a section's optional include/exclude overrides (input
    granularity) into (exclude_ids, include_only_ids). Absent or empty
    overrides are the established behaviour: every input is a
    candidate."""
    if not overrides:
        return frozenset(), frozenset()
    return (frozenset(overrides.get("exclude_input_ids") or []),
            frozenset(overrides.get("include_input_ids") or []))


def _input_allowed(input_id, exclude: frozenset, include: frozenset) -> bool:
    if input_id in exclude:
        return False
    if include and input_id not in include:
        return False
    return True


def _manifest_entry(source: Optional[dict], via: str,
                    score: Optional[int], chunks: int) -> dict:
    """One input's contribution to a section's SELECTION manifest.
    The manifest records selection only — which material the
    deterministic selection picked for the section. It is not a
    record of computational exposure (what a model was actually
    shown) and not a record of what a contribution incorporated."""
    source = source or {}
    return {"input_id": source.get("input_id"),
            "input_type": source.get("input_type") or "",
            "period": source.get("period") or "",
            "via": via, "score": score, "chunks": chunks}


def _aggregate_manifest(picked: list) -> list:
    """Aggregate picked (chunk, score) pairs into one manifest entry
    per contributing input, in first-contribution order."""
    order, by_key = [], {}
    for c, s in picked:
        e = c["entry"]
        key = (e.get("input_id"), e.get("input_type"), e.get("period"))
        if key not in by_key:
            by_key[key] = _manifest_entry(e, "score", s, 0)
            order.append(key)
        entry = by_key[key]
        entry["chunks"] += 1
        if s is not None and (entry["score"] is None or s > entry["score"]):
            entry["score"] = s
    return [by_key[k] for k in order]


def _merge_manifest(entries: list) -> list:
    """Merge manifest entries for the same input into one: an input
    can contribute to a section both by structural heading match and
    by scored chunks, and the manifest names the input once — chunks
    summed, best score kept, the structural route recorded when it
    contributed."""
    order, by_key = [], {}
    for e in entries:
        key = (e["input_id"], e["input_type"], e["period"])
        if key not in by_key:
            by_key[key] = dict(e)
            order.append(key)
            continue
        m = by_key[key]
        m["chunks"] += e["chunks"]
        if e["score"] is not None and (m["score"] is None
                                       or e["score"] > m["score"]):
            m["score"] = e["score"]
        if e["via"] == "heading":
            m["via"] = "heading"
    return [by_key[k] for k in order]


def select_material(section: dict, prev_sections: dict,
                    chunks: list, prev_sources: Optional[dict] = None,
                    overrides: Optional[dict] = None
                    ) -> tuple[str, str, dict]:
    """chunks: [{text, entry}] with entry['historical'] set. Returns
    (historical_text, current_text, meta). meta['selection'] is the
    selection manifest: which inputs contributed material to this
    section (see _manifest_entry — selection only, never exposure or
    incorporation). ``overrides`` optionally restricts the candidate
    inputs at input granularity (exclude these / include only these);
    absent overrides the selection is exactly the established one."""
    terms = section_terms(section)
    ntitle = norm_title(section["title"])
    is_baseline = "baseline" in ntitle
    exclude, include = _override_sets(overrides)
    hist_parts, cur_parts = [], []
    hist_manifest, cur_manifest = [], []
    if prev_sections.get(ntitle):
        source = (prev_sources or {}).get(ntitle)
        if _input_allowed(source.get("input_id") if source else None,
                          exclude, include):
            hist_parts.append(("Previous ISP", prev_sections[ntitle][:3500]))
            hist_manifest.append(_manifest_entry(source, "heading", None, 1))

    def gather(want_hist: bool, cap: int, min_score: int = 1) -> list:
        scored = []
        for c in chunks:
            if c["entry"]["historical"] != want_hist:
                continue
            if not _input_allowed(c["entry"].get("input_id"), exclude, include):
                continue
            s = score_chunk(c["text"], terms)
            if is_baseline and not want_hist:
                s += 1  # baseline summarises all current material
            if s >= min_score:
                scored.append((s, c))
        scored.sort(key=lambda x: -x[0])
        picked, total = [], 0
        for s, c in scored:
            # The label rides into the model prompt: input type + period
            # only — NEVER the filename (a filename can carry a name).
            label = (f"[{c['entry']['input_type']} · {c['entry']['period']}] ")
            if total + len(label) + len(c["text"]) > cap:
                continue
            picked.append((label + c["text"], c, s))
            total += len(label) + len(c["text"])
        return picked

    # Historical chunks must match the section clearly (score >= 2): a
    # prior-period paragraph loosely sharing one word with a wordy section
    # purpose is not material for that section. (Previous-ISP sections
    # matched by heading above are structural and exempt.)
    hist_picked = gather(True, 2500, min_score=2)
    hist_parts += [(None, t) for t, _, _ in hist_picked]
    hist_manifest = _merge_manifest(
        hist_manifest
        + _aggregate_manifest([(c, s) for _, c, s in hist_picked]))
    cur_picked = gather(False, 4500)
    cur_parts = [t for t, _, _ in cur_picked]
    cur_manifest = _aggregate_manifest([(c, s) for _, c, s in cur_picked])
    hist_text = "\n".join(t for _, t in hist_parts)
    cur_text = "\n".join(cur_parts)
    meta = {"has_historical": bool(hist_text.strip()),
            "has_current": bool(cur_text.strip()),
            "selection": {"historical": hist_manifest,
                          "current": cur_manifest}}
    return hist_text, cur_text, meta


# --- model --------------------------------------------------------------------

SECTION_PROMPT = """You are helping prepare one section of an Individual Service Plan (ISP) for a person, for their {service} plan. Work ONLY from the material below — never invent facts, abilities, risks, preferences, people or plans that are not in it.

The material has been privacy-washed: names and identifying details appear as opaque tokens in double brackets, marked WASH_REF with a class such as person_name. Each distinct token stands for one specific person, place or detail. Keep every token EXACTLY as written when you use material containing it — never shorten, alter, translate or guess what a token stands for, and never replace a token with a name.

Section: {title}
Purpose of this section: {purpose}

HISTORICAL MATERIAL (previous ISP and prior-period records — this is history, NOT current observation):
{historical}

CURRENT MATERIAL (recent observations and notes):
{current}

Write the content for this section as short bullet lines, each line starting with exactly one of these tags:
[ESTABLISHED] a fact directly supported by the CURRENT material
[HISTORICAL] a fact from the HISTORICAL material, stated as history
[PRELIMINARY] your interpretation or synthesis that a reviewer must confirm — use sparingly
[CHANGE] where the current material shows a change from the historical baseline (progress or difference), state the change and what it changed from

Rules: include only material relevant to this section. Keep names, numbers, times and levels of support exactly as written — never upgrade or downgrade a level of support. Never present historical material as if it were current. A fact that appears ONLY in the historical material must be tagged [HISTORICAL], never [ESTABLISHED], even if it may still be true. Suggestions, proposals and opinions (for example a coach's suggested next objective) are [PRELIMINARY], never [ESTABLISHED]. A [CHANGE] line must belong to this section's subject and must be supported by BOTH a historical statement and a current statement in the material above; never write that the current material does not mention something it does mention. The section's Purpose text describes what the section is for — it is NOT material about the person; never turn the purpose, or the template's questions, into content about the person. Every line must be about THIS section's subject; if a fact belongs to a different section, omit it here. A [PRELIMINARY] line may only interpret material actually supplied above — never speculate about abilities, activities, routines or plans that do not appear in the material. If the supplied material contains nothing about this section's actual subject, reply with exactly: INSUFFICIENT — even if unrelated material was supplied. In a [CHANGE] line, state what the historical material showed and what the current material shows, with the support levels exactly as written in each; never describe a current session using the historical support level; write a [CHANGE] line ONLY when the current material shows something different from the historical material — if you cannot point to a difference, write no [CHANGE] line at all. Never assert that a document, record, diagnosis or other detail EXISTS unless the material explicitly states it: if the material does not state the person's diagnosis, for example, do not write that a diagnosis is documented or recorded — the section is INSUFFICIENT on that point. If the material establishes nothing for this section, reply with exactly: INSUFFICIENT"""


TAG_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?\[?(ESTABLISHED|HISTORICAL|PRELIMINARY|CHANGE)\]?\s*[:\-]?\s*(.+)$")


def _content_tokens(text: str) -> set:
    return {t for t in re.findall(r"[a-z0-9']+", (text or "").lower())
            if t not in STOPWORDS and len(t) > 2}


def parse_tagged(text: str) -> dict:
    out = {"established": [], "historical": [], "preliminary": [], "changes": []}
    key = {"ESTABLISHED": "established", "HISTORICAL": "historical",
           "PRELIMINARY": "preliminary", "CHANGE": "changes"}
    for line in (text or "").splitlines():
        m = TAG_RE.match(line)
        if m and m.group(2).strip():
            out[key[m.group(1)]].append(m.group(2).strip())
    # Drop self-negating change lines: a "change" note that concludes no
    # change is established is the model narrating its own reasoning, not
    # a change from baseline.
    out["changes"] = [c for c in out["changes"] if not re.search(
        r"no change (is|can be) (established|assessed|determined)"
        r"|no \[?change\]? line is (supported|applicable)"
        r"|no \[?change\]? line can be established"
        r"|no baseline is established|no historical material exists", c, re.I)]
    # Drop near-duplicate lines within each group (the model sometimes
    # restates the same source sentence with a pronoun swapped).
    for group in out.values():
        seen, deduped = [], []
        for line in group:
            lt = _content_tokens(line)
            if any(lt and p and len(lt & p) / len(lt | p) >= 0.85 for p in seen):
                continue
            seen.append(lt)
            deduped.append(line)
        group[:] = deduped
    return out


def existence_guard(parsed: dict, section: dict, hist_text: str,
                    cur_text: str) -> int:
    """Deterministic grounding check: an ESTABLISHED line that names the
    section's own subject noun (e.g. 'diagnosis') when that noun appears
    NOWHERE in the supplied material is an existence assertion without a
    basis (the model converting the template's purpose into a claim that
    a record exists). Such lines are dropped, and counted."""
    material = (hist_text + "\n" + cur_text).lower()
    nouns = [w for w in re.findall(r"[a-z]{5,}", section["title"].lower())
             if w not in STOPWORDS and w not in material]
    if not nouns:
        return 0
    kept, dropped = [], 0
    for line in parsed["established"]:
        if any(n in line.lower() for n in nouns):
            dropped += 1
        else:
            kept.append(line)
    parsed["established"] = kept
    return dropped


def provenance_guard(parsed: dict, hist_text: str, cur_text: str) -> int:
    """Deterministic provenance check. A line the model tagged
    ESTABLISHED whose content words sit almost entirely in the
    HISTORICAL material it was shown, and largely absent from the
    CURRENT material, is re-tagged HISTORICAL — historical facts must
    not be presented as current observation on the model's say-so.
    Conservative thresholds; returns the number of re-tagged lines."""
    hist_tokens = _content_tokens(hist_text)
    cur_tokens = _content_tokens(cur_text)
    keep, moved = [], []
    for line in parsed["established"]:
        lt = _content_tokens(line)
        if not lt:
            keep.append(line)
            continue
        oh = len(lt & hist_tokens) / len(lt)
        oc = len(lt & cur_tokens) / len(lt)
        if oh >= 0.8 and oh - oc >= 0.3:
            moved.append(line)
        else:
            keep.append(line)
    parsed["established"] = keep
    parsed["historical"] = moved + parsed["historical"]
    return len(moved)


_WASH_TOKEN_RE = re.compile(r"\[\[WASH_REF:[^\]]*\]\]")


def change_guard(parsed: dict, hist_text: str, cur_text: str) -> int:
    """Deterministic support check for CHANGE lines. A change is a
    comparison: a historical baseline against CURRENT evidence distinct
    from the historical sources. ``cur_text`` is ALL current-labelled
    material supplied for the document (the section's selected current
    material is a subset of it): a change line is judged against what
    the project actually holds as current evidence, not only against
    what the section's relevance filter happened to surface. When no
    current-labelled material exists at all, any CHANGE line can only
    have been manufactured from the historical document's own internal
    progress narrative (a previous plan describing its own period's
    progress, restated as if it were a current observation) — such
    lines are dropped outright; there is no current evidence for them
    to report, and re-tagging cannot fix a comparison with only one
    side. When current material DOES exist, a change line whose
    content words sit almost entirely in the historical material and
    barely touch the current material has the same defect in milder
    form and is likewise dropped. Wash tokens are stripped before
    tokenising: they are opaque identifiers, not content evidence, and
    the same token appearing on both sides must not masquerade as
    current support. Conservative thresholds; returns the number of
    dropped lines."""
    if not parsed["changes"]:
        return 0
    if not (cur_text or "").strip():
        dropped = len(parsed["changes"])
        parsed["changes"] = []
        return dropped
    hist_tokens = _content_tokens(_WASH_TOKEN_RE.sub(" ", hist_text))
    cur_tokens = _content_tokens(_WASH_TOKEN_RE.sub(" ", cur_text))
    kept, dropped = [], 0
    for line in parsed["changes"]:
        lt = _content_tokens(_WASH_TOKEN_RE.sub(" ", line))
        if not lt:
            kept.append(line)
            continue
        oh = len(lt & hist_tokens) / len(lt)
        oc = len(lt & cur_tokens) / len(lt)
        if oh >= 0.6 and oc < 0.3:
            dropped += 1
        else:
            kept.append(line)
    parsed["changes"] = kept
    return dropped


# --- questions ------------------------------------------------------------------

def to_establish(section: dict, meta: dict) -> list:
    items = []
    if not meta["has_current"]:
        items.append("Current information for this section: "
                     + section["purpose"])
    if "previous" in norm_title(section["title"]) and not meta["has_historical"]:
        items.append("The previous ISP or prior-period records covering this section.")
    items.extend(section["key_questions"])
    seen, out = set(), []
    for it in items:
        if it not in seen:
            seen.add(it)
            out.append(it)
    return out[:5]


CLIENT_WORDS = ("prefer", "want", "wish", "enjoy", "like", "dream", "choose",
                "choice", "themselves", "the person say")


def build_questions(sections: list, inputs: list) -> dict:
    """Consultation questions from the draft's gaps. ``inputs`` are the
    project's washed input records (refused inputs never appear here —
    they carry no material)."""
    coaches, client = [], []

    def route(text: str, default_client: bool = False) -> list:
        low = text.lower()
        if any(w in low for w in CLIENT_WORDS):
            return client
        return client if default_client else coaches

    for s in sections:
        if s["status"] == "incomplete":
            for item in s["to_establish"]:
                route(f"{s['title']}: {item}",
                      default_client="preference" in norm_title(s["title"])) \
                    .append(f"{s['title']}: {item}")
        for line in s["preliminary"]:
            route(f"Confirm — {s['title']}: {line}") \
                .append(f"Confirm ({s['title']}): {line}")
        if s["status"] == "complete" and not s["established"]:
            # Content rests entirely on historical material — the template's
            # key questions for this section are still live questions.
            for q in s.get("key_questions", []):
                route(f"{s['title']}: {q}").append(f"{s['title']}: {q}")
    return {"coaches": coaches, "client": client}


# --- prepare --------------------------------------------------------------------

def _normalized_overrides(overrides: Optional[dict]) -> Optional[dict]:
    """The stored form of a section's selection overrides: both lists
    present, or None when neither restricts anything (the established
    behaviour — no override record at all)."""
    exclude, include = _override_sets(overrides)
    if not exclude and not include:
        return None
    return {"exclude_input_ids": sorted(exclude),
            "include_input_ids": sorted(include)}


def prepare_section(service: str, section: dict, prev_sections: dict,
                    chunks: list, generate: Callable[[str], str],
                    prev_sources: Optional[dict] = None,
                    overrides: Optional[dict] = None) -> dict:
    hist_text, cur_text, meta = select_material(
        section, prev_sections, chunks, prev_sources=prev_sources,
        overrides=overrides)
    base = {"title": section["title"], "purpose": section["purpose"],
            "key_questions": section["key_questions"],
            "established": [], "historical": [], "preliminary": [],
            "changes": [], "to_establish": [], "generation": None,
            "edited_text": None,
            "selection": meta["selection"],
            "selection_overrides": _normalized_overrides(overrides)}
    if not meta["has_current"] and not meta["has_historical"]:
        base["status"] = "incomplete"
        base["to_establish"] = to_establish(section, meta)
        return base
    prompt = SECTION_PROMPT.format(
        service=service, title=section["title"],
        purpose=section["purpose"] or "(no purpose stated in template)",
        historical=hist_text or "(none supplied)",
        current=cur_text or "(none supplied)")
    try:
        text = generate(prompt)
    except Exception as exc:  # failure isolation: one section's failed
        # model call must not lose the whole draft. The section stays
        # visibly INCOMPLETE (never invented) and the failure recorded.
        base["status"] = "incomplete"
        base["generation"] = {"error": f"{type(exc).__name__}: {exc}"}
        base["to_establish"] = [
            "Model call failed for this section — retry this section to try again."
        ] + to_establish(section, meta)
        return base
    parsed = parse_tagged(text)
    retagged = provenance_guard(parsed, hist_text, cur_text)
    dropped = existence_guard(parsed, section, hist_text, cur_text)
    # The change guard judges CHANGE lines against ALL current-labelled
    # material supplied for the document, not only the slice this
    # section's relevance filter surfaced: a change genuinely supported
    # by current material filed under another section is still
    # supported, while one whose every span traces to the historical
    # sources is manufactured and dropped.
    doc_current_text = "\n".join(c["text"] for c in chunks
                                 if not c["entry"]["historical"])
    changes_dropped = change_guard(parsed, hist_text, doc_current_text)
    base.update(parsed)
    base["generation"] = {"provenance_guard_retagged": retagged,
                          "existence_guard_dropped": dropped,
                          "change_guard_dropped": changes_dropped}
    if parsed["established"] or parsed["historical"] or parsed["changes"]:
        base["status"] = "complete"
    elif parsed["preliminary"]:
        base["status"] = "preliminary-only"
    else:
        base["status"] = "incomplete"
    if base["status"] != "complete":
        base["to_establish"] = to_establish(section, meta)
    return base


def build_material(inputs: list) -> tuple[list, dict]:
    """Chunk the washed inputs and split out the previous ISP's headed
    sections — the shared material every population run (a whole
    document, or a single section's regeneration) selects from.
    Returns (chunks, prev_sections)."""
    chunks, prev_sections, _sources = build_material_with_sources(inputs)
    return chunks, prev_sections


def build_material_with_sources(inputs: list) -> tuple[list, dict, dict]:
    """build_material, plus the provenance of each headed previous-ISP
    section: prev_sources maps a normalized section title to the
    contributing input's identity stub ({input_id, input_type,
    period}), so the selection manifest can name which input a
    heading-matched section came from. First contributor wins, exactly
    as prev_sections itself is built."""
    chunks, prev_sections, prev_sources = [], {}, {}
    for e in inputs:
        text = e.get("washed_text") or ""
        if e["input_type"] == "prev-isp":
            for k, v in parse_headed_sections(text).items():
                if k not in prev_sections:
                    prev_sections[k] = v
                    prev_sources[k] = {
                        "input_id": e.get("input_id"),
                        "input_type": e.get("input_type") or "",
                        "period": e.get("period") or "",
                    }
        chunks += [{"text": c, "entry": e} for c in chunk_text(text)]
    return chunks, prev_sections, prev_sources


def prepare_document(service: str, template_sections: list, inputs: list,
                     generate: Callable[[str], str],
                     overrides_by_title: Optional[dict] = None
                     ) -> tuple[list, dict]:
    """Run population over WASHED inputs only. ``inputs`` are washed
    input records (status 'washed', with washed_text + historical set).
    Returns (sections, questions) in the prototype's sidecar shape.
    ``overrides_by_title`` optionally carries per-section selection
    overrides keyed by normalized section title."""
    chunks, prev_sections, prev_sources = build_material_with_sources(inputs)
    sections = [
        prepare_section(
            service, sec, prev_sections, chunks, generate,
            prev_sources=prev_sources,
            overrides=(overrides_by_title or {}).get(norm_title(sec["title"])))
        for sec in template_sections]
    questions = build_questions(sections, inputs)
    return sections, questions


# --- deterministic scaffold (no model) ------------------------------------------

def scaffold_section(section: dict, prev_sections: dict, chunks: list,
                     prev_sources: Optional[dict] = None,
                     overrides: Optional[dict] = None) -> dict:
    """Build one section WITHOUT any model call: the template section
    in the same shape prepare_section produces for the no-content
    case — INCOMPLETE, nothing invented, its to-establish list derived
    from the deterministic selection over whatever material exists
    (possibly none). The selection manifest is recorded exactly as at
    generation time; a scaffold establishes SELECTION only and its
    generation record stays None — no inference occurred, and the
    record must not imply one did."""
    _hist_text, _cur_text, meta = select_material(
        section, prev_sections, chunks, prev_sources=prev_sources,
        overrides=overrides)
    return {"title": section["title"], "purpose": section["purpose"],
            "key_questions": section["key_questions"],
            "established": [], "historical": [], "preliminary": [],
            "changes": [], "to_establish": to_establish(section, meta),
            "generation": None, "edited_text": None,
            "selection": meta["selection"],
            "selection_overrides": _normalized_overrides(overrides),
            "status": "incomplete"}


def scaffold_document(template_sections: list, inputs: list
                      ) -> tuple[list, dict]:
    """The deterministic writing scaffold for a whole document: every
    template section in writing-desk shape, from the washed inputs
    alone (possibly zero inputs — a format-only start). No model
    call, no dispatch evaluation. Returns (sections, questions)."""
    chunks, prev_sections, prev_sources = build_material_with_sources(inputs)
    sections = [scaffold_section(sec, prev_sections, chunks,
                                 prev_sources=prev_sources)
                for sec in template_sections]
    questions = build_questions(sections, inputs)
    return sections, questions


# --- canonical document model -------------------------------------------------
#
# The canonical ISP document (founder direction 2026-12-10, the
# supplied completed CALI Project ISP as governing structural
# reference) lives in the same drafts.sections_json as a list of
# BLOCKS: one header block, then goal blocks. A goal block carries a
# category label and the three DISTINCT elements — goal_text (the
# desired outcome), baseline_text (the currently supported
# understanding), indicators (observable developments, one per line)
# — plus the fields the existing machinery already reads (status,
# to_establish, generation, selection, selection_overrides), so
# question derivation, draft summaries, caseload indicators and the
# preservation logic keep working over blocks unchanged. Goal
# numbering is a RENDER-time derivation (position among goal
# blocks), never stored, so it cannot go stale under reorder.

HEADER_FIELDS = [
    # The letterhead facts sit at the very top of the delivered
    # document, above the Program line (founder exemplar 2026-12-11):
    # whether the person is conserved, and the date the plan was
    # written. They are header facts like every other field here —
    # captured, edited, proposed and fingerprinted the same way.
    ("conserved", "Conserved"),
    ("date_written", "Date written"),
    ("uci", "UCI #"),
    ("name", "Name"),
    ("dob", "D.O.B"),
    ("age", "Age"),
    ("email", "Email"),
    ("phone", "Phone"),
    ("parents", "Parent(s)/Guardian(s)"),
    ("address", "Address"),
    ("service_coordinator", "Service Coordinator"),
    ("service_coordinator_email", "Service Coordinator Email"),
]
HEADER_FIELD_KEYS = [k for k, _label in HEADER_FIELDS]
HEADER_FIELD_LABELS = dict(HEADER_FIELDS)

GOAL_ELEMENTS = ("goal", "baseline", "indicators")


def _block_base(title: str) -> dict:
    """The shared block shape: every key the legacy machinery reads
    from a section record, so a block flows through summaries,
    question derivation and rendering checks exactly as a section
    does."""
    return {"title": title, "purpose": "", "key_questions": [],
            "established": [], "historical": [], "preliminary": [],
            "changes": [], "to_establish": [], "generation": None,
            "edited_text": None,
            "selection": {"historical": [], "current": []},
            "selection_overrides": None, "status": "incomplete"}


def is_canonical(sections: list) -> bool:
    """Whether a stored sections list is a canonical block list
    (header/goal blocks) rather than legacy template sections."""
    return any(isinstance(b, dict) and b.get("kind") in ("header", "goal")
               for b in (sections or []))


def new_header_block() -> dict:
    block = _block_base("Document details")
    block["kind"] = "header"
    block["header_fields"] = {k: "" for k in HEADER_FIELD_KEYS}
    return block


def new_goal_block(category: str = "", goal_title: str = "") -> dict:
    block = _block_base(goal_title)
    block["kind"] = "goal"
    block["category"] = category or ""
    block["goal_title"] = goal_title or ""
    block["goal_text"] = ""
    block["baseline_text"] = ""
    block["baseline_pending"] = False
    block["indicators"] = []
    # Element provenance: `authored` = the reviewer wrote the element
    # directly; `proposal_applied` = the reviewer accepted a
    # discussion proposal into the element. Both are founder acts:
    # generation never overwrites an element either flag covers.
    # The dicts also carry the goal's TITLE (tracked under "title"):
    # the title is a first-class part of the goal — authored/edited
    # like the elements, proposed by population like the elements,
    # and preserved under regeneration like the elements — but it is
    # a label, not a completeness element, so it stays out of
    # GOAL_ELEMENTS and out of the status count.
    block["authored"] = {el: False for el in GOAL_ELEMENTS}
    block["authored"]["title"] = False
    block["proposal_applied"] = {el: False for el in GOAL_ELEMENTS}
    block["proposal_applied"]["title"] = False
    return block


def _element_filled(block: dict, element: str) -> bool:
    if element == "title":
        return bool((block.get("goal_title") or "").strip())
    if element == "goal":
        return bool((block.get("goal_text") or "").strip())
    if element == "baseline":
        return bool((block.get("baseline_text") or "").strip())
    return bool(block.get("indicators"))


def _element_protected(block: dict, element: str) -> bool:
    return bool((block.get("authored") or {}).get(element)
                or (block.get("proposal_applied") or {}).get(element))


def canonical_block_status(block: dict) -> str:
    """A block's population status, derived from its substantive
    content — the same three states the legacy sections use, so
    summaries and caseload indicators read blocks unchanged."""
    if block.get("kind") == "header":
        values = [(block.get("header_fields") or {}).get(k, "")
                  for k in HEADER_FIELD_KEYS]
        filled = sum(1 for v in values if (v or "").strip())
        if filled == len(values):
            return "complete"
        return "preliminary-only" if filled else "incomplete"
    filled = sum(1 for el in GOAL_ELEMENTS if _element_filled(block, el))
    if filled == len(GOAL_ELEMENTS):
        return "complete"
    return "preliminary-only" if filled else "incomplete"


def canonical_to_establish(block: dict) -> list:
    if block.get("kind") == "header":
        fields = block.get("header_fields") or {}
        return [f"Header field: {label}"
                for k, label in HEADER_FIELDS
                if not (fields.get(k) or "").strip()]
    name = block.get("goal_title") or "this goal"
    items = []
    if not _element_filled(block, "title"):
        items.append(
            "A short descriptive title for this goal — the heading "
            "the delivered document carries for it.")
    if not _element_filled(block, "goal"):
        items.append(f"The goal statement (desired outcome) for “{name}”.")
    if not _element_filled(block, "baseline"):
        items.append(
            f"The baseline (current abilities, circumstances and "
            f"support needs) for “{name}” — or an explicit statement "
            f"of what remains to be assessed.")
    elif block.get("baseline_pending"):
        items.append(
            f"The baseline for “{name}” is marked assessment-pending: "
            f"the assessment it names is still outstanding.")
    if not _element_filled(block, "indicators"):
        items.append(f"Observable progress indicators for “{name}”.")
    return items


def refresh_canonical_block(block: dict) -> dict:
    """Recompute a block's derived status and to-establish list from
    its substantive content. Called after every mutation so the
    stored record the machinery reads is never stale."""
    block["status"] = canonical_block_status(block)
    block["to_establish"] = canonical_to_establish(block)
    return block


def scaffold_canonical_document(service: str, inputs: list) -> tuple[list, dict]:
    """The canonical writing scaffold (founder direction 2026-12-10
    §VII step 3): the header block with every field empty and
    editable, and ZERO goal blocks — categories and goals arise from
    the individual, never from a template. Deterministic: no model
    call, no dispatch evaluation; questions derive from the header
    gaps exactly as the machinery derives them."""
    header = refresh_canonical_block(new_header_block())
    sections = [header]
    return sections, build_questions(sections, inputs)


# --- substantive fingerprint (review standing) ----------------------------------

def substantive_document(sections: list) -> list:
    """The COMPLETE SUBSTANTIVE document, and nothing else — the
    serialization the review-standing fingerprint covers (founder
    determination 2026-12-10 §I).

    Canonical model: header field values in canonical order; then per
    goal block, in document order: category, goal title, goal text,
    baseline text, the baseline-pending flag, and the indicators in
    order. Block ORDER is substantive (it is the document's order).

    Legacy model: per section, in order: title and the substantive
    line content (the four line-lists and the reviewer's edited
    text).

    EXCLUDED, always: selection manifests and overrides, generation
    records, statuses, to-establish lists, questions, timestamps,
    origin, restriction/resolution records, and everything about
    inputs or supporting material — a change confined to excluded
    material must not change review standing."""
    if is_canonical(sections):
        doc = []
        for b in sections:
            if b.get("kind") == "header":
                fields = b.get("header_fields") or {}
                doc.append(["header",
                            [fields.get(k, "") for k in HEADER_FIELD_KEYS]])
            elif b.get("kind") == "goal":
                doc.append(["goal", b.get("category", ""),
                            b.get("goal_title", ""),
                            b.get("goal_text", ""),
                            b.get("baseline_text", ""),
                            bool(b.get("baseline_pending")),
                            list(b.get("indicators", []))])
        return doc
    return [["section", s.get("title", ""),
             list(s.get("established", [])), list(s.get("historical", [])),
             list(s.get("preliminary", [])), list(s.get("changes", [])),
             s.get("edited_text")] for s in (sections or [])]


def substantive_fingerprint(sections: list) -> str:
    """sha256 over the canonical serialization of the substantive
    document (see substantive_document). Two documents with the same
    substantive content — whatever their metadata, manifests or
    generation history — share a fingerprint."""
    payload = json.dumps(substantive_document(sections),
                         ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


# --- canonical population ---------------------------------------------------------

GOAL_PROMPT = """You are helping prepare one goal of an Individual Service Plan (ISP) for a person, for their {service} plan. Work ONLY from the material below — never invent facts, abilities, risks, preferences, people or plans that are not in it.

The material has been privacy-washed: names and identifying details appear as opaque tokens in double brackets, marked WASH_REF with a class such as person_name. Each distinct token stands for one specific person, place or detail. Keep every token EXACTLY as written when you use material containing it — never shorten, alter, translate or guess what a token stands for, and never replace a token with a name.

Goal category: {category}
Goal title: {goal_title}

HISTORICAL MATERIAL (previous ISP and prior-period records — this is history, NOT current observation):
{historical}

CURRENT MATERIAL (recent observations and notes):
{current}

Write the elements of this goal as tagged lines, one element per line:
[TITLE] a short descriptive title for this goal — a label drawn from the goal's own content in the material, never a new fact (include this line ONLY if the goal title above is (untitled); a goal that already has a title keeps it)
[GOAL] the desired developmental or functional outcome, in one line
[BASELINE] a line describing the person's CURRENT abilities, circumstances, observed limitations or support requirements (repeat the tag for several lines if needed)
[INDICATOR] one observable or measurable development by which movement toward the goal can be recognised (one line per indicator)

Rules: a [BASELINE] line must be supported by the CURRENT material — never present historical material as if it were current, and never turn a proposed outcome into an established ability. Keep names, numbers, times and levels of support exactly as written — never upgrade or downgrade a level of support. If the supplied material establishes nothing for an element, write NO line for that element — an element with no basis stays empty rather than being invented. If the material contains nothing about this goal at all, reply with exactly: INSUFFICIENT"""


_GOAL_TAG_RE = re.compile(
    r"^\s*(?:[-*•]\s*)?\[(TITLE|GOAL|BASELINE|INDICATOR)\]\s*[:\-]?\s*(.+)$")


#: Bare refusal values: an element line whose entire value is a
#: negation token is the model declining to fill that element — the
#: degenerate form of the INSUFFICIENT reply the population prompt
#: demands when the material establishes nothing (observed live
#: 2026-12-11: tagged lines whose values were the bare word "NO"
#: were stored as a baseline of "NO"). Such a line carries no
#: content and is dropped at parse, so a reply made entirely of
#: them yields no elements, exactly as an INSUFFICIENT reply does.
#: Scoped to this parse path, where the INSUFFICIENT contract
#: applies: a value with any substance beyond the token itself
#: (e.g. the sentence "None observed") is content and is kept.
_BARE_REFUSAL_VALUES = frozenset({
    "no", "none", "n/a", "na", "insufficient", "not applicable",
    "nothing",
})


def _is_bare_refusal(value: str) -> bool:
    return value.strip().strip(".!").strip().lower() in _BARE_REFUSAL_VALUES


def parse_goal_elements(text: str) -> dict:
    """Parse a canonical population reply into its elements: title
    lines, goal lines, baseline lines, indicator lines. Untagged
    lines are ignored — only the governed element tags carry
    content. Element lines whose entire value is a bare refusal
    token (see _BARE_REFUSAL_VALUES) are dropped as no-content."""
    out = {"title": [], "goal": [], "baseline": [], "indicators": []}
    key = {"TITLE": "title", "GOAL": "goal", "BASELINE": "baseline",
           "INDICATOR": "indicators"}
    for line in (text or "").splitlines():
        m = _GOAL_TAG_RE.match(line)
        if m and m.group(2).strip():
            value = m.group(2).strip()
            if _is_bare_refusal(value):
                continue
            out[key[m.group(1)]].append(value)
    return out


def _goal_pseudo_section(block: dict) -> dict:
    """The selection-facing shape of a goal block: select_material
    reads title/purpose/key_questions, exactly as for a template
    section."""
    return {
        "title": block.get("goal_title") or block.get("category") or "Goal",
        "purpose": (
            "the goal (desired outcome), the baseline (current "
            "abilities, circumstances, observed limitations and "
            "support requirements) and observable progress indicators "
            "for this goal"),
        "key_questions": [],
    }


def goal_block_selection(block: dict, prev_sections: dict, chunks: list,
                         prev_sources: Optional[dict] = None) -> dict:
    """The deterministic selection manifest for a goal block (the
    same selection machinery, at block granularity)."""
    _h, _c, meta = select_material(
        _goal_pseudo_section(block), prev_sections, chunks,
        prev_sources=prev_sources,
        overrides=block.get("selection_overrides"))
    return meta["selection"]


def prepare_goal_block(service: str, block: dict, prev_sections: dict,
                       chunks: list, generate: Callable[[str], str],
                       prev_sources: Optional[dict] = None) -> dict:
    """Populate ONE goal block's empty, unprotected elements — and
    its title, under the same rule — from the selected washed
    material, through the caller's governed generate callable — the
    canonical analogue of prepare_section.

    Preservation discipline (the #649 standard, at element
    granularity): an element that already holds content — generated,
    reviewer-authored, or applied from an accepted proposal — is
    NEVER re-rolled or overwritten; only empty, unprotected elements
    are candidates, and a block whose candidates are all settled is
    returned without any model call. An assessment-pending baseline
    is founder-set content and is likewise never filled over.
    Nothing is invented: an element with no basis in the material
    stays empty and the block's to-establish list says so."""
    block["selection"] = goal_block_selection(
        block, prev_sections, chunks, prev_sources=prev_sources)
    fill = [el for el in GOAL_ELEMENTS
            if not _element_filled(block, el)
            and not _element_protected(block, el)]
    if block.get("baseline_pending") and "baseline" in fill:
        fill.remove("baseline")
    # The title is populated under the same discipline as the
    # elements: only when it is empty and unprotected. A title that
    # already holds content — founder-authored, proposal-applied or
    # previously populated — is never re-rolled (the #649 standard).
    title_fill = (not _element_filled(block, "title")
                  and not _element_protected(block, "title"))
    if not fill and not title_fill:
        return refresh_canonical_block(block)
    pseudo = _goal_pseudo_section(block)
    hist_text, cur_text, _meta = select_material(
        pseudo, prev_sections, chunks, prev_sources=prev_sources,
        overrides=block.get("selection_overrides"))
    if not hist_text.strip() and not cur_text.strip():
        return refresh_canonical_block(block)
    prompt = GOAL_PROMPT.format(
        service=service, category=block.get("category") or "(none)",
        goal_title=block.get("goal_title") or "(untitled)",
        historical=hist_text or "(none supplied)",
        current=cur_text or "(none supplied)")
    try:
        text = generate(prompt)
    except Exception as exc:  # failure isolation, as prepare_section:
        # the block keeps whatever it held and the failure is recorded.
        block["generation"] = {"error": f"{type(exc).__name__}: {exc}"}
        refresh_canonical_block(block)
        if block["status"] != "complete":
            block["to_establish"] = [
                "Model call failed for this goal — retry this goal to "
                "try again."] + block["to_establish"]
        return block
    parsed = parse_goal_elements(text)
    # Guards, adapted to the elements: the existence guard drops
    # goal/baseline lines asserting the goal's own subject where the
    # material never mentions it; the provenance guard arbitrates
    # baseline lines — a baseline line whose content sits almost
    # entirely in the HISTORICAL material is history, and history may
    # inform a baseline only FRAMED as history, so it is kept with
    # the framing stated, never presented as current observation.
    dropped = 0
    for lines in (parsed["goal"], parsed["baseline"]):
        holder = {"established": lines}
        dropped += existence_guard(holder, pseudo, hist_text, cur_text)
        lines[:] = holder["established"]
    pg = {"established": list(parsed["baseline"]), "historical": []}
    retagged = provenance_guard(pg, hist_text, cur_text)
    baseline_lines = pg["established"] + [
        f"From the previous plan: {ln}" for ln in pg["historical"]]
    if title_fill and parsed["title"]:
        block["goal_title"] = parsed["title"][0]
        block["title"] = block["goal_title"]
    if "goal" in fill and parsed["goal"]:
        block["goal_text"] = " ".join(parsed["goal"])
    if "baseline" in fill and baseline_lines:
        block["baseline_text"] = " ".join(baseline_lines)
    if "indicators" in fill and parsed["indicators"]:
        block["indicators"] = list(parsed["indicators"])
    block["generation"] = {"provenance_guard_retagged": retagged,
                           "existence_guard_dropped": dropped,
                           "canonical_population": True}
    return refresh_canonical_block(block)


# --- rendering --------------------------------------------------------------------

def render_draft(label: str, service: str, sections: list, questions: dict,
                 inputs: list, *, model_note: str = "") -> str:
    """Render the working draft as Markdown. ``label`` is the founder's
    own project label, applied here at render time — it never enters a
    model prompt. Section text is whatever the caller passes (washed for
    storage; restored for the founder's own view/export)."""
    lines = [
        f"# ISP Working Draft — {label} — {service}",
        "",
        f"Prepared {datetime.date.today().isoformat()} · "
        "WORKING DRAFT — preliminary, for professional review; not a final plan."
        + (f" {model_note}" if model_note else ""),
        "",
        "How to read this draft: **ESTABLISHED** = supported by current "
        "inputs. **HISTORICAL** = from the previous ISP or prior-period "
        "records, framed as history — NOT current observation. "
        "**PRELIMINARY** = interpretation, requires confirmation. "
        "**INCOMPLETE** = no supplied basis; nothing has been invented to "
        "fill the section.",
        "",
        "Inputs used: " + ("; ".join(
            f"{e['filename']} ({e['input_type']}, {e['period']}, "
            f"{'historical' if e['historical'] else 'current'})"
            for e in inputs) or "(none)"),
        "",
    ]
    for s in sections:
        lines.append(f"## {s['title']}")
        lines.append("")
        if s.get("edited_text") is not None:
            lines.append(s["edited_text"])
            lines.append("")
            lines.append("*(Section edited by the reviewer — edited text "
                         "replaces the generated content above.)*")
            lines.append("")
            continue
        if s["status"] == "incomplete":
            lines.append("**INCOMPLETE** — no supplied material establishes "
                         "this section; it has been left incomplete rather "
                         "than filled.")
            lines.append("")
            lines.append("**To establish:**")
            lines += [f"- {it}" for it in s["to_establish"]]
            lines.append("")
            continue
        if s["established"]:
            lines.append("**Established (current material):**")
            lines += [f"- {x}" for x in s["established"]]
            lines.append("")
        if s["historical"]:
            lines.append("**Historical (previous ISP / prior period — not "
                         "current observation):**")
            lines += [f"- {x}" for x in s["historical"]]
            lines.append("")
        if s["preliminary"]:
            lines.append("**Preliminary — interpretation, requires "
                         "confirmation:**")
            lines += [f"- {x}" for x in s["preliminary"]]
            lines.append("")
        for ch in s["changes"]:
            lines.append(f"> **Changes from baseline:** {ch}")
        if s["changes"]:
            lines.append("")
        if s["status"] == "preliminary-only":
            lines.append("**To establish (to move beyond preliminary):**")
            lines += [f"- {it}" for it in s["to_establish"]]
            lines.append("")
    lines.append("## Consultation questions arising from this draft")
    lines.append("")
    lines.append("### Questions for coaches")
    lines += [f"- {q}" for q in questions["coaches"]] or ["- (none)"]
    lines.append("")
    lines.append("### Questions for the client")
    lines += [f"- {q}" for q in questions["client"]] or ["- (none)"]
    lines.append("")
    return "\n".join(lines)


# --- the delivered document's letterhead --------------------------------------
#
# The Cali Project logo is a constant of the DELIVERED document
# (founder direction 2026-12-11 20:52 PT: "make sure the header and
# logo are also on it"): program branding, not per-client data. It
# is never washed, tokenized or stored per project, and it is no
# part of the substantive document — the review-standing fingerprint
# never sees it. It renders from the bundled asset at export time,
# embedded as a data URI so the standalone delivered files (the
# markdown and the HTML alike) carry the image itself and display
# it wherever they are opened.

_ASSET_DIR = Path(__file__).resolve().parent / "assets"
CALI_PROJECT_LOGO_PATH = _ASSET_DIR / "cali_project_logo.jpg"
_LOGO_DATA_URI: Optional[str] = None


def cali_project_logo_data_uri() -> str:
    """The bundled Cali Project logo as a data URI (read once)."""
    global _LOGO_DATA_URI
    if _LOGO_DATA_URI is None:
        raw = CALI_PROJECT_LOGO_PATH.read_bytes()
        _LOGO_DATA_URI = ("data:image/jpeg;base64,"
                          + base64.b64encode(raw).decode("ascii"))
    return _LOGO_DATA_URI


def cali_project_logo_line() -> str:
    """The logo as a markdown image line — the one image line the
    canonical renderer emits, and the one md_to_html turns into a
    right-aligned <img>: the letterhead position in the founder's
    original (right side at the top, above the Program line)."""
    return f"![The Cali Project]({cali_project_logo_data_uri()})"


def render_canonical(service: str, sections: list) -> str:
    """Render the canonical ISP document — the professional artifact
    ONLY (founder direction 2026-12-10 §VI): the supplied example's
    structure and visual organization, and none of the working
    environment's apparatus (no banner, no legend, no inputs list, no
    provenance groupings, no to-establish lists, no questions).

    The document opens with its letterhead: the Conserved line and
    the Date written line (header facts, rendered only when they
    carry a value, like every header line), then the Cali Project
    logo, then the Program line. Header lines render only when they
    carry a value; goal numbering is derived here from position
    among goal blocks, continuous across category boundaries; a
    category heading renders when the category changes in document
    order. An element with no content renders nothing —
    incompleteness lives in the working environment, not in the
    exported document. Text is whatever the caller passes (washed
    for storage; restored for the founder's export)."""
    header = next((b for b in sections if b.get("kind") == "header"), None)
    fields = (header or {}).get("header_fields") or {}

    def val(key: str) -> str:
        return (fields.get(key) or "").strip()

    lines = []
    if val("conserved"):
        lines.append(f"Conserved {val('conserved')}")
    if val("date_written"):
        # Indented under the Conserved line, as in the original.
        lines.append(f"  Date written {val('date_written')}")
    lines.append(cali_project_logo_line())
    lines.append(f"Program {service}")
    if val("uci"):
        lines.append(f"UCI # {val('uci')}")
    lines.append("")
    # The name line carries Name, D.O.B and Age together, in the
    # exemplar's own arrangement (founder exemplar 2026-12-11,
    # superseding the Dec-10 direction's dash notation): the three
    # labelled parts in order, space-separated, each present only
    # when it carries a value.
    name_parts = []
    if val("name"):
        name_parts.append(f"Name {val('name')}")
    if val("dob"):
        name_parts.append(f"D.O.B {val('dob')}")
    if val("age"):
        name_parts.append(f"Age {val('age')}")
    if name_parts:
        lines.append("  ".join(name_parts))
    if val("email"):
        lines.append(f"Email {val('email')}")
    if val("phone"):
        lines.append(f"Phone {val('phone')}")
    lines.append("")
    if val("parents"):
        lines.append(f"Mother and Father {val('parents')}")
    if val("address"):
        lines.append(f"Address: {val('address')}")
    if val("service_coordinator"):
        lines.append(f"Service Coordinator {val('service_coordinator')}")
    if val("service_coordinator_email"):
        lines.append(f"Email: {val('service_coordinator_email')}")
    lines.append("")
    lines.append(f"{service} Goals")
    number = 0
    current_category: Optional[str] = None
    for block in sections:
        if block.get("kind") != "goal":
            continue
        number += 1
        category = (block.get("category") or "").strip()
        if category != current_category:
            current_category = category
            lines.append("")
            if category:
                lines.append(f"## {category}")
                lines.append("")
        goal_title = (block.get("goal_title") or "").strip()
        if goal_title:
            lines.append(f"### Goal {number}: {goal_title}")
        else:
            # No dangling colon for an untitled goal: the heading is
            # the number alone, and the missing title is the working
            # environment's to-establish item, not the artifact's.
            lines.append(f"### Goal {number}")
        lines.append("")
        if (block.get("goal_text") or "").strip():
            lines.append(f"Goal: {block['goal_text'].strip()}")
            lines.append("")
        if (block.get("baseline_text") or "").strip():
            lines.append(f"Baseline: {block['baseline_text'].strip()}")
            lines.append("")
        indicators = [i.strip() for i in block.get("indicators", [])
                      if (i or "").strip()]
        if indicators:
            lines.append("Progress Indicators:")
            lines.extend(indicators)
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


#: A markdown image line carrying an embedded data URI — the only
#: image shape the canonical renderer emits (the letterhead logo).
#: The character classes exclude quotes and angle brackets, so a
#: match is safe to place in an attribute unescaped. An image line
#: pointing anywhere else (an external reference in washed draft
#: text) does NOT match and stays literal text: the converter never
#: fetches, and no new load behaviour appears in the legacy draft.
_MD_IMAGE_RE = re.compile(
    r"^!\[([^\]]*)\]\((data:image/[A-Za-z0-9.+-]+;base64,"
    r"[A-Za-z0-9+/=]+)\)$")


def md_to_html(md: str, title: str) -> str:
    out, in_list = [], False
    for raw in md.splitlines():
        line = raw.strip()
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            item = html.escape(line[2:])
            item = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", item)
            out.append(f"<li>{item}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if not line:
            continue
        img = _MD_IMAGE_RE.match(line)
        if img:
            # The letterhead position: right side at the top of the
            # page, above the Program line that follows it.
            out.append(
                '<p style="text-align: right;">'
                f'<img src="{img.group(2)}" '
                f'alt="{html.escape(img.group(1))}" '
                'style="max-width: 180px; height: auto;"></p>')
            continue
        esc = html.escape(line)
        esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc)
        if line.startswith("### "):
            out.append(f"<h3>{esc[4:]}</h3>")
        elif line.startswith("## "):
            out.append(f"<h2>{esc[3:]}</h2>")
        elif line.startswith("# "):
            out.append(f"<h1>{esc[2:]}</h1>")
        elif line.startswith("> "):
            out.append(f"<blockquote>{esc[2:]}</blockquote>")
        else:
            out.append(f"<p>{esc}</p>")
    if in_list:
        out.append("</ul>")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>body {{ font-family: system-ui, sans-serif; margin: 2rem; max-width: 900px; }}
blockquote {{ background: #eef6ee; padding: .5rem .75rem; margin-left: 0; }}</style>
</head><body>{''.join(out)}</body></html>"""
