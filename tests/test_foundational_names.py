"""Foundational names reconciliation (founder direction 2026-12-02 §6).

The seven foundational character names — Rumi, Valen, Maeve, Lucian,
Aria, Severine, Jynx — are recorded on the canonical records as a
property of the character definition, with the distinct standing
"foundational". These tests pin the four-way distinction the
direction requires:

- foundational name      → canonical record identity.personal_name
                           (text + standing "foundational")
- role identifier        → record seat_id + identity.role (untouched)
- archetypal designation → identity.character (untouched)
- visitor-specific naming → the naming lookup / visitor state /
                           You-profile echo store (untouched, and
                           still taking its own precedence)

...and pin that the recording manufactures NOTHING: no depth, no
milestone, no keystone/encounter completion, no visitor state, and
no change to what any renderer emits.
"""

from __future__ import annotations

import copy

from local_ai.council import naming as N
from local_ai.council.canonical.bear import BEAR_RECORD
from local_ai.council.canonical.crane import CRANE_RECORD
from local_ai.council.canonical.firebrand import FIREBRAND_RECORD
from local_ai.council.canonical.fox import FOX_RECORD
from local_ai.council.canonical.gardener import GARDENER_RECORD
from local_ai.council.canonical.raven import RAVEN_RECORD
from local_ai.council.canonical.weaver import WEAVER_RECORD
from local_ai.council.render import (
    eligible_field,
    eligible_fields,
    render_bear_ordinary,
    render_crane_ordinary,
    render_firebrand_ordinary,
    render_fox_ordinary,
    render_gardener_ordinary,
    render_raven_ordinary,
    render_weaver_ordinary,
)

# seat_id -> (record, foundational name, role text, character text,
#             stock display name from the archetype registry)
SEATS = {
    "mentor": (GARDENER_RECORD, "Rumi", "Mentor", "Gardener", "Mentor"),
    "champion": (FIREBRAND_RECORD, "Valen", "Champion", "Firebrand", "Champion"),
    "guardian": (BEAR_RECORD, "Maeve", "Guardian", "Bear", "Guardian"),
    "ambassador": (CRANE_RECORD, "Lucian", "Ambassador", "Crane", "Ambassador"),
    "conductor": (WEAVER_RECORD, "Aria", "Conductor", "Weaver", "Conductor"),
    "skeptic": (RAVEN_RECORD, "Severine", "Skeptic", "Raven", "Skeptic"),
    "maverick": (FOX_RECORD, "Jynx", "Maverick", "Fox", "Maverick"),
}

RENDERERS = {
    "mentor": render_gardener_ordinary,
    "champion": render_firebrand_ordinary,
    "guardian": render_bear_ordinary,
    "ambassador": render_crane_ordinary,
    "conductor": render_weaver_ordinary,
    "skeptic": render_raven_ordinary,
    "maverick": render_fox_ordinary,
}


# ---------------------------------------------------------------------------
# (a) Each canonical record resolves its foundational name AS foundational
# ---------------------------------------------------------------------------


def test_all_seven_records_carry_foundational_names():
    assert set(SEATS) == {
        "mentor", "champion", "guardian", "ambassador",
        "conductor", "skeptic", "maverick",
    }
    for seat_id, (record, name, _role, _char, _stock) in SEATS.items():
        assert record["seat_id"] == seat_id
        field = record["identity"]["personal_name"]
        assert field["text"] == name, seat_id
        # A distinct standing: foundational — not the old "unselected"
        # selection slot, and not "adopted" (the renderer-eligibility
        # standing), so the name is recorded without entering the
        # ordinary adopted-content machinery.
        assert field["standing"] == "foundational", seat_id
        assert field["category"] == "identity", seat_id
        # The unselected-candidate framing is gone: no default
        # sentinel, no favorites list implying an open selection.
        assert "default" not in field, seat_id
        assert "favorites" not in field, seat_id


def test_firebrand_valen_is_foundational_not_a_candidate():
    field = FIREBRAND_RECORD["identity"]["personal_name"]
    assert field["text"] == "Valen"
    assert field["standing"] == "foundational"


# ---------------------------------------------------------------------------
# (d) Role identifiers and archetypal designations are untouched
# ---------------------------------------------------------------------------


def test_role_and_character_untouched():
    for seat_id, (record, _name, role, character, _stock) in SEATS.items():
        assert record["identity"]["role"]["text"] == role, seat_id
        assert record["identity"]["role"]["standing"] == "adopted", seat_id
        assert record["identity"]["character"]["text"] == character, seat_id
        assert record["identity"]["character"]["standing"] == "adopted", seat_id


# ---------------------------------------------------------------------------
# (b) No progression / milestone / encounter state is created or implied
# ---------------------------------------------------------------------------


def test_foundational_name_is_not_renderer_eligible():
    # Renderer eligibility requires standing "adopted" AND category
    # conviction/characterization. The foundational field (standing
    # "foundational", category "identity") fails both checks, so the
    # recording cannot leak into a prompt as adopted content.
    for seat_id, (record, name, _r, _c, _s) in SEATS.items():
        assert eligible_field(record, "identity", "personal_name") is None, seat_id
        assert ("identity", "personal_name") not in eligible_fields(record), seat_id
        assert name not in str(eligible_fields(record)), seat_id


def test_no_depth_or_milestone_state():
    # Depth is computed from approved training signals only; the
    # canonical recording feeds nothing into it. A visitor with no
    # history stands exactly where they stood before the correction:
    # zero depth, every rename/avatar milestone locked, no face
    # revealed (keystone 1 not complete).
    assert N.archetype_depths(None) == {aid: 0.0 for aid in SEATS}
    status = N.rename_status(None)
    assert status["all_rename_unlocked"] is False
    assert status["custom_archetype"]["unlocked"] is False
    for entry in status["archetypes"]:
        assert entry["depth"] == 0.0, entry["id"]
        assert entry["rename_unlocked"] is False, entry["id"]
        assert entry["avatar_unlocked"] is False, entry["id"]
        assert entry["face_revealed"] is False, entry["id"]
    for seat_id in SEATS:
        assert N.keystone_one_done(None, seat_id) is False, seat_id


def test_rendering_without_visitor_state_is_unchanged():
    # With no visitor state / no authorized name, every seat renders
    # exactly the identity it rendered before the reconciliation:
    # role + character essence, no personal name anywhere, no
    # address clause. (Prompt-level proof the foundational recording
    # changes no encounter.)
    for seat_id, (record, name, _r, character, _s) in SEATS.items():
        renderer = RENDERERS[seat_id]
        lines = renderer(record, detail="compact")
        joined = "\n".join(lines)
        assert f"You are the {character}" in lines[0], seat_id
        assert "calls you" not in joined, seat_id
        assert name not in joined, seat_id


def test_records_are_not_mutated_by_resolution():
    for seat_id, (record, _n, _r, _c, _s) in SEATS.items():
        before = copy.deepcopy(record)
        RENDERERS[seat_id](record, detail="compact")
        N.get_display_name(None, seat_id)
        assert record == before, seat_id


# ---------------------------------------------------------------------------
# (c) Existing naming behavior is unchanged
# ---------------------------------------------------------------------------


def test_stock_display_names_unchanged():
    # The naming lookup still resolves the stock (role) display name
    # for a visitor with no customization — the foundational name
    # does NOT become the lookup's answer.
    for seat_id, (_record, name, _r, _c, stock) in SEATS.items():
        assert N.get_display_name(None, seat_id) == stock, seat_id
        assert N.get_display_name(None, seat_id) != name, seat_id


def test_visitor_chosen_name_still_takes_its_own_path():
    # Weaver: a visitor-chosen name in visitor state still renders
    # as the address clause, and only as the address clause.
    lines = render_weaver_ordinary(
        WEAVER_RECORD, {"personal_name": "Allegra"}, detail="compact"
    )
    assert lines[0].endswith("The visitor calls you Allegra.")
    assert "Aria" not in "\n".join(lines)
    # Bear (lookup-authorized pattern): same contract.
    lines = render_bear_ordinary(
        BEAR_RECORD, authorized_name="Bram", detail="compact"
    )
    assert lines[0].endswith("The visitor calls you Bram.")
    assert "Maeve" not in "\n".join(lines)
