"""Docgen-scoped Anthropic configuration + founder clearance.

Founder ruling 2026-12-11 ("Precedent"): washed material from his
ISP workspaces may be dispatched to Anthropic on the strip-then-run
practice; the BAA does not gate this. These tests pin the shape of
that configuration (ALL fixtures SYNTHETIC; no live API call — the
Anthropic transport is stubbed at the provider-module seam, the
boundary harness's pattern):

- the configuration is stored in the docgen store only: provider,
  model, the founder's key ENCRYPTED at rest via the settings
  encryption helper, and the recorded founder clearance as a named
  field — never a silent default;
- docgen's two resolution points (dispatch.default_target_resolver,
  service._default_model_factory) consult it; with no configuration
  in force, both fall back to today's account-adapter behaviour;
- NO other path's resolution moves: the account adapter and the
  council adapter still resolve from the account profile, and
  saving the docgen configuration never writes the account profile;
- the clearance applies ONLY to washed docgen material dispatched
  to the scoped target: unknown-provenance washed material becomes
  eligible there, material carrying an external-bar constraint is
  withheld exactly as before, and without the clearance the same
  material is withheld from a cloud target exactly as before;
- the key never appears in the database bytes, a dispatch record,
  an export, a configuration view, or a prompt;
- the key resolves in the founder's order (his correction,
  2026-12-11 — he already had an Anthropic key saved in Zenaf and
  the generator uses it): a docgen-specific key when one is stored,
  else the Anthropic key saved in the account's credential store,
  read at dispatch time and never copied into the docgen store;
  the configuration is in force on the account key alone, the
  view reports the key's source, and with no key in either place
  nothing is configured.
"""
from __future__ import annotations

import json

import pytest

from local_ai.isp_docgen import dispatch as dispatch_mod
from local_ai.isp_docgen import provider_config
from local_ai.isp_docgen.dispatch import DispatchTarget
from local_ai.isp_docgen.service import DocGenError, DocGenService
from local_ai.isp_docgen.store import DocGenStore
from local_ai.policy.material_restrictions import RestrictionState


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet — the
    test_isp_docgen_dispatch.py pattern, for environments where the
    real package (a production dependency) is not installed."""
    import base64
    import hashlib
    import sys
    import types

    class InvalidToken(Exception):
        pass

    class _FakeFernet:
        def __init__(self, key):
            raw = base64.urlsafe_b64decode(key)
            if len(raw) != 32:
                raise ValueError(
                    "Fernet key must be 32 url-safe base64 bytes")
            self._raw = raw

        @classmethod
        def generate_key(cls):
            return base64.urlsafe_b64encode(
                hashlib.sha256(b"docgen-test-fernet-key").digest())

        def _stream(self, n):
            out, counter = b"", 0
            while len(out) < n:
                out += hashlib.sha256(
                    self._raw + counter.to_bytes(4, "big")).digest()
                counter += 1
            return out

        def encrypt(self, data):
            stream = self._stream(len(data))
            body = bytes(b ^ s for b, s in zip(data, stream))
            return (b"FAKEFERNET1"
                    + hashlib.sha256(self._raw).digest()[:8] + body)

        def decrypt(self, token):
            head = b"FAKEFERNET1"
            fingerprint = hashlib.sha256(self._raw).digest()[:8]
            if not token.startswith(head) or \
                    token[len(head):len(head) + 8] != fingerprint:
                raise InvalidToken("bad token")
            body = token[len(head) + 8:]
            stream = self._stream(len(body))
            return bytes(b ^ s for b, s in zip(body, stream))

    pkg = types.ModuleType("cryptography")
    pkg.__path__ = []
    sub = types.ModuleType("cryptography.fernet")
    sub.Fernet = _FakeFernet
    sub.InvalidToken = InvalidToken
    monkeypatch.setitem(sys.modules, "cryptography", pkg)
    monkeypatch.setitem(sys.modules, "cryptography.fernet", sub)


@pytest.fixture(autouse=True)
def _docgen_settings_key(monkeypatch):
    """Pin a test-only settings encryption key (token maps and the
    scoped key are both stored encrypted through the helper)."""
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _install_fake_fernet(monkeypatch)
        from cryptography.fernet import Fernet
    monkeypatch.setenv("ZENAF_SETTINGS_ENCRYPTION_KEY",
                       Fernet.generate_key().decode())
    from local_ai.vision_execution import storage as _ve_storage
    monkeypatch.setattr(_ve_storage, "_settings_key_cache", None)


@pytest.fixture(autouse=True)
def _isolated_account_store(tmp_path, monkeypatch):
    """Isolate the account credential store (the VE database) for
    every test in this file: the account-key fallback reads it, so
    no test may touch a real one — and the fallback tests seed
    their own saved credentials into the isolated store (the
    ve_ctx pattern from the VE suites)."""
    import threading

    from local_ai.vision_execution import storage as _ve_storage

    monkeypatch.setattr(_ve_storage, "_DB_PATH", tmp_path / "ve.db")
    monkeypatch.setattr(_ve_storage, "_DB_DIR", tmp_path)
    monkeypatch.setattr(_ve_storage, "_init_done_paths", set())
    monkeypatch.setattr(_ve_storage, "_thread_local", threading.local())


def _seed_account_key(user=None, key=None):
    """Save a synthetic Anthropic credential in the (isolated)
    account credential store, through that store's own writer —
    the state the founder's account is actually in."""
    from local_ai.vision_execution import storage as _ve_storage

    _ve_storage.upsert_llm_provider_credential(
        user or USER, "anthropic", key or ACCOUNT_KEY)


USER = "user-scoped"
SYNTHETIC_KEY = "sk-ant-api03-SYNTHETIC-scoped-config-test-key-0000"
ACCOUNT_KEY = "sk-ant-api03-SYNTHETIC-account-saved-test-key-1111"
NOTES_TEXT = (
    "Session notes, October 2026. Daniel Reyes practised kayaking "
    "strokes at the pool and carried his own towel to the bench."
)
BARRED_TEXT = (
    "Session notes, October 2026. Daniel Reyes attended hydrotherapy "
    "at the clinic pool and practised supported standing in the water."
)


class AnthropicStub:
    """The stubbed transport: stands in for
    local_ai.providers.anthropic.generate. Records (key, prompt,
    model) for every call; answers INSUFFICIENT for section prompts
    and a plain line for discussion prompts (the FakeModel shape)."""

    def __init__(self):
        self.calls: list[dict] = []

    def generate(self, api_key, prompt, *, model=None, timeout=120,
                 max_tokens=None):
        self.calls.append(
            {"api_key": api_key, "prompt": prompt, "model": model,
             "max_tokens": max_tokens})
        if "document-preparation assistant" in prompt:
            return "The material is noted; the remaining gaps are listed."
        return "INSUFFICIENT"


@pytest.fixture()
def stub(monkeypatch):
    s = AnthropicStub()
    monkeypatch.setattr(
        "local_ai.providers.anthropic.generate", s.generate)
    return s


@pytest.fixture()
def no_local_tier(monkeypatch):
    """No authorized local tier for the account (staging's actual
    state), so withheld material surfaces its limitation instead of
    allocating locally — and the VE profile store is never probed."""
    monkeypatch.setattr(
        dispatch_mod, "default_local_dispatch", lambda uid: None)


def _store(tmp_path):
    return DocGenStore(tmp_path / "docgen.db")


def _configured_service(tmp_path):
    """A production-wiring service (no injected factory/resolver)
    with the scoped configuration saved for USER."""
    store = _store(tmp_path)
    service = DocGenService(store=store)
    service.set_provider_config(
        USER, provider="anthropic", model="", api_key=SYNTHETIC_KEY)
    return service, store


def _project(service):
    return service.create_project(USER, "Daniel Reyes — ILS renewal", ["ILS"])


def _add(service, project, filename, text, restrictions="ABSENT"):
    kwargs = {}
    if restrictions != "ABSENT":
        kwargs["restrictions"] = restrictions
    return service.add_input(
        USER, project["id"], filename=filename, input_type="observations",
        period="October 2026", source="coach", text=text, **kwargs)


# -- storage: encrypted at rest, clearance recorded, view never shows the key --

def test_config_round_trip_and_clearance_recorded(tmp_path):
    service, store = _configured_service(tmp_path)
    view = service.get_provider_config(USER)
    assert view["configured"] is True
    assert view["provider"] == "anthropic"
    assert view["model"] == provider_config.DEFAULT_SCOPED_MODEL
    assert view["key_present"] is True
    clearance = view["clearance"]
    assert clearance["ruling"] == "precedent_strip_then_run"
    assert clearance["ruled_on"] == "2026-12-11"
    assert clearance["scope"] == "isp_docgen_washed_material_only"
    assert clearance["recorded_at"]
    # The key is in none of the view's serialization.
    assert SYNTHETIC_KEY not in json.dumps(view)
    # In-process only: the store can decrypt it for dispatch.
    assert store.get_scoped_provider_api_key(USER) == SYNTHETIC_KEY


def test_key_encrypted_at_rest_in_the_database_bytes(tmp_path):
    _service, store = _configured_service(tmp_path)
    raw = (tmp_path / "docgen.db").read_bytes()
    assert SYNTHETIC_KEY.encode() not in raw
    view = store.get_scoped_provider_config(USER)
    assert view["key_present"] is True


def test_save_refuses_wrong_provider_and_missing_key(tmp_path):
    service = DocGenService(store=_store(tmp_path))
    with pytest.raises(DocGenError):
        service.set_provider_config(
            USER, provider="openai", api_key=SYNTHETIC_KEY)
    with pytest.raises(DocGenError):
        service.set_provider_config(USER, provider="anthropic", api_key="")
    assert service.get_provider_config(USER)["configured"] is False


def test_blank_key_keeps_the_stored_key_and_updates_the_model(tmp_path):
    service, _store_ = _configured_service(tmp_path)
    view = service.set_provider_config(
        USER, provider="anthropic", model="claude-sonnet-5",
        api_key="")
    assert view["configured"] is True
    assert view["model"] == "claude-sonnet-5"
    assert _store_.get_scoped_provider_api_key(USER) == SYNTHETIC_KEY


def test_clear_removes_key_and_clearance(tmp_path):
    service, store = _configured_service(tmp_path)
    view = service.clear_provider_config(USER)
    assert view["configured"] is False
    assert view["key_present"] is False
    assert store.get_scoped_provider_config(USER) is None
    assert provider_config.load_scoped_config(store, USER) is None


def test_saving_docgen_config_never_writes_the_account_profile(
        tmp_path, monkeypatch):
    def _forbidden(*args, **kwargs):
        raise AssertionError("account profile written by docgen config")

    monkeypatch.setattr(
        "local_ai.vision_execution.storage.upsert_user_llm_profile",
        _forbidden)
    monkeypatch.setattr(
        "local_ai.vision_execution.storage.upsert_llm_provider_credential",
        _forbidden)
    service, _store_ = _configured_service(tmp_path)
    assert service.get_provider_config(USER)["configured"] is True


# -- resolution: scoped target when configured, account behaviour when not ----

def _account_routing_ollama(monkeypatch):
    """Pin the account-adapter description to the staging shape
    (profile ollama, nothing serving) at the resolver seam."""
    monkeypatch.setattr(
        "local_ai.llm.resolver.get_llm_adapter_for_principal",
        lambda principal: object())
    monkeypatch.setattr(
        "local_ai.llm.resolver.describe_llm_adapter_routing",
        lambda adapter: {"effective_provider": "ollama",
                         "effective_model": "qwen3:8b"})


def test_target_resolver_prefers_the_scoped_configuration(tmp_path):
    _service, store = _configured_service(tmp_path)
    target = dispatch_mod.default_target_resolver(USER, store=store)
    assert target.provider == "anthropic"
    assert target.model == provider_config.DEFAULT_SCOPED_MODEL
    assert target.tier == "cloud"
    assert target.destination == "external"
    assert target.founder_cleared is True


def test_target_resolver_falls_back_to_the_account_adapter(
        tmp_path, monkeypatch):
    _account_routing_ollama(monkeypatch)
    store = _store(tmp_path)
    target = dispatch_mod.default_target_resolver(USER, store=store)
    assert target.provider == "ollama"
    assert target.tier == "local"
    assert target.founder_cleared is False
    # The legacy call shape (no store) describes the account adapter
    # exactly as before.
    legacy = dispatch_mod.default_target_resolver(USER)
    assert legacy.provider == "ollama"
    assert legacy.founder_cleared is False


def test_model_factory_builds_the_scoped_adapter(tmp_path, stub):
    _service, store = _configured_service(tmp_path)
    from local_ai.isp_docgen.service import _default_model_factory

    generate = _default_model_factory(USER, store)
    assert generate("PROMPT") == "INSUFFICIENT"
    assert len(stub.calls) == 1
    call = stub.calls[0]
    assert call["api_key"] == SYNTHETIC_KEY
    assert call["model"] == provider_config.DEFAULT_SCOPED_MODEL
    assert call["prompt"] == "PROMPT"


def test_model_factory_falls_back_to_the_account_adapter(
        tmp_path, monkeypatch):
    seen = {}

    class _StubAdapter:
        def generate_text(self, request):
            seen["task"] = request.task
            seen["prompt"] = request.prompt
            return "account adapter reply"

    monkeypatch.setattr(
        "local_ai.llm.adapter.get_llm_adapter",
        lambda principal: _StubAdapter())
    from local_ai.isp_docgen.service import _default_model_factory

    generate = _default_model_factory(USER, _store(tmp_path))
    assert generate("PROMPT") == "account adapter reply"
    assert seen == {"task": "isp_docgen", "prompt": "PROMPT"}


# -- blast radius: no other path's resolution moves ----------------------------

def test_account_and_council_resolution_ignore_the_scoped_config(
        tmp_path, monkeypatch):
    _service, _store_ = _configured_service(tmp_path)
    profile = {"default_provider": "ollama", "default_model": None,
               "ollama_base_url": None, "ollama_model": None,
               "provider_prefs": {}}
    monkeypatch.setattr(
        "local_ai.llm.resolver._profile_for_principal",
        lambda principal: profile)
    from local_ai.llm.execution_principal import (
        authenticated_account_principal,
    )
    from local_ai.llm.resolver import (
        describe_llm_adapter_routing,
        get_council_llm_adapter_for_principal,
        get_llm_adapter_for_principal,
    )

    principal = authenticated_account_principal(USER)
    account = describe_llm_adapter_routing(
        get_llm_adapter_for_principal(principal))
    assert account["effective_provider"] == "ollama"
    council = describe_llm_adapter_routing(
        get_council_llm_adapter_for_principal(principal))
    assert council["effective_provider"] == "ollama"


def test_delegation_seam_still_executes_no_anthropic():
    from local_ai.execution_policy.seam_routing import (
        SUPPORTED_SEAM_PROVIDERS,
    )

    assert "anthropic" not in SUPPORTED_SEAM_PROVIDERS


# -- eligibility: the clearance's exact scope ----------------------------------

def _rec(state, rid="r1"):
    return {"record_id": rid, "label": f"{rid}.txt",
            "restriction_state": state}


def test_eligibility_under_the_clearance():
    unknown = _rec(RestrictionState.unknown())
    barred = _rec(RestrictionState.established({"no_external"}), "r2")
    local_only = _rec(RestrictionState(
        provenance="unknown",
        constraints=frozenset({"local_only", "no_external"})), "r3")
    cleared = _rec(RestrictionState.unrestricted(), "r4")

    included, withheld = dispatch_mod.eligibility(
        [unknown, barred, local_only, cleared], "external",
        founder_cleared=True)
    assert [r["record_id"] for r in included] == ["r1", "r4"]
    assert [w.record_id for w in withheld] == ["r2", "r3"]

    # Without the clearance, the same material splits as it always has.
    included, withheld = dispatch_mod.eligibility(
        [unknown, barred, local_only, cleared], "external")
    assert [r["record_id"] for r in included] == ["r4"]
    assert [w.record_id for w in withheld] == ["r1", "r2", "r3"]


# -- end to end through the production wiring (stubbed transport) ---------------

def test_unknown_provenance_material_dispatches_under_the_clearance(
        tmp_path, stub):
    service, store = _configured_service(tmp_path)
    project = _project(service)
    _add(service, project, "notes.txt", NOTES_TEXT)  # unknown provenance

    view = service.generate(USER, project["id"], "ILS")
    assert stub.calls, "the scoped model was never called"
    assert view["withheld_inputs"] == []
    assert view["limitation"] is None
    # Every payload the transport saw is washed material only — and
    # carries no key.
    for call in stub.calls:
        assert "Daniel Reyes" not in call["prompt"]
        assert SYNTHETIC_KEY not in call["prompt"]
        assert call["api_key"] == SYNTHETIC_KEY
        assert call["model"] == provider_config.DEFAULT_SCOPED_MODEL
        # Population calls keep the provider default output budget:
        # no budget is named for them (the discussion path alone
        # carries DISCUSSION_MAX_OUTPUT_TOKENS).
        assert call["max_tokens"] is None
    # The recorded resolution names the scoped target and the clearance.
    resolutions = store.list_dispatch_resolutions(project["id"])
    generation = [r for r in resolutions if r["kind"] == "generation"]
    assert generation
    record = generation[0]["record"]
    assert record["provider"] == "anthropic"
    assert record["model"] == provider_config.DEFAULT_SCOPED_MODEL
    assert record["founder_cleared"] is True
    assert record["outcome"] == "dispatched"


def test_discussion_dispatches_under_the_clearance(tmp_path, stub):
    service, store = _configured_service(tmp_path)
    project = _project(service)
    _add(service, project, "notes.txt", NOTES_TEXT)

    out = service.discuss(USER, project["id"],
                          "What does the material establish?")
    assert out["reply"] is not None
    assert out["withheld_inputs"] == []
    assert out["dispatch"]["provider"] == "anthropic"
    assert out["dispatch"]["founder_cleared"] is True
    assert stub.calls
    # The discussion turn carries the discussion output budget
    # through the production wiring (thinking and visible text
    # share one cap; the provider default starved replies to
    # empty — the 2026-12-11 empty-reply fix).
    from local_ai.isp_docgen.service import DISCUSSION_MAX_OUTPUT_TOKENS
    assert all(call["max_tokens"] == DISCUSSION_MAX_OUTPUT_TOKENS
               for call in stub.calls)


def test_barred_material_still_withheld_under_the_clearance(
        tmp_path, stub, no_local_tier):
    service, store = _configured_service(tmp_path)
    project = _project(service)
    _add(service, project, "barred.txt", BARRED_TEXT,
         restrictions=["no_external"])

    view = service.generate(USER, project["id"], "ILS")
    assert [w["label"] for w in view["withheld_inputs"]] == ["barred.txt"]
    assert view["limitation"] and "barred.txt" in view["limitation"]
    for call in stub.calls:
        assert "hydrotherapy" not in call["prompt"]


def test_key_appears_in_no_record_or_export(tmp_path, stub):
    service, store = _configured_service(tmp_path)
    project = _project(service)
    _add(service, project, "notes.txt", NOTES_TEXT)
    service.generate(USER, project["id"], "ILS")
    service.discuss(USER, project["id"], "Summarise the gaps.")

    raw = (tmp_path / "docgen.db").read_bytes()
    assert SYNTHETIC_KEY.encode() not in raw
    resolutions = json.dumps(store.list_dispatch_resolutions(project["id"]))
    assert SYNTHETIC_KEY not in resolutions
    for fmt in ("md", "html"):
        _name, content, _mt = service.export_document(
            USER, project["id"], "ILS", fmt)
        assert SYNTHETIC_KEY not in content
    assert SYNTHETIC_KEY not in json.dumps(
        service.get_provider_config(USER))


# -- erasure: the settings row is the account's own classified material ---------

def test_settings_row_erases_with_the_account(tmp_path):
    service, store = _configured_service(tmp_path)
    other_store_service = DocGenService(store=store)
    other_store_service.set_provider_config(
        "user-other", provider="anthropic", api_key="sk-ant-OTHERKEY")

    census = store.erasure_census(USER)
    assert census["tables"]["docgen_settings"] == 1
    counts = store.erase_user_material(USER)
    assert counts["docgen_settings"] == 1
    recount = store.erasure_recount(USER)
    assert recount["docgen_settings"] == 0
    assert recount["total"] == 0
    # The other account's configuration stands untouched.
    assert store.get_scoped_provider_config("user-other") is not None
    raw = (tmp_path / "docgen.db").read_bytes()
    assert SYNTHETIC_KEY.encode() not in raw


# -- key resolution: the account's saved key is the fallback source ----------
#
# The founder's correction (2026-12-11): he already had an Anthropic
# key saved in Zenaf (the account credential store) when #667 asked
# him to paste a second copy into the generator. Resolution order:
# the docgen-specific key when one is stored, else the account's
# saved key — read at dispatch time, never copied into the docgen
# store, never written by this module.

def test_account_key_alone_puts_the_configuration_in_force(tmp_path):
    _seed_account_key()
    store = _store(tmp_path)
    service = DocGenService(store=store)  # no docgen save at all

    config = provider_config.load_scoped_config(store, USER)
    assert config is not None
    assert config.api_key == ACCOUNT_KEY
    assert config.key_source == "account"
    assert config.provider == "anthropic"
    assert config.model == provider_config.DEFAULT_SCOPED_MODEL
    assert config.clearance["ruling"] == "precedent_strip_then_run"

    view = service.get_provider_config(USER)
    assert view["configured"] is True
    assert view["key_present"] is True
    assert view["key_source"] == "account"
    assert ACCOUNT_KEY not in json.dumps(view)

    # Nothing was copied into the docgen store: no row exists, and
    # the account key is absent from its bytes.
    assert store.get_scoped_provider_config(USER) is None
    raw = (tmp_path / "docgen.db").read_bytes()
    assert ACCOUNT_KEY.encode() not in raw

    target = dispatch_mod.default_target_resolver(USER, store=store)
    assert target.provider == "anthropic"
    assert target.model == provider_config.DEFAULT_SCOPED_MODEL
    assert target.founder_cleared is True


def test_docgen_key_wins_over_the_account_key(tmp_path, stub):
    _seed_account_key()
    service, store = _configured_service(tmp_path)

    config = provider_config.load_scoped_config(store, USER)
    assert config is not None
    assert config.api_key == SYNTHETIC_KEY
    assert config.key_source == "docgen"
    assert service.get_provider_config(USER)["key_source"] == "docgen"

    from local_ai.isp_docgen.service import _default_model_factory

    generate = _default_model_factory(USER, store)
    assert generate("PROMPT") == "INSUFFICIENT"
    assert stub.calls[0]["api_key"] == SYNTHETIC_KEY


def test_unconfigured_when_no_key_in_either_store(tmp_path, monkeypatch):
    _account_routing_ollama(monkeypatch)
    store = _store(tmp_path)
    service = DocGenService(store=store)

    assert provider_config.load_scoped_config(store, USER) is None
    view = service.get_provider_config(USER)
    assert view["configured"] is False
    assert view["key_present"] is False
    assert view["key_source"] is None
    target = dispatch_mod.default_target_resolver(USER, store=store)
    assert target.provider == "ollama"
    assert target.founder_cleared is False


def test_model_factory_uses_the_account_key(tmp_path, stub):
    _seed_account_key()
    store = _store(tmp_path)
    from local_ai.isp_docgen.service import _default_model_factory

    generate = _default_model_factory(USER, store)
    assert generate("PROMPT") == "INSUFFICIENT"
    assert stub.calls[0]["api_key"] == ACCOUNT_KEY
    assert stub.calls[0]["model"] == provider_config.DEFAULT_SCOPED_MODEL


def test_account_key_dispatches_washed_material_end_to_end(
        tmp_path, stub):
    _seed_account_key()
    store = _store(tmp_path)
    service = DocGenService(store=store)  # NO docgen save at all
    project = _project(service)
    _add(service, project, "notes.txt", NOTES_TEXT)  # unknown provenance

    view = service.generate(USER, project["id"], "ILS")
    assert stub.calls, "the scoped model was never called"
    assert view["withheld_inputs"] == []
    for call in stub.calls:
        assert call["api_key"] == ACCOUNT_KEY
        assert call["model"] == provider_config.DEFAULT_SCOPED_MODEL
        assert "Daniel Reyes" not in call["prompt"]
        assert ACCOUNT_KEY not in call["prompt"]
    resolutions = store.list_dispatch_resolutions(project["id"])
    generation = [r for r in resolutions if r["kind"] == "generation"]
    assert generation
    record = generation[0]["record"]
    assert record["provider"] == "anthropic"
    assert record["founder_cleared"] is True
    assert ACCOUNT_KEY not in json.dumps(resolutions)
    # And the account key never entered the docgen store's bytes.
    raw = (tmp_path / "docgen.db").read_bytes()
    assert ACCOUNT_KEY.encode() not in raw


def test_barred_material_still_withheld_on_the_account_key(
        tmp_path, stub, no_local_tier):
    _seed_account_key()
    store = _store(tmp_path)
    service = DocGenService(store=store)
    project = _project(service)
    _add(service, project, "barred.txt", BARRED_TEXT,
         restrictions=["no_external"])

    view = service.generate(USER, project["id"], "ILS")
    assert [w["label"] for w in view["withheld_inputs"]] == ["barred.txt"]
    assert view["limitation"] and "barred.txt" in view["limitation"]
    for call in stub.calls:
        assert "hydrotherapy" not in call["prompt"]


def test_save_with_blank_key_records_the_config_on_the_account_key(
        tmp_path):
    _seed_account_key()
    store = _store(tmp_path)
    service = DocGenService(store=store)

    view = service.set_provider_config(
        USER, provider="anthropic", api_key="")
    assert view["configured"] is True
    assert view["key_source"] == "account"
    assert view["clearance"]["ruling"] == "precedent_strip_then_run"
    assert view["clearance"]["recorded_at"]
    # The saved row holds NO docgen key — the account key was not
    # copied into the docgen store.
    row = store.get_scoped_provider_config(USER)
    assert row is not None and row["key_present"] is False
    assert store.get_scoped_provider_api_key(USER) is None
    raw = (tmp_path / "docgen.db").read_bytes()
    assert ACCOUNT_KEY.encode() not in raw
    config = provider_config.load_scoped_config(store, USER)
    assert config is not None and config.key_source == "account"


def test_clearing_the_docgen_row_leaves_the_account_source_in_force(
        tmp_path):
    _seed_account_key()
    service, store = _configured_service(tmp_path)
    assert service.get_provider_config(USER)["key_source"] == "docgen"

    view = service.clear_provider_config(USER)
    # The docgen row is gone; the account's saved key — a different
    # record in a different store — keeps the configuration in
    # force, and the view says so plainly.
    assert store.get_scoped_provider_config(USER) is None
    assert view["configured"] is True
    assert view["key_source"] == "account"
    config = provider_config.load_scoped_config(store, USER)
    assert config is not None and config.api_key == ACCOUNT_KEY
