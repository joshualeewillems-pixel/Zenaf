"""
Deployment-pinned boundary policy for washing flows.

The pin lives at DEPLOYMENT level (server-side process environment), not in a
client preference. A caller-supplied preference may only TIGHTEN this policy
(see :meth:`WashingBoundaryPolicy.tighten`); loosening attempts are clamped.

Defaults as built:
- ``ZENAF_WASHING_PROFILE=confidential`` selects the CONFIDENTIAL DEFAULT:
  ``require_local=True``, ``allow_cloud_fallback=False``.
- Absent profile: the non-confidential default is ``require_local=False`` but
  ``allow_cloud_fallback`` STILL defaults to ``False`` for washing flows —
  a washed payload may go to an approved external primary, but it never
  silently falls back to a cloud provider. (This differs deliberately from
  ``PrivacyPolicyInput``'s global default of ``allow_cloud_fallback=True``;
  this module is additive and changes no global app defaults.)

Prose recognition (v2 of this policy; founder authorization 2026-12-08):
degraded local capability is NOT authorization to release material. Two
fields carry the discipline, composed in the same tighten-only idiom:

- ``require_prose_recognition``: the policy REQUIRES the recognition source
  (``identity.py``'s spaCy source) for a release. The CONFIDENTIAL profile
  sets this — confidential material is exactly where prose names must not
  cross on pattern coverage alone.
- ``allow_pattern_only``: an EXPLICIT allowance to release with pattern-only
  detection when the recognizer is unavailable. The default (non-
  confidential) profile carries this allowance explicitly — v2 behaviour,
  with the degradation recorded in the trace, never silent. The
  confidential profile does NOT carry it.

Enforcement (in ``capability.wash``, external destinations only — a local
wash releases nothing): recognizer unavailable AND
``require_prose_recognition`` -> refusal ``recognizer_unavailable`` (the
requirement dominates; ``allow_pattern_only`` never overrides it).
Unavailable AND not required AND NOT ``allow_pattern_only`` -> the same
refusal (a hand-built policy permits nothing it did not state). Unavailable
AND not required AND allowed -> pattern-only release, with
``recognizer_available=False`` and pattern-only coverage in the trace.

Environment variables (deployment-level):
    ZENAF_WASHING_PROFILE               e.g. "confidential"
    ZENAF_WASHING_REQUIRE_LOCAL         "1"/"true"/"yes"
    ZENAF_WASHING_ALLOW_CLOUD_FALLBACK  "1"/"true"/"yes"
    ZENAF_WASHING_REQUIRE_PROSE_RECOGNITION  "1"/"true"/"yes"
    ZENAF_WASHING_ALLOW_PATTERN_ONLY    "1"/"true"/"yes"
    ZENAF_WASHING_APPROVED_PROVIDERS    comma-separated provider names
    ZENAF_WASHING_APPROVED_MODELS       "provider:model1,model2;provider2:model3"
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from typing import Mapping, Optional

from ..execution_policy.privacy_apply import (
    ExecutionPolicyBlocked,
    PrivacyPolicyInput,
    apply_privacy_to_execution_resolution,
    provider_execution_tier,
)
from ..execution_policy.types import ExecutionPolicyResolution

POLICY_VERSION = "washing_boundary_policy_v2"


def _env_bool(env: Mapping[str, str], key: str) -> Optional[bool]:
    raw = env.get(key)
    if raw is None:
        return None
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class WashingBoundaryPolicy:
    require_local: bool = False
    allow_cloud_fallback: bool = False
    approved_providers: Optional[tuple[str, ...]] = None
    approved_models: Optional[Mapping[str, tuple[str, ...]]] = None
    profile: str = "default"
    # Prose-recognition discipline (see module docstring). Hand-built
    # policies default to the strict reading: not required, and pattern-only
    # NOT permitted — a policy permits nothing it did not state. Profiles in
    # load_boundary_policy set their allowances explicitly.
    require_prose_recognition: bool = False
    allow_pattern_only: bool = False

    def to_privacy_input(self) -> PrivacyPolicyInput:
        return PrivacyPolicyInput(
            require_local=self.require_local,
            allow_cloud_fallback=self.allow_cloud_fallback,
            approved_providers=self.approved_providers,
            approved_models=self.approved_models,
        )

    def tighten(self, override: "WashingBoundaryPolicy") -> "WashingBoundaryPolicy":
        """
        Merge a caller-supplied preference so it can only tighten:
        require_local may go False->True (never back), allow_cloud_fallback
        may go True->False (never back), allowlists may only narrow
        (intersection when both sides set one; the set side wins otherwise).
        """
        providers = self.approved_providers
        if override.approved_providers is not None:
            providers = (
                tuple(p for p in providers if p in override.approved_providers)
                if providers is not None
                else override.approved_providers
            )
        models = self.approved_models
        if override.approved_models is not None:
            if models is None:
                models = override.approved_models
            else:
                narrowed: dict[str, tuple[str, ...]] = {}
                for provider, allowed in models.items():
                    if provider in override.approved_models:
                        keep = tuple(
                            m for m in allowed if m in override.approved_models[provider]
                        )
                        narrowed[provider] = keep
                models = narrowed
        return replace(
            self,
            require_local=self.require_local or override.require_local,
            allow_cloud_fallback=self.allow_cloud_fallback
            and override.allow_cloud_fallback,
            approved_providers=providers,
            approved_models=models,
            require_prose_recognition=self.require_prose_recognition
            or override.require_prose_recognition,
            allow_pattern_only=self.allow_pattern_only
            and override.allow_pattern_only,
        )


def load_boundary_policy(environ: Optional[Mapping[str, str]] = None) -> WashingBoundaryPolicy:
    env: Mapping[str, str] = os.environ if environ is None else environ
    profile = (env.get("ZENAF_WASHING_PROFILE") or "").strip().lower()
    confidential = profile == "confidential"

    require_local = confidential
    allow_cloud_fallback = False  # washing flows: no silent cloud fallback, any profile

    # Prose-recognition profile composition: confidential REQUIRES prose
    # recognition and never permits a pattern-only release; the default
    # profile does not require it and explicitly permits pattern-only
    # (v2 behaviour, degradation recorded in the trace).
    require_prose_recognition = confidential
    allow_pattern_only = not confidential

    env_require_local = _env_bool(env, "ZENAF_WASHING_REQUIRE_LOCAL")
    if env_require_local is not None:
        require_local = env_require_local
    env_fallback = _env_bool(env, "ZENAF_WASHING_ALLOW_CLOUD_FALLBACK")
    if env_fallback is not None:
        allow_cloud_fallback = env_fallback
    env_require_rec = _env_bool(env, "ZENAF_WASHING_REQUIRE_PROSE_RECOGNITION")
    if env_require_rec is not None:
        require_prose_recognition = env_require_rec
    env_allow_pattern = _env_bool(env, "ZENAF_WASHING_ALLOW_PATTERN_ONLY")
    if env_allow_pattern is not None:
        allow_pattern_only = env_allow_pattern

    providers_raw = (env.get("ZENAF_WASHING_APPROVED_PROVIDERS") or "").strip()
    approved_providers = (
        tuple(p.strip() for p in providers_raw.split(",") if p.strip())
        if providers_raw
        else None
    )

    approved_models: Optional[dict[str, tuple[str, ...]]] = None
    models_raw = (env.get("ZENAF_WASHING_APPROVED_MODELS") or "").strip()
    if models_raw:
        approved_models = {}
        for entry in models_raw.split(";"):
            entry = entry.strip()
            if not entry or ":" not in entry:
                continue
            provider, models = entry.split(":", 1)
            approved_models[provider.strip()] = tuple(
                m.strip() for m in models.split(",") if m.strip()
            )

    return WashingBoundaryPolicy(
        require_local=require_local,
        allow_cloud_fallback=allow_cloud_fallback,
        approved_providers=approved_providers,
        approved_models=approved_models,
        profile=profile or "default",
        require_prose_recognition=require_prose_recognition,
        allow_pattern_only=allow_pattern_only,
    )


def check_destination(
    policy: WashingBoundaryPolicy,
    destination: str,
    resolution: Optional[ExecutionPolicyResolution] = None,
) -> tuple[bool, list[str]]:
    """
    Returns (allowed, refusal_reasons).

    - destination "local" always passes the locality axis.
    - destination "external" requires a supplied ExecutionPolicyResolution
      that survives ``apply_privacy_to_execution_resolution`` under this
      policy; Blocked -> refusal. If require_local and the surviving primary
      is cloud -> refusal.
    """
    dest = (destination or "").strip().lower()
    if dest == "local":
        return True, []
    if dest != "external":
        return False, [f"unknown_destination:{dest or '(empty)'}"]
    if resolution is None:
        return False, ["external_destination_requires_resolution"]
    outcome = apply_privacy_to_execution_resolution(resolution, policy.to_privacy_input())
    if isinstance(outcome, ExecutionPolicyBlocked):
        return False, [f"privacy_policy_blocked:{outcome.detail}"]
    if policy.require_local and provider_execution_tier(outcome.primary.provider) != "local":
        return False, ["require_local_but_primary_is_cloud"]
    return True, []
