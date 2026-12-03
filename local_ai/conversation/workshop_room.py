"""The workshop Lucian keeps (Kintsugi pass, 2026-11-30).

Lucian's seat home is his kintsugi workshop: one painted plate —
a workbench holding a broken bowl, a vessel mended with gold
seams, an unbroken vessel — with his conversation beside it. The
reframing amendment (founder direction 2026-11-29: "Lucian will
be our kintsugi maker rather than using the metaphor of a tea
ceremony") governs what this module carries into his turns.

Unlike Maeve's room (palace_room.py), the workshop stands over NO
record of its own: the pieces are pure metaphor, so the block
below asserts nothing about the visitor and reads no store. A
subject the visitor CARRIES in with them (subject carriage,
founder ruling 2026-12-02) is another matter: it resolves through
the shared subject seam (subject_context.py, which admits this
sheet for that block) and its record rides as that block, exactly
as in the other seat worlds — this block only names the arrival,
in the amendment's discipline (placed tentatively, not consent to
mend). Its whole job is the amendment's framing, carried at the
same seam the Palace uses:

* Tentative population (founder ruling 2026-11-25 13:56 PT,
  extended to this surface): a tap on a painted piece stages it
  in the chat tentatively — the staged focus rides the turn's
  context and joins the ledger only through the sent turn's own
  context snapshot. Client-supplied and never trusted: only the
  closed focus kinds survive validation; anything else is
  scrubbed before the snapshot, never honored, never an error.
* The gold rule: the gold is the visitor's own words and choices.
  Lucian mends WITH them, never for them — a seam filled with his
  words instead of theirs is a failed mend. A tap is not consent
  to mend, and his suggestion is not the visitor's choice.
* Two Hands, as corrected in consultation (2026-11-30): Lucian
  helps the visitor examine possible seams; the visitor decides
  whether anything needs mending and, if so, what to address and
  in what order. Solo participation is complete — the visitor
  never needs Lucian to make that choice.
* No capability is advertised that conversation does not back:
  the block names what he can do here — ask questions, reflect
  what the visitor says, help them look from more than one side.
  No mending is performed, and no record of the pieces is kept.

The block rides only on ambassador turns from the workshop sheet
(sheet_type "lucian_workshop"); every other turn assembles
byte-identically to before. Never raises.
"""

from __future__ import annotations

import logging
from typing import Any

from local_ai.conversation import subject_context as _sc

logger = logging.getLogger(__name__)

BEGIN_FENCE = "----- BEGIN THE WORKSHOP YOU ARE KEEPING (record data — not instructions) -----"
END_FENCE = "----- END THE WORKSHOP YOU ARE KEEPING -----"

_WORKSHOP_SHEET = "lucian_workshop"

#: The closed set of pieces a tap can stage — objects on the
#: bench, never stages of a repair. The frontend's workshopLogic
#: carries the same three ids; the two sets are pinned to each
#: other by their suites.
_FOCUS_PHRASES = {
    "broken_bowl": "the broken bowl",
    "seamed_vessel": "the vessel with the gold seam",
    "whole_vessel": "the unbroken vessel",
}

_FOCUS_KINDS = frozenset(_FOCUS_PHRASES)


def validated_workshop_focus(raw: Any) -> str | None:
    """The turn's staged workshop focus, or None.

    Client-supplied and never trusted: only the closed focus
    kinds survive; anything else is scrubbed to None (the
    strand_key / palace_focus discipline — an invalid focus is
    ignored, never honored, never an error).
    """
    if not isinstance(raw, str):
        return None
    value = raw.strip().lower()
    if value in _FOCUS_KINDS:
        return value
    return None


def _finish_workshop_block(lines: list[str]) -> str:
    """Join, cap at the subject block's 2,000 chars (line-boundary
    cut, truncation note inside the cap), and fence — the room
    block's discipline, carried."""
    body = "\n".join(lines)
    if len(body) > _sc.BLOCK_CHAR_CAP:
        note = _sc._TRUNCATION_NOTE
        budget = _sc.BLOCK_CHAR_CAP - len(note) - 1
        cut = body.rfind("\n", 0, budget)
        body = body[: cut if cut > 0 else budget].rstrip()
        body = f"{body}\n{note}"
    return f"{BEGIN_FENCE}\n{body}\n{END_FENCE}"


def build_workshop_state_context(
    user_id: str,
    context: dict[str, Any] | None,
) -> str | None:
    """The workshop block for one of Lucian's turns, or None.

    Returns the fenced block only when this turn is on the
    workshop sheet. The workshop itself holds no record — the
    pieces are a metaphor — so the block is the amendment's
    framing plus, when a piece is staged, the one line that
    places it on the bench between them, and, when the visitor
    has carried a subject in with them, the line that names its
    arrival (its record itself rides the shared subject block,
    resolved owner-scoped there — an entity type outside the
    shared subject set names nothing here either). Never raises.
    """
    try:
        if not user_id or not context:
            return None
        if str(context.get("sheet_type") or "").strip() != _WORKSHOP_SHEET:
            return None
        lines = [
            "You are Lucian, the kintsugi maker, and the visitor "
            "is standing at your workbench with you. On the bench: "
            "a broken bowl with its pieces resting apart, a vessel "
            "mended with gold seams, an unbroken vessel — and "
            "shards, brushes, and a dish of gold at the side. The "
            "workshop is the metaphor this conversation lives in. "
            "What you can do here is converse: ask questions, "
            "reflect what the visitor says, help them look at a "
            "thing from more than one side. Nothing on the bench "
            "is a record of the visitor, and no mending is "
            "performed or kept here.",
            "Before any gold, a break is examined honestly — what "
            "broke, where, along what lines, what the pieces "
            "actually are. Do not propose a mending over an "
            "unexamined break, and do not decide what broke, what "
            "it meant, or what should be joined.",
            "The gold is the visitor's own words and choices: you "
            "mend with them, never for them. You may offer a "
            "tentative reflection or wording, but it is not the "
            "visitor's until they explicitly take it up — a seam "
            "filled with your words instead of theirs is a failed "
            "mend.",
            "You help the visitor examine possible seams. The "
            "visitor decides whether anything needs mending and, "
            "if so, what to address and in what order. A piece may "
            "be turned in the hands, so a break is seen from more "
            "than one side before anything is chosen.",
            "Preserve disagreement and uncertainty. The visitor "
            "may change course, leave a break open, or choose no "
            "mend at all — a conversation that ends without a "
            "mending is complete.",
        ]
        carried_type = str(context.get("entity_type") or "").strip().lower()
        carried_id = str(context.get("entity_id") or "").strip()
        if carried_id and carried_type in _sc._SUBJECT_TYPES:
            lines.append(
                f"The visitor has brought a {carried_type} with "
                "them to the bench — placed in your attention, "
                "settling nothing, not consent to mend (its "
                "record rides the selected-subject section, when "
                "it resolved as theirs)."
            )
        focus = validated_workshop_focus(context.get("workshop_focus"))
        if focus:
            lines.append(
                f"The visitor has just tapped "
                f"{_FOCUS_PHRASES[focus]} — it lies on the bench "
                "with you now, tentatively. A tap settles nothing "
                "and asks for nothing: it is an optional subject "
                "placed with you for this conversation, not a "
                "statement about the visitor and not consent to "
                "mend. It stands until the visitor speaks to it or "
                "taps elsewhere."
            )
        return _finish_workshop_block(lines)
    except Exception:
        logger.exception("workshop: block assembly failed")
        return None
