"""Shared washing capability — synthetic fixtures only, no model calls."""
from __future__ import annotations

import base64

import pytest

from local_ai.execution_policy.types import ExecutionPolicyResolution, ProviderModelRef
from local_ai.washing import (
    WASHING_CAPABILITY_VERSION,
    WashOperation,
    WashRefusal,
    WashRelease,
    WashRequest,
    check_destination,
    detect,
    load_boundary_policy,
    wash,
)
from local_ai.washing.detection import detect_phi, redact
from local_ai.washing.identity import verify_identity_clean, wash_identity
from local_ai.washing.policy import WashingBoundaryPolicy
from local_ai.washing.tokens import OpaqueTokenMap


# ---------------------------------------------------------------- detection.py

def test_detect_phi_name_requires_capitalization():
    findings = detect_phi("Patient: Jane Smith attended.")
    assert any(f["label"] == "[NAME]" for f in findings)


def test_detect_phi_lowercase_prose_is_not_a_name():
    # The IGNORECASE restore fix: label words are case-insensitive, the
    # capitalized-name requirement is not.
    findings = detect_phi("patient reported feeling tired today")
    assert not any(f["label"] == "[NAME]" for f in findings)


def test_redact_substitutes_per_class_tokens():
    out = redact("Patient: Jane Smith, DOB: 03/04/1985, call 415-555-0132")
    assert "[NAME]" in out
    assert "[DOB]" in out
    assert "[PHONE]" in out
    assert "[REDACTED]" not in out
    assert "Jane Smith" not in out


# ---------------------------------------------------------------- identity.py

@pytest.mark.parametrize(
    "text,class_name,token",
    [
        ("reach jane.smith@example.com today", "email", "[EMAIL]"),
        ("call 415-555-0132 today", "phone", "[PHONE]"),
        ("call +1 (415) 555-0132 today", "phone", "[PHONE]"),
        ("ssn 123-45-6789 on file", "ssn", "[SSN]"),
        ("DOB: 03/04/1985", "dob_labelled_date", "[DOB]"),
        ("visit on 05/06/2024 today", "general_date", "[DATE]"),
        ("MRN: 123456", "mrn_labelled", "[MRN]"),
        ("Patient: Jane Smith", "patient_name", "[NAME]"),
        ("account 123456789 today", "long_digit_run", "[NUMBER]"),
    ],
)
def test_identity_classes_detect_and_substitute(text, class_name, token):
    findings = detect(text)
    assert any(f.class_name == class_name for f in findings), findings
    washed, _ = wash_identity(text)
    assert token in washed


def test_ssn_is_ssn_not_date_or_number():
    findings = detect("ssn 123-45-6789 on file")
    assert [f.class_name for f in findings] == ["ssn"]
    washed, _ = wash_identity("ssn 123-45-6789 on file")
    assert washed == "ssn [SSN] on file"


def test_dob_labelled_beats_general_date():
    findings = detect("DOB: 03/04/1985")
    assert [f.class_name for f in findings] == ["dob_labelled_date"]
    washed, _ = wash_identity("DOB: 03/04/1985")
    assert washed == "[DOB]"


def test_mrn_labelled_beats_digit_run():
    findings = detect("MRN: 1234567")
    assert [f.class_name for f in findings] == ["mrn_labelled"]
    washed, _ = wash_identity("MRN: 1234567")
    assert washed == "[MRN]"


def test_lowercase_patient_prose_no_name_finding():
    assert not any(f.class_name == "patient_name" for f in detect("patient reported feeling tired"))


PLANTED_PARAGRAPH = (
    "Patient: Jane Smith, DOB: 03/04/1985, MRN: 123456, SSN 123-45-6789, "
    "phone +1 (415) 555-0132, email jane@example.com, visit on 05/06/2024, "
    "account 123456789."
)


def test_detect_substitute_rescan_is_clean():
    washed, findings = wash_identity(PLANTED_PARAGRAPH)
    assert len(findings) == 8, findings
    assert verify_identity_clean(washed) == []
    for token in ("[NAME]", "[DOB]", "[MRN]", "[SSN]", "[PHONE]", "[EMAIL]", "[DATE]", "[NUMBER]"):
        assert token in washed


# ---------------------------------------------------------------- tokens.py

def test_opaque_token_carries_no_encoding_of_original():
    m = OpaqueTokenMap()
    original = "Jane Smith"
    token = m.add(original, "patient_name")
    assert original not in token
    assert base64.b64encode(original.encode()).decode() not in token
    assert base64.urlsafe_b64encode(original.encode()).decode() not in token
    assert original.encode().hex() not in token


def test_opaque_token_consistency_and_randomness():
    m1, m2 = OpaqueTokenMap(), OpaqueTokenMap()
    t1 = m1.add("jane@example.com", "email")
    assert m1.add("jane@example.com", "email") == t1  # same original+class -> same token
    assert m2.add("jane@example.com", "email") != t1  # different map -> different token


def test_rebind_restores_exactly():
    m = OpaqueTokenMap()
    t = m.add("jane@example.com", "email")
    m.freeze_sent()
    result = m.rebind(f"contact {t} please")
    assert result.text == "contact jane@example.com please"
    assert result.integrity_ok
    assert result.unresolved_tokens == ()


def test_rebind_fabricated_token_accounted_not_restored():
    m = OpaqueTokenMap()
    m.add("jane@example.com", "email")
    m.freeze_sent()
    fabricated = "[[WASH_REF:email:" + "a" * 32 + "]]"
    result = m.rebind(f"contact {fabricated} please")
    assert fabricated in result.text  # left untouched, never guessed
    assert not result.integrity_ok
    assert fabricated in result.invalid_tokens_in_output
    assert fabricated in result.invalid_tokens


def test_rebind_unresolved_accounting():
    m = OpaqueTokenMap()
    t1 = m.add("jane@example.com", "email")
    t2 = m.add("415-555-0132", "phone")
    m.freeze_sent()
    result = m.rebind(f"only {t1} came back")
    assert result.unresolved_tokens == (t2,)


def test_token_map_summary_has_no_originals():
    m = OpaqueTokenMap()
    m.add("jane@example.com", "email")
    summary = m.summary()
    assert summary == {"email": 1}
    assert "jane@example.com" not in str(summary)


# ---------------------------------------------------------------- policy.py

def _resolution(provider: str, model: str = "m1") -> ExecutionPolicyResolution:
    return ExecutionPolicyResolution(primary=ProviderModelRef(provider=provider, model=model))


def test_confidential_profile_defaults():
    pol = load_boundary_policy({"ZENAF_WASHING_PROFILE": "confidential"})
    assert pol.require_local is True
    assert pol.allow_cloud_fallback is False


def test_absent_profile_still_no_cloud_fallback():
    pol = load_boundary_policy({})
    assert pol.allow_cloud_fallback is False


def test_external_cloud_only_under_require_local_refused():
    pol = load_boundary_policy({"ZENAF_WASHING_PROFILE": "confidential"})
    allowed, reasons = check_destination(pol, "external", _resolution("openai"))
    assert not allowed and reasons


def test_local_destination_always_passes():
    pol = load_boundary_policy({"ZENAF_WASHING_PROFILE": "confidential"})
    assert check_destination(pol, "local") == (True, [])


def test_tighten_cannot_loosen():
    base = WashingBoundaryPolicy(require_local=True, allow_cloud_fallback=False)
    loosening = WashingBoundaryPolicy(require_local=False, allow_cloud_fallback=True)
    merged = base.tighten(loosening)
    assert merged.require_local is True
    assert merged.allow_cloud_fallback is False
    # Tightening direction still works.
    merged2 = WashingBoundaryPolicy().tighten(loosening.__class__(require_local=True))
    assert merged2.require_local is True


def test_tighten_narrows_allowlists():
    base = WashingBoundaryPolicy(approved_providers=("openai", "anthropic", "ollama"))
    merged = base.tighten(WashingBoundaryPolicy(approved_providers=("openai", "ollama")))
    assert merged.approved_providers == ("openai", "ollama")


# ---------------------------------------------------------------- capability.py

def test_capability_version_present():
    assert WASHING_CAPABILITY_VERSION == "washing_capability_v1"


def test_capability_local_release_clean_material():
    out = wash(WashRequest(material="Patient: Jane Smith, email jane@example.com"))
    assert isinstance(out, WashRelease)
    assert out.payload == "[NAME], email [EMAIL]"
    assert out.trace.refusal_reasons == ()
    assert "Jane Smith" not in str(out.trace.to_dict())


def test_capability_fail_closed_on_kv_secret():
    planted = "Sup3rSecretPlant42"
    out = wash(WashRequest(material=f"the password: {planted} was rotated"))
    assert isinstance(out, WashRefusal)
    assert out.payload is None
    assert out.reasons  # refusal reasons recorded
    assert planted not in str(out.trace.to_dict())
    assert planted not in str(out.reasons)


def test_capability_external_cloud_only_under_confidential_refused():
    pol = load_boundary_policy({"ZENAF_WASHING_PROFILE": "confidential"})
    out = wash(
        WashRequest(
            material="a plain note with nothing sensitive",
            destination="external",
            resolution=_resolution("openai"),
        ),
        policy=pol,
    )
    assert isinstance(out, WashRefusal)
    assert out.payload is None


def test_capability_external_without_resolution_refused():
    out = wash(WashRequest(material="a plain note", destination="external"))
    assert isinstance(out, WashRefusal)
    assert out.payload is None


def test_capability_semantic_slot_honesty():
    out = wash(
        WashRequest(
            material="Patient: Jane Smith",
            operations=(WashOperation.IDENTITY_WASHING, WashOperation.SEMANTIC_ABSTRACTION),
        )
    )
    assert isinstance(out, WashRefusal)
    assert "semantic_stage_not_integrated" in out.reasons
    assert out.payload is None


def test_capability_pseudonymize_round_trip():
    out = wash(
        WashRequest(material="email jane@example.com twice jane@example.com", pseudonymize=True)
    )
    assert isinstance(out, WashRelease)
    assert "jane@example.com" not in out.payload
    assert "[[WASH_REF:email:" in out.payload
    assert out.payload.count("[[WASH_REF:email:") == 2  # consistent token
    assert out.token_map is not None
    rebound = out.token_map.rebind(out.payload)
    assert rebound.text == "email jane@example.com twice jane@example.com"
    assert rebound.integrity_ok
    # The map is never serialized into payload or trace.
    assert "jane@example.com" not in str(out.trace.to_dict())
