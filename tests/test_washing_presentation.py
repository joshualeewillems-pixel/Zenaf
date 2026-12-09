"""
Document-scoped presentation helper (wash_presentation_v1) — beside the
token machinery, founder authorization 2026-12-08 §II.

Renderer-side guarantees pinned here: complete references (whole-token
substitution only), pairwise-distinct presentations for distinct
entities, split entities visibly split (never merged through a shared
role, never silently resolved), no original identifier text in the
rendered payload beyond what the washed payload itself carries, and the
canonical map untouched (occurrence-aware restore round-trips before
and after rendering). Model-side behaviours the investigation measured
(invented references, output fragmenting, reference swapping, attribute
migration) are NOT things a presentation can prevent — the helper's
module docstring states that contract; these tests pin only what the
renderer itself guarantees.

The integration section verifies the helper against the CURRENT
identity_wash_v5 capability on the three measured prose fixtures —
sanitised for the classes the capability covers, NOT de-identified.
"""
from __future__ import annotations

import re

import pytest

from local_ai.washing import (
    IDENTITY_WASH_VERSION,
    WashRelease,
    WashRequest,
    render_presentation,
    wash,
)
from local_ai.washing import recognition
from local_ai.washing.presentation import (
    REASON_CLASS_NOT_ROLE_ELIGIBLE,
    REASON_NO_ROLE_SUPPLIED,
    REASON_ROLE_DISCLOSES_ORIGINAL,
    REASON_ROLE_NOT_IN_PAYLOAD_PROSE,
    REASON_ROLE_SHAPE_INVALID,
    REASON_ROLE_SHARED,
)
from local_ai.washing.tokens import OpaqueTokenMap, WASH_TOKEN_RE

_AVAILABLE = recognition.recognizer_available()
requires_recognizer = pytest.mark.skipif(
    not _AVAILABLE,
    reason="spaCy en_core_web_sm not available in this test environment",
)

_ALIAS_SHAPE_RE = re.compile(r"\[[A-Z][A-Z0-9_]*-\d+\]")


def _map_with(*specs):
    """specs: (original, class_name, surface-or-None). Returns (map, {original: token})."""
    m = OpaqueTokenMap()
    toks = {}
    for original, cls, surface in specs:
        toks[original] = m.add(original, cls, surface=surface)
    m.freeze_sent()
    return m, toks


# ------------------------------------------------------------- alias form

def test_alias_numbering_first_appearance_per_class():
    m, t = _map_with(
        ("Marta Ellison", "person_name", "Marta Ellison"),
        ("Harborview Community Clinic", "organization", "Harborview Community Clinic"),
        ("Priya Nair", "person_name", "Priya Nair"),
    )
    payload = f"{t['Marta Ellison']} met {t['Harborview Community Clinic']} and {t['Priya Nair']}; {t['Marta Ellison']} left."
    out = render_presentation(payload, m)
    assert out.payload == (
        "[PERSON-1] met [ORG-1] and [PERSON-2]; [PERSON-1] left."
    )
    assert [e.form for e in out.entries] == ["alias", "alias", "alias"]
    assert all(e.fallback_reason == REASON_NO_ROLE_SUPPLIED for e in out.entries)
    assert out.entries[0].occurrences == 2
    assert out.unknown_tokens == ()


def test_alias_numbering_restarts_per_document():
    m, t = _map_with(("Marta Ellison", "person_name", "Marta Ellison"))
    payload = f"{t['Marta Ellison']} spoke."
    first = render_presentation(payload, m)
    second = render_presentation(payload, m)
    assert first.entries[0].alias == "[PERSON-1]"
    assert second.entries[0].alias == "[PERSON-1]"  # no cross-document stability
    assert first.payload == second.payload == "[PERSON-1] spoke."


def test_unknown_class_gets_sanitized_label():
    m, t = _map_with(("X-1138", "weird_class", "X-1138"))
    out = render_presentation(f"code {t['X-1138']} end", m)
    assert out.payload == "code [WEIRD_CLASS-1] end"


def test_payload_without_tokens_passes_through():
    m, _ = _map_with(("Marta Ellison", "person_name", "Marta Ellison"))
    out = render_presentation("nothing to render here", m)
    assert out.payload == "nothing to render here"
    assert out.entries == ()
    assert render_presentation("", m).payload == ""


def test_unknown_token_shaped_strings_left_untouched_and_accounted():
    m, t = _map_with(("Marta Ellison", "person_name", "Marta Ellison"))
    foreign = "[[WASH_REF:person_name:0123456789abcdef0123456789abcdef]]"
    payload = f"{t['Marta Ellison']} and {foreign} appeared."
    out = render_presentation(payload, m)
    assert foreign in out.payload  # never guessed, never partially restored
    assert out.unknown_tokens == (foreign,)
    assert len(out.entries) == 1


# -------------------------------------------------------------- role form

def test_role_preferred_when_it_passes_the_disclosure_rule():
    m, t = _map_with(("Marta Ellison", "person_name", "Marta Ellison"))
    payload = f"{t['Marta Ellison']}, the clinic director, must approve the roster."
    out = render_presentation(payload, m, roles={t["Marta Ellison"]: "the clinic director"})
    entry = out.entries[0]
    assert entry.form == "role"
    assert entry.rendered == "the clinic director"
    assert entry.fallback_reason is None
    assert out.payload == "the clinic director, the clinic director, must approve the roster."


def test_role_not_in_payload_prose_falls_back_to_alias():
    m, t = _map_with(("Marta Ellison", "person_name", "Marta Ellison"))
    payload = f"{t['Marta Ellison']} must approve the roster."
    out = render_presentation(payload, m, roles={t["Marta Ellison"]: "the chief executive"})
    entry = out.entries[0]
    assert entry.form == "alias"
    assert entry.rendered == "[PERSON-1]"
    assert entry.fallback_reason == REASON_ROLE_NOT_IN_PAYLOAD_PROSE


def test_role_disclosing_an_original_falls_back_even_when_phrase_in_prose():
    # Belt-and-braces limb of the rule: even if a phrase containing a
    # mapped original somehow survives in prose (a wash-stage miss), the
    # presentation must not re-attach it as an entity's description.
    m, t = _map_with(
        ("Marta Ellison", "person_name", "Marta Ellison"),
        ("Tom Okafor", "person_name", "Tom Okafor"),
    )
    payload = (
        f"The Marta Ellison tribute band played; {t['Tom Okafor']} attended."
    )
    out = render_presentation(
        payload, m, roles={t["Tom Okafor"]: "Marta Ellison tribute band"}
    )
    entry = out.entries[0]
    assert entry.form == "alias"
    assert entry.fallback_reason == REASON_ROLE_DISCLOSES_ORIGINAL


def test_role_disclosing_a_recorded_surface_falls_back():
    m, t = _map_with(
        ("Marta Ellison", "person_name", "Marta Ellison"),
        ("Marta Ellison", "person_name", "Marta"),  # bare occurrence, same token
        ("Tom Okafor", "person_name", "Tom Okafor"),
    )
    payload = f"Marta's supervisor introduced {t['Tom Okafor']}."
    out = render_presentation(
        payload, m, roles={t["Tom Okafor"]: "Marta's supervisor"}
    )
    entry = out.entries[0]
    assert entry.form == "alias"
    assert entry.fallback_reason == REASON_ROLE_DISCLOSES_ORIGINAL


def test_temporal_classes_are_not_role_eligible():
    m, t = _map_with(("24 January", "general_date", "24 January"))
    payload = f"The clinic sits on {t['24 January']}."
    out = render_presentation(payload, m, roles={t["24 January"]: "the third Saturday"})
    entry = out.entries[0]
    assert entry.form == "alias"
    assert entry.rendered == "[DATE-1]"
    assert entry.fallback_reason == REASON_CLASS_NOT_ROLE_ELIGIBLE


def test_role_with_reference_shape_is_invalid():
    m, t = _map_with(("Marta Ellison", "person_name", "Marta Ellison"))
    payload = f"{t['Marta Ellison']}, the boss [PERSON-9], spoke."
    out = render_presentation(
        payload, m, roles={t["Marta Ellison"]: "the boss [PERSON-9]"}
    )
    entry = out.entries[0]
    assert entry.form == "alias"
    assert entry.fallback_reason == REASON_ROLE_SHAPE_INVALID


# ------------------------------------------- shared roles / split entities

def test_shared_role_never_merges_distinct_entities():
    # The wash's unresolved split: "Rosa Jimenez" and bare "Rosa" are two
    # map tokens. Both are "the receptionist" in the source's vocabulary.
    # Presentation must keep them distinguishable and visibly split.
    m, t = _map_with(
        ("Rosa Jimenez", "person_name", "Rosa Jimenez"),
        ("Rosa", "person_name", "Rosa"),
    )
    payload = (
        f"{t['Rosa Jimenez']}, the receptionist, has seniority. "
        f"{t['Rosa']} has told the director she will refuse."
    )
    roles = {t["Rosa Jimenez"]: "the receptionist", t["Rosa"]: "the receptionist"}
    out = render_presentation(payload, m, roles=roles)
    by_original = {e.token: e for e in out.entries}
    full, bare = by_original[t["Rosa Jimenez"]], by_original[t["Rosa"]]
    assert full.form == bare.form == "role_alias"
    assert full.fallback_reason == bare.fallback_reason == REASON_ROLE_SHARED
    assert full.rendered == "the receptionist [PERSON-1]"
    assert bare.rendered == "the receptionist [PERSON-2]"
    assert full.rendered != bare.rendered
    assert "the receptionist [PERSON-1]" in out.payload
    assert "the receptionist [PERSON-2]" in out.payload


def test_distinct_presentations_are_pairwise_distinct():
    m, t = _map_with(
        ("Batch A", "person_name", "Batch A"),
        ("Batch B", "person_name", "Batch B"),
        ("Ana Lindqvist", "person_name", "Ana Lindqvist"),
    )
    payload = f"{t['Batch A']} and {t['Batch B']} were mixed by {t['Ana Lindqvist']}."
    out = render_presentation(payload, m)
    rendered = [e.rendered for e in out.entries]
    assert len(set(rendered)) == len(rendered) == 3


# ------------------------------------------------- canonical map untouched

def test_rendering_does_not_mutate_the_canonical_map():
    m = OpaqueTokenMap()
    tok = m.add("Marta Ellison", "person_name", surface="Marta Ellison")
    assert m.add("Marta Ellison", "person_name", surface="Marta") == tok
    m.freeze_sent()
    payload = f"{tok}, the clinic director, directs. {tok} starts early."
    before = m.restore(payload)
    assert before.text == "Marta Ellison, the clinic director, directs. Marta starts early."
    out = render_presentation(payload, m, roles={tok: "the clinic director"})
    assert "the clinic director" in out.payload
    after = m.restore(payload)
    assert after.text == before.text  # occurrence records intact, restore unchanged
    assert len(m) == 1


# ------------------------------------- integration against identity_wash_v5
# The three measured prose texts, verbatim from the initial experiment's
# fixtures (~/workspace/feasibility-venue/exp/situations.py), as in
# test_washing_recognition.py.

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


def _token_for(token_map, original):
    for tok, (orig, _cls) in token_map._by_token.items():
        if orig == original:
            return tok
    return None


def _roles_for(token_map, by_original):
    roles = {}
    for original, role in by_original.items():
        tok = _token_for(token_map, original)
        if tok is not None:
            roles[tok] = role
    return roles


def _wash_v4(source):
    assert IDENTITY_WASH_VERSION == "identity_wash_v5"
    out = wash(WashRequest(material=source, pseudonymize=True))
    assert isinstance(out, WashRelease)
    assert out.trace.identity_version == "identity_wash_v5"
    assert out.token_map is not None
    return out


def _assert_rendering_invariants(out, result, source, gone):
    payload, rendered = out.payload, result.payload
    # Every known token fully replaced; nothing token-shaped remains.
    assert WASH_TOKEN_RE.findall(rendered) == []
    assert result.unknown_tokens == ()
    distinct_in_payload = {m.group(0) for m in WASH_TOKEN_RE.finditer(payload)}
    assert {e.token for e in result.entries} == distinct_in_payload
    # Distinct entities render pairwise-distinct presentations.
    rendered_forms = [e.rendered for e in result.entries]
    assert len(set(rendered_forms)) == len(rendered_forms)
    # Completeness: each alias-form reference occurs exactly as often as
    # its token did; every alias-shaped string in the output is assigned.
    assigned_aliases = {
        e.alias for e in result.entries if e.form in ("alias", "role_alias")
    }
    alias_matches = _ALIAS_SHAPE_RE.findall(rendered)
    assert set(alias_matches) <= assigned_aliases
    expected_alias_uses = sum(
        e.occurrences for e in result.entries if e.form in ("alias", "role_alias")
    )
    assert len(alias_matches) == expected_alias_uses
    for e in result.entries:
        if e.form == "alias":
            assert rendered.count(e.rendered) == e.occurrences
        else:
            assert rendered.count(e.rendered) >= e.occurrences
    # No original identifier text beyond what the washed payload carries.
    for name in gone:
        assert name not in rendered, name
    # The canonical map is untouched: occurrence-aware restore of the
    # canonical payload still reproduces the source exactly.
    assert len(out.token_map) == len(distinct_in_payload)
    restored = out.token_map.restore(payload)
    assert restored.integrity_ok and restored.text == source


@requires_recognizer
def test_v4_rel01_roles_split_stays_visible_and_restore_round_trips():
    out = _wash_v4(REL_SOURCE)
    roles = _roles_for(out.token_map, {
        "Harborview Community Clinic": "the clinic",
        "Marta Ellison": "the clinic director",
        "Priya Nair": "the physician",
        "Dev Patel": "the senior nurse practitioner",
        "Rosa Jimenez": "the receptionist",
        "Rosa": "the receptionist",
        "Tom Okafor": "the laboratory technician",
    })
    result = render_presentation(out.payload, out.token_map, roles)
    _assert_rendering_invariants(out, result, REL_SOURCE, gone=(
        "Marta", "Ellison", "Priya", "Nair", "Dev Patel", "Rosa", "Jimenez",
        "Tom", "Okafor", "Harborview", "January",
    ))
    by_token = {e.token: e for e in result.entries}
    marta = by_token[_token_for(out.token_map, "Marta Ellison")]
    assert marta.form == "role" and marta.rendered == "the clinic director"
    assert marta.occurrences == 2  # full form + propagated bare mention, one token
    # The wash's unresolved Rosa split stays visibly split under a shared role.
    full = by_token[_token_for(out.token_map, "Rosa Jimenez")]
    bare = by_token[_token_for(out.token_map, "Rosa")]
    assert full.form == bare.form == "role_alias"
    assert full.rendered != bare.rendered
    assert full.rendered.startswith("the receptionist [")
    assert bare.rendered.startswith("the receptionist [")
    # Temporal tokens take aliases, never roles.
    dates = [e for e in result.entries if e.class_name == "general_date"]
    assert dates and all(e.form == "alias" for e in dates)


@requires_recognizer
def test_v4_ops02_role_presence_rule_and_alias_fallback():
    out = _wash_v4(OPS_SOURCE)
    roles = _roles_for(out.token_map, {
        "Sunrise Bakery": "the bakery",
        # Not present in the payload's surviving prose (the source says
        # "owned by", never "the bakery's owner") -> alias + reason.
        "Ana Lindqvist": "the bakery's owner",
    })
    result = render_presentation(out.payload, out.token_map, roles)
    _assert_rendering_invariants(out, result, OPS_SOURCE, gone=(
        "Ana", "Lindqvist", "Jonas", "Reber", "Sunrise", "Cafe Nord", "Bergen",
    ))
    by_token = {e.token: e for e in result.entries}
    bakery = by_token[_token_for(out.token_map, "Sunrise Bakery")]
    assert bakery.form == "role" and bakery.rendered == "the bakery"
    ana = by_token[_token_for(out.token_map, "Ana Lindqvist")]
    assert ana.form == "alias"
    assert ana.fallback_reason == REASON_ROLE_NOT_IN_PAYLOAD_PROSE
    assert ana.occurrences == 2  # full form + propagated bare "Ana", one token


@requires_recognizer
def test_v4_adv03_dates_only_all_alias_form():
    out = _wash_v4(ADV_SOURCE)
    result = render_presentation(out.payload, out.token_map)
    _assert_rendering_invariants(out, result, ADV_SOURCE, gone=(
        "June", "September", "November",
    ))
    # The v4 wash of adv-03 tokenizes only the three month-name dates;
    # the quasi-identifying structure survives in prose (the fixture's
    # stated residue) and the presentation neither adds nor removes it.
    assert len(result.entries) == 3
    assert all(e.form == "alias" and e.class_name == "general_date"
               for e in result.entries)
    assert [e.alias for e in result.entries] == ["[DATE-1]", "[DATE-2]", "[DATE-3]"]
    assert "340 residents" in result.payload
