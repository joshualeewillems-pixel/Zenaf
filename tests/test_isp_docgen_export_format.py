"""Delivered-document format conformance (founder exemplar
2026-12-11 20:31 PT: "The system needs to deliver a document that's
in this format" — superseding the Dec-10 canonical direction where
the two differ).

Pins, on SYNTHETIC material only:

- The canonical export's full structure: header field set and order
  (Program; UCI #; Name/D.O.B/Age on one line; Email; Phone; Mother
  and Father; Address:; Service Coordinator; coordinator Email: on
  its own line), the "[Program] Goals" heading, category headings,
  goals numbered CONTINUOUSLY across categories, each goal headed
  "Goal N: <Title>" and rendered Goal: / Baseline: /
  Progress Indicators: with indicators one per line — for TDS and
  for ILS.
- The goal TITLE as a first-class part of the goal: proposed by
  population (a [TITLE] line in a population reply lands, under the
  same no-invention and bare-refusal discipline as the elements),
  never proposed over an existing or founder-authored title, and
  preserved byte-identical through regeneration (the #649 standard).
- An untitled goal renders its heading as "Goal N" — no dangling
  colon — while the missing title is named in the working
  environment's to-establish list.
"""
from __future__ import annotations

import pytest

from local_ai.isp_docgen import populate
from local_ai.isp_docgen.dispatch import DispatchTarget
from local_ai.isp_docgen.service import DocGenService
from local_ai.isp_docgen.store import DocGenStore


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet (the
    test_isp_docgen_canonical.py pattern), for environments where
    the real package is not installed."""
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

OBSERVATIONS = """Session notes, October 2026. Daniel Reyes tapped his travel card unprompted on the bus to the library in two sessions. He carried his own list at the market and led the way to the bus stop.
"""

TITLE_REPLY = """[TITLE] Independent Bus Travel
[GOAL] Ride the bus to the library with verbal prompts only.
[BASELINE] Tapped his travel card unprompted on the bus to the library in two sessions and carried his own list at the market.
[INDICATOR] Taps the travel card without prompting on most rides.
[INDICATOR] Leads the way to the bus stop."""


class StubModel:
    """Answers canonical goal prompts with a configurable tagged
    reply; everything else is INSUFFICIENT."""

    def __init__(self, goal_reply: str = TITLE_REPLY):
        self.prompts: list[str] = []
        self.goal_reply = goal_reply

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "elements of this goal" in prompt:
            return self.goal_reply
        return "INSUFFICIENT"


def local_resolver(user_id: str) -> DispatchTarget:
    return DispatchTarget(provider="ollama", model="qwen-test",
                          tier="local")


def _service(tmp_path, model):
    store = DocGenStore(tmp_path / "docgen.db")
    return DocGenService(
        store=store, model_factory=lambda uid: model.generate,
        target_resolver=local_resolver)


def _nonblank(md: str) -> list:
    return [ln for ln in md.splitlines() if ln.strip()]


# -- the delivered structure -----------------------------------------------------

HEADER = {
    "uci": "1234567", "name": "Daniel Reyes", "dob": "03/04/1995",
    "age": "31", "email": "family@example.org",
    "phone": "831-555-0100", "parents": "Ana and Tomas Reyes",
    "address": "12 Ocean Ave, Santa Cruz, CA 95062",
    "service_coordinator": "Sam Ortiz",
    "service_coordinator_email": "sam@sarc.example",
}

GOALS = [
    ("Social & Emotional Development Goals", "Reciprocal Conversation",
     "Develop the ability to participate in balanced, two-way "
     "conversations.",
     "Currently tends to redirect conversations toward preferred "
     "interests.",
     ["Ask peers at least two questions about their interests.",
      "Participate in conversations about nonpreferred topics for "
      "3-5 minutes."]),
    ("Social & Emotional Development Goals", "Social Awareness",
     "Increase awareness that healthy relationships involve mutual "
     "respect.",
     "Currently requires support recognising that peers may have "
     "different interests.",
     ["Identify another person's preferences during shared "
      "activities."]),
    ("Volunteer & Employment Goals", "Securing a Volunteer Opportunity",
     "Identify and secure a meaningful volunteer opportunity.",
     "Currently does not have a volunteer position but has "
     "participated in volunteer opportunities in the past.",
     ["Explore volunteer opportunities that align with personal "
      "interests."]),
]


def _build_document(service, project, svc):
    service.scaffold_draft(USER, project["id"], svc, canonical=True)
    service.edit_header(USER, project["id"], svc, HEADER)
    for i, (cat, title, goal, baseline, indicators) in enumerate(GOALS):
        service.add_goal(USER, project["id"], svc, cat, title)
        idx = i + 1
        service.edit_element(USER, project["id"], svc, idx, "goal",
                             text=goal)
        service.edit_element(USER, project["id"], svc, idx, "baseline",
                             text=baseline)
        service.edit_element(USER, project["id"], svc, idx,
                             "indicators", lines=indicators)


def _expected_lines(svc):
    lines = [
        # The letterhead logo opens the delivered document
        # (founder direction 2026-12-11 20:52 PT); this header
        # carries no Conserved / Date written values.
        populate.cali_project_logo_line(),
        f"Program {svc}",
        "UCI # 1234567",
        "Name Daniel Reyes  D.O.B 03/04/1995  Age 31",
        "Email family@example.org",
        "Phone 831-555-0100",
        "Mother and Father Ana and Tomas Reyes",
        "Address: 12 Ocean Ave, Santa Cruz, CA 95062",
        "Service Coordinator Sam Ortiz",
        "Email: sam@sarc.example",
        f"{svc} Goals",
    ]
    number = 0
    current = None
    for cat, title, goal, baseline, indicators in GOALS:
        number += 1
        if cat != current:
            current = cat
            lines.append(f"## {cat}")
        lines.append(f"### Goal {number}: {title}")
        lines.append(f"Goal: {goal}")
        lines.append(f"Baseline: {baseline}")
        lines.append("Progress Indicators:")
        lines.extend(indicators)
    return lines


@pytest.mark.parametrize("svc", ["TDS", "ILS"])
def test_export_matches_exemplar_structure(tmp_path, svc):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, f"Synthetic — {svc}",
                                     [svc])
    _build_document(service, project, svc)
    _name, content, _mt = service.export_document(
        USER, project["id"], svc, "canonical-md")
    assert _nonblank(content) == _expected_lines(svc)
    # Numbering is continuous across the category boundary.
    assert "### Goal 3: Securing a Volunteer Opportunity" in content
    # No working-environment apparatus in the delivered document.
    for apparatus in ("INCOMPLETE", "To establish", "WORKING DRAFT",
                      "Inputs used", "ESTABLISHED", "PRELIMINARY"):
        assert apparatus not in content


def test_export_header_absent_fields_render_nothing(tmp_path):
    service = _service(tmp_path, StubModel())
    project = service.create_project(USER, "Synthetic — sparse",
                                     ["TDS"])
    service.scaffold_draft(USER, project["id"], "TDS", canonical=True)
    service.edit_header(USER, project["id"], "TDS",
                        {"uci": "1234567", "name": "Daniel Reyes"})
    _name, content, _mt = service.export_document(
        USER, project["id"], "TDS", "canonical-md")
    assert _nonblank(content) == [
        populate.cali_project_logo_line(),
        "Program TDS", "UCI # 1234567", "Name Daniel Reyes",
        "TDS Goals"]
    for absent in ("D.O.B", "Age", "Mother and Father", "Address:",
                   "Service Coordinator", "Email"):
        assert absent not in content


def test_untitled_goal_heading_has_no_dangling_colon():
    header = populate.new_header_block()
    block = populate.new_goal_block("Community Access", "")
    block["goal_text"] = "Ride the bus to the library weekly."
    md = populate.render_canonical("TDS", [header, block])
    assert "### Goal 1\n" in md
    assert "Goal 1:" not in md
    # ...and the working environment names the gap.
    assert any("title" in item.lower()
               for item in populate.canonical_to_establish(block))


# -- the title as a first-class part of the goal --------------------------------

def _chunks():
    entry = {"input_id": "in-1", "input_type": "observations",
             "period": "October 2026", "historical": False,
             "washed_text": OBSERVATIONS}
    return populate.build_material_with_sources([entry])


def test_population_proposes_title_for_untitled_goal():
    chunks, prev_sections, prev_sources = _chunks()
    block = populate.new_goal_block("Community Access", "")
    out = populate.prepare_goal_block(
        "TDS", block, prev_sections, chunks,
        lambda prompt: TITLE_REPLY, prev_sources=prev_sources)
    assert out["goal_title"] == "Independent Bus Travel"
    assert out["title"] == "Independent Bus Travel"
    assert out["goal_text"].startswith("Ride the bus to the library")


def test_population_never_proposes_over_an_existing_title():
    chunks, prev_sections, prev_sources = _chunks()
    block = populate.new_goal_block("Community Access",
                                    "Founder's Own Title")
    block["baseline_text"] = ""  # leave work for the call to do
    reply = TITLE_REPLY.replace("Independent Bus Travel",
                                "A Different Title")
    out = populate.prepare_goal_block(
        "TDS", block, prev_sections, chunks, lambda prompt: reply,
        prev_sources=prev_sources)
    assert out["goal_title"] == "Founder's Own Title"


def test_population_respects_authored_title_flag():
    chunks, prev_sections, prev_sources = _chunks()
    block = populate.new_goal_block("Community Access", "")
    block["authored"]["title"] = True  # founder's hand has been here
    out = populate.prepare_goal_block(
        "TDS", block, prev_sections, chunks,
        lambda prompt: TITLE_REPLY, prev_sources=prev_sources)
    assert out["goal_title"] == ""
    # The elements themselves still populate.
    assert out["goal_text"].startswith("Ride the bus to the library")


def test_title_bare_refusal_is_no_content():
    parsed = populate.parse_goal_elements(
        "[TITLE] None\n[GOAL] Ride the bus to the library weekly.")
    assert parsed["title"] == []
    assert parsed["goal"] == ["Ride the bus to the library weekly."]


def test_title_preserved_through_regeneration():
    chunks, prev_sections, prev_sources = _chunks()
    block = populate.new_goal_block("Community Access",
                                    "Independent Bus Travel")
    block["goal_text"] = "Ride the bus to the library weekly."
    # Baseline is the only open element; the retry's reply carries a
    # DIFFERENT title — the stored title must not move.
    reply = ("[TITLE] Renamed By The Model\n"
             "[BASELINE] Tapped his travel card unprompted on the bus "
             "to the library in two sessions.")
    out = populate.prepare_goal_block(
        "TDS", block, prev_sections, chunks, lambda prompt: reply,
        prev_sources=prev_sources)
    assert out["goal_title"] == "Independent Bus Travel"
    assert "travel card unprompted" in out["baseline_text"]


def test_service_generation_populates_and_preserves_title(tmp_path):
    model = StubModel()
    service = _service(tmp_path, model)
    project = service.create_project(USER, "Synthetic — title",
                                     ["TDS"])
    service.add_input(USER, project["id"],
                      filename="october-notes.txt",
                      input_type="observations",
                      period="October 2026", source="session notes",
                      text=OBSERVATIONS)
    service.scaffold_draft(USER, project["id"], "TDS", canonical=True)
    # A pre-existing untitled block (the shape population must serve:
    # no founder title, no title provenance).
    draft = service.store.get_draft(project["id"], "TDS")
    block = populate.new_goal_block("Community Access", "")
    block["selection"] = populate.goal_block_selection(
        block, {}, [])
    populate.refresh_canonical_block(block)
    service.store.save_draft(
        project["id"], "TDS",
        sections=draft["sections"] + [block],
        questions=draft["questions"], origin=draft["origin"],
        restrictions_json=draft.get("restrictions_json") or "",
        resolution_json="")
    view = service.generate(USER, project["id"], "TDS")
    stored = next(b for b in view["sections"]
                  if b.get("kind") == "goal")
    assert stored["goal_title"] == "Independent Bus Travel"
    # Regeneration with a different proposed title changes nothing.
    model.goal_reply = TITLE_REPLY.replace(
        "Independent Bus Travel", "Renamed By The Model")
    view = service.regenerate_section(USER, project["id"], "TDS", 1)
    stored = next(b for b in view["sections"]
                  if b.get("kind") == "goal")
    assert stored["goal_title"] == "Independent Bus Travel"
    _name, content, _mt = service.export_document(
        USER, project["id"], "TDS", "canonical-md")
    assert "### Goal 1: Independent Bus Travel" in content


def test_title_is_substantive_for_review_standing():
    def doc(title):
        header = populate.new_header_block()
        block = populate.new_goal_block("Community Access", title)
        block["goal_text"] = "Ride the bus to the library weekly."
        return [header, block]
    assert (populate.substantive_fingerprint(doc("Bus Travel"))
            != populate.substantive_fingerprint(doc("Library Trips")))
