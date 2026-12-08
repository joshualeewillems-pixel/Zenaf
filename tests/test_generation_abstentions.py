"""Generation abstentions (founder ruling 2026-12-07).

An assessment that declines to generate is distinguishable from
an assessment that has never occurred: when a recognition outlet's
generation declines — or its completed output is substantively
rejected by the validation discipline — under unchanged
conditions, the next pass must not re-buy the same assessment.
Reconsideration re-opens when any of the assessment's four
identity dimensions materially changes (evidence, non-evidence
context, instruction version, backend capability); incidental
variation (ordering, timestamps, rebuilt row ids, note text)
must not. Budget exhaustion and deterministic exclusion are
never recorded, and no outcome of an assessment that never
successfully completed is ever recorded AS a decline: it is
not suppressed (the extension below records it as what it is).

Correction (founder, 2026-12-07, later the same day): the
identity is EFFECTIVE — the capability dimension carries the
dispatch's generation configuration (derived from the request
construction), and the instruction dimension is mechanically
composed from the version constant plus a digest of the
operative prompt assembly — and a record requires a NORMALLY
COMPLETED generation: the dispatch carries the provider's
finish reason to the classification seam, which evaluates
completion metadata before content, so empty content,
truncation, filtering, refusal, and unverified completion are
technical failures, never genuine abstentions.

Extension (founder, 2026-12-07, later still): technical
failures are RECORDED — under their own class in the same
record, with their own counters and retry state — because
per-pass caps bound expenditure in rate but not duration, and
an unrecorded persistent failure would be re-bought on every
sweep forever. A technical-failure record is never an
abstention, a rejection, or a completed assessment: it
suppresses nothing, and instead gates re-spend behind a
bounded retry discipline (increasing delay, floored at
provider retry guidance; suspension after a finite
configurable run; no automatic retry of deterministic
failures — filtering, refusal — under unchanged conditions).
Budget exhaustion and deterministic exclusion remain
unrecorded: no assessment was attempted. The pins below that
once asserted technical failures record NOTHING were rewritten
under this ruling; the abstention and validation-failure pins
are unchanged.

The records are system-authored operational state. They confer
no evidential weight, establish no negative judgment, affect no
standing, imply no visitor verdict, and feed no training path;
the suite pins their absence from every interpretive surface and
their presence only in takeout (their own family) and erasure.

All generation is a recorded fake; call counts are the cost
ledger. Fixtures follow the recognition suite's idiom.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest

from local_ai.agent_intake.llm_keys import GenerationText
from local_ai.narrative import NarrativeStore
from local_ai.narrative import recognition
from local_ai.narrative.context import WEAVER_BRANCH_ID, narrative_context_for
from local_ai.narrative.recognition import (
    CARD_SECTIONS_INSTRUCTION_VERSION,
    CORRESPONDENCE_INSTRUCTION_VERSION,
    PROGRESSION_INSTRUCTION_VERSION,
    assess_thread,
    progression_signature,
    propose_all,
    run_recognition_pass,
)
from local_ai.narrative.refs import SourceRef
from local_ai.narrative.review import pending_review_items

USER = "user-1"
OTHER = "user-2"

_ROW_ID_RE = re.compile(r"\[([a-z]+-[0-9a-f]{24})\]")

CARD_SWITCH = "ZENAF_RECOGNITION_CARD_SECTIONS_GEN"
CORR_SWITCH = "ZENAF_RECOGNITION_CORRESPONDENCE_GEN"


# ---------------------------------------------------------------------------
# Fakes and fixture helpers (the recognition suite's idiom)
# ---------------------------------------------------------------------------


class FakeGen:
    """A recorded generate_fn: logs every prompt, answers via a
    responder callable. Call counts are the suite's cost ledger.

    Returns carry completion metadata (a normally completed
    generation, ``finish_reason="stop"``) unless the fake is
    constructed with another finish reason or the responder
    returns a GenerationText of its own — the corrected
    classification (founder, 2026-12-07) records outcomes only
    for verified normal completions, so a bare-string fake
    would leave every completion unverified."""

    def __init__(self, responder, *, finish_reason="stop"):
        self.prompts: list[str] = []
        self._responder = responder
        self._finish_reason = finish_reason

    def __call__(self, prompt, **kwargs):
        self.prompts.append(prompt)
        out = self._responder(prompt)
        if isinstance(out, GenerationText):
            return out
        return GenerationText(out or "", finish_reason=self._finish_reason)

    @property
    def calls(self) -> int:
        return len(self.prompts)


class PlainGen:
    """A recorded generate_fn returning BARE strings — no
    completion metadata. Its completions are unverified, so its
    declines can never be recorded as genuine abstentions."""

    def __init__(self, responder):
        self.prompts: list[str] = []
        self._responder = responder

    def __call__(self, prompt, **kwargs):
        self.prompts.append(prompt)
        return self._responder(prompt)

    @property
    def calls(self) -> int:
        return len(self.prompts)


class RouterGen:
    """Routes prompts by outlet: correspondence prompts to one
    responder, everything else to the progression responder.
    Returns carry normal-completion metadata (see FakeGen)."""

    def __init__(
        self, progression_responder, correspondence_responder,
        *, finish_reason="stop",
    ):
        self.prompts: list[str] = []
        self._progression = progression_responder
        self._correspondence = correspondence_responder
        self._finish_reason = finish_reason

    def __call__(self, prompt, **kwargs):
        self.prompts.append(prompt)
        if "share an entity" in prompt:
            out = self._correspondence(prompt)
        else:
            out = self._progression(prompt)
        if isinstance(out, GenerationText):
            return out
        return GenerationText(out or "", finish_reason=self._finish_reason)

    @property
    def calls(self) -> int:
        return len(self.prompts)

    @property
    def correspondence_calls(self) -> int:
        return sum(1 for p in self.prompts if "share an entity" in p)

    @property
    def progression_calls(self) -> int:
        return self.calls - self.correspondence_calls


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


def _reversed_progression_responder(prompt):
    """Well-formed JSON the discipline rejects: steps cited in
    reverse chronological order."""
    row_ids = _prompt_row_ids(prompt)
    row_ids.reverse()
    return _progression_json(row_ids)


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


def _row(store, thread_id, row_id):
    for row in store.evidence_for(USER, thread_id):
        if row.id == row_id:
            return row
    raise AssertionError(f"row {row_id} not on thread {thread_id}")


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
    return _row(store, thread_id, row.id)


def _change(store, thread_id, kind, kind_ref, ref_id, *, at=None, entity=None):
    """Record a change whose cited evidence arrives WITH the change
    (invariant 2: the cited ref must be new to the thread)."""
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


def _progression_thread(store, tag):
    """A progression-eligible thread (case 1's shape, tag-scoped)."""
    thread = _thread(store, f"Presenting {tag}")
    _add(
        store, thread.id, "event", f"evt-dread-{tag}",
        note="I dread presenting; my hands shake before every talk",
        at="2026-03-03T10:00:00+00:00", entity=f"task:presenting-{tag}",
    )
    _change(
        store, thread.id, "milestone", "event", f"evt-volunteer-{tag}",
        at="2026-04-10T10:00:00+00:00", entity=f"task:presenting-{tag}",
    )
    _add(
        store, thread.id, "event", f"evt-presented-{tag}",
        note="presented the results to the team",
        at="2026-06-15T10:00:00+00:00", entity=f"task:presenting-{tag}",
    )
    _add(
        store, thread.id, "journal_entry", f"journal-sept-{tag}",
        note="presented again today; it was fine, mostly",
        at="2026-09-08T10:00:00+00:00", entity=f"task:presenting-{tag}",
    )
    return store.get_thread(USER, thread.id)


def _pair(store):
    """Two threads sharing an entity, movements in opposition
    (the recognition suite's pair fixture)."""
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

_THIN_CORRESPONDENCE_JSON = _CORRESPONDENCE_JSON.replace(
    "the two threads may simply record different weeks; "
    "the opposition is in the record's shape, not proof "
    "that anyone disagreed",
    "none",
)


def _structured_thread(store, title="Caring for Mum"):
    """Three points, three days, two subjects — card S1 + S2 pass,
    progression G2 abstains (no recorded movement)."""
    thread = _thread(store, title)
    _add(
        store, thread.id, "event", "evt-moved",
        note="I moved cities to be near her — left my old role to do it",
        at="2026-03-08T10:00:00+00:00", entity="person:mum",
    )
    _add(
        store, thread.id, "journal_entry", "journal-hospital",
        note="the hospital weeks: forms, rotas, sleeping in a chair",
        at="2026-05-08T10:00:00+00:00", entity="person:mum",
    )
    _add(
        store, thread.id, "event", "evt-deadline",
        note="the atlas deadline slipped again while I was away",
        at="2026-06-02T10:00:00+00:00", entity="project:atlas",
    )
    return store.get_thread(USER, thread.id)


@pytest.fixture()
def store(tmp_path):
    return NarrativeStore(db_path=tmp_path / "narrative.db")


@pytest.fixture()
def pass_env(monkeypatch):
    monkeypatch.setenv("ZENAF_RECOGNITION", "1")


@pytest.fixture()
def retry_env(monkeypatch):
    """Zero the retry discipline's delays: a retryable failure
    is eligible again immediately, so a test can pin that a
    technical failure did not SUPPRESS (the discipline's delays
    and suspension are pinned in
    test_generation_technical_failures.py)."""
    monkeypatch.setenv(
        "ZENAF_GENERATION_TECHNICAL_RETRY_BASE_DELAY_SECONDS", "0"
    )
    monkeypatch.setenv(
        "ZENAF_GENERATION_TECHNICAL_RETRY_MAX_DELAY_SECONDS", "0"
    )


def _records(store, user=USER):
    return store.generation_abstentions_for(user)


# ---------------------------------------------------------------------------
# Store API — the record itself
# ---------------------------------------------------------------------------


def test_store_record_and_standing_round_trip(store):
    record = store.record_generation_abstention(
        USER,
        outlet="progression",
        condition_key="progression:abc",
        evidence_signature="progression:t1:event:a",
        context_digest="ctx",
        instruction_version="recognition-progression-v1",
        capability="intake:meta:model-1",
        outcome="abstention",
    )
    standing = store.generation_abstention_standing(
        USER, outlet="progression", condition_key="progression:abc"
    )
    assert standing == record
    assert standing.abstentions == 1
    assert standing.validation_failures == 0
    assert standing.outcome == "abstention"
    assert standing.first_recorded_at == standing.last_recorded_at
    # A different key, outlet, or user has no standing record.
    assert (
        store.generation_abstention_standing(
            USER, outlet="progression", condition_key="progression:xyz"
        )
        is None
    )
    assert (
        store.generation_abstention_standing(
            USER, outlet="correspondence", condition_key="progression:abc"
        )
        is None
    )
    assert (
        store.generation_abstention_standing(
            OTHER, outlet="progression", condition_key="progression:abc"
        )
        is None
    )


def test_store_outcome_classes_counted_separately(store):
    """A genuine abstention and a validation failure under one key
    are one row with two counters — neither masquerades as the
    other, and the row's outcome names the most recent class."""
    store.record_generation_abstention(
        USER, outlet="progression", condition_key="k1", outcome="abstention"
    )
    record = store.record_generation_abstention(
        USER,
        outlet="progression",
        condition_key="k1",
        outcome="validation_failure",
    )
    assert record.abstentions == 1
    assert record.validation_failures == 1
    assert record.outcome == "validation_failure"
    record = store.record_generation_abstention(
        USER, outlet="progression", condition_key="k1", outcome="abstention"
    )
    assert record.abstentions == 2
    assert record.validation_failures == 1
    assert record.outcome == "abstention"
    assert len(_records(store)) == 1


def test_store_rejects_unknown_vocabulary(store):
    with pytest.raises(ValueError):
        store.record_generation_abstention(
            USER, outlet="fittings", condition_key="k", outcome="abstention"
        )
    with pytest.raises(ValueError):
        store.record_generation_abstention(
            USER,
            outlet="progression",
            condition_key="k",
            outcome="budget_exhausted",
        )
    with pytest.raises(ValueError):
        store.record_generation_abstention(
            USER, outlet="progression", condition_key="", outcome="abstention"
        )
    with pytest.raises(ValueError):
        store.generation_abstention_standing(
            USER, outlet="fittings", condition_key="k"
        )
    assert _records(store) == []


# ---------------------------------------------------------------------------
# Assessment identity — determinism and the four dimensions
# ---------------------------------------------------------------------------


def test_condition_key_deterministic_and_dimension_sensitive():
    base = dict(
        outlet="progression",
        evidence_signature="sig-1",
        context_digest="ctx-1",
        instruction_version="v1",
        capability="cap-1",
    )
    key = recognition._condition_key(**base)
    assert key == recognition._condition_key(**base)
    # Each dimension moving, alone, moves the key.
    for field_name, other in (
        ("evidence_signature", "sig-2"),
        ("context_digest", "ctx-2"),
        ("instruction_version", "v2"),
        ("capability", "cap-2"),
        ("outlet", "correspondence"),
    ):
        varied = dict(base, **{field_name: other})
        assert recognition._condition_key(**varied) != key, field_name


def test_context_digest_ignores_ordering_incidentals():
    """Canonicalization: the digest is built from sorted content
    keys, so dict construction order cannot move it."""
    a = recognition._context_digest(
        {"kinds": ["extended", "milestone"], "refs": ["event:a", "event:b"]}
    )
    b = recognition._context_digest(
        {"refs": ["event:a", "event:b"], "kinds": ["extended", "milestone"]}
    )
    assert a == b
    c = recognition._context_digest(
        {"kinds": ["extended"], "refs": ["event:a", "event:b"]}
    )
    assert c != a


def test_capability_label_names_provider_and_model():
    from local_ai.providers import meta as meta_provider

    label = recognition._generation_capability_label()
    # Provider and resolved model stay human-readable at the
    # label's head; the effective generation configuration rides
    # as the cfg: digest (founder correction 2026-12-07).
    assert label.startswith(
        f"intake:meta:{meta_provider.DEFAULT_MODEL}:cfg:"
    )
    assert meta_provider.DEFAULT_MODEL in label


def test_generation_outcome_classification_boundary():
    """The classification boundary, as corrected (founder
    ruling 2026-12-07): completion metadata is evaluated BEFORE
    content. An explicit NONE from a NORMALLY COMPLETED
    generation is a genuine abstention; mere absence of usable
    output is not — the predecessor pin asserted "" and None
    classified as abstentions identically to NONE, which is the
    defect this correction removes (an empty reply can be a
    truncation, a filter refusal, or an interrupted generation,
    none of which is an assessment declining). Unparseable or
    non-object output is malformed (never recorded); a parsed
    object the discipline refused is a validation failure —
    recorded, like an abstention, only under a verified normal
    completion."""
    outcome = recognition._generation_outcome
    stop = recognition.NORMAL_COMPLETION
    # Explicit decline, verified normal completion: abstention.
    assert outcome("NONE", None, finish_reason=stop) == "abstention"
    # Absence of output is never an abstention, under any
    # completion state.
    assert outcome("", None, finish_reason=stop) == "technical_failure"
    assert outcome(None, None, finish_reason=stop) == "technical_failure"
    assert outcome("", None) == "technical_failure"
    assert outcome(None, None) == "technical_failure"
    # An explicit decline under an UNVERIFIED completion proves
    # nothing about the assessment: not recorded.
    assert outcome("NONE", None) == "technical_failure"
    assert outcome("NONE", None, finish_reason=None) == "technical_failure"
    # Abnormal endings are technical whatever the content says.
    assert outcome("NONE", None, finish_reason="length") == (
        "technical_failure"
    )
    assert outcome("NONE", None, finish_reason="content_filter") == (
        "technical_failure"
    )
    assert outcome(
        '{"steps": []}', None, finish_reason="length"
    ) == "technical_failure"
    # Malformed: unparseable or non-object, on a completed call.
    assert outcome(
        "certainly, here is the analysis {", None, finish_reason=stop
    ) == "malformed"
    assert outcome(
        '["not", "an", "object"]', None, finish_reason=stop
    ) == "malformed"
    # A parsed object the discipline refused: a validation
    # failure only under a verified normal completion.
    assert outcome(
        '{"steps": []}', None, finish_reason=stop
    ) == "validation_failure"
    assert outcome('{"steps": []}', None) == "technical_failure"
    # A produced candidate is no outcome at all.
    assert outcome("anything", {"kind": "candidate"}) is None


# ---------------------------------------------------------------------------
# Progression outlet — recording, suppression, re-opening
# ---------------------------------------------------------------------------


def test_decline_recorded_and_second_pass_spends_nothing(store, pass_env):
    thread = _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1

    (record,) = _records(store)
    assert record.outlet == "progression"
    assert record.outcome == "abstention"
    assert record.abstentions == 1
    assert record.validation_failures == 0
    assert record.evidence_signature == progression_signature(
        thread.id, store.evidence_for(USER, thread.id)
    )
    # The stored instruction identity is the composed value:
    # the human-readable version (provenance) + the mechanical
    # assembly digest (identity).
    assert record.instruction_version == recognition._instruction_identity(
        "progression", PROGRESSION_INSTRUCTION_VERSION
    )
    assert record.instruction_version.startswith(
        PROGRESSION_INSTRUCTION_VERSION + "+asm:"
    )
    assert record.capability == recognition._generation_capability_label()
    assert record.context_digest
    assert record.condition_key.startswith("progression:")

    fake2 = FakeGen(lambda prompt: "NONE")
    result2 = run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0  # no repeated expenditure
    assert any(
        "abstention standing" in note for note in result2.notes
    )
    # The standing record is not duplicated or incremented by the
    # blocked pass: the assessment did not occur again.
    (record2,) = _records(store)
    assert record2.abstentions == 1


def test_validation_failure_recorded_as_its_own_class(store, pass_env):
    _progression_thread(store, "one")
    fake1 = FakeGen(_reversed_progression_responder)
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1

    (record,) = _records(store)
    assert record.outlet == "progression"
    assert record.outcome == "validation_failure"
    assert record.validation_failures == 1
    assert record.abstentions == 0

    fake2 = FakeGen(_valid_progression_responder)
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0  # expenditure protection applies alike


def test_malformed_output_records_technical_failure_and_never_suppresses(
    store, pass_env, retry_env
):
    """Rewritten under the technical-failure extension (founder
    ruling 2026-12-07): malformed output is recorded — under the
    technical-failure class, never as an abstention — and it does
    not suppress: with the retry delay at zero the next pass
    retries (and spends) again."""
    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "I cannot assess this {")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.technical_failures == 1
    assert record.abstentions == 0
    assert record.validation_failures == 0
    assert record.last_failure_shape == "malformed_output"

    # Not suppressed: the next pass assesses (and spends) again,
    # and the second failure extends the same record's run.
    fake2 = FakeGen(lambda prompt: '["not", "an", "object"]')
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1
    (record,) = _records(store)
    assert record.technical_failures == 2
    assert record.consecutive_technical_failures == 2
    assert record.outcome == "technical_failure"


def test_generation_raise_records_technical_failure(
    store, pass_env, retry_env
):
    """Rewritten under the technical-failure extension: a raised
    generation is a recorded technical failure (provider_error),
    never an abstention — and a later completed assessment under
    the same key ends the failure run on the same row."""
    _progression_thread(store, "one")

    def boom(prompt):
        raise RuntimeError("provider down")

    fake1 = FakeGen(boom)
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "provider_error"
    assert record.abstentions == 0

    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1  # eligibility delayed, never poisoned
    (record,) = _records(store)
    assert record.outcome == "abstention"
    assert record.abstentions == 1
    # The failure history stands; the run is over.
    assert record.technical_failures == 1
    assert record.consecutive_technical_failures == 0


def test_budget_exhaustion_records_nothing(store, pass_env):
    """The per-pass progression cap is 2: with three eligible
    threads declining, the third thread's budget NONE is not an
    assessment — no record — and it is assessed first once the
    recorded threads stop consuming the budget."""
    threads = [_progression_thread(store, tag) for tag in ("a", "b", "c")]
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 2  # the cap, exactly
    records = _records(store)
    assert len(records) == 2
    recorded_threads = {
        record.evidence_signature.split(":")[1] for record in records
    }
    assert len(recorded_threads) == 2
    unrecorded = [t for t in threads if t.id not in recorded_threads]
    assert len(unrecorded) == 1

    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    # The two recorded threads abstain at the check (no spend);
    # the never-assessed thread is assessed now.
    assert fake2.calls == 1
    assert len(_records(store)) == 3

    fake3 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake3)
    assert fake3.calls == 0


def test_new_evidence_reopens_progression(store, pass_env):
    thread = _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)

    _add(
        store, thread.id, "journal_entry", "journal-oct",
        note="presented the keynote; hands steady throughout",
        at="2026-10-08T10:00:00+00:00", entity="task:presenting-one",
    )
    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1  # reconsideration on the new evidence
    records = _records(store)
    assert len(records) == 2
    assert {r.evidence_signature for r in records} != {
        record.evidence_signature
    }


def test_instruction_version_change_reopens(store, pass_env, monkeypatch):
    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    (record,) = _records(store)
    assert record.instruction_version == recognition._instruction_identity(
        "progression", PROGRESSION_INSTRUCTION_VERSION
    )

    monkeypatch.setattr(
        recognition,
        "PROGRESSION_INSTRUCTION_VERSION",
        "recognition-progression-v2",
    )
    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1
    records = _records(store)
    assert len(records) == 2
    # Same evidence, same everything else: the instruction
    # dimension alone moved the key.
    assert {r.evidence_signature for r in records} == {
        record.evidence_signature
    }
    assert {r.instruction_version for r in records} == {
        recognition._instruction_identity(
            "progression", "recognition-progression-v1"
        ),
        recognition._instruction_identity(
            "progression", "recognition-progression-v2"
        ),
    }


def test_capability_change_reopens(store, pass_env, monkeypatch):
    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    (record,) = _records(store)

    monkeypatch.setattr(
        recognition,
        "_generation_capability_label",
        lambda: "intake:meta:future-model-9.9",
    )
    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1
    records = _records(store)
    assert len(records) == 2
    assert {r.evidence_signature for r in records} == {
        record.evidence_signature
    }
    assert {r.capability for r in records} == {
        record.capability,
        "intake:meta:future-model-9.9",
    }


def test_configuration_change_reopens(store, pass_env, monkeypatch):
    """A material change in the dispatch's effective generation
    configuration re-opens the assessment even with provider and
    resolved model unchanged: the capability dimension carries
    the configuration digest, so a different configuration is a
    different condition."""
    from local_ai.agent_intake import llm_keys

    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)

    monkeypatch.setattr(
        llm_keys,
        "resolve_dispatch_configuration",
        lambda provider_id=None: {"model": "m", "temperature": 0.05},
    )
    assert recognition._generation_capability_label() != record.capability
    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1  # reconsideration on configuration alone
    records = _records(store)
    assert len(records) == 2
    assert {r.evidence_signature for r in records} == {
        record.evidence_signature
    }
    assert len({r.capability for r in records}) == 2


# ---------------------------------------------------------------------------
# Instruction identity — mechanical, not conventional
# ---------------------------------------------------------------------------


def test_assembly_digest_is_stable_and_outlet_distinct():
    digests = {
        outlet: recognition._assembly_digest(outlet)
        for outlet in ("progression", "correspondence", "card_sections")
    }
    assert len(set(digests.values())) == 3
    recognition._assembly_digest.cache_clear()
    assert recognition._assembly_digest("progression") == digests[
        "progression"
    ]


def test_assembly_digest_moves_with_template_edit(monkeypatch):
    """No version bump: editing the template text alone moves
    the assembly digest, because the digest is computed from the
    rendered assembly, not from the constant."""
    before = recognition._assembly_digest("progression")
    monkeypatch.setattr(
        recognition,
        "_PROGRESSION_PROMPT",
        recognition._PROGRESSION_PROMPT + "\nOne further rule.",
    )
    recognition._assembly_digest.cache_clear()
    assert recognition._assembly_digest("progression") != before


def test_assembly_digest_moves_with_rendering_change(monkeypatch):
    """A rendering change — here the evidence renderer's format
    and truncation cap — moves the digest: the canonical sample
    note is longer than both caps, so the rendered sample the
    digest is computed over differs."""

    def variant_render(rows):
        lines = []
        for i, row in enumerate(rows, 1):
            text = (row.note or "").strip() or "(record with no words)"
            lines.append(f"{i}. [{row.id}] {text[:60]}")
        return "\n".join(lines)

    before = recognition._assembly_digest("progression")
    monkeypatch.setattr(recognition, "_render_evidence", variant_render)
    recognition._assembly_digest.cache_clear()
    assert recognition._assembly_digest("progression") != before


def test_rendering_change_reopens_without_version_bump(
    store, pass_env, monkeypatch
):
    """End to end: a decline stands; the evidence rendering
    changes (format + truncation) with the version constant
    untouched; the next pass re-assesses, because the
    instruction identity moved mechanically."""

    def variant_render(rows):
        lines = []
        for i, row in enumerate(rows, 1):
            text = (row.note or "").strip() or "(record with no words)"
            about = f" about {row.entity_ref}" if row.entity_ref else ""
            lines.append(
                f"{i}. [{row.id}] ({row.ref_kind}:{row.ref_id})"
                f"{about} {text[:60]}"
            )
        return "\n".join(lines)

    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.instruction_version.startswith(
        PROGRESSION_INSTRUCTION_VERSION + "+asm:"
    )

    monkeypatch.setattr(recognition, "_render_evidence", variant_render)
    recognition._assembly_digest.cache_clear()
    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1  # re-opened by the rendering change
    records = _records(store)
    assert len(records) == 2
    assert len({r.condition_key for r in records}) == 2
    assert len({r.instruction_version for r in records}) == 2
    # Same version constant throughout: only the mechanical
    # digest half of the identity moved.
    assert all(
        r.instruction_version.startswith(
            PROGRESSION_INSTRUCTION_VERSION + "+asm:"
        )
        for r in records
    )


# ---------------------------------------------------------------------------
# Outcome classification — completion metadata before content
# ---------------------------------------------------------------------------


def test_empty_completion_is_technical_and_never_suppresses(
    store, pass_env, retry_env
):
    """Empty content from a normally completed call is absence
    of usable output, not a decline: it is recorded as a
    technical failure (extension, founder ruling 2026-12-07) —
    never as an abstention — and the window is NOT
    expenditure-protected the way a decline is: once the retry
    delay (zeroed here) elapses, the next pass assesses again."""
    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "")
    result1 = run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "empty_response"
    assert record.abstentions == 0
    assert any(
        "no completed assessment" in note for note in result1.notes
    )
    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1  # eligibility delayed, never poisoned
    (record,) = _records(store)
    assert record.outcome == "abstention"


def test_truncation_to_empty_is_technical(store, pass_env):
    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "", finish_reason="length")
    result1 = run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "truncation"
    assert record.abstentions == 0
    assert any(
        "ended abnormally (length)" in note for note in result1.notes
    )


def test_truncated_valid_output_is_technical_not_a_candidate(
    store, pass_env
):
    """Metadata before content, including syntactically valid
    partial output: a length-ended generation whose text happens
    to be a complete valid candidate is STILL a technical
    failure — no candidate is proposed, and the attempt is
    recorded under the technical-failure class (extension,
    founder ruling 2026-12-07), because the generation did not
    run to its end."""
    thread = _progression_thread(store, "one")
    fake1 = FakeGen(_valid_progression_responder, finish_reason="length")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    assert store.readings_for(USER, thread.id) == []
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "truncation"


def test_filter_refusal_is_technical(store, pass_env, retry_env):
    """Filtering is deterministic for identical inputs: recorded
    as a technical failure of the non-retryable shape — even
    with the retry delay at zero, no automatic retry occurs
    under the unchanged key (reconsideration needs a new key)."""
    _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "", finish_reason="content_filter")
    result1 = run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "filtering"
    assert record.abstentions == 0
    assert any(
        "ended abnormally (content_filter)" in note
        for note in result1.notes
    )
    fake2 = FakeGen(lambda prompt: "", finish_reason="content_filter")
    result2 = run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0  # non-retryable under this key
    assert any("suspended" in note for note in result2.notes)


def test_unverified_completion_decline_is_technical_not_abstention(
    store, pass_env, retry_env
):
    """A bare-string backend (no completion metadata) declining
    proves nothing about the assessment: the decline is NOT
    recorded as an abstention — it is a technical failure of the
    unverified shape — and the window is not
    expenditure-protected as a decline is: once the retry delay
    (zeroed here) elapses, it is assessed again."""
    _progression_thread(store, "one")
    plain1 = PlainGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=plain1)
    assert plain1.calls == 1
    (record,) = _records(store)
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "unverified_completion"
    assert record.abstentions == 0
    plain2 = PlainGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=plain2)
    assert plain2.calls == 1  # not expenditure-protected as a decline


def test_correspondence_abnormal_completion_records_technical_failure(
    store, pass_env, monkeypatch
):
    """Rewritten under the technical-failure extension (founder
    ruling 2026-12-07): a truncated correspondence generation is
    recorded under the technical-failure class for its own
    outlet — never as an abstention."""
    monkeypatch.setenv(CORR_SWITCH, "1")
    _pair(store)
    fake1 = RouterGen(
        _valid_progression_responder,
        lambda prompt: GenerationText("", finish_reason="length"),
    )
    result1 = run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.correspondence_calls == 1
    (record,) = [
        r for r in _records(store) if r.outlet == "correspondence"
    ]
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "truncation"
    assert record.abstentions == 0
    assert any(
        "ended abnormally (length)" in note for note in result1.notes
    )


def test_card_sections_empty_completion_records_technical_failure(
    store, pass_env, monkeypatch, retry_env
):
    """Rewritten under the technical-failure extension: an empty
    card-sections completion is a recorded technical failure,
    not a decline — and it suppresses nothing: once the retry
    delay (zeroed here) elapses, the outlet assesses again."""
    monkeypatch.setenv(CARD_SWITCH, "1")
    _structured_thread(store)
    fake1 = FakeGen(lambda prompt: "")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outlet == "card_sections"
    assert record.outcome == "technical_failure"
    assert record.last_failure_shape == "empty_response"
    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1  # the empty completion suppressed nothing
    (record,) = _records(store)
    assert record.outcome == "abstention"


def test_context_change_reopens_without_new_evidence(store, pass_env):
    """The G3 dimension alone: confirming an already-recorded
    contradicted change flags its evidence for the prompt — the
    evidence set is byte-identical, so only the context digest
    can move the key."""
    thread = _progression_thread(store, "ctx")
    change = _change(
        store, thread.id, "contradicted", "event", "evt-contra-ctx",
        at="2026-10-10T10:00:00+00:00", entity="task:presenting-ctx",
    )
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)

    store.set_change_status(USER, change.id, "confirmed")

    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 1  # re-opened by the context dimension
    records = _records(store)
    assert len(records) == 2
    assert {r.evidence_signature for r in records} == {
        record.evidence_signature
    }
    assert len({r.context_digest for r in records}) == 2
    assert len({r.condition_key for r in records}) == 2


def test_incidental_changes_do_not_reopen(store, pass_env):
    """Timestamps, note text, and rebuilt row ids are not
    assessment conditions: after all three change, the standing
    record still blocks — and the block is the record's (the note
    says so), not a gate's."""
    thread = _progression_thread(store, "one")
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1

    rows = store.evidence_for(USER, thread.id)
    dread = [r for r in rows if r.ref_id == "evt-dread-one"][0]
    presented = [r for r in rows if r.ref_id == "evt-presented-one"][0]
    # (a) an incidental timestamp move (same day, same spread);
    _set_time(store, dread.id, "2026-03-03T18:30:00+00:00")
    # (b) note text edited (the prompt would render it; no key
    # dimension carries note text — G4's grammar never did);
    conn = sqlite3.connect(str(store.db_path))
    conn.execute(
        "UPDATE thread_evidence SET note = ? WHERE id = ?",
        ("presented the results to the whole department", presented.id),
    )
    # (c) the dread row deleted and rebuilt under a new row id
    # with the same content key (it is cited by no change).
    conn.execute("DELETE FROM thread_evidence WHERE id = ?", (dread.id,))
    conn.commit()
    conn.close()
    _add(
        store, thread.id, "event", "evt-dread-one",
        note="I dread presenting; my hands shake before every talk",
        at="2026-03-03T18:30:00+00:00", entity="task:presenting-one",
    )

    fake2 = FakeGen(lambda prompt: "NONE")
    result2 = run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0
    assert any("abstention standing" in note for note in result2.notes)
    assert len(_records(store)) == 1


def test_successful_generation_writes_no_record(store, pass_env):
    """Successful-generation dedupe (G4) is untouched, and success
    is not an abstention: no record is written."""
    _progression_thread(store, "one")
    fake1 = FakeGen(_valid_progression_responder)
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    assert _records(store) == []

    fake2 = FakeGen(_valid_progression_responder)
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0  # G4, exactly as before this change
    assert _records(store) == []


# ---------------------------------------------------------------------------
# Correspondence outlet
# ---------------------------------------------------------------------------


def test_correspondence_decline_recorded_and_not_respent(
    store, pass_env, monkeypatch
):
    monkeypatch.setenv(CORR_SWITCH, "1")
    _pair(store)
    fake1 = RouterGen(_valid_progression_responder, lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.correspondence_calls == 1

    (record,) = [
        r for r in _records(store) if r.outlet == "correspondence"
    ]
    assert record.outcome == "abstention"
    assert record.instruction_version == recognition._instruction_identity(
        "correspondence", CORRESPONDENCE_INSTRUCTION_VERSION
    )
    # The pair signature keys on consumed evidence, never on
    # generated text (a decline produces none).
    assert record.evidence_signature.startswith("correspondence:")

    fake2 = RouterGen(_valid_progression_responder, lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.correspondence_calls == 0
    assert fake2.calls == 0  # progression is G4-deduped as before


def test_correspondence_validation_failure_is_the_c2_class(
    store, pass_env, monkeypatch
):
    """Thin limitations: a completed generation substantively
    rejected by C2 — recorded as a validation failure, never as
    an abstention."""
    monkeypatch.setenv(CORR_SWITCH, "1")
    _pair(store)
    fake1 = RouterGen(
        _valid_progression_responder, lambda prompt: _THIN_CORRESPONDENCE_JSON
    )
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.correspondence_calls == 1

    (record,) = [
        r for r in _records(store) if r.outlet == "correspondence"
    ]
    assert record.outcome == "validation_failure"
    assert record.validation_failures == 1
    assert record.abstentions == 0

    fake2 = RouterGen(
        _valid_progression_responder, lambda prompt: _CORRESPONDENCE_JSON
    )
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.correspondence_calls == 0


def test_correspondence_new_evidence_on_either_thread_reopens(
    store, pass_env, monkeypatch
):
    monkeypatch.setenv(CORR_SWITCH, "1")
    _a, b = _pair(store)
    fake1 = RouterGen(_valid_progression_responder, lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.correspondence_calls == 1

    # A plain new row on the SPARSE thread: it cites nothing the
    # pair shares, but the pair signature digests both threads'
    # full evidence sets, so the assessment re-opens.
    _add(
        store, b.id, "journal_entry", "journal-b3",
        note="the atlas timeline slipped again this week",
        at="2026-05-20T10:00:00+00:00",
    )
    fake2 = RouterGen(_valid_progression_responder, lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.correspondence_calls == 1
    corr_records = [
        r for r in _records(store) if r.outlet == "correspondence"
    ]
    assert len(corr_records) == 2
    assert len({r.condition_key for r in corr_records}) == 2


# ---------------------------------------------------------------------------
# Card sections outlet
# ---------------------------------------------------------------------------


def test_card_sections_decline_recorded_and_not_respent(
    store, pass_env, monkeypatch
):
    monkeypatch.setenv(CARD_SWITCH, "1")
    thread = _structured_thread(store)
    fake1 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1  # the card call; progression abstains at G2

    (record,) = _records(store)
    assert record.outlet == "card_sections"
    assert record.outcome == "abstention"
    assert record.instruction_version == recognition._instruction_identity(
        "card_sections", CARD_SECTIONS_INSTRUCTION_VERSION
    )

    fake2 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake2)
    assert fake2.calls == 0

    # New evidence changes the sections signature and re-opens.
    _add(
        store, thread.id, "journal_entry", "journal-later",
        note="she is home now; the visits are daily again",
        at="2026-08-01T10:00:00+00:00", entity="person:mum",
    )
    fake3 = FakeGen(lambda prompt: "NONE")
    run_recognition_pass(store, USER, generate_fn=fake3)
    assert fake3.calls == 1
    assert len(_records(store)) == 2


def test_card_sections_validation_failure_recorded(store, pass_env, monkeypatch):
    monkeypatch.setenv(CARD_SWITCH, "1")
    _structured_thread(store)
    # A well-formed envelope whose distinctions are unaddressed:
    # the discipline discards it — a validation failure.
    empty_distinctions = json.dumps(
        {
            "structure": {
                "roles": [
                    {"text": "the one who moved", "evidence_refs": []}
                ]
            },
            "distinctions": [],
            "tags": ["care"],
        }
    )

    def responder(prompt):
        row_ids = _prompt_row_ids(prompt)
        return empty_distinctions.replace(
            '"evidence_refs": []', f'"evidence_refs": ["{row_ids[0]}"]'
        )

    fake1 = FakeGen(responder)
    run_recognition_pass(store, USER, generate_fn=fake1)
    assert fake1.calls == 1
    (record,) = _records(store)
    assert record.outlet == "card_sections"
    assert record.outcome == "validation_failure"
    assert record.abstentions == 0


# ---------------------------------------------------------------------------
# Semantic isolation — no interpretive surface reads the records
# ---------------------------------------------------------------------------


def _perm_conn(*, derivation=True, coordination=True):
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE user_permissions_settings ("
        "user_id TEXT, permissions_json TEXT, updated_at TEXT)"
    )
    conn.execute(
        "INSERT INTO user_permissions_settings VALUES (?, ?, ?)",
        (
            USER,
            json.dumps(
                {
                    "steward_derivation": derivation,
                    "steward_coordination": coordination,
                }
            ),
            "2026-11-19T00:00:00+00:00",
        ),
    )
    conn.commit()
    return conn


def _context_block(store):
    prepared = narrative_context_for(
        store,
        USER,
        WEAVER_BRANCH_ID,
        attended_text="presenting",
        connection=_perm_conn(),
        aspiration_reader=lambda uid: None,
        aspiration_permission_check=lambda uid: False,
    )
    return prepared.block


def test_records_invisible_to_interpretive_surfaces(store, pass_env):
    thread = _progression_thread(store, "one")
    _progression_thread(store, "two")
    # A standing proposal surface to watch: one proposed reading.
    result = assess_thread(
        store, USER, thread.id, generate_fn=FakeGen(_valid_progression_responder)
    )
    propose_all(store, USER, result)
    review_before = [
        item.item_id for item in pending_review_items(store, USER)
    ]
    assert review_before  # the proposal IS in the review queue
    block_before = _context_block(store)

    # Records land: a declining pass (the second thread declines;
    # the first is G4-deduped by its standing proposal).
    run_recognition_pass(
        store, USER, generate_fn=FakeGen(lambda prompt: "NONE")
    )
    assert _records(store)  # records exist

    # Nothing interpretive moved: the review queue is identical,
    # the prepared context block is identical, dismissal memory
    # (the visitor's acts) gained nothing, and no reading changed.
    assert [
        item.item_id for item in pending_review_items(store, USER)
    ] == review_before
    assert _context_block(store) == block_before
    assert store.dismissals_for(USER) == []
    readings = store.readings_for(USER, thread.id)
    assert len(readings) == 1 and readings[0].status == "proposed"
    thread_now = store.get_thread(USER, thread.id)
    assert thread_now.standing_reading_id is None


def test_abstention_api_has_no_other_consumers():
    """Structural isolation: outside the narrative store (the
    record), models (the vocabulary), recognition (the original
    reader/writer), and synopsis (the fourth outlet, an
    authorized consumer of the same discipline under the
    technical-failure extension, founder ruling 2026-12-07), no
    module in local_ai/ or api/ names the abstention machinery —
    so no evidence, proposal, standing, review, read-model,
    dismissal, or training path can consume the records as
    judgments."""
    root = Path(__file__).resolve().parents[1]
    allowed = {
        "local_ai/narrative/recognition.py",
        "local_ai/narrative/store.py",
        "local_ai/narrative/models.py",
        "local_ai/narrative/synopsis.py",
    }
    needles = (
        "generation_abstention",
        "GenerationAbstention",
        "GENERATION_ABSTENTION",
    )
    offenders = []
    for base in ("local_ai", "api"):
        for path in (root / base).rglob("*.py"):
            rel = path.relative_to(root).as_posix()
            if rel in allowed:
                continue
            text = path.read_text(encoding="utf-8")
            if any(needle in text for needle in needles):
                offenders.append(rel)
    assert offenders == []


# ---------------------------------------------------------------------------
# Lifecycle — erasure, closure's erasure phase, takeout
# ---------------------------------------------------------------------------


def test_erasure_removes_abstentions_with_the_narrative_material(store):
    store.record_generation_abstention(
        USER, outlet="progression", condition_key="k1", outcome="abstention"
    )
    store.record_generation_abstention(
        USER,
        outlet="correspondence",
        condition_key="k2",
        outcome="validation_failure",
    )
    store.record_generation_abstention(
        OTHER, outlet="progression", condition_key="k1", outcome="abstention"
    )
    assert store.erasure_recount(USER)["steward_generation_abstentions"] == 2

    store.erase_user_material(USER)
    assert _records(store) == []
    assert store.erasure_recount(USER)["steward_generation_abstentions"] == 0
    # Another user's records are untouched.
    assert len(_records(store, OTHER)) == 1


def test_takeout_exports_abstentions_under_their_own_family(store):
    store.record_generation_abstention(
        USER,
        outlet="card_sections",
        condition_key="gab-key",
        evidence_signature="card_sections:t1:event:a",
        context_digest="ctx",
        instruction_version=CARD_SECTIONS_INSTRUCTION_VERSION,
        capability="intake:meta:model-1",
        outcome="validation_failure",
    )
    export = store.export_user_material(USER)
    (row,) = export["steward_generation_abstentions"]
    # Represented as what they are: system-authored operational
    # history — outlet, outcome class, counts, condition identity.
    assert row["outlet"] == "card_sections"
    assert row["outcome"] == "validation_failure"
    assert row["validation_failures"] == 1
    assert row["condition_key"] == "gab-key"
    # Never folded into the visitor's dismissal memory.
    assert export["steward_dismissals"] == []
