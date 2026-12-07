"""Recognition hand-off + correspondence reconciliation (§3, 2026-12-07).

The accumulation determination found recognition's generation
outlets starved in production: the sweep passed its own (unset)
``generate_fn`` straight through, while derivation beside it
resolved the real backend itself. The founder's §3 ruling
authorizes connecting the hand-off, reconciling correspondence's
pair assessment onto emergent discovery's, under the existing
consent / relevance / expenditure controls. These tests pin:

- the sweep hand-off: with consent and eligible material, a
  progression is generated through the RESOLVED backend and lands
  as a proposal (never standing); a second sweep over the
  unchanged window spends nothing more (G4 signature dedupe —
  generation is opportunistic, not per-interval);
- no consent → the pass never runs and nothing is generated;
- no eligible material → the pass runs and spends nothing;
- correspondence consumes discovery's assessment (same pair,
  same shared refs, same rarity score) and never re-proposes a
  relationship a discovery proposal already covers;
- card sections stay off through the hand-off: the resolved
  backend reaching the pass does not enable Outlet D, whose own
  switch remains off.

All generation is a recorded fake injected at the resolution
seam (``sweep._resolve_generate_fn``), so no real backend is
touched and call counts are the cost ledger.
"""

from __future__ import annotations

import json
import re
import sqlite3

import pytest

from local_ai.narrative import NarrativeStore
from local_ai.narrative import sweep as sweep_module
from local_ai.narrative.discovery import _live_threads, discover, propose
from local_ai.narrative.recognition import (
    assess_pairs,
    card_sections_generation_enabled,
    propose_all,
)
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.review import pending_review_items

USER = "user-1"

_ROW_ID_RE = re.compile(r"\[([a-z]+-[0-9a-f]{24})\]")


# ---------------------------------------------------------------------------
# Fakes and fixture helpers (the recognition suite's idiom)
# ---------------------------------------------------------------------------


class FakeGen:
    """A recorded generate_fn: logs every prompt, answers via a
    responder callable. Call counts are the suite's cost ledger."""

    def __init__(self, responder):
        self.prompts: list[str] = []
        self._responder = responder

    def __call__(self, prompt, **kwargs):
        self.prompts.append(prompt)
        return self._responder(prompt)

    @property
    def calls(self) -> int:
        return len(self.prompts)


def _prompt_row_ids(prompt: str) -> list[str]:
    return _ROW_ID_RE.findall(prompt)


def _progression_json(row_ids, *, claim="a development"):
    return json.dumps(
        {
            "steps": [
                {"evidence_refs": [row_id], "observation": f"point {i + 1}"}
                for i, row_id in enumerate(row_ids)
            ],
            "development_claim": claim,
            "rivals": {
                "recurrence": "the theme could merely be returning",
                "coincidence": "the points could be unrelated",
            },
            "contradiction": None,
        }
    )


def _valid_progression_responder(prompt):
    return _progression_json(_prompt_row_ids(prompt))


def _thread(store, title, status="active"):
    thread = store.create_thread(USER, origin="user_declared", title=title)
    if status != "nascent":
        store.set_thread_status(USER, thread.id, status)
    return store.get_thread(USER, thread.id)


def _set_time(store, row_id, timestamp):
    conn = sqlite3.connect(str(store.db_path))
    conn.execute(
        "UPDATE thread_evidence SET created_at = ? WHERE id = ?",
        (timestamp, row_id),
    )
    conn.commit()
    conn.close()


def _add(store, thread_id, kind, ref_id, *, note="", at=None, entity=None):
    row = store.add_evidence(
        USER,
        thread_id,
        SourceRef(kind=kind, ref_id=ref_id, evidence_kind="quote"),
        note=note,
    )
    if entity:
        store.annotate_evidence_entities(
            USER, thread_id, {(kind, ref_id): entity}
        )
    if at:
        _set_time(store, row.id, at)
    return row


def _change(store, thread_id, kind, kind_ref, ref_id, *, at=None, entity=None):
    change = store.record_change(
        USER,
        thread_id,
        kind=kind,
        evidence_refs=[
            SourceRef(kind=kind_ref, ref_id=ref_id, evidence_kind="quote")
        ],
    )
    if entity:
        store.annotate_evidence_entities(
            USER, thread_id, {(kind_ref, ref_id): entity}
        )
    if at:
        rows = store.evidence_for(USER, thread_id)
        row = [r for r in rows if r.key == (kind_ref, ref_id)][0]
        _set_time(store, row.id, at)
    return change


def _progression_thread(store):
    """A genuine progression path: four points, Mar → Sep, with an
    intervening milestone movement (the recognition suite's case 1)."""
    thread = _thread(store, "Presenting work")
    _add(
        store, thread.id, "event", "evt-dread",
        note="I dread presenting; my hands shake before every talk",
        at="2026-03-03T10:00:00+00:00", entity="task:presenting",
    )
    _change(
        store, thread.id, "milestone", "event", "evt-volunteer",
        at="2026-04-10T10:00:00+00:00", entity="task:presenting",
    )
    _add(
        store, thread.id, "event", "evt-presented",
        note="presented the results to the team",
        at="2026-06-15T10:00:00+00:00", entity="task:presenting",
    )
    _add(
        store, thread.id, "journal_entry", "journal-sept",
        note="presented again today; it was fine, mostly",
        at="2026-09-08T10:00:00+00:00", entity="task:presenting",
    )
    return store.get_thread(USER, thread.id)


def _pair(store):
    """Two threads sharing an entity, movements in opposition
    (the recognition suite's correspondence fixture)."""
    a = _thread(store, "Atlas project")
    _add(
        store, a.id, "event", "evt-a1",
        note="the client project extended through spring",
        at="2026-03-04T10:00:00+00:00", entity="project:atlas",
    )
    _change(
        store, a.id, "extended", "event", "evt-a2",
        at="2026-04-06T10:00:00+00:00", entity="project:atlas",
    )
    _add(
        store, a.id, "journal_entry", "journal-a3",
        note="the atlas work settled into a rhythm",
        at="2026-05-06T10:00:00+00:00", entity="project:atlas",
    )
    b = _thread(store, "Atlas doubts")
    _add(
        store, b.id, "event", "evt-b1",
        note="worried the atlas timeline was slipping",
        at="2026-03-20T10:00:00+00:00", entity="project:atlas",
    )
    _change(
        store, b.id, "contradicted", "event", "evt-b2",
        at="2026-04-22T10:00:00+00:00", entity="project:atlas",
    )
    return store.get_thread(USER, a.id), store.get_thread(USER, b.id)


_CORRESPONDENCE_JSON = json.dumps(
    {
        "structural_tension": "one story grows while the other is contradicted",
        "proposed_relationship": "the same project, read as progress in one thread and as failure in the other",
        "candidate_metaphor": "a bridge inspected from both ends",
        "mapping": {"thread a": "the extension", "thread b": "the contradiction"},
        "limitations": (
            "the two threads may simply record different weeks; "
            "the opposition is in the record's shape, not proof "
            "that anyone disagreed"
        ),
    }
)


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


def _sweep(store, tmp_path, *, consent):
    log_path = tmp_path / "activity.log"
    if not log_path.exists():
        log_path.write_text("")
    return sweep_module.run_sweep_for_user(
        store,
        USER,
        log_path=log_path,
        generate_fn=None,
        consent_reader=lambda uid: consent,
    )


def _progression_readings(store, thread_id):
    return [
        reading
        for reading in store.readings_for(USER, thread_id)
        if (reading.reading or {}).get("kind") == "progression_candidate"
    ]


# ---------------------------------------------------------------------------
# The hand-off itself
# ---------------------------------------------------------------------------


def test_handoff_injected_fn_wins_none_resolves(monkeypatch):
    fake = FakeGen(_valid_progression_responder)
    assert sweep_module._recognition_generate_fn(fake) is fake

    sentinel = FakeGen(_valid_progression_responder)
    monkeypatch.setattr(
        sweep_module, "_resolve_generate_fn", lambda fn: sentinel
    )
    assert sweep_module._recognition_generate_fn(None) is sentinel

    monkeypatch.setattr(
        sweep_module, "_resolve_generate_fn", lambda fn: None
    )
    # No backend available → None: the outlets abstain exactly as
    # they did before the hand-off was connected.
    assert sweep_module._recognition_generate_fn(None) is None


# ---------------------------------------------------------------------------
# Progressions through the sweep: proposed, never standing
# ---------------------------------------------------------------------------


def test_sweep_handoff_progression_proposed_never_standing(
    store, tmp_path, monkeypatch
):
    thread = _progression_thread(store)
    fake = FakeGen(_valid_progression_responder)
    monkeypatch.setattr(
        sweep_module, "_resolve_generate_fn", lambda fn: fake
    )
    result = _sweep(store, tmp_path, consent=True)
    assert result.error is None
    assert result.recognition is not None
    assert result.recognition["generation_calls"] == 1
    assert fake.calls == 1

    readings = _progression_readings(store, thread.id)
    assert len(readings) == 1
    # A proposal in the review lifecycle — proposed, never
    # auto-established, and queued for a visitor verdict.
    assert readings[0].status == "proposed"
    items = pending_review_items(store, USER)
    assert any(
        item.item_kind == "reading"
        and item.item_id == f"reading:{readings[0].id}"
        for item in items
    )
    assert all(
        reading.status != "accepted"
        for reading in store.readings_for(USER, thread.id)
    )

    # Opportunism: a second sweep over the unchanged window spends
    # nothing more — G4's signature dedupe abstains before
    # generation. The interval alone obliges no spend.
    result2 = _sweep(store, tmp_path, consent=True)
    assert result2.recognition is not None
    assert result2.recognition["generation_calls"] == 0
    assert fake.calls == 1
    assert len(_progression_readings(store, thread.id)) == 1


def test_sweep_handoff_no_generation_without_consent(
    store, tmp_path, monkeypatch
):
    thread = _progression_thread(store)
    fake = FakeGen(_valid_progression_responder)
    monkeypatch.setattr(
        sweep_module, "_resolve_generate_fn", lambda fn: fake
    )
    result = _sweep(store, tmp_path, consent=False)
    assert result.recognition is None
    assert fake.calls == 0
    assert _progression_readings(store, thread.id) == []


def test_sweep_handoff_no_eligible_material_spends_nothing(
    store, tmp_path, monkeypatch
):
    thread = _thread(store, "Sparse")
    _add(
        store, thread.id, "event", "evt-only",
        note="one mention, nothing more",
        at="2026-03-03T10:00:00+00:00", entity="task:presenting",
    )
    fake = FakeGen(_valid_progression_responder)
    monkeypatch.setattr(
        sweep_module, "_resolve_generate_fn", lambda fn: fake
    )
    result = _sweep(store, tmp_path, consent=True)
    assert result.error is None
    assert result.recognition is not None
    assert result.recognition["generation_calls"] == 0
    assert fake.calls == 0
    assert _progression_readings(store, thread.id) == []


def test_card_sections_stay_off_through_handoff(
    store, tmp_path, monkeypatch
):
    """The resolved backend reaching the pass does not enable
    Outlet D: its own switch is the control and it stays off."""
    monkeypatch.delenv("ZENAF_RECOGNITION_CARD_SECTIONS_GEN", raising=False)
    assert card_sections_generation_enabled() is False
    thread = _progression_thread(store)
    fake = FakeGen(_valid_progression_responder)
    monkeypatch.setattr(
        sweep_module, "_resolve_generate_fn", lambda fn: fake
    )
    result = _sweep(store, tmp_path, consent=True)
    assert result.error is None
    # The progression generated (the hand-off is live); no card
    # reading exists and no second call was spent on one.
    assert fake.calls == 1
    kinds = {
        (reading.reading or {}).get("kind")
        for reading in store.readings_for(USER, thread.id)
    }
    assert "card_sections" not in kinds


# ---------------------------------------------------------------------------
# Correspondence ⇄ discovery reconciliation
# ---------------------------------------------------------------------------


def test_correspondence_consumes_discovery_assessment(store, monkeypatch):
    """One assessment, two consumers: the detection correspondence
    reports IS discovery's candidate — same pair, same shared
    refs, same rarity score, same pairs-examined count. The
    comparison baseline is the assessment read over the
    established thread set, the universe §1 prescribed for this
    outlet (in this fixture both threads are established, so the
    widened default reading agrees as well)."""
    monkeypatch.delenv("ZENAF_RECOGNITION_CORRESPONDENCE_GEN", raising=False)
    a, b = _pair(store)
    assessment = discover(store, USER, threads=_live_threads(store, USER))
    assert len(assessment.candidates) == 1
    candidate = assessment.candidates[0]
    assert len(discover(store, USER).candidates) == 1

    fake = FakeGen(lambda prompt: _CORRESPONDENCE_JSON)
    result = assess_pairs(store, USER, generate_fn=fake)
    assert result.pairs_examined == assessment.pairs_examined
    assert len(result.detections) == 1
    detection = result.detections[0]
    assert {detection.thread_a_id, detection.thread_b_id} == {
        candidate.thread_a_id,
        candidate.thread_b_id,
    }
    assert detection.shared_entity_refs == candidate.shared_entity_refs
    assert detection.score == candidate.score
    assert sorted(detection.opposed_kinds) == ["contradicted", "extended"]
    # Switch off: detection only — nothing generated, nothing proposed.
    assert result.candidates == []
    assert fake.calls == 0


def test_correspondence_pairing_width_stays_established(store, monkeypatch):
    """§1 widened discovery's own pairing to provisional material
    and expressly preserved the established width for
    correspondence. The reconciliation honours both: a nascent
    pair surfaces in discovery's own assessment and never as a
    correspondence detection."""
    monkeypatch.setenv("ZENAF_RECOGNITION_CORRESPONDENCE_GEN", "1")
    a = _thread(store, "Nascent atlas", status="nascent")
    _add(
        store, a.id, "event", "evt-na1",
        note="the atlas work is extending",
        at="2026-03-04T10:00:00+00:00", entity="project:atlas",
    )
    _change(
        store, a.id, "extended", "event", "evt-na2",
        at="2026-04-06T10:00:00+00:00", entity="project:atlas",
    )
    b = _thread(store, "Nascent doubts", status="nascent")
    _add(
        store, b.id, "event", "evt-nb1",
        note="the atlas timeline is doubted",
        at="2026-03-20T10:00:00+00:00", entity="project:atlas",
    )
    _change(
        store, b.id, "contradicted", "event", "evt-nb2",
        at="2026-04-22T10:00:00+00:00", entity="project:atlas",
    )
    # Discovery's own (widened) assessment sees the pair.
    assert len(discover(store, USER).candidates) == 1
    # Correspondence, reading the same assessment over the
    # established set, examines no pairs and detects nothing —
    # even with its generation switch on and a willing generator.
    fake = FakeGen(lambda prompt: _CORRESPONDENCE_JSON)
    result = assess_pairs(store, USER, generate_fn=fake)
    assert result.pairs_examined == 0
    assert result.detections == []
    assert result.candidates == []
    assert fake.calls == 0


def test_correspondence_never_reproposes_discovery_proposal(
    store, tmp_path, monkeypatch
):
    """A relationship already proposed by discovery is not
    re-proposed as a correspondence: discovery's coverage dedupe
    removes the pair from the shared assessment, so Outlet C
    never even detects it — with its switch ON and a willing
    generator, nothing is generated and nothing is proposed."""
    a, b = _pair(store)
    assessment = discover(store, USER)
    proposed = propose(store, USER, assessment.candidates)
    assert len(proposed) == 1

    monkeypatch.setenv("ZENAF_RECOGNITION_CORRESPONDENCE_GEN", "1")
    fake = FakeGen(lambda prompt: _CORRESPONDENCE_JSON)
    result = assess_pairs(store, USER, generate_fn=fake)
    assert result.detections == []
    assert result.candidates == []
    assert fake.calls == 0
    propose_all(store, USER, result)
    assert store.correspondences_for(USER) == []

    # Control: the same pair in a fresh store, no discovery
    # proposal standing — the correspondence IS proposed, so the
    # dedupe (not the fixture) is what blocked it above.
    control = NarrativeStore(db_path=tmp_path / "control.db")
    _pair(control)
    fake2 = FakeGen(lambda prompt: _CORRESPONDENCE_JSON)
    result2 = assess_pairs(control, USER, generate_fn=fake2)
    assert len(result2.detections) == 1
    propose_all(control, USER, result2)
    correspondences = control.correspondences_for(USER)
    assert len(correspondences) == 1
    assert correspondences[0].status == "proposed"
