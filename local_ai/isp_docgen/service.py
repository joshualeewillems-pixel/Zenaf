"""DocGen service — orchestration over the store, the washing glue,
the population engine and the account's governed LLM adapter.

Every model-facing string in this module is built from WASHED payloads
only, and every model dispatch passes the governed release evaluation
in ``dispatch.py`` first. The protection is automatic (founder ruling
2026-12-09 07:58 PT): the founder uploads documents; the system washes
them, determines each input's restriction state from the washing
capability's policy machinery (an optional override control may
tighten or explicitly clear it — never a required step), allocates
each dispatch to the destination the material is eligible for —
including an authorized local tier when material cannot leave the
protected environment — and states any specific limitation in
system-action language rather than handing the administration back.
The exact outbound payload must clear the washing capability's
destination gate, final-payload gate and independent coverage
assertions before the model is called. A refused evaluation dispatches
nothing. Restoration (token -> original) happens here, server-side,
when composing the founder's own views and exports — the routes return
restored text to the founder's authenticated session and washed text
nowhere else.
"""
from __future__ import annotations

import json
from typing import Callable, Optional

from ..policy.material_restrictions import RestrictionState, inherit
from . import dispatch as dispatch_mod
from . import populate
from .extract import PdfExtractionError, extract_pdf_text
from .store import DOCGEN_ERASURE_USER_TABLES, INPUT_TYPES, DocGenStore
from .templates import SERVICES, load_template, norm_title
from .washing_glue import (
    deserialize_map,
    restore_across_maps,
    serialize_map,
    wash_capture,
)

MAX_INPUT_CHARS = 200_000
MAX_MESSAGE_CHARS = 20_000
MAX_EDIT_CHARS = 60_000
MAX_PDF_BYTES = 25 * 1024 * 1024  # the uploaded file; its extracted
# text still faces the MAX_INPUT_CHARS cap in add_input.


class DocGenError(Exception):
    """Domain error with an HTTP-ish status the routes translate."""

    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


class NotFoundError(DocGenError):
    def __init__(self, message: str = "Not found."):
        super().__init__(message, status=404)


class ModelUnavailableError(DocGenError):
    def __init__(self, message: str):
        super().__init__(message, status=503)


def _section_successfully_completed(section: dict) -> bool:
    """Whether a stored draft section holds a successful generation
    result: its status is 'complete' or 'preliminary-only' and its
    generation record carries no model error and no dispatch refusal.
    Anything else — incomplete, errored, refused, or never generated —
    is not a result worth protecting from regeneration."""
    gen = section.get("generation") or {}
    if gen.get("error") or gen.get("dispatch_refused"):
        return False
    return section.get("status") in ("complete", "preliminary-only")


def _default_model_factory(user_id: str) -> Callable[[str], str]:
    """The account's governed LLM adapter (execution-policy resolver,
    the same channel the council uses). Prompts handed to it are built
    exclusively from washed payloads by this service."""
    from local_ai.llm.adapter import LLMRequest, get_llm_adapter
    from local_ai.llm.execution_principal import authenticated_account_principal

    adapter = get_llm_adapter(authenticated_account_principal(user_id))

    def generate(prompt: str) -> str:
        return adapter.generate_text(
            LLMRequest(task="isp_docgen", prompt=prompt, timeout=300))

    return generate


DISCUSSION_INSTRUCTIONS = """You are the document-preparation assistant inside a private workspace where a professional is preparing an Individual Service Plan (ISP) draft for one person. You work ONLY from the washed material below.

The material has been privacy-washed: names and identifying details appear as opaque tokens in double brackets, marked WASH_REF with a class such as person_name. Each distinct token stands for one specific person, place or detail. Keep every token EXACTLY as written — never shorten, alter or guess what a token stands for, and never replace a token with a name.

Your job in this discussion: answer the professional's questions about the material; point out what is missing for the plan's sections; ask for the specific information that would establish an incomplete section; and help reconcile differences between the historical (previous plan) and current material. Never invent facts, abilities, risks, preferences, people or plans that are not in the material. If the material does not establish something, say so plainly and name what would establish it. Historical material is history, not current observation — keep that distinction whenever you summarise."""


class DocGenService:
    def __init__(self, store: Optional[DocGenStore] = None,
                 model_factory: Optional[Callable[[str], Callable[[str], str]]] = None,
                 target_resolver: Optional[dispatch_mod.TargetResolver] = None,
                 boundary_policy=None,
                 local_dispatch_factory=None,
                 identity_store=None):
        self.store = store or DocGenStore()
        self._model_factory = model_factory or _default_model_factory
        self._target_resolver = target_resolver
        self._boundary_policy = boundary_policy
        # Optional seam: user_id -> (DispatchTarget, generate) for the
        # account's authorized LOCAL-tier resource, or None when none
        # is configured. Production resolves dispatch.default_local_dispatch.
        self._local_dispatch_factory = local_dispatch_factory
        # Optional seam: the identity store that receives signed
        # per-project deletion receipts. Production constructs the
        # default store lazily, only when a deletion actually
        # occurs (see _issue_project_deletion_receipt).
        self._identity_store = identity_store

    # -- helpers ---------------------------------------------------------
    def _project(self, user_id: str, project_id: str) -> dict:
        project = self.store.get_project(user_id, project_id)
        if project is None:
            raise NotFoundError("Unknown document project.")
        return project

    def _model(self, user_id: str) -> Callable[[str], str]:
        try:
            return self._model_factory(user_id)
        except Exception as exc:  # noqa: BLE001 — surfaced as 503, never faked
            raise ModelUnavailableError(f"Model unavailable: {exc}") from exc

    def _dispatch_target(self, user_id: str) -> dispatch_mod.DispatchTarget:
        """Where this account's model calls are actually served from.
        An injected resolver wins; the production factory describes the
        real adapter routing; a caller-supplied in-process callable
        (tests) is local by construction."""
        if self._target_resolver is not None:
            return self._target_resolver(user_id)
        if self._model_factory is _default_model_factory:
            return dispatch_mod.default_target_resolver(user_id)
        return dispatch_mod.in_process_target()

    def _evaluate(self, payload: str, target: dispatch_mod.DispatchTarget,
                  material_reasons: tuple = ()):
        return dispatch_mod.evaluate_dispatch(
            payload, target=target, policy=self._boundary_policy,
            material_reasons=material_reasons)

    def _policy(self):
        """The deployment-pinned boundary policy governing this
        service (an injected one wins; otherwise the pinned load)."""
        if self._boundary_policy is not None:
            return self._boundary_policy
        from ..washing.policy import load_boundary_policy
        return load_boundary_policy()

    def _local_dispatch(self, user_id: str):
        """The account's authorized local-tier dispatch, if configured:
        ``(DispatchTarget, generate_callable)`` or None. An injected
        factory wins; the production factory probes the account's own
        configured Ollama connection; a caller-supplied in-process
        primary (tests) configures no separate local resource."""
        if self._local_dispatch_factory is not None:
            return self._local_dispatch_factory(user_id)
        if self._model_factory is _default_model_factory:
            return dispatch_mod.default_local_dispatch(user_id)
        return None

    @staticmethod
    def _limitation_text(withheld: list) -> str:
        """The specific limitation, stated as a system fact — which
        material cannot leave the protected environment, and that no
        authorized local model is configured — never as a task for
        the user (no washing, attesting or pre-processing is theirs
        to do)."""
        names = "; ".join(f"{w.label} ({w.reason})" for w in withheld)
        return (
            "Specific limitation: " + names + " — this material cannot "
            "leave the protected environment, and no authorized local "
            "model is configured for this account, so the system could "
            "not include it in this work. It was not sent to the "
            "external model.")

    def _plan_dispatch(self, user_id: str, records: list[dict]) -> dict:
        """Allocate one operation (discussion turn or generation) to a
        destination, automatically:

        - the account's configured destination takes every record
          eligible for it;
        - if that destination is external and some material is
          ineligible for it, an authorized local-tier resource — when
          configured — takes the WHOLE operation over the full washed
          material (the allocation is recorded, with what the external
          destination could not take);
        - with no local resource configured, the operation proceeds
          over the eligible material only, and the plan carries the
          specific limitation for the surface.

        Returns {target, get_generate, included, withheld, allocation,
        limitation}. ``get_generate`` resolves the model callable for
        the allocated destination (lazily, so a local allocation never
        touches the primary adapter)."""
        target = self._dispatch_target(user_id)
        included, withheld = dispatch_mod.eligibility(
            records, destination=target.destination)
        allocation = None
        limitation = None
        get_generate = lambda: self._model(user_id)  # noqa: E731
        if withheld and target.destination == dispatch_mod.DESTINATION_EXTERNAL:
            local = self._local_dispatch(user_id)
            if local is not None:
                local_target, local_generate = local
                allocation = {
                    "mode": "local_fallback",
                    "primary_destination": target.destination,
                    "primary_provider": target.provider,
                    "external_withheld": [w.to_dict() for w in withheld],
                }
                target = local_target
                get_generate = lambda: local_generate  # noqa: E731
                included, withheld = list(records), []
            else:
                limitation = self._limitation_text(withheld)
        return {"target": target, "get_generate": get_generate,
                "included": included, "withheld": withheld,
                "allocation": allocation, "limitation": limitation}

    @staticmethod
    def _state_of_row(row: dict) -> RestrictionState:
        return dispatch_mod.state_of(row.get("restrictions_json"))

    def _input_records(self, project_id: str) -> list[dict]:
        """Washed inputs as dispatch material records (restriction
        state attached, in the shape dispatch.eligibility reads)."""
        records = []
        for i in self._washed_inputs(project_id):
            records.append({
                "record_id": i["id"], "label": i["filename"],
                "restriction_state": self._state_of_row(i), "row": i,
            })
        return records

    def _project_maps(self, project_id: str) -> list:
        return [deserialize_map(d)
                for d in self.store.list_project_map_jsons(project_id)]

    def _restore(self, project_id: str, text: str) -> tuple[str, tuple]:
        return restore_across_maps(text, self._project_maps(project_id))

    def _washed_inputs(self, project_id: str) -> list[dict]:
        return [i for i in self.store.list_inputs(project_id)
                if i["status"] == "washed" and i["washed_text"]]

    # -- projects ----------------------------------------------------------
    def create_project(self, user_id: str, label: str, services: list[str]) -> dict:
        label = (label or "").strip()
        if not label:
            raise DocGenError("A label for the person is required.")
        if len(label) > 200:
            raise DocGenError("Label is too long (200 characters maximum).")
        svcs = []
        for s in services or []:
            su = str(s).strip().upper()
            if su not in SERVICES:
                raise DocGenError(f"Unknown service {s!r}; expected ILS or TDS.")
            if su not in svcs:
                svcs.append(su)
        if not svcs:
            raise DocGenError("Choose at least one service (ILS or TDS).")
        return self.store.create_project(user_id, label, svcs)

    def list_projects(self, user_id: str) -> list[dict]:
        out = []
        for p in self.store.list_projects(user_id):
            out.append({**p, "drafts": self._draft_summaries(p["id"]),
                        "inputs": self.store.input_counts(p["id"])})
        return out

    def _draft_summaries(self, project_id: str) -> dict:
        summaries = {}
        # Drafts are keyed by service; read what exists for either format.
        for service in SERVICES:
            draft = self.store.get_draft(project_id, service)
            if draft is None:
                continue
            secs = draft["sections"]
            summaries[service] = {
                "complete": sum(1 for s in secs if s["status"] == "complete"),
                "preliminary": sum(1 for s in secs
                                   if s["status"] == "preliminary-only"),
                "incomplete": sum(1 for s in secs if s["status"] == "incomplete"),
                "edited": sum(1 for s in secs if s.get("edited_text") is not None),
                # Populated = the section carries content a reviewer
                # can read: a populated generation status, or the
                # reviewer's own edited text (a manually written
                # section is populated whatever its status says).
                "populated": sum(
                    1 for s in secs
                    if s["status"] in ("complete", "preliminary-only")
                    or s.get("edited_text") is not None),
                "total": len(secs),
                "questions": (len(draft["questions"].get("coaches", []))
                              + len(draft["questions"].get("client", []))),
                "origin": draft["origin"],
                # Completed professional review is attested, never
                # derived: the record, or None.
                "reviewed_at": draft.get("reviewed_at"),
                "reviewed_by": draft.get("reviewed_by"),
                "updated_at": draft["updated_at"],
            }
        return summaries

    def get_project(self, user_id: str, project_id: str) -> dict:
        project = self._project(user_id, project_id)
        inputs = [self._input_view(i) for i in self.store.list_inputs(project_id)]
        return {**project, "inputs": inputs,
                "drafts": self._draft_summaries(project_id)}

    def delete_project(self, user_id: str, project_id: str) -> dict:
        """Delete one project — the per-client path, with the
        residual-erasure correction (founder determinations
        2026-12-10 §IV). The store deletes token maps first,
        zeroes freed content at write time (secure_delete), and
        compacts the file (VACUUM) after the delete commits; a
        signed deletion receipt — counts and classes only — is
        issued into the identity store and returned. A failed
        compaction does not undo the deletion; the receipt
        records it."""
        self._project(user_id, project_id)
        outcome = self.store.delete_project_with_outcome(user_id, project_id)
        if outcome is None:  # lost a race with a concurrent delete
            raise NotFoundError("Unknown document project.")
        receipt = self._issue_project_deletion_receipt(outcome)
        return {"deleted": True, "receipt": receipt}

    def _issue_project_deletion_receipt(self, outcome: dict) -> dict:
        """Issue the signed per-project deletion receipt through
        the identity store's existing receipt machinery
        (DeletionReceipt / sign_mapping / save_receipt — the same
        machinery the account erasure flow signs with).

        The summary carries COUNTS AND CLASSES ONLY: the store
        name, the act, per-table deleted-row counts over the
        erasure classification's six tables, the project count,
        and the compaction outcome. No project label, no project
        id, no washed text, no token-map material — nothing from
        which a client association can be reconstructed. The
        receipt is persisted signed in the identity store, where
        receipts are retained by design under the existing
        classification. If the receipt cannot be recorded, the
        deletion still stands — but the failure is surfaced, not
        silently dropped: the caller hears that the proof of the
        deletion could not be recorded."""
        from uuid import uuid4

        from local_ai.identity.models import DeletionReceipt
        from local_ai.identity.service import _receipt_payload
        from local_ai.identity.signing import sign_mapping
        from local_ai.identity.store import IdentityStore

        counts = outcome["counts"]
        summary = {
            "store": "isp_docgen",
            "act": "project_delete",
            "projects": int(counts.get("projects", 0)),
            "tables": {table: int(counts.get(table, 0))
                       for table in DOCGEN_ERASURE_USER_TABLES},
            "vacuum": outcome["vacuum"],
        }
        try:
            identity_store = self._identity_store or IdentityStore()
            lic = identity_store.get_license()
            receipt = DeletionReceipt(
                receipt_id=f"del-{uuid4().hex[:12]}",
                license_id=lic.license_id if lic is not None else "none",
                summary=summary,
            )
            receipt.signature = sign_mapping(_receipt_payload(receipt))
            identity_store.save_receipt(receipt)
        except Exception as exc:  # noqa: BLE001 — surfaced, never hidden
            raise DocGenError(
                "The workspace was deleted, but its deletion receipt "
                f"could not be recorded. ({exc})", status=500) from exc
        return {
            "receipt_id": receipt.receipt_id,
            "ts": receipt.ts.isoformat(),
            "summary": receipt.summary,
            "signature": receipt.signature,
        }

    # -- inputs ------------------------------------------------------------
    def _input_view(self, row: dict) -> dict:
        """What the founder sees about an input: metadata, the wash
        trace (counts/classes only) and the WASHED text itself — never
        the token map, never anything unwashed (nothing unwashed is
        stored)."""
        trace = row.get("trace") or {}
        return {
            "id": row["id"],
            "filename": row["filename"],
            "input_type": row["input_type"],
            "period": row["period"],
            "source": row["source"],
            "historical": row["historical"],
            "status": row["status"],
            "refusal_reasons": row["refusal_reasons"],
            "washed_text": row["washed_text"],
            "capture": trace.get("capture"),
            "substitutions": trace.get("transform_summary", {}),
            "recognizer_available": trace.get("recognizer_available"),
            "identity_version": trace.get("identity_version"),
            "restriction_determination": trace.get("restriction_determination"),
            "restrictions": self._state_of_row(row).to_envelope(),
            "created_at": row["created_at"],
        }

    def add_input(self, user_id: str, project_id: str, *, filename: str,
                  input_type: str, period: str, source: str, text: str,
                  capture: Optional[dict] = None,
                  restrictions=None) -> dict:
        self._project(user_id, project_id)
        input_type = (input_type or "").strip().lower()
        if input_type not in INPUT_TYPES:
            raise DocGenError(
                f"input type must be one of {', '.join(INPUT_TYPES)}")
        filename = (filename or "pasted-text").strip()[:300] or "pasted-text"
        if text is None or not str(text).strip():
            raise DocGenError("The document text is empty.")
        if len(text) > MAX_INPUT_CHARS:
            raise DocGenError(
                f"Document exceeds the {MAX_INPUT_CHARS:,}-character cap for "
                "one upload; split it into parts.")
        entry = {"input_type": input_type, "period": period or ""}
        historical = populate.is_historical(entry)
        # Material-carried restrictions (the C3+C4 carrier), recorded
        # at capture as a SYSTEM determination: derived from the
        # washing capability's boundary policy, asking the user
        # nothing. `restrictions` is the OPTIONAL override (tighten or
        # explicitly clear) merged tighten-only over that
        # determination — never a required step, and absence of it
        # yields the fully automatic protected default (unknown
        # provenance, which is never read as unrestricted).
        policy = self._policy()
        try:
            restriction_state = dispatch_mod.capture_state(
                restrictions, policy=policy)
        except ValueError as exc:
            raise DocGenError(str(exc)) from exc
        restrictions_json = restriction_state.serialize()
        result = wash_capture(text)
        trace = {**result.trace,
                 "restriction_determination": dispatch_mod.determination_record(
                     restriction_state, policy=policy,
                     override_applied=restrictions is not None)}
        if capture is not None:
            # Provenance: how this material arrived (e.g. extracted
            # from an uploaded PDF). Recorded alongside the wash
            # trace — counts/shape only, never content.
            trace = {**trace, "capture": capture}
        if result.status == "refused":
            row = self.store.add_input(
                project_id, filename=filename, input_type=input_type,
                period=period or "", source=source or "", historical=historical,
                status="refused", refusal_reasons=list(result.refusal_reasons),
                washed_text=None, map_id=None, trace=trace,
                restrictions_json=restrictions_json)
            return self._input_view(row)
        map_id = self.store.add_token_map(
            project_id, serialize_map(result.token_map))
        row = self.store.add_input(
            project_id, filename=filename, input_type=input_type,
            period=period or "", source=source or "", historical=historical,
            status="washed", refusal_reasons=[],
            washed_text=result.payload, map_id=map_id, trace=trace,
            restrictions_json=restrictions_json)
        return self._input_view(row)

    def add_input_pdf(self, user_id: str, project_id: str, *, filename: str,
                      input_type: str, period: str, source: str,
                      data: bytes, restrictions=None) -> dict:
        """Upload one PDF document into the SAME protected capture
        path as pasted text: its text is extracted in-process (see
        extract.py — no external service, no OCR), then handed to
        add_input, which washes it at capture. The PDF bytes are
        never retained by the application (the framework's
        request-time handling of the upload is stated precisely in
        the route's qualified claim). A PDF that cannot be read or has no
        extractable text is refused cleanly and NOTHING is stored
        (not even a refusal record — there is no material to record).
        """
        self._project(user_id, project_id)
        input_type = (input_type or "").strip().lower()
        if input_type not in INPUT_TYPES:
            raise DocGenError(
                f"input type must be one of {', '.join(INPUT_TYPES)}")
        filename = (filename or "").strip()[:300]
        if not filename.lower().endswith(".pdf"):
            raise DocGenError(
                "That file is not a PDF. Choose a .pdf file, or paste "
                "the document text instead.")
        if not data:
            raise DocGenError("The uploaded PDF is empty.")
        if len(data) > MAX_PDF_BYTES:
            raise DocGenError(
                f"PDF exceeds the {MAX_PDF_BYTES // (1024 * 1024)} MB cap "
                "for one upload; split it into parts.")
        try:
            text, pages = extract_pdf_text(data)
        except PdfExtractionError as exc:
            raise DocGenError(str(exc)) from exc
        return self.add_input(
            user_id, project_id, filename=filename, input_type=input_type,
            period=period, source=source, text=text,
            restrictions=restrictions,
            capture={"format": "pdf", "pages": pages,
                     "extracted_chars": len(text)})

    def delete_input(self, user_id: str, project_id: str, input_id: str) -> bool:
        self._project(user_id, project_id)
        if not self.store.delete_input(project_id, input_id):
            raise NotFoundError("Unknown input.")
        return True

    def get_input_restored(self, user_id: str, project_id: str,
                           input_id: str) -> dict:
        """One input's RESTORED text for the founder's own viewing
        (founder direction 2026-12-10 §III): produced on request
        through the project's existing token-map restoration — the
        same discipline that restores drafts, messages and exports —
        and NEVER persisted: the stored washed text and token maps
        are read, not modified, and no copy of the restored text is
        written anywhere. The washed view remains the default
        everywhere; this serves only the owner's explicit per-input
        request in his own authenticated session. Restoration does
        not change the stored representation, the input's disclosure
        eligibility, or the material supplied to inference (which is
        built from the washed text, as always)."""
        self._project(user_id, project_id)
        row = self.store.get_input(project_id, input_id)
        if row is None:
            raise NotFoundError("Unknown input.")
        if row["status"] != "washed" or not row["washed_text"]:
            raise DocGenError(
                "This input holds no washed text to restore "
                "(it was refused at capture).")
        restored, leftover = self._restore(project_id, row["washed_text"])
        return {"id": row["id"], "text": restored,
                "unresolved_tokens": list(leftover)}

    # -- discussion ----------------------------------------------------------
    def _discussion_context(self, project: dict,
                            inputs: Optional[list] = None) -> str:
        parts = []
        washed = (self._washed_inputs(project["id"]) if inputs is None
                  else inputs)
        for i in washed:
            parts.append(
                f"--- INPUT [{i['input_type']} · {i['period'] or 'undated'} · "
                f"{'historical' if i['historical'] else 'current'}] ---\n"
                f"{(i['washed_text'] or '')[:12000]}")
        for service in project["services"]:
            draft = self.store.get_draft(project["id"], service)
            if draft is None:
                continue
            lines = [f"--- CURRENT {service} DRAFT STATE ---"]
            for s in draft["sections"]:
                lines.append(f"{s['title']}: {s['status']}")
                for q in s.get("to_establish", []):
                    lines.append(f"  to establish: {q}")
            parts.append("\n".join(lines))
        return "\n\n".join(parts) or "(no washed material yet)"

    def discuss(self, user_id: str, project_id: str, message: str) -> dict:
        project = self._project(user_id, project_id)
        if message is None or not str(message).strip():
            raise DocGenError("The message is empty.")
        if len(message) > MAX_MESSAGE_CHARS:
            raise DocGenError("Message is too long.")
        # The founder's own words are material too: washed at capture,
        # stored washed, and they feed later generation as current
        # material (his answers ARE the missing information, often).
        result = wash_capture(message)
        if result.status == "refused":
            raise DocGenError(
                "That message could not be washed for storage "
                f"({'; '.join(result.refusal_reasons)}). It was not sent "
                "or stored. Try rephrasing, or add the information as an "
                "uploaded input instead.")
        # INDEPENDENT CONTRIBUTION CAPTURE (founder direction
        # 2026-12-10 §V): the contribution is captured FIRST — washed
        # at capture and stored as a founder message, through the same
        # washed-capture discipline as uploaded inputs — BEFORE and
        # BESIDES any inference attempt. Storage authorization and
        # inference authorization are independently governed: capture
        # calls no model, and when the turn below is refused or no
        # eligible resource exists, the contribution remains in the
        # working packet (it already feeds generation as current
        # material) while the response states the specific limitation.
        # A captured contribution is NOT a completed discussion turn,
        # and the return shape says so (reply None, captured True).
        history = self.store.list_messages(project_id)[-11:]
        map_id = self.store.add_token_map(
            project_id, serialize_map(result.token_map))
        self.store.add_message(
            project_id, role="founder", washed_text=result.payload,
            map_id=map_id,
            restrictions_json=dispatch_mod.founder_authored_state().serialize())
        # Governed, automatically allocated dispatch: the plan picks
        # the destination the material is eligible for (an authorized
        # local tier takes the whole turn when material cannot leave
        # the protected environment), and the EXACT prompt passes the
        # release evaluation before anything is sent. A refusal stores
        # the resolution (audit) and dispatches nothing — but the
        # contribution captured above stands.
        records = self._input_records(project_id)
        plan = self._plan_dispatch(user_id, records)
        target = plan["target"]
        included, withheld = plan["included"], plan["withheld"]
        convo = "\n".join(
            [f"{'Professional' if m['role'] == 'founder' else 'Assistant'}: "
             f"{m['washed_text']}" for m in history]
            + [f"Professional: {result.payload}"])
        prompt = (
            f"{DISCUSSION_INSTRUCTIONS}\n\n"
            f"WASHED MATERIAL AND DRAFT STATE:\n"
            f"{self._discussion_context(project, inputs=[r['row'] for r in included])}\n\n"
            f"DISCUSSION SO FAR:\n{convo}\n\n"
            "Reply to the professional's latest message.")
        material_reasons = dispatch_mod.verify_materials(
            [r["row"]["washed_text"] for r in included]
            + [m["washed_text"] for m in history if m["role"] == "founder"]
            + [result.payload])
        evaluation = self._evaluate(prompt, target, material_reasons)
        composed_state = inherit(
            [r["restriction_state"] for r in included]
            + [dispatch_mod.founder_authored_state()])
        resolution = evaluation.record(
            kind="discussion", restrictions=composed_state, withheld=withheld,
            extra={"allocation": plan["allocation"],
                   "limitation": plan["limitation"]})
        if not evaluation.allowed:
            self.store.add_dispatch_resolution(
                project_id, kind="discussion", service="", record=resolution)
            limitation = (
                "Your message was saved to the working packet. No reply "
                "could be generated: the governed release evaluation "
                "refused the dispatch ("
                + "; ".join(evaluation.refusal_reasons)
                + "). Nothing was sent to the model.")
            return {"reply": None, "captured": True,
                    "messages": self.list_messages(user_id, project_id),
                    "dispatch": resolution,
                    "withheld_inputs": [w.to_dict() for w in withheld],
                    "allocation": plan["allocation"],
                    "limitation": limitation}
        generate = plan["get_generate"]()
        try:
            reply = generate(prompt)
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailableError(
                f"The model call failed ({type(exc).__name__}: {exc}). "
                "Your message was saved; try again once the model "
                "connection is working.") from exc
        self.store.add_message(
            project_id, role="system", washed_text=reply or "",
            restrictions_json=composed_state.serialize())
        self.store.add_dispatch_resolution(
            project_id, kind="discussion", service="", record=resolution)
        restored, _ = self._restore(project_id, reply or "")
        return {"reply": restored,
                "messages": self.list_messages(user_id, project_id),
                "dispatch": resolution,
                "withheld_inputs": [w.to_dict() for w in withheld],
                "allocation": plan["allocation"],
                "limitation": plan["limitation"]}

    def list_messages(self, user_id: str, project_id: str) -> list[dict]:
        self._project(user_id, project_id)
        maps = self._project_maps(project_id)
        out = []
        for m in self.store.list_messages(project_id):
            restored, _ = restore_across_maps(m["washed_text"], maps)
            out.append({"id": m["id"], "role": m["role"], "text": restored,
                        "created_at": m["created_at"]})
        return out

    # -- generation ------------------------------------------------------------
    def _generation_records(self, project_id: str) -> list[dict]:
        """Generation material as dispatch records: each washed input,
        plus the founder's discussion messages as one synthetic entry
        (his answers ARE current material). Every record carries its
        restriction state for destination eligibility."""
        records = []
        for rec in self._input_records(project_id):
            i = rec["row"]
            rec["entry"] = {
                # input_id is internal bookkeeping for the selection
                # manifest and per-section overrides — it never enters
                # a prompt (prompt labels carry type + period only).
                "input_id": i["id"],
                "filename": i["filename"], "input_type": i["input_type"],
                "period": i["period"], "historical": i["historical"],
                "washed_text": i["washed_text"],
            }
            records.append(rec)
        founder_msgs = [m for m in self.store.list_messages(project_id)
                        if m["role"] == "founder"]
        if founder_msgs:
            records.append({
                "record_id": "discussion", "label": "Discussion messages",
                "restriction_state": inherit(
                    [self._state_of_row(m) for m in founder_msgs]),
                "entry": {
                    "input_id": "discussion",
                    "filename": "Discussion with the professional",
                    "input_type": "discussion",
                    "period": "current discussion",
                    "historical": False,
                    "washed_text": "\n\n".join(m["washed_text"]
                                               for m in founder_msgs),
                },
            })
        return records

    def _begin_generation(self, user_id: str, project_id: str) -> dict:
        """Shared prologue for whole-document generation and
        single-section regeneration: allocate the operation's dispatch
        (the account's destination, or the authorized local tier when
        material cannot leave the protected environment), and gate
        every prompt through the governed release evaluation before
        the model sees it. A refusal is isolated per section by
        populate (the section stays INCOMPLETE, its first
        to-establish item stating the dispatch refusal plainly) and
        recorded — never a fallback to an unevaluated call."""
        records = self._generation_records(project_id)
        plan = self._plan_dispatch(user_id, records)
        target = plan["target"]
        included, withheld = plan["included"], plan["withheld"]
        entries = [r["entry"] for r in included]
        generate = plan["get_generate"]()
        evaluations: list = []
        refusal_reasons: list[str] = []
        material_reasons = dispatch_mod.verify_materials(
            [e["washed_text"] for e in entries])

        def gated_generate(prompt: str) -> str:
            evaluation = self._evaluate(prompt, target, material_reasons)
            evaluations.append(evaluation)
            if not evaluation.allowed:
                refusal_reasons.extend(evaluation.refusal_reasons)
                raise dispatch_mod.DispatchRefused(evaluation)
            return generate(prompt)

        return {"plan": plan, "target": target, "included": included,
                "withheld": withheld, "entries": entries,
                "evaluations": evaluations,
                "refusal_reasons": refusal_reasons,
                "gated_generate": gated_generate}

    @staticmethod
    def _mark_dispatch_refusals(sections: list,
                                refusal_reasons: list) -> int:
        """Rewrite dispatch-refused sections' generation records: the
        section stays INCOMPLETE and its first to-establish item
        states the refusal plainly. Returns the refusal count."""
        dispatch_refusals = 0
        for section in sections:
            gen = section.get("generation") or {}
            error = gen.get("error") or ""
            if error.startswith("DispatchRefused"):
                dispatch_refusals += 1
                section["generation"] = {
                    "dispatch_refused": True,
                    "refusal_reasons": sorted(set(refusal_reasons)),
                }
                if section["to_establish"]:
                    section["to_establish"][0] = (
                        "Dispatch refused by the governed release "
                        "evaluation: "
                        + "; ".join(sorted(set(refusal_reasons)))
                        + " — nothing was sent to the model for this "
                        "section.")
        return dispatch_refusals

    def _record_generation(self, project_id: str, service: str,
                           ctx: dict, dispatch_refusals: int,
                           extra: Optional[dict] = None) -> tuple:
        """Record the generation dispatch resolution (audit) and
        return (resolution, draft_state). The draft is derived
        material: its restriction state is the union of the
        restrictions of everything composed into it."""
        plan, target = ctx["plan"], ctx["target"]
        draft_state = inherit(
            [r["restriction_state"] for r in ctx["included"]])
        rec_extra = {"sections_evaluated": len(ctx["evaluations"]),
                     "dispatch_refusals": dispatch_refusals,
                     "allocation": plan["allocation"],
                     "limitation": plan["limitation"]}
        if extra:
            rec_extra.update(extra)
        if ctx["evaluations"]:
            resolution = ctx["evaluations"][0].record(
                kind="generation", restrictions=draft_state,
                withheld=ctx["withheld"], extra=rec_extra)
        else:
            resolution = {
                "kind": "generation", "outcome": "no_dispatch",
                "destination": target.destination,
                "provider": target.provider, "model": target.model,
                "tier": target.tier,
                "restrictions": draft_state.to_envelope(),
                "withheld": [w.to_dict() for w in ctx["withheld"]],
                "allocation": plan["allocation"],
                "limitation": plan["limitation"],
            }
        self.store.add_dispatch_resolution(
            project_id, kind="generation", service=service,
            record=resolution)
        return resolution, draft_state

    def _generation_view(self, user_id: str, project_id: str,
                         service: str, ctx: dict, model_errors: int,
                         dispatch_refusals: int, preserved: int,
                         preserved_completed: int = 0) -> dict:
        view = self.get_draft(user_id, project_id, service)
        view["model_errors"] = model_errors
        view["dispatch_refusals"] = dispatch_refusals
        view["preserved_edited_sections"] = preserved
        view["preserved_completed_sections"] = preserved_completed
        view["withheld_inputs"] = [w.to_dict() for w in ctx["withheld"]]
        view["allocation"] = ctx["plan"]["allocation"]
        view["limitation"] = ctx["plan"]["limitation"]
        return view

    def scaffold_draft(self, user_id: str, project_id: str,
                       service: str) -> dict:
        """Create a draft WITHOUT inference (founder direction
        2026-12-10 §I): the deterministic scaffold — every template
        section in writing-desk shape (INCOMPLETE, nothing invented,
        to-establish lists and selection manifests computed from
        whatever washed material exists, possibly none), stored
        through the same save_draft as a generated draft so the
        existing editing, preservation and export machinery applies
        unchanged. No model call is made and no dispatch is planned
        or evaluated: nothing is dispatched, so no dispatch
        resolution is recorded.

        A user may begin with a format, existing material, or their
        own observations; all three converge into this same draft
        architecture. If a draft already exists for the service,
        scaffolding is a NO-OP returning it untouched — the safer
        behaviour: a scaffold must never overwrite or refill any
        existing section content, edited or generated."""
        project = self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        existing = self.store.get_draft(project_id, service)
        if existing is not None:
            view = self.get_draft(user_id, project_id, service)
            view["scaffolded"] = False
            view["already_existed"] = True
            return view
        template_sections, _template_name = load_template(service)
        records = self._generation_records(project_id)
        entries = [r["entry"] for r in records]
        sections, questions = populate.scaffold_document(
            template_sections, entries)
        draft_state = inherit([r["restriction_state"] for r in records])
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin="manual-scaffold",
            restrictions_json=draft_state.serialize(),
            resolution_json="")
        view = self.get_draft(user_id, project_id, service)
        view["scaffolded"] = True
        view["already_existed"] = False
        return view

    def generate(self, user_id: str, project_id: str, service: str) -> dict:
        project = self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        template_sections, _template_name = load_template(service)
        ctx = self._begin_generation(user_id, project_id)
        # Preservation (founder direction 2026-12-09 09:45 PT): the
        # draft is an evolving document, not a disposable artifact.
        # A section the reviewer has EDITED is never silently
        # overwritten by regeneration, and neither is a section that
        # already holds a SUCCESSFULLY COMPLETED generation result —
        # regeneration re-rolls only sections that are missing,
        # incomplete, or in an error state, so a regeneration pass
        # whose calls fail can never leave the document worse than it
        # was. Carried sections (matched by title) are not sent to
        # the model at all; the deliberate way to re-roll a completed
        # section is its individual retry.
        existing = self.store.get_draft(project_id, service)
        carried: dict = {}
        if existing is not None:
            for s in existing["sections"]:
                if s.get("edited_text") is not None \
                        or _section_successfully_completed(s):
                    carried[norm_title(s["title"])] = s
        to_roll = [t for t in template_sections
                   if norm_title(t["title"]) not in carried]
        # Per-section selection overrides recorded on the existing
        # draft are consulted for the sections being re-rolled;
        # carried sections keep their own records untouched.
        overrides_by_title = {}
        if existing is not None:
            for s in existing["sections"]:
                if s.get("selection_overrides"):
                    overrides_by_title[norm_title(s["title"])] = \
                        s["selection_overrides"]
        fresh, _fresh_q = populate.prepare_document(
            service, to_roll, ctx["entries"], ctx["gated_generate"],
            overrides_by_title=overrides_by_title)
        dispatch_refusals = self._mark_dispatch_refusals(
            fresh, ctx["refusal_reasons"])
        model_errors = sum(1 for s in fresh
                           if (s.get("generation") or {}).get("error"))
        fresh_by_title = {norm_title(s["title"]): s for s in fresh}
        sections = []
        preserved = 0
        preserved_completed = 0
        for t in template_sections:
            old = carried.get(norm_title(t["title"]))
            if old is None:
                sections.append(fresh_by_title[norm_title(t["title"])])
            elif old.get("edited_text") is not None:
                sections.append(old)
                preserved += 1
            else:
                sections.append(old)
                preserved_completed += 1
        questions = populate.build_questions(sections, ctx["entries"])
        resolution, draft_state = self._record_generation(
            project_id, service, ctx, dispatch_refusals)
        origin = (existing["origin"]
                  if existing is not None
                  and (preserved or preserved_completed)
                  else "model-synthesis (washed material only)")
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin=origin,
            restrictions_json=draft_state.serialize(),
            resolution_json=json.dumps(resolution))
        return self._generation_view(
            user_id, project_id, service, ctx, model_errors,
            dispatch_refusals, preserved, preserved_completed)

    def regenerate_section(self, user_id: str, project_id: str,
                           service: str, section_index: int) -> dict:
        """Regenerate ONE section of an existing draft — the retry
        path for a section whose model call failed — through the same
        governed dispatch and guards as whole-document generation.
        Every other section is left byte-identical. A section the
        reviewer has EDITED is never overwritten by regeneration:
        retry on an edited section is refused plainly rather than
        discarding the edit."""
        self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(
                f"No {service} draft yet — generate one first.")
        sections = draft["sections"]
        if not (0 <= section_index < len(sections)):
            raise NotFoundError("Unknown section.")
        current = sections[section_index]
        if current.get("edited_text") is not None:
            raise DocGenError(
                "This section has reviewer edits; regenerating it "
                "would discard them, so it has not been run.")
        template_sections, _template_name = load_template(service)
        if (section_index >= len(template_sections)
                or norm_title(template_sections[section_index]["title"])
                != norm_title(current["title"])):
            raise DocGenError(
                "The saved draft no longer matches the current "
                "template; regenerate the whole document instead.")
        ctx = self._begin_generation(user_id, project_id)
        chunks, prev_sections, prev_sources = \
            populate.build_material_with_sources(ctx["entries"])
        fresh = populate.prepare_section(
            service, template_sections[section_index], prev_sections,
            chunks, ctx["gated_generate"], prev_sources=prev_sources,
            overrides=current.get("selection_overrides"))
        dispatch_refusals = self._mark_dispatch_refusals(
            [fresh], ctx["refusal_reasons"])
        model_errors = 1 if (fresh.get("generation") or {}).get("error") else 0
        sections[section_index] = fresh
        questions = populate.build_questions(sections, ctx["entries"])
        resolution, draft_state = self._record_generation(
            project_id, service, ctx, dispatch_refusals,
            extra={"retry_section_index": section_index,
                   "retry_section_title": current["title"]})
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin=draft["origin"],
            restrictions_json=draft_state.serialize(),
            resolution_json=json.dumps(resolution))
        preserved = sum(1 for s in sections
                        if s.get("edited_text") is not None)
        return self._generation_view(
            user_id, project_id, service, ctx, model_errors,
            dispatch_refusals, preserved)

    # -- draft views / edit / export --------------------------------------------
    def _restore_sections(self, project_id: str, sections: list) -> list:
        maps = self._project_maps(project_id)

        def R(text):
            if not text:
                return text
            restored, _ = restore_across_maps(text, maps)
            return restored

        out = []
        for s in sections:
            out.append({
                **s,
                "established": [R(x) for x in s.get("established", [])],
                "historical": [R(x) for x in s.get("historical", [])],
                "preliminary": [R(x) for x in s.get("preliminary", [])],
                "changes": [R(x) for x in s.get("changes", [])],
                "to_establish": [R(x) for x in s.get("to_establish", [])],
                "edited_text": R(s["edited_text"])
                if s.get("edited_text") is not None else None,
            })
        return out

    def _restore_questions(self, project_id: str, questions: dict) -> dict:
        maps = self._project_maps(project_id)

        def R(text):
            restored, _ = restore_across_maps(text, maps)
            return restored

        return {
            "coaches": [R(q) for q in questions.get("coaches", [])],
            "client": [R(q) for q in questions.get("client", [])],
        }

    def get_draft(self, user_id: str, project_id: str, service: str) -> dict:
        project = self._project(user_id, project_id)
        service = (service or "").strip().upper()
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(f"No {service} draft yet — generate one first.")
        sections = self._restore_sections(project_id, draft["sections"])
        questions = self._restore_questions(project_id, draft["questions"])
        # Integrity: any token-shaped string left unrestored anywhere in
        # the founder-facing rendering is reported, never hidden.
        _, leftover = self._restore(
            project_id,
            populate.render_draft(project["label"], service,
                                  draft["sections"], draft["questions"],
                                  self._washed_inputs(project_id)))
        return {
            "project_id": project_id, "service": service,
            "label": project["label"],
            "sections": sections, "questions": questions,
            "origin": draft["origin"], "updated_at": draft["updated_at"],
            "reviewed_at": draft.get("reviewed_at"),
            "reviewed_by": draft.get("reviewed_by"),
            "unresolved_tokens": list(leftover),
            "restrictions": self._state_of_row(draft).to_envelope(),
            "dispatch": draft.get("resolution"),
        }

    def mark_reviewed(self, user_id: str, project_id: str,
                      service: str) -> dict:
        """Record completed professional review of a draft (founder
        direction 2026-12-10 §II). Readiness for review is derivable
        from the sections; completed review is an attested fact and
        exists only because the founder records it here."""
        self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        if not self.store.mark_draft_reviewed(project_id, service, user_id):
            raise NotFoundError(f"No {service} draft yet — nothing to review.")
        return self.get_draft(user_id, project_id, service)

    def set_selection_overrides(self, user_id: str, project_id: str,
                                service: str, section_index: int,
                                exclude_input_ids, include_input_ids) -> dict:
        """Record a section's optional material-selection overrides
        (founder direction 2026-12-10 §IV): at INPUT granularity —
        exclude these inputs, or include only these — consulted by
        the next scaffold/generation/retry selection for that
        section. With no overrides the selection is exactly the
        established one; an override never touches an input's own
        record or its restriction envelope. Manual classification is
        never obligatory: this is an adjustment, not a filing step."""
        self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(f"No {service} draft yet — start one first.")
        sections = draft["sections"]
        if not (0 <= section_index < len(sections)):
            raise NotFoundError("Unknown section.")
        exclude = [str(x) for x in (exclude_input_ids or [])]
        include = [str(x) for x in (include_input_ids or [])]
        both = sorted(set(exclude) & set(include))
        if both:
            raise DocGenError(
                "An input cannot be both excluded and included-only: "
                + ", ".join(both))
        known = {i["id"] for i in self.store.list_inputs(project_id)}
        if any(m["role"] == "founder"
               for m in self.store.list_messages(project_id)):
            known.add("discussion")
        unknown = sorted((set(exclude) | set(include)) - known)
        if unknown:
            raise DocGenError(
                "Unknown input(s) for this project: " + ", ".join(unknown))
        overrides = None
        if exclude or include:
            overrides = {"exclude_input_ids": sorted(set(exclude)),
                         "include_input_ids": sorted(set(include))}
        sections[section_index]["selection_overrides"] = overrides
        self.store.save_draft(
            project_id, service, sections=sections,
            questions=draft["questions"], origin=draft["origin"],
            restrictions_json=draft.get("restrictions_json") or "",
            resolution_json=(json.dumps(draft["resolution"])
                             if draft.get("resolution") else ""))
        return self.get_draft(user_id, project_id, service)

    def edit_section(self, user_id: str, project_id: str, service: str,
                     section_index: int, text: str) -> dict:
        self._project(user_id, project_id)
        service = (service or "").strip().upper()
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(f"No {service} draft yet — generate one first.")
        sections = draft["sections"]
        if not (0 <= section_index < len(sections)):
            raise NotFoundError("Unknown section.")
        if text is None or not str(text).strip():
            raise DocGenError("The edited section is empty.")
        if len(text) > MAX_EDIT_CHARS:
            raise DocGenError("Edited section is too long.")
        # The founder edits the RESTORED text he is reading. What is
        # stored is its WASHED form (a fresh document-scoped map), so
        # the store never holds unwashed draft text and later model
        # work still sees only washed material.
        result = wash_capture(text)
        if result.status == "refused":
            raise DocGenError(
                "That edit could not be washed for storage "
                f"({'; '.join(result.refusal_reasons)}); it was not saved.")
        self.store.add_token_map(project_id, serialize_map(result.token_map))
        sections[section_index]["edited_text"] = result.payload
        self.store.save_draft(
            project_id, service, sections=sections,
            questions=draft["questions"], origin="reviewer-edited",
            restrictions_json=draft.get("restrictions_json") or "",
            resolution_json=(json.dumps(draft["resolution"])
                             if draft.get("resolution") else ""))
        return self.get_draft(user_id, project_id, service)

    def export_document(self, user_id: str, project_id: str, service: str,
                        fmt: str) -> tuple[str, str, str]:
        """Returns (filename, content, media_type). The exported
        document is the founder's own: identifiers restored into it,
        rendered server-side from the washed draft + the project's
        token maps."""
        project = self._project(user_id, project_id)
        service = (service or "").strip().upper()
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(f"No {service} draft yet — generate one first.")
        sections = self._restore_sections(project_id, draft["sections"])
        questions = self._restore_questions(project_id, draft["questions"])
        md = populate.render_draft(
            project["label"], service, sections, questions,
            self._washed_inputs(project_id),
            model_note=f"Origin: {draft['origin']}.")
        safe_label = "".join(c if c.isalnum() or c in "-_" else "-"
                             for c in project["label"]).strip("-") or "isp"
        if (fmt or "md").lower() == "html":
            return (f"{safe_label}-{service}-isp-draft.html",
                    populate.md_to_html(
                        md, f"ISP draft — {project['label']} — {service}"),
                    "text/html; charset=utf-8")
        return (f"{safe_label}-{service}-isp-draft.md", md,
                "text/markdown; charset=utf-8")
