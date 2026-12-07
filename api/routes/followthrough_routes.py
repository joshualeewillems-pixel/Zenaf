"""Follow-through engine API — watchers, nudges, commitments, growth states.

Authenticated throughout. ``GET /followthrough/nudges`` is the feed the future
today-aggregate consumes; its response schema is the stable integration
contract — keep it backward compatible.

Endpoints:
  GET    /followthrough/nudges                        ranked live nudges
  POST   /followthrough/nudges/{id}/ack                acknowledge a nudge
  POST   /followthrough/nudges/{id}/snooze            snooze a nudge {until}
  POST   /followthrough/commitments                   capture a commitment
  GET    /followthrough/commitments                    list commitments
  PATCH  /followthrough/commitments/{id}/link          link to a task {task_id}
  PATCH  /followthrough/commitments/{id}               set status {status}
  GET    /followthrough/entities/{type}/{id}/growth    read growth state
  PATCH  /followthrough/entities/{type}/{id}/growth    set growth state {state}
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.routes.auth_routes import get_current_user
from local_ai.followthrough.service import FollowthroughService
from local_ai.followthrough.store import FollowthroughStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/followthrough", tags=["followthrough"])


def _svc() -> FollowthroughService:
    return FollowthroughService(FollowthroughStore())


def _conversation_store():
    """The conversation store the invitation machinery lives in
    (the same default store the conversation routes construct).
    A module-level seam so tests can substitute a tmp store."""
    from local_ai.conversation.store import ConversationStore

    return ConversationStore()


def _ripen_invitations(svc: FollowthroughService, user_id: str, nudges) -> None:
    """Stage 2 §2 nudge→invitation joint (Domain 1 D6): ripen the
    just-computed feed into invitations through the existing
    invitation function. Failure-isolated like the other two §2
    joints — a ripening failure is logged and never breaks the
    feed response; the feed's own failures still surface as 500
    before this runs."""
    try:
        svc.ripen_nudge_invitations(
            user_id, _conversation_store(), nudges=nudges
        )
    except Exception:  # noqa: BLE001 — joint failure never breaks the feed
        logger.exception("nudge→invitation: ripening failed for feed fetch")


def _reconcile_invitations(svc: FollowthroughService, user_id: str) -> None:
    """Closing half of the nudge→invitation joint: after a nudge is
    acked or snoozed, expire any ripened invitation whose seat has
    no live nudge left, so closing the matter in the feed also
    closes its invitation. Failure-isolated exactly like ripening —
    a reconciliation failure is logged and never breaks the ack or
    snooze response."""
    try:
        svc.reconcile_nudge_invitations(user_id, _conversation_store())
    except Exception:  # noqa: BLE001 — joint failure never breaks the route
        logger.exception("nudge→invitation: reconciliation failed")


def _uid(user: dict) -> str:
    return user["id"]


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=500, detail="follow-through error")


# -- request models -----------------------------------------------------------


class SnoozeBody(BaseModel):
    until: str = Field(..., description="ISO timestamp; must be in the future")


class CommitmentBody(BaseModel):
    text: str
    source_quote: str | None = None


class LinkBody(BaseModel):
    task_id: str


class CommitmentStatusBody(BaseModel):
    status: str = Field(..., description="open | done | dismissed")


class GrowthBody(BaseModel):
    state: str | None = Field(
        None, description="seed | sprout | sapling | bloom | fruit, or null to clear"
    )


# -- nudges -------------------------------------------------------------------


@router.get("/nudges")
def get_nudges(user: dict = Depends(get_current_user)):
    """The live nudge feed.

    NOTE: GET is not entirely read-only (W3 §2.1, U-D1 RULED). The
    compute persists genuinely new nudges (nudge-once dedup) and
    auto-resolves nudges whose condition cleared — those writes are
    the engine's normal operation, not side effects of the read. The
    RENDER step itself performs no writes: condition wording is
    recomputed from current state at feed time, and provenance is
    resolved from the frozen approved proposal, never re-recorded.

    Stage 2 §2 (Domain 1 D6): fetching the feed also ripens its
    live nudges into invitations — one pending invitation per
    implicated seat in the skeleton conversation, through the
    conversation store's existing create-or-refresh function (see
    ``FollowthroughService.ripen_nudge_invitations``). Ripening is
    failure-isolated: it never changes this response or its errors.
    """
    try:
        svc = _svc()
        nudges = svc.compute_nudges(_uid(user))
    except Exception as exc:  # noqa: BLE001 — thin translation layer
        raise _http(exc)
    _ripen_invitations(svc, _uid(user), nudges)
    return {"nudges": nudges}


@router.post("/nudges/{nudge_id}/ack")
def ack_nudge(nudge_id: str, user: dict = Depends(get_current_user)):
    try:
        svc = _svc()
        out = svc.ack_nudge(_uid(user), nudge_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc)
    # The ack closes the matter: a ripened invitation for it must
    # not stay standing (see _reconcile_invitations).
    _reconcile_invitations(svc, _uid(user))
    return out


@router.post("/nudges/{nudge_id}/snooze")
def snooze_nudge(
    nudge_id: str, body: SnoozeBody, user: dict = Depends(get_current_user)
):
    try:
        svc = _svc()
        out = svc.snooze_nudge(_uid(user), nudge_id, body.until)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc)
    # A snooze suppresses the nudge for its window; its invitation
    # is suppressed with it and re-ripens only if the nudge returns.
    _reconcile_invitations(svc, _uid(user))
    return out


# -- commitments ---------------------------------------------------------------


@router.post("/commitments")
def create_commitment(body: CommitmentBody, user: dict = Depends(get_current_user)):
    try:
        return _svc().create_commitment(_uid(user), body.text, body.source_quote)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc)


@router.get("/commitments")
def list_commitments(
    status: str | None = None, user: dict = Depends(get_current_user)
):
    try:
        if status and status not in ("open", "done", "dismissed"):
            raise ValueError(f"unknown status {status!r}")
        return {"commitments": _svc().list_commitments(_uid(user), status)}
    except Exception as exc:  # noqa: BLE001
        raise _http(exc)


@router.patch("/commitments/{commitment_id}/link")
def link_commitment(
    commitment_id: str, body: LinkBody, user: dict = Depends(get_current_user)
):
    try:
        return _svc().link_commitment(_uid(user), commitment_id, body.task_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc)


@router.patch("/commitments/{commitment_id}")
def set_commitment_status(
    commitment_id: str,
    body: CommitmentStatusBody,
    user: dict = Depends(get_current_user),
):
    try:
        return _svc().set_commitment_status(_uid(user), commitment_id, body.status)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc)


# -- growth states --------------------------------------------------------------


@router.get("/entities/{entity_type}/{entity_id}/growth")
def get_growth(
    entity_type: str, entity_id: str, user: dict = Depends(get_current_user)
):
    try:
        return _svc().get_growth_state(_uid(user), entity_type, entity_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc)


@router.patch("/entities/{entity_type}/{entity_id}/growth")
def set_growth(
    entity_type: str,
    entity_id: str,
    body: GrowthBody,
    user: dict = Depends(get_current_user),
):
    try:
        return _svc().set_growth_state(_uid(user), entity_type, entity_id, body.state)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc)
