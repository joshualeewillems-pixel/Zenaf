"""Native character development (N1) — the authorial intake surface.

POST /development/corrections — record an authorial act (correction,
development) over a character the caller authors. An explicit act is
its own verdict (service R-1): its material operations apply in the
same operation and the resulting perspective material is carried
into that character's subsequent encounters with the author.
POST /development/acts/{act_id}/confirm — confirm a pending
(derived/ambiguous) act so its operations apply.
GET  /development/pending — the caller's acts awaiting confirmation.
GET  /development/characters/{character_id}/standing — the author's
own view of what stands for a character: carried material, the
carriage block as it would render on the author's next turn, the
current character-state identity, the adopted-but-uncarried
audit list, and the full developmental history (acts joined with
their verdicts, all perspective material including replaced and
retired rows, and expression links).

This router is the developmental loop's ONLY intake. Nothing here —
and nothing anywhere — infers authorship or correction from an
ordinary conversation turn: an act exists only because an
authenticated author recorded one here, under their own session
identity. The author identity comes from the session, never from
the request body.

Provenance discipline: this surface writes CHARACTER development
only (reach is fixed server-side to ``character_development``). It
never touches visitor understanding (personality/signals) or
relationship material (narrative threads), and it never writes the
canonical character records — development lives in its own store
and reaches a turn only as an additive, revisable-standing block.

Shipped dark: every endpoint answers 404 while
``ZENAF_NATIVE_DEVELOPMENT`` is off (the default everywhere), so
with the flag off the surface is indistinguishable from absent and
no store is opened.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.routes.auth_routes import get_current_user
from local_ai.council.archetypes import get_archetype, stock_archetype_ids
from local_ai.development import native_development_enabled
from local_ai.development.service import AuthorshipError, DevelopmentService

router = APIRouter(prefix="/development", tags=["development"])

_VERBATIM_MAX = 4000
_OP_BODY_MAX = 2000
_OPS_MAX = 32
_OP_KINDS = ("add", "replace", "revise", "retire")


def _service() -> DevelopmentService:
    return DevelopmentService()


def _uid(current_user: dict) -> str | None:
    return (current_user or {}).get("id") or (current_user or {}).get("user_id")


def _require_enabled() -> None:
    if not native_development_enabled():
        raise HTTPException(status_code=404, detail="Not found.")


def _require_user(current_user: dict) -> str:
    user_id = _uid(current_user)
    if not user_id:
        raise HTTPException(status_code=401, detail="Sign in to author development.")
    return user_id


def _check_character(character_id: str) -> str:
    character_id = (character_id or "").strip().lower()
    if get_archetype(character_id) is None or character_id not in stock_archetype_ids():
        raise HTTPException(status_code=422, detail=f"Unknown character: {character_id!r}")
    return character_id


class CorrectionOp(BaseModel):
    op: str = Field(max_length=16)
    body: str | None = Field(default=None, max_length=_OP_BODY_MAX)
    material_id: str | None = Field(default=None, max_length=128)
    fidelity_class: str | None = Field(default=None, max_length=64)
    carriage_disposition: str | None = Field(default=None, max_length=64)


class CorrectionBody(BaseModel):
    character_id: str = Field(max_length=32)
    # The act in the author's own words — the provenance verbatim.
    verbatim: str = Field(min_length=1, max_length=_VERBATIM_MAX)
    ops: list[CorrectionOp] = Field(default_factory=list, max_length=_OPS_MAX)
    kind: str = Field(default="correction", max_length=32)
    # Derived/ambiguous interpretations are recorded pending and take
    # effect only on the author's confirmation; explicit corrections
    # (the default) are their own verdict.
    derived: bool = False
    occasion_ref: str | None = Field(default=None, max_length=256)
    targets: list[dict[str, Any]] | None = None


def _validate_ops(body: CorrectionBody) -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []
    for raw in body.ops:
        kind = (raw.op or "").strip().lower()
        if kind not in _OP_KINDS:
            raise HTTPException(status_code=422, detail=f"Unknown op: {raw.op!r}")
        op: dict[str, Any] = {"op": kind}
        if kind in ("add", "replace", "revise"):
            text = (raw.body or "").strip()
            if not text:
                raise HTTPException(
                    status_code=422, detail=f"Op {kind!r} requires a body."
                )
            op["body"] = text
        if kind in ("replace", "revise", "retire"):
            material_id = (raw.material_id or "").strip()
            if not material_id:
                raise HTTPException(
                    status_code=422, detail=f"Op {kind!r} requires a material_id."
                )
            op["material_id"] = material_id
        if raw.fidelity_class:
            op["fidelity_class"] = raw.fidelity_class
        if raw.carriage_disposition:
            op["carriage_disposition"] = raw.carriage_disposition
        ops.append(op)
    return ops


@router.post("/corrections")
def record_correction(
    body: CorrectionBody,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Record one authorial act over a character the caller authors."""
    _require_enabled()
    author_id = _require_user(current_user)
    character_id = _check_character(body.character_id)
    verbatim = body.verbatim.strip()
    if not verbatim:
        raise HTTPException(status_code=422, detail="verbatim is empty.")
    ops = _validate_ops(body)
    try:
        out = _service().record_correction(
            author_id=author_id,
            character_id=character_id,
            verbatim=verbatim,
            ops=ops,
            reach="character_development",
            surface="api",
            kind=(body.kind or "correction").strip() or "correction",
            targets=body.targets,
            occasion_ref=body.occasion_ref,
            derived=body.derived,
        )
    except AuthorshipError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"act": out["act"], "verdict": out["verdict"]}


@router.get("/pending")
def list_pending(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """The caller's derived/ambiguous acts awaiting confirmation."""
    _require_enabled()
    author_id = _require_user(current_user)
    return {"pending": _service().pending_confirmations(author_id)}


@router.post("/acts/{act_id}/confirm")
def confirm_act(
    act_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Confirm one of the caller's pending acts: its ops apply and
    its verdict record is written, by the author's act."""
    _require_enabled()
    author_id = _require_user(current_user)
    try:
        out = _service().confirm_act(act_id=act_id, author_id=author_id)
    except AuthorshipError as exc:
        # Another author's act (or a nonexistent one): not found —
        # existence is not leaked across authors.
        raise HTTPException(status_code=404, detail="No such pending act.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"act": out["act"], "verdict": out["verdict"]}


@router.get("/characters/{character_id}/standing")
def character_standing(
    character_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """The author's own standing view for one character they author:
    authority facts, carried material, the carriage block exactly as
    it would render on the author's next turn with this character,
    the current character-state identity, and adopted-but-uncarried
    material (the loud audit — never a silent veto)."""
    _require_enabled()
    author_id = _require_user(current_user)
    character_id = _check_character(character_id)
    svc = _service()
    if not svc.is_author(user_id=author_id, character_id=character_id):
        raise HTTPException(
            status_code=403,
            detail=f"account does not author character {character_id!r}",
        )
    block, material_ids, state_id = svc.carriage_block(
        character_id=character_id, author_id=author_id
    )
    history = svc.development_history(
        character_id=character_id, author_id=author_id
    )
    return {
        "character_id": character_id,
        "authority": svc.authority_facts(
            user_id=author_id, character_id=character_id
        ),
        "current_state_id": state_id,
        "carriage_block": block,
        "carried_material_ids": material_ids,
        "carried_material": svc.store.carried_material(
            character_id, author_id=author_id
        ),
        "uncarried_adopted": svc.uncarried_adopted(
            character_id=character_id, author_id=author_id
        ),
        "history": history["history"],
        "material_history": history["material_history"],
        "expression_links": history["expression_links"],
    }
