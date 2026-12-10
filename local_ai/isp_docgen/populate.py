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

import datetime
import html
import re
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
