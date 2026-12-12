"""ISP Document Generator API — the founder's document workspace.

Upload -> washed at capture -> discuss -> generate (ILS/TDS formats)
-> review/edit -> export. Authenticated throughout; every project is
owner-scoped to the signed-in account.

Privacy shape (see local_ai/isp_docgen/__init__.py): no endpoint ever
returns a token map or any unwashed stored text (none is stored).
Founder-facing draft/message views are RESTORED server-side into the
founder's own session — his own document — while every model call the
service makes is built from washed payloads only.
"""
from __future__ import annotations

from typing import Optional

from fastapi import (APIRouter, Body, Depends, File, Form, HTTPException,
                    UploadFile)
from fastapi.responses import Response
from pydantic import BaseModel, Field

from api.routes.auth_routes import get_current_user
from local_ai.isp_docgen.service import DocGenError, DocGenService

router = APIRouter(prefix="/isp-docgen", tags=["isp-docgen"])


def _svc() -> DocGenService:
    return DocGenService()


def _uid(user: dict) -> str:
    uid = (user or {}).get("id") or (user or {}).get("user_id")
    if not uid:
        raise HTTPException(status_code=401, detail="Sign in to use the document generator.")
    return uid


def _http(exc: Exception) -> HTTPException:
    if isinstance(exc, DocGenError):
        return HTTPException(status_code=exc.status, detail=str(exc))
    return HTTPException(status_code=500, detail="document generator error")


class ProjectBody(BaseModel):
    label: str
    services: list[str] = Field(default_factory=list)


class ProviderConfigBody(BaseModel):
    # The docgen-scoped drafting configuration. The provider is the
    # one the founder's ruling names (validated in the service);
    # api_key is write-only — no response ever carries it back.
    provider: str = "anthropic"
    model: str = ""
    api_key: str = ""


@router.get("/provider-config")
def get_provider_config(current_user: dict = Depends(get_current_user)):
    """The account's docgen-scoped drafting configuration as a view:
    configured or not, provider, model, whether a key resolves and
    from which source (key_source: "docgen" | "account" | null),
    and the recorded founder clearance. Never the key."""
    try:
        return _svc().get_provider_config(_uid(current_user))
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.put("/provider-config")
def set_provider_config(body: ProviderConfigBody,
                        current_user: dict = Depends(get_current_user)):
    """Save the docgen-scoped drafting configuration. An API key
    entered here travels only in this request, is stored encrypted,
    and is never returned; the field is optional — with no
    docgen-specific key, the Anthropic key saved in the account
    carries the configuration. Saving records the founder clearance
    (his 2026-12-11 ruling) under which this workspace's washed
    material is cleared for dispatch to the configured target."""
    try:
        return _svc().set_provider_config(
            _uid(current_user), provider=body.provider,
            model=body.model, api_key=body.api_key)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.delete("/provider-config")
def clear_provider_config(current_user: dict = Depends(get_current_user)):
    """Remove the docgen-specific configuration row (its key +
    recorded clearance are deleted). The account's saved key is
    untouched: if one is saved, the configuration remains in force
    on it; otherwise docgen dispatch returns to the account
    adapter's behaviour."""
    try:
        return _svc().clear_provider_config(_uid(current_user))
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


class InputBody(BaseModel):
    filename: str = "pasted-text"
    input_type: str
    period: str = ""
    source: str = ""
    text: str
    # OPTIONAL override of the system-determined material restrictions
    # (local_only / no_external / no_training). Absent is the normal
    # flow: the system determines the input's restriction state itself
    # at capture (unknown provenance is never treated as cleared for
    # an external (cloud) model dispatch). Present only when the
    # founder chose to tighten or explicitly clear this material.
    restrictions: list[str] | None = None


class DiscussBody(BaseModel):
    message: str


class IdentityCandidateBody(BaseModel):
    # The candidate key the founder is deciding on. The service
    # re-derives the candidate from the project's current material
    # and matches by key — references are never taken from the
    # client.
    candidate_key: str


class GenerateBody(BaseModel):
    service: str


class EditSectionBody(BaseModel):
    text: str


class SelectionOverridesBody(BaseModel):
    exclude_input_ids: list[str] = Field(default_factory=list)
    include_input_ids: list[str] = Field(default_factory=list)


class ScaffoldBody(BaseModel):
    # "legacy" (the template-section scaffold, the established
    # default) or "canonical" (the canonical document skeleton:
    # header block + zero goal blocks).
    format: str = "legacy"


class AddGoalBody(BaseModel):
    category: str = ""
    goal_title: str


class UpdateGoalBody(BaseModel):
    category: Optional[str] = None
    goal_title: Optional[str] = None


class MoveGoalBody(BaseModel):
    new_index: int


class RenameCategoryBody(BaseModel):
    old: str
    new: str


class MoveCategoryBody(BaseModel):
    category: str
    direction: str  # 'up' | 'down'


class RemoveCategoryBody(BaseModel):
    category: str


class HeaderBody(BaseModel):
    fields: dict = Field(default_factory=dict)


class ElementBody(BaseModel):
    element: str  # 'goal' | 'baseline' | 'indicators'
    text: Optional[str] = None
    lines: Optional[list[str]] = None
    baseline_pending: Optional[bool] = None


@router.get("/projects")
def list_projects(current_user: dict = Depends(get_current_user)):
    try:
        return {"projects": _svc().list_projects(_uid(current_user))}
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects", status_code=201)
def create_project(body: ProjectBody,
                   current_user: dict = Depends(get_current_user)):
    try:
        return _svc().create_project(_uid(current_user), body.label, body.services)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.get("/projects/{project_id}")
def get_project(project_id: str, current_user: dict = Depends(get_current_user)):
    try:
        return _svc().get_project(_uid(current_user), project_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.delete("/projects/{project_id}")
def delete_project(project_id: str,
                   current_user: dict = Depends(get_current_user)):
    try:
        # The service result carries the signed deletion receipt
        # (counts and classes only — no project identifier in it).
        return _svc().delete_project(_uid(current_user), project_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/inputs", status_code=201)
def add_input(project_id: str, body: InputBody,
              current_user: dict = Depends(get_current_user)):
    """Upload one document. It is washed at capture by the shared
    washing capability; the original is not retained. A refused wash
    returns the input record with status 'refused' and the gate's
    reasons — the material goes nowhere."""
    try:
        return _svc().add_input(
            _uid(current_user), project_id, filename=body.filename,
            input_type=body.input_type, period=body.period,
            source=body.source, text=body.text,
            restrictions=body.restrictions)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/inputs/pdf", status_code=201)
async def add_input_pdf(project_id: str,
                        file: UploadFile = File(...),
                        input_type: str = Form(...),
                        period: str = Form(""),
                        source: str = Form(""),
                        restrictions: Optional[str] = Form(None),
                        current_user: dict = Depends(get_current_user)):
    """Upload one PDF document. Its text is extracted inside this
    server (in-process — no external OCR or document service), then
    washed at capture by the shared washing capability, exactly like
    pasted text. A PDF with no extractable text is refused cleanly
    and nothing is stored. ``restrictions`` is the same OPTIONAL
    restriction override as the text path, comma-separated; absent =
    the system's own determination at capture, present (even empty)
    = the founder's override with those constraints.

    Retention, stated precisely (ingress examination 2026-12-10;
    post-correction form, published after the correction was
    implemented and verified on the deployed system): original
    documents are never retained and never written to disk:
    uploads are processed entirely in the server's memory and
    only the washed text and its token map are stored."""
    # The request arrives through the ingress middleware's upload
    # gate (api/ingress.py): bounded concurrency, pre-parse size
    # refusal, in-memory spool.
    try:
        data = await file.read()
        attested = None
        if isinstance(restrictions, str):
            attested = [r.strip() for r in restrictions.split(",") if r.strip()]
        return _svc().add_input_pdf(
            _uid(current_user), project_id,
            filename=file.filename or "document.pdf",
            input_type=input_type, period=period, source=source,
            data=data, restrictions=attested)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.delete("/projects/{project_id}/inputs/{input_id}")
def delete_input(project_id: str, input_id: str,
                 current_user: dict = Depends(get_current_user)):
    try:
        _svc().delete_input(_uid(current_user), project_id, input_id)
        return {"input_id": input_id, "deleted": True}
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.get("/projects/{project_id}/inputs/{input_id}/restored")
def get_input_restored(project_id: str, input_id: str,
                       current_user: dict = Depends(get_current_user)):
    """One input's restored text for the project OWNER's own viewing:
    computed on request through the project's token-map restoration
    (the same discipline as drafts and exports) and never persisted —
    no copy is stored, the washed record is untouched, and nothing
    about the input's disclosure eligibility changes. The washed
    view remains the default; this serves an explicit per-input
    request in the owner's authenticated session only."""
    try:
        return _svc().get_input_restored(_uid(current_user), project_id,
                                         input_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.get("/projects/{project_id}/identity")
def get_identity(project_id: str,
                 current_user: dict = Depends(get_current_user)):
    """The project's identity state: candidates the system proposes
    (name forms that may be one person, awaiting the founder's
    decision) and the links he has confirmed. Detection is
    deterministic and local — reading this runs no model call."""
    try:
        return _svc().identity_view(_uid(current_user), project_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/identity/confirm")
def confirm_identity(project_id: str, body: IdentityCandidateBody,
                     current_user: dict = Depends(get_current_user)):
    """Confirm one identity candidate: the named forms are one
    person. The durable link is recorded (token references +
    provenance, no name stored), and the canonical header's name
    field — if still empty — is populated with the canonical
    name. Returns the project's updated identity state."""
    try:
        return _svc().confirm_identity_link(
            _uid(current_user), project_id, body.candidate_key)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/identity/dismiss")
def dismiss_identity(project_id: str, body: IdentityCandidateBody,
                     current_user: dict = Depends(get_current_user)):
    """Keep one candidate's forms separate, permanently for this
    project: the dismissal is recorded and the candidate is never
    proposed again. Nothing else changes."""
    try:
        return _svc().dismiss_identity_candidate(
            _uid(current_user), project_id, body.candidate_key)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.get("/projects/{project_id}/messages")
def list_messages(project_id: str,
                  current_user: dict = Depends(get_current_user)):
    try:
        return {"messages": _svc().list_messages(_uid(current_user), project_id)}
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/discuss")
def discuss(project_id: str, body: DiscussBody,
            current_user: dict = Depends(get_current_user)):
    """One discussion turn. The founder's message is washed at capture
    and STORED first (independent contribution capture): if the
    governed dispatch then refuses or no eligible resource exists,
    the contribution remains in the working packet and the response
    states the specific limitation with reply null — capture is never
    held hostage to inference availability. On a completed turn the
    model has seen washed material only and the reply is restored
    into the founder's own view. A model reply that comes back EMPTY
    (its thinking consumed the whole output budget) is a failed turn,
    not a message: nothing empty is stored, the response carries
    reply null with reply_failed true and the limitation, and the
    dispatch resolution is recorded marked as an empty reply."""
    try:
        return _svc().discuss(_uid(current_user), project_id, body.message)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/discuss/retry")
def retry_discussion(project_id: str,
                     current_user: dict = Depends(get_current_user)):
    """Re-run the reply for the founder's latest message when it
    stands unanswered (the retry behind the empty-reply failure
    surface). The message is NOT captured again — it already stands
    in the working packet; only the governed model turn runs again
    over the same history and material."""
    try:
        return _svc().retry_discussion(_uid(current_user), project_id)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/scaffold")
def scaffold_draft(project_id: str, service: str,
                   body: Optional[ScaffoldBody] = None,
                   current_user: dict = Depends(get_current_user)):
    """Create a draft WITHOUT inference: the deterministic writing
    scaffold (template sections, to-establish lists, selection
    manifests) so manual writing, pasting and editing are available
    from minute one, with or without material, with or without an
    eligible model. With body {"format": "canonical"} the scaffold
    is the canonical document skeleton (header block + zero goal
    blocks) instead. A no-op when a draft already exists — a
    scaffold never overwrites existing section content."""
    try:
        return _svc().scaffold_draft(
            _uid(current_user), project_id, service,
            canonical=bool(body and body.format == "canonical"))
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/goals", status_code=201)
def add_goal(project_id: str, service: str, body: AddGoalBody,
             current_user: dict = Depends(get_current_user)):
    """Append one goal block to a canonical draft (structure
    operation). The block starts empty; nothing is invented."""
    try:
        return _svc().add_goal(_uid(current_user), project_id, service,
                               body.category, body.goal_title)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.put("/projects/{project_id}/draft/{service}/blocks/{index}")
def update_goal(project_id: str, service: str, index: int,
                body: UpdateGoalBody,
                current_user: dict = Depends(get_current_user)):
    """Rename one goal block's category and/or title."""
    try:
        return _svc().update_goal(_uid(current_user), project_id, service,
                                  index, category=body.category,
                                  goal_title=body.goal_title)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.delete("/projects/{project_id}/draft/{service}/blocks/{index}")
def remove_goal(project_id: str, service: str, index: int,
                current_user: dict = Depends(get_current_user)):
    """Remove one goal block from a canonical draft."""
    try:
        return _svc().remove_goal(_uid(current_user), project_id, service,
                                  index)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/blocks/{index}/move")
def move_goal(project_id: str, service: str, index: int,
              body: MoveGoalBody,
              current_user: dict = Depends(get_current_user)):
    """Reorder one goal block to a new position (header stays first)."""
    try:
        return _svc().move_goal(_uid(current_user), project_id, service,
                                index, body.new_index)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/categories/rename")
def rename_category(project_id: str, service: str,
                    body: RenameCategoryBody,
                    current_user: dict = Depends(get_current_user)):
    """Rename a goal category across all its blocks."""
    try:
        return _svc().rename_category(_uid(current_user), project_id,
                                      service, body.old, body.new)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/categories/move")
def move_category(project_id: str, service: str, body: MoveCategoryBody,
                  current_user: dict = Depends(get_current_user)):
    """Move a whole category group one step up or down."""
    try:
        return _svc().move_category(_uid(current_user), project_id, service,
                                    body.category, body.direction)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/categories/remove")
def remove_category(project_id: str, service: str,
                    body: RemoveCategoryBody,
                    current_user: dict = Depends(get_current_user)):
    """Remove a category and its goal blocks (explicit founder act)."""
    try:
        return _svc().remove_category(_uid(current_user), project_id,
                                      service, body.category)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.put("/projects/{project_id}/draft/{service}/header")
def edit_header(project_id: str, service: str, body: HeaderBody,
                current_user: dict = Depends(get_current_user)):
    """Write canonical header field values. The founder supplies
    restored text; what is stored is its washed form."""
    try:
        return _svc().edit_header(_uid(current_user), project_id, service,
                                  body.fields)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.put("/projects/{project_id}/draft/{service}/blocks/{index}/element")
def edit_element(project_id: str, service: str, index: int,
                 body: ElementBody,
                 current_user: dict = Depends(get_current_user)):
    """Write ONE element (goal / baseline / indicators) of a goal
    block. The element becomes reviewer-authored and is protected
    from generation overwrite thereafter."""
    try:
        return _svc().edit_element(
            _uid(current_user), project_id, service, index, body.element,
            text=body.text, lines=body.lines,
            baseline_pending=body.baseline_pending)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/proposals/apply")
def apply_proposal(project_id: str, service: str,
                   body: dict = Body(...),
                   current_user: dict = Depends(get_current_user)):
    """Apply ONE discussion proposal the founder explicitly accepted.
    Header values arrive only through this path; applied elements
    are attributed and protected from generation overwrite. An
    unaccepted proposal is stored nowhere."""
    try:
        return _svc().apply_proposal(_uid(current_user), project_id,
                                     service, body)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/supersede")
def supersede_draft(project_id: str, service: str,
                    current_user: dict = Depends(get_current_user)):
    """Archive-and-supersede: preserve the legacy draft on its own
    record (viewable and exportable through the legacy renderer) and
    make the canonical document the working draft. Explicit founder
    action only; inputs, discussion and dispatch records are
    untouched."""
    try:
        return _svc().supersede_draft(_uid(current_user), project_id,
                                      service)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/reviewed")
def mark_reviewed(project_id: str, service: str,
                  current_user: dict = Depends(get_current_user)):
    """Record completed professional review of a draft — an attested
    fact entered by the founder's explicit action, distinct from the
    derivable readiness-for-review state."""
    try:
        return _svc().mark_reviewed(_uid(current_user), project_id, service)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.put("/projects/{project_id}/draft/{service}/sections/{section_index}/selection")
def set_selection_overrides(project_id: str, service: str, section_index: int,
                            body: SelectionOverridesBody,
                            current_user: dict = Depends(get_current_user)):
    """Record a section's optional material-selection overrides
    (exclude these inputs / include only these), consulted by the
    next generation or retry for that section. No overrides = the
    established selection, unchanged."""
    try:
        return _svc().set_selection_overrides(
            _uid(current_user), project_id, service, section_index,
            body.exclude_input_ids, body.include_input_ids)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/generate")
def generate(project_id: str, body: GenerateBody,
             current_user: dict = Depends(get_current_user)):
    """Populate a draft in the chosen format from the washed inputs.
    Sections without a supplied basis come back INCOMPLETE — nothing
    is manufactured."""
    try:
        return _svc().generate(_uid(current_user), project_id, body.service)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/sections/{section_index}/retry")
def retry_section(project_id: str, service: str, section_index: int,
                  current_user: dict = Depends(get_current_user)):
    """Regenerate ONE section of an existing draft (the retry path
    for a section whose model call failed), through the same governed
    dispatch as whole-document generation. Every other section is
    left untouched, and an edited section is never overwritten —
    retry on one is refused plainly."""
    try:
        return _svc().regenerate_section(_uid(current_user), project_id,
                                         service, section_index)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.get("/projects/{project_id}/draft/{service}")
def get_draft(project_id: str, service: str,
              current_user: dict = Depends(get_current_user)):
    try:
        return _svc().get_draft(_uid(current_user), project_id, service)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.put("/projects/{project_id}/draft/{service}/sections/{section_index}")
def edit_section(project_id: str, service: str, section_index: int,
                 body: EditSectionBody,
                 current_user: dict = Depends(get_current_user)):
    """Save a reviewer edit. The founder edits restored text; what is
    stored is its washed form."""
    try:
        return _svc().edit_section(_uid(current_user), project_id, service,
                                   section_index, body.text)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.get("/projects/{project_id}/export/{service}")
def export_document(project_id: str, service: str, format: str = "md",
                    current_user: dict = Depends(get_current_user)):
    """Download the founder's own document with identifiers
    restored into it. format: md/html = the working draft;
    canonical-md/canonical-html = the finished ISP in the
    canonical format (professional document only);
    archived-md/archived-html = the preserved pre-supersession
    legacy draft."""
    try:
        filename, content, media_type = _svc().export_document(
            _uid(current_user), project_id, service, format)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc
    return Response(
        content=content, media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
