"""Docgen-scoped provider configuration + founder clearance.

Founder ruling 2026-12-11 ("Precedent", 14:39 PT): washed material
from his ISP workspaces may be dispatched to Anthropic on the
strip-then-run practice; the BAA does not gate this. Anthropic
remains the provider. This module is the configuration that ruling
authorizes — and its boundary:

- The configuration is DOCGEN-SCOPED. It lives in the docgen store
  (``docgen_settings``), is consulted ONLY by the docgen dispatch
  path (``dispatch.default_target_resolver`` and
  ``service._default_model_factory``), and changes no other path's
  target resolution: the account LLM profile is neither read nor
  written here, so Council, Vision Execution, Talk, derivation and
  every other profile consumer resolve exactly as they did before
  (the blast-radius establishment,
  ``adapter-defaults-blast-radius-establishment-2026-12-11.md``).
  The narrower separation this implements is the one that
  establishment specified: docgen-scoped provider/model fields
  consulted by the two docgen resolution points, plus one storage
  addition.

- The API key is the founder's own, entered by him in the app,
  stored encrypted at rest through the app's settings-encryption
  helper (the Fernet path that protects token maps and BYOK
  credentials), and decrypted only in-process at dispatch time to
  build the adapter. It is never logged, never placed in a prompt,
  a dispatch record, a trace or an export.

- THE CLEARANCE is a recorded policy fact, not a silent default:
  saving the configuration records ``FOUNDER_CLEARANCE`` (below)
  alongside it, and a configuration without a recorded clearance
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
#: (capable, eligible). The model id is the one the codebase's
#: execution-policy documents reference for Anthropic Sonnet
#: (``docs/02_ACTIVE_DESIGN/AI_EXECUTION_POLICY_ROUTING.md``); the
#: adapter's own default (claude-haiku-4-5) is a test/utility
#: default, NOT the drafting model. The founder may name another
#: model when saving the configuration; this is the default the
#: settings surface pre-fills.
DEFAULT_SCOPED_MODEL = "claude-sonnet-4-20250514"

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
    decrypted key, held in memory only, for adapter construction."""

    provider: str
    model: str
    api_key: str
    clearance: dict


def load_scoped_config(store, user_id: str) -> Optional[ScopedProviderConfig]:
    """Load the account's in-force scoped configuration from the
    docgen store, or None when none is in force. In force requires
    ALL of: a stored provider (the ruled provider), a stored key
    that decrypts, and a recorded founder clearance. Any failure
    while probing reads as "not configured" — the probe discipline
    ``dispatch.default_local_dispatch`` established: a configuration
    that cannot be read in full authorizes nothing, and the account
    adapter path (today's behaviour) remains the fallback."""
    try:
        view = store.get_scoped_provider_config(user_id)
        if view is None:
            return None
        provider = (view.get("provider") or "").strip().lower()
        if provider != SCOPED_PROVIDER:
            return None
        if not view.get("key_present") or not view.get("clearance"):
            return None
        api_key = store.get_scoped_provider_api_key(user_id)
        if not api_key:
            return None
        model = (view.get("model") or "").strip() or DEFAULT_SCOPED_MODEL
        return ScopedProviderConfig(
            provider=provider, model=model, api_key=api_key,
            clearance=dict(view["clearance"]))
    except Exception:  # noqa: BLE001 — an unreadable config is no config
        return None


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


def build_scoped_generate(config: ScopedProviderConfig) -> Callable[[str], str]:
    """Build the model callable for the scoped target, through the
    resolver's own cloud-adapter building block — the same adapter
    class the account path constructs, bound to the scoped
    provider, the founder's scoped key, and the scoped model. The
    adapter's Anthropic leg is a single Messages API call
    (``local_ai.providers.anthropic.generate``)."""
    from local_ai.llm.adapter import LLMRequest
    from local_ai.llm.resolver import _CloudLLMAdapter

    adapter = _CloudLLMAdapter(config.provider, config.api_key, config.model)

    def generate(prompt: str) -> str:
        return adapter.generate_text(
            LLMRequest(task="isp_docgen", prompt=prompt, timeout=300))

    return generate
