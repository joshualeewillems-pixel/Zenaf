"""
identity_wash_v6 — S6 bounded iterative remediation + F1 protected
registry in pass 1 (founder decisions 2026-12-08 23:06; design
establishment + reconciliation of 2026-12-08; implementation
authorized 2026-12-09).

Coverage map (design obligations):

- segment-table unit tests: substitution tables, composition
  (associativity, attribution), three-valued span translation,
  forward translation;
- mask behavioural identity: the loop's segment-producing mask yields
  byte-identical masked text to the gate's own masking;
- the F1 / precedence rule matrix for ``_registry_veto`` (pass-1 rule
  and the stricter remediation rule), deterministically, on synthetic
  spans;
- convergence calculus with a STUB detector (the real recognizer is
  not a test oracle for state machinery): convergence, exhaustion at
  the cap, ambiguity (blocker-only residuals; registry-vetoed
  residuals), detector change, and the retired states exercised by
  fault injection (a consumed target reappearing is an integrity
  failure — reconciliation (e));
- the section-1 property test: multi-pass byte-exact restoration with
  an entity whose occurrences are discovered across passes and
  interleave in the original;
- token immunity: an emergent finding abutting a token substitutes
  cleanly; one crossing a token is a blocker and never substitutes;
- operative preservation (section 4): a wash whose only "clean"
  outcome would require substituting an operative span refuses
  (ambiguity), and operative content adjacent to emergent names
  survives every pass verbatim;
- capability composition: the iteration record rides the trace; F1
  preservation + the independent digit-run assertion compose to a
  refusal, not a silent release; the token-survival check is recorded
  when the security stage redacts a wash token (reconciliation (a)).
"""
from __future__ import annotations

import re

import pytest

from local_ai.washing import (
    WashRefusal,
    WashRelease,
    WashRequest,
    recognition,
    wash,
)
from local_ai.washing import identity, iteration
from local_ai.washing.identity import (
    DetectionResult,
    IdentityFinding,
    ProtectedSpan,
    TemporalFinding,
    _registry_veto,
)
from local_ai.washing.iteration import (
    RemediationDriver,
    SegmentTable,
    apply_substitutions,
    mask_with_table,
    run_identity_stage,
)
from local_ai.washing.tokens import OpaqueTokenMap, WASH_TOKEN_RE


# ------------------------------------------------------------ stub detector

def _finding(text, needle, cls="person_name", source="recognition",
             label="[NAME]", token_original=None, occurrence=0):
    start = -1
    for _ in range(occurrence + 1):
        start = text.index(needle, start + 1)
    return IdentityFinding(
        start=start, end=start + len(needle), class_name=cls,
        label=label, source=source, matched=needle,
        token_original=token_original,
    )


def _result(findings=(), *, temporal=(), quantity=(), available=None):
    if available is None:
        available = recognition.recognizer_available()
    findings = tuple(findings)
    return DetectionResult(
        findings=findings,
        temporal_findings=tuple(temporal),
        recognizer_available=available,
        quantity_spans=tuple(quantity),
        raw_candidates=findings,
    )


class _Script:
    """A detect_all stub: one behaviour per call, in order."""

    def __init__(self, *behaviours):
        self.behaviours = list(behaviours)
        self.calls = 0

    def __call__(self, text):
        self.calls += 1
        if self.behaviours:
            return self.behaviours.pop(0)(text)
        return _result()


def _no_findings(text):
    return _result()


# ---------------------------------------------------------- segment tables

def test_apply_substitutions_emits_attributed_table():
    out, table = apply_substitutions("abcdef", [(1, 3, "XX")])
    assert out == "aXXdef"
    assert table.translate_output_span(0, 1) == ("literal", (0, 1))
    assert table.translate_output_span(1, 3) == ("replacement", None)
    # a span crossing the replacement boundary is partial
    assert table.translate_output_span(0, 2) == ("partial", None)
    assert table.translate_output_span(2, 4) == ("partial", None)
    assert table.forward_translate(0, 1) == (0, 1)
    assert table.forward_translate(1, 3) is None
    assert table.forward_translate(3, 6) == (3, 6)


def test_segment_composition_is_associative_and_attributed():
    text = "Marta Ellison called the office today."
    t1_text, a = apply_substitutions(text, [(0, 13, "[[W1]]")])
    i = t1_text.index("called")
    t2_text, b = apply_substitutions(t1_text, [(i, i + 6, " token ")])
    j = t2_text.index("office")
    t3_text, c = apply_substitutions(t2_text, [(j, j + 6, "[ORG]")])
    left = a.compose(b).compose(c)
    right = a.compose(b.compose(c))
    assert left.out_len == right.out_len == len(t3_text)
    for start in range(0, len(t3_text), 3):
        for end in range(start + 1, len(t3_text) + 1, 4):
            assert left.translate_output_span(start, end) == \
                right.translate_output_span(start, end)
    # the substituted name has replacement ancestry in the composition
    kind, _ = left.translate_output_span(0, 6)
    assert kind == "replacement"
    # untouched literal text translates exactly
    k = t3_text.index("today.")
    kind, span = left.translate_output_span(k, k + 6)
    assert kind == "literal"
    assert text[span[0]:span[1]] == "today."


def test_mask_with_table_matches_gate_masking_text():
    payload = "Call [[WASH_REF:person_name:0123456789abcdef]] or [NAME] at [SSN]."
    masked, table = mask_with_table(payload)
    expected = WASH_TOKEN_RE.sub("[[WASH_REF]]", payload)
    expected = identity._PLAIN_TOKEN_RE.sub(" token ", expected)
    assert masked == expected
    # the placeholder region has replacement ancestry; literal text not
    i = masked.index("[ token ]")
    kind, _ = table.translate_output_span(i, i + len("[ token ]"))
    assert kind == "replacement"
    kind, span = table.translate_output_span(0, 4)
    assert kind == "literal" and span == (0, 4)


# ------------------------------------------------------------- veto matrix

def _prot(start, end, kind="operative_duration", tier="classifier"):
    return ProtectedSpan(start, end, kind, tier)


def _cand(start, end, cls="person_name", source="recognition"):
    return IdentityFinding(
        start=start, end=end, class_name=cls, label="[X]",
        source=source, matched="",
    )


def test_veto_p1_labelled_identity_never_protected():
    f = _cand(10, 20, cls="labelled_id", source="clinic")
    assert _registry_veto(f, 0, (_prot(10, 20),)) is False
    assert _registry_veto(f, 0, (_prot(10, 20),), remediation=True) is False


def test_veto_p4_sanctioned_clock_exception():
    f = _cand(10, 30, cls="general_date", source="recognition")
    clock = _prot(15, 20, kind="operative_time_substituted")
    assert _registry_veto(f, 1, (clock,)) is False
    assert _registry_veto(f, 1, (clock,), remediation=True) is False


def test_veto_pass1_digit_run_any_intersection():
    f = _cand(10, 17, cls="long_digit_run", source="presence")
    assert _registry_veto(f, 2, (_prot(10, 17, kind="quantity", tier="label_only"),)) is True
    assert _registry_veto(f, 2, (_prot(12, 14, kind="quantity", tier="label_only"),)) is True
    assert _registry_veto(f, 2, (_prot(16, 25),)) is True


def test_veto_pass1_recognition_any_intersection():
    f = _cand(10, 30, cls="organization", source="recognition")
    assert _registry_veto(f, 1, (_prot(12, 14, kind="quantity", tier="label_only"),)) is True
    assert _registry_veto(f, 1, (_prot(28, 40),)) is True  # crossing


def test_veto_pass1_structured_pattern_governs_its_own_text():
    phone = _cand(10, 22, cls="phone", source="clinic+presence")
    frag = _prot(10, 13, kind="quantity", tier="label_only")
    assert _registry_veto(phone, 1, (frag,)) is False
    unclass = _prot(10, 22, kind="unclassified_temporal")
    assert _registry_veto(phone, 1, (unclass,)) is False
    # ...but a classified operative span containing it vetoes
    duration = _prot(5, 30, kind="operative_duration")
    assert _registry_veto(phone, 1, (duration,)) is True


def test_veto_remediation_is_strict_p2():
    phone = _cand(10, 22, cls="phone", source="clinic+presence")
    frag = _prot(10, 13, kind="quantity", tier="label_only")
    assert _registry_veto(phone, 1, (frag,), remediation=True) is True
    assert _registry_veto(phone, 1, (_prot(21, 30),), remediation=True) is True


# ------------------------------------------------- driver: property (sec.1)

_MARTA = (
    "Marta Ellison opened the review. Marta Ellison presented the file. "
    "In the middle, Marta Ellison answered questions while Marta took notes."
)


def _marta_pass1(text):
    return _result([
        _finding(text, "Marta Ellison", occurrence=0),
        _finding(text, "Marta Ellison", occurrence=2),
        _finding(text, "Marta took", token_original="Marta Ellison"),
    ])


def _marta_scan1(text):
    # only the middle full-form occurrence is still literal in the
    # masked view; the stub finds it there
    return _result([_finding(text, "Marta Ellison", occurrence=0)])


def test_property_multi_pass_byte_exact_restoration_interleaved():
    token_map = OpaqueTokenMap()
    outcome = run_identity_stage(
        _MARTA, pseudonymize=True, token_map=token_map,
        detect_all_fn=_Script(_marta_pass1, _marta_scan1, _no_findings),
    )
    assert outcome.refusal_reasons == ()
    assert outcome.iteration_record["terminal_state"] == "converged"
    assert outcome.iteration_record["rounds_used"] == 1
    assert outcome.iteration_record["detector_invocations"] == 3
    restored = token_map.restore(outcome.artefact)
    assert restored.integrity_ok
    assert restored.text == _MARTA
    # occurrence records sit in original-offset order across passes:
    # the round-1 occurrence (offset between pass-1's first and third)
    # was inserted, not appended
    (token,) = set(m.group(0) for m in WASH_TOKEN_RE.finditer(outcome.artefact))
    offsets = [m[0] for m in token_map.occurrence_meta(token)]
    assert offsets == sorted(offsets)
    assert len(offsets) == 4


def test_converged_without_engagement_is_not_engaged():
    outcome = run_identity_stage(
        "Marta Ellison called.",
        pseudonymize=False, token_map=None,
        detect_all_fn=_Script(
            lambda t: _result([_finding(t, "Marta Ellison")]),
            _no_findings,
        ),
    )
    assert outcome.refusal_reasons == ()
    assert outcome.artefact == "[NAME] called."
    assert outcome.iteration_record["terminal_state"] == "not_engaged"
    assert outcome.iteration_record["engaged"] is False


# ------------------------------------------------------ driver: exhaustion

_ZEDS = "Report: Zedalpha noted. Zedbeta noted. Zedgamma noted. " \
        "Zeddelta noted. Zedepsilon noted."


def _zed_scan(text):
    m = re.search(r"Zed[a-z]+", text)
    if m is None:
        return _result()
    return _result([IdentityFinding(
        start=m.start(), end=m.end(), class_name="person_name",
        label="[NAME]", source="recognition", matched=m.group(0),
    )])


def test_exhaustion_at_cap_refuses():
    outcome = run_identity_stage(
        _ZEDS, pseudonymize=False, token_map=None,
        detect_all_fn=_Script(_no_findings, _zed_scan, _zed_scan,
                              _zed_scan, _zed_scan, _zed_scan),
    )
    assert outcome.refusal_reasons == (iteration.REASON_EXHAUSTED,)
    assert outcome.iteration_record["rounds_used"] == 3
    # 1 initial analysis + 4 residual scans (R_1..R_4): the loop-side
    # invocation accounting of reconciliation (e)
    assert outcome.iteration_record["detector_invocations"] == 5
    assert outcome.artefact is None


# ------------------------------------------------------- driver: ambiguity

def test_ambiguity_from_token_crossing_blocker():
    def pass1(text):
        return _result([_finding(text, "Marta Ellison")])

    def scan(text):
        i = text.index("[ token ]")
        return _result([IdentityFinding(
            start=i, end=i + 20, class_name="entity", label="[ENTITY]",
            source="recognition", matched=text[i:i + 20],
        )])

    driver = RemediationDriver(
        "Marta Ellison called the office today.",
        pseudonymize=True, token_map=OpaqueTokenMap(),
        detect_all_fn=_Script(pass1, scan),
    )
    outcome = driver.run()
    assert outcome.refusal_reasons == (iteration.REASON_AMBIGUITY,)
    # the blocker was never substituted: only the pass-1 entry exists
    assert len(driver.ledger.entries) == 1


def test_ambiguity_from_registry_vetoed_residual():
    # section 4's refusal shape: the only "clean" outcome would require
    # substituting an operative span — the loop refuses instead
    material = "The session runs 90 minutes daily."
    start = material.index("90 minutes")

    def initial(text):
        return _result(temporal=[TemporalFinding(
            start=start, end=start + 10, kind="operative_duration",
            matched="90 minutes",
        )])

    def scan(text):
        return _result([_finding(text, "90 minutes", cls="entity",
                                 label="[ENTITY]")])

    outcome = run_identity_stage(
        material, pseudonymize=False, token_map=None,
        detect_all_fn=_Script(initial, scan),
    )
    assert outcome.refusal_reasons == (iteration.REASON_AMBIGUITY,)
    record = outcome.iteration_record
    assert record["totals"]["operative_preserved"] == 1
    assert record["totals"]["operative_total"] == 1


def test_abutting_emergent_finding_substitutes_and_restores():
    material = "Marta EllisonZedfield spoke at length."

    def pass1(text):
        return _result([_finding(text, "Marta Ellison")])

    def scan1(text):
        return _result([_finding(text, "Zedfield", cls="person_name")])

    token_map = OpaqueTokenMap()
    outcome = run_identity_stage(
        material, pseudonymize=True, token_map=token_map,
        detect_all_fn=_Script(pass1, scan1, _no_findings),
    )
    assert outcome.refusal_reasons == ()
    assert token_map.restore(outcome.artefact).text == material
    tokens = [m.group(0) for m in WASH_TOKEN_RE.finditer(outcome.artefact)]
    assert len(tokens) == 2 and tokens[0] != tokens[1]


# ------------------------------------------- driver: detector change/fault

def test_detector_change_mid_loop_refuses():
    def initial(text):
        return _result([_finding(text, "Marta Ellison")], available=True)

    def scan(text):
        return _result(available=False)

    outcome = run_identity_stage(
        "Marta Ellison called.", pseudonymize=False, token_map=None,
        detect_all_fn=_Script(initial, scan),
    )
    assert outcome.refusal_reasons == (iteration.REASON_DETECTOR_CHANGED,)


class _RepeatingDriver(RemediationDriver):
    """Fault injection: re-reports a consumed target as a residual."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._scans = 0
        self._consumed = {}

    def _scan_residuals(self, payload, table):
        triples, blockers, result = super()._scan_residuals(payload, table)
        self._scans += 1
        if self._scans == 1:
            self._consumed = dict(triples)
        elif self._consumed:
            triples = {**triples, **self._consumed}
        return triples, blockers, result


def test_consumed_target_reappearing_is_integrity_failure():
    material = "Zedalpha noted. Zedbeta noted."

    def scan(text):
        return _zed_scan(text)

    driver = _RepeatingDriver(
        material, pseudonymize=False, token_map=None,
        detect_all_fn=_Script(_no_findings, scan, scan, scan),
    )
    outcome = driver.run()
    assert outcome.refusal_reasons == (iteration.REASON_INTEGRITY,)


# -------------------------------------------------- operative preservation

def test_operative_content_survives_real_detector_wash():
    material = (
        "Marta Ellison confirmed the session runs 90 minutes, "
        "starting 09:00, with a dosage of 500 mg twice daily."
    )
    out = wash(WashRequest(material=material, pseudonymize=True))
    assert isinstance(out, WashRelease)
    assert "90 minutes" in out.payload
    assert "09:00" in out.payload
    assert "500 mg" in out.payload
    totals = out.trace.iteration["totals"]
    assert totals["operative_preserved"] == totals["operative_total"]
    assert totals["operative_total"] >= 2


# ------------------------------------------------------ capability records

def test_f1_preservation_composes_with_assurance_to_refusal():
    # F1 preserves the operative quantity (registry veto in pass 1);
    # the independent digit-run assertion then refuses the payload at
    # the gate — conjunctive release (design section 7), not a silent
    # release of the digits and not a silent substitution either.
    out = wash(WashRequest(
        material="the balance was 2500000 credits in total",
        pseudonymize=True,
    ))
    assert isinstance(out, WashRefusal)
    assert "coverage_assertion:digit_run" in out.reasons
    pass1 = out.trace.iteration["passes"][0]
    assert pass1["registry_blocked_by_class"] == {"long_digit_run": 1}


def test_token_survival_recorded_when_security_redacts_a_token():
    # reconciliation (a)'s reachable shape: "token: <substituted span>"
    # — the security stage redacts the wash token itself; the survival
    # check records the failure in the trace rather than staying silent
    out = wash(WashRequest(
        material="token: jane@example.com is the contact",
        pseudonymize=True,
    ))
    assert out.trace.iteration["token_survival"] == "failed"


def test_iteration_record_rides_trace_on_ordinary_wash():
    out = wash(WashRequest(material="Marta Ellison called the office."))
    assert isinstance(out, WashRelease)
    record = out.trace.to_dict()["iteration"]
    assert record["terminal_state"] == "not_engaged"
    assert record["integrity_self_check"] == "passed"
    assert record["detector_invocations"] == 2
    # F2 as adopted for v1: the security transform's recompute-equality
    # is recorded alongside the class/count attribution.
    assert record["security_conformance"] == "passed"
