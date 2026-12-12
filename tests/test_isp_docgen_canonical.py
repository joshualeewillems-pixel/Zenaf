"""Canonical ISP document + review standing (founder determinations
2026-12-10 §§I–II; builder brief items 0–9).

Gates, ALL fixtures SYNTHETIC:

0. Review standing: the attestation is preserved while standing is
   derived from the substantive fingerprint — substantive changes
   (indicator word, goal reorder, category rename, header value)
   lose standing; excluded-material changes (selection overrides,
   manifest recompute, added inputs, byte-identical generation)
   keep it; re-attestation restores it. Same over the legacy model.
1. Canonical scaffold: header block + zero goals, no model call, no
   dispatch record; header fields editable, stored washed, restored
   in the founder's view.
2. Structure operations: unaddressed blocks byte-identical; goal
   numbering is a render-time derivation, continuous across
   category boundaries.
3. Element-level editing: an authored element survives regeneration
   byte-identical while the block's other elements populate.
4. Canonical population: the three elements populate distinctly
   under the guards; nothing is invented without a basis; a
   completed block is preserved on regeneration.
5. Assessment-pending baseline exports as ordinary baseline prose
   with no INCOMPLETE apparatus in the canonical artifact.
6. Discussion proposals: an unaccepted proposal changes no stored
   byte; an accepted one is stored washed, attributed
   proposal-applied, and protected from generation overwrite;
   header values arrive only through this path.
7. Canonical export: the professional document only — header,
   categories, continuous numbering — and none of the apparatus
   strings; the legacy working-draft export remains separate.
8. Archive-and-supersede: the archived legacy draft renders
   byte-identical to its pre-supersession export; the packet is
   unchanged; the canonical document becomes the working draft.
"""
from __future__ import annotations

import pytest

from local_ai.isp_docgen import populate
from local_ai.isp_docgen.dispatch import DispatchTarget
from local_ai.isp_docgen.service import DocGenError, DocGenService
from local_ai.isp_docgen.store import DocGenStore


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet (the
    test_isp_docgen.py pattern), for environments where the real
    package is not installed."""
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
                raise ValueError("Fernet key must be 32 url-safe base64 bytes")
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
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        _install_fake_fernet(monkeypatch)
        from cryptography.fernet import Fernet
    monkeypatch.setenv("ZENAF_SETTINGS_ENCRYPTION_KEY",
                       Fernet.generate_key().decode())
    from local_ai.vision_execution import storage as _ve_storage
    monkeypatch.setattr(_ve_storage, "_settings_key_cache", None)


USER = "user-a"

PREV_ISP = """## Introduction
Daniel Reyes is a cheerful person who lives with his sister Marta Ellison in Aptos. Daniel enjoys swimming and library visits.

## Community Navigation & Transportation
Goal: Daniel Reyes will ride the bus to the library with verbal prompts only. Baseline: Daniel currently relies on Marta for all rides and does not tap his travel card.
"""

OBSERVATIONS = """Session notes, October 2026. Daniel Reyes tapped his travel card unprompted on the bus to the library in two sessions. He carried his own list at the market and led the way to the bus stop.
"""

GOAL_REPLY = """[GOAL] Ride the bus to the library with verbal prompts only.
[BASELINE] Tapped his travel card unprompted on the bus to the library in two sessions and carried his own list at the market.
[INDICATOR] Taps the travel card without prompting on most rides.
[INDICATOR] Leads the way to the bus stop."""

DISCUSSION_PROPOSALS = """Here is what the material supports.

```proposal
{"service": "ILS", "target": "header", "field": "email", "value": "family@example.org"}
```
```proposal
{"service": "ILS", "target": "goal", "goal": 1, "element": "baseline", "text": "Daniel Reyes tapped his travel card unprompted on the bus to the library in two sessions."}
```"""


class GoalModel:
    """Answers canonical goal prompts with tagged elements, legacy
    section prompts with INSUFFICIENT, and discussion turns with a
    plain reply carrying two structured proposals."""

    def __init__(self, goal_reply: str = GOAL_REPLY):
        self.prompts: list[str] = []
        self.goal_reply = goal_reply

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "document-preparation assistant" in prompt:
            return DISCUSSION_PROPOSALS
        if "elements of this goal" in prompt:
            return self.goal_reply
        return "INSUFFICIENT"


def cloud_resolver(user_id: str) -> DispatchTarget:
    return DispatchTarget(provider="openai", model="gpt-test", tier="cloud")


def local_resolver(user_id: str) -> DispatchTarget:
    return DispatchTarget(provider="ollama", model="qwen-test", tier="local")


@pytest.fixture()
def fake():
    return GoalModel()


def _service(tmp_path, fake, resolver=None):
    store = DocGenStore(tmp_path / "docgen.db")
    kwargs = {"store": store, "model_factory": lambda uid: fake.generate}
    if resolver is not None:
        kwargs["target_resolver"] = resolver
    return DocGenService(**kwargs)


def _project(service, services=("ILS",)):
    return service.create_project(USER, "Daniel Reyes — ILS renewal",
                                  list(services))


def _add_material(service, project):
    prev = service.add_input(
        USER, project["id"], filename="daniel-prev-isp.txt",
        input_type="prev-isp", period="2025", source="previous plan",
        text=PREV_ISP)
    obs = service.add_input(
        USER, project["id"], filename="october-notes.txt",
        input_type="observations", period="October 2026",
        source="session notes", text=OBSERVATIONS)
    return prev, obs


def _canonical_with_goals(service, project):
    """Canonical scaffold + a two-category, three-goal skeleton.
    Returns (header_index, [goal indices])."""
    service.scaffold_draft(USER, project["id"], "ILS", canonical=True)
    service.add_goal(USER, project["id"], "ILS",
                     "Community Access", "Independent Bus Travel")
    service.add_goal(USER, project["id"], "ILS",
                     "Community Access", "Market Shopping")
    service.add_goal(USER, project["id"], "ILS",
                     "Social Participation", "Library Group Visits")
    return 0, [1, 2, 3]


def _populate_goal_by_hand(service, project, index, suffix=""):
    service.edit_element(USER, project["id"], "ILS", index, "goal",
                         text=f"Goal statement {index}{suffix} about "
                              f"bus travel and the travel card.")
    service.edit_element(USER, project["id"], "ILS", index, "baseline",
                         text=f"Baseline {index}{suffix}: taps the "
                              f"travel card unprompted on the bus.")
    service.edit_element(USER, project["id"], "ILS", index, "indicators",
                         lines=[f"Indicator {index}{suffix} one.",
                                f"Indicator {index}{suffix} two."])


def _standing(service, project, svc="ILS"):
    summary = service.list_projects(USER)[0]["drafts"][svc]
    return summary["review_current"]


# -- Item 1: canonical scaffold -------------------------------------------------

def test_canonical_scaffold_zero_inputs_no_inference(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=cloud_resolver)
    project = _project(service)
    view = service.scaffold_draft(USER, project["id"], "ILS", canonical=True)
    assert view["scaffolded"] is True
    assert len(view["sections"]) == 1
    header = view["sections"][0]
    assert header["kind"] == "header"
    assert all(v == "" for v in header["header_fields"].values())
    assert set(header["header_fields"]) == set(populate.HEADER_FIELD_KEYS)
    # GATE: zero model calls, zero dispatch resolutions.
    assert fake.prompts == []
    assert service.store.list_dispatch_resolutions(project["id"]) == []


def test_header_fields_editable_stored_washed_restored_in_view(
        tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    service.scaffold_draft(USER, project["id"], "ILS", canonical=True)
    view = service.edit_header(USER, project["id"], "ILS", {
        "name": "Daniel Reyes", "uci": "1234567", "age": "31"})
    fields = view["sections"][0]["header_fields"]
    assert fields["name"] == "Daniel Reyes"  # restored in his own view
    stored = service.store.get_draft(project["id"], "ILS")
    raw = stored["sections"][0]["header_fields"]["name"]
    assert "Daniel Reyes" not in raw  # stored washed, never unwashed
    assert "[[WASH_REF" in raw
    with pytest.raises(DocGenError):
        service.edit_header(USER, project["id"], "ILS", {"bogus": "x"})


# -- Item 2: structure operations -------------------------------------------------

def test_structure_ops_leave_unaddressed_blocks_byte_identical(
        tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    _canonical_with_goals(service, project)
    _populate_goal_by_hand(service, project, 1)
    _populate_goal_by_hand(service, project, 2)
    _populate_goal_by_hand(service, project, 3)
    before = service.store.get_draft(project["id"], "ILS")["sections"]
    # Reorder: goal 3 to the front of the goals.
    service.move_goal(USER, project["id"], "ILS", 3, 1)
    after = service.store.get_draft(project["id"], "ILS")["sections"]
    assert [b.get("goal_title") for b in after[1:]] == [
        "Library Group Visits", "Independent Bus Travel",
        "Market Shopping"]
    by_title_before = {b["goal_title"]: b for b in before[1:]}
    for block in after[1:]:
        assert block == by_title_before[block["goal_title"]]
    # Rename a category: only the category labels change.
    service.rename_category(USER, project["id"], "ILS",
                            "Community Access", "Getting Around")
    renamed = service.store.get_draft(project["id"], "ILS")["sections"]
    cats = {b["goal_title"]: b["category"] for b in renamed[1:]}
    assert cats["Independent Bus Travel"] == "Getting Around"
    assert cats["Library Group Visits"] == "Social Participation"
    # Remove one goal: the others are byte-identical.
    keep = [b for b in renamed if b.get("goal_title") != "Market Shopping"]
    service.remove_goal(USER, project["id"], "ILS", 3)
    final = service.store.get_draft(project["id"], "ILS")["sections"]
    assert final == keep


def test_goal_numbering_is_render_time_and_continuous(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    _canonical_with_goals(service, project)
    for idx in (1, 2, 3):
        _populate_goal_by_hand(service, project, idx)
    stored = service.store.get_draft(project["id"], "ILS")
    md = populate.render_canonical("ILS", stored["sections"])
    assert "### Goal 1: Independent Bus Travel" in md
    assert "### Goal 2: Market Shopping" in md
    # Numbering runs continuously across the category boundary.
    assert "### Goal 3: Library Group Visits" in md
    assert md.index("## Community Access") < md.index("### Goal 1")
    assert md.index("### Goal 2") < md.index("## Social Participation")
    # After a reorder the numbers follow position, not storage.
    service.move_goal(USER, project["id"], "ILS", 3, 1)
    stored = service.store.get_draft(project["id"], "ILS")
    md = populate.render_canonical("ILS", stored["sections"])
    assert "### Goal 1: Library Group Visits" in md
    assert "### Goal 3: Market Shopping" in md


# -- Item 4 + 3: canonical population and element protection -----------------------

def test_canonical_population_fills_elements_distinctly(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _add_material(service, project)
    _canonical_with_goals(service, project)
    view = service.generate(USER, project["id"], "ILS")
    block = next(b for b in view["sections"]
                 if b.get("goal_title") == "Independent Bus Travel")
    assert block["goal_text"].startswith("Ride the bus to the library")
    assert "travel card unprompted" in block["baseline_text"]
    assert block["indicators"] == [
        "Taps the travel card without prompting on most rides.",
        "Leads the way to the bus stop."]
    assert block["status"] == "complete"
    assert block["generation"]["canonical_population"] is True


def test_canonical_population_invents_nothing_without_basis(
        tmp_path, fake):
    empty = GoalModel(goal_reply="INSUFFICIENT")
    service = _service(tmp_path, empty, resolver=local_resolver)
    project = _project(service)
    _add_material(service, project)
    _canonical_with_goals(service, project)
    view = service.generate(USER, project["id"], "ILS")
    block = next(b for b in view["sections"]
                 if b.get("goal_title") == "Independent Bus Travel")
    assert block["goal_text"] == "" and block["baseline_text"] == ""
    assert block["indicators"] == []
    assert block["status"] == "incomplete"
    assert block["to_establish"]


def test_parse_goal_elements_bare_refusal_reply_yields_no_content():
    # The degenerate reply observed live 2026-12-11 (verification
    # Finding 3): tagged lines whose values are the bare word "NO"
    # are a refusal, not content — exactly as INSUFFICIENT is.
    parsed = populate.parse_goal_elements(
        "[GOAL] NO\n[BASELINE] NO\n[INDICATOR] NO")
    assert parsed == {"title": [], "goal": [], "baseline": [],
                      "indicators": []}
    parsed = populate.parse_goal_elements(
        "[BASELINE] None\n[INDICATOR] N/A\n[GOAL] No.")
    assert parsed == {"title": [], "goal": [], "baseline": [],
                      "indicators": []}


def test_parse_goal_elements_mixed_reply_keeps_real_elements():
    parsed = populate.parse_goal_elements(
        "[GOAL] Ride the bus to the library twice a week.\n"
        "[BASELINE] NO\n"
        "[BASELINE] Rides with a travel card unprompted.\n"
        "[INDICATOR] NONE\n"
        "[INDICATOR] Taps the travel card without prompting.")
    assert parsed["goal"] == ["Ride the bus to the library twice a week."]
    assert parsed["baseline"] == ["Rides with a travel card unprompted."]
    assert parsed["indicators"] == ["Taps the travel card without prompting."]


def test_parse_goal_elements_short_factual_sentence_is_kept():
    # A sentence that merely contains a negation word is content:
    # only a value that is nothing but the bare token is dropped.
    parsed = populate.parse_goal_elements("[BASELINE] None observed")
    assert parsed["baseline"] == ["None observed"]


def test_canonical_population_bare_refusal_reply_invents_nothing(
        tmp_path, fake):
    refusal = GoalModel(
        goal_reply="[GOAL] NO\n[BASELINE] NO\n[INDICATOR] NO")
    service = _service(tmp_path, refusal, resolver=local_resolver)
    project = _project(service)
    _add_material(service, project)
    _canonical_with_goals(service, project)
    view = service.generate(USER, project["id"], "ILS")
    block = next(b for b in view["sections"]
                 if b.get("goal_title") == "Independent Bus Travel")
    assert block["goal_text"] == "" and block["baseline_text"] == ""
    assert block["indicators"] == []
    assert block["status"] == "incomplete"
    assert block["to_establish"]


def test_completed_block_preserved_on_regeneration(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _add_material(service, project)
    _canonical_with_goals(service, project)
    service.generate(USER, project["id"], "ILS")
    before = service.store.get_draft(project["id"], "ILS")["sections"]
    calls_before = len(fake.prompts)
    service.generate(USER, project["id"], "ILS")
    after = service.store.get_draft(project["id"], "ILS")["sections"]
    # Complete blocks are carried byte-identical and never re-sent.
    assert after == before
    assert len(fake.prompts) == calls_before


def test_authored_element_survives_regeneration(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _add_material(service, project)
    _canonical_with_goals(service, project)
    hand = "Hand-written goal: ride the bus to the library weekly."
    service.edit_element(USER, project["id"], "ILS", 1, "goal", text=hand)
    view = service.generate(USER, project["id"], "ILS")
    block = view["sections"][1]
    assert block["goal_text"] == hand  # byte-identical
    assert block["authored"]["goal"] is True
    # The unprotected elements populated around it.
    assert "travel card unprompted" in block["baseline_text"]
    assert block["indicators"]


# -- Item 5: assessment-pending baseline -------------------------------------------

def test_assessment_pending_baseline_exports_as_prose(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    _canonical_with_goals(service, project)
    statement = ("Current independence in bus travel remains to be "
                 "assessed; coach support needs will be identified.")
    service.edit_element(USER, project["id"], "ILS", 1, "goal",
                         text="Ride the bus to the library weekly.")
    service.edit_element(USER, project["id"], "ILS", 1, "baseline",
                         text=statement, baseline_pending=True)
    service.edit_element(USER, project["id"], "ILS", 1, "indicators",
                         lines=["Boards the bus at the usual stop."])
    stored = service.store.get_draft(project["id"], "ILS")
    block = stored["sections"][1]
    assert block["baseline_pending"] is True
    # The working view still names the outstanding assessment...
    assert any("assessment-pending" in item
               for item in block["to_establish"])
    # ...while the canonical export renders it as ordinary prose.
    _name, content, _mt = service.export_document(
        USER, project["id"], "ILS", "canonical-md")
    assert f"Baseline: {statement}" in content
    for apparatus in ("INCOMPLETE", "To establish",
                      "Consultation questions", "Inputs used",
                      "WORKING DRAFT", "How to read this draft"):
        assert apparatus not in content


# -- Item 7: canonical export --------------------------------------------------------

def test_canonical_export_is_the_professional_document_only(
        tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    _canonical_with_goals(service, project)
    service.edit_header(USER, project["id"], "ILS", {
        "uci": "1234567", "name": "Daniel Reyes", "dob": "03/04/1995",
        "age": "31", "email": "family@example.org",
        "phone": "831-555-0100", "parents": "Ana Reyes",
        "address": "12 Ocean Ave", "service_coordinator": "Sam Ortiz",
        "service_coordinator_email": "sam@example.org"})
    for idx in (1, 2, 3):
        _populate_goal_by_hand(service, project, idx)
    _name, content, _mt = service.export_document(
        USER, project["id"], "ILS", "canonical-md")
    # The letterhead opens the document (founder direction
    # 2026-12-11 20:52 PT): this header carries no Conserved / Date
    # written values, so the logo line stands first, above Program.
    assert content.startswith(
        populate.cali_project_logo_line()
        + "\nProgram ILS\nUCI # 1234567")
    assert "Name Daniel Reyes  D.O.B 03/04/1995  Age 31" in content
    assert "Service Coordinator Sam Ortiz" in content
    assert "ILS Goals" in content
    assert "### Goal 3: Library Group Visits" in content
    assert "Progress Indicators:" in content
    for apparatus in ("INCOMPLETE", "To establish",
                      "Consultation questions", "Inputs used",
                      "WORKING DRAFT", "How to read this draft",
                      "ESTABLISHED", "PRELIMINARY"):
        assert apparatus not in content
    _n2, html, _m2 = service.export_document(
        USER, project["id"], "ILS", "canonical-html")
    assert "Goal 1: Independent Bus Travel" in html
    # The legacy working-draft export remains a separate artifact.
    _n3, legacy, _m3 = service.export_document(
        USER, project["id"], "ILS", "md")
    assert "WORKING DRAFT" in legacy


# -- Item 0: review standing ---------------------------------------------------------

def test_review_standing_canonical_lifecycle(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    _canonical_with_goals(service, project)
    for idx in (1, 2, 3):
        _populate_goal_by_hand(service, project, idx)
    view = service.mark_reviewed(USER, project["id"], "ILS")
    latest = (view["reviewed_at"], view["reviewed_by"])
    assert view["review_current"] is True
    assert _standing(service, project) is True

    def assert_attestation_kept():
        # Gate (c): no content path ever modifies the attestation —
        # it must still equal the most recent mark-reviewed record.
        stored = service.store.get_draft(project["id"], "ILS")
        assert (stored["reviewed_at"], stored["reviewed_by"]) == latest

    def re_attest():
        nonlocal latest
        view = service.mark_reviewed(USER, project["id"], "ILS")
        latest = (view["reviewed_at"], view["reviewed_by"])
        assert _standing(service, project) is True

    # (a) substantive changes lose standing, attestation preserved.
    service.edit_element(USER, project["id"], "ILS", 1, "indicators",
                         lines=["Indicator 1 one.", "Indicator 1 CHANGED."])
    assert _standing(service, project) is False
    assert_attestation_kept()
    re_attest()
    service.move_goal(USER, project["id"], "ILS", 3, 1)  # reorder
    assert _standing(service, project) is False
    assert_attestation_kept()
    re_attest()
    service.rename_category(USER, project["id"], "ILS",
                            "Community Access", "Getting Around")
    assert _standing(service, project) is False
    assert_attestation_kept()
    re_attest()
    service.edit_header(USER, project["id"], "ILS", {"phone": "831-555-0199"})
    assert _standing(service, project) is False
    assert_attestation_kept()

    # (b) excluded-material changes keep standing.
    re_attest()
    _prev, obs = _add_material(service, project)
    assert _standing(service, project) is True  # an added input
    service.set_selection_overrides(USER, project["id"], "ILS", 1,
                                    [obs["id"]], [])
    assert _standing(service, project) is True  # overrides are excluded
    calls = len(fake.prompts)
    service.generate(USER, project["id"], "ILS")  # all blocks complete:
    assert _standing(service, project) is True  # byte-identical carry
    assert len(fake.prompts) == calls


def test_review_standing_legacy_model(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    service.scaffold_draft(USER, project["id"], "ILS")
    service.edit_section(USER, project["id"], "ILS", 0,
                         "Daniel Reyes lives with his sister.")
    view = service.mark_reviewed(USER, project["id"], "ILS")
    assert view["review_current"] is True
    # A selection-override save rewrites the record without changing
    # substantive content: standing is KEPT.
    _prev, obs = _add_material(service, project)
    service.set_selection_overrides(USER, project["id"], "ILS", 0,
                                    [obs["id"]], [])
    stored = service.store.get_draft(project["id"], "ILS")
    assert stored["reviewed_at"] == view["reviewed_at"]
    assert service._review_current(project["id"], stored) is True
    # A substantive edit loses it; the attestation itself stands.
    service.edit_section(USER, project["id"], "ILS", 0,
                         "Daniel Reyes lives with his sister in Aptos.")
    stored = service.store.get_draft(project["id"], "ILS")
    assert stored["reviewed_at"] == view["reviewed_at"]
    assert service._review_current(project["id"], stored) is False
    # Re-attestation restores standing for the new revision.
    view = service.mark_reviewed(USER, project["id"], "ILS")
    assert view["review_current"] is True


def test_fingerprint_ignores_manifest_and_generation_records():
    block = populate.new_goal_block("Cat", "Title")
    block["goal_text"] = "Outcome."
    sections = [populate.new_header_block(), block]
    base = populate.substantive_fingerprint(sections)
    block["selection"] = {"historical": [{"input_id": "x"}], "current": []}
    block["generation"] = {"error": "boom"}
    block["status"] = "complete"
    block["to_establish"] = ["anything"]
    assert populate.substantive_fingerprint(sections) == base
    block["indicators"] = ["One."]
    assert populate.substantive_fingerprint(sections) != base


# -- Item 6: discussion proposals ------------------------------------------------------

def test_discussion_proposals_require_acceptance(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _add_material(service, project)
    _canonical_with_goals(service, project)
    before = service.store.get_draft(project["id"], "ILS")
    result = service.discuss(USER, project["id"], "What can we fill in?")
    proposals = result["proposals"]
    assert len(proposals) == 2
    assert "```proposal" not in result["reply"]
    # GATE: an unaccepted proposal changes no stored byte.
    after = service.store.get_draft(project["id"], "ILS")
    assert after["sections"] == before["sections"]
    # Accept the header proposal: the value lands, through the same
    # wash-and-store path as the founder's own edit.
    header_prop = next(p for p in proposals if p["target"] == "header")
    view = service.apply_proposal(USER, project["id"], "ILS", header_prop)
    assert view["sections"][0]["header_fields"]["email"] == \
        "family@example.org"
    # Accept the goal proposal: stored washed, attributed, protected.
    goal_prop = next(p for p in proposals if p["target"] == "goal")
    view = service.apply_proposal(USER, project["id"], "ILS", goal_prop)
    block = view["sections"][1]
    assert "travel card unprompted" in block["baseline_text"]
    stored = service.store.get_draft(project["id"], "ILS")
    raw = stored["sections"][1]
    assert raw["proposal_applied"]["baseline"] is True
    assert "Daniel Reyes" not in raw["baseline_text"]  # stored washed
    # ...and generation does not overwrite the applied element.
    view = service.generate(USER, project["id"], "ILS")
    block = next(b for b in view["sections"]
                 if b.get("goal_title") == "Independent Bus Travel")
    assert "travel card unprompted" in block["baseline_text"]


def test_discussion_context_includes_draft_content(tmp_path, fake):
    service = _service(tmp_path, fake, resolver=local_resolver)
    project = _project(service)
    _canonical_with_goals(service, project)
    service.edit_element(USER, project["id"], "ILS", 1, "goal",
                         text="A distinctive hand-written goal statement.")
    service.discuss(USER, project["id"], "What remains?")
    discussion_prompts = [p for p in fake.prompts
                          if "document-preparation assistant" in p]
    assert discussion_prompts
    assert any("A distinctive hand-written goal statement."
               in p for p in discussion_prompts)
    assert any("Goal 1 [Community Access] Independent Bus Travel"
               in p for p in discussion_prompts)


# -- Item 8: archive-and-supersede -------------------------------------------------------

def test_supersede_archives_legacy_byte_identical(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    _prev, _obs = _add_material(service, project)
    service.discuss(USER, project["id"], "Daniel Reyes enjoys swimming.")
    service.scaffold_draft(USER, project["id"], "ILS")
    service.edit_section(USER, project["id"], "ILS", 0,
                         "Daniel Reyes lives with his sister and "
                         "enjoys swimming.")
    _n, before_export, _m = service.export_document(
        USER, project["id"], "ILS", "md")
    inputs_before = service.store.list_inputs(project["id"])
    messages_before = service.store.list_messages(project["id"])
    origin_before = service.store.get_draft(project["id"], "ILS")["origin"]
    view = service.supersede_draft(USER, project["id"], "ILS")
    # The canonical document is now the working draft...
    assert populate.is_canonical(view["sections"])
    assert len(view["sections"]) == 1
    assert view["sections"][0]["kind"] == "header"
    # ...the legacy draft is preserved on the same record, with the
    # origin it carried at the moment of supersession...
    assert view["archived"] is not None
    assert view["archived"]["origin"] == origin_before
    # ...and renders byte-identical to its pre-supersession export.
    _n2, archived_export, _m2 = service.export_document(
        USER, project["id"], "ILS", "archived-md")
    assert archived_export == before_export
    # The packet is unchanged: no material re-uploaded, no history lost.
    assert service.store.list_inputs(project["id"]) == inputs_before
    assert service.store.list_messages(project["id"]) == messages_before
    # Superseding again is refused: the working draft is canonical,
    # and the archive is never overwritten.
    with pytest.raises(DocGenError):
        service.supersede_draft(USER, project["id"], "ILS")
    # The canonical export now serves the working document.
    _n3, content, _m3 = service.export_document(
        USER, project["id"], "ILS", "canonical-md")
    assert content.startswith(
        populate.cali_project_logo_line() + "\nProgram ILS")


# -- Item 0 clarification: identifier corrections + supersession standing --------

def _correct_stored_map_original(store, project_id, old, new):
    """Simulate a value-level correction to a stored token map: the
    map row's recorded original changes while every washed text in
    the draft stays byte-identical. (The store itself rewrites map
    rows in place for its encryption migration, so map rows are
    mutable in-system; no service path performs value corrections
    today.) Returns True when a matching entry was corrected."""
    from local_ai.isp_docgen.store import _encrypt_map_payload
    corrected = False
    with store._lock:
        rows = store._conn.execute(
            "SELECT id, map_json FROM token_maps WHERE project_id = ?",
            (project_id,)).fetchall()
        for row in rows:
            data = store._decode_map_row(row["id"], row["map_json"])
            changed = False
            for entry in data.get("entries", []):
                if entry.get("original") == old:
                    entry["original"] = new
                    entry["occurrences"] = [
                        new if o == old else o
                        for o in entry.get("occurrences", [])]
                    changed = True
            if changed:
                store._conn.execute(
                    "UPDATE token_maps SET map_json = ? WHERE id = ?",
                    (_encrypt_map_payload(data), row["id"]))
                corrected = True
        store._conn.commit()
    return corrected


def test_identifier_correction_in_token_map_moves_standing(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    _canonical_with_goals(service, project)
    service.edit_header(USER, project["id"], "ILS",
                        {"name": "Daniel Reyes", "uci": "1234567"})
    for idx in (1, 2, 3):
        _populate_goal_by_hand(service, project, idx)
    view = service.mark_reviewed(USER, project["id"], "ILS")
    assert view["review_current"] is True
    washed_before = service.store.get_draft(project["id"], "ILS")["sections"]
    # Correct the identifier's underlying value in the stored map.
    # The washed draft does not change by a single byte...
    assert _correct_stored_map_original(
        service.store, project["id"], "Daniel Reyes", "Daniel Reyes-Smith")
    washed_after = service.store.get_draft(project["id"], "ILS")["sections"]
    assert washed_after == washed_before
    # ...the founder's restored view reflects the correction...
    view = service.get_draft(USER, project["id"], "ILS")
    assert view["sections"][0]["header_fields"]["name"] == \
        "Daniel Reyes-Smith"
    # ...and review standing is LOST: the attestation no longer
    # covers the document as it now stands. The attestation itself
    # is preserved untouched.
    assert view["review_current"] is False
    assert view["reviewed_at"] is not None
    assert _standing(service, project) is False


def test_superseded_reviewed_legacy_draft_does_not_stand_reviewed(
        tmp_path, fake):
    service = _service(tmp_path, fake)
    project = _project(service)
    service.scaffold_draft(USER, project["id"], "ILS")
    service.edit_section(USER, project["id"], "ILS", 0,
                         "Daniel Reyes lives with his sister and "
                         "enjoys swimming.")
    view = service.mark_reviewed(USER, project["id"], "ILS")
    assert view["review_current"] is True
    attested_at = view["reviewed_at"]
    # Supersede WITHOUT any re-marking: the attestation is preserved
    # as history on the record...
    view = service.supersede_draft(USER, project["id"], "ILS")
    assert view["reviewed_at"] == attested_at
    assert view["archived"] is not None
    # ...but standing over the NEW canonical content is derived as
    # changed — the canonical document does not read as reviewed.
    assert view["review_current"] is False
    assert _standing(service, project) is False
    stored = service.store.get_draft(project["id"], "ILS")
    assert stored["reviewed_at"] == attested_at
    assert service._review_current(project["id"], stored) is False
