"""
Opaque-token migration pins (founder-authorized 2026-12-07).

The two external delegation consumers (workspace_next_step incl. the
``api/main.py`` hook, and compiled initiative_evaluate) share one integration
point — ``local_ai.execution_policy.externalization`` — and now mint opaque
wash tokens (``[[WASH_REF:<kind>:<random-hex>]]``) instead of the legacy
deterministic tokens whose payload base64-encoded the original identifier.

Pinned here:
- Outbound payloads from both consumers carry opaque tokens only; no token
  recovers its original (base64/hex recovery attempts yield nothing).
- Rebind round-trips exactly for both consumers.
- Tokens are per-map: the same identifier mints different tokens in
  different maps, and one map's token never resolves in another map.
- Legacy dual-read: a pre-migration token still resolves against its own
  (manually built) map; a legacy token outside its map is accounted invalid
  — never decoded-and-trusted, never silently ignored.
- Unresolved / invalid accounting shape is unchanged.
- core_profile_reconcile's v1 no-op externalizer is untouched.
"""
from __future__ import annotations

import base64
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from local_ai.execution_policy.externalization import (
    INITIATIVE_EVALUATE_INTENT,
    PlaceholderEntry,
    PlaceholderMap,
    apply_ordered_identifier_mappings,
    apply_subject_id_mapping,
    make_placeholder_token,
    maybe_externalize_for_cloud,
    maybe_externalize_structured_core_profile_reconcile_for_cloud,
    maybe_externalize_structured_initiative_evaluate_for_cloud,
    rebind_after_cloud_response,
)
from local_ai.washing.tokens import WASH_TOKEN_RE

WASH_TOKEN_FIND = re.compile(r"\[\[WASH_REF:[a-z0-9_]+:[0-9a-f]{16,}\]\]")
LEGACY_TOKEN_FIND = re.compile(r"\[\[ZENAF_REF:[a-z_]+:[A-Za-z0-9_-]+:[a-f0-9]{8}\]\]")


def _assert_token_unrecoverable(token: str, original: str) -> None:
    """Attempt every cheap recovery on the token; all must fail."""
    assert original not in token
    m = WASH_TOKEN_RE.fullmatch(token)
    assert m is not None
    hex_part = m.group(2)
    # Hex decoding yields random bytes, not the identifier.
    assert bytes.fromhex(hex_part) != original.encode("utf-8")
    # Base64 decoding of any segment yields nothing resembling the identifier.
    for segment in (hex_part, token):
        try:
            pad = "=" * ((4 - len(segment) % 4) % 4)
            decoded = base64.urlsafe_b64decode(segment + pad)
        except Exception:
            continue
        assert decoded != original.encode("utf-8")
    # The legacy recoverable token for the same identifier is not embedded.
    kind = m.group(1)
    assert make_placeholder_token(kind, original) not in token


def _next_step_externalized(sid: str):
    return maybe_externalize_for_cloud(
        mode="next_step",
        routing_context={"action_intent": "workspace_next_step"},
        exec_meta={"provider_used": "openai"},
        internal_prompt=f"Context:\nTrack {sid} for Q2.\n\nResponse:",
        subject_id=sid,
    )


def _initiative_externalized(iid: str, uid: str):
    return maybe_externalize_structured_initiative_evaluate_for_cloud(
        routing_context={"action_intent": INITIATIVE_EVALUATE_INTENT},
        exec_meta={"provider_used": "openai"},
        internal_prompt=f"Initiative {iid} owned by {uid}; brief for {iid}.",
        initiative_id=iid,
        user_id=uid,
    )


def test_next_step_payload_opaque_only():
    sid = "proj-secret-99"
    r = _next_step_externalized(sid)
    assert r.strategy == "structured_placeholder_mapping"
    assert sid not in r.external_prompt
    assert LEGACY_TOKEN_FIND.search(r.external_prompt) is None
    tokens = WASH_TOKEN_FIND.findall(r.external_prompt)
    assert len(tokens) == 1
    _assert_token_unrecoverable(tokens[0], sid)


def test_initiative_payload_opaque_only():
    iid, uid = "initiative-uuid-1234", "acct-user-5678"
    r = _initiative_externalized(iid, uid)
    assert r.strategy == "structured_placeholder_mapping"
    assert iid not in r.external_prompt
    assert uid not in r.external_prompt
    assert LEGACY_TOKEN_FIND.search(r.external_prompt) is None
    tokens = WASH_TOKEN_FIND.findall(r.external_prompt)
    assert len(set(tokens)) == 2  # initiative token appears at both mentions
    by_kind = {e.kind: t for t, e in r.placeholder_map.by_token.items()}
    _assert_token_unrecoverable(by_kind["initiative_id"], iid)
    _assert_token_unrecoverable(by_kind["user_id"], uid)


def test_next_step_roundtrip_exact():
    sid = "proj-secret-99"
    r = _next_step_externalized(sid)
    tok = next(iter(r.placeholder_map.by_token.keys()))
    model_out = f"Recommendation: sync on {tok}\nRationale: because {tok} matters\n"
    rb = rebind_after_cloud_response(model_out, r.placeholder_map)
    assert rb.integrity_ok
    assert rb.unresolved_tokens == ()
    assert rb.invalid_tokens_in_output == ()
    assert rb.text == f"Recommendation: sync on {sid}\nRationale: because {sid} matters\n"


def test_initiative_roundtrip_exact():
    iid, uid = "initiative-uuid-1234", "acct-user-5678"
    r = _initiative_externalized(iid, uid)
    echoed = r.external_prompt  # model echoes the whole externalized brief
    rb = rebind_after_cloud_response(echoed, r.placeholder_map)
    assert rb.integrity_ok
    assert rb.unresolved_tokens == ()
    assert rb.invalid_tokens_in_output == ()
    assert rb.text == f"Initiative {iid} owned by {uid}; brief for {iid}."


def test_tokens_differ_across_maps_and_do_not_cross_resolve():
    sid = "shared-id-42"
    ext_a, pm_a = apply_subject_id_mapping(f"ctx {sid} end", sid)
    ext_b, pm_b = apply_subject_id_mapping(f"ctx {sid} end", sid)
    tok_a = next(iter(pm_a.by_token.keys()))
    tok_b = next(iter(pm_b.by_token.keys()))
    assert tok_a != tok_b
    # Map A's token presented to map B: invalid, left untouched, not resolved.
    rb = rebind_after_cloud_response(f"Recommendation: {tok_a}\n", pm_b)
    assert not rb.integrity_ok
    assert tok_a in rb.invalid_tokens_in_output
    assert tok_a in rb.text
    assert sid not in rb.text


def test_missing_echo_unresolved_accounting_shape():
    sid = "id-missing"
    _, pm = apply_subject_id_mapping(f"Goal {sid} end", sid)
    tok = next(iter(pm.by_token.keys()))
    rb = rebind_after_cloud_response("Recommendation: nothing echoed\n", pm)
    assert rb.unresolved_tokens == (tok,)
    assert rb.invalid_tokens_in_output == ()
    assert rb.integrity_ok  # unresolved is reported separately, as before


def test_legacy_token_resolves_against_its_own_map():
    sid = "legacy-id-1"
    legacy_tok = make_placeholder_token("subject_id", sid)
    pm = PlaceholderMap()
    pm.add(legacy_tok, PlaceholderEntry(kind="subject_id", internal_value=sid))
    pm.freeze_sent()
    rb = rebind_after_cloud_response(f"Recommendation: {legacy_tok}\n", pm)
    assert rb.integrity_ok
    assert rb.unresolved_tokens == ()
    assert rb.invalid_tokens_in_output == ()
    assert sid in rb.text
    assert legacy_tok not in rb.text


def test_legacy_token_outside_its_map_is_invalid_not_trusted():
    sid = "legacy-id-2"
    legacy_tok = make_placeholder_token("subject_id", sid)
    # A new (opaque) map that never sent this token: the legacy token's
    # checksum is self-consistent, but map membership is required — the
    # rebind must not decode-and-trust it, nor silently ignore it.
    _, pm = apply_subject_id_mapping("ctx other-id end", "other-id")
    rb = rebind_after_cloud_response(f"Recommendation: {legacy_tok}\n", pm)
    assert not rb.integrity_ok
    assert legacy_tok in rb.invalid_tokens_in_output
    assert sid not in rb.text
    assert legacy_tok in rb.text  # left untouched, accounted


def test_legacy_token_bad_checksum_invalid_in_own_map():
    sid = "legacy-id-3"
    good = make_placeholder_token("subject_id", sid)
    bad = re.sub(r":[a-f0-9]{8}\]\]$", ":ffffffff]]", good)
    pm = PlaceholderMap()
    pm.add(good, PlaceholderEntry(kind="subject_id", internal_value=sid))
    pm.freeze_sent()
    rb = rebind_after_cloud_response(f"Recommendation: {bad}\n", pm)
    assert not rb.integrity_ok
    assert bad in rb.invalid_tokens_in_output


def test_ordered_mappings_mint_opaque_for_each_kind():
    ext, pm = apply_ordered_identifier_mappings(
        "see init-9 and user-9 end",
        [("user_id", "user-9"), ("initiative_id", "init-9")],
    )
    assert "init-9" not in ext
    assert "user-9" not in ext
    assert LEGACY_TOKEN_FIND.search(ext) is None
    assert len(WASH_TOKEN_FIND.findall(ext)) == 2
    for token, entry in pm.by_token.items():
        _assert_token_unrecoverable(token, entry.internal_value)


def test_core_profile_reconcile_noop_unchanged():
    p = "Profile text with user-9 and init-9 inline."
    r = maybe_externalize_structured_core_profile_reconcile_for_cloud(
        routing_context={"action_intent": "core_profile_reconcile"},
        exec_meta={"provider_used": "openai"},
        internal_prompt=p,
        profile_id="init-9",
        user_id="user-9",
    )
    assert r.strategy == "none"
    assert r.external_prompt == p
    assert not r.placeholder_map.by_token
