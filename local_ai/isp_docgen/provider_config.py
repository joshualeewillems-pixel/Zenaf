"""Docgen-scoped provider configuration + founder clearance.

Founder ruling 2026-12-11 ("Precedent", 14:39 PT): washed material
from his ISP workspaces may be dispatched to Anthropic on the
strip-then-run practice; the BAA does not gate this. Anthropic
remains the provider. This module is the configuration that ruling
authorizes — and its boundary:

- The configuration is DOCGEN-SCOPED. Its provider/model/clearance
  record lives in the docgen store (``docgen_settings``), it is
  consulted ONLY by the docgen dispatch path
  (``dispatch.default_target_resolver`` and
  ``service._default_model_factory``), and it changes no other
  path's target resolution: the account LLM profile is neither read
  nor written here, so Council, Vision Execution, Talk, derivation
  and every other profile consumer resolve exactly as they did
  before (the blast-radius establishment,
  ``adapter-defaults-blast-radius-establishment-2026-12-11.md``).
  The narrower separation this implements is the one that
  establishment specified: docgen-scoped provider/model fields
  consulted by the two docgen resolution points, plus one storage
  addition.

- The API key is the founder's own Anthropic key, resolved at
  dispatch time from the FIRST of two sources, in this order:
  (a) a docgen-specific key he entered for this workspace, stored
  encrypted in ``docgen_settings`` through the app's
  settings-encryption helper (the Fernet path that protects token
  maps and BYOK credentials); else (b) the Anthropic key he
  already saved in his account (the Model Connections credential
  store — read here through that store's own decrypted-read, the
  same read every account cloud path makes; READ-ONLY: this module
  never writes that store, and the account key is never copied
  into the docgen store). The correction that added source (b)
  is the founder's own (2026-12-11): he already had an Anthropic
  key saved in Zenaf, and the generator uses it — he pastes
  nothing twice. Environment variables are deliberately NOT a
  source: the fallback is the saved credential, by name. Either
  way the key is decrypted only in-process at dispatch time to
  build the adapter. It is never logged, never placed in a prompt,
  a dispatch record, a trace or an export, and no view ever
  returns it — a view reports only WHICH source a key resolves
  from (``key_source``: "docgen" | "account" | None).

- THE CLEARANCE is a recorded policy fact, not a silent default:
  ``FOUNDER_CLEARANCE`` (below) is the ruling's record in this
  module, and saving the configuration also records it in the
  stored row; a STORED row without the recorded clearance
  configures nothing. When the configuration is in force, washed
  material in the founder's ISP workspaces is cleared for dispatch
  to the configured target — within docgen dispatch only. Material
  restriction labels still bind (a record carrying an external-bar
  constraint is withheld exactly as before; union inheritance is
  untouched), unwashed material still never dispatches (nothing
  unwashed exists in the store), and every other context evaluates
  unknown-provenance material exactly as it did before.

- The adapter call shape is the production Anthropic Messages path
  (``POST /v1/messages`` via the resolver's cloud adapter building
  block) — no Files API, no Batch API. Prompts handed to it are
  built exclusively from washed payloads by the service, and every
  dispatch still passes the governed release evaluation in
  ``dispatch.py`` before the model is called.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

#: The provider the founder's ruling names. The scoped configuration
#: accepts this provider only — the ruling is Anthropic-specific,
#: and a field that silently accepted any provider would exceed it.
SCOPED_PROVIDER = "anthropic"

#: The drafting model: Sonnet-class, per the ruling's direction
#: (capable, eligible). The model id is the current Sonnet-class
#: id, verified live against the founder's account 2026-12-11;
#: the dated id the execution-policy documents reference
#: (claude-sonnet-4-20250514) has been retired at Anthropic and
#: answers 404. The adapter's own default (claude-haiku-4-5) is a
#: test/utility default, NOT the drafting model. The founder may
#: name another model when saving the configuration; this is the
#: default the settings surface pre-fills.
DEFAULT_SCOPED_MODEL = "claude-sonnet-5"

#: The founder clearance, recorded verbatim in the configuration
#: when the founder saves it. ``recorded_at`` is added at save time
#: by the service. This record is the release-evaluation change's
#: authority: it exists as data, is returned by the configuration
#: view (never the key), and is named in every dispatch resolution
#: the scoped target serves.
FOUNDER_CLEARANCE = {
    "ruling": "precedent_strip_then_run",
    "ruled_on": "2026-12-11",
    "scope": "isp_docgen_washed_material_only",
    "statement": (
        "Founder ruling 2026-12-11 ('Precedent'): washed material "
        "in the founder's ISP document-generator workspaces is "
        "cleared for dispatch to the configured Anthropic target "
        "on the strip-then-run practice; the BAA does not gate "
        "this dispatch. The clearance applies only within ISP "
        "docgen dispatch; material restriction labels still bind."
    ),
}


@dataclass(frozen=True)
class ScopedProviderConfig:
    """The in-force docgen-scoped configuration. ``api_key`` is the
    decrypted key, held in memory only, for adapter construction;
    ``key_source`` names where it resolved from ("docgen" — the
    workspace's own stored key; "account" — the key saved in the
    account's credential store)."""

    provider: str
    model: str
    api_key: str
    clearance: dict
    key_source: str


def account_saved_api_key(user_id: str) -> Optional[str]:
    """The Anthropic key saved in the account's credential store
    (Model Connections), decrypted in-process through that store's
    own read — the same read every account cloud path makes.
    READ-ONLY: nothing here writes that store, and the key is
    never copied into the docgen store. None when the account has
    no saved Anthropic key or the saved key cannot be decrypted
    (a key that cannot be read configures nothing — that store's
    own discipline)."""
    try:
        from local_ai.vision_execution import storage as _ve_storage

        key = _ve_storage.get_decrypted_llm_api_key(user_id, SCOPED_PROVIDER)
        if key and str(key).strip():
            return str(key).strip()
    except Exception:  # noqa: BLE001 — an unreadable store is no key
        return None
    return None


def resolve_scoped_key(store, user_id: str) -> tuple[Optional[str], Optional[str]]:
    """Resolve the drafting key in the founder's order: (a) the
    docgen-specific key when one is stored and decrypts; else
    (b) the Anthropic key saved in the account. Returns
    ``(key, key_source)`` — ``(None, None)`` when neither source
    yields a key. The key is decrypted in memory only, at dispatch
    time; it is never copied between stores."""
    try:
        key = store.get_scoped_provider_api_key(user_id)
    except Exception:  # noqa: BLE001 — an unreadable key is no key
        key = None
    if key:
        return key, "docgen"
    key = account_saved_api_key(user_id)
    if key:
        return key, "account"
    return None, None


def load_scoped_config(store, user_id: str) -> Optional[ScopedProviderConfig]:
    """Load the account's in-force scoped configuration, or None
    when none is in force. In force requires ALL of: the ruled
    provider, a recorded founder clearance, and a key that resolves
    from one of the two sources (the docgen store first, then the
    account's saved credential). The provider/model/clearance of
    record are the stored row's when the founder saved one; with no
    stored row they are the ruled constants in this module — the
    ruling itself is the configuration's authority, and the
    account's saved key carries it, so the founder pastes nothing.
    A stored row that names another provider, or that lacks the
    recorded clearance, configures nothing. Any failure while
    probing reads as "not configured" — the probe discipline
    ``dispatch.default_local_dispatch`` established: a configuration
    that cannot be read in full authorizes nothing, and the account
    adapter path (today's behaviour) remains the fallback."""
    try:
        view = store.get_scoped_provider_config(user_id)
        if view is not None:
            provider = (view.get("provider") or "").strip().lower()
            if provider != SCOPED_PROVIDER:
                return None
            clearance = view.get("clearance")
            if not isinstance(clearance, dict) or not clearance:
                return None
            model = (view.get("model") or "").strip() or DEFAULT_SCOPED_MODEL
        else:
            provider = SCOPED_PROVIDER
            model = DEFAULT_SCOPED_MODEL
            clearance = FOUNDER_CLEARANCE
        api_key, key_source = resolve_scoped_key(store, user_id)
        if not api_key or key_source is None:
            return None
        return ScopedProviderConfig(
            provider=provider, model=model, api_key=api_key,
            clearance=dict(clearance), key_source=key_source)
    except Exception:  # noqa: BLE001 — an unreadable config is no config
        return None


def describe_scoped_config(store, user_id: str) -> dict:
    """The configuration's public facts for the settings view:
    whether it is in force, the provider and model, whether a key
    resolves and from which source (``key_source``: "docgen" |
    "account" | None), the clearance in force, and the stored
    row's update time. NEVER the key. Built on the same resolution
    as ``load_scoped_config``, so the view cannot claim a
    configuration the dispatch path would not use."""
    view = store.get_scoped_provider_config(user_id)
    config = load_scoped_config(store, user_id)
    if config is not None:
        return {"configured": True,
                "provider": config.provider, "model": config.model,
                "key_present": True, "key_source": config.key_source,
                "clearance": config.clearance,
                "updated_at": (view or {}).get("updated_at")}
    _key, key_source = resolve_scoped_key(store, user_id)
    if view is None:
        return {"configured": False,
                "provider": SCOPED_PROVIDER, "model": DEFAULT_SCOPED_MODEL,
                "key_present": key_source is not None,
                "key_source": key_source, "clearance": None,
                "updated_at": None}
    return {"configured": False,
            "provider": view["provider"], "model": view["model"],
            "key_present": key_source is not None,
            "key_source": key_source,
            "clearance": view["clearance"],
            "updated_at": view["updated_at"]}


def scoped_dispatch_target(config: ScopedProviderConfig):
    """The dispatch target the scoped configuration serves: the
    configured provider/model at its execution tier, marked
    founder-cleared so the release evaluation applies the recorded
    clearance to washed docgen material — and only to it."""
    from ..execution_policy.privacy_apply import provider_execution_tier
    from .dispatch import DispatchTarget

    return DispatchTarget(
        provider=config.provider,
        model=config.model,
        tier=provider_execution_tier(config.provider),
        founder_cleared=True,
    )


def build_scoped_generate(config: ScopedProviderConfig,
                          max_tokens: Optional[int] = None
                          ) -> Callable[[str], str]:
    """Build the model callable for the scoped target, through the
    resolver's own cloud-adapter building block — the same adapter
    class the account path constructs, bound to the scoped
    provider, the founder's scoped key, and the scoped model. The
    adapter's Anthropic leg is a single Messages API call
    (``local_ai.providers.anthropic.generate``). ``max_tokens``
    names a larger output budget for the request when the caller
    needs one (the discussion path — see service.DISCUSSION_MAX_
    OUTPUT_TOKENS); None keeps the provider default."""
    from local_ai.llm.adapter import LLMRequest
    from local_ai.llm.resolver import _CloudLLMAdapter

    adapter = _CloudLLMAdapter(config.provider, config.api_key, config.model)
    metadata = {"max_tokens": max_tokens} if max_tokens else {}

    def generate(prompt: str) -> str:
        return adapter.generate_text(
            LLMRequest(task="isp_docgen", prompt=prompt, timeout=300,
                       metadata=metadata))

    return generate
