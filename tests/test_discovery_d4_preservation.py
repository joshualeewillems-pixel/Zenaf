"""Shared Faculty of Discovery, PR-D4 (= remediation PR5) —
K9: invocation argument + refused-operation preservation under
the established content-lifecycle governance.

The discipline this completes (remediation account, cause 8):
invocation records stored the args HASH only — a deliberate S3
discipline — so the seat's attempt (above all a hypothetical's
effort deltas, and any refused patch) had no in-product home and
the intention → attempt → actual → interpretation → correction
chain could not be reconstructed. K9, founder-approved
2026-11-29 under the existing lifecycle governance, adds a
bounded structured ``args`` copy to every invocation record —
with ``visitor_words`` hash-only (references over duplication:
the words live in the conversation record and in a landed
correction's governed authorship evidence), an over-cap payload
hash-only with an honest ``args_truncated`` marker, and NO new
store, table, or retention class: the records ride the
conversations store exactly where S3 put them, which coverage/2
names as outside Scope S erasure — deleted with their
conversation, absent from takeout, never training material.

Pinned here:

  K9-1. an executed invocation's record carries the bounded
      structured args + the hash; a by-name invocation keeps the
      reference AS GIVEN in the preserved args (the attempt),
      with D1's reference/resolution fields unchanged beside it;
  K9-2. refused outcomes preserve their args — a validation
      refusal (the refused patch rides in the args, its reasons
      in the summary), a write-gate refusal, an ambiguous
      outcome, a not-found outcome, and a refused diagnosis
      patch from the follow-up trailer;
  K9-3. the bound: an oversized payload is NOT preserved (the
      record is hash-only, as before K9) and carries the
      truncation marker; the hash still covers the FULL original
      args; a huge ``visitor_words`` cannot blow the cap (it is
      redacted before the bound is measured);
  K9-4. no raw visitor text: a distinctive visitor string that
      reaches a record only as ``visitor_words`` appears NOWHERE
      in the preservation record — while its governed home (the
      landed version's authorship evidence) holds it verbatim;
  K9-5. governance: on a fixture installation the records are
      inside the takeout/exclusion rules exactly as conversation
      content (absent from the v2 bundle, whose VE section still
      carries the S4 material), untouched by the real Scope S
      erasure (coverage/2 names conversations not erased — the
      classification is neither widened nor narrowed), and
      REMOVED by the conversation lifecycle's own delete; the VE
      classification gains no unclassified table;
  K9-6. grouped invocations preserve per-member args under the
      same rules, including a group-bound refusal member.

Conventions mirror test_discovery_d1: ALICE = "u1" (owner); the
VE store is an in-memory connection (a temp file for K9-5); the
conversation store is a tmp file. No real provider calls.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from local_ai.conversation import capability_access as CA
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.vision_execution import models as M
from local_ai.vision_execution import service as ve_service
from local_ai.vision_execution import storage as S
from local_ai.vision_execution import temporal_diagnosis as TD

ALICE = "u1"


@pytest.fixture()
def ve_conn(monkeypatch: pytest.MonkeyPatch):
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    S.init_db(conn)
    monkeypatch.setattr(S, "get_connection", lambda: conn)
    yield conn
    conn.close()


@pytest.fixture()
def conv_store(tmp_path: Path):
    store = ConversationStore(db_path=tmp_path / "conv.db")
    yield store
    store.close()


@pytest.fixture()
def gate_open(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "1")


@pytest.fixture()
def gate_closed(monkeypatch: pytest.MonkeyPatch):
    # Explicit "0", not an unset env: since the 2026-12-02 gate
    # flip an unset env defaults OPEN, so a closed gate must be
    # requested explicitly.
    monkeypatch.setenv(CA.DIAGNOSIS_ACCUMULATION_ENV, "0")


def _world(*, with_diagnosis: bool = False) -> dict:
    """ALICE's person at 25 h/week; "Tier 2 — Validation trials"
    with tasks; "Tier 3 — The unlock"; "Tier 4 — Downstream
    builds" (the D1 fixture shape)."""
    person = ve_service.create_person(M.PersonCreate(name="Sam Reyes"), ALICE)
    S.upsert_capacity_profile(
        M.CapacityProfileUpsert(
            person_id=person["id"], weekly_capacity_hours=25
        ),
        ALICE,
    )
    tier2 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 2 — Validation trials",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    for i, hours in enumerate([4, 4, 3, 3, 3, 3, 5]):
        ve_service.create_task(
            M.TaskCreate(
                title=f"Validation task {i + 1}",
                project_id=tier2["id"],
                estimated_hours=hours,
                completion_criteria="recorded",
            ),
            ALICE,
        )
    tier3 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 3 — The unlock",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    tier4 = ve_service.create_project(
        M.ProjectCreate(
            title="Tier 4 — Downstream builds",
            status="Draft",
            owner_id=person["id"],
        ),
        ALICE,
    )
    world = {"person": person, "tier2": tier2, "tier3": tier3, "tier4": tier4}
    if with_diagnosis:
        world["proposal"] = TD.assemble_diagnosis(ALICE, tier2["id"])
    return world


class _Scripted:
    def __init__(self, handler):
        self.handler = handler
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.handler(prompt, len(self.prompts))


def _turn(conv_store, replies, text, conversation_id, context=None):
    """Drive one service turn whose generations come from
    ``replies`` (a list consumed in order; the last repeats)."""
    queue = list(replies)

    def handler(prompt: str, call: int) -> str:
        return queue.pop(0) if len(queue) > 1 else queue[0]

    gen = _Scripted(handler)
    svc = ConversationService(conv_store, generate_fn=gen)
    result = svc.turn(
        ALICE,
        "champion",
        text,
        conversation_id=conversation_id,
        context=context or {"sheet_type": "campaign_board"},
    )
    return result, gen


def _records(result) -> list[dict]:
    return (result.assistant_message.get("context") or {}).get(
        "capability_invocations"
    ) or []


# ---------------------------------------------------------------------------
# K9-1 — executed invocations: args + hash; by-name keeps D1 fields
# ---------------------------------------------------------------------------


def test_k9_1_executed_by_name_preserves_args_and_reference(ve_conn, conv_store):
    _world()
    args = {"project_id": "Tier 2", "deltas": {"capacity_hours_per_week": 20}}
    invoke = "Computing.\n" f"[[invoke: temporal.hypothetical {json.dumps(args)}]]"
    result, gen = _turn(
        conv_store, [invoke, "The answer."], "What if my week were 20h?",
        "k9-1",
    )
    assert len(gen.prompts) == 2
    records = _records(result)
    assert len(records) == 1
    record = records[0]
    assert record["status"] == "ok"
    # The attempt as given — the reference form, NOT rewritten to
    # the resolved id (the binding rides the D1 fields beside it).
    assert record["args"] == args
    assert record["args_hash"] == CA.args_hash(args)
    assert record["reference"] == "Tier 2"
    assert record["resolution"] == "containment"
    assert record["resolved_project_id"]
    assert "args_truncated" not in record
    assert "args_unparsed" not in record


def test_k9_1_executed_by_id_preserves_args_without_reference_fields(
    ve_conn, conv_store
):
    w = _world()
    args = {"project_id": w["tier2"]["id"]}
    invoke = f"[[invoke: temporal.standing {json.dumps(args)}]]"
    result, _ = _turn(conv_store, [invoke, "Standing."], "Where does it stand?",
                      "k9-1b")
    record = _records(result)[0]
    assert record["status"] == "ok"
    assert record["args"] == args
    assert record["args_hash"] == CA.args_hash(args)
    assert "reference" not in record
    assert "resolution" not in record


# ---------------------------------------------------------------------------
# K9-2 — refused outcomes preserve their args (and the patch + reasons)
# ---------------------------------------------------------------------------


def test_k9_2_validation_refusal_preserves_patch_and_reasons(
    ve_conn, conv_store, gate_open
):
    w = _world(with_diagnosis=True)
    words = "Move everything to Friday."
    args = {
        "project_id": w["tier2"]["id"],
        "patch": {"teleport": {}},
        "visitor_words": words,
    }
    invoke = f"[[invoke: temporal.correct {json.dumps(args)}]]"
    result, _ = _turn(conv_store, [invoke, "It was refused."], "Correct it.",
                      "k9-2a")
    record = _records(result)[0]
    assert record["status"] == "refused"
    assert "unknown patch operation" in record["result_summary"]
    # The refused operation is preserved: the patch rides in the
    # args; visitor_words is present only as its hash.
    assert record["args"]["patch"] == {"teleport": {}}
    assert record["args"]["project_id"] == w["tier2"]["id"]
    assert record["args"]["visitor_words"] == {
        "hash_only": True,
        "sha256": hashlib.sha256(words.encode("utf-8")).hexdigest(),
    }
    assert words not in json.dumps(record["args"])
    assert record["args_hash"] == CA.args_hash(args)


def test_k9_2_write_gate_refusal_preserves_args(ve_conn, conv_store, gate_closed):
    w = _world()
    args = {"project_id": w["tier2"]["id"]}
    invoke = f"[[invoke: temporal.diagnose {json.dumps(args)}]]"
    result, _ = _turn(conv_store, [invoke, "Closed."], "Diagnose it.", "k9-2b")
    record = _records(result)[0]
    assert record["status"] == "refused"
    assert "diagnosis writing is closed" in record["result_summary"]
    assert record["args"] == args


def test_k9_2_ambiguous_and_not_found_preserve_args(ve_conn, conv_store):
    _world()
    amb_args = {"project_id": "Tier"}
    invoke = f"[[invoke: temporal.standing {json.dumps(amb_args)}]]"
    result, _ = _turn(conv_store, [invoke, "Which one?"], "Tier?", "k9-2c")
    record = _records(result)[0]
    assert record["status"] == "ambiguous"
    assert record["args"] == amb_args
    assert record["resolution"] == "ambiguous"
    assert len(record["candidates"]) == 3

    nf_args = {"project_id": "Zebra Horizon"}
    invoke = f"[[invoke: temporal.standing {json.dumps(nf_args)}]]"
    result, _ = _turn(conv_store, [invoke, "Not on record."], "Zebra?", "k9-2d")
    record = _records(result)[0]
    assert record["status"] == "refused"
    assert record["resolution"] == "not_found"
    assert record["args"] == nf_args


def test_k9_2_refused_diagnosis_patch_preserves_patch_and_reasons(
    ve_conn, conv_store, gate_open
):
    w = _world()
    tier2_id = w["tier2"]["id"]
    invoke = f'[[invoke: temporal.diagnose {{"project_id": "{tier2_id}"}}]]'
    # The S7 battery's D2-arm shape: the seat reaches for an
    # "answers" op the patch grammar does not sanction.
    bad_patch = {"answers": ["q1"]}
    followup = (
        "My reading of the trials.\n"
        f"[[diagnosis-patch: {json.dumps(bad_patch)}]]"
    )
    # PR-D5 update (forced): a validation-refused patch now
    # earns ONE retry generation — the scripted third reply is
    # plain prose (no re-issued patch), so the refusal record
    # stands exactly as K9-2 pins it; only the generation count
    # moved (2 → 3).
    result, gen = _turn(
        conv_store,
        [invoke, followup, "My reading, offered as prose."],
        "Diagnose the trials.",
        "k9-2e",
    )
    assert len(gen.prompts) == 3
    records = _records(result)
    assert [r["status"] for r in records] == ["ok", "refused"]
    patch_record = records[1]
    assert patch_record["args"] == bad_patch
    assert "diagnosis patch refused" in patch_record["result_summary"]
    # The scaffold stands uncorrected — exactly one proposal.
    assert len(TD.list_diagnosis_proposals(ALICE, tier2_id)) == 1


# ---------------------------------------------------------------------------
# K9-3 — the bound: over-cap is hash-only + marker; hash covers all
# ---------------------------------------------------------------------------


def _unit_record(args, raw_args=""):
    return CA.invocation_record(
        capability="temporal.hypothetical",
        args=args,
        raw_args=raw_args,
        seat_id="champion",
        status="ok",
        basis=None,
        duration_ms=1,
        result_summary="summary",
    )


def test_k9_3_oversized_args_are_hash_only_with_truncation_marker():
    args = {"project_id": "p", "deltas": {"note": "x" * 5000}}
    record = _unit_record(args)
    assert "args" not in record
    assert record["args_truncated"] is True
    # The hash still covers the FULL original args.
    assert record["args_hash"] == CA.args_hash(args)


def test_k9_3_under_cap_args_preserved_whole():
    args = {"project_id": "p", "deltas": {"effort": {"t1": 3, "t2": 4.5}}}
    record = _unit_record(args)
    assert record["args"] == args
    assert "args_truncated" not in record


def test_k9_3_huge_visitor_words_cannot_blow_the_cap():
    words = "w" * 10000
    args = {
        "project_id": "p",
        "patch": {"goal": {"brief": "Validate in two sites."}},
        "visitor_words": words,
    }
    record = _unit_record(args)
    # Redaction happens before the bound is measured: the seat's
    # structured attempt is preserved; the words are hash-only.
    assert record["args"]["patch"] == {"goal": {"brief": "Validate in two sites."}}
    assert record["args"]["visitor_words"] == {
        "hash_only": True,
        "sha256": hashlib.sha256(words.encode("utf-8")).hexdigest(),
    }
    assert "args_truncated" not in record
    assert record["args_hash"] == CA.args_hash(args)


def test_k9_3_unparsed_args_are_marked_not_invented():
    record = _unit_record(None, raw_args="{not json")
    assert "args" not in record
    assert record["args_unparsed"] is True
    assert record["args_hash"] == CA.args_hash(None, "{not json")


# ---------------------------------------------------------------------------
# K9-4 — no raw visitor text in preservation records
# ---------------------------------------------------------------------------


def test_k9_4_visitor_words_never_reach_the_record(
    ve_conn, conv_store, gate_open
):
    w = _world(with_diagnosis=True)
    distinctive = "ZEBRA-QUINTILE-7749"
    words = f"No — {distinctive} — the trials brief is wrong."
    args = {
        "project_id": w["tier2"]["id"],
        "patch": {"goal": {"brief": "Validate in two sites."}},
        "visitor_words": words,
    }
    invoke = f"[[invoke: temporal.correct {json.dumps(args)}]]"
    result, _ = _turn(
        conv_store, [invoke, "Corrected."], words, "k9-4"
    )
    record = _records(result)[0]
    assert record["status"] == "ok"
    # NOWHERE in the preservation record — not in the args, not
    # in the summary, not anywhere in its JSON.
    assert distinctive not in json.dumps(record)
    assert record["args"]["visitor_words"]["hash_only"] is True
    # Its governed home holds it verbatim: the landed version's
    # authorship evidence (the VE proposal store, Scope S
    # covered) — references over duplication, not a second copy
    # in the conversation record's apparatus.
    latest = TD.latest_diagnosis_proposal(ALICE, w["tier2"]["id"])
    assert latest["diagnosis"]["authorship"]["evidence"] == words


# ---------------------------------------------------------------------------
# K9-5 — lifecycle governance: takeout, Scope S erasure, deletion
# ---------------------------------------------------------------------------

GOV_USER = "k9-owner"
DISTINCTIVE_ARG = "K9-PRESERVED-ARG-7749"
TS0 = "2026-11-01T00:00:00+00:00"


def _ins(conn, table: str, **cols) -> None:
    names = ", ".join(cols)
    marks = ", ".join("?" for _ in cols)
    conn.execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})",
        tuple(cols.values()),
    )


class _EmptyPresenceStore:
    """build_takeout's presence seam, emptied (the S4 pattern)."""

    def list_signals(self, status=None):
        return []

    def list_sessions(self):
        return []


def test_k9_5_preservation_inherits_conversation_lifecycle(
    tmp_path, monkeypatch
):
    from local_ai.fellowship.observations import ObservationStore
    from local_ai.identity import erasure as erasure_mod
    from local_ai.identity import service as identity_service
    from local_ai.identity.service import grant_scope
    from local_ai.identity.store import IdentityStore
    from local_ai.narrative.store import NarrativeStore
    from local_ai.presence_ingest.store import PresenceStore

    # A hermetic installation (mirrors the S4 governance Env).
    istore = IdentityStore(db_path=tmp_path / "identity.db")
    identity_service.issue_license(owner_id=GOV_USER, store=istore)
    grant_scope("delete:execute", store=istore)
    nstore = NarrativeStore(db_path=tmp_path / "narrative.db")
    ostore = ObservationStore(db_path=tmp_path / "observations.db")
    pdb = tmp_path / "signals.db"
    pstore = PresenceStore(db_path=pdb)
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    log = tmp_path / "activity.log"
    log.write_text("", encoding="utf-8")

    ve_path = tmp_path / "vision_execution.db"
    ve = S.open_sqlite_with_ve_pragmas(ve_path, check_same_thread=False)
    S.init_db(ve)
    _ins(ve, "users", id=GOV_USER, email="owner@example.test",
         password_hash="x", display_name=GOV_USER,
         created_at=TS0, updated_at=TS0)
    _ins(ve, "projects", id="prj-own", user_id=GOV_USER,
         title="Own project", created_at=TS0, updated_at=TS0)
    diagnosis = json.dumps({
        "narrative": "First reading.",
        "authorship": {"kind": "template_scaffold"},
    })
    basis = json.dumps({
        "fold_seq": 2, "kernel_version": "1.0.0",
        "assumption_set_id": "as-1",
    })
    _ins(ve, "diagnosis_proposals", id="diag-own-1", user_id=GOV_USER,
         project_id="prj-own", version=1, state="pending",
         diagnosis=diagnosis, basis=basis,
         created_at=TS0, updated_at=TS0)
    ve.commit()
    monkeypatch.setattr(S, "get_connection", lambda: ve)

    # The preservation record, riding its conversation exactly as
    # the service stores it.
    record = CA.invocation_record(
        capability="temporal.diagnose",
        args={
            "project_id": "prj-own",
            "title": "Own project",
            "goal_text": DISTINCTIVE_ARG,
        },
        seat_id="champion",
        status="ok",
        basis=None,
        duration_ms=3,
        result_summary="Diagnosis scaffold v1 created.",
    )
    assert record["args"]["goal_text"] == DISTINCTIVE_ARG
    convs = ConversationStore(db_path=tmp_path / "conversations.db")
    convs.ensure_conversation(GOV_USER, "k9-conv", kind="interface")
    convs.append_message(GOV_USER, "k9-conv", None, "visitor", "Diagnose it.")
    convs.append_message(
        GOV_USER, "k9-conv", "champion", "voice", "Scaffold created.",
        context={"capability_invocations": [record]},
    )
    stored = convs.history(GOV_USER, "k9-conv")
    stored_record = stored[-1]["context"]["capability_invocations"][0]
    assert stored_record["args"]["goal_text"] == DISTINCTIVE_ARG

    # Takeout: conversation content is not a takeout section —
    # the preserved args are excluded exactly as the records
    # beside them always were; the VE section still carries the
    # S4 material (extended, not rewritten).
    bundle = identity_service.build_takeout(
        store=istore,
        presence_store=_EmptyPresenceStore(),
        requesting_user_id=GOV_USER,
        owner_resolver=lambda: GOV_USER,
    )
    assert bundle["takeout_version"] == 3
    assert DISTINCTIVE_ARG not in json.dumps(bundle)
    assert "capability_invocations" not in json.dumps(bundle)
    assert [p["id"] for p in bundle["vision_execution"]["projects"]] == [
        "prj-own"
    ]
    assert [
        p["id"] for p in bundle["vision_execution"]["diagnosis_proposals"]
    ] == ["diag-own-1"]

    # The classification gained nothing: every VE table is still
    # classified — preservation neither widened the erasure nor
    # smuggled the records into a new retention class. (The
    # preserved coverage/5 statement still names conversations
    # as not erased, as it truthfully did for its generation;
    # DEC-2 has since brought conversations INTO Scope S under
    # coverage/6 — a founder ruling, not a preservation effect.)
    classification = S.erasure_table_classification(ve)
    assert "unclassified" not in classification.values()
    assert "conversations" in erasure_mod.COVERAGE_STATEMENT_V5
    assert "Not erased by this action" in erasure_mod.COVERAGE_STATEMENT_V5
    assert "your conversations" in erasure_mod.COVERAGE_STATEMENT_V6

    # The real Scope S erasure (the wired delete flow): the VE
    # record is erased to a zero recount under coverage/6. The
    # conversation store used here is a temp store the wired
    # service path is not given, so this call does not reach it;
    # the generation's own flow, with the conversation store
    # bound, erases conversations under DEC-2 (pinned in
    # tests/test_erasure_generation_1_6.py).
    receipt = identity_service.delete_all(
        "DELETE",
        store=istore,
        requesting_user_id=GOV_USER,
        narrative_store=nstore,
        observation_store=ostore,
        presence_store=pstore,
        presence_upload_root=uploads,
        presence_db_path=pdb,
        ve_db_path=ve_path,
        log_path=log,
        owner_resolver=lambda: GOV_USER,
    )
    assert receipt.summary["coverage"] == erasure_mod.COVERAGE_STATEMENT_V8
    assert all(
        v == "verified" for v in receipt.summary["stores"].values()
    )
    recount = S.ve_erasure_recount(ve, GOV_USER)
    assert all(v == 0 for v in recount.values()), recount
    still = convs.history(GOV_USER, "k9-conv")
    assert still[-1]["context"]["capability_invocations"][0]["args"][
        "goal_text"
    ] == DISTINCTIVE_ARG

    # The conversation lifecycle's own delete removes the
    # preserved material with its carrier — no orphaned copy.
    assert convs.delete_conversation(GOV_USER, "k9-conv") is True
    assert convs.history(GOV_USER, "k9-conv") == []
    assert convs.count_messages(GOV_USER, "k9-conv") == 0
    assert convs.get_conversation(GOV_USER, "k9-conv") is None
    convs.close()
    ve.close()


# ---------------------------------------------------------------------------
# K9-6 — grouped invocations preserve per-member args
# ---------------------------------------------------------------------------


def test_k9_6_grouped_members_preserve_their_own_args(ve_conn, conv_store):
    w = _world()
    standing_args = {"project_id": "Tier 2"}
    hypo_args = {
        "project_id": w["tier4"]["id"],
        "deltas": {"capacity_hours_per_week": 15},
    }
    portfolio_args: dict = {}
    over_args = {"project_id": w["tier3"]["id"]}
    first = (
        "Pulling the group.\n"
        f"[[invoke: temporal.standing {json.dumps(standing_args)}]]\n"
        f"[[invoke: temporal.hypothetical {json.dumps(hypo_args)}]]\n"
        f"[[invoke: temporal.portfolio {json.dumps(portfolio_args)}]]\n"
        f"[[invoke: temporal.standing {json.dumps(over_args)}]]"
    )
    result, gen = _turn(
        conv_store, [first, "All in my answer."], "Everything, please.",
        "k9-6",
    )
    assert len(gen.prompts) == 2
    records = _records(result)
    assert len(records) == 4
    by_args = {json.dumps(r["args"], sort_keys=True): r for r in records}
    # Each executed member preserved its own args.
    standing = by_args[json.dumps(standing_args, sort_keys=True)]
    assert standing["status"] == "ok"
    assert standing["group"]["size"] == 4
    hypo = by_args[json.dumps(hypo_args, sort_keys=True)]
    assert hypo["status"] == "ok"
    assert hypo["args"]["deltas"] == {"capacity_hours_per_week": 15}
    portfolio = by_args[json.dumps(portfolio_args, sort_keys=True)]
    assert portfolio["capability"] == "temporal.portfolio"
    assert portfolio["status"] == "ok"
    # The group-bound refusal member preserved its args too, with
    # the bound named — a bound refusal is never a silent drop.
    over = by_args[json.dumps(over_args, sort_keys=True)]
    assert over["status"] == "refused"
    assert CA.GROUP_COUNT_REASON in over["result_summary"]
    assert over["group"]["execution_order"] is None
