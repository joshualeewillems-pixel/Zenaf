"""Project-scoped identity linking for the docgen workspace.

The washer's discipline is unchanged and stays upstream of this
module: it protects each name FORM as its own token and never
resolves identity (settled law — entity identity resolution and
exact textual restoration are different operations). What that
leaves open is the founder's live problem: one person's header form
("ROVEGNO, JACOB"), narrative form ("Jacob") and full form ("Jacob
Rovegno") arrive as DISTINCT person tokens across a project's
inputs, so every downstream reader — the discussion assistant
included — must treat them as possibly different people, and the
canonical header cannot be populated.

This module is the missing layer, and it is deliberately small:

- SUBJECT SCOPING (founder ruling 2026-12-11 16:48 PT: "The
  system should still be washing out the other names and not
  publicizing them but it shouldn't attribute who it's about to
  every name on there."): subject attribution belongs to ONE
  person only — the person the document is ABOUT, determined
  deterministically as the person whose full form appears in a
  plan document's header name field (the IPP/ISP header block's
  "Name: ROVEGNO, JACOB" line). Candidate generation is scoped
  to that person's fragment forms only. Every other person's
  forms produce no candidate, no card and no link record: they
  remain independent washed tokens exactly as the washer left
  them, and their restored names never render in the names
  surface. If no header name field can be determined for a
  project, no candidate is proposed at all.
- CANDIDATE DETECTION is deterministic and local (no model call;
  rendering it triggers no inference). Within one project it
  compares the person-name token forms across the project's washed
  inputs and proposes a link only when the match is UNAMBIGUOUS:
  a full form (given + surname, in either word order, the
  surname-first comma form included) anchors a group; a partial
  form (given name only, or surname only) joins the group only
  when exactly one full form in the project bears that given name
  or surname. Two people sharing a given name make the bare given
  name match two groups, so it attaches to neither and nothing is
  proposed for it. Of the groups this forms, only the SUBJECT's
  group is ever proposed (see above).
- A candidate changes NOTHING until the founder confirms it. The
  confirmation is a durable, project-scoped record in the docgen
  store (store.py's identity_links table); a dismissal is recorded
  the same way and the candidate is never proposed again.
- Only a CONFIRMED link has effects (service.py), and only the
  SUBJECT's link has them: the canonical header's name field may
  be populated from the subject link (the fill can only ever use
  the subject link), the discussion context states the subject
  link's equivalence in token terms, and the restored view
  renders the canonical name in the header. Wire payloads stay
  token-only — the equivalence fact names tokens, never
  identifiers.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

#: The washing capability's person class — the only token class
#: identity linking reads.
PERSON_CLASS = "person_name"

_HONORIFICS = {"mr", "mrs", "ms", "miss", "dr"}


def _words(form: str) -> list[str]:
    return [w for w in (form or "").replace(",", " ").split() if w]


def _strip_honorifics(words: list[str]) -> list[str]:
    out = list(words)
    while out and out[0].strip(".").casefold() in _HONORIFICS:
        out.pop(0)
    return out


def parse_name_form(form: str):
    """Parse one token's original form into a match key.

    Returns ``("full", given_key, surname_key)`` for a form carrying
    both a given name and a surname (either order — the
    surname-first comma form "ROVEGNO, JACOB" and the plain form
    "Jacob Rovegno" parse to the same key), ``("single", key)`` for
    a one-word form (a given name or a surname — which one is
    decided by what it matches, never assumed), or None for a form
    that carries neither (empty, punctuation only). Keys are
    casefolded; matching is over name words, never over raw
    strings, so case and word order cannot split one person."""
    text = " ".join((form or "").split()).strip(" .")
    if not text:
        return None
    if "," in text:
        surname_part, _, rest = text.partition(",")
        given_words = _strip_honorifics(_words(rest))
        surname_words = _strip_honorifics(_words(surname_part))
        if not given_words or not surname_words:
            return None
        return ("full", given_words[0].casefold(),
                " ".join(surname_words).casefold())
    words = _strip_honorifics(_words(text))
    if not words:
        return None
    if len(words) == 1:
        return ("single", words[0].casefold())
    return ("full", words[0].casefold(), words[-1].casefold())


def _display_word(word: str) -> str:
    """A name word as it should print in the canonical name: a word
    the source printed in one case throughout (the ALL-CAPS header
    form) is title-cased; a word with mixed case is the source's
    own rendering and is kept verbatim."""
    if word.isupper() or word.islower():
        return word.capitalize()
    return word


def canonical_name_for(forms: list[str]) -> str:
    """The proposed canonical name for a group of forms of one
    person: "Given Surname". A plain (non-comma) full form in the
    group is the person's name as the material itself writes it and
    is used verbatim; otherwise the name is composed from the
    surname-first form's parts. Deterministic — the same forms
    always propose the same name, at candidate time, at
    confirmation, and in the confirmed link's view."""
    parsed = [(f, parse_name_form(f)) for f in forms]
    for form, key in parsed:
        if key and key[0] == "full" and "," not in form:
            words = _strip_honorifics(_words(form))
            if len(words) >= 2:
                return (f"{_display_word(words[0])} "
                        f"{_display_word(words[-1])}")
    for form, key in parsed:
        if key and key[0] == "full":
            surname_part, _, rest = form.partition(",")
            given_words = _strip_honorifics(_words(rest))
            surname_words = _strip_honorifics(_words(surname_part))
            if given_words and surname_words:
                return (f"{_display_word(given_words[0])} "
                        f"{' '.join(_display_word(w) for w in surname_words)}")
    return ""


def parse_header_name_field(line: str):
    """The (given_key, surname_key) a header name-field line
    declares, or None.

    A name-field line is a labelled field whose label ends with
    the word "Name" ("Name:", "Consumer Name:", "Client Name:")
    and whose value parses as a FULL name form. Anything else —
    no colon, a different label, a value that is not a full form —
    is not a name field and declares nobody. This is the one place
    subject attribution is read from: the header block of a plan
    document (see determine_subject_key)."""
    if not line or ":" not in line:
        return None
    label, _, value = line.partition(":")
    label = " ".join(label.split()).casefold()
    if not label or len(label) > 40:
        return None
    if label != "name" and not label.endswith(" name"):
        return None
    parsed = parse_name_form(value)
    if parsed is not None and parsed[0] == "full":
        return (parsed[1], parsed[2])
    return None


def determine_subject_key(header_line_groups) -> tuple | None:
    """Determine the one person a project's documents are ABOUT.

    ``header_line_groups`` is one list of restored header-block
    lines per plan-document input of the project (the service
    reads them from the prev-isp inputs' header blocks — the
    IPP/ISP header block is where the subject is declared). The
    subject is determined only when every name field found across
    those header blocks names the SAME person: exactly one
    distinct full-form key. No name field anywhere, or name
    fields naming different people, determines nobody — and with
    no determined subject, no identity candidate is proposed for
    the project at all."""
    keys = set()
    for lines in header_line_groups:
        for line in lines:
            key = parse_header_name_field(line)
            if key is not None:
                keys.add(key)
    if len(keys) == 1:
        return next(iter(keys))
    return None


def key_of_forms(forms: list):
    """The (given_key, surname_key) group key a set of forms of
    one person belongs to, or None when the forms carry no single
    full form. A confirmed link's refs all belong to one group by
    construction, so this identifies WHICH person a stored link
    joins — the check every effect path applies to admit only the
    subject's link."""
    keys = set()
    for form in forms:
        parsed = parse_name_form(form)
        if parsed is not None and parsed[0] == "full":
            keys.add((parsed[1], parsed[2]))
    if len(keys) == 1:
        return next(iter(keys))
    return None


@dataclass
class Candidate:
    """One proposed identity link: the token references it would
    join, the forms the founder sees side by side, and the
    canonical name it would establish."""

    key: str
    canonical_name: str
    refs: list = field(default_factory=list)  # [{input_id, filename, token, form}]
    given: str = ""
    surname: str = ""

    def to_view(self) -> dict:
        return {"key": self.key, "canonical_name": self.canonical_name,
                "forms": [dict(r) for r in self.refs]}


def _candidate_key(given: str, surname: str, refs: list) -> str:
    payload = json.dumps(
        {"given": given, "surname": surname,
         "refs": sorted(f"{r['input_id']}|{r['token']}" for r in refs)},
        sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def detect_candidates(entries: list, linked_refs=frozenset(),
                      dismissed_keys=frozenset(), subject=None) -> list:
    """Propose identity-link candidates over one project's
    person-name token entries — for the project's SUBJECT only.

    ``entries`` is a list of ``{input_id, filename, token, form}``
    (one per person token in the project's washed inputs).
    ``linked_refs`` is the set of ``(input_id, token)`` pairs a
    confirmed link already joins — a resolved token is never
    proposed again. ``dismissed_keys`` is the set of candidate keys
    the founder has dismissed for this project. ``subject`` is the
    project's determined subject key (see determine_subject_key):
    only the subject's group can be proposed. With no determined
    subject (None), NOTHING is proposed — subject attribution is
    the licence for this surface to exist at all.

    The grouping rule (see the module docstring): full forms
    group by normalized (given, surname); a single-word form
    joins the one group it unambiguously matches on either axis
    (ambiguity is judged against EVERY full form in the project,
    bystanders included — a bare given name two people share
    attaches to neither); a group with at least two token
    references is a candidate. Bystander groups are formed only
    to judge that ambiguity; they are never returned."""
    if subject is None:
        return []
    groups: dict = {}
    singles: list = []
    for entry in entries:
        if (entry["input_id"], entry["token"]) in linked_refs:
            continue
        parsed = parse_name_form(entry["form"])
        if parsed is None:
            continue
        if parsed[0] == "full":
            groups.setdefault((parsed[1], parsed[2]), []).append(entry)
        else:
            singles.append((parsed[1], entry))
    for word, entry in singles:
        matches = [key for key in groups
                   if key[0] == word or key[1] == word
                   or key[1].split()[-1] == word]
        if len(matches) == 1:
            groups[matches[0]].append(entry)
    candidates = []
    for (given, surname), refs in groups.items():
        if (given, surname) != subject:
            continue
        if len(refs) < 2:
            continue
        refs = sorted(refs, key=lambda r: (r["filename"], r["form"],
                                           r["token"]))
        key = _candidate_key(given, surname, refs)
        if key in dismissed_keys:
            continue
        candidates.append(Candidate(
            key=key,
            canonical_name=canonical_name_for([r["form"] for r in refs]),
            refs=refs, given=given, surname=surname))
    candidates.sort(key=lambda c: c.canonical_name)
    return candidates
