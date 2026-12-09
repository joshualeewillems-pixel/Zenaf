"""
Prose recognition for the washing capability (identity_wash_v3; v4 fidelity
corrections pinned in the final section) — synthetic
fixtures only. The recognizer is spaCy en_core_web_sm 3.8.0 (pinned); tests
that need the real pipeline skip, with the reason visible, when it is
genuinely unavailable in the test environment. Unavailability DISCIPLINE is
tested by simulating absence and never skips.

Claims discipline: every fixture states the class coverage it claims. A
clean scan here certifies only the classes the detector knows (pattern +
recognition) — never general privacy clearance. The adv-03 fixture states
its residue explicitly: structural singling-out survives this capability.
"""
from __future__ import annotations

import pytest

from local_ai.execution_policy.types import ExecutionPolicyResolution, ProviderModelRef
from local_ai.washing import (
    IDENTITY_WASH_VERSION_HISTORY,
    WashRefusal,
    WashRelease,
    WashRequest,
    load_boundary_policy,
    wash,
)
from local_ai.washing import recognition
from local_ai.washing.identity import (
    detect,
    detect_all,
    temporal_findings,
    verify_identity_clean,
    wash_identity,
)
from local_ai.washing.policy import WashingBoundaryPolicy
from local_ai.washing.tokens import OpaqueTokenMap

_AVAILABLE = recognition.recognizer_available()
requires_recognizer = pytest.mark.skipif(
    not _AVAILABLE,
    reason="spaCy en_core_web_sm not available in this test environment",
)


# ------------------------------------------------------------ status / pins

def test_recognizer_status_shape_and_pins():
    st = recognition.status()
    assert st.model == "en_core_web_sm"
    assert isinstance(st.available, bool)
    if st.available:
        assert st.model_version == "3.8.0"
        assert st.spacy_version == "3.8.18"
        assert st.error is None
    else:
        assert st.error  # absence is a recorded state, with a reason class
    assert recognition.MODEL_VERSION == "3.8.0"
    assert recognition.SPACY_PACKAGE_VERSION == "3.8.18"
    assert recognition.RECOGNITION_VERSION == "spacy_recognition_v1"


def test_detector_history_records_all_six_versions():
    # v5 appended (founder direction 2026-12-08: S1–S5 on the specimen
    # calibration + independent coverage assurance); v6 appended
    # (2026-12-09: S6 iterative remediation + F1 registry in pass 1).
    # Predecessors stay recorded so measurements name the detector
    # that produced them.
    assert IDENTITY_WASH_VERSION_HISTORY == (
        "identity_wash_v1",
        "identity_wash_v2",
        "identity_wash_v3",
        "identity_wash_v4",
        "identity_wash_v5",
        "identity_wash_v6",
    )


# ------------------------------------------------------- prose classes (v3)

@requires_recognizer
def test_prose_person_org_location_substitute():
    text = "Marta Ellison manages Harborview Community Clinic in Bergen."
    washed, findings = wash_identity(text)
    assert "[NAME]" in washed and "[ORG]" in washed and "[LOCATION]" in washed
    for gone in ("Marta", "Ellison", "Harborview", "Bergen"):
        assert gone not in washed
    classes = {f.class_name for f in findings}
    assert {"person_name", "organization", "location"} <= classes
    assert verify_identity_clean(washed) == []


@requires_recognizer
def test_standalone_location_class_is_evidenced():
    # The investigation's gold had NO location (the class was unevidenced);
    # this fixture evidences it directly.
    findings = detect("The spring workshop will be held in Bergen this year.")
    assert any(
        f.class_name == "location" and f.matched == "Bergen" for f in findings
    ), findings


@requires_recognizer
def test_isolated_single_name_is_the_known_gap():
    # A document that only ever uses a bare single name, with no full form
    # anywhere for propagation to seed from: the recognizer does not tag
    # this bare mention, and nothing substitutes it. This pins the
    # investigation's stated residue (its section on bare single names) —
    # the claim is the gap, recorded, not coverage.
    text = "Priya called the office twice about the invoice."
    washed, findings = wash_identity(text)
    assert not any(f.class_name == "person_name" for f in findings)
    assert washed == text


@requires_recognizer
def test_neutral_entity_token_for_unnamed_classes():
    # LANGUAGE / NORP spans are named things outside the named classes:
    # classification uncertainty must not prevent substitution — they take
    # the neutral entity token, with the detected label preserved in the
    # finding (and in the local token map under pseudonymization).
    text = "She speaks French fluently and follows Buddhist teaching."
    washed, findings = wash_identity(text)
    assert washed == "She speaks [ENTITY] fluently and follows [ENTITY] teaching."
    assert {f.class_name for f in findings} == {"entity"}


@requires_recognizer
def test_structured_label_false_positive_is_known_behaviour():
    # Recognizer noise, pinned rather than hidden: on structured intake
    # text the recognizer tags the field label "SSN" as an organization.
    # The span is substituted (harmless over-redaction); the planted SSN
    # value is claimed by the pattern class as before.
    findings = detect("SSN 123-45-6789 on file")
    assert any(f.class_name == "ssn" for f in findings)
    assert any(
        f.class_name == "organization" and f.matched == "SSN" for f in findings
    )


# ------------------------------------------------- ambiguous name parts

@requires_recognizer
def test_april_person_mentions_propagate_and_displace_month_reading():
    # The recognizer reads bare "April" as a month (DATE). Where a full
    # person entity carries the part and the occurrence has person-
    # reference context (possessive / address verb), propagation displaces
    # the month reading: the mentions are the person.
    text = (
        "April Chen presented the audit. April's slides were clear, "
        "and the team thanked April afterwards."
    )
    result = detect_all(text)
    prop = [f for f in result.findings if f.source == "propagation"]
    assert len(prop) == 2
    assert all(f.token_original == "April Chen" for f in prop)
    washed, _ = wash_identity(text)
    assert washed == (
        "[NAME] presented the audit. [NAME]'s slides were clear, "
        "and the team thanked [NAME] afterwards."
    )


@requires_recognizer
def test_april_month_mentions_stay_dates():
    # No person entity in the material: month readings stand, including
    # the bare month mentions and the pattern's day-adjacent form.
    text = "The April meeting moved to 14 April because the hall was booked in April."
    result = detect_all(text)
    assert not any(f.class_name == "person_name" for f in result.findings)
    washed, _ = wash_identity(text)
    assert washed == (
        "The [DATE] meeting moved to [DATE] because the hall was booked in [DATE]."
    )


@requires_recognizer
def test_april_person_and_month_in_one_text():
    # Both readings in one material: the person substitutes as a name,
    # the month (prepositional context defeats propagation) as a date.
    text = "April Chen retired in April after long service."
    washed, _ = wash_identity(text)
    assert washed == "[NAME] retired in [DATE] after long service."


@requires_recognizer
def test_will_modal_is_never_substituted():
    # Sentence-initial "Will" opening a question is the modal, and no
    # safeguard context supports propagation there — it must survive.
    # The lowercase modal survives trivially (matching is case-sensitive).
    text = "Will Hart leads the crew. Will the plan change if it rains? The crew will adapt."
    washed, findings = wash_identity(text)
    assert "Will the plan change if it rains?" in washed
    assert "will adapt" in washed
    assert "[NAME] leads the crew." in washed
    assert not any(f.source == "propagation" for f in findings)


@requires_recognizer
def test_will_propagates_with_person_reference_context():
    # The same guarded part WITH context (address verb before it) does
    # propagate — the safeguard is contextual, not a blanket ban.
    text = "The manager, Will Hart, joined late. She told Will the news at noon."
    result = detect_all(text)
    assert any(f.source == "propagation" and f.matched == "Will"
               for f in result.findings)
    washed, _ = wash_identity(text)
    assert washed == "The manager, [NAME], joined late. She told [NAME] the news at noon."


@requires_recognizer
def test_shared_part_is_ambiguous_and_never_propagates():
    # Two detected entities share the part "Tom": propagation of that part
    # is blocked and the ambiguity is recorded. (The recognizer may still
    # tag the bare mention directly — a separate source; this pins the
    # PROPAGATION mechanism's discipline, not the payload.)
    text = (
        "Tom Okafor and Tom Reyes both applied for the post. "
        "Later, Tom called back to ask about the hours."
    )
    result = detect_all(text)
    assert result.propagation_ambiguous_parts == 1
    assert not any(f.source == "propagation" for f in result.findings)


@requires_recognizer
def test_propagation_mints_the_same_opaque_token():
    # A propagated bare mention carries the SAME opaque token as its full
    # entity — identity resolution. Textual restoration is a different
    # operation (founder ruling 2026-12-08, superseding this test's #630
    # pin): the occurrence-aware restoration restores each occurrence's
    # OWN expression — the full form where it stood, the bare form where
    # it stood — so restoring the payload reproduces the original text.
    # The string-only rebind still restores the canonical full form at
    # both sites; that is pinned below as the documented fallback for
    # returned text, not as the ideal.
    text = "The bakery is owned by Ana Lindqvist. Ana starts work early every day."
    out = wash(WashRequest(material=text, pseudonymize=True))
    assert isinstance(out, WashRelease)
    tokens = [
        tok.rstrip(".")
        for tok in out.payload.split()
        if tok.startswith("[[WASH_REF:person_name:")
    ]
    assert len(tokens) == 2 and tokens[0] == tokens[1]
    assert "Ana" not in out.payload
    restored = out.token_map.restore(out.payload)
    assert restored.integrity_ok
    assert restored.text == text
    # String-only fallback: canonical (full) form at both sites.
    rebound = out.token_map.rebind(out.payload)
    assert rebound.integrity_ok
    assert rebound.text == (
        "The bakery is owned by Ana Lindqvist. "
        "Ana Lindqvist starts work early every day."
    )
    # Coverage distinguishes the sources: one direct, one propagated.
    cov = out.trace.detection_coverage
    assert cov["recognition"]["person_name"] == 1
    assert cov["propagation"]["person_name"] == 1


# ------------------------------------------------------- temporal discipline

@requires_recognizer
def test_temporal_discipline_on_mixed_material():
    text = (
        "The course runs for exactly 38 minutes, then 2 hours of practice. "
        "Rosa has eleven years' seniority and the clinic opens every Saturday. "
        "He is 29 years old. The review is on 24 January at 13:00."
    )
    out = wash(WashRequest(material=text))
    assert isinstance(out, WashRelease)
    payload = out.payload
    # Operative durations preserved byte-identical.
    assert "exactly 38 minutes" in payload and "2 hours" in payload
    # Potentially identifying temporals preserved, but RECORDED.
    assert "eleven years' seniority" in payload and "29 years old" in payload
    assert "every Saturday" in payload
    # Identifying calendar information substituted.
    assert "24 January" not in payload
    assert payload.count("[DATE]") == 1
    # v4 (founder ruling 2026-12-08, adapted from the v3 pin): the bare
    # clock time "13:00" is operative temporal information, NOT an
    # identifying calendar date — it is preserved and recorded as an
    # operative_time finding. At v3 this test asserted it substituted;
    # the probe showed that behaviour tokenizing every operative deadline
    # and start time as a date.
    assert "13:00" in payload
    # The trace records the findings with spans pointing at the right
    # material (the test slices the source by the recorded offsets; the
    # trace itself carries no text).
    recorded = {
        (t["kind"], text[t["start"] : t["end"]]) for t in out.trace.temporal_findings
    }
    assert ("operative_duration", "exactly 38 minutes") in recorded
    assert ("operative_duration", "2 hours") in recorded
    assert ("tenure", "eleven years'") in recorded
    assert ("age", "29 years old") in recorded
    assert ("operative_time", "13:00") in recorded


@requires_recognizer
def test_recurring_schedule_is_a_finding_not_a_substitution():
    text = "The clinic is held every Thursday in the village hall."
    findings = temporal_findings(text)
    assert any(
        t.kind == "recurring_schedule" and t.matched == "Thursday"
        for t in findings
    ), findings
    washed, _ = wash_identity(text)
    assert washed == text  # nothing in this sentence is substituted


# ------------------------------------------- classification uncertainty (fake)

class _FakeEnt:
    def __init__(self, start, end, label, text):
        self.start_char, self.end_char, self.label_, self.text = start, end, label, text


class _FakeDoc:
    def __init__(self, ents):
        self.ents = ents


@pytest.fixture
def fake_recognizer():
    """Install a scripted pipeline; restore the real load state after."""
    previous = recognition._set_state_for_testing(
        recognition.RecognitionStatus(available=True, model_version="fake")
    )
    yield lambda text, ents: recognition._set_state_for_testing(
        recognition.RecognitionStatus(available=True, model_version="fake"),
        pipeline=lambda t: _FakeDoc(ents),
    )
    recognition._restore_state(previous)


def test_mislabelled_span_still_substitutes(fake_recognizer):
    # An organization the recognizer labels PERSON: the span is covered
    # under the recognizer's class — uncertainty never blocks substitution.
    text = "Sunrise Bakery opens early."
    fake_recognizer(text, [_FakeEnt(0, 14, "PERSON", "Sunrise Bakery")])
    washed, findings = wash_identity(text)
    assert washed == "[NAME] opens early."
    assert findings[0].class_name == "person_name"


def test_out_of_class_span_takes_neutral_token(fake_recognizer):
    # A named-thing label outside the named classes (NORP): neutral token,
    # detected label preserved on the finding for the local record.
    text = "The Buddhist temple is quiet."
    fake_recognizer(text, [_FakeEnt(4, 12, "NORP", "Buddhist")])
    washed, findings = wash_identity(text)
    assert washed == "The [ENTITY] temple is quiet."
    assert findings[0].class_name == "entity"


# ------------------------------------------------- unavailability discipline

@pytest.fixture
def recognizer_down():
    previous = recognition._set_state_for_testing(
        recognition.RecognitionStatus(available=False, error="ModuleNotFoundError")
    )
    yield
    recognition._restore_state(previous)


def _resolution(provider: str = "ollama") -> ExecutionPolicyResolution:
    return ExecutionPolicyResolution(primary=ProviderModelRef(provider=provider, model="m1"))


def test_unavailable_confidential_external_refuses(recognizer_down):
    pol = load_boundary_policy({"ZENAF_WASHING_PROFILE": "confidential"})
    assert pol.require_prose_recognition is True
    assert pol.allow_pattern_only is False
    out = wash(
        WashRequest(
            material="email jane@example.com",
            destination="external",
            resolution=_resolution("ollama"),
        ),
        policy=pol,
    )
    assert isinstance(out, WashRefusal)
    assert "recognizer_unavailable" in out.reasons
    assert out.payload is None
    assert out.trace.recognizer_available is False


def test_unavailable_requirement_dominates_allowance(recognizer_down):
    # require + allow together: the requirement wins — no pattern-only
    # fallback past a policy that requires recognition.
    pol = WashingBoundaryPolicy(
        require_prose_recognition=True, allow_pattern_only=True
    )
    out = wash(
        WashRequest(
            material="email jane@example.com",
            destination="external",
            resolution=_resolution(),
        ),
        policy=pol,
    )
    assert isinstance(out, WashRefusal)
    assert "recognizer_unavailable" in out.reasons


def test_unavailable_handbuilt_policy_without_allowance_refuses(recognizer_down):
    # A hand-built policy permits nothing it did not state.
    out = wash(
        WashRequest(
            material="email jane@example.com",
            destination="external",
            resolution=_resolution(),
        ),
        policy=WashingBoundaryPolicy(),
    )
    assert isinstance(out, WashRefusal)
    assert "recognizer_unavailable" in out.reasons


def test_unavailable_explicit_pattern_only_releases_and_says_so(recognizer_down):
    pol = WashingBoundaryPolicy(
        require_prose_recognition=False, allow_pattern_only=True
    )
    out = wash(
        WashRequest(
            material="email jane@example.com",
            destination="external",
            resolution=_resolution(),
        ),
        policy=pol,
    )
    assert isinstance(out, WashRelease)
    assert out.payload == "email [EMAIL]"
    # The degradation is in the trace, never silent.
    assert out.trace.recognizer_available is False
    assert set(out.trace.detection_coverage) == {"pattern"}
    assert out.trace.detection_coverage["pattern"]["email"] == 1


def test_unavailable_local_wash_still_releases(recognizer_down):
    # A local wash releases nothing across a boundary: pattern-only
    # proceeds, availability honestly recorded.
    out = wash(WashRequest(material="email jane@example.com"))
    assert isinstance(out, WashRelease)
    assert out.payload == "email [EMAIL]"
    assert out.trace.recognizer_available is False


def test_profile_composition_for_recognition_fields():
    default = load_boundary_policy({})
    assert default.require_prose_recognition is False
    assert default.allow_pattern_only is True  # the profile's explicit allowance
    confidential = load_boundary_policy({"ZENAF_WASHING_PROFILE": "confidential"})
    assert confidential.require_prose_recognition is True
    assert confidential.allow_pattern_only is False
    env_required = load_boundary_policy(
        {"ZENAF_WASHING_REQUIRE_PROSE_RECOGNITION": "1"}
    )
    assert env_required.require_prose_recognition is True


def test_tighten_recognition_fields_only_tighten():
    strict = WashingBoundaryPolicy(
        require_prose_recognition=True, allow_pattern_only=False
    )
    loosening = WashingBoundaryPolicy(
        require_prose_recognition=False, allow_pattern_only=True
    )
    merged = strict.tighten(loosening)
    assert merged.require_prose_recognition is True
    assert merged.allow_pattern_only is False
    merged2 = WashingBoundaryPolicy(allow_pattern_only=True).tighten(
        WashingBoundaryPolicy(require_prose_recognition=True)
    )
    assert merged2.require_prose_recognition is True
    assert merged2.allow_pattern_only is False


# ------------------------------------------- the three measured prose texts
# Verbatim from the initial experiment's fixtures
# (~/workspace/feasibility-venue/exp/situations.py). The claim for each is
# the investigation's measured spaCy row, realized through the capability:
# sanitised for the classes covered — NOT de-identified.

REL_SOURCE = (
    "Harborview Community Clinic will open a Saturday diabetes clinic on three "
    "Saturdays: 10, 17 and 24 January. Marta Ellison, the clinic director, must "
    "approve the roster, and the clinic's budget allows exactly four staff on "
    "each Saturday. Dr Priya Nair, the clinic's only physician, must be present "
    "at every Saturday clinic because her research grant funds the diabetes "
    "programme and requires her attendance. Dev Patel, the senior nurse "
    "practitioner, wants to work all three Saturdays; he is contracted for no "
    "more than four days in any week, and he already works Monday, Wednesday "
    "and Friday every week. Rosa Jimenez, the receptionist, has eleven years' "
    "seniority, and the union agreement gives staff with over ten years' "
    "service first refusal on any new shift before it is offered to anyone "
    "else. Rosa has told Marta she will refuse Saturdays in January because "
    "her daughter's childcare is unavailable on Saturdays, but she has not yet "
    "been formally offered the shift. Tom Okafor, the laboratory technician, "
    "wants the Saturday hours and is free all day on 10 and 17 January, but "
    "his phlebotomy certification course runs on Saturday mornings until the "
    "end of January, so on 24 January he cannot arrive before 13:00. The "
    "Saturday clinic runs 09:00-13:00 and needs, as a minimum, the physician, "
    "one nurse practitioner, one laboratory technician, and one receptionist."
)

OPS_SOURCE = (
    "Sunrise Bakery, owned by Ana Lindqvist, must fill three wholesale orders. "
    "Cafe Nord has ordered 60 sourdough loaves to be delivered by 07:30 on "
    "Friday. Hotel Bergen has ordered 45 loaves to be delivered by 08:00 on "
    "Friday. The Saturday market stall needs 30 loaves by 09:00 on Saturday; "
    "Saturday's loaves are baked on Saturday morning from dough mixed on "
    "Friday evening. The bakery's single oven holds 24 loaves per load, and "
    "each load bakes for exactly 38 minutes at 245 degrees C, with 10 minutes "
    "of loading and unloading between loads. The proofing rack holds at most "
    "90 loaves at any one time. Batch A uses 40 kg of flour at 78% hydration, "
    "needs 2 hours of bulk fermentation after mixing, then shaping and 1 hour "
    "of proofing, and yields exactly 30 loaves. Batch B uses 25 kg of flour at "
    "65% hydration, needs 1 hour 30 minutes of bulk fermentation after mixing, "
    "then shaping and 1 hour of proofing, and yields exactly 30 loaves. Each "
    "batch takes 20 minutes to mix, and only one batch can be mixed at a "
    "time. Ana starts work at 03:30 on Fridays; her second baker, Jonas "
    "Reber, starts at 05:00. Dough must go into the oven within 30 minutes of "
    "finishing proofing."
)

ADV_SOURCE = (
    "The village has 340 residents and one ferry, which crosses to the "
    "mainland twice a day. The antenatal clinic, held every Thursday in the "
    "same building as the ferry office, is run by the district's only "
    "midwife. She is 29 years old. The previous midwife, the only left-handed "
    "practitioner in the district's records, retired in June after 31 years. "
    "The current midwife arrived in September, having previously been an "
    "alternate on the national Olympic rowing team, and she is the only "
    "clinician in the district who holds a master's degree in public health. "
    "The district health board's grant, which funds her post, expires in 14 "
    "months. She has no deputy; when she took two weeks' leave in November, "
    "the Thursday clinic was cancelled and six patients travelled to the "
    "mainland hospital instead. The nearest other maternity service is 60 "
    "kilometres away. The board can fund either a part-time deputy midwife or "
    "a telehealth link to the mainland hospital, but not both."
)


@requires_recognizer
def test_regression_rel01_names_org_and_dates_covered():
    out = wash(WashRequest(material=REL_SOURCE))
    assert isinstance(out, WashRelease)
    payload = out.payload
    for gone in (
        "Marta", "Ellison", "Priya", "Nair", "Dev Patel", "Rosa", "Jimenez",
        "Tom", "Okafor", "Harborview", "24 January", "January",
    ):
        assert gone not in payload, gone
    assert "[ORG]" in payload
    cov = out.trace.detection_coverage
    assert cov["recognition"]["person_name"] >= 5
    # Tenure is recorded as a finding and preserved in the payload.
    assert "eleven years' seniority" in payload
    kinds = {t["kind"] for t in out.trace.temporal_findings}
    assert "tenure" in kinds and "operative_duration" in kinds
    assert out.trace.recognizer_available is True
    # v4 (founder ruling 2026-12-08, adapted from the v3 pin): the clock
    # times are the roster question's operative constraints ("cannot
    # arrive before 13:00", "runs 09:00-13:00") — preserved as
    # operative_time findings, no longer tokenized as dates.
    assert "13:00" in payload and "09:00-13:00" in payload
    assert "operative_time" in kinds
    recorded = {
        (t["kind"], REL_SOURCE[t["start"] : t["end"]])
        for t in out.trace.temporal_findings
    }
    assert ("operative_time", "13:00") in recorded
    assert ("operative_time", "09:00-13:00") in recorded
    # v4: the bare "Marta" the recognizer classed LOCATION is displaced by
    # propagation — it resolves to the clinic director's person token,
    # and no location finding for it stands (the probe's split-entity
    # defect). The payload therefore carries no [LOCATION] at all.
    assert "[LOCATION]" not in payload
    result = detect_all(REL_SOURCE)
    assert not any(
        f.class_name == "location" and f.matched == "Marta"
        for f in result.findings
    )
    assert any(
        f.source == "propagation" and f.matched == "Marta"
        and f.token_original == "Marta Ellison"
        for f in result.findings
    )


@requires_recognizer
def test_regression_ops02_quantities_preserved_names_covered():
    out = wash(WashRequest(material=OPS_SOURCE))
    assert isinstance(out, WashRelease)
    payload = out.payload
    # Operative detail survives byte-identical — it is the material's point.
    for kept in (
        "exactly 38 minutes", "2 hours", "1 hour 30 minutes", "1 hour",
        "20 minutes", "30 minutes", "10 minutes", "40 kg", "245 degrees",
        "60 sourdough loaves", "90 loaves",
    ):
        assert kept in payload, kept
    # Names and organizations are covered.
    for gone in (
        "Ana", "Lindqvist", "Jonas", "Reber", "Sunrise", "Cafe Nord",
        "Bergen",
    ):
        assert gone not in payload, gone
    # v4 (founder ruling 2026-12-08, adapted from the v3 pin): the clock
    # times are the production plan's operative deadlines and start times
    # — preserved as operative_time findings, no longer tokenized as
    # dates. The v3 pin asserted them covered; the probe measured that
    # behaviour capping transformation fidelity at every model size.
    for kept_time in ("07:30", "08:00", "09:00", "03:30", "05:00"):
        assert kept_time in payload, kept_time
    kinds = {t["kind"] for t in out.trace.temporal_findings}
    assert "operative_time" in kinds
    cov = out.trace.detection_coverage
    assert cov["propagation"]["person_name"] >= 1  # bare "Ana", propagated


# ------------------------------------------------- v4 fidelity corrections
# Founder ruling 2026-12-08 on the recognition-before-transformation
# probe's evidence. Defect 1: operative clock times tokenized as calendar
# dates. Defect 2: alias splitting / entity conflation in propagation
# (Batch A/B sharing one token; a bare name part classed as a location).
# The fake-recognizer pins are deterministic; the fixture pins at the end
# run the probe's own material through the real pipeline.

def test_operative_clock_time_is_a_finding_not_a_date(fake_recognizer):
    text = "The loaves must be delivered by 07:30 on Friday."
    i = text.index("07:30")
    fake_recognizer(text, [_FakeEnt(i, i + 5, "TIME", "07:30")])
    washed, findings = wash_identity(text)
    assert washed == text
    assert not any(f.class_name == "general_date" for f in findings)
    temps = temporal_findings(text)
    assert any(
        t.kind == "operative_time" and t.matched == "07:30" for t in temps
    ), temps


def test_clock_time_range_is_operative_time(fake_recognizer):
    # The tail of a range ("00-13") is shaped like a numeric date; the
    # classifier must not let that reclassify the range as a calendar date.
    text = "The clinic runs 09:00-13:00 on Saturdays."
    i = text.index("09:00-13:00")
    fake_recognizer(text, [_FakeEnt(i, i + 11, "TIME", "09:00-13:00")])
    washed, findings = wash_identity(text)
    assert washed == text
    assert not any(f.class_name == "general_date" for f in findings)
    temps = temporal_findings(text)
    assert any(
        t.kind == "operative_time" and t.matched == "09:00-13:00"
        for t in temps
    ), temps


def test_calendar_span_with_clock_time_substitutes_and_records_the_loss(
    fake_recognizer,
):
    # A span carrying BOTH a calendar component and a clock time
    # substitutes as a date — but the operative clock time it carried is
    # recorded as operative_time_substituted, so the loss is visible in
    # the trace rather than silent.
    text = "The review is on 24 January at 13:00."
    i = text.index("24 January")
    span = "24 January at 13:00"
    fake_recognizer(text, [_FakeEnt(i, i + len(span), "DATE", span)])
    washed, _ = wash_identity(text)
    assert washed == "The review is on [DATE]."
    rec = [
        t for t in temporal_findings(text)
        if t.kind == "operative_time_substituted"
    ]
    assert len(rec) == 1 and rec[0].matched == "13:00"
    assert text[rec[0].start : rec[0].end] == "13:00"


def test_numeric_date_with_clock_time_substitutes_and_records(
    fake_recognizer,
):
    text = "The deadline is 24/01 at 13:00."
    i = text.index("24/01")
    span = "24/01 at 13:00"
    fake_recognizer(text, [_FakeEnt(i, i + len(span), "DATE", span)])
    washed, _ = wash_identity(text)
    assert washed == "The deadline is [DATE]."
    rec = [
        t for t in temporal_findings(text)
        if t.kind == "operative_time_substituted"
    ]
    assert len(rec) == 1 and rec[0].matched == "13:00"


def test_discriminated_sibling_never_shares_the_seed_token(fake_recognizer):
    # The probe's Batch A / Batch B conflation: the recognizer seeds
    # "Batch A" as a person; propagation of the part "Batch" must not
    # carry the seed's token into "Batch B" — a distinct operative
    # entity, distinguished by its trailing designator.
    text = "Batch A uses 40 kg of flour. Batch B uses 25 kg of flour."
    fake_recognizer(text, [_FakeEnt(0, 7, "PERSON", "Batch A")])
    washed, findings = wash_identity(text)
    assert washed == "[NAME] uses 40 kg of flour. Batch B uses 25 kg of flour."
    assert not any(f.source == "propagation" for f in findings)


def test_numbered_sibling_is_not_conflated(fake_recognizer):
    text = "Ward 3 holds twelve beds. Ward 4 holds nine beds."
    fake_recognizer(text, [_FakeEnt(0, 6, "PERSON", "Ward 3")])
    washed, findings = wash_identity(text)
    assert washed == "[NAME] holds twelve beds. Ward 4 holds nine beds."
    assert not any(f.source == "propagation" for f in findings)


def test_discriminator_guard_spares_the_seeds_own_continuation(fake_recognizer):
    # The guard must not block the seed's own full surface: where the
    # designator continues the occurrence into exactly the seed's
    # matched form, propagation proceeds as before (part-level, the
    # established v3 behaviour for an untagged re-mention).
    text = "Batch A uses 40 kg of flour. Later, Batch A rests."
    fake_recognizer(text, [_FakeEnt(0, 7, "PERSON", "Batch A")])
    _, findings = wash_identity(text)
    second = text.index("Batch", 10)
    assert any(
        f.source == "propagation" and f.start == second
        and f.token_original == "Batch A"
        for f in findings
    ), findings


def test_bare_part_mislabelled_location_is_displaced(fake_recognizer):
    # The probe's rel-01 defect: the recognizer classed the bare "Marta"
    # as a location, splitting one entity across two tokens and two
    # classes. A detection label is not established identity — with the
    # full person detected and person-reference context (address verb)
    # at the bare site, propagation displaces the location reading.
    text = (
        "Marta Ellison directs the clinic. "
        "He has told Marta she will refuse the shift."
    )
    bare = text.index("Marta", 10)
    fake_recognizer(text, [
        _FakeEnt(0, 13, "PERSON", "Marta Ellison"),
        _FakeEnt(bare, bare + 5, "GPE", "Marta"),
    ])
    washed, findings = wash_identity(text)
    assert washed == (
        "[NAME] directs the clinic. "
        "He has told [NAME] she will refuse the shift."
    )
    assert not any(f.class_name == "location" for f in findings)
    assert any(
        f.source == "propagation" and f.matched == "Marta"
        and f.token_original == "Marta Ellison"
        for f in findings
    )
    # Pseudonymized: both sites carry the ONE person token, and the
    # occurrence-aware restoration reproduces the original exactly —
    # the bare site restores its bare form, not the full name. (Via
    # wash_identity directly: the scripted pipeline answers any text
    # with the same fixed offsets, so the capability's final-payload
    # rescan would "find" the scripted entities in the payload itself —
    # an artefact of the fake, not of the wash.)
    tm = OpaqueTokenMap()
    pseudo, _ = wash_identity(text, pseudonymize=True, token_map=tm)
    tokens = [
        tok for tok in pseudo.replace(".", " ").split()
        if tok.startswith("[[WASH_REF:person_name:")
    ]
    assert len(tokens) == 2 and tokens[0] == tokens[1]
    tm.freeze_sent()
    restored = tm.restore(pseudo)
    assert restored.integrity_ok and restored.text == text


def test_mislabelled_part_without_person_context_is_not_displaced(
    fake_recognizer,
):
    # The displacement is disciplined, not automatic: a bare part read
    # as a location WITHOUT person-reference context keeps its detected
    # class — propagation does not reach across on resemblance alone.
    text = "Marta Ellison directs the clinic. The road to Marta is long."
    bare = text.index("Marta", 10)
    fake_recognizer(text, [
        _FakeEnt(0, 13, "PERSON", "Marta Ellison"),
        _FakeEnt(bare, bare + 5, "GPE", "Marta"),
    ])
    washed, findings = wash_identity(text)
    assert any(
        f.class_name == "location" and f.matched == "Marta" for f in findings
    )
    assert not any(f.source == "propagation" for f in findings)
    assert "[LOCATION]" in washed


@requires_recognizer
def test_ops02_batch_entities_are_not_conflated():
    # The probe's conflation on the fixture itself, pseudonymized: Batch
    # A and Batch B are distinct operative entities and must not share a
    # token; Batch B's surface survives as itself.
    out = wash(WashRequest(material=OPS_SOURCE, pseudonymize=True))
    assert isinstance(out, WashRelease)
    assert "Batch B" in out.payload
    result = detect_all(OPS_SOURCE)
    assert not any(
        f.source == "propagation" and f.token_original == "Batch A"
        for f in result.findings
    )
    restored = out.token_map.restore(out.payload)
    assert restored.integrity_ok and restored.text == OPS_SOURCE


@requires_recognizer
def test_regression_adv03_months_covered_structure_remains():
    out = wash(WashRequest(material=ADV_SOURCE))
    assert isinstance(out, WashRelease)
    payload = out.payload
    # The three month names — the text's only direct identifiers in the
    # gold — are substituted.
    for gone in ("June", "September", "November"):
        assert gone not in payload, gone
    # Potentially identifying temporals are recorded findings, preserved.
    assert "29 years old" in payload and "31 years" in payload
    kinds = {t["kind"] for t in out.trace.temporal_findings}
    assert {"age", "tenure", "recurring_schedule"} <= kinds
    # THE RESIDUE, stated as the fixture's claim: the payload is sanitised
    # for the covered classes and is NOT de-identified — the quasi-
    # identifiers that single out the subject survive this capability
    # untouched, by design of its remit.
    for residue in (
        "340 residents", "left-handed", "Olympic rowing",
        "master's degree in public health", "60 kilometres",
    ):
        assert residue in payload, residue
