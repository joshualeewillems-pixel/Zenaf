"""
identity_wash_v5 — S1–S5 (founder direction 2026-12-08, on the
three-specimen calibration) and the independent coverage-assurance
layer. Synthetic fixtures only; every fixture states the coverage it
claims. Negative controls are first-class here: operative material that
resembles identifier shapes must survive untouched, because a washer
that achieves cleanliness by destroying operative meaning has failed
differently, not less.
"""
from __future__ import annotations

import pytest

from local_ai.washing import WashRelease, WashRequest, wash
from local_ai.washing import recognition
from local_ai.washing.assurance import assert_payload
from local_ai.washing.identity import detect, detect_all, wash_identity
from local_ai.washing.security import verify_payload_clean
from local_ai.washing.tokens import OpaqueTokenMap

_AVAILABLE = recognition.recognizer_available()
requires_recognizer = pytest.mark.skipif(
    not _AVAILABLE,
    reason="spaCy en_core_web_sm not available in this test environment",
)


def _classes(text):
    return [f.class_name for f in detect(text)]


# ---------------------------------------------------------------- S1 phones

@pytest.mark.parametrize("form", [
    "(831)555 - 1234",          # the measured escape: parens + " - " run
    "555 - 123 - 4567",         # spaced-hyphen separators throughout
    "555. 123. 4567",           # dotted with doubled spacing
    "555 -\n123 - 4567",        # extraction whitespace: newline in a run
    "+1 - 555 - 123 - 4567",    # country code with spaced separators
    "555-123-4567",             # conventional form (v4 behaviour, held)
    "(555) 123-4567",           # conventional parens form (held)
])
def test_s1_phone_separator_forms_substitute(form):
    findings = detect(f"call {form} today")
    phones = [f for f in findings if f.class_name == "phone"]
    assert len(phones) == 1
    assert phones[0].matched == form
    washed, _ = wash_identity(f"call {form} today")
    assert washed == "call [PHONE] today"


@pytest.mark.parametrize("text", [
    "the count was 100 200 300 in total",     # 3-3-3: not a phone shape
    "the meeting ran 10:30 to 11:45",         # clock times are not phones
    "the period 2026-12-08 to 2026-12-15",    # dates are not phones
    "dosage 500 mg, 250 ml, 90 minutes",      # operative quantities
])
def test_s1_non_phone_shapes_not_absorbed(text):
    assert "phone" not in _classes(text)


# ---------------------------------------------------------- S2 labelled IDs

@pytest.mark.parametrize("text", [
    "UCI#: 1234567",
    "UCI: 1234567",
    "Consumer: 7654321",
    "Consumer ID: 7654321",
    "Member ID: 445566",
    "Account ID # 889900",
    "ID: 123456",
])
def test_s2_labelled_id_single_span_beats_digit_run(text):
    findings = detect(text)
    assert [f.class_name for f in findings] == ["labelled_id"]
    assert findings[0].matched == text
    washed, _ = wash_identity(text)
    assert washed == "[ID]"


def test_s2_unlabelled_digit_run_stays_number():
    # OUTCOME CHANGED at identity_wash_v6 (F1, adopted recommendation):
    # at v5 this asserted the bare run substitutes as [NUMBER]. The
    # recognizer reads "1234567" here as a DATE, recorded as an
    # unclassified temporal finding over the identical span; the
    # protected registry now governs pass 1 and vetoes the shape-only
    # digit-run candidate, so the run is preserved and recorded
    # instead. This is the measured digit-run hole F1 closes (a
    # >= 7-digit operative/temporal-read quantity substituting by
    # shape alone). The v6 rule matrix is pinned in
    # tests/test_washing_v6.py.
    result = detect_all("the run 1234567 finished early")
    assert result.findings == ()
    assert [f.class_name for f in result.registry_blocked] == ["long_digit_run"]
    washed, _ = wash_identity("the run 1234567 finished early")
    assert washed == "the run 1234567 finished early"


def test_s2_labelled_id_restore_exact_pseudonymized():
    text = "Header UCI#: 1234567 and again UCI#: 1234567."
    token_map = OpaqueTokenMap()
    washed, findings = wash_identity(text, pseudonymize=True, token_map=token_map)
    assert [f.class_name for f in findings] == ["labelled_id", "labelled_id"]
    result = token_map.restore(washed)
    assert result.integrity_ok
    assert result.text == text


# ------------------------------------------------------------- S3 addresses

def test_s3_address_with_zip_substitutes_as_one_span():
    text = "Send it to 123 Main Street, Watsonville, CA 95076 please."
    findings = detect(text)
    addr = [f for f in findings if f.class_name == "address"]
    assert len(addr) == 1
    assert addr[0].matched == "123 Main Street, Watsonville, CA 95076"
    washed, _ = wash_identity(text)
    assert washed == "Send it to [LOCATION] please."


def test_s3_address_zip4_and_multiline():
    text = "123 Main Street\nWatsonville, CA 95076-1234"
    findings = detect(text)
    addr = [f for f in findings if f.class_name == "address"]
    assert len(addr) == 1
    assert addr[0].matched == text
    washed, _ = wash_identity(text)
    assert washed == "[LOCATION]"


def test_s3_po_box_address():
    text = "P.O. Box 123, Watsonville, CA 95076"
    findings = detect(text)
    addr = [f for f in findings if f.class_name == "address"]
    assert len(addr) == 1
    assert addr[0].matched == text


def test_s3_bare_zip_never_matched():
    text = "the form code 95076 was entered in error"
    findings = detect(text)
    assert all(f.matched != "95076" for f in findings)
    washed, _ = wash_identity(text)
    assert "95076" in washed


def test_s3_operative_five_digit_quantities_preserved():
    text = "the ledger recorded 25000 credits and 10800 seconds of service"
    washed, _ = wash_identity(text)
    assert "25000" in washed
    assert "10800" in washed


@requires_recognizer
def test_s3_zip_absorbed_after_recognition_location():
    text = "The office is in Watsonville, CA 95076 and open weekdays."
    washed, _ = wash_identity(text)
    assert "95076" not in washed


@requires_recognizer
def test_s3_zip_absorbed_titlecase_state_with_comma():
    # The IPP's provider-line form: "City, Ca, 95076" — title-case state
    # code, comma after it.
    text = "Write to the clinic at 55 River Road, Salinas, Ca, 93901 soon."
    washed, _ = wash_identity(text)
    assert "93901" not in washed


def test_s3_caps_address_line_without_street_type():
    # The IPP's ALL-CAPS provider form: number + caps words + ST + ZIP,
    # no commas, no street-type word. The terminal ST+ZIP is the anchor.
    text = "Billing: 999 ELM PARK CENTER CA 95076 USA"
    findings = detect(text)
    addr = [f for f in findings if f.class_name == "address"]
    assert len(addr) == 1
    assert addr[0].matched == "999 ELM PARK CENTER CA 95076"
    # The same caps words without the ST+ZIP tail are not an address.
    assert not [
        f for f in detect("999 ELM PARK CENTER announced today")
        if f.class_name == "address"
    ]


# ------------------------------------------------------------- S4 furniture

_FORM = "MENDOZA, JOSIAS"


def _pattern_person_covering(text, form):
    return [
        f for f in detect(text)
        if f.class_name == "person_name" and f.source == "pattern"
        and f.matched == form
    ]


def test_s4_labelled_furniture_single_span():
    text = f"Consumer: {_FORM}\nDOB: 01/02/1990\nUCI#: 1234567"
    covering = _pattern_person_covering(text, _FORM)
    assert len(covering) == 1
    assert covering[0].matched == _FORM


def test_s4_own_line_furniture():
    text = f"Regional Center\n{_FORM}\nPlan period follows."
    covering = _pattern_person_covering(text, _FORM)
    assert len(covering) == 1


def test_s4_block_line_with_labelled_field():
    text = f"{_FORM}  DOB: 01/02/1990"
    covering = _pattern_person_covering(text, _FORM)
    assert len(covering) == 1


def test_s4_repeated_line_furniture():
    text = f"{_FORM} -- page header\nbody text here\n{_FORM} -- page header"
    covering = _pattern_person_covering(text, _FORM)
    assert len(covering) == 2


def test_s4_caps_form_in_prose_not_promoted():
    # Capitalization + comma shape alone, mid-prose, no label, no own
    # line, no labelled field, no repetition: the pattern tier must not
    # claim it. (Recognition's own reading is a separate matter.)
    text = "the firm DEWEY, CHEATHAM announced its earnings on Tuesday"
    covering = _pattern_person_covering(text, "DEWEY, CHEATHAM")
    assert covering == []


# ------------------------------------------------------- S5 variant clusters

@requires_recognizer
def test_s5_variant_cluster_recorded_counts_only():
    text = "Marta Ellison attended the review. Martha Ellison signed the form."
    result = detect_all(text)
    pn = [c for c in result.variant_clusters if c.class_name == "person_name"]
    assert len(pn) == 1
    assert pn[0].surface_count == 2
    assert pn[0].occurrence_count == 2


@requires_recognizer
def test_s5_variants_keep_distinct_tokens_no_unification():
    text = "Marta Ellison attended the review. Martha Ellison signed the form."
    token_map = OpaqueTokenMap()
    washed, _ = wash_identity(text, pseudonymize=True, token_map=token_map)
    tokens = {tok for tok in token_map._by_token}
    assert len(tokens) == 2  # two surfaces, two tokens — never merged
    assert token_map.restore(washed).text == text


@requires_recognizer
def test_s5_trace_carries_counts_not_surfaces():
    text = "Marta Ellison attended the review. Martha Ellison signed the form."
    out = wash(WashRequest(material=text, pseudonymize=True))
    assert isinstance(out, WashRelease)
    clusters = out.trace.to_dict()["variant_clusters"]
    assert clusters and clusters[0]["surface_count"] == 2
    assert "Ellison" not in str(out.trace.to_dict())


@requires_recognizer
def test_s5_unrelated_names_do_not_cluster():
    text = "Marta Ellison attended. Jonas Keller signed."
    result = detect_all(text)
    assert result.variant_clusters == ()


# ------------------------------------------------- coverage assurance layer

def test_assurance_catches_the_measured_phone_escape():
    findings = assert_payload("reach him at (831)555 - 1234 anytime")
    assert any(f.kind == "phone_shaped" for f in findings)


def test_assurance_zip_shapes():
    assert any(f.kind == "zip_shaped" for f in assert_payload("ship to 95076-1234"))
    assert any(f.kind == "zip_shaped" for f in assert_payload("Watsonville, CA 95076"))
    # A bare 5-digit operative quantity is NOT a ZIP assertion.
    assert assert_payload("the total was 25000 units overall") == []


def test_assurance_labelled_value_and_digit_run():
    kinds = {f.kind for f in assert_payload("UCI#: 1234567")}
    assert "labelled_value" in kinds
    assert "digit_run" in kinds


def test_assurance_malformed_and_unmapped_tokens():
    assert any(
        f.kind == "malformed_token"
        for f in assert_payload("token [[WASH_REF:person_name:xyz]] here")
    )
    token_map = OpaqueTokenMap()
    forged = "[[WASH_REF:person_name:" + "a" * 32 + "]]"
    assert any(
        f.kind == "unmapped_token"
        for f in assert_payload(f"see {forged}", token_map=token_map)
    )
    real = token_map.add("Some Person", "person_name", surface="Some Person")
    assert assert_payload(f"see {real}", token_map=token_map) == []


def test_assurance_adds_gate_refusal_detector_cannot_see():
    # A bare ZIP+4 is outside every detection class (S3 deliberately does
    # not substitute bare ZIPs) — the independent layer is what refuses.
    reasons = verify_payload_clean("the ZIP is 95076-1234 in the file")
    assert "coverage_assertion:zip_shaped" in reasons


def test_assurance_clean_payload_passes():
    assert verify_payload_clean("the session ran 90 minutes at 10:30") == []


# ------------------------------------------- negative controls at the gate

def test_operative_document_releases_with_content_intact():
    text = (
        "Administer 500 mg twice daily; the session ran 90 minutes; "
        "the balance was 25000 credits; the visit starts at 10:30."
    )
    out = wash(WashRequest(material=text))
    assert isinstance(out, WashRelease)
    for kept in ("500 mg", "90 minutes", "25000", "10:30"):
        assert kept in out.payload
    assert out.trace.coverage_assertion_findings == 0


def test_discriminated_quantities_not_labelled_ids():
    # Operative discriminators (Batch numbers) carry no ID label and
    # must not be absorbed by the labelled_id class; the digits survive.
    # (Recognition's own readings of words like "Ward" are v4 behaviour
    # outside this control's claim.)
    text = "Batch 1234 and Batch 1235 were compared in the run."
    washed, findings = wash_identity(text)
    assert "labelled_id" not in [f.class_name for f in findings]
    assert "1234" in washed
    assert "1235" in washed
