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

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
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


class GenerateBody(BaseModel):
    service: str


class EditSectionBody(BaseModel):
    text: str


class SelectionOverridesBody(BaseModel):
    exclude_input_ids: list[str] = Field(default_factory=list)
    include_input_ids: list[str] = Field(default_factory=list)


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

    Retention, stated precisely (ingress examination 2026-12-10):
    original documents are never retained: the application stores
    only the washed text and its token map, and writes nothing of
    an original to any durable location. During an upload's
    request, the web framework's standard multipart processing may
    hold an upload larger than 1 MB in an unnamed temporary file
    on the machine's ephemeral disk for the duration of that
    request; it is created and destroyed by the framework within
    the request, is never named, catalogued, or persisted, and
    cannot survive the process. A later project or account erasure
    does not reach back to this request-time representation, and
    is not claimed to."""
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
    into the founder's own view."""
    try:
        return _svc().discuss(_uid(current_user), project_id, body.message)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc


@router.post("/projects/{project_id}/draft/{service}/scaffold")
def scaffold_draft(project_id: str, service: str,
                   current_user: dict = Depends(get_current_user)):
    """Create a draft WITHOUT inference: the deterministic writing
    scaffold (template sections, to-establish lists, selection
    manifests) so manual writing, pasting and editing are available
    from minute one, with or without material, with or without an
    eligible model. A no-op when a draft already exists — a scaffold
    never overwrites existing section content."""
    try:
        return _svc().scaffold_draft(_uid(current_user), project_id, service)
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
    """Download the founder's own document (Markdown or HTML) with
    identifiers restored into it."""
    try:
        filename, content, media_type = _svc().export_document(
            _uid(current_user), project_id, service, format)
    except Exception as exc:  # noqa: BLE001
        raise _http(exc) from exc
    return Response(
        content=content, media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
