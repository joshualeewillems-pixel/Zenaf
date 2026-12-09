"""DocGen service — orchestration over the store, the washing glue,
the population engine and the account's governed LLM adapter.

Every model-facing string in this module is built from WASHED payloads
only. Restoration (token -> original) happens here, server-side, when
composing the founder's own views and exports — the routes return
restored text to the founder's authenticated session and washed text
nowhere else.
"""
from __future__ import annotations

from typing import Callable, Optional

from . import populate
from .extract import PdfExtractionError, extract_pdf_text
from .store import INPUT_TYPES, DocGenStore
from .templates import SERVICES, load_template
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

The material has been privacy-washed: names and identifying details appear as opaque tokens like [[WASH_REF:person_name:0123abcd...]]. Each distinct token stands for one specific person, place or detail. Keep every token EXACTLY as written — never shorten, alter or guess what a token stands for, and never replace a token with a name.

Your job in this discussion: answer the professional's questions about the material; point out what is missing for the plan's sections; ask for the specific information that would establish an incomplete section; and help reconcile differences between the historical (previous plan) and current material. Never invent facts, abilities, risks, preferences, people or plans that are not in the material. If the material does not establish something, say so plainly and name what would establish it. Historical material is history, not current observation — keep that distinction whenever you summarise."""


class DocGenService:
    def __init__(self, store: Optional[DocGenStore] = None,
                 model_factory: Optional[Callable[[str], Callable[[str], str]]] = None):
        self.store = store or DocGenStore()
        self._model_factory = model_factory or _default_model_factory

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
            out.append({**p, "drafts": self._draft_summaries(p["id"])})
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
                "total": len(secs),
                "questions": (len(draft["questions"].get("coaches", []))
                              + len(draft["questions"].get("client", []))),
                "origin": draft["origin"],
                "updated_at": draft["updated_at"],
            }
        return summaries

    def get_project(self, user_id: str, project_id: str) -> dict:
        project = self._project(user_id, project_id)
        inputs = [self._input_view(i) for i in self.store.list_inputs(project_id)]
        return {**project, "inputs": inputs,
                "drafts": self._draft_summaries(project_id)}

    def delete_project(self, user_id: str, project_id: str) -> bool:
        self._project(user_id, project_id)
        return self.store.delete_project(user_id, project_id)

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
            "created_at": row["created_at"],
        }

    def add_input(self, user_id: str, project_id: str, *, filename: str,
                  input_type: str, period: str, source: str, text: str,
                  capture: Optional[dict] = None) -> dict:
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
        result = wash_capture(text)
        trace = result.trace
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
                washed_text=None, map_id=None, trace=trace)
            return self._input_view(row)
        map_id = self.store.add_token_map(
            project_id, serialize_map(result.token_map))
        row = self.store.add_input(
            project_id, filename=filename, input_type=input_type,
            period=period or "", source=source or "", historical=historical,
            status="washed", refusal_reasons=[],
            washed_text=result.payload, map_id=map_id, trace=trace)
        return self._input_view(row)

    def add_input_pdf(self, user_id: str, project_id: str, *, filename: str,
                      input_type: str, period: str, source: str,
                      data: bytes) -> dict:
        """Upload one PDF document into the SAME protected capture
        path as pasted text: its text is extracted in-process (see
        extract.py — no external service, no OCR), then handed to
        add_input, which washes it at capture. The PDF bytes are
        never retained. A PDF that cannot be read or has no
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
            capture={"format": "pdf", "pages": pages,
                     "extracted_chars": len(text)})

    def delete_input(self, user_id: str, project_id: str, input_id: str) -> bool:
        self._project(user_id, project_id)
        if not self.store.delete_input(project_id, input_id):
            raise NotFoundError("Unknown input.")
        return True

    # -- discussion ----------------------------------------------------------
    def _discussion_context(self, project: dict) -> str:
        parts = []
        washed = self._washed_inputs(project["id"])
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
                "That message could not be washed for the model "
                f"({'; '.join(result.refusal_reasons)}). It was not sent "
                "or stored. Try rephrasing, or add the information as an "
                "uploaded input instead.")
        map_id = self.store.add_token_map(
            project_id, serialize_map(result.token_map))
        self.store.add_message(project_id, role="founder",
                               washed_text=result.payload, map_id=map_id)
        history = self.store.list_messages(project_id)[-12:]
        convo = "\n".join(
            f"{'Professional' if m['role'] == 'founder' else 'Assistant'}: "
            f"{m['washed_text']}" for m in history)
        prompt = (
            f"{DISCUSSION_INSTRUCTIONS}\n\n"
            f"WASHED MATERIAL AND DRAFT STATE:\n{self._discussion_context(project)}\n\n"
            f"DISCUSSION SO FAR:\n{convo}\n\n"
            "Reply to the professional's latest message.")
        generate = self._model(user_id)
        try:
            reply = generate(prompt)
        except Exception as exc:  # noqa: BLE001
            raise ModelUnavailableError(
                f"The model call failed ({type(exc).__name__}: {exc}). "
                "Your message was saved; try again once the model "
                "connection is working.") from exc
        self.store.add_message(project_id, role="system",
                               washed_text=reply or "")
        restored, _ = self._restore(project_id, reply or "")
        return {"reply": restored,
                "messages": self.list_messages(user_id, project_id)}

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
    def _generation_inputs(self, project_id: str) -> list[dict]:
        entries = []
        for i in self._washed_inputs(project_id):
            entries.append({
                "filename": i["filename"], "input_type": i["input_type"],
                "period": i["period"], "historical": i["historical"],
                "washed_text": i["washed_text"],
            })
        founder_msgs = [m for m in self.store.list_messages(project_id)
                        if m["role"] == "founder"]
        if founder_msgs:
            entries.append({
                "filename": "Discussion with the professional",
                "input_type": "discussion",
                "period": "current discussion",
                "historical": False,
                "washed_text": "\n\n".join(m["washed_text"]
                                           for m in founder_msgs),
            })
        return entries

    def generate(self, user_id: str, project_id: str, service: str) -> dict:
        project = self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        template_sections, _template_name = load_template(service)
        entries = self._generation_inputs(project_id)
        generate = self._model(user_id)
        sections, questions = populate.prepare_document(
            service, template_sections, entries, generate)
        model_errors = sum(1 for s in sections
                           if (s.get("generation") or {}).get("error"))
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin="model-synthesis (washed material only)")
        view = self.get_draft(user_id, project_id, service)
        view["model_errors"] = model_errors
        return view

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
            "unresolved_tokens": list(leftover),
        }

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
        self.store.save_draft(project_id, service, sections=sections,
                              questions=draft["questions"],
                              origin="reviewer-edited")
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
