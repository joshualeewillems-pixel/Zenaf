"""Glue between the docgen workspace and the shared washing capability.

The capability (``local_ai/washing/capability.py``) is the single entry
discipline and is used exactly as designed: callers present material +
destination and receive a WashRelease or a WashRefusal — never a
partial send.

Destination classification (a deliberate, documented choice): the
capture wash is classified ``local`` — its release is into the
founder's own account store, which is the wash's destination at
capture time. The later model-facing disclosures (discussion,
population) never touch originals: they are built only from the
released washed payloads and ride the app's execution-policy-governed
LLM adapter, the same governed channel the council itself uses.

Token maps are document-scoped (the capability's discipline): each
uploaded input, each founder discussion message and each saved edit is
washed under its OWN map. The maps live only in the server-side store;
this module serializes them for that store and restores text across a
project's maps (each token belongs to exactly one map; restoration
applies each map's string rebind in turn and then accounts for any
token-shaped string no map resolved — left untouched, never guessed).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from ..washing.capability import WashRefusal, WashRelease, WashRequest, wash
from ..washing.tokens import WASH_TOKEN_RE, OpaqueTokenMap

CAPTURE_DESTINATION = "local"


@dataclass(frozen=True)
class CaptureResult:
    status: str  # "washed" | "refused"
    payload: Optional[str]  # washed text; None when refused
    token_map: Optional[OpaqueTokenMap]  # server-side only; None when refused
    trace: dict  # counts/classes only — safe to show the founder
    refusal_reasons: tuple[str, ...] = ()


def wash_capture(text: str) -> CaptureResult:
    """Wash one piece of material at capture. Fail-closed: a refusal
    carries reasons and NO payload."""
    outcome = wash(WashRequest(
        material=text or "",
        destination=CAPTURE_DESTINATION,
        pseudonymize=True,
    ))
    if isinstance(outcome, WashRefusal):
        return CaptureResult(
            status="refused",
            payload=None,
            token_map=None,
            trace=outcome.trace.to_dict(),
            refusal_reasons=tuple(outcome.reasons),
        )
    assert isinstance(outcome, WashRelease)
    return CaptureResult(
        status="washed",
        payload=outcome.payload,
        token_map=outcome.token_map,
        trace=outcome.trace.to_dict(),
        refusal_reasons=(),
    )


# --- token map persistence (server-side store only) --------------------------

def serialize_map(token_map: Optional[OpaqueTokenMap]) -> Optional[dict]:
    """Serialize a token map for the server-side store. The serialized
    form contains originals — it is store-internal material, never sent
    to a client or a model (the routes expose only trace counts)."""
    if token_map is None:
        return None
    entries = []
    for token, (original, class_name) in sorted(token_map._by_token.items()):
        entries.append({
            "token": token,
            "original": original,
            "class": class_name,
            "occurrences": list(token_map._occurrences.get(token, [])),
        })
    return {"entries": entries, "tokens_sent": sorted(token_map.tokens_sent)}


def deserialize_map(data: Optional[dict]) -> Optional[OpaqueTokenMap]:
    if not data:
        return None
    token_map = OpaqueTokenMap()
    for entry in data.get("entries", []):
        token_map.adopt(entry["token"], entry["original"], entry["class"])
        occurrences = entry.get("occurrences") or []
        if occurrences:
            # adopt() registers identity only; occurrence records (each
            # occurrence's own surface form) are restored alongside so
            # occurrence-aware restore keeps working after a reload.
            token_map._occurrences[entry["token"]] = list(occurrences)
    sent = data.get("tokens_sent")
    if sent:
        token_map.tokens_sent = frozenset(sent)
    return token_map


# --- restoration across a project's maps --------------------------------------

def restore_across_maps(text: str, maps: Sequence[OpaqueTokenMap]) -> tuple[str, tuple[str, ...]]:
    """Restore originals into text that may carry tokens from several
    document-scoped maps. Returns (restored_text, unresolved_tokens):
    token-shaped strings no map resolved are left exactly as they are
    and reported — never guessed or partially restored."""
    out = text or ""
    for m in maps:
        if m is not None and len(m):
            out = m.rebind(out).text
    # findall returns (class, hex) groups; rebuild the full token strings.
    leftover = tuple(sorted({f"[[WASH_REF:{cls}:{hexpart}]]"
                             for cls, hexpart in WASH_TOKEN_RE.findall(out)}))
    return out, leftover
