"""Project-scoped identity linking (founder direction 2026-12-11;
subject scoping per founder ruling 2026-12-11 16:48 PT).

The live problem these gates pin: one person's header form
("ROVEGNO, JACOB"), narrative form ("Jacob") and full form ("Jacob
Rovegno") wash to DISTINCT person tokens across a project's inputs,
so the discussion assistant — correctly, per its rules — declines
to treat them as one person and the canonical header cannot be
populated. The washer's discipline is NOT changed by this build
(each form keeps its own token; each occurrence restores in its own
expression). What is built is the founder-confirmed link layer:

- SUBJECT SCOPING (2026-12-11 16:48 PT): only the person the
  document is ABOUT gets an identity card. The subject is
  determined deterministically from a plan document's header name
  field (the IPP/ISP header block); candidate generation is
  scoped to that person's fragment forms only. Every other person
  stays washed tokens — no candidate, no card, no link record,
  no restored name in the names surface — and the header fill and
  the discussion equivalence can only ever use the SUBJECT link;
- candidate detection is deterministic and local, and proposes a
  link only when the match is unambiguous within the project;
- an unconfirmed candidate changes NOTHING (today's behaviour);
- a confirmed link is a durable project record holding token
  references only (no name is stored), and has exactly three
  effects: the canonical header's name field may be populated with
  the canonical name, the discussion context states the
  equivalence in token terms, and restored views/exports render
  the canonical name in the header;
- a dismissal is permanent for the project;
- the records are project data for erasure: per-project deletion
  and the account erasure classification cover them, counts only
  in the receipt.

ALL fixtures SYNTHETIC (canary surname ROVEGNO / given JACOB).
"""
from __future__ import annotations

import sqlite3

import pytest

from local_ai.identity.store import IdentityStore
from local_ai.isp_docgen import identity_links as idlinks
from local_ai.isp_docgen.dispatch import DispatchTarget
from local_ai.isp_docgen.service import DocGenService
from local_ai.isp_docgen.store import DocGenStore


def _install_fake_fernet(monkeypatch):
    """Reversible, key-bound stand-in for cryptography.fernet (the
    test_isp_docgen_workspace.py pattern), for environments where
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
                    + base64.urlsafe_b64encode(len(data).to_bytes(4, "big"))
                    + base64.urlsafe_b64encode(body))

        def decrypt(self, token):
            if not token.startswith(b"FAKEFERNET1"):
                raise InvalidToken("bad token")
            rest = token[len(b"FAKEFERNET1"):]
            n = int.from_bytes(base64.urlsafe_b64decode(rest[:8]), "big")
            body = base64.urlsafe_b64decode(rest[8:])
            if len(body) != n:
                raise InvalidToken("bad token")
            stream = self._stream(n)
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

IPP_TEXT = """San Andreas Regional Center
Individual Program Plan
Name: ROVEGNO, JACOB
Birth: 3/14/1991
UCI#: 7654321

Jacob lives in a group home with five other residents. Jacob enjoys
video games and anime. Staff report that Jacob prepares simple meals
with verbal prompts. Jacob's mother visits on Sundays."""

COACH_TEXT = """Coach notes, October 2026.
Met with Jacob at the coffee shop on Main Street. Jacob discussed his
volunteer orientation at the animal shelter. Jacob Rovegno said he
wants to keep volunteering twice a week."""

TWO_JACOBS_TEXT = """Program roster, October 2026.
Name: ROVEGNO, JACOB
Birth: 3/14/1991

Name: SMITH, JACOB
Birth: 5/2/1990

Jacob attends the day program on weekdays and rides the bus home."""

MOTHER_TEXT = """Family contact summary, October 2026.
Name: GUERRERO, JASMIN
Relationship: Mother

Staff report that Jasmin prepares refreshments for the family
meetings. Jasmin visits on Sundays and brings his favorite foods.
Jasmin said she will attend the next planning meeting."""

# A real IPP header shape (modelled on the founder's actual SARC
# IPP, synthetic values): text extraction flattens the form grid
# into dozens of short lines, the mother's full form appears early
# on a non-name-field line, and the Consumer Identification
# section's name field sits deep in the header block — past the
# twentieth restored line.
LONG_HEADER_IPP = """San Andreas Regional Center
Person/Family Centered Planning
INDIVIDUAL PROGRAM PLAN (IPP)
Date of IPP: 8/25/2023 Next IPP: 2/28/2026
Birth: 3/14/1991 UCI#: 7654321
Mother: JASMIN GUERRERO Date: 8/25/2023
Approved: 9/1/2023
Approved: San Andreas Regional Center
Distribution: Client; Father; Mother; Emergency Contact
Address: 123 Main Street
Phone: (831) 555-0142
Family email: family@example.com
Part I - Introductory Statement
We met to establish a plan to support Jacob.
Legal Info:
Legal Status: Conserved
Comments:
Service Coordinator: IVETT VAZQUEZ
Case Manager: Regional Center
Meeting Type: Annual Review
Plan Year: 2026
Review Date: 8/25/2023
Eligibility: Regional Center Client
Funding Source: Medicaid Waiver
Residential Provider: Group Home
Day Program: Weekdays
Transportation: Bus Pass
Consumer Identification
Name: ROVEGNO, JACOB
Birth: 3/14/1991
UCI#: 7654321
PAGE 1

Jacob lives in a group home with five other residents. Jacob enjoys
video games and anime. Jacob's mother Jasmin visits on Sundays."""


class CountingModel:
    """Records every prompt; answers plainly for discussion and
    INSUFFICIENT for population."""

    def __init__(self):
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        if "document-preparation assistant" in prompt:
            return "The material is noted; the remaining gaps are listed."
        return "INSUFFICIENT"


def local_resolver(user_id: str) -> DispatchTarget:
    return DispatchTarget(provider="ollama", model="qwen-test", tier="local")


@pytest.fixture()
def fake():
    return CountingModel()


def _service(tmp_path, fake):
    store = DocGenStore(tmp_path / "docgen.db")
    return DocGenService(
        store=store, model_factory=lambda uid: fake.generate,
        target_resolver=local_resolver,
        identity_store=IdentityStore(tmp_path / "identity.db"))


def _project_with_material(service):
    project = service.create_project(USER, "Person J — plan renewal",
                                     ["ILS", "TDS"])
    ipp = service.add_input(
        USER, project["id"], filename="j-ipp.txt", input_type="prev-isp",
        period="2023", source="regional center", text=IPP_TEXT)
    coach = service.add_input(
        USER, project["id"], filename="j-coach-notes.txt",
        input_type="coach-note", period="October 2026",
        source="coach", text=COACH_TEXT)
    assert ipp["status"] == "washed" and coach["status"] == "washed"
    return project, ipp, coach


def _entry(input_id, token, form, filename="f.txt"):
    return {"input_id": input_id, "filename": filename,
            "token": token, "form": form}


SUBJECT = ("jacob", "rovegno")


# --- subject determination (pure) ----------------------------------------------

def test_parse_header_name_field():
    assert idlinks.parse_header_name_field(
        "Name: ROVEGNO, JACOB") == SUBJECT
    assert idlinks.parse_header_name_field(
        "Consumer Name: Jacob Rovegno") == SUBJECT
    assert idlinks.parse_header_name_field(
        "Name: GUERRERO, JASMIN") == ("jasmin", "guerrero")
    # Not name fields: other labels, a name-field label whose value
    # is not a full form, and ordinary lines.
    assert idlinks.parse_header_name_field("Relationship: Mother") is None
    assert idlinks.parse_header_name_field("Birth: 3/14/1991") is None
    assert idlinks.parse_header_name_field("Name: Jacob") is None
    assert idlinks.parse_header_name_field(
        "Individual Program Plan") is None
    assert idlinks.parse_header_name_field(
        "Jacob lives in a group home.") is None


def test_determine_subject_key():
    ipp_header = ["San Andreas Regional Center",
                  "Individual Program Plan",
                  "Name: ROVEGNO, JACOB",
                  "Birth: 3/14/1991",
                  "UCI#: 7654321"]
    assert idlinks.determine_subject_key([ipp_header]) == SUBJECT
    # A second plan document naming the same person agrees.
    assert idlinks.determine_subject_key(
        [ipp_header, ["Name: Jacob Rovegno"]]) == SUBJECT
    # No name field anywhere determines nobody.
    assert idlinks.determine_subject_key(
        [["Coach notes, October 2026."], []]) is None
    assert idlinks.determine_subject_key([]) is None
    # Plan documents naming DIFFERENT people determine nobody —
    # the system does not guess who the document is about.
    assert idlinks.determine_subject_key(
        [ipp_header, ["Name: SMITH, JACOB"]]) is None


# --- candidate detection (pure) ----------------------------------------------

def test_detection_founder_shape():
    entries = [
        _entry("ipp", "T1", "ROVEGNO, JACOB", "ipp.txt"),
        _entry("ipp", "T2", "Jacob", "ipp.txt"),
        _entry("coach", "T3", "Jacob", "coach.txt"),
        _entry("coach", "T4", "Jacob Rovegno", "coach.txt"),
    ]
    candidates = idlinks.detect_candidates(entries, subject=SUBJECT)
    assert len(candidates) == 1
    cand = candidates[0]
    assert cand.canonical_name == "Jacob Rovegno"
    assert {r["token"] for r in cand.refs} == {"T1", "T2", "T3", "T4"}


def test_detection_no_subject_proposes_nothing():
    # Without a determined subject there is no surface at all,
    # however clean the grouping would be.
    entries = [
        _entry("ipp", "T1", "ROVEGNO, JACOB", "ipp.txt"),
        _entry("ipp", "T2", "Jacob", "ipp.txt"),
        _entry("coach", "T3", "Jacob Rovegno", "coach.txt"),
    ]
    assert idlinks.detect_candidates(entries) == []
    assert idlinks.detect_candidates(entries, subject=None) == []


def test_detection_bystander_never_proposed():
    # The bystander has BOTH a header-style full form and a given
    # name form — a complete group under the grouping rule — and
    # still produces no candidate: only the subject is proposed.
    entries = [
        _entry("ipp", "T1", "ROVEGNO, JACOB", "ipp.txt"),
        _entry("ipp", "T2", "Jacob", "ipp.txt"),
        _entry("fam", "T3", "GUERRERO, JASMIN", "family.txt"),
        _entry("fam", "T4", "Jasmin", "family.txt"),
        _entry("fam", "T5", "Jasmin Guerrero", "family.txt"),
    ]
    candidates = idlinks.detect_candidates(entries, subject=SUBJECT)
    assert len(candidates) == 1
    assert candidates[0].canonical_name == "Jacob Rovegno"
    assert {r["token"] for r in candidates[0].refs} == {"T1", "T2"}


def test_detection_ambiguous_given_name_proposes_nothing():
    entries = [
        _entry("a", "T1", "ROVEGNO, JACOB"),
        _entry("a", "T2", "SMITH, JACOB"),
        _entry("b", "T3", "Jacob"),
    ]
    assert idlinks.detect_candidates(entries, subject=SUBJECT) == []


def test_detection_surname_only_attaches_unambiguously():
    entries = [
        _entry("a", "T1", "ROVEGNO, JACOB"),
        _entry("b", "T2", "Rovegno"),
    ]
    candidates = idlinks.detect_candidates(entries, subject=SUBJECT)
    assert len(candidates) == 1
    assert candidates[0].canonical_name == "Jacob Rovegno"


def test_detection_two_full_forms_one_identity():
    entries = [
        _entry("a", "T1", "ROVEGNO, JACOB"),
        _entry("b", "T2", "Jacob Rovegno"),
    ]
    candidates = idlinks.detect_candidates(entries, subject=SUBJECT)
    assert len(candidates) == 1
    assert candidates[0].canonical_name == "Jacob Rovegno"


def test_detection_skips_linked_and_dismissed():
    entries = [
        _entry("ipp", "T1", "ROVEGNO, JACOB", "ipp.txt"),
        _entry("ipp", "T2", "Jacob", "ipp.txt"),
    ]
    first = idlinks.detect_candidates(entries, subject=SUBJECT)
    assert len(first) == 1
    key = first[0].key
    assert idlinks.detect_candidates(
        entries, dismissed_keys={key}, subject=SUBJECT) == []
    assert idlinks.detect_candidates(
        entries, linked_refs={("ipp", "T1"), ("ipp", "T2")},
        subject=SUBJECT) == []


def test_canonical_name_composed_from_caps_header_form():
    assert idlinks.canonical_name_for(["ROVEGNO, JACOB"]) == "Jacob Rovegno"
    assert idlinks.canonical_name_for(
        ["ROVEGNO, JACOB", "Jacob"]) == "Jacob Rovegno"


def test_canonical_name_display_cases_caps_spaced_form():
    # A person whose fullest form the material writes in capitals
    # (a header-style spaced form) is proposed display-cased, the
    # same rendering the composed comma path produces.
    assert idlinks.canonical_name_for(
        ["JASMIN GUERRERO", "Jasmin"]) == "Jasmin Guerrero"
    assert idlinks.canonical_name_for(
        ["Jacob Rovegno", "Jacob"]) == "Jacob Rovegno"


# --- service behaviour ---------------------------------------------------------

def test_candidate_proposed_preconfirmation_behaviour_unchanged(
        tmp_path, fake):
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    view = service.identity_view(USER, project["id"])
    assert len(view["candidates"]) == 1
    cand = view["candidates"][0]
    assert cand["canonical_name"] == "Jacob Rovegno"
    assert {f["form"] for f in cand["forms"]} == {
        "ROVEGNO, JACOB", "Jacob", "Jacob Rovegno"}
    assert view["links"] == []
    # Unconfirmed: the canonical header stays empty and the
    # discussion context carries no equivalence.
    service.scaffold_draft(USER, project["id"], "ILS", canonical=True)
    draft = service.get_draft(USER, project["id"], "ILS")
    header = draft["sections"][0]
    assert header["header_fields"]["name"] == ""
    service.discuss(USER, project["id"], "What is missing for the header?")
    prompt = fake.prompts[-1]
    assert "IDENTITY LINKS" not in prompt
    assert "same person" not in prompt


def test_confirm_link_effects(tmp_path, fake):
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    service.scaffold_draft(USER, project["id"], "ILS", canonical=True)
    cand = service.identity_view(USER, project["id"])["candidates"][0]
    tokens = {f["token"] for f in cand["forms"]}

    view = service.confirm_identity_link(USER, project["id"], cand["key"])
    assert view["candidates"] == []
    assert len(view["links"]) == 1
    link = view["links"][0]
    assert link["canonical_name"] == "Jacob Rovegno"
    assert {f["form"] for f in link["forms"]} == {
        "ROVEGNO, JACOB", "Jacob", "Jacob Rovegno"}

    # (a)+(c): the canonical header is populated, and the restored
    # view renders the canonical name in it.
    draft = service.get_draft(USER, project["id"], "ILS")
    assert draft["sections"][0]["header_fields"]["name"] == "Jacob Rovegno"
    # The export restores the canonical name into the header.
    _name, content, _mt = service.export_document(
        USER, project["id"], "ILS", "canonical-md")
    assert "Jacob Rovegno" in content

    # (b): the discussion context states the equivalence in token
    # terms. The equivalence block itself is token-only — it names
    # the tokens and no identifier. (The washed material the block
    # rides alongside is the washer's own released payload, whose
    # residuals are the washer's settled behaviour, not this
    # layer's: the surname form is fully tokenized there, so
    # "Rovegno" appears nowhere in the prompt at all.)
    service.discuss(USER, project["id"], "What is missing for the header?")
    prompt = fake.prompts[-1]
    assert "IDENTITY LINKS (FOUNDER-CONFIRMED)" in prompt
    assert "are the same person" in prompt
    for token in tokens:
        assert token in prompt
    assert "Rovegno" not in prompt
    links_block = prompt.split("IDENTITY LINKS (FOUNDER-CONFIRMED)")[1]
    links_block = links_block.split("---")[0]
    assert "Jacob" not in links_block and "Rovegno" not in links_block

    # The stored link record holds token references only — the
    # canonical name is nowhere in the record itself.
    records = service.store.list_identity_records(project["id"])
    assert len(records) == 1
    assert records[0]["kind"] == "link"
    assert records[0]["provenance"]["source"] == "founder_confirmation"
    assert "Rovegno" not in str(records[0]["refs"])
    assert "Jacob" not in str(records[0]["refs"])


def test_confirm_after_scaffold_fills_both_services(tmp_path, fake):
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    cand = service.identity_view(USER, project["id"])["candidates"][0]
    service.confirm_identity_link(USER, project["id"], cand["key"])
    # Scaffold AFTER confirmation: the document opens with the
    # canonical name already in its header, for each service.
    for svc in ("ILS", "TDS"):
        service.scaffold_draft(USER, project["id"], svc, canonical=True)
        draft = service.get_draft(USER, project["id"], svc)
        assert draft["sections"][0]["header_fields"]["name"] == \
            "Jacob Rovegno"


def test_confirm_never_overwrites_a_filled_header(tmp_path, fake):
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    service.scaffold_draft(USER, project["id"], "ILS", canonical=True)
    service.edit_header(USER, project["id"], "ILS",
                        {"name": "Jacob R. Rovegno"})
    cand = service.identity_view(USER, project["id"])["candidates"][0]
    service.confirm_identity_link(USER, project["id"], cand["key"])
    draft = service.get_draft(USER, project["id"], "ILS")
    assert draft["sections"][0]["header_fields"]["name"] == \
        "Jacob R. Rovegno"


def test_dismissal_is_permanent(tmp_path, fake):
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    cand = service.identity_view(USER, project["id"])["candidates"][0]
    view = service.dismiss_identity_candidate(
        USER, project["id"], cand["key"])
    assert view["candidates"] == [] and view["links"] == []
    again = service.identity_view(USER, project["id"])
    assert again["candidates"] == [] and again["links"] == []
    # And the discussion still carries no equivalence.
    service.discuss(USER, project["id"], "What is missing?")
    assert "IDENTITY LINKS" not in fake.prompts[-1]


def test_ambiguous_project_proposes_nothing(tmp_path, fake):
    service = _service(tmp_path, fake)
    project = service.create_project(USER, "Roster — two people",
                                     ["ILS"])
    row = service.add_input(
        USER, project["id"], filename="roster.txt",
        input_type="client-info", period="October 2026",
        source="program", text=TWO_JACOBS_TEXT)
    assert row["status"] == "washed"
    view = service.identity_view(USER, project["id"])
    assert view["candidates"] == []
    assert view["links"] == []


def test_two_people_only_the_subject_gets_a_card(tmp_path, fake):
    """The live Jacob shape under subject scoping (founder ruling
    2026-12-11 16:48 PT): the material holds TWO people — the
    consumer and his mother, whose own contact summary names her
    in ITS header. Only the consumer, the subject the IPP header
    declares, is proposed. His mother produces no candidate, no
    card and no link; she is never the founder's decision to make
    here. Confirming the subject fills the header at once — there
    is no second card to resolve first."""
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    mother = service.add_input(
        USER, project["id"], filename="family.txt",
        input_type="client-info", period="October 2026",
        source="family summary", text=MOTHER_TEXT)
    assert mother["status"] == "washed"
    view = service.identity_view(USER, project["id"])
    assert [c["canonical_name"] for c in view["candidates"]] == \
        ["Jacob Rovegno"]
    assert view["links"] == []
    assert "Jasmin" not in str(view) and "Guerrero" not in str(view)

    service.scaffold_draft(USER, project["id"], "ILS", canonical=True)
    service.confirm_identity_link(
        USER, project["id"], view["candidates"][0]["key"])
    # The header fills on the subject's confirmation alone...
    draft = service.get_draft(USER, project["id"], "ILS")
    assert draft["sections"][0]["header_fields"]["name"] == \
        "Jacob Rovegno"
    # ...the discussion equivalence states the subject link...
    service.discuss(USER, project["id"], "What is missing?")
    assert "IDENTITY LINKS (FOUNDER-CONFIRMED)" in fake.prompts[-1]
    # ...and the mother appears nowhere in the identity surface.
    view = service.identity_view(USER, project["id"])
    assert [l["canonical_name"] for l in view["links"]] == \
        ["Jacob Rovegno"]
    assert "Jasmin" not in str(view) and "Guerrero" not in str(view)


def test_bystander_cannot_be_confirmed(tmp_path, fake):
    """There is no candidate key for a bystander, so there is
    nothing to confirm: addressing a fabricated key for the
    mother's would-be group is refused as not present."""
    from local_ai.isp_docgen.service import NotFoundError
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    service.add_input(
        USER, project["id"], filename="family.txt",
        input_type="client-info", period="October 2026",
        source="family summary", text=MOTHER_TEXT)
    entries = service._person_form_entries(project["id"])
    mother_refs = [e for e in entries
                   if e["filename"] == "family.txt"]
    assert len(mother_refs) >= 2  # her forms exist as tokens
    bogus_key = idlinks._candidate_key(
        "jasmin", "guerrero",
        [{"input_id": e["input_id"], "token": e["token"]}
         for e in mother_refs])
    with pytest.raises(NotFoundError):
        service.confirm_identity_link(USER, project["id"], bogus_key)
    assert service.store.list_identity_records(project["id"]) == []


def test_stored_nonsubject_link_has_no_effects(tmp_path, fake):
    """A link record that is not the subject's — none can be
    created under subject scoping; this pins the invariant for
    any record that predates it — is inert: it is not shown in
    the names surface, it states no discussion equivalence, and
    it never fills the header. The header fill and the
    equivalence can only ever use the subject link."""
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    fam = service.add_input(
        USER, project["id"], filename="family.txt",
        input_type="client-info", period="October 2026",
        source="family summary", text=MOTHER_TEXT)
    entries = service._person_form_entries(project["id"])
    mother_refs = [{"input_id": e["input_id"], "token": e["token"]}
                   for e in entries if e["input_id"] == fam["id"]]
    service.store.add_identity_record(
        project["id"], kind="link", candidate_key="legacy-nonsubject",
        refs=mother_refs,
        provenance={"source": "founder_confirmation",
                    "confirmed_at": "2026-12-11T00:00:00+00:00"})
    service.scaffold_draft(USER, project["id"], "ILS", canonical=True)
    view = service.identity_view(USER, project["id"])
    assert view["links"] == []
    assert "Jasmin" not in str(view) and "Guerrero" not in str(view)
    draft = service.get_draft(USER, project["id"], "ILS")
    assert draft["sections"][0]["header_fields"]["name"] == ""
    service.discuss(USER, project["id"], "What is missing?")
    assert "IDENTITY LINKS" not in fake.prompts[-1]


def test_subject_found_deep_in_a_long_form_grid_header(
        tmp_path, fake):
    """Regression for the founder's real IPP shape: the name field
    sits past the twentieth restored header line (a flattened
    form grid), and the mother's full form appears EARLIER in the
    header on a non-name-field line. The subject is still the
    person the name field declares — and only his card is
    proposed."""
    service = _service(tmp_path, fake)
    project = service.create_project(USER, "Long header IPP",
                                     ["ILS", "TDS"])
    row = service.add_input(
        USER, project["id"], filename="ipp-long.txt",
        input_type="prev-isp", period="2023",
        source="regional center", text=LONG_HEADER_IPP)
    assert row["status"] == "washed"
    assert service._subject_key(project["id"]) == SUBJECT
    view = service.identity_view(USER, project["id"])
    assert [c["canonical_name"] for c in view["candidates"]] == \
        ["Jacob Rovegno"]
    assert "Jasmin" not in str(view) and "Guerrero" not in str(view)


def test_no_plan_document_header_no_candidates(tmp_path, fake):
    """Material without a plan document's header name field
    determines no subject, so nothing is proposed — the forms
    group cleanly, but there is no declared subject to attribute
    them to, and the founder types the header himself as before."""
    service = _service(tmp_path, fake)
    project = service.create_project(USER, "Notes only", ["ILS"])
    row = service.add_input(
        USER, project["id"], filename="coach.txt",
        input_type="coach-note", period="October 2026",
        source="coach", text=COACH_TEXT)
    assert row["status"] == "washed"
    view = service.identity_view(USER, project["id"])
    assert view["candidates"] == [] and view["links"] == []


def test_conflicting_plan_documents_determine_no_subject(
        tmp_path, fake):
    """Two plan documents naming different people in their header
    name fields determine no subject: the system does not guess
    which person the new document is about."""
    service = _service(tmp_path, fake)
    project = service.create_project(USER, "Two plans", ["ILS"])
    service.add_input(
        USER, project["id"], filename="ipp-a.txt",
        input_type="prev-isp", period="2023",
        source="regional center", text=IPP_TEXT)
    other = IPP_TEXT.replace("ROVEGNO, JACOB", "SMITH, JACOB")
    service.add_input(
        USER, project["id"], filename="ipp-b.txt",
        input_type="prev-isp", period="2024",
        source="regional center", text=other)
    view = service.identity_view(USER, project["id"])
    assert view["candidates"] == [] and view["links"] == []


def test_input_deletion_drops_link_records(tmp_path, fake):
    service = _service(tmp_path, fake)
    project, _ipp, coach = _project_with_material(service)
    cand = service.identity_view(USER, project["id"])["candidates"][0]
    service.confirm_identity_link(USER, project["id"], cand["key"])
    service.delete_input(USER, project["id"], coach["id"])
    records = service.store.list_identity_records(project["id"])
    assert records == []
    assert service.identity_view(USER, project["id"])["links"] == []


# --- erasure -------------------------------------------------------------------

def test_project_deletion_removes_link_records(tmp_path, fake):
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    cand = service.identity_view(USER, project["id"])["candidates"][0]
    tokens = {f["token"] for f in cand["forms"]}
    service.confirm_identity_link(USER, project["id"], cand["key"])

    result = service.delete_project(USER, project["id"])
    summary = result["receipt"]["summary"]
    assert summary["tables"]["identity_links"] == 1
    assert summary["tables"]["projects"] == 1
    # The receipt is counts and classes only.
    assert "Rovegno" not in str(summary) and "Jacob" not in str(summary)

    recount = service.store.erasure_recount(USER)
    assert recount["identity_links"] == 0
    assert recount["total"] == 0
    raw = (tmp_path / "docgen.db").read_bytes()
    assert b"Rovegno" not in raw
    assert b"Jacob" not in raw
    for token in tokens:
        assert token.encode() not in raw


def test_account_erasure_classification_covers_identity_links(
        tmp_path, fake):
    service = _service(tmp_path, fake)
    project, _ipp, _coach = _project_with_material(service)
    cand = service.identity_view(USER, project["id"])["candidates"][0]
    service.confirm_identity_link(USER, project["id"], cand["key"])
    store = service.store
    census = store.erasure_census(USER)
    assert census["tables"]["identity_links"] == 1
    counts = store.erase_user_material(USER)
    assert counts["identity_links"] == 1
    assert store.erasure_recount(USER)["total"] == 0


def test_schema_fully_classified_for_erasure(tmp_path):
    """Every table in the store's schema is in the erasure
    classification (the governance shape the register derives
    from): identity_links included, none unclassified."""
    from local_ai.isp_docgen.store import (
        DOCGEN_ERASURE_USER_TABLES,
        DOCGEN_ERASURE_RETAINED_GLOBAL_TABLES,
    )
    store = DocGenStore(tmp_path / "docgen.db")
    conn = sqlite3.connect(str(tmp_path / "docgen.db"))
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
        " AND name NOT LIKE 'sqlite_%'")}
    classified = set(DOCGEN_ERASURE_USER_TABLES) | set(
        DOCGEN_ERASURE_RETAINED_GLOBAL_TABLES)
    assert tables == classified
    assert "identity_links" in DOCGEN_ERASURE_USER_TABLES
    store.close()
