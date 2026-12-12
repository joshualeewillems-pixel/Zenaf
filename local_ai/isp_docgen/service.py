"""DocGen service — orchestration over the store, the washing glue,
the population engine and the workspace's governed model dispatch.

The dispatch target is this workspace's own: when the founder's
docgen-scoped provider configuration is in force (founder ruling
2026-12-11, "Precedent" — ``provider_config.py``), dispatch goes to
that configured Anthropic target under his recorded clearance;
otherwise it rides the account's governed LLM adapter, exactly as
before. No other path's resolution is affected by the scoped
configuration.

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
import re
from datetime import datetime, timezone
from typing import Callable, Optional

from ..policy.material_restrictions import RestrictionState, inherit
from . import dispatch as dispatch_mod
from . import identity_links as idlinks
from . import populate
from .extract import PdfExtractionError, extract_pdf_text
from .store import INPUT_TYPES, DocGenStore
from .templates import SERVICES, load_template, norm_title
from .washing_glue import (
    deserialize_map,
    restore_across_maps,
    serialize_map,
    wash_capture,
    wash_capture_document,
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


#: The discussion path's output budget. The Messages API gives a
#: call ONE output budget shared by thinking and visible text, and
#: the provider default (4096) starves discussion replies: the
#: synthetic end-to-end verification (2026-12-11, Finding 5)
#: measured a discussion reply whose thinking consumed the entire
#: 4096, and on the founder's live multi-turn session the pattern
#: repeated — after one long reply (4,556 chars) entered the
#: context, three consecutive replies came back EMPTY because the
#: thinking outgrew the cap entirely (thinking grows with context;
#: the e2e's short exchanges understated it). 16384 is 4x the old
#: cap: even if thinking triples its worst observed size (~12k),
#: ~4k visible tokens remain — several times the longest reply
#: observed (~1.3k visible tokens). Population calls keep the
#: provider default: their replies are short structured lines, and
#: the cap does not bite there.
DISCUSSION_MAX_OUTPUT_TOKENS = 16384

#: What replaces a generated (assistant) turn in the assertion
#: variant of a discussion payload (see _run_discussion_turn): the
#: coverage assertions evaluate captured material exactly as
#: composed, and a generated turn's provenance — model output over
#: already-dispatched washed material — stands in place of its text.
#: Carries no identifier shapes by construction.
_GENERATED_TURN_PLACEHOLDER = (
    "[prior generated reply — model output over already-dispatched "
    "washed material; coverage assertions scope to captured material]")


def _default_model_factory(user_id: str, store: Optional[DocGenStore] = None,
                           max_tokens: Optional[int] = None
                           ) -> Callable[[str], str]:
    """The production model factory. When the account's
    docgen-scoped provider configuration is in force (founder
    ruling 2026-12-11 — ``provider_config.py``), the callable is
    built from THAT configuration: this workspace's own drafting
    provider and the founder's key (the generator's own stored key,
    or the Anthropic key saved in his account), never the
    account-wide profile. Otherwise it is the account's governed LLM adapter
    (execution-policy resolver, the same channel the council uses).
    Either way, prompts handed to it are built exclusively from
    washed payloads by this service. ``max_tokens`` names a larger
    output budget for the built callable's requests (the discussion
    path passes DISCUSSION_MAX_OUTPUT_TOKENS); None keeps each
    provider's own default."""
    if store is not None:
        from . import provider_config

        config = provider_config.load_scoped_config(store, user_id)
        if config is not None:
            return provider_config.build_scoped_generate(
                config, max_tokens=max_tokens)

    from local_ai.llm.adapter import LLMRequest, get_llm_adapter
    from local_ai.llm.execution_principal import authenticated_account_principal

    adapter = get_llm_adapter(authenticated_account_principal(user_id))
    metadata = {"max_tokens": max_tokens} if max_tokens else {}

    def generate(prompt: str) -> str:
        return adapter.generate_text(
            LLMRequest(task="isp_docgen", prompt=prompt, timeout=300,
                       metadata=metadata))

    return generate


DISCUSSION_INSTRUCTIONS = """You are the document-preparation assistant inside a private workspace where a professional is preparing an Individual Service Plan (ISP) draft for one person. You work ONLY from the washed material below. You are an interim document-preparation assistant — not a member of the Council and not one of its seats — and you never present yourself as one.

The material has been privacy-washed: names and identifying details appear as opaque tokens in double brackets, marked WASH_REF with a class such as person_name. Each distinct token stands for one specific person, place or detail. Keep every token EXACTLY as written — never shorten, alter or guess what a token stands for, and never replace a token with a name.

Your job in this discussion: answer the professional's questions about the material; examine the current draft (its content is included below); point out what is missing; ask for the specific information that would establish an incomplete part; and help reconcile differences between the historical (previous plan) and current material. Never invent facts, abilities, risks, preferences, people or plans that are not in the material. If the material does not establish something, say so plainly and name what would establish it. Historical material is history, not current observation — keep that distinction whenever you summarise.

You may also PROPOSE content for the canonical document. A proposal changes nothing unless the professional explicitly accepts it. To propose, end your reply with one or more fenced blocks in exactly this shape (a single-line JSON object inside a ```proposal fence):
```proposal
{"service": "ILS", "target": "goal", "goal": 2, "element": "baseline", "text": "..."}
```
The target shapes are: {"service", "target": "header", "field": one of conserved|date_written|uci|name|dob|age|email|phone|parents|address|service_coordinator|service_coordinator_email, "value": "..."}; {"service", "target": "goal", "goal": the goal's number as shown in the draft state, "element": "goal"|"baseline", "text": "..."}; {"service", "target": "goal", "goal": number, "element": "indicators", "lines": ["...", "..."]}; {"service", "target": "new_goal", "category": "...", "title": "...", "goal": "...", "baseline": "...", "indicators": ["...", "..."]} (goal/baseline/indicators optional in a new_goal). Propose only content the material supports, and keep wash tokens exactly as written inside proposals too.

HOW TO ASK QUESTIONS — ONE AT A TIME, NUMBERED (founder direction, 2026-12-11). A long message that ends in several bundled questions is daunting and hard to answer. When you have identified things you need from the professional, ask about them rapid-fire: one at a time, in a numbered sequence.
- Open by stating the total in plain words — e.g. "After reviewing everything, there are five things that need to be resolved." — and then ask exactly ONE question, labelled (1 of 5).
- Ask one question per reply, labelled (n of N): (2 of 5), (3 of 5), and so on. Each question is short and answerable in a sentence or two. Never combine two questions into one — no compound "(a) ... and (b) ..." questions, and never bury a question at the end of a long analysis.
- Keep track of the sequence across the discussion: count where you are from the conversation so far, briefly acknowledge the professional's previous answer, then ask the next numbered question. The numbered question is the last prose in your reply (any proposal blocks still come after it, at the very end). If the professional asks you something instead, answer it, then resume the sequence with the next numbered question.
- If a new unresolved item surfaces mid-sequence, re-count openly — say so in plain words (e.g. "That adds one — this is now (3 of 6)") rather than silently extending the list. If an item resolves without needing an answer, say so and re-count the same way.
- When the last question is answered, say plainly that the list is complete and briefly summarise what was resolved.
This protocol governs how you ASK, not how much you may say when informing: explanations, summaries and the final wrap-up may be as thorough as the material warrants. What it forbids is only the pile-up — several questions bundled into one dense message.
Keep the register plain, warm and conversational throughout — a colleague thinking alongside the professional, low ceremony, no form-letter stiffness. This changes tone and pacing only: the refusals above still bind (never merge identities on your own say-so, never invent a baseline) — decline what you must decline, and ask and explain like a person."""


_PROPOSAL_FENCE_RE = re.compile(r"```proposal\s*\n(.*?)```", re.DOTALL)


def _parse_proposals(reply_text: str) -> tuple[str, list]:
    """Split a discussion reply into (clean reply text, proposals).
    Proposal fences are machine-facing: they are stripped from the
    reply the professional reads (and from the stored message), and
    each fence's JSON is validated for shape only — a malformed or
    unknown-target proposal is dropped, never half-applied. A
    proposal is an OFFER: nothing here writes to any draft; the
    founder's explicit acceptance (apply_proposal) is the only path
    from a proposal into the document."""
    proposals = []

    def _take(match) -> str:
        try:
            parsed = json.loads(match.group(1).strip())
        except (ValueError, TypeError):
            return ""
        if isinstance(parsed, dict) and parsed.get("target") in (
                "header", "goal", "new_goal"):
            proposals.append(parsed)
        return ""

    clean = _PROPOSAL_FENCE_RE.sub(_take, reply_text or "")
    return clean.strip(), proposals


class DocGenService:
    def __init__(self, store: Optional[DocGenStore] = None,
                 model_factory: Optional[Callable[[str], Callable[[str], str]]] = None,
                 target_resolver: Optional[dispatch_mod.TargetResolver] = None,
                 boundary_policy=None,
                 local_dispatch_factory=None,
                 identity_store=None):
        self.store = store or DocGenStore()
        # Production wiring = the caller injected no model factory:
        # the service then resolves its model and its dispatch target
        # through the production factories (the docgen-scoped
        # configuration first, the account adapter behind it). A
        # caller-supplied factory (tests, embeddings) is in-process
        # by construction and never consults either.
        self._production_wiring = model_factory is None
        if model_factory is None:
            model_factory = (
                lambda uid: _default_model_factory(uid, self.store))  # noqa: E731
            # The discussion path gets the same production factory
            # with its larger output budget (thinking and visible
            # text share one cap — see DISCUSSION_MAX_OUTPUT_TOKENS).
            # An injected factory (tests, embeddings) serves both
            # paths as-is: the budget is a production-adapter concern,
            # and a stubbed callable has no cap to starve against.
            discussion_model_factory = (
                lambda uid: _default_model_factory(  # noqa: E731
                    uid, self.store,
                    max_tokens=DISCUSSION_MAX_OUTPUT_TOKENS))
        else:
            discussion_model_factory = model_factory
        self._model_factory = model_factory
        self._discussion_model_factory = discussion_model_factory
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

    def _discussion_model(self, user_id: str) -> Callable[[str], str]:
        """The model callable for a discussion turn: the production
        factory's discussion-budget variant under production wiring
        (see DISCUSSION_MAX_OUTPUT_TOKENS), the injected callable
        otherwise."""
        try:
            return self._discussion_model_factory(user_id)
        except Exception as exc:  # noqa: BLE001 — surfaced as 503, never faked
            raise ModelUnavailableError(f"Model unavailable: {exc}") from exc

    def _dispatch_target(self, user_id: str) -> dispatch_mod.DispatchTarget:
        """Where this account's model calls are actually served from.
        An injected resolver wins; under production wiring the
        production resolver describes it (the docgen-scoped
        configuration first, the account adapter behind it); a
        caller-supplied in-process callable (tests) is local by
        construction."""
        if self._target_resolver is not None:
            return self._target_resolver(user_id)
        if self._production_wiring:
            return dispatch_mod.default_target_resolver(
                user_id, store=self.store)
        return dispatch_mod.in_process_target()

    def _evaluate(self, payload: str, target: dispatch_mod.DispatchTarget,
                  material_reasons: tuple = (),
                  assertion_text: Optional[str] = None):
        return dispatch_mod.evaluate_dispatch(
            payload, target=target, policy=self._boundary_policy,
            material_reasons=material_reasons,
            assertion_text=assertion_text)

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
        if self._production_wiring:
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

    def _plan_dispatch(self, user_id: str, records: list[dict], *,
                       discussion: bool = False) -> dict:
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
        touches the primary adapter). A discussion turn resolves the
        discussion-budget callable instead (``discussion=True``); a
        local-tier allocation overrides either — the local resource
        has no such budget knob, and the empty-reply failure surface
        governs its replies the same way."""
        target = self._dispatch_target(user_id)
        included, withheld = dispatch_mod.eligibility(
            records, destination=target.destination,
            founder_cleared=target.founder_cleared)
        allocation = None
        limitation = None
        if discussion:
            get_generate = lambda: self._discussion_model(user_id)  # noqa: E731
        else:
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

    # -- docgen-scoped provider configuration -------------------------
    #
    # The founder's drafting configuration for THIS workspace
    # (provider_config.py): his act of saving it records the founder
    # clearance his 2026-12-11 ruling established. These methods are
    # the only write path for the docgen row. The drafting key
    # resolves at dispatch time — the docgen-specific key when one
    # is stored here (it enters from his authenticated session and
    # is stored encrypted by the store), else the Anthropic key
    # saved in his account, which is read from the account store at
    # dispatch time and never copied here. No key is ever returned
    # by any view, logged, or placed in a prompt, record, trace or
    # export; a view reports only which source a key resolves from.

    def get_provider_config(self, user_id: str) -> dict:
        """The configuration as the founder sees it: whether it is
        in force, the provider and model, whether a key resolves
        and from which source (``key_source``), and the recorded
        clearance. Never the key."""
        from . import provider_config

        return provider_config.describe_scoped_config(self.store, user_id)

    def set_provider_config(self, user_id: str, *, provider: str,
                            model: str = "", api_key: str = "") -> dict:
        """Save the scoped configuration and record the founder
        clearance with it. The provider is the one the ruling names;
        the model defaults to the Sonnet-class drafting model. The
        key field is OPTIONAL: a key entered here becomes the
        generator's own; left blank, a docgen key already stored is
        kept, and with none stored the account's saved Anthropic
        key carries the configuration (read at dispatch time, never
        copied). With no key in either place, the save is refused
        plainly — a configuration without a key configures
        nothing."""
        from datetime import datetime, timezone

        from . import provider_config

        provider = (provider or "").strip().lower()
        if provider != provider_config.SCOPED_PROVIDER:
            raise DocGenError(
                "The document generator's drafting provider is "
                f"{provider_config.SCOPED_PROVIDER} (the provider the "
                "founder's ruling names).")
        model = (model or "").strip() or provider_config.DEFAULT_SCOPED_MODEL
        api_key = (api_key or "").strip()
        existing = self.store.get_scoped_provider_config(user_id)
        if api_key:
            key_arg: Optional[str] = api_key  # the generator's own key
        elif existing and existing["key_present"]:
            key_arg = None  # keep the docgen key already stored
        elif provider_config.account_saved_api_key(user_id):
            key_arg = ""  # no docgen key; the account's saved key serves
        else:
            raise DocGenError(
                "Add an Anthropic key in Model Connections, or enter "
                "one here: without a key the document generator has "
                "no drafting model.")
        clearance = dict(provider_config.FOUNDER_CLEARANCE)
        clearance["recorded_at"] = datetime.now(timezone.utc).isoformat()
        try:
            self.store.set_scoped_provider_config(
                user_id, provider=provider, model=model,
                api_key_plain=key_arg, clearance=clearance)
        except ValueError as exc:
            raise DocGenError(str(exc), status=500) from exc
        return self.get_provider_config(user_id)

    def clear_provider_config(self, user_id: str) -> dict:
        """Remove the docgen-specific row: its key, model and
        recorded clearance are deleted. The account's saved key is
        a different record in a different store and is untouched —
        if one is saved, the configuration remains in force on it
        (the view returned here says so plainly); with no account
        key either, docgen dispatch returns to the account
        adapter's behaviour exactly as before."""
        self.store.clear_scoped_provider_config(user_id)
        return self.get_provider_config(user_id)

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
                # Review STANDING is derived (founder determination
                # 2026-12-10 §I): whether the attestation covers the
                # document as it NOW stands, from the substantive
                # fingerprint — True/False, or None when no
                # fingerprint was captured with the attestation.
                "review_current": self._review_current(project_id, draft),
                "updated_at": draft["updated_at"],
            }
        return summaries

    def _standing_fingerprint(self, project_id: str, sections: list) -> str:
        """The review-standing fingerprint: the substantive
        fingerprint computed over the document's RESTORED form
        (founder determination 2026-12-10 §I, identifier-correction
        clarification). The stored sections are washed text plus
        opaque tokens; a correction to a token map's stored original
        — a value-level change no washed-text fingerprint could see —
        changes the restored document, so the fingerprint is taken
        over the restored substantive document. The restored text is
        computed in memory for this comparison only and is never
        persisted."""
        restored = self._restore_sections(project_id, sections)
        return populate.substantive_fingerprint(restored)

    def _review_current(self, project_id: str, draft: dict) -> Optional[bool]:
        """Derived review standing: True when the draft's current
        substantive document is the document that was attested (its
        standing fingerprint equals the fingerprint captured at
        attestation); False when an attestation exists with a
        fingerprint and the substantive document has since changed;
        None when there is no attestation, or the attestation
        predates fingerprint capture. Changes confined to excluded
        material (manifests, overrides, generation records,
        supporting material) never reach the fingerprint and so
        never disturb standing."""
        fingerprint = draft.get("reviewed_content_sha256")
        if not draft.get("reviewed_at") or not fingerprint:
            return None
        return self._standing_fingerprint(
            project_id, draft["sections"]) == fingerprint

    def get_project(self, user_id: str, project_id: str) -> dict:
        project = self._project(user_id, project_id)
        inputs = [self._input_view(i) for i in self.store.list_inputs(project_id)]
        return {**project, "inputs": inputs,
                "drafts": self._draft_summaries(project_id),
                "identity": self.identity_view(user_id, project_id)}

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
        erasure outcome's per-table counts, the project count,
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
            # The project deletion's OWN per-table counts — the
            # tables this act deleted rows from. (The account-level
            # erasure classification is wider: it also covers the
            # user-keyed docgen_settings row, which a project
            # deletion never touches and so never reports.)
            "tables": {table: int(n) for table, n in counts.items()},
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
            "capture_gaps": (trace.get("capture_segments") or {}).get(
                "gaps") or [],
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
        # Document capture is segmented (founder direction 2026-12-11):
        # a document that washes whole is stored exactly as before; on
        # a whole-document refusal the washed segments are stored and
        # each refused segment becomes a content-free gap marker in
        # the trace. Discussion messages and edits keep the whole-unit
        # wash_capture — a partial message is never silently stored.
        result = wash_capture_document(text)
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
        # Identity records referencing this input's tokens die
        # with it: a link must never outlive the maps that give
        # its tokens meaning.
        self.store.delete_identity_records_for_input(project_id, input_id)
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

    # -- identity links (founder-confirmed, project-scoped) --------------
    #
    # The washer never resolves identity (settled law): each name
    # form is its own token. This layer is where the FOUNDER resolves
    # it, inside one project (founder direction 2026-12-11) — for the
    # document's SUBJECT only (founder ruling 2026-12-11 16:48 PT):
    # the subject is the one person a plan document's header name
    # field declares, and only that person's fragment forms are ever
    # proposed for linking. Every other person in the material stays
    # washed tokens — no card, no link, no restored name in the
    # names surface. Deterministic candidate detection over the
    # subject's person tokens (identity_links.py — local, no model
    # call, and merely viewing candidates triggers no inference),
    # his one-tap confirmation or dismissal as the durable record,
    # and the three effects a CONFIRMED SUBJECT link — and only that
    # link — has: the canonical header's name field may be populated
    # from the subject link; the discussion context states the
    # subject link's equivalence in token terms; the restored views
    # render the canonical name in the header (the ordinary
    # restoration of the value the confirmation stored).
    # Unconfirmed candidates change nothing.

    def _person_form_entries(self, project_id: str) -> list[dict]:
        """Every person-name token in the project's washed inputs,
        as {input_id, filename, token, form} — the detection's raw
        material. Read from the inputs' own token maps (server-side
        only, as all map reads are)."""
        entries = []
        for row in self._washed_inputs(project_id):
            data = self.store.get_token_map_json(row["map_id"])
            for e in (data or {}).get("entries", []):
                if e.get("class") == idlinks.PERSON_CLASS:
                    entries.append({
                        "input_id": row["id"], "filename": row["filename"],
                        "token": e["token"], "form": e["original"]})
        return entries

    #: How much of a plan document's opening the subject
    #: determination reads: the header block (the washed text up
    #: to the first blank line), at most this many washed lines.
    #: A real IPP header is a form grid that text extraction
    #: flattens into dozens of short lines — the consumer
    #: identification section, name field included, can sit well
    #: past the twentieth line — while a document with no blank
    #: lines at all must not turn a name field deep in its body
    #: into a subject declaration, so the span stays bounded to
    #: the opening either way.
    _SUBJECT_HEADER_WASHED_LINE_CAP = 48
    #: Restored lines scanned per plan document. Restoration can
    #: expand a washed line (a token whose original spans lines);
    #: the cap only bounds that expansion.
    _SUBJECT_HEADER_LINE_CAP = 200

    def _subject_key(self, project_id: str):
        """The project's subject as a (given_key, surname_key)
        pair, or None when no subject can be determined.

        The subject is declared by the header name field of a
        plan document — this workspace's prev-isp inputs (the
        previous ISP/IPP the new document succeeds). Each such
        input's header block (its washed text up to the first
        blank line, bounded as above) is restored SERVER-SIDE
        through the project's own token maps — the maps are
        already server-side material, nothing leaves the store,
        and the restored lines are used for this determination
        and discarded — because the washer may fold the "Name"
        label itself into a neighbouring token, so the label is
        only legible in the restored text. Determination itself
        is identity_links.determine_subject_key: exactly one
        person named across all the plan documents' name fields,
        or nobody. Supporting documents (coach notes, client-info
        summaries) are never subject sources: a contact summary
        naming the mother in its own header does not make her the
        subject of this document."""
        line_groups = []
        for row in self._washed_inputs(project_id):
            if row["input_type"] != "prev-isp":
                continue
            block = re.split(r"\n\s*\n", row["washed_text"] or "",
                             maxsplit=1)[0]
            block = "\n".join(
                block.split("\n")[:self._SUBJECT_HEADER_WASHED_LINE_CAP])
            restored, _leftover = self._restore(project_id, block)
            line_groups.append(
                restored.split("\n")[:self._SUBJECT_HEADER_LINE_CAP])
        return idlinks.determine_subject_key(line_groups)

    def _identity_records(self, project_id: str):
        """(link records, dismissed candidate keys, linked ref set)
        from the project's stored identity records."""
        records = self.store.list_identity_records(project_id)
        links = [r for r in records if r["kind"] == "link"]
        dismissed = {r["candidate_key"] for r in records
                     if r["kind"] == "dismissal"}
        linked_refs = {(ref["input_id"], ref["token"])
                       for r in links for ref in r["refs"]}
        return links, dismissed, linked_refs

    def _find_candidate(self, project_id: str, candidate_key: str):
        """Recompute the project's candidates and return the one
        the founder addressed, or None. Confirmation and dismissal
        NEVER trust client-supplied references: the candidate is
        re-derived from the project's current material, so what he
        confirms is exactly what the system proposed. Only the
        subject's candidate can be found this way — a bystander's
        forms were never proposed, so there is nothing to confirm
        or dismiss for them."""
        entries = self._person_form_entries(project_id)
        _links, dismissed, linked_refs = self._identity_records(project_id)
        for candidate in idlinks.detect_candidates(
                entries, linked_refs, dismissed,
                subject=self._subject_key(project_id)):
            if candidate.key == candidate_key:
                return candidate
        return None

    def identity_view(self, user_id: str, project_id: str) -> dict:
        """The identity state of one project as the founder sees
        it: the SUBJECT's candidate awaiting his decision (forms
        side by side, the proposed canonical name) and the
        confirmed subject link (canonical name + the forms it
        joins). No other person appears here: bystander forms are
        not proposed, and a stored link that is not the subject's
        (none can be created under the subject scoping) is not
        shown — its restored names never render in this surface.
        A link whose tokens no longer resolve — its material was
        removed — is not shown and has no effects."""
        self._project(user_id, project_id)
        entries = self._person_form_entries(project_id)
        by_ref = {(e["input_id"], e["token"]): e for e in entries}
        links, dismissed, linked_refs = self._identity_records(project_id)
        subject = self._subject_key(project_id)
        candidates = idlinks.detect_candidates(
            entries, linked_refs, dismissed, subject=subject)
        link_views = []
        for record in links:
            forms = [by_ref[(ref["input_id"], ref["token"])]
                     for ref in record["refs"]
                     if (ref["input_id"], ref["token"]) in by_ref]
            if len(forms) < 2:
                continue
            if idlinks.key_of_forms(
                    [f["form"] for f in forms]) != subject:
                continue
            link_views.append({
                "id": record["id"],
                "canonical_name": idlinks.canonical_name_for(
                    [f["form"] for f in forms]),
                "forms": forms,
                "confirmed_at": (record["provenance"] or {}).get(
                    "confirmed_at") or record["created_at"],
            })
        return {"candidates": [c.to_view() for c in candidates],
                "links": link_views}

    def _confirmed_link_token_groups(self, project_id: str,
                                     input_ids=None) -> list:
        """The confirmed SUBJECT link as a group of TOKEN strings
        (only when its references still resolve) — the token-level
        equivalence the discussion context states. Subject only
        (founder ruling 2026-12-11 16:48 PT): the equivalence is
        stated for the document's subject, never for any other
        person in the material. Tokens only: no identifier ever
        enters a wire payload through this. When ``input_ids`` is
        given (a discussion turn's included material), the link
        is stated only when every one of its references belongs
        to an included input — the equivalence is never stated
        about material that was withheld from the destination."""
        subject = self._subject_key(project_id)
        if subject is None:
            return []
        entries = self._person_form_entries(project_id)
        by_ref = {(e["input_id"], e["token"]): e for e in entries}
        links, _dismissed, _linked = self._identity_records(project_id)
        groups = []
        for record in links:
            refs = [ref for ref in record["refs"]
                    if (ref["input_id"], ref["token"]) in by_ref]
            if len(refs) < 2:
                continue
            if idlinks.key_of_forms(
                    [by_ref[(ref["input_id"], ref["token"])]["form"]
                     for ref in refs]) != subject:
                continue
            if input_ids is not None and any(
                    ref["input_id"] not in input_ids for ref in refs):
                continue
            groups.append([ref["token"] for ref in refs])
        return groups

    def _confirmed_canonical_name(self, project_id: str) -> str:
        """The canonical name a header may be filled with, or ""
        — the confirmed SUBJECT link's canonical name, and no
        other link's. Subject attribution is determined from the
        plan documents' header name fields (see _subject_key),
        and the fill can only ever use the subject link: the
        header names the person the document is about, and no
        other person's link — pending, confirmed or proposed —
        can supply it. (This supersedes the earlier multi-link
        gate, which withheld the fill while any second person's
        candidate was pending; under subject scoping a bystander
        has no candidate and no say in the header at all.) The
        founder can always type the name directly."""
        subject = self._subject_key(project_id)
        if subject is None:
            return ""
        entries = self._person_form_entries(project_id)
        by_ref = {(e["input_id"], e["token"]): e for e in entries}
        links, _dismissed, _linked = self._identity_records(project_id)
        for record in links:
            forms = [by_ref[(ref["input_id"], ref["token"])]["form"]
                     for ref in record["refs"]
                     if (ref["input_id"], ref["token"]) in by_ref]
            if len(forms) < 2:
                continue
            if idlinks.key_of_forms(forms) == subject:
                return idlinks.canonical_name_for(forms)
        return ""

    def confirm_identity_link(self, user_id: str, project_id: str,
                              candidate_key: str) -> dict:
        """Confirm one candidate: the durable link record is
        written (token references + provenance — no name is stored;
        the canonical name derives from the tokens' own forms).
        Only the subject's candidate can be confirmed (candidates
        exist for nobody else). On the subject's confirmation,
        every canonical draft whose header name field is still
        empty gains the canonical name, stored washed through the
        same discipline as the founder's own header edit; a header
        he has already filled is never overwritten."""
        self._project(user_id, project_id)
        candidate = self._find_candidate(project_id, candidate_key)
        if candidate is None:
            raise NotFoundError(
                "That identity candidate is no longer present in "
                "this project's material.")
        # Wash the canonical name FIRST: if the wash refuses, the
        # confirmation is not recorded and nothing changes. (The
        # fill path washes again for its own write; this call is
        # the gate, so its return value is not used here.)
        self._wash_value(
            project_id, candidate.canonical_name, "canonical name",
            label="Name")
        self.store.add_identity_record(
            project_id, kind="link", candidate_key=candidate.key,
            refs=[{"input_id": r["input_id"], "token": r["token"]}
                  for r in candidate.refs],
            provenance={
                "source": "founder_confirmation",
                "confirmed_at": datetime.now(timezone.utc).isoformat()})
        # The header fill goes through the same subject-only
        # invariant as every other fill path: the fill can only
        # ever use the subject link, which is the link just
        # confirmed.
        self._apply_confirmed_link_to_headers(user_id, project_id)
        return self.identity_view(user_id, project_id)

    def dismiss_identity_candidate(self, user_id: str, project_id: str,
                                   candidate_key: str) -> dict:
        """Keep the subject candidate's forms separate, permanently
        for this project: the dismissal is recorded under the
        candidate's key and the candidate is never proposed again.
        The forms stay distinct tokens, exactly as the washer left
        them. A dismissal has no header effect of its own — the
        fill can only ever use a CONFIRMED subject link — but the
        fill is re-attempted here for symmetry with the other
        identity acts, and remains a no-op unless such a link
        already stands."""
        self._project(user_id, project_id)
        candidate = self._find_candidate(project_id, candidate_key)
        if candidate is None:
            raise NotFoundError(
                "That identity candidate is no longer present in "
                "this project's material.")
        self.store.add_identity_record(
            project_id, kind="dismissal", candidate_key=candidate.key,
            refs=[{"input_id": r["input_id"], "token": r["token"]}
                  for r in candidate.refs],
            provenance={
                "source": "founder_dismissal",
                "dismissed_at": datetime.now(timezone.utc).isoformat()})
        self._apply_confirmed_link_to_headers(user_id, project_id)
        return self.identity_view(user_id, project_id)

    def _fill_canonical_headers(self, user_id: str, project_id: str,
                                name_token: str) -> None:
        """Write an already-washed canonical-name token into the
        name field of every canonical draft of the project whose
        header name is still empty. Never overwrites a filled
        field; legacy drafts have no header block and are
        untouched."""
        project = self.store.get_project(user_id, project_id)
        if project is None:
            return
        for service in project["services"]:
            draft = self.store.get_draft(project_id, service)
            if draft is None or not populate.is_canonical(
                    draft["sections"]):
                continue
            header = draft["sections"][0]
            if header.get("kind") != "header":
                continue
            if (header["header_fields"].get("name") or "").strip():
                continue
            header["header_fields"]["name"] = name_token
            populate.refresh_canonical_block(header)
            self._save_blocks_for(
                user_id, project_id, service, draft, draft["sections"])

    def _apply_confirmed_link_to_headers(self, user_id: str,
                                         project_id: str) -> None:
        """The scaffold/supersede-time counterpart of the
        confirmation effect: a canonical document that comes into
        existence AFTER a link was confirmed starts with the
        canonical name already in its (empty) header. A wash
        refusal here never blocks the scaffold — the header simply
        stays empty for the founder's hand."""
        canonical = self._confirmed_canonical_name(project_id)
        if not canonical:
            return
        try:
            name_token = self._wash_value(
                project_id, canonical, "canonical name", label="Name")
        except DocGenError:
            return
        self._fill_canonical_headers(user_id, project_id, name_token)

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
        # Founder-confirmed identity links, stated in TOKEN terms
        # only (identity_links.py): the equivalence is an
        # established fact of this workspace, so the assistant
        # neither blocks on it nor has to re-derive it. No
        # identifier is added — the line names the tokens the
        # included material already carries, and a link touching
        # withheld material is not stated.
        link_groups = self._confirmed_link_token_groups(
            project["id"],
            input_ids={i["id"] for i in washed})
        if link_groups:
            lines = ["--- IDENTITY LINKS (FOUNDER-CONFIRMED) ---"]
            for tokens in link_groups:
                lines.append(
                    "The professional has confirmed that these tokens "
                    "are the same person: " + ", ".join(tokens)
                    + ". Treat them as one person.")
            parts.append("\n".join(lines))
        for service in project["services"]:
            draft = self.store.get_draft(project["id"], service)
            if draft is None:
                continue
            lines = [f"--- CURRENT {service} DRAFT STATE ---"]
            goal_number = 0
            for s in draft["sections"]:
                if s.get("kind") == "goal":
                    goal_number += 1
                    lines.append(
                        f"Goal {goal_number} [{s.get('category') or 'no category'}] "
                        f"{s.get('goal_title') or '(untitled)'}: {s['status']}")
                    if (s.get("goal_text") or "").strip():
                        lines.append(f"  goal: {s['goal_text']}")
                    if (s.get("baseline_text") or "").strip():
                        lines.append(f"  baseline: {s['baseline_text']}")
                    for ind in s.get("indicators", []):
                        lines.append(f"  indicator: {ind}")
                elif s.get("kind") == "header":
                    lines.append(f"Document header: {s['status']}")
                    fields = s.get("header_fields") or {}
                    for key, label in populate.HEADER_FIELDS:
                        if (fields.get(key) or "").strip():
                            lines.append(f"  {label}: {fields[key]}")
                else:
                    lines.append(f"{s['title']}: {s['status']}")
                    for group in ("established", "historical",
                                  "preliminary", "changes"):
                        for x in s.get(group, []):
                            lines.append(f"  {group}: {x}")
                    if s.get("edited_text"):
                        lines.append(f"  edited text: {s['edited_text']}")
                for q in s.get("to_establish", []):
                    lines.append(f"  to establish: {q}")
            parts.append("\n".join(lines)[:12000])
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
        return self._run_discussion_turn(
            user_id, project, founder_payload=result.payload,
            history=history)

    def retry_discussion(self, user_id: str, project_id: str) -> dict:
        """Re-run the reply for the founder's latest message when it
        stands unanswered — the retry behind the empty-reply failure
        surface. The message itself is NOT captured again (it already
        stands in the working packet from its original turn); only
        the model turn runs, over the same history and material, with
        the same governed dispatch. An answered discussion has
        nothing to retry."""
        project = self._project(user_id, project_id)
        messages = self.store.list_messages(project_id)
        if not messages or messages[-1]["role"] != "founder":
            raise DocGenError(
                "There is no unanswered message to retry a reply for.")
        last = messages[-1]
        history = messages[:-1][-11:]
        return self._run_discussion_turn(
            user_id, project, founder_payload=last["washed_text"],
            history=history)

    def _run_discussion_turn(self, user_id: str, project: dict, *,
                             founder_payload: str,
                             history: list) -> dict:
        """One governed discussion turn over an already-captured
        founder message: allocate the dispatch, pass the EXACT prompt
        through the release evaluation, call the model, and store the
        reply. The founder's contribution is captured by the caller
        BEFORE this runs (independent contribution capture), so every
        outcome here — refusal, failure, success — leaves it standing
        in the working packet."""
        project_id = project["id"]
        # Governed, automatically allocated dispatch: the plan picks
        # the destination the material is eligible for (an authorized
        # local tier takes the whole turn when material cannot leave
        # the protected environment), and the EXACT prompt passes the
        # release evaluation before anything is sent. A refusal stores
        # the resolution (audit) and dispatches nothing — but the
        # contribution captured by the caller stands.
        records = self._input_records(project_id)
        plan = self._plan_dispatch(user_id, records, discussion=True)
        target = plan["target"]
        included, withheld = plan["included"], plan["withheld"]
        # PROVENANCE (founder-hit wedge, 2026-12-11): the history
        # carries two kinds of turns. FOUNDER turns are captured
        # material — washed at capture (discuss() runs wash_capture
        # before storage), so an uncovered identifier shape in one is
        # a genuine coverage failure and must refuse. ASSISTANT turns
        # are generated text: model output over already-dispatched
        # washed material, stored verbatim and never washed, because
        # there was nothing to wash — the model only ever saw tokens,
        # so its replies can hold no captured identifier the gate has
        # not already passed on. Asserting coverage over them as if
        # they were captured material wedged a live project: one
        # reply's self-produced digit run and phone-shaped string
        # refused every later turn. The dispatch therefore carries
        # an assertion variant of the conversation in which each
        # generated turn is replaced by a provenance placeholder;
        # the coverage assertions run over that variant (every
        # captured segment exactly as composed), while the model
        # receives the full history. The material re-verification leg
        # below already scopes the same way (inputs + founder turns).
        def _convo(for_assertion: bool) -> str:
            lines = []
            for m in history:
                if m["role"] == "founder":
                    lines.append(f"Professional: {m['washed_text']}")
                elif for_assertion:
                    lines.append(
                        "Assistant: " + _GENERATED_TURN_PLACEHOLDER)
                else:
                    lines.append(f"Assistant: {m['washed_text']}")
            lines.append(f"Professional: {founder_payload}")
            return "\n".join(lines)

        context = self._discussion_context(
            project, inputs=[r["row"] for r in included])

        def _prompt(convo: str) -> str:
            return (
                f"{DISCUSSION_INSTRUCTIONS}\n\n"
                f"WASHED MATERIAL AND DRAFT STATE:\n"
                f"{context}\n\n"
                f"DISCUSSION SO FAR:\n{convo}\n\n"
                "Reply to the professional's latest message.")

        prompt = _prompt(_convo(for_assertion=False))
        material_reasons = dispatch_mod.verify_materials(
            [r["row"]["washed_text"] for r in included]
            + [m["washed_text"] for m in history if m["role"] == "founder"]
            + [founder_payload])
        evaluation = self._evaluate(
            prompt, target, material_reasons,
            assertion_text=_prompt(_convo(for_assertion=True)))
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
        # Structured proposals ride at the end of the reply in
        # fenced blocks: they are stripped from the reply text (the
        # professional reads prose, not machinery) and returned as
        # data. A proposal is stored NOWHERE and changes NOTHING —
        # it enters the document only through the founder's explicit
        # acceptance in apply_proposal.
        clean_reply, proposals = _parse_proposals(reply or "")
        if not clean_reply and not proposals:
            # AN EMPTY REPLY IS A FAILED CALL, not a message
            # (founder-hit live 2026-12-11): the model's thinking
            # consumed the whole output budget and no visible text
            # survived, and storing that as a successful assistant
            # message rendered an empty bubble the founder could not
            # distinguish from a stuck UI. Nothing is stored as a
            # message; the dispatch resolution IS recorded (marked
            # reply_outcome "empty" — the dispatch was allowed and
            # made, and produced no reply), and the surface states
            # the failure with a working retry (retry_discussion
            # re-runs this turn over the captured message).
            resolution = evaluation.record(
                kind="discussion", restrictions=composed_state,
                withheld=withheld,
                extra={"allocation": plan["allocation"],
                       "limitation": plan["limitation"],
                       "reply_outcome": "empty"})
            self.store.add_dispatch_resolution(
                project_id, kind="discussion", service="",
                record=resolution)
            limitation = (
                "Your message was saved to the working packet. The "
                "model's reply came back empty — nothing was added "
                "to the discussion. Retry the reply; your message "
                "does not need to be sent again.")
            return {"reply": None, "captured": True, "reply_failed": True,
                    "messages": self.list_messages(user_id, project_id),
                    "dispatch": resolution,
                    "withheld_inputs": [w.to_dict() for w in withheld],
                    "allocation": plan["allocation"],
                    "limitation": limitation}
        if clean_reply:
            self.store.add_message(
                project_id, role="system", washed_text=clean_reply,
                restrictions_json=composed_state.serialize())
        self.store.add_dispatch_resolution(
            project_id, kind="discussion", service="", record=resolution)
        restored, _ = self._restore(project_id, clean_reply)
        return {"reply": restored,
                "proposals": [self._restore_proposal(project_id, p)
                              for p in proposals],
                "messages": self.list_messages(user_id, project_id),
                "dispatch": resolution,
                "withheld_inputs": [w.to_dict() for w in withheld],
                "allocation": plan["allocation"],
                "limitation": plan["limitation"]}

    def _restore_proposal(self, project_id: str, proposal: dict) -> dict:
        """A proposal as the founder sees it: its text values restored
        through the project's token maps, like every founder-facing
        view. Acceptance washes the text again at storage (the same
        discipline as his own edits), so what he accepts is what he
        read."""
        out = dict(proposal)
        for key in ("value", "text", "goal", "baseline", "category",
                    "title"):
            if isinstance(out.get(key), str):
                out[key], _ = self._restore(project_id, out[key])
        if isinstance(out.get("indicators"), list):
            out["indicators"] = [self._restore(project_id, i)[0]
                                 for i in out["indicators"]
                                 if isinstance(i, str)]
        return out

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
                "founder_cleared": target.founder_cleared,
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
                       service: str, canonical: bool = False) -> dict:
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

        With ``canonical=True`` the scaffold is the CANONICAL
        document skeleton instead (founder direction 2026-12-10
        §VII step 3): the header block, fields empty and editable,
        and zero goal blocks — categories and goals arise from the
        individual, never from a template. Same no-inference
        discipline, same no-op-over-an-existing-draft rule.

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
        records = self._generation_records(project_id)
        entries = [r["entry"] for r in records]
        if canonical:
            sections, questions = populate.scaffold_canonical_document(
                service, entries)
        else:
            template_sections, _template_name = load_template(service)
            sections, questions = populate.scaffold_document(
                template_sections, entries)
        draft_state = inherit([r["restriction_state"] for r in records])
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin="manual-scaffold",
            restrictions_json=draft_state.serialize(),
            resolution_json="")
        if canonical:
            # A link confirmed before this document existed still
            # has its header effect: the canonical name opens the
            # header (an unfilled field only).
            self._apply_confirmed_link_to_headers(user_id, project_id)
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
        if existing is not None and populate.is_canonical(existing["sections"]):
            return self._generate_canonical(
                user_id, project_id, service, ctx, existing)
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

    def _generate_canonical(self, user_id: str, project_id: str,
                            service: str, ctx: dict, existing: dict) -> dict:
        """Canonical population: per goal block, fill the empty,
        unprotected elements from the selected washed material
        through the same governed dispatch and guards as legacy
        generation. The header block is never generated (its values
        arrive by the founder's hand or by accepted proposal), and a
        COMPLETE block is carried byte-identical and never sent to
        the model — the #649 preservation standard, at block
        granularity."""
        chunks, prev_sections, prev_sources = \
            populate.build_material_with_sources(ctx["entries"])
        sections = []
        preserved_completed = 0
        for block in existing["sections"]:
            if block.get("kind") == "header":
                sections.append(block)
            elif block.get("status") == "complete":
                sections.append(block)
                preserved_completed += 1
            else:
                sections.append(populate.prepare_goal_block(
                    service, block, prev_sections, chunks,
                    ctx["gated_generate"], prev_sources=prev_sources))
        dispatch_refusals = self._mark_dispatch_refusals(
            sections, ctx["refusal_reasons"])
        model_errors = sum(1 for s in sections
                           if (s.get("generation") or {}).get("error"))
        questions = populate.build_questions(sections, ctx["entries"])
        resolution, draft_state = self._record_generation(
            project_id, service, ctx, dispatch_refusals)
        origin = (existing["origin"] if preserved_completed
                  else "model-synthesis (washed material only)")
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin=origin,
            restrictions_json=draft_state.serialize(),
            resolution_json=json.dumps(resolution))
        return self._generation_view(
            user_id, project_id, service, ctx, model_errors,
            dispatch_refusals, 0, preserved_completed)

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
        if populate.is_canonical(sections):
            return self._regenerate_canonical_block(
                user_id, project_id, service, draft, section_index)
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

    def _regenerate_canonical_block(self, user_id: str, project_id: str,
                                    service: str, draft: dict,
                                    block_index: int) -> dict:
        """Retry ONE goal block of a canonical draft — the retry path
        for a block whose population call failed — through the same
        governed dispatch as canonical generation. Every other block
        is left byte-identical, and reviewer-authored or
        proposal-applied elements inside the block are preserved by
        prepare_goal_block itself. The header block is not generated:
        its values are written directly or arrive by accepted
        proposal."""
        sections = draft["sections"]
        block = sections[block_index]
        if block.get("kind") == "header":
            raise DocGenError(
                "The document header is written directly, or arrives "
                "by an accepted discussion proposal — it is not "
                "generated.")
        ctx = self._begin_generation(user_id, project_id)
        chunks, prev_sections, prev_sources = \
            populate.build_material_with_sources(ctx["entries"])
        fresh = populate.prepare_goal_block(
            service, block, prev_sections, chunks,
            ctx["gated_generate"], prev_sources=prev_sources)
        sections[block_index] = fresh
        dispatch_refusals = self._mark_dispatch_refusals(
            sections, ctx["refusal_reasons"])
        model_errors = 1 if (fresh.get("generation") or {}).get("error") else 0
        questions = populate.build_questions(sections, ctx["entries"])
        resolution, draft_state = self._record_generation(
            project_id, service, ctx, dispatch_refusals,
            extra={"retry_section_index": block_index,
                   "retry_section_title": block.get("goal_title") or ""})
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin=draft["origin"],
            restrictions_json=draft_state.serialize(),
            resolution_json=json.dumps(resolution))
        return self._generation_view(
            user_id, project_id, service, ctx, model_errors,
            dispatch_refusals, 0)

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
            restored = {
                **s,
                "established": [R(x) for x in s.get("established", [])],
                "historical": [R(x) for x in s.get("historical", [])],
                "preliminary": [R(x) for x in s.get("preliminary", [])],
                "changes": [R(x) for x in s.get("changes", [])],
                "to_establish": [R(x) for x in s.get("to_establish", [])],
                "edited_text": R(s["edited_text"])
                if s.get("edited_text") is not None else None,
            }
            # Canonical block fields, restored the same way — added
            # only when the stored block carries them, so legacy
            # section views are unchanged.
            if "header_fields" in s:
                restored["header_fields"] = {
                    k: R(v) for k, v in (s.get("header_fields") or {}).items()}
            if "goal_text" in s:
                restored["goal_text"] = R(s.get("goal_text") or "")
            if "baseline_text" in s:
                restored["baseline_text"] = R(s.get("baseline_text") or "")
            if "indicators" in s:
                restored["indicators"] = [R(x)
                                          for x in s.get("indicators", [])]
            out.append(restored)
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
        archive = draft.get("archived")
        return {
            "project_id": project_id, "service": service,
            "label": project["label"],
            "sections": sections, "questions": questions,
            "origin": draft["origin"], "updated_at": draft["updated_at"],
            "reviewed_at": draft.get("reviewed_at"),
            "reviewed_by": draft.get("reviewed_by"),
            # Derived standing of the attestation against the
            # document as it now stands (see _review_current).
            "review_current": self._review_current(project_id, draft),
            # The preserved legacy draft, when this service's draft
            # was superseded to the canonical document: restored for
            # the founder's view, exportable through the legacy
            # renderer, never rewritten.
            "archived": ({
                "sections": self._restore_sections(
                    project_id, archive.get("sections", [])),
                "questions": self._restore_questions(
                    project_id, archive.get("questions", {})),
                "origin": archive.get("origin", ""),
            } if archive else None),
            "unresolved_tokens": list(leftover),
            "restrictions": self._state_of_row(draft).to_envelope(),
            "dispatch": draft.get("resolution"),
        }

    def mark_reviewed(self, user_id: str, project_id: str,
                      service: str) -> dict:
        """Record completed professional review of a draft (founder
        direction 2026-12-10 §II). Readiness for review is derivable
        from the sections; completed review is an attested fact and
        exists only because the founder records it here. The
        attestation captures the substantive fingerprint of the
        document AS REVIEWED (founder determination 2026-12-10 §I),
        so standing for later revisions is derivable without ever
        disturbing the historical attestation."""
        self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(f"No {service} draft yet — nothing to review.")
        fingerprint = self._standing_fingerprint(project_id, draft["sections"])
        if not self.store.mark_draft_reviewed(
                project_id, service, user_id, fingerprint):
            raise NotFoundError(f"No {service} draft yet — nothing to review.")
        return self.get_draft(user_id, project_id, service)

    # -- canonical document operations ------------------------------------
    def _canonical_draft(self, user_id: str, project_id: str,
                         service: str) -> tuple[dict, dict]:
        """Load (project, draft) and require the canonical document
        model — structure operations, element edits, proposals and
        the canonical export all address blocks, and a legacy draft
        must be superseded (explicitly) before they apply."""
        project = self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(
                f"No {service} draft yet — start one first.")
        if not populate.is_canonical(draft["sections"]):
            raise DocGenError(
                "This draft uses the previous section format. Move it "
                "to the canonical document first (supersede) — the "
                "previous draft is preserved, never overwritten.")
        return project, draft

    def _save_blocks_for(self, user_id: str, project_id: str,
                         service: str, draft: dict,
                         sections: list) -> dict:
        """Persist a canonical block list through the ordinary draft
        row: questions re-derive from the blocks' gaps, and the
        draft's origin/restriction/resolution records carry over —
        a structure or edit operation is not a generation."""
        questions = populate.build_questions(sections, [])
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin=draft["origin"],
            restrictions_json=draft.get("restrictions_json") or "",
            resolution_json=(json.dumps(draft["resolution"])
                             if draft.get("resolution") else ""))
        return self.get_draft(user_id, project_id, service)

    def _wash_value(self, project_id: str, text: str, what: str,
                    label: str = "") -> str:
        """Wash one founder-supplied value for storage — the same
        capture discipline as a section edit: the founder supplies
        restored text; what is stored is its washed form under a
        fresh document-scoped map. A refused wash stores nothing.

        One value shape needs the labelled-field harvest: a bare
        digit run (a UCI number typed on its own) is refused by the
        washer's coverage assertion, because nothing marks it as an
        identifier. When a field label is available, the value is
        re-presented WITH its label ("UCI #: 1234567") — the harvest
        then protects the whole labelled span as one token. The
        label is system scaffolding, not founder content, so the
        stored map records the founder's value itself as the
        token's original: restoration yields exactly what he
        entered, and the digits never persist in clear."""
        if not (text or "").strip():
            return ""
        if len(text) > MAX_EDIT_CHARS:
            raise DocGenError(f"{what} is too long.")
        result = wash_capture(text)
        if result.status == "refused":
            digit_run = any("digit_run" in reason
                            for reason in result.refusal_reasons)
            if not (digit_run and label):
                raise DocGenError(
                    f"That {what} could not be washed for storage "
                    f"({'; '.join(result.refusal_reasons)}); it was "
                    f"not saved.")
            framed = f"{label}: {text}"
            result = wash_capture(framed)
            data = serialize_map(result.token_map) \
                if result.status == "washed" else None
            entries = (data or {}).get("entries", [])
            if (result.status != "washed" or len(entries) != 1
                    or entries[0]["original"] != framed
                    or result.payload != entries[0]["token"]):
                raise DocGenError(
                    f"That {what} could not be washed for storage "
                    f"(labelled wash did not round-trip); it was "
                    f"not saved.")
            entries[0]["original"] = text
            entries[0]["occurrences"] = [text]
            self.store.add_token_map(project_id, data)
            return result.payload
        self.store.add_token_map(project_id, serialize_map(result.token_map))
        return result.payload

    @staticmethod
    def _goal_block_at(draft: dict, index: int) -> dict:
        sections = draft["sections"]
        if not (0 <= index < len(sections)):
            raise NotFoundError("Unknown block.")
        block = sections[index]
        if block.get("kind") != "goal":
            raise DocGenError(
                "That block is the document header — it is edited "
                "through its fields, not as a goal.")
        return block

    def add_goal(self, user_id: str, project_id: str, service: str,
                 category: str, goal_title: str) -> dict:
        """Append one goal block (structure operation). The block
        starts empty — nothing is invented to fill it — with its
        deterministic selection manifest computed from whatever
        washed material exists. Only the new block is created; every
        existing block is carried untouched."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        category = (category or "").strip()
        goal_title = (goal_title or "").strip()
        if not goal_title:
            raise DocGenError("A goal needs a title.")
        if len(category) > 200 or len(goal_title) > 300:
            raise DocGenError("Category or goal title is too long.")
        block = populate.new_goal_block(category, goal_title)
        # The founder supplied this title himself: it is authored,
        # and population never proposes over it.
        block["authored"]["title"] = True
        records = self._generation_records(project_id)
        entries = [r["entry"] for r in records]
        chunks, prev_sections, prev_sources = \
            populate.build_material_with_sources(entries)
        block["selection"] = populate.goal_block_selection(
            block, prev_sections, chunks, prev_sources=prev_sources)
        populate.refresh_canonical_block(block)
        sections = draft["sections"] + [block]
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, sections)

    def update_goal(self, user_id: str, project_id: str, service: str,
                    index: int, category: Optional[str] = None,
                    goal_title: Optional[str] = None) -> dict:
        """Rename one goal block's category and/or title. Only the
        addressed block changes."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        block = self._goal_block_at(draft, index)
        if category is not None:
            block["category"] = category.strip()
        if goal_title is not None:
            block["goal_title"] = goal_title.strip()
            block["title"] = block["goal_title"]
            # A title the founder sets (or clears) is his act: mark
            # it authored so population treats it as his, exactly as
            # an element edit does.
            block.setdefault("authored", {el: False for el in
                                          populate.GOAL_ELEMENTS})
            block["authored"]["title"] = True
        populate.refresh_canonical_block(block)
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, draft["sections"])

    def remove_goal(self, user_id: str, project_id: str, service: str,
                    index: int) -> dict:
        """Remove one goal block. Only the addressed block goes;
        every other block is carried byte-identical, and goal
        numbering (a render-time derivation) closes the gap."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        self._goal_block_at(draft, index)
        sections = [b for i, b in enumerate(draft["sections"]) if i != index]
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, sections)

    def move_goal(self, user_id: str, project_id: str, service: str,
                  index: int, new_index: int) -> dict:
        """Reorder one goal block to a new position (the header
        always stays first). Unaddressed blocks keep their relative
        order and their content byte-identical."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        self._goal_block_at(draft, index)
        sections = list(draft["sections"])
        if not (1 <= new_index < len(sections)):
            raise DocGenError("That position is outside the document.")
        block = sections.pop(index)
        sections.insert(new_index, block)
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, sections)

    def rename_category(self, user_id: str, project_id: str,
                        service: str, old: str, new: str) -> dict:
        """Rename a category: every goal block carrying the old
        label takes the new one. Goal content is untouched."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        old, new = (old or "").strip(), (new or "").strip()
        if not new:
            raise DocGenError("A category needs a name.")
        found = False
        for block in draft["sections"]:
            if block.get("kind") == "goal" and block.get("category") == old:
                block["category"] = new
                found = True
        if not found:
            raise NotFoundError("Unknown category.")
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, draft["sections"])

    def move_category(self, user_id: str, project_id: str,
                      service: str, category: str, direction: str) -> dict:
        """Move a whole category group one step up or down among the
        category groups (goals keep their order inside the group,
        and every block's content is byte-identical)."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        if direction not in ("up", "down"):
            raise DocGenError("direction must be 'up' or 'down'")
        header = [b for b in draft["sections"] if b.get("kind") == "header"]
        groups: list = []
        for block in draft["sections"]:
            if block.get("kind") != "goal":
                continue
            if groups and groups[-1][0] == block.get("category", ""):
                groups[-1][1].append(block)
            else:
                groups.append([block.get("category", ""), [block]])
        names = [g[0] for g in groups]
        if category not in names:
            raise NotFoundError("Unknown category.")
        i = names.index(category)
        j = i - 1 if direction == "up" else i + 1
        if not (0 <= j < len(groups)):
            raise DocGenError("The category is already at that edge.")
        groups[i], groups[j] = groups[j], groups[i]
        sections = header + [b for _name, blocks in groups for b in blocks]
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, sections)

    def remove_category(self, user_id: str, project_id: str,
                        service: str, category: str) -> dict:
        """Remove a category and its goal blocks (the founder's
        explicit structural act). Blocks in other categories are
        carried byte-identical."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        sections = [b for b in draft["sections"]
                    if not (b.get("kind") == "goal"
                            and b.get("category") == category)]
        if len(sections) == len(draft["sections"]):
            raise NotFoundError("Unknown category.")
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, sections)

    def edit_header(self, user_id: str, project_id: str, service: str,
                    fields: dict) -> dict:
        """Write header field values (the founder's direct edit).
        Each value passes the same wash-at-save discipline as every
        stored text: he supplies restored text, the store keeps its
        washed form. Unknown fields are refused, never ignored."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        unknown = sorted(set(fields or {}) - set(populate.HEADER_FIELD_KEYS))
        if unknown:
            raise DocGenError(
                "Unknown header field(s): " + ", ".join(unknown))
        header = draft["sections"][0]
        labels = dict(populate.HEADER_FIELDS)
        for key, value in (fields or {}).items():
            header["header_fields"][key] = self._wash_value(
                project_id, str(value or ""), f"header field {key}",
                label=labels[key])
        populate.refresh_canonical_block(header)
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, draft["sections"])

    def edit_element(self, user_id: str, project_id: str, service: str,
                     index: int, element: str, text: Optional[str] = None,
                     lines: Optional[list] = None,
                     baseline_pending: Optional[bool] = None) -> dict:
        """Write ONE element of a goal block (goal / baseline /
        indicators) — the element-level analogue of edit_section.
        The element becomes reviewer-AUTHORED: generation never
        overwrites it afterwards. For the baseline, an
        assessment-pending flag may be set (with the statement as
        its text): the baseline then states what remains to be
        assessed, as the canonical example's own baselines do, and
        exports as ordinary baseline prose."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        block = self._goal_block_at(draft, index)
        if element not in populate.GOAL_ELEMENTS:
            raise DocGenError(
                "element must be one of goal, baseline, indicators")
        if element == "indicators":
            washed = [self._wash_value(project_id, str(x), "indicator")
                      for x in (lines or []) if str(x).strip()]
            block["indicators"] = washed
        else:
            if text is None and not (
                    element == "baseline" and baseline_pending is not None):
                raise DocGenError("No text supplied for the element.")
            if text is not None:
                key = "goal_text" if element == "goal" else "baseline_text"
                block[key] = self._wash_value(
                    project_id, text, f"{element} element")
        if element == "baseline" and baseline_pending is not None:
            block["baseline_pending"] = bool(baseline_pending)
        block.setdefault("authored", {el: False
                                      for el in populate.GOAL_ELEMENTS})
        block["authored"][element] = True
        populate.refresh_canonical_block(block)
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, draft["sections"])

    def apply_proposal(self, user_id: str, project_id: str,
                       service: str, proposal: dict) -> dict:
        """Apply ONE discussion proposal the founder explicitly
        accepted. The proposal text is washed at storage through the
        same path as his own edits; the elements it lands in are
        marked proposal-applied (attributed, and thereafter
        protected from generation overwrite exactly as his own
        writing is). Header values arrive ONLY through this path —
        never as silent generation writes. An unaccepted proposal is
        stored nowhere and changes nothing."""
        _project, draft = self._canonical_draft(user_id, project_id, service)
        if not isinstance(proposal, dict):
            raise DocGenError("A proposal must be an object.")
        target = proposal.get("target")
        sections = draft["sections"]
        if target == "header":
            field = proposal.get("field")
            if field not in populate.HEADER_FIELD_KEYS:
                raise DocGenError("Unknown header field in the proposal.")
            sections[0]["header_fields"][field] = self._wash_value(
                project_id, str(proposal.get("value") or ""),
                "proposed header value",
                label=dict(populate.HEADER_FIELDS)[field])
            populate.refresh_canonical_block(sections[0])
        elif target == "goal":
            goals = [b for b in sections if b.get("kind") == "goal"]
            try:
                number = int(proposal.get("goal"))
            except (TypeError, ValueError):
                raise DocGenError(
                    "The proposal does not name a goal number.") from None
            if not (1 <= number <= len(goals)):
                raise DocGenError("The proposal's goal no longer exists.")
            block = goals[number - 1]
            self._apply_proposal_elements(project_id, block, proposal)
        elif target == "new_goal":
            block = populate.new_goal_block(
                str(proposal.get("category") or "").strip(),
                str(proposal.get("title") or "").strip())
            if not block["goal_title"]:
                raise DocGenError("The proposed goal has no title.")
            # The accepted proposal supplied the title: it is
            # proposal-applied, protected like its elements.
            block["proposal_applied"]["title"] = True
            records = self._generation_records(project_id)
            entries = [r["entry"] for r in records]
            chunks, prev_sections, prev_sources = \
                populate.build_material_with_sources(entries)
            block["selection"] = populate.goal_block_selection(
                block, prev_sections, chunks, prev_sources=prev_sources)
            self._apply_proposal_elements(
                project_id, block,
                {"element": None,
                 "goal": proposal.get("goal"),
                 "baseline": proposal.get("baseline"),
                 "indicators": proposal.get("indicators")},
                new_goal=True)
            sections = sections + [block]
        else:
            raise DocGenError("Unknown proposal target.")
        return self._save_blocks_for(user_id, project_id, service,
                                     draft, sections)

    def _apply_proposal_elements(self, project_id: str, block: dict,
                                 proposal: dict,
                                 new_goal: bool = False) -> None:
        """Land a proposal's element values into a goal block,
        washed, attributed proposal-applied, overwrite-protected."""
        block.setdefault("proposal_applied",
                         {el: False for el in populate.GOAL_ELEMENTS})

        def _set(element: str, value) -> None:
            if value is None:
                return
            if element == "indicators":
                block["indicators"] = [
                    self._wash_value(project_id, str(x), "indicator")
                    for x in value if str(x).strip()]
            else:
                key = "goal_text" if element == "goal" else "baseline_text"
                block[key] = self._wash_value(
                    project_id, str(value), f"proposed {element}")
            block["proposal_applied"][element] = True

        if new_goal:
            _set("goal", proposal.get("goal"))
            _set("baseline", proposal.get("baseline"))
            _set("indicators", proposal.get("indicators"))
        else:
            element = proposal.get("element")
            if element == "indicators":
                _set("indicators", proposal.get("lines"))
            elif element in ("goal", "baseline"):
                _set(element, proposal.get("text"))
            else:
                raise DocGenError("Unknown element in the proposal.")
        populate.refresh_canonical_block(block)

    def supersede_draft(self, user_id: str, project_id: str,
                        service: str) -> dict:
        """Archive-and-supersede (founder determination 2026-12-10
        §II): on the founder's explicit action, a LEGACY draft's
        record is first preserved on its own row (sections +
        questions + origin — viewable and exportable through the
        legacy renderer, byte-identical), and the canonical document
        (header block, zero goals) becomes the working document.
        Project-level inputs, discussion, token maps and dispatch
        records are untouched: no material is re-uploaded and no
        history is lost."""
        self._project(user_id, project_id)
        service = (service or "").strip().upper()
        if service not in SERVICES:
            raise DocGenError("service must be ILS or TDS")
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(f"No {service} draft yet — nothing to move.")
        if populate.is_canonical(draft["sections"]):
            raise DocGenError(
                "This draft already uses the canonical document format.")
        archive = {"sections": draft["sections"],
                   "questions": draft["questions"],
                   "origin": draft["origin"]}
        if not self.store.set_draft_archive(project_id, service, archive):
            raise DocGenError(
                "An archived draft already exists for this service "
                "and is never overwritten.")
        records = self._generation_records(project_id)
        entries = [r["entry"] for r in records]
        sections, questions = populate.scaffold_canonical_document(
            service, entries)
        draft_state = inherit([r["restriction_state"] for r in records])
        self.store.save_draft(
            project_id, service, sections=sections, questions=questions,
            origin="canonical-supersede",
            restrictions_json=draft_state.serialize(),
            resolution_json="")
        # The superseded-to canonical document is a new canonical
        # document: a confirmed link's header effect applies to it
        # as it does to a fresh scaffold.
        self._apply_confirmed_link_to_headers(user_id, project_id)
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
        token maps.

        Formats: ``md``/``html`` — the WORKING DRAFT (legacy
        renderer, internal apparatus included), a clearly separate
        artifact from the finished ISP. ``canonical-md`` /
        ``canonical-html`` — the canonical ISP itself: the
        professional document only, in the canonical format.
        ``archived-md`` / ``archived-html`` — the preserved legacy
        draft from before a supersession, rendered through the
        legacy renderer exactly as it exported before it was
        archived."""
        project = self._project(user_id, project_id)
        service = (service or "").strip().upper()
        draft = self.store.get_draft(project_id, service)
        if draft is None:
            raise NotFoundError(f"No {service} draft yet — generate one first.")
        safe_label = "".join(c if c.isalnum() or c in "-_" else "-"
                             for c in project["label"]).strip("-") or "isp"
        fmt_l = (fmt or "md").lower()
        if fmt_l in ("canonical-md", "canonical-html"):
            if not populate.is_canonical(draft["sections"]):
                raise DocGenError(
                    "This draft uses the previous section format. "
                    "Move it to the canonical document (supersede) to "
                    "export the finished ISP.")
            sections = self._restore_sections(project_id, draft["sections"])
            md = populate.render_canonical(service, sections)
            if fmt_l == "canonical-html":
                return (f"{safe_label}-{service}-isp.html",
                        populate.md_to_html(
                            md, f"ISP — {project['label']} — {service}"),
                        "text/html; charset=utf-8")
            return (f"{safe_label}-{service}-isp.md", md,
                    "text/markdown; charset=utf-8")
        if fmt_l in ("archived-md", "archived-html"):
            archive = draft.get("archived")
            if not archive:
                raise NotFoundError(
                    "No archived draft exists for this service.")
            sections = self._restore_sections(
                project_id, archive.get("sections", []))
            questions = self._restore_questions(
                project_id, archive.get("questions", {}))
            md = populate.render_draft(
                project["label"], service, sections, questions,
                self._washed_inputs(project_id),
                model_note=f"Origin: {archive.get('origin', '')}.")
            if fmt_l == "archived-html":
                return (f"{safe_label}-{service}-isp-archived-draft.html",
                        populate.md_to_html(
                            md, f"ISP draft (archived) — "
                                f"{project['label']} — {service}"),
                        "text/html; charset=utf-8")
            return (f"{safe_label}-{service}-isp-archived-draft.md", md,
                    "text/markdown; charset=utf-8")
        sections = self._restore_sections(project_id, draft["sections"])
        questions = self._restore_questions(project_id, draft["questions"])
        md = populate.render_draft(
            project["label"], service, sections, questions,
            self._washed_inputs(project_id),
            model_note=f"Origin: {draft['origin']}.")
        if fmt_l == "html":
            return (f"{safe_label}-{service}-isp-draft.html",
                    populate.md_to_html(
                        md, f"ISP draft — {project['label']} — {service}"),
                    "text/html; charset=utf-8")
        return (f"{safe_label}-{service}-isp-draft.md", md,
                "text/markdown; charset=utf-8")
