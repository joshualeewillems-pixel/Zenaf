"""Regression pin for PR #578: PipelineStore signals-fallback isolation.

Pre-#578, ``PipelineStore._signals()`` fell back to a default-constructed
``PresenceStore()`` — the global ``data/presence_ingest/signals.db`` —
regardless of the pipeline ``db_path`` it was constructed with. A
path-scoped store therefore counted taste observations from shared
global state: once the global DB held >= 5 observations for a user, a
fresh user of an isolated store started at the ``propose`` stage.

#578 scoped the fallback: an explicit ``db_path`` gets a sibling
``signals.db`` beside the pipeline DB; default construction (the
production API route) is unchanged and keeps reading the canonical
store. The existing taste/consolidation tests all inject a
``presence_store`` explicitly, so they never exercise this fallback —
these tests construct path-scoped stores WITHOUT an injected store
while a different (global) signals DB is seeded, which is the only
shape that catches the leak if it returns.

Deterministic; isolated temp-file databases; the global default path
is monkeypatched to a tmp path so the repo's real ``data/`` directory
is never read or written.
"""

from __future__ import annotations

import pytest

import local_ai.pipeline.store as pipeline_store_module
import local_ai.presence_ingest.store as presence_store_module
from local_ai.pipeline import taste
from local_ai.pipeline.store import PipelineStore
from local_ai.presence_ingest.store import PresenceStore

USER = "user-isolation"
PROPOSE_MIN = 5  # taste.PROPOSE_MIN: observations needed for "propose"


@pytest.fixture()
def global_signals(tmp_path, monkeypatch):
    """Seed a 'global' signals DB (the default PresenceStore location,
    monkeypatched to tmp) with PROPOSE_MIN taste observations for USER,
    written through a separate store — another user's worth of shared
    state sitting in the canonical DB."""
    global_db = tmp_path / "global" / "signals.db"
    monkeypatch.setattr(presence_store_module, "DEFAULT_DB_PATH", global_db)
    seed_signals = PresenceStore(global_db)
    seeder = PipelineStore(
        tmp_path / "seeder" / "pipe.db", presence_store=seed_signals
    )
    for i in range(PROPOSE_MIN):
        seeder.add_taste_observation(USER, f"q{i}", f"a{i}")
    assert (
        seed_signals.count_signals_by_kind("taste_observation", actor=USER)
        == PROPOSE_MIN
    )
    yield seed_signals
    seeder.close()
    seed_signals.close()


def test_path_scoped_store_does_not_count_global_observations(
    global_signals, tmp_path
):
    """A path-scoped PipelineStore with no injected presence store must
    NOT see the seeded global observations for the same user."""
    scoped = PipelineStore(tmp_path / "scoped" / "pipe.db")
    try:
        assert scoped.count_observations(USER) == 0
        assert scoped.list_observations(USER) == []
        # A fresh user starts at "ask", not past the propose threshold.
        assert taste.get_stage(scoped, USER) == "ask"
    finally:
        scoped.close()


def test_two_path_scoped_stores_are_isolated_from_each_other_and_global(
    global_signals, tmp_path
):
    """Observations written through one path-scoped store stay in that
    store: a second path-scoped store counts none of them, and the
    global DB is neither read nor written by either."""
    first = PipelineStore(tmp_path / "first" / "pipe.db")
    second = PipelineStore(tmp_path / "second" / "pipe.db")
    try:
        first.add_taste_observation(USER, "favorite style", "blues")
        assert first.count_observations(USER) == 1
        assert second.count_observations(USER) == 0
        assert taste.get_stage(second, USER) == "ask"
        # The scoped store's signals landed beside its own pipeline DB.
        assert (tmp_path / "first" / "signals.db").exists()
        # Nothing leaked out into the global DB either: it still holds
        # exactly the seeded observations.
        assert (
            global_signals.count_signals_by_kind(
                "taste_observation", actor=USER
            )
            == PROPOSE_MIN
        )
    finally:
        first.close()
        second.close()


def test_default_construction_still_reads_global_signals(
    global_signals, tmp_path, monkeypatch
):
    """The other half of #578: default construction (no db_path — the
    production API route) is unchanged and keeps reading the canonical
    global signals store. The pipeline DB default is monkeypatched to
    tmp so no repo data/ file is created."""
    monkeypatch.setattr(
        pipeline_store_module,
        "DEFAULT_DB_PATH",
        tmp_path / "default" / "pipeline.db",
    )
    store = PipelineStore()
    try:
        assert store.count_observations(USER) == PROPOSE_MIN
        assert taste.get_stage(store, USER) == "propose"
    finally:
        store.close()
