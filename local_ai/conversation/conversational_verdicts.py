"""A6 conversational verdicts — a visitor's spoken verdict,
executed through the governed review mechanism.

Founder ruling (2026-12-07, A6): "Explicit conversational
verdicts and contextual confirmation controls may execute the
same existing governed verdict mechanism. The verdict must have
an identifiable referent, explicit intent and applicable
authority. Ambiguous assent does not establish material. ...
Do not introduce new administrative participation requirements
or manufacture verdicts from ordinary conversational rapport."

This module is the execution path that ruling authorizes, built
to the Palace tails' discipline (closed vocabularies, contiguous
phrase matching on the visitor's own words — ``visitor_settles``
is the house precedent):

- INTENT comes from a closed set of verdict phrases, every one
  carrying an object ("keep it", "drop the note", "leave that
  open"). Bare assent — "yes", "sounds good", "ok", general
  positivity — matches nothing and executes nothing.
- The REFERENT must resolve to exactly one pending proposal in
  the existing review lifecycle (readings, diagnoses, notes, and
  the other kinds ``review.apply_verdict`` already governs —
  never a new kind), by content quotation, by a named kind with
  a unique candidate, or by being the one proposal this
  conversation itself carries (its payload records this
  conversation — the noting proposals a seat authors into the
  talk). Anything else resolves nothing.
- AUTHORITY is structural: candidates are enumerated for the
  turn's own user only, so a verdict can only ever land on the
  speaker's own proposals.
- A hedged or interrogative verdict ("I think I'd keep that
  note?", "maybe drop it") never executes on the spot. It arms
  a one-turn confirmation: if the visitor's next message in the
  conversation is a plain confirmation, the armed verdict
  executes; anything else lets it lapse. The same confirmation
  executes a verdict the SEAT reflected back as a direct
  disposition question ("Shall I keep that note?" → "Yes.").
  A bare "yes" with nothing armed or reflected is rapport and
  executes nothing.
- Execution is ``review.apply_verdict`` itself — the same
  transitions and the same verdict log the review UI writes —
  with the conversational provenance (conversation + turn)
  recorded on the log row. There is no parallel path.

Detection is deliberately conservative: when in doubt, it is
not a verdict. A missed verdict costs the visitor one restated
sentence; a manufactured one would violate the ruling.

The executor is injected into ConversationService by the routes
(the noting writer's pattern — the service never imports the
narrative package); it is consulted at the request tail and is
fully failure-isolated: a verdict failure never breaks a turn.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

_WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)?")
_SENTENCE_RE = re.compile(r"[^.!?…]+(?:[.!?…]+|$)")

# ---------------------------------------------------------------------------
# Closed vocabularies
# ---------------------------------------------------------------------------

#: Kind nouns a visitor can name, mapped to review item kinds.
#: "proposal" is generic — it names no kind.
_KIND_NOUNS: dict[str, str | None] = {
    "note": "note",
    "reading": "reading",
    "diagnosis": "diagnosis",
    "change": "change",
    "fitting": "fitting",
    "correspondence": "correspondence",
    "proposal": None,
}

_OBJECTS: tuple[tuple[str, ...], ...] = (
    ("it",),
    ("that",),
    ("this",),
) + tuple(("the", noun) for noun in _KIND_NOUNS)

_ACCEPT_VERBS = ("accept", "keep")
_REJECT_VERBS = ("drop", "reject", "dismiss", "decline")


def _verb_phrases(verbs: tuple[str, ...]) -> list[tuple[tuple[str, ...], str | None]]:
    out: list[tuple[tuple[str, ...], str | None]] = []
    for verb in verbs:
        for obj in _OBJECTS:
            named = _KIND_NOUNS[obj[1]] if len(obj) == 2 else None
            out.append(((verb, *obj), named))
    return out


#: (phrase, named kind or None) per verdict side. Unresolve is
#: matched before accept: "keep it open" contains "keep it" and
#: must not read as an acceptance.
_PHRASES: dict[str, list[tuple[tuple[str, ...], str | None]]] = {
    "unresolved": [
        (("leave", "it", "open"), None),
        (("leave", "that", "open"), None),
        (("leave", "it", "unresolved"), None),
        (("leave", "that", "unresolved"), None),
        (("leave", "it", "for", "now"), None),
        (("leave", "that", "for", "now"), None),
        (("keep", "it", "open"), None),
        (("keep", "that", "open"), None),
    ]
    + [
        (("leave", "the", noun, "open"), _KIND_NOUNS[noun])
        for noun in _KIND_NOUNS
    ]
    + [
        (("keep", "the", noun, "open"), _KIND_NOUNS[noun])
        for noun in _KIND_NOUNS
    ],
    "accepted": _verb_phrases(_ACCEPT_VERBS),
    "rejected": _verb_phrases(_REJECT_VERBS)
    + [
        (("let", "it", "go"), None),
        (("let", "that", "go"), None),
        (("cut", "it", "back"), None),
        (("cut", "that", "back"), None),
        (("cut", "this", "back"), None),
    ]
    + [(("let", "the", noun, "go"), _KIND_NOUNS[noun]) for noun in _KIND_NOUNS],
}

#: Every token that can start a verdict phrase — the cheap
#: pre-filter that keeps ordinary turns away from the store.
_LEXICON_TOKENS = frozenset(
    phrase[0] for phrases in _PHRASES.values() for phrase, _ in phrases
)

_NEGATION_TOKENS = frozenset(
    {"not", "don't", "dont", "never", "won't", "wont", "can't", "cant", "cannot"}
)

_HEDGE_TOKENS = frozenset({"maybe", "perhaps", "probably", "might"})
_HEDGE_BIGRAMS = frozenset(
    {
        ("i", "think"),
        ("i", "guess"),
        ("not", "sure"),
        ("you", "should"),
        ("you", "could"),
        ("shall", "i"),
        ("should", "i"),
        ("should", "we"),
    }
)

#: Whole-message confirmations. These execute ONLY against an
#: armed or seat-reflected verdict; on their own they are
#: rapport and execute nothing.
_CONFIRMATIONS = frozenset(
    {
        "yes",
        "yeah",
        "yep",
        "yes please",
        "yes do it",
        "do it",
        "go ahead",
        "confirmed",
        "that's right",
        "that is right",
        "please do",
        "ok yes",
        "yes ok",
    }
)

#: Whole-message declines of an armed/reflected verdict: the
#: arm lapses, nothing executes.
_DECLINES = frozenset(
    {"no", "nope", "not that", "never mind", "nevermind", "forget it"}
)


# ---------------------------------------------------------------------------
# Text machinery
# ---------------------------------------------------------------------------


def _tokens(text: str) -> list[str]:
    return _WORD_RE.findall((text or "").lower())


@dataclass(frozen=True)
class _Sentence:
    tokens: list[str]
    terminator: str  # ".", "!", "?", "…", or "" at end of text
    clauses: list[list[str]]


def _parse(text: str) -> list[_Sentence]:
    """Sentences, each with its clauses.

    Sentences split on terminal punctuation; clauses split
    further on commas/semicolons and the token "but", so a
    negation scopes to the clause it stands in ("Don't keep it,
    drop it" negates the keep, not the drop).
    """
    out: list[_Sentence] = []
    for match in _SENTENCE_RE.finditer((text or "").lower()):
        raw = match.group(0)
        terminator = ""
        for ch in reversed(raw.strip()):
            if ch in ".!?…":
                terminator = ch
                break
        clauses: list[list[str]] = []
        for piece in re.split(r"[,;]", raw):
            toks: list[str] = []
            for tok in _tokens(piece):
                if tok == "but" and toks:
                    clauses.append(toks)
                    toks = []
                    continue
                toks.append(tok)
            if toks:
                clauses.append(toks)
        out.append(
            _Sentence(tokens=_tokens(raw), terminator=terminator, clauses=clauses)
        )
    return out


def _sentence_tokens(text: str) -> list[tuple[list[str], str]]:
    return [(s.tokens, s.terminator) for s in _parse(text)]


@dataclass(frozen=True)
class _Match:
    verdict: str
    named_kind: str | None
    start: int
    end: int


#: Tokens that, standing immediately after a phrase ending in
#: a demonstrative, show the demonstrative was a complementizer
#: opening a clause, not the verdict's object: "I accept that
#: you're trying", "I accept it was my fault" match nothing.
_CLAUSE_STARTERS = frozenset(
    {
        "you", "you're", "he", "she", "they", "we", "i", "it",
        "there", "this", "that", "was", "is", "were", "are",
        "had", "has",
    }
)


def _clause_matches(tokens: list[str]) -> list[_Match]:
    """Verdict-phrase matches in one clause, conservatively
    filtered:

    - longest match wins: a match strictly contained in
      another is dropped, so "keep it open" reads as the
      unresolve phrase it contains whole, never also as the
      acceptance "keep it";
    - a match preceded in its clause by a negation token is
      dropped — "don't keep it" is not an acceptance, and it
      is not converted into a rejection either: when in doubt,
      it is not a verdict;
    - a phrase ending in a demonstrative whose next token
      opens a clause is dropped (the complementizer guard in
      ``_CLAUSE_STARTERS``), as is the rapport idiom
      "keep it up".
    """
    found: list[_Match] = []
    for verdict in ("unresolved", "accepted", "rejected"):
        for phrase, named in _PHRASES[verdict]:
            n = len(phrase)
            for start in range(0, len(tokens) - n + 1):
                if tuple(tokens[start : start + n]) == phrase:
                    found.append(_Match(verdict, named, start, start + n))
    maximal = [
        m
        for m in found
        if not any(
            other is not m
            and other.start <= m.start
            and m.end <= other.end
            and (other.start, other.end) != (m.start, m.end)
            for other in found
        )
    ]
    out: list[_Match] = []
    for m in maximal:
        if any(tok in _NEGATION_TOKENS for tok in tokens[: m.start]):
            continue
        if m.end < len(tokens):
            following = tokens[m.end]
            last = tokens[m.end - 1]
            if last in ("it", "that", "this") and following in _CLAUSE_STARTERS:
                continue
            if (last, following) == ("it", "up") and tokens[m.start] == "keep":
                continue
        out.append(m)
    return out


def _sentence_hedged(tokens: list[str], terminator: str) -> bool:
    if terminator == "?":
        return True
    if tokens and tokens[0] == "if":
        return True
    if any(tok in _HEDGE_TOKENS for tok in tokens):
        return True
    bigrams = set(zip(tokens, tokens[1:]))
    return bool(bigrams & _HEDGE_BIGRAMS)


@dataclass(frozen=True)
class _Intent:
    verdict: str
    named_kind: str | None
    hedged: bool


def _message_intent(text: str) -> _Intent | None:
    """The message's verdict intent, or None.

    Surviving matches must agree on one verdict side across the
    whole message; disagreement is ambiguity, and ambiguity is
    not a verdict.
    """
    sentences = _parse(text)
    matches: list[tuple[_Match, int]] = []
    for s_idx, sentence in enumerate(sentences):
        for clause in sentence.clauses:
            for m in _clause_matches(clause):
                matches.append((m, s_idx))
    if not matches:
        return None
    sides = {m.verdict for m, _ in matches}
    if len(sides) != 1:
        return None
    first, s_idx = matches[0]
    named = next((m.named_kind for m, _ in matches if m.named_kind), None)
    sentence = sentences[s_idx]
    return _Intent(
        verdict=first.verdict,
        named_kind=named,
        hedged=_sentence_hedged(sentence.tokens, sentence.terminator),
    )


# ---------------------------------------------------------------------------
# Referent resolution
# ---------------------------------------------------------------------------


def _flatten_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        out: list[str] = []
        for v in value.values():
            out.extend(_flatten_strings(v))
        return out
    if isinstance(value, (list, tuple)):
        out = []
        for v in value:
            out.extend(_flatten_strings(v))
        return out
    return []


def _item_texts(item: Any) -> list[str]:
    payload = item.payload or {}
    if item.item_kind == "note":
        return [
            str(payload.get("statement") or ""),
            str(payload.get("evidence_quote") or ""),
        ]
    if item.item_kind == "diagnosis":
        return [str(payload.get("project_title") or ""), str(item.title or "")]
    if item.item_kind == "reading":
        return [str(item.title or "")] + _flatten_strings(payload.get("reading"))
    return [str(item.title or "")]


def _contains_run(tokens: list[str], run: tuple[str, ...]) -> bool:
    n = len(run)
    if n == 0 or len(tokens) < n:
        return False
    return any(
        tuple(tokens[i : i + n]) == run for i in range(0, len(tokens) - n + 1)
    )


def _content_match(
    message_tokens: list[str], candidates: list[Any]
) -> Any | None:
    """The one candidate the message quotes or names, if any.

    A match is a run of >= 4 consecutive words from the
    proposal's own text appearing in the message, the proposal's
    full title (>= 3 words) appearing, or — for a diagnosis —
    its project's title appearing. Two candidates matching is
    ambiguity, and ambiguity resolves nothing.
    """
    matched: list[Any] = []
    for item in candidates:
        hit = False
        for text in _item_texts(item):
            toks = _tokens(text)
            if len(toks) >= 4:
                windows = {
                    tuple(toks[i : i + 4]) for i in range(0, len(toks) - 3)
                }
                if any(_contains_run(message_tokens, w) for w in windows):
                    hit = True
                    break
            if len(toks) >= 3 and _contains_run(message_tokens, tuple(toks)):
                hit = True
                break
        if not hit and item.item_kind == "diagnosis":
            title_toks = tuple(
                _tokens(str((item.payload or {}).get("project_title") or ""))
            )
            if title_toks and _contains_run(message_tokens, title_toks):
                hit = True
        if hit:
            matched.append(item)
    if len(matched) == 1:
        return matched[0]
    return None


def _resolve_referent(
    message_tokens: list[str],
    candidates: list[Any],
    linked_ids: frozenset[str],
    named_kind: str | None,
) -> Any | None:
    """Resolve the intent's referent to exactly one candidate.

    Order: content quotation (strongest signal) → a named kind
    with a unique candidate (this conversation's first, then
    the visitor's whole queue) → the bare-object case, which
    requires this conversation to carry exactly one pending
    proposal. Anything else resolves nothing.
    """
    by_content = _content_match(message_tokens, candidates)
    if by_content is not None:
        return by_content
    if named_kind is not None:
        pool = [c for c in candidates if c.item_kind == named_kind]
        linked_pool = [c for c in pool if c.item_id in linked_ids]
        if len(linked_pool) == 1:
            return linked_pool[0]
        if len(pool) == 1:
            return pool[0]
        return None
    linked = [c for c in candidates if c.item_id in linked_ids]
    if len(linked) == 1:
        return linked[0]
    return None


@dataclass(frozen=True)
class Detection:
    """A resolved conversational verdict (not yet executed)."""

    item_id: str
    item_kind: str
    verdict: str  # accepted | rejected | unresolved
    hedged: bool


def detect_verdict(
    message: str,
    candidates: list[Any],
    linked_ids: frozenset[str],
) -> Detection | None:
    """Detect an explicit verdict in the visitor's message.

    ``candidates`` are the visitor's own pending review items
    (authority is structural — nothing else is ever passed);
    ``linked_ids`` are the item ids this conversation carries.
    Returns None whenever intent or referent falls short of the
    ruling's bar — which is most messages, by design.
    """
    intent = _message_intent(message)
    if intent is None or not candidates:
        return None
    item = _resolve_referent(
        _tokens(message), candidates, linked_ids, intent.named_kind
    )
    if item is None:
        return None
    return Detection(
        item_id=item.item_id,
        item_kind=item.item_kind,
        verdict=intent.verdict,
        hedged=intent.hedged,
    )


def _reflection_arm(
    previous_assistant_message: str | None,
    candidates: list[Any],
    linked_ids: frozenset[str],
) -> Detection | None:
    """The verdict a seat reflected back as a question, if any.

    Only the seat's closing sentence counts, only when it is a
    question, and only when it names exactly one verdict side
    about a uniquely resolvable referent ("Shall I keep that
    note?"). An either/or question ("keep it or drop it?")
    reflects no single verdict and arms nothing.
    """
    if not previous_assistant_message:
        return None
    sentences = _sentence_tokens(previous_assistant_message)
    if not sentences:
        return None
    toks, terminator = sentences[-1]
    if terminator != "?":
        return None
    matches = _clause_matches(toks)
    sides = {m.verdict for m in matches}
    if len(sides) != 1:
        return None
    named = next((m.named_kind for m in matches if m.named_kind), None)
    item = _resolve_referent(toks, candidates, linked_ids, named)
    if item is None:
        return None
    return Detection(
        item_id=item.item_id,
        item_kind=item.item_kind,
        verdict=sides.pop(),
        hedged=False,
    )


def _whole_message(text: str) -> str:
    return " ".join(_tokens(text))


# ---------------------------------------------------------------------------
# Executor (injected into the service; the Palace executor's pattern)
# ---------------------------------------------------------------------------

_MAX_ARMS = 512


@dataclass
class _Arm:
    item_id: str
    item_kind: str
    verdict: str


class ConversationalVerdictExecutor:
    """Executes conversational verdicts through review.apply_verdict.

    Lazy NarrativeStore, mirroring PalaceVerdictExecutor: built
    on first use, injectable for tests. Armed confirmations are
    held in memory, keyed by (user, conversation): an arm is
    conversational state, not record — it lives for exactly one
    following visitor message and is gone if the process
    restarts (a false negative only; the visitor can restate).
    The production factory returns a process-wide singleton
    because the routes rebuild the service per request and an
    arm must survive from one request to the next.
    """

    def __init__(self, store: Any = None) -> None:
        self._store = store
        self._arms: dict[tuple[str, str], _Arm] = {}

    def _narrative_store(self) -> Any:
        if self._store is None:
            from local_ai.narrative.store import NarrativeStore

            self._store = NarrativeStore()
        return self._store

    # -- internals -----------------------------------------------------------

    def _candidates_and_linked(
        self, user_id: str, conversation_id: str, archetype_id: str
    ) -> tuple[list[Any], frozenset[str]]:
        from local_ai.narrative import review

        store = self._narrative_store()
        items = review.pending_review_items(store, user_id)
        # Conversation-carried means the proposal's own payload
        # records this conversation — the noting proposals a
        # seat authors into the talk. The encounter thread's
        # ``birth`` item shares the thread but is the steward
        # queue's standing proposal FOR the thread, not a
        # proposal made into this conversation; counting it
        # would make every bare verdict in a noting conversation
        # unresolvable. It stays addressable by named kind and
        # by content quotation, like any other queued proposal.
        linked = frozenset(
            item.item_id
            for item in items
            if (item.payload or {}).get("conversation_id") == conversation_id
        )
        return items, linked

    def _execute(
        self,
        *,
        user_id: str,
        conversation_id: str,
        user_message_id: str,
        detection: Detection,
        via: str,
    ) -> dict[str, Any] | None:
        from local_ai.narrative import review

        try:
            review.apply_verdict(
                self._narrative_store(),
                user_id,
                detection.item_id,
                detection.verdict,
                provenance={
                    "source": "conversation",
                    "conversation_id": conversation_id,
                    "turn_message_id": user_message_id,
                    "via": via,
                },
            )
        except ValueError as exc:
            # No longer pending (decided elsewhere between the
            # arm and the confirmation, or between enumeration
            # and execution): nothing executes, by design.
            logger.info(
                "conversational verdict not executed (%s): %s",
                detection.item_id,
                exc,
            )
            return None
        return {
            "item_id": detection.item_id,
            "item_kind": detection.item_kind,
            "verdict": detection.verdict,
            "via": via,
        }

    # -- the turn hook ---------------------------------------------------------

    def process_turn(
        self,
        *,
        user_id: str,
        conversation_id: str,
        archetype_id: str,
        message: str,
        user_message_id: str,
        previous_assistant_message: str | None,
    ) -> dict[str, Any] | None:
        """Process one visitor message; execute at most one verdict.

        Returns the execution record {item_id, item_kind,
        verdict, via} when a verdict executed, else None. Fully
        failure-isolated: any failure logs and returns None —
        verdict bookkeeping never breaks a turn.
        """
        try:
            return self._process_turn(
                user_id=user_id,
                conversation_id=conversation_id,
                archetype_id=archetype_id,
                message=message,
                user_message_id=user_message_id,
                previous_assistant_message=previous_assistant_message,
            )
        except Exception:
            logger.exception(
                "conversational verdicts: processing failed; turn unaffected"
            )
            return None

    def _process_turn(
        self,
        *,
        user_id: str,
        conversation_id: str,
        archetype_id: str,
        message: str,
        user_message_id: str,
        previous_assistant_message: str | None,
    ) -> dict[str, Any] | None:
        key = (user_id, conversation_id)
        whole = _whole_message(message)

        if whole in _CONFIRMATIONS:
            arm = self._arms.pop(key, None)
            target: Detection | None = None
            if arm is not None:
                target = Detection(
                    item_id=arm.item_id,
                    item_kind=arm.item_kind,
                    verdict=arm.verdict,
                    hedged=False,
                )
            else:
                items, linked = self._candidates_and_linked(
                    user_id, conversation_id, archetype_id
                )
                if items:
                    target = _reflection_arm(
                        previous_assistant_message, items, linked
                    )
            if target is None:
                return None
            return self._execute(
                user_id=user_id,
                conversation_id=conversation_id,
                user_message_id=user_message_id,
                detection=target,
                via="confirmation",
            )
        if whole in _DECLINES:
            # A plain "no" to an armed/reflected verdict lets it
            # lapse; it is never itself a verdict.
            self._arms.pop(key, None)
            return None

        # Any other message consumes an outstanding arm: the
        # confirmation window is exactly one visitor message.
        self._arms.pop(key, None)

        tokens = _tokens(message)
        if not any(tok in _LEXICON_TOKENS for tok in tokens):
            return None
        items, linked = self._candidates_and_linked(
            user_id, conversation_id, archetype_id
        )
        if not items:
            return None
        detection = detect_verdict(message, items, linked)
        if detection is None:
            return None
        if detection.hedged:
            if len(self._arms) >= _MAX_ARMS:
                self._arms.pop(next(iter(self._arms)))
            self._arms[key] = _Arm(
                item_id=detection.item_id,
                item_kind=detection.item_kind,
                verdict=detection.verdict,
            )
            return None
        return self._execute(
            user_id=user_id,
            conversation_id=conversation_id,
            user_message_id=user_message_id,
            detection=detection,
            via="direct",
        )


_default_executor: ConversationalVerdictExecutor | None = None


def default_conversational_verdict_executor() -> ConversationalVerdictExecutor:
    """The production executor — a process-wide singleton, so
    armed confirmations survive the routes' per-request service
    construction (the Palace executors are stateless and need
    no such care; an arm is state)."""
    global _default_executor
    if _default_executor is None:
        _default_executor = ConversationalVerdictExecutor()
    return _default_executor
