"""Native character development (N1) — the authorial intake surface.

Route-level coverage for api/routes/development_routes.py, plus the
end-to-end loop proof the A7 preparation exists to establish:

  correction authored (API, authenticated author)
    → persisted with provenance (act + verdict records)
    → a subsequent Talk encounter's assembled prompt FOR THAT SEAT
      carries the development
    → another seat's prompt does not, and another account's does not.

Also pinned, per the consultation's pre-activation verifications:

- authorship is never inferred from an ordinary turn: a Talk turn
  whose text is shaped exactly like a correction writes NO
  developmental act and NO material;
- the surface is dark while ZENAF_NATIVE_DEVELOPMENT is off: every
  endpoint answers 404 and the developmental store is never opened;
- a non-author cannot record, confirm, or even read standing —
  fail-closed, and act existence is not leaked across authors;
- derived acts wait pending and apply only on the author's confirm.

The LLM is faked everywhere; no real provider calls. Talk turns run
the real ConversationService against the same tmp developmental DB
the API wrote to (ZENAF_DEV_DB_PATH), exactly as production wires it.
"""

from __future__ import annotations

import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import api.routes.development_routes as dev_routes
from api.routes.auth_routes import get_current_user
from local_ai.conversation.service import ConversationService
from local_ai.conversation.store import ConversationStore
from local_ai.development.service import DevelopmentService
from local_ai.development.store import DevelopmentStore

ALICE = {"id": "author-alice", "email": "alice@x", "display_name": "Alice"}
BOB = {"id": "visitor-bob", "email": "bob@x", "display_name": "Bob"}
CHAR = "mentor"
OTHER_SEAT = "guardian"

CORRECTION_BODY = "Open with the work itself, never with a summary of it."


@pytest.fixture()
def api(tmp_path, monkeypatch):
    """The development router over a tmp store; ALICE authors mentor."""
    monkeypatch.setenv("ZENAF_NATIVE_DEVELOPMENT", "1")
    store = DevelopmentStore(db_path=tmp_path / "dev.db")
    store.register_authorship(CHAR, ALICE["id"])
    svc = DevelopmentService(store)
    monkeypatch.setattr(dev_routes, "_service", lambda: svc)
    app = FastAPI()
    app.include_router(dev_routes.router)
    app.dependency_overrides[get_current_user] = lambda: ALICE
    c = TestClient(app)
    yield c, store, app, tmp_path
    store.close()


def _correct(c, **overrides):
    body = {
        "character_id": CHAR,
        "verbatim": f"Correction: {CORRECTION_BODY}",
        "ops": [{"op": "add", "body": CORRECTION_BODY}],
    }
    body.update(overrides)
    return c.post("/development/corrections", json=body)


def _act_count(db_path) -> int:
    conn = sqlite3.connect(str(db_path))
    try:
        return conn.execute("SELECT COUNT(*) FROM authorial_acts").fetchone()[0]
    finally:
        conn.close()


# -- the intake itself ------------------------------------------------------


def test_explicit_correction_is_recorded_with_provenance(api):
    c, store, _app, _tmp = api
    r = _correct(c)
    assert r.status_code == 200, r.text
    out = r.json()
    act, verdict = out["act"], out["verdict"]
    # The act's provenance: who, over what, under which authority,
    # with the author's own words preserved verbatim.
    assert act["author_id"] == ALICE["id"]
    assert act["character_id"] == CHAR
    assert act["verbatim"] == f"Correction: {CORRECTION_BODY}"
    assert act["reach"] == "character_development"
    assert act["authority"] == {
        "account_id": ALICE["id"],
        "authorship_relation": "author",
    }
    # An explicit correction is its own verdict: applied now.
    assert act["confirmation_status"] == "verdict"
    assert verdict is not None
    assert verdict["act_id"] == act["id"]
    assert verdict["after_state_id"]
    carried = store.carried_material(CHAR, author_id=ALICE["id"])
    assert [m["body"] for m in carried] == [CORRECTION_BODY]
    assert carried[0]["fidelity_class"] == "author_direct"


def test_author_identity_comes_from_session_never_body(api):
    """A body field claiming another author is not even in the
    schema's vocabulary — the act is recorded under the session."""
    c, _store, _app, _tmp = api
    r = _correct(c, author_id=BOB["id"], author=BOB["id"])
    assert r.status_code == 200, r.text
    assert r.json()["act"]["author_id"] == ALICE["id"]


def test_non_author_cannot_record(api):
    c, store, app, _tmp = api
    app.dependency_overrides[get_current_user] = lambda: BOB
    r = _correct(c)
    assert r.status_code == 403, r.text
    assert store.all_material(CHAR) == []
    assert _act_count(store.db_path) == 0


def test_correction_rejects_bad_input(api):
    c, _store, _app, _tmp = api
    assert _correct(c, character_id="nope").status_code == 422
    assert _correct(c, verbatim="   ").status_code == 422
    assert _correct(c, ops=[{"op": "explode", "body": "x"}]).status_code == 422
    assert _correct(c, ops=[{"op": "add"}]).status_code == 422
    assert _correct(c, ops=[{"op": "retire"}]).status_code == 422
    assert _correct(c, ops=[{"op": "replace", "body": "x"}]).status_code == 422
    assert _act_count(_store.db_path) == 0


def test_replace_and_retire_through_the_surface(api):
    c, store, _app, _tmp = api
    first = _correct(c).json()
    material_id = store.carried_material(CHAR, author_id=ALICE["id"])[0]["id"]
    assert first["verdict"]["after_state_id"]
    r = _correct(
        c,
        verbatim="Correction: sharpen it.",
        ops=[{"op": "replace", "material_id": material_id,
              "body": "Open with the work; let summary earn its place."}],
    )
    assert r.status_code == 200, r.text
    carried = store.carried_material(CHAR, author_id=ALICE["id"])
    assert [m["body"] for m in carried] == [
        "Open with the work; let summary earn its place."
    ]
    r = _correct(
        c,
        verbatim="Correction: retire it.",
        ops=[{"op": "retire", "material_id": carried[0]["id"]}],
    )
    assert r.status_code == 200, r.text
    assert store.carried_material(CHAR, author_id=ALICE["id"]) == []


def test_derived_act_waits_for_author_confirmation(api):
    c, store, _app, _tmp = api
    r = _correct(c, derived=True)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["act"]["confirmation_status"] == "pending"
    assert out["verdict"] is None
    assert store.carried_material(CHAR, author_id=ALICE["id"]) == []

    pending = c.get("/development/pending").json()["pending"]
    assert [p["id"] for p in pending] == [out["act"]["id"]]

    # Another account cannot confirm it — and cannot learn it exists.
    app = _app
    app.dependency_overrides[get_current_user] = lambda: BOB
    r = c.post(f"/development/acts/{out['act']['id']}/confirm")
    assert r.status_code == 404, r.text
    assert store.carried_material(CHAR, author_id=ALICE["id"]) == []

    app.dependency_overrides[get_current_user] = lambda: ALICE
    r = c.post(f"/development/acts/{out['act']['id']}/confirm")
    assert r.status_code == 200, r.text
    assert r.json()["verdict"]["act_id"] == out["act"]["id"]
    assert [m["body"] for m in store.carried_material(CHAR, author_id=ALICE["id"])] == [
        CORRECTION_BODY
    ]
    # A second confirmation is a conflict, not a re-application.
    r = c.post(f"/development/acts/{out['act']['id']}/confirm")
    assert r.status_code == 409, r.text


def test_standing_view_is_the_authors_own(api):
    c, _store, app, _tmp = api
    assert _correct(c).status_code == 200
    r = c.get(f"/development/characters/{CHAR}/standing")
    assert r.status_code == 200, r.text
    view = r.json()
    assert view["authority"]["authorship_relation"] == "author"
    assert view["current_state_id"]
    assert CORRECTION_BODY in view["carriage_block"]
    assert "revisable standing" in view["carriage_block"]
    assert [m["body"] for m in view["carried_material"]] == [CORRECTION_BODY]
    assert view["uncarried_adopted"] == []

    app.dependency_overrides[get_current_user] = lambda: BOB
    r = c.get(f"/development/characters/{CHAR}/standing")
    assert r.status_code == 403, r.text


def test_standing_history_shows_acts_verdicts_and_replaced_material(api):
    c, store, _app, _tmp = api
    first = _correct(c).json()
    material_id = store.carried_material(CHAR, author_id=ALICE["id"])[0]["id"]
    replacement_body = "Open with the work; let summary earn its place."
    second = _correct(
        c,
        verbatim="Correction: sharpen it.",
        ops=[{"op": "replace", "material_id": material_id,
              "body": replacement_body}],
    ).json()

    r = c.get(f"/development/characters/{CHAR}/standing")
    assert r.status_code == 200, r.text
    view = r.json()

    history = view["history"]
    assert [h["id"] for h in history] == [first["act"]["id"], second["act"]["id"]]
    assert history[0]["verbatim"] == f"Correction: {CORRECTION_BODY}"
    assert history[0]["ops"] == [{"op": "add", "body": CORRECTION_BODY}]
    assert history[0]["confirmation_status"] == "verdict"
    assert history[1]["verbatim"] == "Correction: sharpen it."
    assert history[1]["ops"] == [
        {"op": "replace", "material_id": material_id, "body": replacement_body}
    ]
    for entry, posted in zip(history, (first, second)):
        verdict = entry["verdict"]
        assert verdict is not None
        assert verdict["before_state_id"] == posted["verdict"]["before_state_id"]
        assert verdict["after_state_id"] == posted["verdict"]["after_state_id"]
        assert verdict["standing_change"] == posted["verdict"]["standing_change"]
        assert verdict["before_material"] == posted["verdict"]["before_material"]
        assert verdict["after_material"] == posted["verdict"]["after_material"]
    assert history[0]["verdict"]["before_state_id"] is None
    assert history[0]["verdict"]["after_state_id"]
    assert "added:" in history[0]["verdict"]["standing_change"]
    assert history[1]["verdict"]["before_state_id"] == (
        history[0]["verdict"]["after_state_id"]
    )
    assert f"replaced:{material_id}->" in history[1]["verdict"]["standing_change"]

    # Superseded development is visible, not just what currently stands.
    material_history = view["material_history"]
    by_id = {m["id"]: m for m in material_history}
    assert material_id in by_id
    assert by_id[material_id]["status"] == "replaced"
    assert by_id[material_id]["body"] == CORRECTION_BODY
    carried_ids = {m["id"] for m in view["carried_material"]}
    assert carried_ids and carried_ids.isdisjoint({material_id})
    assert carried_ids <= set(by_id)


def test_standing_history_pending_act_has_null_verdict(api):
    c, _store, _app, _tmp = api
    assert _correct(c).status_code == 200
    pending = _correct(c, derived=True, verbatim="Derived: maybe soften it.").json()
    view = c.get(f"/development/characters/{CHAR}/standing").json()
    history = view["history"]
    assert len(history) == 2
    assert history[-1]["id"] == pending["act"]["id"]
    assert history[-1]["confirmation_status"] == "pending"
    assert history[-1]["verdict"] is None
    assert history[0]["verdict"] is not None


def test_standing_expression_links_empty_then_recorded(api):
    c, store, _app, _tmp = api
    act = _correct(c).json()["act"]
    view = c.get(f"/development/characters/{CHAR}/standing").json()
    assert view["expression_links"] == []

    svc = DevelopmentService(store)
    link = svc.link_expression(
        author_id=ALICE["id"],
        character_id=CHAR,
        linked_kind="expression",
        lineage_act_id=act["id"],
        ref="encounter-1",
        note="the correction showed up in expression",
    )
    view = c.get(f"/development/characters/{CHAR}/standing").json()
    assert [lnk["id"] for lnk in view["expression_links"]] == [link["id"]]
    recorded = view["expression_links"][0]
    assert recorded["linked_kind"] == "expression"
    assert recorded["lineage_act_id"] == act["id"]
    assert recorded["ref"] == "encounter-1"
    assert recorded["author_id"] == ALICE["id"]
    assert recorded["character_id"] == CHAR


def test_standing_history_not_leaked_to_non_author(api):
    c, _store, app, _tmp = api
    assert _correct(c).status_code == 200
    app.dependency_overrides[get_current_user] = lambda: BOB
    r = c.get(f"/development/characters/{CHAR}/standing")
    assert r.status_code == 403, r.text
    assert CORRECTION_BODY not in r.text
    assert "history" not in r.json()


# -- dark by default ----------------------------------------------------------


def test_flag_off_surface_is_absent_and_store_never_opened(tmp_path, monkeypatch):
    monkeypatch.delenv("ZENAF_NATIVE_DEVELOPMENT", raising=False)
    calls = []

    def _boom():
        calls.append(1)
        raise AssertionError("service must not be constructed while dark")

    monkeypatch.setattr(dev_routes, "_service", _boom)
    app = FastAPI()
    app.include_router(dev_routes.router)
    app.dependency_overrides[get_current_user] = lambda: ALICE
    c = TestClient(app, raise_server_exceptions=False)
    assert _correct(c).status_code == 404
    assert c.get("/development/pending").status_code == 404
    assert c.post("/development/acts/act-x/confirm").status_code == 404
    assert c.get(f"/development/characters/{CHAR}/standing").status_code == 404
    assert calls == []
    assert not (tmp_path / "dev.db").exists()


# -- the end-to-end loop ------------------------------------------------------


class _Capture:
    def __init__(self, reply: str = "Fake reply."):
        self.reply = reply
        self.prompts: list[str] = []

    def __call__(self, prompt: str, **kwargs) -> str:
        self.prompts.append(prompt)
        return self.reply


def _talk(tmp_path, monkeypatch, user_id, seat, message):
    monkeypatch.setenv("ZENAF_DEV_DB_PATH", str(tmp_path / "dev.db"))
    cap = _Capture()
    store = ConversationStore(db_path=tmp_path / "conv.db")
    svc = ConversationService(store, generate_fn=cap)
    result = svc.turn(user_id, seat, message)
    store.close()
    return result, cap


def test_correction_recorded_via_api_is_carried_by_that_seat_only(api, monkeypatch):
    c, _store, _app, tmp_path = api
    assert _correct(c).status_code == 200

    # The author's next encounter with THAT seat carries it.
    _result, cap = _talk(tmp_path, monkeypatch, ALICE["id"], CHAR, "Good morning")
    assert CORRECTION_BODY in cap.prompts[0]
    assert "revisable standing" in cap.prompts[0]

    # The author's encounter with ANOTHER seat does not.
    _result, cap = _talk(tmp_path, monkeypatch, ALICE["id"], OTHER_SEAT, "Good morning")
    assert CORRECTION_BODY not in cap.prompts[0]

    # Another account's encounter with the same seat does not.
    _result, cap = _talk(tmp_path, monkeypatch, BOB["id"], CHAR, "Good morning")
    assert CORRECTION_BODY not in cap.prompts[0]


def test_ordinary_turn_never_becomes_a_correction(api, monkeypatch):
    """Pre-activation verification 1: authorship cannot be inferred
    from an ordinary turn — even one phrased exactly as a correction.
    Only the explicit intake writes developmental records."""
    _c, store, _app, tmp_path = api
    result, _cap = _talk(
        tmp_path,
        monkeypatch,
        ALICE["id"],
        CHAR,
        "Correction: never open with a summary again. Remember that.",
    )
    assert result.reply.reply == "Fake reply."
    assert _act_count(tmp_path / "dev.db") == 0
    assert store.all_material(CHAR) == []
    assert store.current_character_state(CHAR, viewer_id=ALICE["id"]) is None
