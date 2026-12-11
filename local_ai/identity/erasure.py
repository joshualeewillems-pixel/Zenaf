"""Steward D2: the wired Scope S erasure flow (packet §§8.2/9.1/9.4/9.5).

This is the operation behind ``POST /identity/delete`` when it is
invoked by an authenticated session (service.delete_all's wired
path). It is wiring, not a new subsystem: it composes the existing
identity store + signing, the narrative store's erase operation,
and the fellowship observations store, under the completion
protocol the packet specifies:

- §9.1 owner resolution runs first, before any destructive step:
  the session user must equal the bootstrapped owner row's id.
  Enumeration is used only as coverage verification inside the
  resolved scope; uniqueness in a store is never evidence of
  ownership.
- Step 0: a signed operation record in the existing
  deletion_receipts table fixes the boundary T before the first
  tombstone (§9.4, bound field set per Revision 4).
- A barrier-integrity pre-step reconciles the two tombstones
  against the record (missing barriers written at the record's T;
  a divergent tombstone rewritten to the record's T and reported).
- Per-store steps in fixed order — presence, narrative,
  observations, identity — then per-store verification by
  independent recount AND a full-set provenance audit of the
  survivors (§9.5), with a bounded mop-up loop, then VACUUM.
- The receipt is composed LAST, from the recounts — never from a
  preview. Partial failure yields exactly one signed incomplete
  receipt (a per-store status line, no completion language), and
  the operation resumes under its original boundary on a later
  authenticated invocation: the verified record substitutes for
  the scope grant the original run consumed (§9.1 Rev 3).

Gate B Increment 1 (the non-destructive protocol foundation)
layers the joint-erasure protocol onto this flow for its current
four-store set only — no provenance or pipeline deletion is
activated anywhere:

- Fresh operations open under the distinct ``delete:execute/1.1``
  token (the legacy token is preserved for historical records;
  the generalized reader in narrative/eligibility.py binds both
  generations and fails closed on any token/version/store-set
  disagreement).
- A no-writes classification phase captures each store's target
  enumeration under a bracketed source fingerprint, persists it
  as a signed work row in ``erasure_operation_work``, and binds
  its hash in a signed ``classified`` row — persist and bind in
  one identity-store transaction (FPC §1).
- Execution is gated, not observational: the fingerprint is
  re-verified before the ``executing`` row and again inside each
  store's caller-owned ``BEGIN IMMEDIATE`` boundary
  (local_ai/identity/boundary.py), whose rollback-only semantics
  make a swallowed mid-step failure refuse the whole step. The
  one deliberate behavior change is the narrative step's failure
  atomicity (footprint §3.5): a mid-step failure now rolls the
  step back instead of leaving partial progress durable.
- Completion seals in one transaction (completion row + work-row
  destruction); receipts speak the coverage bound in the record,
  rendered by id from COVERAGE_STATEMENTS after hash
  verification. Legacy records carry no bindings and gain none;
  their replays are labelled reproductions (FPC §7).

S4 governance completion (founder's ruling 2026-11-28) layers the
five-store generation onto the same protocol — no parallel
subsystem:

- Fresh operations open under ``delete:execute/1.2`` binding the
  five-store manifest (presence, narrative, observations,
  vision_execution, identity — the VE step fourth, identity last
  because receipts and sealing live there) and coverage/2. The
  four-store generations (the landed legacy token and
  ``delete:execute/1.1``) keep classifying, executing, resuming,
  and replaying under their own bindings; a standing record's
  token fixes its generation for its whole life.
- The VE step is composed like the other store steps: census =
  per-table counts of the resolved owner's rows across the VE
  record architecture, captured in classification under the
  bracketed source fingerprint; wipe = the VE store's own
  primitives inside its caller-owned ``BEGIN IMMEDIATE`` boundary;
  verification = recount + a provenance audit of the survivors
  (no surviving covered row references the owner or an erased
  entity id), with the bounded mop-up loop. Owner scoping is
  absolute — the VE database is multi-user, and another user's
  rows are never the step's targets. The account-infrastructure
  tables in the same database (users, sessions, credentials,
  notification settings) are named exclusions, governed by
  account closure: the owner row lives there, and wiping
  credentials mid-operation would break the operation's own
  authenticated resumption.

The A2 durable-transport ruling (founder, 2026-11-29: COVER)
layers the six-store generation onto the same protocol:

- Fresh operations open under ``delete:execute/1.3`` binding the
  six-store manifest (presence, narrative, observations,
  vision_execution, activity, identity — the activity step fifth,
  identity last as always) and coverage/3, which names the
  activity record as erased by this action and exported in
  takeout. The earlier generations keep their own bindings:
  coverage/1 and coverage/2 still name the activity log's
  contents as not erased, because under those generations it was
  true — the record was volatile and outside the protocol.
- The activity record itself now lives durably under the data
  volume (local_ai/activity.py), so the step has something to
  erase: census = the owner's event lines (actor == owner),
  captured in classification; wipe = the activity module's own
  rewrite primitive (the owner's lines removed, every other line
  preserved byte-for-byte and in order, atomically replaced);
  verification = recount + a provenance audit of the survivors
  (no surviving event is the owner's, and no surviving
  owner-scoped or unscoped event references an erased entity
  id), with the bounded mop-up loop. Retention follows the
  Memory Economics and Compression Contract — no expiry is
  imposed; erasure is the governance action. Durability grants
  no reader new access: the record's readers keep exactly the
  semantics they had against the volatile log.

The character-development join (founder's ruling 2026-11-29 —
"join first": the join lands before the developmental loop's
activation) layers the seven-store generation onto the same
protocol, in the S4 shape:

- Fresh operations open under ``delete:execute/1.4`` binding the
  seven-store manifest (presence, narrative, observations,
  vision_execution, activity, development, identity — the
  development step sixth, identity still last) and coverage/4.
  The earlier generations keep classifying, executing, resuming,
  and replaying under their own bindings.
- The development step is composed like the VE step: census =
  the developmental store's own erasure census (per-table rows,
  content-bearing rows, and ids across its erasure enumeration)
  captured in classification under the bracketed fingerprint;
  erase = the store's OWN erase primitive inside a caller-owned
  BEGIN IMMEDIATE boundary on the store's connection (its commit
  routes through its boundary state); verification = the census
  recount — no content-bearing row and no delete-table row
  remains for the covered user. The store's rows are
  self-contained (its references point outward, at conversations
  this action does not erase), so the recount is its complete
  verification; no survivor-provenance audit is claimed for it.
- A missing development database is an empty store: the census
  is zero, the step verifies as nothing-to-erase, and counting
  never creates the file (the presence/VE discipline).
Foundation A (provenance erasure packet Rev 2; Gate B authorized
by the founder 2026-11-29) composes the eight-store generation
onto the same protocol — again no parallel subsystem:

- Fresh operations open under ``delete:execute/1.5`` binding the
  eight-store manifest (presence, narrative, observations,
  vision_execution, activity, development, provenance,
  identity — the registry step seventh, identity last as
  always) and coverage/5. The number is /1.5, not /1.4: the
  character-development join binds /1.4 to a different
  seven-store manifest (the development store in place of
  provenance, under coverage/4); one token never names two
  manifests, and /1.5 is the composed successor of both
  same-day generations.
- The registry step executes the packet's disposition matrix:
  determinate rows are erased, severed, detached, and recomputed;
  jointly held rows (A3/A4 artifacts, P2 disputes) are NEVER
  written by the step — they are counted, the store reports
  incomplete under the hold clause, and the held rows stand
  byte-identical until a specific decision resolves them.
- Classification is the registry store's own snapshot classifier;
  its entries carry real dispositions (erase / sever / detach /
  recompute / held), and the scrub set (erased ids + erased hash
  values) is projected from the classification into the signed
  work row at capture time, per the Joint Erasure Protocol
  Amendment §2's producer discipline.
- Verification is the store's recount (determinate entries zero)
  plus the registry audit (packet §2 invariant over surviving
  rows, §4.3 reach invariant with the dispute freeze ignored),
  with the bounded mop-up loop re-invoking the reference sweep.

Governance Completion Step 2 (founder's rulings DEC-2, DEC-3 and
DEC-4, 2026-12-07) layers the twelve-store generation onto the
same protocol — again no parallel subsystem:

- Fresh operations open under ``delete:execute/1.6`` binding the
  twelve-store manifest (presence, narrative, observations,
  conversations, meetings, vision_execution, activity,
  development, personality, agent_intake, provenance, identity —
  identity last as always) and coverage/6. The earlier
  generations keep classifying, executing, resuming, and
  replaying under their own bindings.
- DEC-2: the conversations and meetings steps erase those
  stores' whole classified sets — the in-store derivatives
  (summaries, extractions, interpretations, uploaded-document
  material, meeting archives) are IN the erase set, never
  survivors of it. The meeting-rows read the survivor audit
  depends on now happens BEFORE the step phase: under this
  generation the meetings are erased by the time the audit runs,
  and meeting origins must stay resolvable from the rows read
  beforehand (earlier generations are unchanged — their
  meetings were never erased).
- DEC-3: the personality step erases the visitor's personality
  record (versions, candidates, snapshots, weights, settings)
  under the store's three-way classification; the Fellowship's
  canonical character definitions live outside that database as
  code constants and no step here can reach them.
- DEC-4: the agent-intake step executes the intake module's
  field-grain classification — the visitor's imported
  conversational record erases WITH the holding (an external
  agent's authorship is not an independent holding, and the
  registry's A3/A4/P2 hold doctrine is not extended to it by
  analogy); another person's material standing in the same
  records is detached or redacted of the visitor's material,
  never silently deleted and never silently kept; unattributed
  sidecar lines are retained, because the record does not show
  whose they are. Retained entries are the step's executed
  end-state, exactly as held registry rows are for the
  provenance step: executed = no determinate visitor disposition
  (erase / detach / redact) remains.
- Derivative completeness is claimed only for what this
  generation erases: chalk, followthrough and feedback
  derivatives remain outside /1.6 and coverage/6 does not
  claim them.

Governance Completion Step 2's derivative closure (founder's
ruling DEC-2, 2026-12-07 — "erasure must not silently leave
erased personal intelligence active through surviving
derivatives") layers the fifteen-store generation onto the
same protocol — again no parallel subsystem:

- Fresh operations open under ``delete:execute/1.7`` binding
  the fifteen-store manifest (presence, narrative,
  observations, conversations, meetings, chalk, followthrough,
  feedback, vision_execution, activity, development,
  personality, agent_intake, provenance, identity — identity
  last as always) and coverage/7. The earlier generations
  keep classifying, executing, resuming, and replaying under
  their own bindings.
- The three derivative stores join immediately after the
  meetings step, beside the conversational record they derive
  from and before the registry step, whose scrub set and
  audits still run last among the content stores. Each step
  is composed like the conversations step: the gate check,
  the store's OWN erase primitive, and the step's own recount
  inside one caller-owned BEGIN IMMEDIATE boundary on the
  store's connection.
- Every table in the three stores is the covered user's own
  solely-owned derivative material, keyed by ``user_id``:
  chalk drawings (the marks made in the user's conversations),
  the follow-through record (commitments — carrying verbatim
  ``source_quote``s of the visitor's words — nudges, growth
  states, engine events), and response feedback (the visitor's
  own ratings and notes on responses). No jointly held or
  third-party row class exists in these stores, so no field-
  grain or hold disposition arises in them; they erase with
  the conversation material they derive from, under the same
  Scope S act. Derivative tracing found no persisted
  derivatives OF these stores elsewhere: their consumers read
  them live, and feedback is inert by design.

The consent-preservation amendment (founder's ruling 2026-12-07)
layers the /1.8 generation onto the same protocol over the
SAME fifteen-store manifest under coverage/8 — again no
parallel subsystem:

- Fresh operations open under ``delete:execute/1.8``. The only
  disposition change is inside the VE step's classification:
  the visitor's current permission state
  (``user_permissions_settings``) and its receipts
  (``user_permission_stance_history``) are a named PRESERVED
  class — never census or wipe targets — so a selective
  erasure carries them untouched, exactly as found: a standing
  grant stands, a withdrawn consent stays withdrawn, and an
  absent row is never created. The earlier generations keep
  classifying, executing, resuming, and replaying under their
  own bindings; a standing operation of an earlier generation
  whose VE step has not executed meets the store gate on
  resume (its bound fingerprint no longer matches the amended
  read set) and refuses rather than deleting under the
  superseded classification. (The amendment was prepared
  against the eight-store lineage, where it would have bound
  /1.6 under coverage/6; the Step 2 widening and its
  derivative closure landed first, so on adoption it binds
  the next generation in the sequence — /1.8 under
  coverage/8 — over the fifteen-store manifest those landings
  established. The disposition it makes is unchanged.)

The ISP workspace join (founder's ruling 2026-12-10 §VII)
layers the sixteen-store generation onto the same protocol —
again no parallel subsystem:

- Fresh operations open under ``delete:execute/1.9`` binding
  the sixteen-store manifest (presence, narrative,
  observations, conversations, meetings, chalk, followthrough,
  feedback, vision_execution, activity, development,
  personality, agent_intake, isp_docgen, provenance, identity
  — the workspace step after agent_intake and before the
  registry step, identity last as always) and coverage/9.
  The earlier generations keep classifying, executing,
  resuming, and replaying under their own bindings; a standing
  /1.8 operation does NOT touch the workspace store (no silent
  widening of a standing operation).
- The workspace step is composed like the conversations step:
  census = the docgen store's own erasure census (per-table
  counts and ids over its classified tables — the one
  user-keyed table, projects, and the five project-keyed
  tables scoped through the owner's projects) captured in
  classification under the bracketed fingerprint; erase = the
  store's OWN erase primitive inside a caller-owned
  BEGIN IMMEDIATE boundary on the store's connection;
  verification = the store's recount — no content-bearing row
  remains for the covered user. Every table in the store is
  the covered user's own solely-owned workspace material, so
  no field-grain or hold disposition arises in it; the
  restoration token maps erase as rows (their ciphertext dies
  with them — erasure never decrypts), and the store's
  classification is at table grain, so columns the canonical
  document build adds to the classified tables (the review
  fingerprint, the archived draft) and proposal records
  carried in them are covered without further registration.

The consolidated erasure correction (founder's consolidated
determinations 2026-12-10 §§I, II, VI, VII) layers the
twenty-one-store generation onto the same protocol — again no
parallel subsystem:

- Fresh operations open under ``delete:execute/1.10`` binding
  the twenty-one-store manifest (the sixteen of /1.9 plus
  palace_layout, twigs, you_profile, pipeline — the four
  stores the consolidated omissions examination found outside
  every manifest — and build_room, whose classification
  establishment the founder accepted with its owner-conditional
  mechanism approved (determinations 2026-12-10 §§IV–VI),
  directing inclusion in this generation while it remained
  safely amendable — placed after isp_docgen and before
  provenance, identity last as always) and coverage/10. The
  earlier generations keep classifying, executing, resuming,
  and replaying under their own bindings; a standing /1.9
  operation does NOT touch the five new stores (no silent
  widening of a standing operation).
- Each new step is composed like the workspace step: census =
  the store's own erasure census (per-table counts and ids
  over its classified tables — counts only: the palace census
  never parses geometry, the pipeline census never reads
  journal text, the you-profile census never reads a name);
  erase = the store's OWN erase primitive inside a
  caller-owned BEGIN IMMEDIATE boundary on the store's
  connection; verification = the store's recount. The four
  close the examination's named defects in one act with their
  sources: the twigs (derived from approved presence signals)
  erase with the presence record they derive from; the palace
  layouts no longer orphan against deleted vision-execution
  projects; the you-profile rows — the private echo names and
  the snapshot pointer — erase in the same act whose
  personality step erases the snapshots; and the journal text
  erases in the same operation whose registry step erases the
  entries' provenance twins, so neither side of that pair can
  survive the other.
- The pipeline store's one retained table, ``marker_stats``,
  is governed retention under §II (the gate the aggregation
  path establishes: a fixed four-marker code vocabulary,
  irreversible global increments, no user key, no join) —
  recorded in the store's own classification and in the
  durable-storage register below.
- The build-room step is the lineage's one owner-conditional
  step (determinations §V): the store is a file store whose
  directory is the owner account's scope, with no per-record
  user key. Its census is the directory census when the erased
  account IS the owner account — resolved through
  ``vision_execution.storage.get_owner_user_id()``, the
  authoritative account identity, never a label — and is
  defined as zero, with a recorded not-applicable outcome, for
  every other account, whose erasure never touches the
  directory. The step is composed like the activity step
  (gate + census + erase + recount, no SQLite boundary; a
  directory of deletions has no atomic-replace equivalent, so
  the erase collects per-file failures and a partial execution
  reports incomplete and resumes: the step's gate additionally
  accepts a state that is a strict sub-state of the bound
  classification — the operation's own partial work — and
  refuses any addition or growth).
- Coverage/10 records the supersession the founder directed:
  the separate journal action the earlier statements recorded
  as being prepared is superseded by this action, in the
  governing coverage language itself, not silently removed.
- The durable-storage register (below, beside _GENERATIONS)
  consolidates every store classification inside this
  contract — erasure-covered, governed retention exception,
  acknowledged remediation gap — and the recurrence guard
  reads it from here; the test suite keeps no parallel
  accounting list (§§VI–VII).

"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from .boundary import BoundaryRefused, BoundaryState, StoreBoundary
from .models import DeletionReceipt

from .service import (
    _presence_census,
    _presence_data_dir,
    _receipt_payload,
    _wipe_presence,
)
from .service import verify_license
from .signing import sign_mapping
from .store import IdentityStore

logger = logging.getLogger(__name__)

#: The §8.5 post-build coverage statement (with §9.5's amendment:
#: "verified by recount and by a provenance check of the records
#: that remain"). This text is the receipt's coverage and the
#: delete route's description — the same words in both places.
COVERAGE_STATEMENT = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward) and your fellowship observations, verified by recount "
    "and by a provenance check of the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: the activity log's contents (under separate review), "
    "your conversations, meetings, projects, and claims, and "
    "anything held in backups or snapshots, which this action "
    "cannot reach. Material you create after this erasure is new "
    "and is not covered by it."
)

#: The stores Scope S covers, in the protocol's fixed step order.
#: This is the CURRENT (twenty-one-store) manifest, bound by
#: fresh operations under coverage/10 (the consolidated erasure
#: correction, founder's consolidated determinations 2026-12-10
#: §I: the four stores the omissions examination found outside
#: every manifest — palace_layout, twigs, you_profile, pipeline
#: — join here, in the lineage's established pattern, with the
#: build room beside them under its accepted classification
#: and approved owner-conditional mechanism, §§IV–VI of the
#: founder's determinations on that classification). The store
#: order follows the lineage's discipline: conversations and
#: meetings after observations (the conversational record beside
#: the records derived from it); the three derivative stores
#: immediately after meetings, beside the conversational record
#: they derive from; personality, agent_intake, the workspace
#: store and the five correction stores after development and
#: before provenance (so the registry step — whose scrub set
#: and audits run last among the content stores — still sees
#: the final state of every store whose ids it sweeps, the
#: journal's registry twins among them), identity last as
#: always.
SCOPE_S_STORES: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "conversations",
    "meetings",
    "chalk",
    "followthrough",
    "feedback",
    "vision_execution",
    "activity",
    "development",
    "personality",
    "agent_intake",
    "isp_docgen",
    "palace_layout",
    "twigs",
    "you_profile",
    "pipeline",
    "build_room",
    "provenance",
    "identity",
)

#: The sixteen-store manifest the /1.9 generation binds, in its
#: fixed step order (the ISP workspace join, founder's ruling
#: 2026-12-10 §VII: the docgen workspace store joins after
#: agent_intake and before provenance).
SCOPE_S_STORES_V8: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "conversations",
    "meetings",
    "chalk",
    "followthrough",
    "feedback",
    "vision_execution",
    "activity",
    "development",
    "personality",
    "agent_intake",
    "isp_docgen",
    "provenance",
    "identity",
)

#: The fifteen-store manifest the /1.7 and /1.8 generations
#: bind, in their fixed step order (Governance Completion
#: Step 2's derivative closure: DEC-2's derivative clause —
#: chalk, followthrough and feedback, 2026-12-07 — bound by
#: /1.7 under coverage/7; the consent-preservation amendment,
#: 2026-12-07, binds the same manifest under coverage/8).
SCOPE_S_STORES_V7: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "conversations",
    "meetings",
    "chalk",
    "followthrough",
    "feedback",
    "vision_execution",
    "activity",
    "development",
    "personality",
    "agent_intake",
    "provenance",
    "identity",
)

#: The twelve-store manifest the /1.6 generation binds, in its
#: fixed step order (Governance Completion Step 2: DEC-2
#: conversations + meetings, DEC-3 personality, DEC-4 agent
#: intake).
SCOPE_S_STORES_V6: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "conversations",
    "meetings",
    "vision_execution",
    "activity",
    "development",
    "personality",
    "agent_intake",
    "provenance",
    "identity",
)

#: The eight-store manifest the /1.5 generation binds, in its
#: fixed step order (the character-development join composed
#: with Foundation A).
SCOPE_S_STORES_V5: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "vision_execution",
    "activity",
    "development",
    "provenance",
    "identity",
)

#: The seven-store manifest the /1.4 generation binds, in its
#: fixed step order (the character-development join).
SCOPE_S_STORES_V4: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "vision_execution",
    "activity",
    "development",
    "identity",
)

#: The six-store manifest the /1.3 generation binds, in its
#: fixed step order (A2 durable transport).
SCOPE_S_STORES_V3: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "vision_execution",
    "activity",
    "identity",
)

#: The five-store manifest the /1.2 generation binds (S4
#: governance completion), in its fixed step order.
SCOPE_S_STORES_V2: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "vision_execution",
    "identity",
)

#: The four-store manifest the legacy and /1.1 generations bind,
#: in their fixed step order.
SCOPE_S_STORES_V1: tuple[str, ...] = (
    "presence",
    "narrative",
    "observations",
    "identity",
)

#: The five-store coverage statement (S4 governance completion):
#: coverage/1's register and structure, extended to enumerate the
#: whole vision execution record architecture and to name the
#: account-infrastructure exclusion plainly. Selective erasure is
#: a separate governed operation under its own future token and
#: coverage statement (Gemini correction, adopted 2026-11-28);
#: this statement claims complete-erasure coverage only.
COVERAGE_STATEMENT_V2 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, and your vision "
    "execution record (initiatives, projects, tasks, checklists, "
    "persons and capacity profiles, assets, ideas, decisions — "
    "including temporal spans and allocations — signals, council "
    "workspaces and stream runs, and diagnoses with their version "
    "history), verified by recount and by a provenance check of "
    "the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: your account infrastructure (sessions, credentials, "
    "and settings, which remain until account closure), the "
    "activity log's contents (under separate review), your "
    "conversations, meetings, and claims, and anything held in "
    "backups or snapshots, which this action cannot reach. "
    "Material you create after this erasure is new and is not "
    "covered by it."
)

#: The six-store coverage statement (A2 durable transport,
#: founder's ruling 2026-11-29: COVER): coverage/2's register and
#: structure, extended to name the activity record — the event
#: timeline of actions taken in the owner's account — as erased
#: by this action. The "(under separate review)" exclusion is
#: gone: the review the earlier statements deferred is this
#: ruling. The activity record is held durably under the same
#: governance as the other covered stores and is included in the
#: owner's data exports (takeout v3); retention follows the
#: Memory Economics and Compression Contract — no fixed expiry —
#: and durability alone grants no one new access to it.
COVERAGE_STATEMENT_V3 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, your vision "
    "execution record (initiatives, projects, tasks, checklists, "
    "persons and capacity profiles, assets, ideas, decisions — "
    "including temporal spans and allocations — signals, council "
    "workspaces and stream runs, and diagnoses with their version "
    "history), and your activity record (the event timeline of "
    "actions taken in your account), verified by recount and by a "
    "provenance check of the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: your account infrastructure (sessions, credentials, "
    "and settings, which remain until account closure), your "
    "conversations, meetings, and claims, and anything held in "
    "backups or snapshots, which this action cannot reach. "
    "Material you create after this erasure is new and is not "
    "covered by it."
)

#: The seven-store coverage statement (the character-development
#: join, founder's ruling 2026-11-29): coverage/3's register and
#: structure, extended to enumerate the developmental store's
#: record families in plain words. The development store's
#: lineage rows reduce to content-free tombstones under its own
#: erasure contract — the marker sentence below speaks for them
#: as it does for the narrative tombstones. The not-erased tail
#: is coverage/3's, unchanged: nothing in it becomes false when
#: the development store joins (conversations, meetings, and
#: claims remain outside this action; the development records
#: name conversations but are not the conversations).

COVERAGE_STATEMENT_V4 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, your vision "
    "execution record (initiatives, projects, tasks, checklists, "
    "persons and capacity profiles, assets, ideas, decisions — "
    "including temporal spans and allocations — signals, council "
    "workspaces and stream runs, and diagnoses with their version "
    "history), your activity record (the event timeline of "
    "actions taken in your account), and your character "
    "development record (your authored corrections and their "
    "verdicts, character states and the perspective material "
    "they carry, designations, expression links, and preserved "
    "prompt components and summary history), verified by recount and by a "
    "provenance check of the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: your account infrastructure (sessions, credentials, "
    "and settings, which remain until account closure), your "
    "conversations, meetings, and claims, and anything held in "
    "backups or snapshots, which this action cannot reach. "

    "Material you create after this erasure is new and is not "
    "covered by it."
)

#: The eight-store coverage statement (Foundation A, Gate B
#: 2026-11-29, composed on the character-development join's
#: seven-store statement): coverage/4's register and structure,
#: extended with the registered-works enumeration, the narrowed
#: held sentence (the three held classes only), the severance
#: and engagement sentences, the reach-recalculation sentence
#: (frozen numbers included), and the journal split with its
#: pipeline dependency (packet §3.7 as amended by §5.4's four
#: deltas). The activity record is named as erased, in A2's
#: words; the development record in the join's words; the
#: "(under separate review)" exclusion stays gone.
COVERAGE_STATEMENT_V5 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, your vision "
    "execution record (initiatives, projects, tasks, checklists, "
    "persons and capacity profiles, assets, ideas, decisions — "
    "including temporal spans and allocations — signals, council "
    "workspaces and stream runs, and diagnoses with their version "
    "history), your activity record (the event timeline of "
    "actions taken in your account), your character development "
    "record (your authored corrections and their verdicts, "
    "character states and the perspective material they carry, "
    "designations, expression links, and preserved prompt "
    "components and summary history), and your registered works "
    "in the provenance registry — the artifact records, lineage "
    "links, engagement events, and disputes that are yours "
    "alone — verified by recount and by a provenance check of "
    "the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: your account infrastructure (sessions, credentials, "
    "and settings, which remain until account closure), registry "
    "records that are another user's work, and records you hold "
    "jointly with another user — including disputes you have open "
    "on another user's work — which are held and reported to you "
    "by count, never silently deleted and never silently kept; "
    "your engagement on other people's works is erased, and the "
    "links from your erased works into theirs are severed; "
    "numbers on surviving works that were calculated using your "
    "material are recalculated from what remains — including "
    "numbers that were frozen by an open dispute; your journal "
    "entries themselves, which live in a separate store — a "
    "separate action for the journal store itself is being "
    "prepared; until it exists, this action does not reach "
    "journal text (their registry records are erased); your "
    "conversations, meetings, and claims, anything already "
    "exported by you, such as quote cards you downloaded, and "
    "anything held in backups or snapshots, which this action "
    "cannot reach. "
    "Material you create after this erasure is new and is not "
    "covered by it."
)

#: The twelve-store coverage statement (Governance Completion
#: Step 2, DEC-2/DEC-3/DEC-4, 2026-12-07): coverage/5's register
#: and structure, extended on the erased side with the
#: conversations and meetings records (naming their in-store
#: derivatives), the personality record, and the agent-intake
#: record at field grain. On the not-erased side the
#: "conversations, meetings, and claims" exclusion is REMOVED —
#: under this generation it is no longer true — and the intake
#: field-grain truth is stated plainly in the held sentence's
#: register. The account-infrastructure exclusion, the journal
#: split, the provenance held sentences, and the exported-
#: material and backups sentences are coverage/5's, unchanged.
#: The statement names exactly what this generation erases and
#: claims no derivative completeness beyond it: chalk,
#: followthrough and feedback derivatives remain outside this
#: action and are not claimed here.
COVERAGE_STATEMENT_V6 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, your conversations "
    "(messages, thread summaries, suggestion runs, strand material, "
    "and the uploaded-document record held with them — spans, "
    "observations, interpretations, outcomes, and extraction jobs), "
    "your meetings (meeting state, encounter records, and meeting "
    "archives), your vision "
    "execution record (initiatives, projects, tasks, checklists, "
    "persons and capacity profiles, assets, ideas, decisions — "
    "including temporal spans and allocations — signals, council "
    "workspaces and stream runs, and diagnoses with their version "
    "history), your activity record (the event timeline of "
    "actions taken in your account), your character development "
    "record (your authored corrections and their verdicts, "
    "character states and the perspective material they carry, "
    "designations, expression links, and preserved prompt "
    "components and summary history), your personality record "
    "(profile versions, candidates, snapshots, seat weights, and "
    "settings), your agent-intake record (the conversations you "
    "imported from external agents, the review claims derived "
    "from them, your render jobs, and the intake metering and "
    "correction lines that are yours), and your registered works "
    "in the provenance registry — the artifact records, lineage "
    "links, engagement events, and disputes that are yours "
    "alone — verified by recount and by a provenance check of "
    "the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: your account infrastructure (sessions, credentials, "
    "and settings, which remain until account closure), registry "
    "records that are another user's work, and records you hold "
    "jointly with another user — including disputes you have open "
    "on another user's work — which are held and reported to you "
    "by count, never silently deleted and never silently kept; "
    "your engagement on other people's works is erased, and the "
    "links from your erased works into theirs are severed; "
    "numbers on surviving works that were calculated using your "
    "material are recalculated from what remains — including "
    "numbers that were frozen by an open dispute; in your "
    "agent-intake record, another person's material standing in "
    "the same records as yours is detached from your erased "
    "records or redacted of your material, and that person's own "
    "fields stand — it is never silently deleted and never "
    "silently kept; intake sidecar lines that cannot be "
    "attributed to you or to anyone are retained, because the "
    "record does not show whose they are; your journal "
    "entries themselves, which live in a separate store — a "
    "separate action for the journal store itself is being "
    "prepared; until it exists, this action does not reach "
    "journal text (their registry records are erased); "
    "anything already "
    "exported by you, such as quote cards you downloaded, and "
    "anything held in backups or snapshots, which this action "
    "cannot reach. "
    "Material you create after this erasure is new and is not "
    "covered by it."
)

#: The fifteen-store coverage statement (Governance Completion
#: Step 2's derivative closure, DEC-2's derivative clause,
#: 2026-12-07): coverage/6's register and structure, extended on
#: the erased side with the three conversation-derivative
#: stores coverage/6 honestly did not claim — chalk drawings,
#: the follow-through record (naming the verbatim words its
#: commitments quote), and response feedback. The not-erased
#: side is coverage/6's, unchanged: nothing in it becomes false
#: when the three stores join (they were never named there).
#: With this statement, derivative completeness IS claimed for
#: conversation material: the conversational record and the
#: derivatives enumerated in this action's manifest are erased
#: together, under the same act.
COVERAGE_STATEMENT_V7 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, your conversations "
    "(messages, thread summaries, suggestion runs, strand material, "
    "and the uploaded-document record held with them — spans, "
    "observations, interpretations, outcomes, and extraction jobs), "
    "your meetings (meeting state, encounter records, and meeting "
    "archives), your chalk drawings (the marks made in your "
    "conversations), your follow-through record (your commitments "
    "— including the words of yours they quote — nudges, growth "
    "states, and engine events), your response feedback (the "
    "ratings, checks, and notes you left on responses), your vision "
    "execution record (initiatives, projects, tasks, checklists, "
    "persons and capacity profiles, assets, ideas, decisions — "
    "including temporal spans and allocations — signals, council "
    "workspaces and stream runs, and diagnoses with their version "
    "history), your activity record (the event timeline of "
    "actions taken in your account), your character development "
    "record (your authored corrections and their verdicts, "
    "character states and the perspective material they carry, "
    "designations, expression links, and preserved prompt "
    "components and summary history), your personality record "
    "(profile versions, candidates, snapshots, seat weights, and "
    "settings), your agent-intake record (the conversations you "
    "imported from external agents, the review claims derived "
    "from them, your render jobs, and the intake metering and "
    "correction lines that are yours), and your registered works "
    "in the provenance registry — the artifact records, lineage "
    "links, engagement events, and disputes that are yours "
    "alone — verified by recount and by a provenance check of "
    "the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: your account infrastructure (sessions, credentials, "
    "and settings, which remain until account closure), registry "
    "records that are another user's work, and records you hold "
    "jointly with another user — including disputes you have open "
    "on another user's work — which are held and reported to you "
    "by count, never silently deleted and never silently kept; "
    "your engagement on other people's works is erased, and the "
    "links from your erased works into theirs are severed; "
    "numbers on surviving works that were calculated using your "
    "material are recalculated from what remains — including "
    "numbers that were frozen by an open dispute; in your "
    "agent-intake record, another person's material standing in "
    "the same records as yours is detached from your erased "
    "records or redacted of your material, and that person's own "
    "fields stand — it is never silently deleted and never "
    "silently kept; intake sidecar lines that cannot be "
    "attributed to you or to anyone are retained, because the "
    "record does not show whose they are; your journal "
    "entries themselves, which live in a separate store — a "
    "separate action for the journal store itself is being "
    "prepared; until it exists, this action does not reach "
    "journal text (their registry records are erased); "
    "anything already "
    "exported by you, such as quote cards you downloaded, and "
    "anything held in backups or snapshots, which this action "
    "cannot reach. "
    "Material you create after this erasure is new and is not "
    "covered by it."
)

#: The amended fifteen-store coverage statement
#: (consent-preservation erasure amendment, founder's ruling
#: 2026-12-07): coverage/7's text verbatim with one clause
#: inserted into the not-erased sentence, immediately after
#: the account-infrastructure phrase, naming the preserved
#: permission state and its receipts and the no-grant /
#: no-restore guarantee. The amendment ends the contradiction
#: between the bound statements (settings "remain until
#: account closure" since coverage/2) and the VE classification
#: PR #509 shipped, which swept the permission tables into
#: the wipe. Every other sentence of coverage/7 is unchanged,
#: including the held-rows, severance, intake field-grain, and
#: journal sentences. (The amendment was prepared against the
#: eight-store lineage as coverage/6; the Step 2 widening and
#: its derivative closure landed first, so the amended
#: statement takes the next id in the sequence.)
COVERAGE_STATEMENT_V8 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, your conversations "
    "(messages, thread summaries, suggestion runs, strand material, "
    "and the uploaded-document record held with them — spans, "
    "observations, interpretations, outcomes, and extraction jobs), "
    "your meetings (meeting state, encounter records, and meeting "
    "archives), your chalk drawings (the marks made in your "
    "conversations), your follow-through record (your commitments "
    "— including the words of yours they quote — nudges, growth "
    "states, and engine events), your response feedback (the "
    "ratings, checks, and notes you left on responses), your vision "
    "execution record (initiatives, projects, tasks, checklists, "
    "persons and capacity profiles, assets, ideas, decisions — "
    "including temporal spans and allocations — signals, council "
    "workspaces and stream runs, and diagnoses with their version "
    "history), your activity record (the event timeline of "
    "actions taken in your account), your character development "
    "record (your authored corrections and their verdicts, "
    "character states and the perspective material they carry, "
    "designations, expression links, and preserved prompt "
    "components and summary history), your personality record "
    "(profile versions, candidates, snapshots, seat weights, and "
    "settings), your agent-intake record (the conversations you "
    "imported from external agents, the review claims derived "
    "from them, your render jobs, and the intake metering and "
    "correction lines that are yours), and your registered works "
    "in the provenance registry — the artifact records, lineage "
    "links, engagement events, and disputes that are yours "
    "alone — verified by recount and by a provenance check of "
    "the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: your account infrastructure (sessions, credentials, "
    "and settings, which remain until account closure); your "
    "current permission state — the consents you have given and "
    "the standing permissions you have set, in the form you left "
    "them — and the history of your permission decisions, which "
    "is kept as your receipts and is not itself a permission; "
    "this action grants no permission and restores none, and a "
    "permission you have withdrawn stays withdrawn; registry "
    "records that are another user's work, and records you hold "
    "jointly with another user — including disputes you have open "
    "on another user's work — which are held and reported to you "
    "by count, never silently deleted and never silently kept; "
    "your engagement on other people's works is erased, and the "
    "links from your erased works into theirs are severed; "
    "numbers on surviving works that were calculated using your "
    "material are recalculated from what remains — including "
    "numbers that were frozen by an open dispute; in your "
    "agent-intake record, another person's material standing in "
    "the same records as yours is detached from your erased "
    "records or redacted of your material, and that person's own "
    "fields stand — it is never silently deleted and never "
    "silently kept; intake sidecar lines that cannot be "
    "attributed to you or to anyone are retained, because the "
    "record does not show whose they are; your journal "
    "entries themselves, which live in a separate store — a "
    "separate action for the journal store itself is being "
    "prepared; until it exists, this action does not reach "
    "journal text (their registry records are erased); "
    "anything already "
    "exported by you, such as quote cards you downloaded, and "
    "anything held in backups or snapshots, which this action "
    "cannot reach. "
    "Material you create after this erasure is new and is not "
    "covered by it."
)

#: The sixteen-store coverage statement (ISP workspace join,
#: founder's ruling 2026-12-10 §VII): coverage/8's text verbatim
#: with one clause inserted into the erased sentence,
#: immediately before the provenance clause, naming the ISP
#: document workspace record the /1.9 generation adds. Every
#: other sentence of coverage/8 is unchanged — nothing on its
#: not-erased side becomes false under /1.9: the workspace
#: store holds no account infrastructure, no permission state,
#: and no other user's or jointly held records, so no new
#: held-rows or severance sentence is needed for it.
COVERAGE_STATEMENT_V9 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, your conversations "
    "(messages, thread summaries, suggestion runs, strand material, "
    "and the uploaded-document record held with them — spans, "
    "observations, interpretations, outcomes, and extraction jobs), "
    "your meetings (meeting state, encounter records, and meeting "
    "archives), your chalk drawings (the marks made in your "
    "conversations), your follow-through record (your commitments "
    "— including the words of yours they quote — nudges, growth "
    "states, and engine events), your response feedback (the "
    "ratings, checks, and notes you left on responses), your vision "
    "execution record (initiatives, projects, tasks, checklists, "
    "persons and capacity profiles, assets, ideas, decisions — "
    "including temporal spans and allocations — signals, council "
    "workspaces and stream runs, and diagnoses with their version "
    "history), your activity record (the event timeline of "
    "actions taken in your account), your character development "
    "record (your authored corrections and their verdicts, "
    "character states and the perspective material they carry, "
    "designations, expression links, and preserved prompt "
    "components and summary history), your personality record "
    "(profile versions, candidates, snapshots, seat weights, and "
    "settings), your agent-intake record (the conversations you "
    "imported from external agents, the review claims derived "
    "from them, your render jobs, and the intake metering and "
    "correction lines that are yours), your ISP document workspace "
    "record (your document projects, the source material you "
    "uploaded and the washed text held from it, the restoration "
    "token maps, your drafts — including archived drafts — the "
    "discussion history held in the workspace, and the workspace's "
    "dispatch resolutions and proposal records), and your registered works "
    "in the provenance registry — the artifact records, lineage "
    "links, engagement events, and disputes that are yours "
    "alone — verified by recount and by a provenance check of "
    "the records that remain. "
    "A content-free marker remains so the erased material cannot be "
    "silently re-derived from older records. Not erased by this "
    "action: your account infrastructure (sessions, credentials, "
    "and settings, which remain until account closure); your "
    "current permission state — the consents you have given and "
    "the standing permissions you have set, in the form you left "
    "them — and the history of your permission decisions, which "
    "is kept as your receipts and is not itself a permission; "
    "this action grants no permission and restores none, and a "
    "permission you have withdrawn stays withdrawn; registry "
    "records that are another user's work, and records you hold "
    "jointly with another user — including disputes you have open "
    "on another user's work — which are held and reported to you "
    "by count, never silently deleted and never silently kept; "
    "your engagement on other people's works is erased, and the "
    "links from your erased works into theirs are severed; "
    "numbers on surviving works that were calculated using your "
    "material are recalculated from what remains — including "
    "numbers that were frozen by an open dispute; in your "
    "agent-intake record, another person's material standing in "
    "the same records as yours is detached from your erased "
    "records or redacted of your material, and that person's own "
    "fields stand — it is never silently deleted and never "
    "silently kept; intake sidecar lines that cannot be "
    "attributed to you or to anyone are retained, because the "
    "record does not show whose they are; your journal "
    "entries themselves, which live in a separate store — a "
    "separate action for the journal store itself is being "
    "prepared; until it exists, this action does not reach "
    "journal text (their registry records are erased); "
    "anything already "
    "exported by you, such as quote cards you downloaded, and "
    "anything held in backups or snapshots, which this action "
    "cannot reach. "
    "Material you create after this erasure is new and is not "
    "covered by it."
)

#: The twenty-one-store coverage statement (consolidated
#: erasure correction, founder's consolidated determinations
#: 2026-12-10 §I, with the Build Room inclusion directed by
#: §§IV–VI of the founder's determinations on its
#: classification): coverage/9's text with five clauses
#: inserted into the erased sentence, in step order immediately
#: after the workspace clause and before the provenance clause,
#: naming the records the /1.10 generation adds — the palace
#: layout record, the council specialization twigs, the
#: per-seat echo records, the journal, and the build room
#: record, whose clause states the owner condition in words —
#: and with the journal sentence on the not-erased side
#: REPLACED by the record of its own supersession: the separate
#: journal action the earlier statements recorded as being
#: prepared is superseded by this action, which erases the
#: journal itself. Every other sentence of coverage/9 is
#: unchanged — nothing else on its not-erased side becomes
#: false under /1.10: the added stores hold no account
#: infrastructure, no permission state, and no other user's or
#: jointly held records (the pipeline store's one retained
#: table, the global marker aggregates, is governed retention
#: under §II, recorded in the store's own classification and
#: in the durable-storage register — it is not user material
#: and no coverage clause is owed for it; the build room is
#: the owner account's material alone, which its clause
#: states).
COVERAGE_STATEMENT_V10 = (
    "Erased: your narrative record (threads, readings, evidence, "
    "interpretations, and derived relationships held by the narrative "
    "steward), your fellowship observations, your conversations "
    "(messages, thread summaries, suggestion runs, strand material, "
    "and the uploaded-document record held with them — spans, "
    "observations, interpretations, outcomes, and extraction jobs), "
    "your meetings (meeting state, encounter records, and meeting "
    "archives), your chalk drawings (the marks made in your "
    "conversations), your follow-through record (your commitments — "
    "including the words of yours they quote — nudges, growth states, "
    "and engine events), your response feedback (the ratings, checks, "
    "and notes you left on responses), your vision execution record "
    "(initiatives, projects, tasks, checklists, persons and capacity "
    "profiles, assets, ideas, decisions — including temporal spans and "
    "allocations — signals, council workspaces and stream runs, and "
    "diagnoses with their version history), your activity record (the "
    "event timeline of actions taken in your account), your character "
    "development record (your authored corrections and their verdicts, "
    "character states and the perspective material they carry, "
    "designations, expression links, and preserved prompt components "
    "and summary history), your personality record (profile versions, "
    "candidates, snapshots, seat weights, and settings), your "
    "agent-intake record (the conversations you imported from external "
    "agents, the review claims derived from them, your render jobs, "
    "and the intake metering and correction lines that are yours), "
    "your ISP document workspace record (your document projects, the "
    "source material you uploaded and the washed text held from it, "
    "the restoration token maps, your drafts — including archived "
    "drafts — the discussion history held in the workspace, and the "
    "workspace's dispatch resolutions and proposal records), your "
    "palace layout record (the overhead plan geometry held for your "
    "vision execution projects), your council specialization twigs "
    "(the proposed and approved offshoots derived from your approved "
    "signals, and the domain clustering they record), your per-seat "
    "echo records (the private names you co-gave your seats' echoes, "
    "their avatar references, and the snapshot each echo anchors to), "
    "your journal (your journal entries themselves — your own words, "
    "with the suggestions recorded on them — and the taste profile "
    "derived from them), your build room record (the build-council "
    "meeting transcripts, draft artifacts, and comparison captures, "
    "the usage records, the program ledger, and the migration backups "
    "— reached by this action because the account being erased is the "
    "owner account the room operates under; the room is that account's "
    "material alone, and another account's erasure does not reach it), "
    "and your registered works in the provenance registry — the "
    "artifact records, lineage links, engagement events, and disputes "
    "that are yours alone — verified by recount and by a provenance "
    "check of the records that remain. A content-free marker remains "
    "so the erased material cannot be silently re-derived from older "
    "records. Not erased by this action: your account infrastructure "
    "(sessions, credentials, and settings, which remain until account "
    "closure); your current permission state — the consents you have "
    "given and the standing permissions you have set, in the form you "
    "left them — and the history of your permission decisions, which "
    "is kept as your receipts and is not itself a permission; this "
    "action grants no permission and restores none, and a permission "
    "you have withdrawn stays withdrawn; registry records that are "
    "another user's work, and records you hold jointly with another "
    "user — including disputes you have open on another user's work — "
    "which are held and reported to you by count, never silently "
    "deleted and never silently kept; your engagement on other "
    "people's works is erased, and the links from your erased works "
    "into theirs are severed; numbers on surviving works that were "
    "calculated using your material are recalculated from what remains "
    "— including numbers that were frozen by an open dispute; in your "
    "agent-intake record, another person's material standing in the "
    "same records as yours is detached from your erased records or "
    "redacted of your material, and that person's own fields stand — "
    "it is never silently deleted and never silently kept; intake "
    "sidecar lines that cannot be attributed to you or to anyone are "
    "retained, because the record does not show whose they are; for "
    "the journal store, the separate action that earlier coverage "
    "statements recorded as being prepared is superseded — the journal "
    "is erased by this action itself, as stated above, and no separate "
    "journal action remains outstanding; anything already exported by "
    "you, such as quote cards you downloaded, and anything held in "
    "backups or snapshots, which this action cannot reach. Material "
    "you create after this erasure is new and is not covered by it."
)

#: The coverage statement registry (amendment §4; Gate B
#: Increment 1 §3.6): coverage id → the exact statement text.
#: Append-only — entries are never edited in place; a wording
#: change is a new id, approved as ruled text. ``coverage/1`` is
#: the landed four-store statement, preserved verbatim: the
#: COVERAGE_STATEMENT constant IS this entry. ``coverage/2`` is
#: the five-store statement above. ``coverage/3`` is the
#: six-store statement (A2 durable transport); ``coverage/4``
#: is the seven-store statement (the character-development
#: join); ``coverage/5`` is the eight-store statement
#: (Foundation A); ``coverage/6`` is the twelve-store statement
#: (Governance Completion Step 2); ``coverage/7`` is the
#: fifteen-store statement (Step 2's derivative closure);
#: ``coverage/8`` is the amended fifteen-store statement
#: (consent-preservation amendment, 2026-12-07), bound by the
#: /1.8 generation over the same manifest; ``coverage/9`` is
#: the sixteen-store statement (ISP workspace join, founder's
#: ruling 2026-12-10 §VII), bound by the /1.9 generation.
#: ``coverage/10`` is the twenty-one-store statement
#: (consolidated erasure correction, founder's consolidated
#: determinations 2026-12-10 §I, with the Build Room inclusion
#: directed by §§IV–VI of the founder's determinations on its
#: classification), bound by the /1.10 generation.
#: (The registry follows the LANDED sequence —
#: four, five, six, seven, eight stores under decimal
#: generations — which the S4 ruling established when
#: coverage/2 bound the vision-execution five-store text.)
COVERAGE_STATEMENTS: dict[str, str] = {
    "coverage/1": COVERAGE_STATEMENT,
    "coverage/2": COVERAGE_STATEMENT_V2,
    "coverage/3": COVERAGE_STATEMENT_V3,
    "coverage/4": COVERAGE_STATEMENT_V4,
    "coverage/5": COVERAGE_STATEMENT_V5,
    "coverage/6": COVERAGE_STATEMENT_V6,
    "coverage/7": COVERAGE_STATEMENT_V7,
    "coverage/8": COVERAGE_STATEMENT_V8,
    "coverage/9": COVERAGE_STATEMENT_V9,
    "coverage/10": COVERAGE_STATEMENT_V10,
}

#: The coverage id every fresh (twenty-one-store) operation binds.
COVERAGE_ID = "coverage/10"

#: The coverage id the /1.9 sixteen-store generation bound.
COVERAGE_ID_V9 = "coverage/9"

#: The coverage id the /1.8 fifteen-store generation bound.
COVERAGE_ID_V8 = "coverage/8"

#: The coverage id the /1.7 fifteen-store generation bound.
COVERAGE_ID_V7 = "coverage/7"

#: The coverage id the twelve-store generation bound.
COVERAGE_ID_V6 = "coverage/6"

#: The coverage id the eight-store generation bound.
COVERAGE_ID_V5 = "coverage/5"

#: The coverage id the seven-store generation bound.
COVERAGE_ID_V4 = "coverage/4"

#: The coverage id the six-store generation bound.

COVERAGE_ID_V3 = "coverage/3"

#: The coverage id the five-store generation bound.
COVERAGE_ID_V2 = "coverage/2"

#: The coverage id the four-store generations bound.
COVERAGE_ID_V1 = "coverage/1"

#: Protocol generation for new operations (footprint §3.5,
#: founder's compatibility correction 2026-11-15; S4 governance
#: completion 2026-11-28; A2 durable transport 2026-11-29;
#: character-development join 2026-11-29; Foundation A
#: 2026-11-29; Governance Completion Step 2 2026-12-07 and its
#: derivative closure 2026-12-07; consent-preservation
#: amendment 2026-12-07; ISP workspace join 2026-12-10;
#: consolidated erasure correction 2026-12-10): a
#: distinct versioned token over its generation's manifest. The
#: landed ``delete:execute`` token is preserved for historical
#: records only; a legacy binary refuses a ``delete:execute/1.1``
#: operation as an unbound token (conflict, zero writes) instead
#: of resuming it without its classification, work record, and
#: transaction requirements — and the same holds, generation by
#: generation, for a /1.1 binary facing a ``delete:execute/1.2``
#: five-store operation, a /1.2 binary facing a
#: ``delete:execute/1.3`` six-store operation, a /1.3 binary
#: facing a ``delete:execute/1.4`` seven-store operation, and a
#: /1.4 binary facing a ``delete:execute/1.5`` eight-store
#: operation, and a /1.5 binary facing a ``delete:execute/1.6``
#: twelve-store operation, a /1.6 binary facing a
#: ``delete:execute/1.7`` fifteen-store operation, a
#: /1.7 binary facing a ``delete:execute/1.8`` amended
#: fifteen-store operation, a /1.8 binary facing a
#: ``delete:execute/1.9`` sixteen-store operation, and a
#: /1.9 binary facing a ``delete:execute/1.10`` twenty-one-store
#: operation. The
#: token is the operation record's binding, not a grant: the
#: consent scope of the same name in scopes.py was retired
#: (founder ruling 2026-12-07) and never was this binding.
OPERATION_TOKEN = "delete:execute/1.10"
OPERATION_SCOPE_VERSION = "1.10"
OPERATION_TOKEN_V1_9 = "delete:execute/1.9"
OPERATION_SCOPE_VERSION_V1_9 = "1.9"
OPERATION_TOKEN_V1_8 = "delete:execute/1.8"
OPERATION_SCOPE_VERSION_V1_8 = "1.8"
OPERATION_TOKEN_V1_7 = "delete:execute/1.7"
OPERATION_SCOPE_VERSION_V1_7 = "1.7"
OPERATION_TOKEN_V1_6 = "delete:execute/1.6"
OPERATION_SCOPE_VERSION_V1_6 = "1.6"
OPERATION_TOKEN_V1_5 = "delete:execute/1.5"
OPERATION_SCOPE_VERSION_V1_5 = "1.5"
OPERATION_TOKEN_V1_4 = "delete:execute/1.4"
OPERATION_SCOPE_VERSION_V1_4 = "1.4"
OPERATION_TOKEN_V1_3 = "delete:execute/1.3"
OPERATION_SCOPE_VERSION_V1_3 = "1.3"
OPERATION_TOKEN_V1_2 = "delete:execute/1.2"
OPERATION_SCOPE_VERSION_V1_2 = "1.2"
OPERATION_TOKEN_V1_1 = "delete:execute/1.1"
OPERATION_SCOPE_VERSION_V1_1 = "1.1"
LEGACY_OPERATION_TOKEN = "delete:execute"

#: Protocol generations this build binds: token → (scope_version,
#: store manifest in fixed step order, coverage id operations of
#: that generation bind). A standing record's token fixes its
#: generation for the operation's whole life — its rows keep
#: binding its own token, version, manifest, and coverage, and
#: its steps run over its own store set.
_GENERATIONS: dict[
    str, tuple[str | None, tuple[str, ...], str | None]
] = {
    LEGACY_OPERATION_TOKEN: (None, SCOPE_S_STORES_V1, None),
    OPERATION_TOKEN_V1_1: (
        OPERATION_SCOPE_VERSION_V1_1,
        SCOPE_S_STORES_V1,
        COVERAGE_ID_V1,
    ),
    OPERATION_TOKEN_V1_2: (
        OPERATION_SCOPE_VERSION_V1_2,
        SCOPE_S_STORES_V2,
        COVERAGE_ID_V2,
    ),
    OPERATION_TOKEN_V1_3: (
        OPERATION_SCOPE_VERSION_V1_3,
        SCOPE_S_STORES_V3,
        COVERAGE_ID_V3,
    ),
    OPERATION_TOKEN_V1_4: (
        OPERATION_SCOPE_VERSION_V1_4,
        SCOPE_S_STORES_V4,
        COVERAGE_ID_V4,
    ),
    OPERATION_TOKEN_V1_5: (
        OPERATION_SCOPE_VERSION_V1_5,
        SCOPE_S_STORES_V5,
        COVERAGE_ID_V5,
    ),
    OPERATION_TOKEN_V1_6: (
        OPERATION_SCOPE_VERSION_V1_6,
        SCOPE_S_STORES_V6,
        COVERAGE_ID_V6,
    ),
    OPERATION_TOKEN_V1_7: (
        OPERATION_SCOPE_VERSION_V1_7,
        SCOPE_S_STORES_V7,
        COVERAGE_ID_V7,
    ),
    OPERATION_TOKEN_V1_8: (
        OPERATION_SCOPE_VERSION_V1_8,
        SCOPE_S_STORES_V7,
        COVERAGE_ID_V8,
    ),
    OPERATION_TOKEN_V1_9: (
        OPERATION_SCOPE_VERSION_V1_9,
        SCOPE_S_STORES_V8,
        COVERAGE_ID_V9,
    ),
    OPERATION_TOKEN: (OPERATION_SCOPE_VERSION, SCOPE_S_STORES, COVERAGE_ID),
}


# ---------------------------------------------------------------------------
# The durable-storage register (founder's consolidated
# determinations 2026-12-10 §§VI–VII)
#
# Every durable store in the system is classified HERE, inside
# the erasure contract — the recurrence guard reads this
# register, and the test suite keeps no parallel accounting
# list. Each entry is keyed by a register id and names the
# module(s) that hold the persistence (``modules``); the guard
# discovers store modules by their shape (a *Store class or a
# DEFAULT_DB_PATH) and fails on any discovered module no entry
# claims, on any entry whose classification is not one of the
# four classes below, and on any entry missing the fields its
# class requires.
#
# The four classes, explicitly distinguished (§VI):
#
# - ``erasure-covered`` — the store is in the current
#   generation's manifest (its ``store`` field names the
#   manifest store); the covered entries' store names are
#   exactly SCOPE_S_STORES.
# - ``governed-retention-exception`` — material retained under
#   an explicit basis, scope, and governing citation (the
#   contract's existing exception idioms: coverage clauses,
#   retained-global table classifications, held dispositions).
#   An exception without all three fields is not an exception.
# - ``acknowledged-gap`` — an outstanding remediation
#   obligation, NOT an exception. A gap entry must identify the
#   material concerned, its present risk, the reason remediation
#   is outstanding, its accountable workstream, and an explicit
#   review point or expiry (§VII). A gap that reaches its
#   review point (``review_by``, where a date is carried)
#   without a renewed determination no longer qualifies as
#   accepted for verification: the guard treats an expired,
#   un-renewed gap as a failure. There is no indefinite or
#   permanently grandfathered gap.
# - ``unclassified`` — never a standing state: any durable
#   storage not classified into one of the three classes above
#   FAILS the guard (``validate_durable_storage_register``
#   reports it, and discovery of an unclaimed module is the
#   same failure by another route).
#
# The register is reviewed when protocol generations change and
# whenever durable storage is introduced or materially altered
# (§VII). Its honest limitation, preserved on the record (§VI):
# automated discovery cannot prove the absence of every novel
# persistence mechanism — the heuristic sees store-shaped
# modules, and the entries below additionally claim, by name
# and shape, the known persistence that shape cannot see (a
# function-based store, a JSONL record, a file store). Every
# introduction or material alteration of durable storage must
# explicitly establish its erasure relationship in this
# register; a mechanism nobody registers is a governance
# failure the guard can only catch when it takes a visible
# shape.
# ---------------------------------------------------------------------------

#: The register's four classification values.
REGISTER_COVERED = "erasure-covered"
REGISTER_RETENTION_EXCEPTION = "governed-retention-exception"
REGISTER_ACKNOWLEDGED_GAP = "acknowledged-gap"
REGISTER_UNCLASSIFIED = "unclassified"
REGISTER_CLASSIFICATIONS = frozenset(
    (
        REGISTER_COVERED,
        REGISTER_RETENTION_EXCEPTION,
        REGISTER_ACKNOWLEDGED_GAP,
        REGISTER_UNCLASSIFIED,
    )
)

#: The durable-storage register: register id → entry. Covered
#: entries carry ``store`` (the manifest name) and ``modules``.
#: Retention exceptions carry ``basis``, ``scope``, and
#: ``citation``. Gaps carry ``material``, ``risk``, ``reason``,
#: ``workstream``, and ``review_point`` (plus ``review_by``
#: where the review point is a date the guard can check).
DURABLE_STORAGE_REGISTER: dict[str, dict[str, Any]] = {
    # -- erasure-covered: the twenty-one manifest stores --------
    "presence": {
        "classification": REGISTER_COVERED,
        "store": "presence",
        "modules": ["local_ai/presence_ingest/store.py"],
    },
    "narrative": {
        "classification": REGISTER_COVERED,
        "store": "narrative",
        "modules": ["local_ai/narrative/store.py"],
    },
    "observations": {
        "classification": REGISTER_COVERED,
        "store": "observations",
        "modules": ["local_ai/fellowship/observations.py"],
    },
    "conversations": {
        "classification": REGISTER_COVERED,
        "store": "conversations",
        "modules": ["local_ai/conversation/store.py"],
    },
    "meetings": {
        "classification": REGISTER_COVERED,
        "store": "meetings",
        "modules": ["local_ai/conversation/meeting.py"],
    },
    "chalk": {
        "classification": REGISTER_COVERED,
        "store": "chalk",
        "modules": ["local_ai/conversation/chalk_store.py"],
    },
    "followthrough": {
        "classification": REGISTER_COVERED,
        "store": "followthrough",
        "modules": ["local_ai/followthrough/store.py"],
    },
    "feedback": {
        "classification": REGISTER_COVERED,
        "store": "feedback",
        "modules": ["local_ai/feedback/store.py"],
    },
    "vision_execution": {
        "classification": REGISTER_COVERED,
        "store": "vision_execution",
        "modules": ["local_ai/vision_execution/storage.py"],
        "shape": (
            "function-based SQLite store (no *Store class): the "
            "vision execution database, its covered tables "
            "enumerated in the module's own erasure classification"
        ),
    },
    "activity": {
        "classification": REGISTER_COVERED,
        "store": "activity",
        "modules": ["local_ai/activity.py"],
        "shape": (
            "JSONL file record (no store class): the append-only "
            "activity log, erased per actor by atomic rewrite"
        ),
    },
    "development": {
        "classification": REGISTER_COVERED,
        "store": "development",
        "modules": ["local_ai/development/store.py"],
    },
    "personality": {
        "classification": REGISTER_COVERED,
        "store": "personality",
        "modules": ["local_ai/personality/store.py"],
    },
    "agent_intake": {
        "classification": REGISTER_COVERED,
        "store": "agent_intake",
        "modules": [
            "local_ai/agent_intake/store.py",
            "local_ai/agent_intake/render_jobs.py",
        ],
        "shape": (
            "two SQLite files (agents, render jobs) plus JSONL "
            "sidecars (corrections, usage), classified at field "
            "grain by the intake module's own classifier"
        ),
    },
    "isp_docgen": {
        "classification": REGISTER_COVERED,
        "store": "isp_docgen",
        "modules": ["local_ai/isp_docgen/store.py"],
    },
    "palace_layout": {
        "classification": REGISTER_COVERED,
        "store": "palace_layout",
        "modules": ["local_ai/conversation/palace_layout_store.py"],
    },
    "twigs": {
        "classification": REGISTER_COVERED,
        "store": "twigs",
        "modules": ["local_ai/council/twigs.py"],
    },
    "you_profile": {
        "classification": REGISTER_COVERED,
        "store": "you_profile",
        "modules": ["local_ai/you_profile/store.py"],
    },
    "pipeline": {
        "classification": REGISTER_COVERED,
        "store": "pipeline",
        "modules": ["local_ai/pipeline/store.py"],
    },
    "build_room": {
        "classification": REGISTER_COVERED,
        "store": "build_room",
        "modules": ["local_ai/build_room/"],
        "shape": (
            "file store (no store class, no database): per-meeting "
            "JSON records (transcripts, draft artifacts, comparison "
            "captures), the usage JSONL, the program ledger, and "
            "migration backups under one directory — the directory "
            "itself is the owner account's scope, so coverage is "
            "owner-conditional (the step executes only when the "
            "erased account is the owner account the room operates "
            "under)"
        ),
        "examined_determinations": (
            "the classification establishment (2026-12-10) records "
            "two negative findings beside this entry: no derived "
            "learning material class exists in this store (no "
            "consumer feeds any training, presence, or derivation "
            "path), and no ratified canonical artifacts exist in "
            "this store (every artifact is DRAFT_EXPERIMENTAL and "
            "recommends-only; canonical architecture lives in the "
            "repository and the direction record, outside the "
            "store and outside erasure's reach). No retention "
            "exception is authorized for meetings whose "
            "recommendations were subsequently adopted (founder's "
            "determinations 2026-12-10 §IV)."
        ),
    },
    "provenance": {
        "classification": REGISTER_COVERED,
        "store": "provenance",
        "modules": ["local_ai/provenance/store.py"],
    },
    "identity": {
        "classification": REGISTER_COVERED,
        "store": "identity",
        "modules": ["local_ai/identity/store.py"],
    },
    # -- governed retention exceptions ---------------------------
    "pipeline.marker_stats": {
        "classification": REGISTER_RETENTION_EXCEPTION,
        "modules": ["local_ai/pipeline/store.py"],
        "basis": (
            "the founder's §II gate, established from the "
            "aggregation path: the table's only writer is an "
            "irreversible global increment whose marker argument "
            "comes solely from the fixed four-marker code "
            "vocabulary (heros_journey, punchline, "
            "emotional_charge, visual_specificity); the table "
            "carries no user column, no timestamp, and no entry "
            "reference, no reader joins it to any user or entry, "
            "and its counters cannot be decomposed into individual "
            "contributions — the aggregates carry no individual "
            "identifiers, no user-specific associations, and no "
            "recoverable individual contributions, and nothing in "
            "them requires derivative closure"
        ),
        "scope": (
            "exactly the four markers' two counters (suggestions, "
            "accepts) in the pipeline database's marker_stats "
            "table; any change to what the counters count — a new "
            "writer, a user-supplied marker, a per-user dimension "
            "— voids this classification and requires "
            "re-determination"
        ),
        "citation": (
            "founder's consolidated erasure determinations "
            "2026-12-10 §II; the store's own retained-global "
            "classification (PIPELINE_ERASURE_RETAINED_GLOBAL_TABLES "
            "in local_ai/pipeline/store.py)"
        ),
    },
    "provenance.held_records": {
        "classification": REGISTER_RETENTION_EXCEPTION,
        "modules": ["local_ai/provenance/store.py"],
        "basis": (
            "registry records that are another user's work, and "
            "records the covered user holds jointly with another "
            "user, are never silently deleted and never silently "
            "kept: the registry step holds them and reports them "
            "by count, severing the covered user's engagement and "
            "links instead"
        ),
        "scope": (
            "exactly the rows the provenance classifier "
            "dispositions as held for the covered user in one "
            "operation; held rows stand byte-identical and the "
            "receipt speaks the hold"
        ),
        "citation": (
            "the coverage statements' held-records clauses "
            "(coverage/5 onward, carried in coverage/10); "
            "Foundation A's disposition matrix in the provenance "
            "store's classifier"
        ),
    },
    "vision_execution.permission_state": {
        "classification": REGISTER_RETENTION_EXCEPTION,
        "modules": ["local_ai/vision_execution/storage.py"],
        "basis": (
            "erasure must neither manufacture nor restore "
            "consent: the visitor's current permission state and "
            "the history of their permission decisions are their "
            "own grants and receipts, not accumulated "
            "intelligence, and are preserved through the erasure "
            "exactly as found — a withdrawn permission stays "
            "withdrawn; their horizon is account closure, a "
            "distinct act"
        ),
        "scope": (
            "the current permission state (consents and standing "
            "permissions) and the permission-decision receipts in "
            "the vision execution store; the state is not itself "
            "a permission grant by this retention"
        ),
        "citation": (
            "founder's consent-preservation amendment 2026-12-07; "
            "the coverage statements' permission clauses "
            "(coverage/8 onward, carried in coverage/10)"
        ),
    },
    "identity.tombstone_and_receipts": {
        "classification": REGISTER_RETENTION_EXCEPTION,
        "modules": ["local_ai/identity/store.py"],
        "basis": (
            "proof the erasure happened, in content-free form: "
            "the tombstoned license row prevents silent "
            "re-issuance confusion, the signed operation rows and "
            "deletion receipts are the user's proof of exactly "
            "what was removed, and the content-free markers keep "
            "erased material from being silently re-derived from "
            "older records"
        ),
        "scope": (
            "the tombstoned license row, the signed operation "
            "rows, the deletion receipts, and content-free "
            "erasure tombstones — no erased content in any of them"
        ),
        "citation": (
            "the coverage statements' marker clause (coverage/1 "
            "onward, carried in coverage/10); §9.4 operation "
            "records in local_ai/identity/erasure.py"
        ),
    },
    "agent_intake.unattributed_sidecars": {
        "classification": REGISTER_RETENTION_EXCEPTION,
        "modules": ["local_ai/agent_intake/store.py"],
        "basis": (
            "intake sidecar lines that cannot be attributed to "
            "the covered user or to anyone are retained because "
            "the record does not show whose they are; deleting "
            "them could destroy another person's material on a "
            "guess"
        ),
        "scope": (
            "exactly the unattributed lines in the intake "
            "corrections and usage sidecars; attributable lines "
            "are erased, detached, or redacted per the intake "
            "classifier"
        ),
        "citation": (
            "the coverage statements' intake sidecar clause "
            "(coverage/6 onward, carried in coverage/10)"
        ),
    },
    # -- acknowledged remediation gaps ---------------------------
    # None standing at the /1.10 landing: the four stores of the
    # consolidated correction and the build room are covered
    # above, and no other unclassified or gapped durable store
    # is known to the register. A future gap is entered here
    # with the §VII fields (material, risk, reason, workstream,
    # review_point, and review_by where a date can be named) —
    # never as an exception, and never indefinitely.
}


def validate_durable_storage_register(
    register: dict[str, dict[str, Any]] | None = None,
    *,
    today: str | None = None,
) -> list[str]:
    """Validate the durable-storage register (or a candidate
    register) against §§VI–VII; returns the list of problems —
    empty when the register stands. The recurrence guard calls
    this on the live register; the checks are the register's
    own rules, stated once, here:

    - every entry's classification is one of the four classes,
      and no entry stands ``unclassified``;
    - every covered entry names a manifest store, and the
      covered stores are exactly the current manifest;
    - every retention exception carries basis, scope, and
      citation;
    - every acknowledged gap carries the §VII fields, and a gap
      whose ``review_by`` date has passed without renewal is
      expired — a failure, not an accepted standing;
    - every entry names at least one module, and every named
      module exists.
    """
    register = DURABLE_STORAGE_REGISTER if register is None else register
    today = today or datetime.now(timezone.utc).date().isoformat()
    problems: list[str] = []
    covered_stores: set[str] = set()
    for register_id, entry in register.items():
        classification = entry.get("classification")
        if classification not in REGISTER_CLASSIFICATIONS:
            problems.append(
                f"{register_id}: unknown classification "
                f"{classification!r}"
            )
            continue
        if classification == REGISTER_UNCLASSIFIED:
            problems.append(
                f"{register_id}: stands unclassified — unclassified "
                "durable storage fails the guard"
            )
        modules = entry.get("modules") or []
        if not modules:
            problems.append(f"{register_id}: names no module")
        for module in modules:
            if not (Path(__file__).resolve().parent.parent.parent / module).exists():
                problems.append(
                    f"{register_id}: module {module} does not exist"
                )
        if classification == REGISTER_COVERED:
            store = entry.get("store")
            if not store:
                problems.append(
                    f"{register_id}: covered entry names no store"
                )
            elif store in covered_stores:
                problems.append(
                    f"{register_id}: store {store} claimed twice"
                )
            else:
                covered_stores.add(store)
        elif classification == REGISTER_RETENTION_EXCEPTION:
            for field in ("basis", "scope", "citation"):
                if not entry.get(field):
                    problems.append(
                        f"{register_id}: retention exception missing "
                        f"its {field}"
                    )
        elif classification == REGISTER_ACKNOWLEDGED_GAP:
            for field in (
                "material",
                "risk",
                "reason",
                "workstream",
                "review_point",
            ):
                if not entry.get(field):
                    problems.append(
                        f"{register_id}: acknowledged gap missing "
                        f"its {field}"
                    )
            review_by = entry.get("review_by")
            if review_by and review_by < today:
                problems.append(
                    f"{register_id}: acknowledged gap expired at "
                    f"its review point ({review_by}) without a "
                    "renewed determination"
                )
    if covered_stores != set(SCOPE_S_STORES):
        problems.append(
            "covered stores do not match the manifest: "
            f"missing {sorted(set(SCOPE_S_STORES) - covered_stores)}, "
            f"extra {sorted(covered_stores - set(SCOPE_S_STORES))}"
        )
    return problems


def _generation_stores(token: str | None) -> tuple[str, ...]:
    """The store manifest (fixed step order) a generation binds."""
    generation = _GENERATIONS.get(token or "")
    return generation[1] if generation else SCOPE_S_STORES_V1


def _is_classified_generation(token: str | None) -> bool:
    """True for the generations that run the classification
    protocol (/1.1 four-store, /1.2 five-store, /1.3 six-store,
    /1.4 seven-store, /1.5 eight-store, /1.6 twelve-store,
    /1.7 fifteen-store, /1.8 amended fifteen-store,
    /1.9 sixteen-store, /1.10 twenty-one-store) — as opposed to
    the landed legacy
    generation, for which no
    classification is ever invented (FPC §7)."""
    generation = _GENERATIONS.get(token or "")
    return bool(generation and generation[0] is not None)


#: The VE store's boundary participation state. VE storage's write
#: paths do not route commits through the boundary helper (its own
#: transaction discipline is ve_write_transaction), so this state
#: is the token the erasure flow's StoreBoundary stands on while
#: it runs the VE store's wipe primitives — raw statements on the
#: store's own connection, which never commit mid-step.
_VE_BOUNDARY_STATE = BoundaryState("vision_execution")

#: The label a legacy (pre-registry) operation's replay carries
#: (FPC §7): its coverage text is reproduced from the preserved
#: registry entry, labelled as reproduced — no binding is claimed
#: for a record that contains none.
LEGACY_REPLAY_LABEL = (
    "Coverage reproduced from the registry's preserved "
    "coverage/1 text: this operation predates coverage binding, "
    "and its record contains no bound statement."
)

#: Bounded mop-up: recount → audit deletes ineligible survivors →
#: recount again, at most this many passes (§8.3).
_MAX_VERIFICATION_PASSES = 3


class ErasureRefused(Exception):
    """The wired flow refused before deleting anything.

    Raised for §9.1 resolution failures and the fail-closed states
    (license absent or not active-and-verifying, a standing record
    that fails verification, a terminated license with neither a
    standing record nor a completion receipt, a tombstone standing
    with no operation record). Nothing has been deleted when this
    propagates; the route maps it to 403.
    """


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _default_owner_resolver() -> str | None:
    """The bootstrapped owner row's id (vision_execution storage).

    Called through the module attribute so tests monkeypatch it
    exactly as the build-room gate's tests do.
    """
    from local_ai.vision_execution import storage as ve_storage

    return ve_storage.get_owner_user_id()


def _resolve_ve_connection(ve_db_path: Path | None = None):
    """The VE store's connection for the erasure steps, or None
    when no VE database exists.

    Counting must not resurrect the database by constructing it
    (the presence discipline): a missing file means an empty VE
    store, whose census is zero and whose step verifies as
    nothing-to-erase. An explicit path opens that file directly;
    the default path is the store's own thread-local connection,
    resolved only when its file already exists.
    """
    from local_ai.vision_execution import storage as ve_storage

    if ve_db_path is not None:
        path = Path(ve_db_path)
        if not path.exists():
            return None
        return ve_storage.open_sqlite_with_ve_pragmas(
            path, check_same_thread=False
        )
    if not ve_storage.resolved_vision_execution_db_path().exists():
        return None
    return ve_storage.get_connection()


def _resolve_development_store(development_db_path: Path | None = None):
    """The developmental store for the erasure steps, or None when
    no development database exists.

    Counting must not resurrect the database by constructing the
    store (the presence/VE discipline): a missing file means an
    empty development store, whose census is zero and whose step
    verifies as nothing-to-erase. An explicit path opens that
    file; the default is the store's own default path (which
    honors the store's environment override), resolved only when
    the file already exists.
    """
    from local_ai.development.store import (
        DevelopmentStore,
        default_db_path,
    )

    path = (
        Path(development_db_path)
        if development_db_path is not None
        else default_db_path()
    )
    if not path.exists():
        return None
    return DevelopmentStore(path)


def _resolve_provenance_store(
    provenance_store: Any = None, provenance_db_path: Path | None = None
):
    """The provenance registry store for the erasure steps, or
    None when no registry database exists (Foundation A).

    The VE discipline, one store over: an explicit store wins,
    then an explicit path (opened only when the file exists),
    then the store's default path — again only when its file
    already exists. Counting must not resurrect the database by
    constructing it: a missing file is an empty registry, whose
    census is zero and whose step verifies as nothing-to-erase.
    """
    if provenance_store is not None:
        return provenance_store
    from local_ai.provenance.store import DEFAULT_DB_PATH, ProvenanceStore

    path = Path(provenance_db_path) if provenance_db_path else DEFAULT_DB_PATH
    if not path.exists():
        return None
    return ProvenanceStore(path)


def _resolve_conversation_store(
    conversation_store: Any = None,
    conversation_db_path: Path | None = None,
):
    """The conversation store for the erasure steps, or None when
    no conversations database exists (DEC-2, /1.6).

    The provenance discipline, one store over: an explicit store
    wins, then an explicit path (opened only when the file
    exists), then the store's default path — again only when its
    file already exists. A missing file is an empty store, never
    a reason to create one."""
    if conversation_store is not None:
        return conversation_store
    from local_ai.conversation.store import DEFAULT_DB_PATH, ConversationStore

    path = (
        Path(conversation_db_path) if conversation_db_path else DEFAULT_DB_PATH
    )
    if not path.exists():
        return None
    return ConversationStore(path)


def _resolve_meeting_store(
    meeting_store: Any = None, meeting_db_path: Path | None = None
):
    """The meeting store for the erasure steps, or None when no
    meetings database exists (DEC-2, /1.6). Same resolution
    discipline as the conversation store above."""
    if meeting_store is not None:
        return meeting_store
    from local_ai.conversation.meeting import DEFAULT_DB_PATH, MeetingStore

    path = Path(meeting_db_path) if meeting_db_path else DEFAULT_DB_PATH
    if not path.exists():
        return None
    return MeetingStore(path)


def _resolve_personality_store(
    personality_store: Any = None,
    personality_db_path: Path | None = None,
):
    """The personality store for the erasure steps, or None when
    no profiles database exists (DEC-3, /1.6). Same resolution
    discipline as the conversation store above. The store is
    constructed UNSCOPED: the erasure primitives take the covered
    user explicitly, never the store's own scoping."""
    if personality_store is not None:
        return personality_store
    from local_ai.personality.store import DEFAULT_DB_PATH, PersonalityStore

    path = (
        Path(personality_db_path) if personality_db_path else DEFAULT_DB_PATH
    )
    if not path.exists():
        return None
    return PersonalityStore(path)


def _resolve_chalk_store(
    chalk_store: Any = None, chalk_db_path: Path | None = None
):
    """The chalk store for the erasure steps, or None when no
    chalk database exists (DEC-2 derivative closure, /1.7).
    Same resolution discipline as the conversation store above:
    an explicit store wins, then an explicit path (opened only
    when the file exists), then the store's default path —
    again only when its file already exists. A missing file is
    an empty store, never a reason to create one."""
    if chalk_store is not None:
        return chalk_store
    from local_ai.conversation.chalk_store import (
        DEFAULT_DB_PATH,
        ChalkStore,
    )

    path = Path(chalk_db_path) if chalk_db_path else DEFAULT_DB_PATH
    if not path.exists():
        return None
    return ChalkStore(path)


def _resolve_followthrough_store(
    followthrough_store: Any = None,
    followthrough_db_path: Path | None = None,
):
    """The follow-through store for the erasure steps, or None
    when no follow-through database exists (DEC-2 derivative
    closure, /1.7). Same resolution discipline as the chalk
    store above."""
    if followthrough_store is not None:
        return followthrough_store
    from local_ai.followthrough.store import (
        DEFAULT_DB_PATH,
        FollowthroughStore,
    )

    path = (
        Path(followthrough_db_path)
        if followthrough_db_path
        else DEFAULT_DB_PATH
    )
    if not path.exists():
        return None
    return FollowthroughStore(path)


def _resolve_feedback_store(
    feedback_store: Any = None, feedback_db_path: Path | None = None
):
    """The response-feedback store for the erasure steps, or
    None when no feedback database exists (DEC-2 derivative
    closure, /1.7). Same resolution discipline as the chalk
    store above."""
    if feedback_store is not None:
        return feedback_store
    from local_ai.feedback.store import DEFAULT_DB_PATH, FeedbackStore

    path = Path(feedback_db_path) if feedback_db_path else DEFAULT_DB_PATH
    if not path.exists():
        return None
    return FeedbackStore(path)


def _resolve_docgen_store(
    docgen_store: Any = None, docgen_db_path: Path | None = None
):
    """The ISP document workspace store for the erasure steps, or
    None when no workspace database exists (ISP workspace join,
    /1.9). Same resolution discipline as the chalk store above:
    an explicit store wins; an explicit path is honoured when
    the file exists; the default path is honoured when the file
    exists; otherwise None — resolution never creates the file."""
    if docgen_store is not None:
        return docgen_store
    from local_ai.isp_docgen.store import DEFAULT_DB_PATH, DocGenStore

    path = Path(docgen_db_path) if docgen_db_path else DEFAULT_DB_PATH
    if not path.exists():
        return None
    return DocGenStore(path)


def _resolve_palace_layout_store(
    palace_layout_store: Any = None,
    palace_layout_db_path: Path | None = None,
):
    """The palace layout store for the erasure steps, or None
    when no palace layout database exists (consolidated erasure
    correction, /1.10). Same resolution discipline as the docgen
    store above: an explicit store wins; an explicit path is
    honoured when the file exists; the default path is honoured
    when the file exists; otherwise None — resolution never
    creates the file."""
    if palace_layout_store is not None:
        return palace_layout_store
    from local_ai.conversation.palace_layout_store import (
        DEFAULT_DB_PATH,
        PalaceLayoutStore,
    )

    path = (
        Path(palace_layout_db_path)
        if palace_layout_db_path
        else DEFAULT_DB_PATH
    )
    if not path.exists():
        return None
    return PalaceLayoutStore(path)


def _resolve_twigs_store(
    twigs_store: Any = None, twigs_db_path: Path | None = None
):
    """The council twigs store for the erasure steps, or None
    when no twigs database exists (consolidated erasure
    correction, /1.10). Same resolution discipline as the palace
    layout store above."""
    if twigs_store is not None:
        return twigs_store
    from local_ai.council.twigs import DEFAULT_DB_PATH, TwigStore

    path = Path(twigs_db_path) if twigs_db_path else DEFAULT_DB_PATH
    if not path.exists():
        return None
    return TwigStore(path)


def _resolve_you_profile_store(
    you_profile_store: Any = None,
    you_profile_db_path: Path | None = None,
):
    """The You-profile store for the erasure steps, or None when
    no you-profiles database exists (consolidated erasure
    correction, /1.10). Same resolution discipline as the palace
    layout store above."""
    if you_profile_store is not None:
        return you_profile_store
    from local_ai.you_profile.store import DEFAULT_DB_PATH, YouProfileStore

    path = (
        Path(you_profile_db_path)
        if you_profile_db_path
        else DEFAULT_DB_PATH
    )
    if not path.exists():
        return None
    return YouProfileStore(path)


def _resolve_pipeline_store(
    pipeline_store: Any = None, pipeline_db_path: Path | None = None
):
    """The pipeline (journal) store for the erasure steps, or
    None when no pipeline database exists (consolidated erasure
    correction, /1.10). Same resolution discipline as the palace
    layout store above."""
    if pipeline_store is not None:
        return pipeline_store
    from local_ai.pipeline.store import DEFAULT_DB_PATH, PipelineStore

    path = Path(pipeline_db_path) if pipeline_db_path else DEFAULT_DB_PATH
    if not path.exists():
        return None
    return PipelineStore(path)



def _save_operation_row(
    store: IdentityStore,
    *,
    license_id: str,
    operation_id: str,
    status: str,
    covered_user: str,
    erased_at: str,
    stores: dict[str, str],
    counts: dict[str, Any],
    scope_token: str = LEGACY_OPERATION_TOKEN,
    scope_version: str | None = None,
    coverage_id: str | None = None,
    coverage_sha256: str | None = None,
    source_fingerprint: dict[str, Any] | None = None,
    classification_sha256: str | None = None,
) -> DeletionReceipt:
    """Append one signed operation-record row (§9.4).

    The bound field set — covered_user, operation_id, erased_at,
    scope — sits inside the summary, inside the existing HMAC
    payload, so verification needs nothing but the row and the
    machine-local key. Rows are append-only; the latest row for an
    operation is its current state.

    Gate B Increment 1: new-generation rows additionally bind the
    protocol generation (``scope_token`` + ``scope_version``), the
    coverage binding (``coverage_id`` + ``coverage_sha256``), the
    per-store ``source_fingerprint``, and — once classification
    has run — the ``classification_sha256``, all inside the same
    signed summary. Legacy rows bind none of these (the defaults
    reproduce the landed field set exactly): no binding is
    invented for a historical record (FPC §7).
    """
    summary: dict[str, Any] = {
        "operation_id": operation_id,
        "op_status": status,
        "covered_user": covered_user,
        "erased_at": erased_at,
        "scope": scope_token,
        "stores": dict(stores),
        "counts": dict(counts),
    }
    if scope_version is not None:
        summary["scope_version"] = scope_version
    if coverage_id is not None:
        summary["coverage_id"] = coverage_id
    if coverage_sha256 is not None:
        summary["coverage_sha256"] = coverage_sha256
    if source_fingerprint is not None:
        summary["source_fingerprint"] = dict(source_fingerprint)
    if classification_sha256 is not None:
        summary["classification_sha256"] = classification_sha256
    receipt = DeletionReceipt(
        receipt_id=f"opr-{uuid4().hex[:12]}",
        ts=datetime.now(timezone.utc),
        license_id=license_id,
        summary=summary,
    )
    receipt.signature = sign_mapping(_receipt_payload(receipt))
    store.save_receipt(receipt)
    return receipt


def _coverage_binding() -> tuple[str, str]:
    """The (coverage_id, coverage_sha256) a fresh operation binds:
    the registry's current text, hashed over its exact
    UTF-8 bytes (amendment §4.2)."""
    text = COVERAGE_STATEMENTS[COVERAGE_ID]
    return COVERAGE_ID, hashlib.sha256(text.encode("utf-8")).hexdigest()


def current_generation_binding() -> tuple[str, str]:
    """The registry's current generation binding — (operation
    token, coverage id) — read at call time: what a fresh
    operation opened now would bind. Account closure resolves
    the binding it records at initiation through this (closure
    adjustments, founder rulings 2026-12-07)."""
    return OPERATION_TOKEN, COVERAGE_ID


def _generation_coverage_binding(token: str) -> tuple[str, str]:
    """The (coverage_id, coverage_sha256) a generation binds,
    from the registry: the generation's own coverage id and the
    hash of its exact statement text."""
    coverage_id = _GENERATIONS[token][2]
    text = COVERAGE_STATEMENTS[coverage_id or ""]
    return (
        coverage_id or "",
        hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


def _user_receipt(
    store: IdentityStore,
    *,
    license_id: str,
    counts: dict[str, Any],
    stores: dict[str, str],
    coverage: str,
    extra: dict[str, Any] | None = None,
) -> DeletionReceipt:
    """Compose + save + sign a user-facing receipt.

    Counts, per-store status lines, and the coverage statement
    only — never the covered user's id, never an erased-content
    identifier (§4 discipline, test 12 as amended by Rev 4).
    """
    summary: dict[str, Any] = {
        key: value
        for key, value in counts.items()
        if isinstance(value, int)
    }
    summary["stores"] = dict(stores)
    summary["coverage"] = coverage
    if extra:
        summary.update(extra)
    receipt = DeletionReceipt(
        receipt_id=f"del-{uuid4().hex[:12]}",
        ts=datetime.now(timezone.utc),
        license_id=license_id,
        summary=summary,
    )
    receipt.signature = sign_mapping(_receipt_payload(receipt))
    store.save_receipt(receipt)
    return receipt


def _incomplete_coverage(
    unverified: list[str],
    verified: list[str],
    *,
    five_store: bool = False,
    six_store: bool = False,
    provenance_held: int = 0,
    conversations_covered: bool = False,
) -> str:
    """The incomplete attempt's coverage statement (§8.2): says
    the erasure is incomplete and names the unverified stores —
    store names and counts only, no completion language. The
    not-erased tail speaks the operation's own generation: a
    five-store operation does not claim projects survive it, and
    a six-store operation does not claim the activity record
    survives it (the seven-store generation speaks the six-store
    tail — neither projects nor the activity record survive it,
    and the registry's own not-erased material is the held
    sentence's subject, below).

    Foundation A (packet §5.3): when the registry is incomplete
    SOLELY because jointly held records were held, the receipt
    carries the hold clause — the determinate material is stated
    as erased and verified, the held records are counted, and no
    claim is made about them. ``provenance_held`` is that count;
    it is nonzero only when the registry step ran and found held
    records."""
    verified_text = ", ".join(verified) if verified else "none"
    if conversations_covered:
        # The twelve-store generation (/1.6) and its fifteen-
        # store successor (/1.7): conversations, meetings, the
        # three conversation-derivative stores and the intake
        # record do NOT survive them, so
        # the tail names only what genuinely remains — account
        # infrastructure, another person's intake material
        # (detached/redacted, its own fields standing), and
        # backups. No hold clause is owed for agent intake:
        # its retained entries are other users' holdings and
        # unattributed lines, which are the step's executed
        # end-state, not the visitor's held material.
        not_erased = (
            "your account infrastructure (sessions, credentials, "
            "and settings, which remain until account closure), "
            "another person's material in the agent-intake "
            "records (detached from yours or redacted of yours; "
            "their own fields stand), "
            "and anything held in backups or snapshots, which "
            "this action cannot reach."
        )
    elif six_store:
        not_erased = (
            "your account infrastructure (sessions, credentials, "
            "and settings, which remain until account closure), "
            "your conversations, meetings, and claims, "
            "and anything held in backups or snapshots, which "
            "this action cannot reach."
        )
    elif five_store:
        not_erased = (
            "your account infrastructure (sessions, credentials, "
            "and settings, which remain until account closure), "
            "the activity log's contents (under separate "
            "review), your conversations, meetings, and claims, "
            "and anything held in backups or snapshots, which "
            "this action cannot reach."
        )
    else:
        not_erased = (
            "the activity log's contents (under separate "
            "review), your conversations, meetings, projects, and "
            "claims, and anything held in backups or snapshots, "
            "which this action cannot reach."
        )
    text = (
        "This erasure is INCOMPLETE. Verified as erased: "
        f"{verified_text}. Not verified as erased: "
        f"{', '.join(unverified)}. Nothing in this receipt claims "
        "those stores were deleted. The operation can be resumed by "
        "invoking deletion again — it continues under its original "
        "boundary and never widens. Not erased by this action in "
        f"any case: {not_erased}"
    )
    if provenance_held:
        text += (
            " Provenance: everything that was yours alone was "
            f"erased and verified. {provenance_held} registered "
            "records were held because they are shared with, or "
            "belong in part to, another user; they were not "
            "deleted, and this receipt makes no claim about them. "
            "They can be resolved by a specific decision, and "
            "deletion can be invoked again afterward — it "
            "continues under its original boundary and never "
            "widens."
        )
    return text


# ---------------------------------------------------------------------------
# Classification phase (Gate B Increment 1: amendment §1, FPC §1,
# closure note §1, closure correction §1)
# ---------------------------------------------------------------------------


def _fingerprint_portion(payload: Any) -> str:
    """One store's source-fingerprint portion: SHA-256 over the
    canonical serialization of exactly what that store's
    classifier reads (FPC §1)."""
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _store_readset(
    name: str,
    user: str,
    *,
    identity_store: IdentityStore,
    narrative_store: Any,
    observation_store: Any,
    presence_store: Any,
    presence_upload_root: Path | None,
    presence_db_path: Path | None,
    ve_connection: Any = None,
    activity_log_path: Path | str | None = None,
    development_store: Any = None,
    provenance_store: Any = None,
    conversation_store: Any = None,
    meeting_store: Any = None,
    personality_store: Any = None,
    agent_intake_kwargs: dict[str, Any] | None = None,
    chalk_store: Any = None,
    followthrough_store: Any = None,
    feedback_store: Any = None,
    docgen_store: Any = None,
    palace_layout_store: Any = None,
    twigs_store: Any = None,
    you_profile_store: Any = None,
    pipeline_store: Any = None,
    build_room_store_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """One landed store's classifier read set: (entries, counts,
    fingerprint payload). READ-ONLY — the target enumeration the
    store's delete path already computes, captured before deleting
    (amendment §1.1). Every landed disposition is ``erase``: the
    landed steps are deterministic on (covered user, boundary),
    and the classification is their captured enumeration, not a
    second decider (footprint §3.5). Foundation A's registry is
    the exception that proves the rule's shape: its entries carry
    the packet matrix's real dispositions (erase / sever /
    detach / recompute / held), computed by the registry store's
    own snapshot classifier."""
    if name == "presence":
        db_path = (
            Path(presence_db_path)
            if presence_db_path
            else _presence_data_dir() / "signals.db"
        )
        if presence_store is None and not db_path.exists():
            # The wiped state (or never-imported): counting must
            # not resurrect the signals database by constructing
            # a store on its path.
            counts = {
                "import_sessions": 0,
                "presence_events": 0,
                "training_signals": 0,
            }
        else:
            counts = _presence_census(
                presence_store=presence_store,
                presence_upload_root=presence_upload_root,
                presence_db_path=presence_db_path,
            )
        return [], counts, {"counts": counts}
    if name == "narrative":
        threads = narrative_store.threads_for(user, limit=None)
        recount = narrative_store.erasure_recount(user)
        entries = [
            {
                "id": thread.id,
                "kind": "thread",
                "disposition": "erase",
                "group": "",
            }
            for thread in threads
        ]
        payload = {
            "threads": sorted(thread.id for thread in threads),
            "recount": recount,
        }
        return entries, recount, payload
    if name == "observations":
        rows = observation_store.list_for_user(user)
        entries = [
            {
                "id": row.id,
                "kind": "observation",
                "disposition": "erase",
                "group": "",
            }
            for row in rows
        ]
        return (
            entries,
            {"observations": len(rows)},
            {"observations": sorted(row.id for row in rows)},
        )
    if name == "vision_execution":
        from local_ai.vision_execution import storage as ve_storage

        covered = ve_storage.ERASURE_COVERED_TABLES
        if ve_connection is None:
            # No VE database exists: the census is zero, and
            # counting has not resurrected the file (the presence
            # discipline, one store over).
            counts = {table: 0 for table in covered}
            return [], {"total": 0, "tables": counts}, {
                "counts": counts,
                "ids": {table: [] for table in covered},
            }
        targets = ve_storage.ve_erasure_targets(ve_connection, user)
        counts = {
            table: len(targets.get(table, [])) for table in covered
        }
        entries = [
            {
                "id": key,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for key in targets.get(table, [])
        ]
        payload = {
            "counts": counts,
            "ids": {table: targets.get(table, []) for table in covered},
        }
        return entries, {"total": sum(counts.values()), "tables": counts}, payload
    if name == "activity":
        from local_ai import activity as activity_mod

        # The census is the owner's event lines (actor == owner),
        # read from the durable record. Reading never creates the
        # file (the presence discipline): a missing record is an
        # empty store.
        events = activity_mod.activity_events_for_actor(
            user, activity_log_path
        )
        entries = [
            {
                "id": event.id,
                "kind": "activity_event",
                "disposition": "erase",
                "group": "",
            }
            for event in events
        ]
        return (
            entries,
            {"activity_events": len(events)},
            {"activity_events": sorted(event.id for event in events)},
        )
    if name == "development":
        from local_ai.development.store import DEV_ERASURE_USER_TABLES

        covered = DEV_ERASURE_USER_TABLES
        if development_store is None:
            # No development database exists: the census is zero,
            # and counting has not resurrected the file (the
            # presence/VE discipline, one store over).
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
            }
        census = development_store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
        }
        return entries, counts, payload
    if name == "provenance":
        zero_counts = {
            "artifacts": 0,
            "journal_twins": 0,
            "artifacts_held": 0,
            "links": 0,
            "links_severed": 0,
            "events": 0,
            "events_with_subject": 0,
            "events_by_actor": 0,
            "events_held_with_subject": 0,
            "disputes": 0,
            "disputes_held": 0,
            "reputation": 0,
            "pointers_detached": 0,
            "dependency_groups": 0,
        }
        if provenance_store is None:
            # No registry database exists: the census is zero,
            # and counting has not resurrected the file (the
            # presence discipline, one store over).
            return [], zero_counts, {
                "classification": [],
                "counts": zero_counts,
                "scrub_set": [],
                "scrub_hashes": [],
                "registry_digest": "",
            }
        plan = provenance_store.classify_for_erasure(user)
        payload = {
            "classification": plan["entries"],
            "counts": plan["counts"],
            "scrub_set": plan["erased_ids"],
            "scrub_hashes": plan["erased_hashes"],
            "registry_digest": plan["registry_digest"],
        }
        return plan["entries"], plan["counts"], payload
    if name == "conversations":
        from local_ai.conversation.store import CONV_ERASURE_USER_TABLES

        covered = CONV_ERASURE_USER_TABLES
        if conversation_store is None:
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
            }
        census = conversation_store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
        }
        return entries, counts, payload
    if name == "meetings":
        from local_ai.conversation.meeting import MEETING_ERASURE_USER_TABLES

        covered = MEETING_ERASURE_USER_TABLES
        if meeting_store is None:
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
            }
        census = meeting_store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
        }
        return entries, counts, payload
    if name == "chalk":
        from local_ai.conversation.chalk_store import (
            CHALK_ERASURE_USER_TABLES,
        )

        covered = CHALK_ERASURE_USER_TABLES
        if chalk_store is None:
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
            }
        census = chalk_store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
        }
        return entries, counts, payload
    if name == "followthrough":
        from local_ai.followthrough.store import (
            FOLLOWTHROUGH_ERASURE_USER_TABLES,
        )

        covered = FOLLOWTHROUGH_ERASURE_USER_TABLES
        if followthrough_store is None:
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
            }
        census = followthrough_store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
        }
        return entries, counts, payload
    if name == "feedback":
        from local_ai.feedback.store import FEEDBACK_ERASURE_USER_TABLES

        covered = FEEDBACK_ERASURE_USER_TABLES
        if feedback_store is None:
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
            }
        census = feedback_store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
        }
        return entries, counts, payload
    if name == "personality":
        from local_ai.personality.store import PERSONALITY_ERASURE_TABLES

        covered = PERSONALITY_ERASURE_TABLES
        if personality_store is None:
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
                "classes": {},
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
                "classes": {},
            }
        census = personality_store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": census["classes"].get(table, ""),
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
            "classes": census["classes"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
            "classes": census["classes"],
        }
        return entries, counts, payload
    if name == "agent_intake":
        from local_ai.agent_intake import erasure as intake_erasure

        # The intake module's own field-grain classifier (DEC-4):
        # its entries carry REAL dispositions (erase / detach /
        # redact / retain) and the five-distinction basis each
        # rests on — like the registry, the exception that proves
        # the landed rule's shape. Missing files read as empty
        # inside the classifier; nothing is created by reading.
        plan = intake_erasure.classify_for_erasure(
            user, **(agent_intake_kwargs or {})
        )
        payload = {
            "classification": plan["entries"],
            "counts": plan["counts"],
            "erased_agent_ids": plan["erased_agent_ids"],
            "erased_claim_ids": plan["erased_claim_ids"],
            "erased_render_job_ids": plan["erased_render_job_ids"],
        }
        return plan["entries"], plan["counts"], payload

    if name == "isp_docgen":
        from local_ai.isp_docgen.store import (
            DOCGEN_ERASURE_USER_TABLES,
        )

        # The workspace store's own census (ISP workspace join,
        # /1.9): per-table counts and ids over its classified
        # tables, scoped through the owner's projects. Every
        # disposition is erase — the store holds no jointly held
        # or third-party rows, and its classification is at
        # table grain, so the census never decodes a token map
        # or reads a draft's content.
        covered = DOCGEN_ERASURE_USER_TABLES
        if docgen_store is None:
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
            }
        census = docgen_store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
        }
        return entries, counts, payload

    if name in (
        "palace_layout",
        "twigs",
        "you_profile",
        "pipeline",
    ):
        # The four correction stores (consolidated erasure
        # correction, /1.10): each store's OWN census, in the
        # docgen branch's shape — per-table counts and ids over
        # its classified ERASE tables, every disposition erase.
        # The censuses count rows only: the palace census never
        # parses geometry, the pipeline census never reads
        # journal text, the you-profile census never reads a
        # name. The pipeline store's retained-global table
        # (marker_stats, §II) is outside its census by
        # classification, exactly as it is outside its erase.
        if name == "palace_layout":
            from local_ai.conversation.palace_layout_store import (
                PALACE_LAYOUT_ERASURE_USER_TABLES as covered,
            )

            store = palace_layout_store
        elif name == "twigs":
            from local_ai.council.twigs import (
                TWIG_ERASURE_USER_TABLES as covered,
            )

            store = twigs_store
        elif name == "you_profile":
            from local_ai.you_profile.store import (
                YOU_PROFILE_ERASURE_USER_TABLES as covered,
            )

            store = you_profile_store
        else:
            from local_ai.pipeline.store import (
                PIPELINE_ERASURE_USER_TABLES as covered,
            )

            store = pipeline_store
        if store is None:
            counts = {table: 0 for table in covered}
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": counts,
                "content": dict(counts),
            }, {
                "counts": counts,
                "content": dict(counts),
                "ids": {table: [] for table in covered},
            }
        census = store.erasure_census(user)
        entries = [
            {
                "id": row_id,
                "kind": table,
                "disposition": "erase",
                "group": "",
            }
            for table in covered
            for row_id in census["ids"].get(table, [])
        ]
        counts = {
            "total": sum(census["tables"].values()),
            "actionable": census["actionable"],
            "tables": census["tables"],
            "content": census["content"],
        }
        payload = {
            "counts": census["tables"],
            "content": census["content"],
            "ids": census["ids"],
        }
        return entries, counts, payload

    if name == "build_room":
        from local_ai.build_room import export as br_export
        from local_ai.vision_execution import storage as ve_storage

        # The owner-conditional read set (founder's
        # determinations 2026-12-10 §V): the build room is the
        # owner account's material by directory scope, so the
        # census is the directory census ONLY when the erased
        # user is the owner account — resolved through
        # get_owner_user_id(), the authoritative account
        # identity (the bootstrapped owner row, never a label or
        # display name). For every other user the read set is
        # defined as zero: the step will record a not-applicable
        # outcome and the directory is never read for content,
        # never mind touched. The owner resolution itself is
        # file-exists-only: when no vision-execution database
        # exists, no owner can be established and the step is
        # not applicable — resolving never creates that database
        # (or the store directory).
        owner_id = None
        if ve_storage.resolved_vision_execution_db_path().exists():
            owner_id = ve_storage.get_owner_user_id()
        zero_counts = {
            "transcripts": 0,
            "artifacts": 0,
            "captures": 0,
            "backups": 0,
            "usage_lines": 0,
            "ledger": 0,
        }
        if owner_id is None or user != owner_id:
            return [], {
                "total": 0,
                "actionable": 0,
                "tables": zero_counts,
                "content": dict(zero_counts),
            }, {
                "applicable": False,
                "counts": zero_counts,
                "files": [],
            }
        census = br_export.build_room_erasure_census(build_room_store_dir)
        tables = {
            "transcripts": census["transcripts"],
            "artifacts": census["artifacts"],
            "captures": census["captures"],
            "backups": census["backups"],
            "usage_lines": census["usage_lines"],
            "ledger": census["ledger"],
        }
        entries = [
            {
                "id": entry["path"],
                "kind": entry["class"],
                "disposition": "erase",
                "group": "",
            }
            for entry in census["files"]
        ]
        counts = {
            "total": census["total"],
            "actionable": census["total"],
            "tables": tables,
            "content": dict(tables),
        }
        payload = {
            "applicable": True,
            "counts": tables,
            "files": census["files"],
        }
        return entries, counts, payload

    if name == "identity":
        events = identity_store.list_scope_events()
        lic = identity_store.get_license()
        entries = [
            {
                "id": event.event_id,
                "kind": "scope_event",
                "disposition": "erase",
                "group": "",
            }
            for event in events
        ]
        if lic is not None:
            entries.append(
                {
                    "id": lic.license_id,
                    "kind": "license",
                    "disposition": "erase",
                    "group": "",
                }
            )
        payload = {
            "scope_events": sorted(event.event_id for event in events),
            "license": (
                [lic.license_id, lic.status] if lic is not None else None
            ),
        }
        return entries, {"scope_events": len(events)}, payload
    raise ValueError(f"unknown Scope S store {name!r}")


def _capture_classification(
    user: str, stores: tuple[str, ...], **readset: Any
) -> tuple[dict[str, Any], dict[str, str]]:
    """Capture the union classification + per-store fingerprint
    over the operation generation's stores. No writes to any
    store."""
    classification: dict[str, Any] = {}
    fingerprint: dict[str, str] = {}
    for name in stores:
        entries, counts, payload = _store_readset(name, user, **readset)
        classification[name] = {"entries": entries, "counts": counts}
        fingerprint[name] = _fingerprint_portion(payload)
    return classification, fingerprint


def _compute_fingerprint(
    user: str, stores: tuple[str, ...], **readset: Any
) -> dict[str, str]:
    """The per-store source fingerprint over current state."""
    return _capture_classification(user, stores, **readset)[1]


def _classification_sha256(classification: dict[str, Any]) -> str:
    canonical = json.dumps(
        classification, sort_keys=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _run_classification_phase(
    *,
    identity_store: IdentityStore,
    license_id: str,
    operation_id: str,
    covered_user: str,
    erased_at: str,
    stores_status: dict[str, str],
    bound_fingerprint: dict[str, str],
    binding: dict[str, Any],
    readset: dict[str, Any],
    stores: tuple[str, ...],
) -> str:
    """The no-writes classification phase, bracketed (closure
    note §1): the fingerprint is recomputed and required to equal
    the opening row's bound value before capture, over the
    captured state, and again after capture — a classification is
    bound only when its source state is proven unchanged across
    the whole capture window. Any mismatch discards the
    classification unbound (nothing persists), leaves the
    operation opened-unclassified, and raises ErasureRefused
    before any destructive step exists.

    On success the signed work row and the signed ``classified``
    row are persisted in ONE identity-store transaction
    (persist→bind, FPC §1): no interleaving is observable.
    Returns the classification hash.
    """
    pre = _compute_fingerprint(covered_user, stores, **readset)
    if pre != bound_fingerprint:
        raise ErasureRefused(
            "Deletion refused: the source state no longer matches "
            "the fingerprint the operation record binds, so "
            "classification cannot be captured under its "
            "authorization. Nothing was deleted; the operation "
            "remains opened and unclassified."
        )
    classification, mid = _capture_classification(
        covered_user, stores, **readset
    )
    post = _compute_fingerprint(covered_user, stores, **readset)
    if mid != bound_fingerprint or post != bound_fingerprint:
        raise ErasureRefused(
            "Deletion refused: the source state changed during "
            "classification capture, so the classification was "
            "discarded unbound. Nothing was deleted; the operation "
            "remains opened and unclassified."
        )
    classification_sha = _classification_sha256(classification)
    # The scrub set (amendment §2 producer discipline): projected
    # from the classification at capture time — the erased ids and
    # erased hash values later steps sweep from surviving records.
    # Only the registry has one; other generations' sets are empty.
    scrub_set: list[str] = []
    scrub_hashes: list[str] = []
    if "provenance" in stores:
        _entries, _counts, prov_payload = _store_readset(
            "provenance", covered_user, **readset
        )
        scrub_set = list(prov_payload.get("scrub_set") or [])
        scrub_hashes = list(prov_payload.get("scrub_hashes") or [])
    payload: dict[str, Any] = {
        "operation_id": operation_id,
        "classification": classification,
        "scrub_set": scrub_set,
        "scrub_hashes": scrub_hashes,
        "classification_sha256": classification_sha,
        "created_at": _utcnow(),
        "sealed_at": None,
    }
    signature = sign_mapping(payload)
    with StoreBoundary(
        identity_store.boundary_state, identity_store._conn
    ):
        identity_store.save_operation_work(
            operation_id, payload, signature
        )
        _save_operation_row(
            identity_store,
            license_id=license_id,
            operation_id=operation_id,
            status="classified",
            covered_user=covered_user,
            erased_at=erased_at,
            stores=stores_status,
            counts={},
            classification_sha256=classification_sha,
            **binding,
        )
    return classification_sha


def _already_executed(
    name: str, user: str, readset: dict[str, Any]
) -> bool:
    """True when the store already stands fully executed under
    this operation (its classified target set recounts to zero) —
    the resume shape. Under the boundary a store's step is never
    partially durable, so executed-or-untouched is exhaustive."""
    _entries, counts, payload = _store_readset(name, user, **readset)
    if name == "presence":
        return (
            counts.get("import_sessions", 1) == 0
            and counts.get("presence_events", 1) == 0
            and counts.get("training_signals", 1) == 0
        )
    if name == "narrative":
        return counts.get("total", 1) == 0
    if name == "observations":
        return counts.get("observations", 1) == 0
    if name == "vision_execution":
        return counts.get("total", 1) == 0
    if name == "activity":
        return counts.get("activity_events", 1) == 0
    if name == "development":
        # Executed = nothing actionable remains: the delete-table
        # rows are gone and every tombstone row is content-free.
        # (Tombstone ROWS remain standing as lineage, so the row
        # total is not the executed test — the census's actionable
        # count is.)
        return counts.get("actionable", 1) == 0
    if name == "provenance":
        # Executed = no determinate disposition remains in a
        # fresh classification. Held entries may stand — they
        # are the executed end-state of a held operation.
        entries = payload.get("classification") or []
        return not any(
            entry.get("disposition")
            in ("erase", "sever", "detach", "recompute")
            for entry in entries
        )
    if name in (
        "conversations",
        "meetings",
        "chalk",
        "followthrough",
        "feedback",
        "isp_docgen",
        "palace_layout",
        "twigs",
        "you_profile",
        "pipeline",
        "build_room",
    ):
        return counts.get("total", 1) == 0
    if name == "personality":
        return counts.get("actionable", 1) == 0
    if name == "agent_intake":
        # The provenance precedent, one store over: executed =
        # no determinate visitor disposition (erase / detach /
        # redact) remains in a fresh classification. Retained
        # entries — other users' holdings and unattributed
        # sidecar lines — are the executed end-state.
        entries = payload.get("classification") or []
        return not any(
            entry.get("disposition") in ("erase", "detach", "redact")
            for entry in entries
        )

    if name == "identity":
        lic = payload.get("license")
        return (
            counts.get("scope_events", 1) == 0
            and lic is not None
            and lic[1] == "terminated"
        )
    return False


def _store_gate(
    name: str,
    user: str,
    *,
    bound_portion: str,
    readset: dict[str, Any],
) -> bool:
    """The per-store execution gate (closure correction §1),
    evaluated inside the store's boundary transaction: the
    store's fingerprint portion must still equal the bound
    portion — the classified read set untouched — OR the store
    must already stand fully executed under this operation
    (recount zero), which is the resume shape: under the boundary
    a store's step is never partially durable, so a changed read
    set with a nonzero recount is a change the classification
    never authorized, and the step refuses before deleting."""
    _entries, _counts, payload = _store_readset(name, user, **readset)
    if _fingerprint_portion(payload) == bound_portion:
        return True
    return _already_executed(name, user, readset)


def _build_room_gate(
    user: str,
    *,
    bound_portion: str,
    bound_files: set[str] | None,
    bound_tables: dict[str, Any] | None,
    readset: dict[str, Any],
) -> bool:
    """The build-room step's execution gate: the standard gate
    (the fingerprint portion still equals the bound portion, or
    the store already stands fully executed) PLUS the one
    resumption shape a directory of deletions needs — a state
    that is a strict sub-state of the bound classification is
    the operation's own partial work (an interrupted erase
    deleted some classified files and nothing else), and the
    step may resume over exactly the classified remainder. Any
    addition (a file the classification never enumerated) or
    growth (a class count above the bound count) is a change
    the classification never authorized, and the gate refuses.
    ``bound_files`` / ``bound_tables`` come from the standing
    classification's own entries and counts on a resume; on a
    fresh run they are None and only the standard gate applies
    (the classification was captured in this same invocation,
    bracketed)."""
    _entries, counts, payload = _store_readset(
        "build_room", user, **readset
    )
    if _fingerprint_portion(payload) == bound_portion:
        return True
    if counts.get("total", 1) == 0:
        return True
    if not payload.get("applicable"):
        # Not-applicable read sets are constant (defined zero),
        # so their fingerprint always matches above; reaching
        # here means applicability itself changed mid-operation.
        return False
    if bound_files is None or bound_tables is None:
        return False
    current_files = {entry["path"] for entry in payload["files"]}
    if not current_files <= bound_files:
        return False
    for cls, n in (payload["counts"] or {}).items():
        if n > int(bound_tables.get(cls, 0)):
            return False
    return True


def run_erasure_flow(
    *,
    requesting_user_id: str,
    identity_store: IdentityStore,
    narrative_store: Any = None,
    observation_store: Any = None,
    presence_store: Any = None,
    presence_upload_root: Path | None = None,
    presence_db_path: Path | None = None,
    ve_connection: Any = None,
    ve_db_path: Path | None = None,
    development_store: Any = None,
    development_db_path: Path | None = None,
    provenance_store: Any = None,
    provenance_db_path: Path | None = None,
    conversation_store: Any = None,
    conversation_db_path: Path | None = None,
    meeting_store: Any = None,
    meeting_db_path: Path | None = None,
    personality_store: Any = None,
    personality_db_path: Path | None = None,
    chalk_store: Any = None,
    chalk_db_path: Path | None = None,
    followthrough_store: Any = None,
    followthrough_db_path: Path | None = None,
    feedback_store: Any = None,
    feedback_db_path: Path | None = None,
    docgen_store: Any = None,
    docgen_db_path: Path | None = None,
    palace_layout_store: Any = None,
    palace_layout_db_path: Path | None = None,
    twigs_store: Any = None,
    twigs_db_path: Path | None = None,
    you_profile_store: Any = None,
    you_profile_db_path: Path | None = None,
    pipeline_store: Any = None,
    pipeline_db_path: Path | None = None,
    build_room_store_dir: Path | None = None,
    intake_agents_db_path: Path | None = None,
    intake_zenaf_root: Path | None = None,
    owner_resolver: Any = None,
    log_path: Path | str | None = None,
    bind_token: str | None = None,
) -> DeletionReceipt:
    """Run the wired Scope S erasure for the resolved owner.

    The caller (service.delete_all) has already verified the typed
    confirmation. Returns the user-facing receipt — complete,
    incomplete, or the standing-completion no-op report. Raises
    ErasureRefused (nothing deleted) for the §9.1 fail-closed
    states. No standing delete:execute grant is required
    (retired, founder ruling 2026-12-07): the verified act is
    the authority.

    ``bind_token`` (closure adjustments, founder rulings
    2026-12-07) binds a FRESH operation to a caller-recorded
    generation — account closure records its generation at
    initiation and passes it here so a resumed closure's erasure
    phase opens under its recorded binding, never under a newer
    generation that landed meanwhile. It is consulted only in
    the fresh-operation branch: a standing or completed record's
    own token governs its resume, exactly as before, and a
    bind_token that names no classified generation refuses
    there rather than silently binding something else.
    """
    from local_ai.narrative.eligibility import (
        ProvenanceResolver,
        audit_narrative_store,
        audit_observation_store,
        audit_provenance_store,
        read_operation_records,
        render_bound_coverage,
    )

    # -- §9.1 resolution: first, before any destructive step. ------
    resolver_fn = owner_resolver or _default_owner_resolver
    owner_id = resolver_fn()
    if not owner_id or requesting_user_id != owner_id:
        raise ErasureRefused(
            "Deletion refused: the authenticated session does not "
            "resolve to this installation's owner record, so no "
            "deletion scope can be established. Nothing was deleted."
        )
    user = owner_id

    if narrative_store is None:
        from local_ai.narrative.store import NarrativeStore

        narrative_store = NarrativeStore()
    if observation_store is None:
        from local_ai.fellowship.observations import ObservationStore

        observation_store = ObservationStore()

    # The VE store's connection, resolved once for the whole run:
    # an explicit connection wins, then an explicit path, then the
    # store's own connection — and only when its database already
    # exists (a missing file is an empty store, never a reason to
    # create one).
    ve_conn = ve_connection
    if ve_conn is None:
        ve_conn = _resolve_ve_connection(ve_db_path)

    # The developmental store, resolved the same way: an explicit
    # store wins, then an explicit path, then the store's default
    # path — and only when its database already exists (a missing
    # file is an empty store, never a reason to create one).
    dev_store = development_store
    if dev_store is None:
        dev_store = _resolve_development_store(development_db_path)

    # The provenance registry store, resolved the same way (an
    # explicit store wins; a path or the default resolves only
    # when its file already exists — a missing file is an empty
    # registry, never a reason to create one).
    prov_store = _resolve_provenance_store(provenance_store, provenance_db_path)

    # The /1.6 stores, resolved the same way (an explicit store
    # wins; a path or the default resolves only when its file
    # already exists — a missing file is an empty store, never a
    # reason to create one). Agent intake has no store object:
    # its primitives take the agents_db_path / zenaf_root params,
    # resolved by the intake module itself when not given here.
    conv_store = _resolve_conversation_store(
        conversation_store, conversation_db_path
    )
    meet_store = _resolve_meeting_store(meeting_store, meeting_db_path)
    pers_store = _resolve_personality_store(
        personality_store, personality_db_path
    )
    # The /1.7 derivative stores, resolved the same way (an
    # explicit store wins; a path or the default resolves only
    # when its file already exists — a missing file is an empty
    # store, never a reason to create one).
    chalk_store_r = _resolve_chalk_store(chalk_store, chalk_db_path)
    followthrough_store_r = _resolve_followthrough_store(
        followthrough_store, followthrough_db_path
    )
    feedback_store_r = _resolve_feedback_store(
        feedback_store, feedback_db_path
    )
    # The /1.9 workspace store, resolved the same way (an
    # explicit store wins; a path or the default resolves only
    # when its file already exists — a missing file is an empty
    # store, never a reason to create one).
    docgen_store_r = _resolve_docgen_store(docgen_store, docgen_db_path)
    # The /1.10 correction stores, resolved the same way (an
    # explicit store wins; a path or the default resolves only
    # when its file already exists — a missing file is an empty
    # store, never a reason to create one).
    palace_layout_store_r = _resolve_palace_layout_store(
        palace_layout_store, palace_layout_db_path
    )
    twigs_store_r = _resolve_twigs_store(twigs_store, twigs_db_path)
    you_profile_store_r = _resolve_you_profile_store(
        you_profile_store, you_profile_db_path
    )
    pipeline_store_r = _resolve_pipeline_store(
        pipeline_store, pipeline_db_path
    )
    # The build room's store directory (the /1.10 file store):
    # an explicit directory wins, else the store's own default.
    # Resolution names a path only — the primitives are
    # creation-free, and a missing directory is an empty store.
    if build_room_store_dir is not None:
        build_room_dir_r = Path(build_room_store_dir)
    else:
        from local_ai.build_room.export import DEFAULT_STORE_DIR

        build_room_dir_r = DEFAULT_STORE_DIR
    intake_kwargs: dict[str, Any] = {
        "agents_db_path": intake_agents_db_path,
        "zenaf_root": intake_zenaf_root,
    }

    records = read_operation_records(identity_store, user)
    if records.conflict:
        raise ErasureRefused(
            f"Deletion refused: {records.conflict}. Nothing was deleted."
        )
    lic = identity_store.get_license()
    license_id = lic.license_id if lic is not None else "none"

    # The operation's store manifest: fresh operations bind the
    # current sixteen-store generation; a standing record's token
    # fixes its own generation's manifest for its whole life
    # (reset in the standing branch below, before any use).
    op_stores: tuple[str, ...] = SCOPE_S_STORES
    stores_status: dict[str, str] = {
        name: "not-attempted" for name in op_stores
    }
    counts: dict[str, Any] = {}
    # Entity ids the VE step erases (this run's census, or the
    # standing classification's entries on a resume where the step
    # already executed): the survivor audit's reference set.
    ve_erased_ids: set[str] = set()
    # Event ids the activity step erases (same provenance): the
    # activity survivor audit's reference set, alongside the VE
    # entity ids — a surviving event that references either is a
    # derivative the wipe missed.
    activity_erased_ids: set[str] = set()
    # Meeting ids the build-room step erases (same provenance):
    # the build-room survivor audit's reference set — a surviving
    # file that references one is residue the erase missed. And
    # the bound classification's build-room inventory (file
    # paths + per-class counts) on a resume: the step gate's
    # partial-execution sub-state check reads it.
    build_room_erased_ids: set[str] = set()
    build_room_bound_files: set[str] | None = None
    build_room_bound_tables: dict[str, Any] | None = None
    # The registry step's reference sets (Foundation A): the
    # erased ids + hash values, the recompute-affected ids, and
    # the held ids — from this run's step report, or from the
    # standing classification's entries + scrub projection on a
    # resume. In-process only; never persisted outside the signed
    # work row's scrub projection.
    prov_erased_ids: set[str] = set()
    prov_erased_hashes: set[str] = set()
    prov_affected_ids: set[str] = set()
    prov_held_ids: set[str] = set()
    # True when the registry's incompleteness is solely the hold
    # (determinate material erased and verified): the receipt's
    # hold clause may then speak (§5.3).
    prov_hold_only = False

    # Gate B Increment 1: generation + lifecycle tracking. A
    # standing record's token fixes its operation's generation for
    # the operation's whole life; fresh operations are
    # new-generation. ``binding`` carries the _save_operation_row
    # kwargs every later row of a new-generation operation binds;
    # for a legacy operation it stays empty and every row keeps
    # the landed field set exactly.
    new_generation = True
    binding: dict[str, Any] = {}
    bound_fingerprint: dict[str, str] = {}
    classification_sha: str | None = None
    latest_status = ""
    readset: dict[str, Any] = dict(
        identity_store=identity_store,
        narrative_store=narrative_store,
        observation_store=observation_store,
        presence_store=presence_store,
        presence_upload_root=presence_upload_root,
        presence_db_path=presence_db_path,
        ve_connection=ve_conn,
        activity_log_path=log_path,
        development_store=dev_store,
        provenance_store=prov_store,
        conversation_store=conv_store,
        meeting_store=meet_store,
        personality_store=pers_store,
        agent_intake_kwargs=intake_kwargs,
        chalk_store=chalk_store_r,
        followthrough_store=followthrough_store_r,
        feedback_store=feedback_store_r,
        docgen_store=docgen_store_r,
        palace_layout_store=palace_layout_store_r,
        twigs_store=twigs_store_r,
        you_profile_store=you_profile_store_r,
        pipeline_store=pipeline_store_r,
        build_room_store_dir=build_room_dir_r,
    )

    if records.standing is not None:
        # Continuation / authenticated resume (§9.1 Rev 3): the
        # standing verified record governs — original boundary,
        # original covered user, original scope. The record's
        # signature verification (read_operation_records) replaces
        # the scope re-check: the original run consumed the grant
        # when it cleared the ledger, and the resume does not
        # re-draw on it. The license is never resurrected.
        operation_id = records.standing.operation_id
        boundary = records.standing.erased_at
        license_id = records.standing.license_id or license_id
        standing = records.standing
        latest_status = standing.status
        # The standing record's generation governs the resume:
        # its own manifest, its own binding — never the current
        # generation's.
        op_stores = _generation_stores(standing.scope)
        stores_status = {
            name: "not-attempted" for name in op_stores
        }
        if _is_classified_generation(standing.scope):
            # Classified-generation resume: lifecycle-aware (FPC §1).
            bound_fingerprint = dict(standing.source_fingerprint)
            if not bound_fingerprint:
                raise ErasureRefused(
                    "Deletion refused: the standing operation "
                    "record binds no source fingerprint, so its "
                    "classification cannot be governed. Nothing "
                    "was deleted."
                )
            binding = dict(
                scope_token=standing.scope,
                scope_version=(
                    standing.scope_version
                    or _GENERATIONS[standing.scope][0]
                ),
                coverage_id=standing.coverage_id,
                coverage_sha256=standing.coverage_sha256,
                source_fingerprint=bound_fingerprint,
            )
            work_present = identity_store.has_operation_work(operation_id)
            lifecycle = standing.derive_lifecycle(work_present)
            if lifecycle == "opened-unclassified":
                if work_present:
                    # Unbound work row — the staged-write form of
                    # a crash at the persist→bind seam: discard it
                    # and reclassify under the fingerprint rule
                    # (FPC §1). Nothing was ever executed from it.
                    identity_store.delete_operation_work(operation_id)
                classification_sha = _run_classification_phase(
                    identity_store=identity_store,
                    license_id=license_id,
                    operation_id=operation_id,
                    covered_user=user,
                    erased_at=boundary,
                    stores_status=stores_status,
                    bound_fingerprint=bound_fingerprint,
                    binding=binding,
                    readset=readset,
                    stores=op_stores,
                )
                latest_status = "classified"
            elif lifecycle in ("classified", "executing"):
                # Execute only against a verified work row
                # (amendment §1.3): signature-verified on load and
                # hash-equal to the signed classified row's bound
                # hash. Missing or unverifiable → conflict,
                # nothing deleted, never recomputed.
                payload, verified = identity_store.load_operation_work(
                    operation_id
                )
                if (
                    not verified
                    or payload is None
                    or payload.get("classification_sha256")
                    != standing.classification_sha256
                ):
                    raise ErasureRefused(
                        "Deletion refused: the standing operation's "
                        "classification work row is missing or does "
                        "not verify against its signed record, so "
                        "execution cannot proceed from it. Nothing "
                        "was deleted."
                    )
                classification_sha = standing.classification_sha256
                # A resume whose VE step already executed in an
                # earlier invocation finds an empty census; the
                # survivor audit's reference set comes from the
                # bound classification's own VE entries instead.
                ve_section = (
                    (payload.get("classification") or {}).get(
                        "vision_execution"
                    )
                    or {}
                )
                for entry in ve_section.get("entries") or []:
                    entry_id = entry.get("id")
                    if entry_id:
                        ve_erased_ids.add(str(entry_id))
                ve_erased_ids.discard(user)
                # Same provenance for the activity audit: the
                # bound classification's own activity entries.
                activity_section = (
                    (payload.get("classification") or {}).get(
                        "activity"
                    )
                    or {}
                )
                for entry in activity_section.get("entries") or []:
                    entry_id = entry.get("id")
                    if entry_id:
                        activity_erased_ids.add(str(entry_id))
                # Same harvest for the registry (Foundation A):
                # the audit's reference sets come from the bound
                # classification's provenance entries and the
                # work row's scrub projection.
                prov_section = (
                    (payload.get("classification") or {}).get(
                        "provenance"
                    )
                    or {}
                )
                for entry in prov_section.get("entries") or []:
                    entry_id = entry.get("id")
                    if not entry_id:
                        continue
                    if (
                        entry.get("kind") == "artifact"
                        and entry.get("disposition") == "erase"
                    ):
                        prov_erased_ids.add(str(entry_id))
                    elif entry.get("disposition") == "held":
                        prov_held_ids.add(str(entry_id))
                    elif entry.get("disposition") == "recompute":
                        prov_affected_ids.add(str(entry_id))
                prov_erased_hashes.update(
                    str(h) for h in (payload.get("scrub_hashes") or [])
                )
                prov_erased_ids.update(
                    str(i) for i in (payload.get("scrub_set") or [])
                )
                prov_erased_ids.discard(user)
                # Same harvest for the build room (/1.10): the
                # bound classification's file inventory and
                # per-class counts are the step gate's
                # partial-execution reference, and the meeting
                # ids its entries name are the survivor audit's
                # reference set on a resume whose step already
                # executed.
                br_section = (
                    (payload.get("classification") or {}).get(
                        "build_room"
                    )
                    or {}
                )
                br_entries = br_section.get("entries") or []
                if br_entries:
                    build_room_bound_files = {
                        str(entry["id"])
                        for entry in br_entries
                        if entry.get("id")
                    }
                    build_room_bound_tables = dict(
                        (br_section.get("counts") or {}).get(
                            "tables"
                        )
                        or {}
                    )
                    for entry in br_entries:
                        entry_id = str(entry.get("id") or "")
                        base = entry_id.rsplit("/", 1)[-1]
                        if base.startswith("meeting_"):
                            for suffix in (
                                ".transcript.json",
                                ".draft_artifact.json",
                                ".comparison_capture.json",
                            ):
                                if base.endswith(suffix):
                                    mid = base[
                                        len("meeting_") : -len(suffix)
                                    ]
                                    if mid:
                                        build_room_erased_ids.add(mid)
                                    break
            else:  # pragma: no cover — standing implies the above
                raise ErasureRefused(
                    f"Deletion refused: the standing operation's "
                    f"lifecycle state ({lifecycle}) cannot resume. "
                    "Nothing was deleted."
                )
        else:
            # Legacy generation: resume under landed behavior —
            # no classification is invented for it (FPC §7).
            new_generation = False
    elif lic is not None and lic.status == "terminated":
        if records.completed is not None:
            # Verified no-op: report the standing completion state
            # rather than pretending a second erasure occurred.
            completed = records.completed
            # T-X23 invariant: a work row standing beside a
            # completed record (the staged-write seal seam) is
            # destroyed on sight. Under this build's
            # one-transaction seal the state is unrepresentable;
            # the cleanup is kept as the invariant's enforcement.
            if identity_store.has_operation_work(completed.operation_id):
                identity_store.delete_operation_work(completed.operation_id)
            if completed.coverage_id is not None:
                # New-generation completion: speak its bound
                # coverage, rendered by id after hash verification.
                rendered = render_bound_coverage(
                    completed.coverage_id, completed.coverage_sha256
                )
                if rendered is None:
                    raise ErasureRefused(
                        "Deletion refused: the completed operation's "
                        "coverage binding does not verify against "
                        "the registry, so no coverage language can "
                        "be issued for it. Nothing was deleted."
                    )
                return _user_receipt(
                    identity_store,
                    license_id=completed.license_id or license_id,
                    counts=completed.counts,
                    stores={
                        name: "verified"
                        for name in _generation_stores(completed.scope)
                    },
                    coverage=rendered,
                )
            # Legacy completion: the coverage text is reproduced
            # from the preserved registry entry, LABELLED as
            # reproduced — the record contains no bound statement
            # and none is claimed for it (FPC §7).
            return _user_receipt(
                identity_store,
                license_id=completed.license_id or license_id,
                counts=completed.counts,
                stores={
                    name: "verified"
                    for name in _generation_stores(completed.scope)
                },
                coverage=COVERAGE_STATEMENT,
                extra={"coverage_note": LEGACY_REPLAY_LABEL},
            )
        raise ErasureRefused(
            "Deletion refused: the license is terminated but neither "
            "an operation record nor a completion receipt stands — "
            "a state this protocol cannot produce. Nothing was deleted."
        )
    else:
        # Fresh operation: an active, signature-verifying license
        # is required (§9.1). No standing consent-scope grant is
        # required: the standing delete:execute pre-grant was
        # retired (founder ruling 2026-12-07, Autonomy Q1) — the
        # act itself authorizes the operation: the caller's
        # verified typed-DELETE confirmation of the operation's
        # scope and consequences (the bound coverage statement),
        # under the authenticated session that resolved to the
        # owner above. The authorization is per-operation and
        # expires with it; nothing standing is created or drawn on.
        if (
            lic is None
            or lic.status != "active"
            or not verify_license(store=identity_store)
        ):
            raise ErasureRefused(
                "Deletion refused: there is no active, "
                "signature-verifying identity license. Nothing was "
                "deleted."
            )
        # A tombstone standing with no operation record is an
        # anomaly this protocol cannot produce (the record is
        # written before either tombstone): fail closed rather
        # than silently override an existing barrier.
        for store_obj, name in (
            (narrative_store, "narrative"),
            (observation_store, "observations"),
            (prov_store, "provenance"),
        ):
            if store_obj is None:
                continue
            if store_obj.get_erasure_tombstone(user) is not None:
                raise ErasureRefused(
                    f"Deletion refused: an erasure tombstone stands "
                    f"in the {name} store with no operation record. "
                    "Nothing was deleted."
                )
        # Step 0: the operation record fixes T before the first
        # tombstone (§9.4). Gate B Increment 1: a fresh operation
        # is new-generation — the per-store source fingerprint is
        # computed first (read-only) and bound into the signed
        # opening row together with the generation token and the
        # coverage binding; the classification phase follows
        # immediately, before any barrier or content step.
        operation_id = f"op-{uuid4().hex[:12]}"
        boundary = _utcnow()
        # A caller-recorded binding (account closure's, resolved
        # at its initiation) opens the fresh operation under THAT
        # generation — its manifest, its coverage — never the
        # registry's current one. An unbindable token refuses
        # here, before any destructive step.
        if bind_token is not None:
            if not _is_classified_generation(bind_token):
                raise ErasureRefused(
                    "Deletion refused: the operation binding the "
                    f"caller recorded ({bind_token}) is not a "
                    "classified generation this build can bind. "
                    "Nothing was deleted."
                )
            op_stores = _generation_stores(bind_token)
            stores_status = {
                name: "not-attempted" for name in op_stores
            }
        bound_fingerprint = _compute_fingerprint(user, op_stores, **readset)
        if bind_token is not None:
            cov_id, cov_sha = _generation_coverage_binding(bind_token)
            binding = dict(
                scope_token=bind_token,
                scope_version=_GENERATIONS[bind_token][0],
                coverage_id=cov_id,
                coverage_sha256=cov_sha,
                source_fingerprint=bound_fingerprint,
            )
        else:
            cov_id, cov_sha = _coverage_binding()
            binding = dict(
                scope_token=OPERATION_TOKEN,
                scope_version=OPERATION_SCOPE_VERSION,
                coverage_id=cov_id,
                coverage_sha256=cov_sha,
                source_fingerprint=bound_fingerprint,
            )
        _save_operation_row(
            identity_store,
            license_id=license_id,
            operation_id=operation_id,
            status="opened",
            covered_user=user,
            erased_at=boundary,
            stores=stores_status,
            counts={},
            **binding,
        )
        classification_sha = _run_classification_phase(
            identity_store=identity_store,
            license_id=license_id,
            operation_id=operation_id,
            covered_user=user,
            erased_at=boundary,
            stores_status=stores_status,
            bound_fingerprint=bound_fingerprint,
            binding=binding,
            readset=readset,
            stores=op_stores,
        )
        latest_status = "classified"

    # -- Execution gate + executing row (new-generation only). ----
    # Classification is not a purely observational safeguard
    # (founder's Gate B condition; closure note §1): before the
    # `executing` row is appended — the last moment before
    # destructive execution is possible — every store whose step
    # has not already executed must still match its bound
    # fingerprint portion. The build room admits one further
    # shape (a file store's deletions cannot roll back): a
    # strict sub-state of its bound classification is the
    # operation's own interrupted partial work, admitted through
    # the same check the step's gate applies. A mismatch refuses here, with zero
    # destructive writes anywhere; the operation stays classified
    # and its exits are resume (state settled) or abandonment.
    if new_generation:
        current = _compute_fingerprint(user, op_stores, **readset)
        for name in op_stores:
            if current.get(name) == bound_fingerprint.get(name):
                continue
            if _already_executed(name, user, readset):
                continue
            if name == "build_room" and _build_room_gate(
                user,
                bound_portion=bound_fingerprint.get(name, ""),
                bound_files=build_room_bound_files,
                bound_tables=build_room_bound_tables,
                readset=readset,
            ):
                # The one resumption shape a directory of
                # deletions admits at this gate: the standing
                # state is the operation's own partial work — a
                # strict sub-state of the bound classification
                # (an interrupted erase deleted some classified
                # files and nothing else). The step's own gate
                # re-checks the same shape inside the step; this
                # gate admits exactly that shape so the resume
                # can reach it. Any addition or growth still
                # refuses here, before any destructive step.
                continue
            raise ErasureRefused(
                    f"Deletion refused: the {name} store's state "
                    "no longer matches the fingerprint the "
                    "operation's classification binds, and the "
                    "store does not stand executed under this "
                    "operation. Execution is refused before any "
                    "destructive step; the operation remains "
                    "classified. Nothing was deleted."
                )
        if latest_status != "executing":
            _save_operation_row(
                identity_store,
                license_id=license_id,
                operation_id=operation_id,
                status="executing",
                covered_user=user,
                erased_at=boundary,
                stores=stores_status,
                counts={},
                classification_sha256=classification_sha,
                **binding,
            )
            latest_status = "executing"

    def _refusal_recorder(store_name: str):
        """Four-gap §1(d): a boundary refusal is recorded in the
        identity store AFTER the rollback completes — never inside
        the boundary that failed — with that store's standing
        refused."""

        def record(reason: str) -> None:
            logger.warning(
                "erasure %s: %s step refused at its boundary: %s",
                operation_id,
                store_name,
                reason,
            )
            try:
                refused = dict(stores_status)
                refused[store_name] = "refused"
                _save_operation_row(
                    identity_store,
                    license_id=license_id,
                    operation_id=operation_id,
                    status="incomplete",
                    covered_user=user,
                    erased_at=boundary,
                    stores=refused,
                    counts={"boundary_refusal": store_name},
                    classification_sha256=classification_sha,
                    **binding,
                )
            except Exception:  # noqa: BLE001 — never mask the refusal
                logger.exception(
                    "erasure %s: boundary refusal for %s could not "
                    "be recorded",
                    operation_id,
                    store_name,
                )

        return record

    # -- Barrier-integrity pre-step (§9.4): reconcile the barriers
    # against the record before the content steps. Missing barriers
    # are written at the record's T; a divergent tombstone is
    # rewritten to the record's T and the discrepancy reported (in
    # the operation rows and as a count on the receipt — a
    # timestamp is never chosen here, only copied from the record).
    discrepancies: list[str] = []
    for store_obj, name in (
        (narrative_store, "narrative"),
        (observation_store, "observations"),
        (prov_store, "provenance"),
    ):
        if store_obj is None or (
            name == "provenance" and "provenance" not in op_stores
        ):
            # The registry barrier belongs only to operations
            # whose manifest covers the registry: a prior
            # generation's resume never writes one.
            continue
        tomb = store_obj.get_erasure_tombstone(user)
        if tomb is None:
            store_obj.write_erasure_tombstone(user, boundary, operation_id)
        elif tomb["erased_at"] != boundary:
            store_obj.rewrite_erasure_tombstone(user, boundary, operation_id)
            discrepancies.append(name)
    if discrepancies:
        counts["barrier_discrepancies"] = len(discrepancies)
        logger.warning(
            "erasure %s: tombstone(s) %s disagreed with the signed "
            "operation record and were reconciled to its boundary %s",
            operation_id,
            ", ".join(discrepancies),
            boundary,
        )

    # -- Meeting rows for culmination provenance (§9.3), read
    # BEFORE the step phase (moved in /1.6): the flow is outside
    # the narrative package, so it may read the meeting store.
    # Under /1.6 the meetings step erases the meeting rows, so a
    # read taken at verification time (the pre-/1.6 placement)
    # would find nothing and meeting origins would fail closed
    # for material that was legitimately erased by this very
    # operation. The read is read-only; for earlier generations
    # behaviour is unchanged, since their meetings were never
    # erased. Any failure leaves meeting origins unresolvable,
    # which fails closed in the audit.
    meeting_rows = None
    try:
        if meet_store is not None:
            meeting_rows = meet_store.meetings_for(user)
        else:
            from local_ai.conversation.meeting import MeetingStore

            _meeting_store = MeetingStore()
            try:
                meeting_rows = _meeting_store.meetings_for(user)
            finally:
                _meeting_store.close()
    except Exception:  # noqa: BLE001 — fail closed, recorded below
        logger.warning(
            "erasure %s: meeting rows unavailable for the provenance "
            "audit; meeting origins will fail closed",
            operation_id,
        )

    # -- Per-store steps, fixed order (§8.2 step 3). ---------------
    failures: dict[str, str] = {}
    try:
        counts.update(
            _wipe_presence(
                presence_store=presence_store,
                presence_upload_root=presence_upload_root,
                presence_db_path=presence_db_path,
            )
        )
        stores_status["presence"] = "deleted"
    except Exception as exc:  # noqa: BLE001 — recorded, not hidden
        failures["presence"] = str(exc)
        stores_status["presence"] = "incomplete"
    try:
        # Caller-owned boundary (four-gap §1; closure correction
        # §1): the gate check, the destructive step, and the
        # step's own recount run inside one BEGIN IMMEDIATE
        # transaction on the narrative store's file. This is the
        # footprint §3.5 named exception: the step's internal
        # per-thread commits are suppressed into the boundary, so
        # a mid-step failure now rolls the whole step back instead
        # of leaving partial progress durable; final states,
        # dispositions, counts, and receipts are unchanged.
        with StoreBoundary(
            narrative_store.boundary_state,
            narrative_store._conn,
            gate=(
                (
                    lambda: _store_gate(
                        "narrative",
                        user,
                        bound_portion=bound_fingerprint.get(
                            "narrative", ""
                        ),
                        readset=readset,
                    )
                )
                if new_generation
                else None
            ),
            on_refusal=_refusal_recorder("narrative"),
        ) as narrative_boundary:
            erase_report = narrative_store.erase_user_material(
                user,
                erased_at=boundary,
                operation_id=operation_id,
                log_path=log_path,
            )
            narrative_boundary.assert_intact()
        counts["narrative_threads"] = erase_report["threads_deleted"]
        counts["narrative_rows"] = (
            erase_report["rows_deleted"] - erase_report["threads_deleted"]
        )
        # Steward D1 (packet §8.2 point 1(e)): the receipt's
        # counts extend to the candidate-mention families in the
        # same counts-only form — numbers from the erase report's
        # per-table recount difference, never names or forms.
        per_table = erase_report.get("per_table", {})
        counts["narrative_candidate_mentions"] = per_table.get(
            "steward_candidate_mentions", 0
        )
        counts["narrative_candidate_sightings"] = per_table.get(
            "steward_candidate_sightings", 0
        )
        counts["narrative_candidate_memberships"] = per_table.get(
            "steward_candidate_membership", 0
        )
        counts["narrative_candidate_acts"] = per_table.get(
            "steward_candidate_acts", 0
        )
        stores_status["narrative"] = "deleted"
    except Exception as exc:  # noqa: BLE001
        failures["narrative"] = str(exc)
        stores_status["narrative"] = "incomplete"
    try:
        with StoreBoundary(
            observation_store.boundary_state,
            observation_store._conn,
            gate=(
                (
                    lambda: _store_gate(
                        "observations",
                        user,
                        bound_portion=bound_fingerprint.get(
                            "observations", ""
                        ),
                        readset=readset,
                    )
                )
                if new_generation
                else None
            ),
            on_refusal=_refusal_recorder("observations"),
        ) as observations_boundary:
            deleted_observations = observation_store.delete_for_user(user)
            if observation_store.count_for_user(user) != 0:
                observation_store.boundary_state.mark_rollback_only(
                    "observations recount inside the boundary is "
                    "not zero after delete_for_user"
                )
            observations_boundary.assert_intact()
        counts["observations"] = deleted_observations
        stores_status["observations"] = "deleted"
    except Exception as exc:  # noqa: BLE001
        failures["observations"] = str(exc)
        stores_status["observations"] = "incomplete"
    if "conversations" in op_stores:
        # The conversations step (DEC-2, /1.6): composed like the
        # VE/development steps — the gate check, the store's OWN
        # erase primitive, and the step's own recount inside one
        # caller-owned BEGIN IMMEDIATE boundary on the store's
        # connection. The primitive deletes every classified
        # table outright (the in-store derivatives — summaries,
        # extractions, interpretations, uploaded-document
        # material — are in the erase set, never survivors), and
        # a nonzero recount inside the boundary marks it
        # rollback-only, refusing the whole step.
        try:
            if conv_store is None:
                counts["conversations_rows"] = 0
                stores_status["conversations"] = "deleted"
            else:
                with StoreBoundary(
                    conv_store.boundary_state,
                    conv_store._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "conversations",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "conversations", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("conversations"),
                ) as conv_boundary:
                    erased_conv = conv_store.erase_user_material(user)
                    recount_conv = conv_store.erasure_recount(user)
                    if recount_conv["total"] != 0:
                        conv_boundary.mark_rollback_only(
                            "conversations recount inside the "
                            "boundary is not zero after "
                            "erase_user_material"
                        )
                    conv_boundary.assert_intact()
                counts["conversations_rows"] = sum(erased_conv.values())
                stores_status["conversations"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["conversations"] = str(exc)
            stores_status["conversations"] = "incomplete"
    if "meetings" in op_stores:
        # The meetings step (DEC-2, /1.6): composed exactly like
        # the conversations step — gate, the store's OWN erase
        # primitive (meeting archives included: archival
        # immutability does not prohibit authorized erasure), and
        # the step's own recount inside one caller-owned boundary,
        # rollback-only on a nonzero recount.
        try:
            if meet_store is None:
                counts["meetings_rows"] = 0
                stores_status["meetings"] = "deleted"
            else:
                with StoreBoundary(
                    meet_store.boundary_state,
                    meet_store._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "meetings",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "meetings", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("meetings"),
                ) as meet_boundary:
                    erased_meet = meet_store.erase_user_material(user)
                    recount_meet = meet_store.erasure_recount(user)
                    if recount_meet["total"] != 0:
                        meet_boundary.mark_rollback_only(
                            "meetings recount inside the boundary "
                            "is not zero after erase_user_material"
                        )
                    meet_boundary.assert_intact()
                counts["meetings_rows"] = sum(erased_meet.values())
                stores_status["meetings"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["meetings"] = str(exc)
            stores_status["meetings"] = "incomplete"
    if "chalk" in op_stores:
        # The chalk step (DEC-2 derivative closure, /1.7):
        # composed exactly like the conversations step — gate,
        # the store's OWN erase primitive (the drawings are the
        # conversation's derivative marks; they erase with the
        # conversation material they derive from), and the
        # step's own recount inside one caller-owned boundary,
        # rollback-only on a nonzero recount.
        try:
            if chalk_store_r is None:
                counts["chalk_rows"] = 0
                stores_status["chalk"] = "deleted"
            else:
                with StoreBoundary(
                    chalk_store_r.boundary_state,
                    chalk_store_r._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "chalk",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "chalk", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("chalk"),
                ) as chalk_boundary:
                    erased_chalk = chalk_store_r.erase_user_material(user)
                    recount_chalk = chalk_store_r.erasure_recount(user)
                    if recount_chalk["total"] != 0:
                        chalk_boundary.mark_rollback_only(
                            "chalk recount inside the boundary is "
                            "not zero after erase_user_material"
                        )
                    chalk_boundary.assert_intact()
                counts["chalk_rows"] = sum(erased_chalk.values())
                stores_status["chalk"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["chalk"] = str(exc)
            stores_status["chalk"] = "incomplete"
    if "followthrough" in op_stores:
        # The follow-through step (DEC-2 derivative closure,
        # /1.7): composed exactly like the conversations step —
        # gate, the store's OWN erase primitive (commitments
        # with their verbatim source quotes of the visitor's
        # words included: the quote erases with the conversation
        # material it was taken from), and the step's own
        # recount inside one caller-owned boundary,
        # rollback-only on a nonzero recount.
        try:
            if followthrough_store_r is None:
                counts["followthrough_rows"] = 0
                stores_status["followthrough"] = "deleted"
            else:
                with StoreBoundary(
                    followthrough_store_r.boundary_state,
                    followthrough_store_r._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "followthrough",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "followthrough", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("followthrough"),
                ) as ft_boundary:
                    erased_ft = followthrough_store_r.erase_user_material(
                        user
                    )
                    recount_ft = followthrough_store_r.erasure_recount(user)
                    if recount_ft["total"] != 0:
                        ft_boundary.mark_rollback_only(
                            "followthrough recount inside the "
                            "boundary is not zero after "
                            "erase_user_material"
                        )
                    ft_boundary.assert_intact()
                counts["followthrough_rows"] = sum(erased_ft.values())
                stores_status["followthrough"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["followthrough"] = str(exc)
            stores_status["followthrough"] = "incomplete"
    if "feedback" in op_stores:
        # The response-feedback step (DEC-2 derivative closure,
        # /1.7): composed exactly like the conversations step —
        # gate, the store's OWN erase primitive (the visitor's
        # own ratings and notes on responses in their
        # conversations), and the step's own recount inside one
        # caller-owned boundary, rollback-only on a nonzero
        # recount.
        try:
            if feedback_store_r is None:
                counts["feedback_rows"] = 0
                stores_status["feedback"] = "deleted"
            else:
                with StoreBoundary(
                    feedback_store_r.boundary_state,
                    feedback_store_r._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "feedback",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "feedback", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("feedback"),
                ) as fb_boundary:
                    erased_fb = feedback_store_r.erase_user_material(user)
                    recount_fb = feedback_store_r.erasure_recount(user)
                    if recount_fb["total"] != 0:
                        fb_boundary.mark_rollback_only(
                            "feedback recount inside the boundary "
                            "is not zero after erase_user_material"
                        )
                    fb_boundary.assert_intact()
                counts["feedback_rows"] = sum(erased_fb.values())
                stores_status["feedback"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["feedback"] = str(exc)
            stores_status["feedback"] = "incomplete"
    if "vision_execution" in op_stores:
        # The VE step (S4 governance completion): composed like
        # the other store steps — the gate check, the wipe, and
        # the step's own recount inside one caller-owned BEGIN
        # IMMEDIATE boundary on the VE store's own connection.
        # The wipe is the VE store's own primitive over the
        # classified target set (the owner's rows across the
        # record architecture; another user's rows are never
        # targets), and a nonzero recount inside the boundary
        # marks it rollback-only, refusing the whole step.
        try:
            if ve_conn is None:
                # No VE database exists: nothing to erase, and
                # the step has not created one.
                counts["vision_execution_rows"] = 0
                stores_status["vision_execution"] = "deleted"
            else:
                from local_ai.vision_execution import (
                    storage as ve_storage,
                )

                ve_erased_ids.update(
                    ve_storage.ve_erasure_erased_ids(ve_conn, user)
                )
                with StoreBoundary(
                    _VE_BOUNDARY_STATE,
                    ve_conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "vision_execution",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "vision_execution", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("vision_execution"),
                ) as ve_boundary:
                    wiped = ve_storage.ve_erasure_wipe(ve_conn, user)
                    recount = ve_storage.ve_erasure_recount(
                        ve_conn, user
                    )
                    if any(recount.values()):
                        ve_boundary.mark_rollback_only(
                            "vision execution recount inside the "
                            "boundary is not zero after the wipe"
                        )
                    ve_boundary.assert_intact()
                counts["vision_execution_rows"] = sum(wiped.values())
                stores_status["vision_execution"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["vision_execution"] = str(exc)
            stores_status["vision_execution"] = "incomplete"
    if "activity" in op_stores:
        # The activity step (A2 durable transport): composed like
        # the other store steps — the gate check, the wipe, and
        # the step's own recount. The store is the durable JSONL
        # record, so there is no SQLite boundary; the wipe
        # primitive's atomic replace gives the step its
        # executed-or-untouched shape (the presence step's shape,
        # one store over), and the gate is evaluated before the
        # rewrite exactly as the boundary steps evaluate theirs.
        try:
            from local_ai import activity as activity_mod

            if new_generation and not _store_gate(
                "activity",
                user,
                bound_portion=bound_fingerprint.get("activity", ""),
                readset=readset,
            ):
                raise RuntimeError(
                    "activity gate refused: the record no longer "
                    "matches the classification and does not stand "
                    "executed"
                )
            activity_erased_ids.update(
                event.id
                for event in activity_mod.activity_events_for_actor(
                    user, log_path
                )
            )
            removed_activity = activity_mod.activity_erase_for_actor(
                user, log_path
            )
            if (
                activity_mod.activity_event_count_for_actor(user, log_path)
                != 0
            ):
                raise RuntimeError(
                    "activity recount inside the step is not zero "
                    "after the wipe"
                )
            counts["activity_events"] = removed_activity
            stores_status["activity"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["activity"] = str(exc)
            stores_status["activity"] = "incomplete"
    if "development" in op_stores:
        # The development step (the character-development join):
        # composed like the VE step — the gate check, the store's
        # OWN erase primitive, and the step's own recount inside
        # one caller-owned BEGIN IMMEDIATE boundary on the store's
        # connection. The primitive reduces lineage rows to
        # content-free tombstones and deletes content rows
        # outright; the recount is the census's actionable count,
        # and a nonzero recount inside the boundary marks it
        # rollback-only, refusing the whole step.
        try:
            if dev_store is None:
                # No development database exists: nothing to
                # erase, and the step has not created one.
                counts["development_rows"] = 0
                stores_status["development"] = "deleted"
            else:
                with StoreBoundary(
                    dev_store.boundary_state,
                    dev_store._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "development",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "development", ""

                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("development"),
                ) as dev_boundary:
                    erased = dev_store.erase_user_material(user)
                    recount = dev_store.erasure_census(user)
                    if recount["actionable"] != 0:
                        dev_boundary.mark_rollback_only(
                            "development recount inside the "
                            "boundary is not zero after "
                            "erase_user_material"
                        )
                    dev_boundary.assert_intact()
                counts["development_rows"] = sum(erased.values())
                stores_status["development"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["development"] = str(exc)
            stores_status["development"] = "incomplete"
    if "personality" in op_stores:
        # The personality step (DEC-3, /1.6): composed like the
        # development step — gate, the store's OWN erase
        # primitive, and the step's own recount inside one
        # caller-owned boundary. The primitive deletes the
        # visitor's rows outright in every classified table
        # (versions, candidates, snapshots, weights, settings);
        # foundational character definitions live outside this
        # database as code constants and cannot be reached here.
        try:
            if pers_store is None:
                counts["personality_rows"] = 0
                stores_status["personality"] = "deleted"
            else:
                with StoreBoundary(
                    pers_store.boundary_state,
                    pers_store._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "personality",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "personality", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("personality"),
                ) as pers_boundary:
                    erased_pers = pers_store.erase_user_material(user)
                    recount_pers = pers_store.erasure_recount(user)
                    if recount_pers["total"] != 0:
                        pers_boundary.mark_rollback_only(
                            "personality recount inside the "
                            "boundary is not zero after "
                            "erase_user_material"
                        )
                    pers_boundary.assert_intact()
                counts["personality_rows"] = sum(erased_pers.values())
                stores_status["personality"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["personality"] = str(exc)
            stores_status["personality"] = "incomplete"
    if "agent_intake" in op_stores:
        # The agent-intake step (DEC-4, /1.6): the intake
        # footprint spans TWO sqlite files (agents.db,
        # render_jobs.db) plus TWO JSONL sidecars (corrections,
        # usage), so no single caller-owned boundary can stand
        # over it. Composition follows the presence step's
        # precedent for the file parts: the gate is evaluated
        # before any write (exactly as the activity step
        # evaluates its gate before its rewrite); the sqlite
        # parts commit per file inside the intake module's own
        # erase primitive; the JSONL parts are rewritten by
        # atomic replace, preserving every retained line
        # byte-for-byte. The step's executed-or-untouched shape
        # is therefore per-file, not cross-file — and the
        # independent recount in verification (determinate
        # entries zero; retained entries are the executed
        # end-state) is what the receipt's claim rests on.
        try:
            from local_ai.agent_intake import erasure as intake_erasure

            if new_generation and not _store_gate(
                "agent_intake",
                user,
                bound_portion=bound_fingerprint.get("agent_intake", ""),
                readset=readset,
            ):
                raise RuntimeError(
                    "agent intake gate refused: the footprint no "
                    "longer matches the classification and does "
                    "not stand executed"
                )
            intake_report = intake_erasure.erase_for_user(
                user, **intake_kwargs
            )
            intake_recount = intake_erasure.erasure_recount(
                user, **intake_kwargs
            )
            if intake_recount["determinate_entries"] != 0:
                raise RuntimeError(
                    "agent intake recount inside the step is not "
                    "zero (determinate entries remain) after "
                    "erase_for_user"
                )
            counts["agent_intake_agents"] = intake_report["agents"]
            counts["agent_intake_claims"] = intake_report["claims"]
            counts["agent_intake_render_jobs"] = intake_report[
                "render_jobs"
            ]
            counts["agent_intake_render_jobs_detached"] = intake_report[
                "render_jobs_detached"
            ]
            counts["agent_intake_claims_detached"] = intake_report[
                "claims_detached"
            ]
            counts["agent_intake_fields_redacted"] = intake_report[
                "fields_redacted"
            ]
            counts["agent_intake_corrections_lines"] = intake_report[
                "corrections_lines"
            ]
            counts["agent_intake_usage_lines"] = intake_report[
                "usage_lines"
            ]
            counts["agent_intake_retained_entries"] = intake_recount[
                "retained_entries"
            ]
            stores_status["agent_intake"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["agent_intake"] = str(exc)
            stores_status["agent_intake"] = "incomplete"
    if "isp_docgen" in op_stores:
        # The ISP workspace step (founder's ruling 2026-12-10
        # §VII, /1.9): composed like the personality step — the
        # gate check, the store's OWN erase primitive, and the
        # step's own recount inside one caller-owned BEGIN
        # IMMEDIATE boundary on the store's connection. The
        # primitive deletes the covered user's rows outright in
        # every classified table — token maps first, so the
        # restoration capability dies before anything else —
        # and a nonzero recount inside the boundary marks it
        # rollback-only, refusing the whole step.
        try:
            if docgen_store_r is None:
                # No workspace database exists: nothing to
                # erase, and the step has not created one.
                counts["isp_docgen_rows"] = 0
                stores_status["isp_docgen"] = "deleted"
            else:
                with StoreBoundary(
                    docgen_store_r.boundary_state,
                    docgen_store_r._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "isp_docgen",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "isp_docgen", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("isp_docgen"),
                ) as docgen_boundary:
                    erased_docgen = docgen_store_r.erase_user_material(
                        user
                    )
                    recount_docgen = docgen_store_r.erasure_recount(
                        user
                    )
                    if recount_docgen["total"] != 0:
                        docgen_boundary.mark_rollback_only(
                            "isp_docgen recount inside the "
                            "boundary is not zero after "
                            "erase_user_material"
                        )
                    docgen_boundary.assert_intact()
                counts["isp_docgen_rows"] = sum(erased_docgen.values())
                stores_status["isp_docgen"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["isp_docgen"] = str(exc)
            stores_status["isp_docgen"] = "incomplete"
    if "palace_layout" in op_stores:
        # The palace layout step (consolidated erasure
        # correction, /1.10): composed like the workspace step —
        # the gate check, the store's OWN erase primitive, and
        # the step's own recount inside one caller-owned BEGIN
        # IMMEDIATE boundary on the store's connection. The
        # primitive deletes the covered user's layout rows
        # outright, so no derived geometry outlives the vision
        # execution projects it describes; a nonzero recount
        # inside the boundary marks it rollback-only, refusing
        # the whole step.
        try:
            if palace_layout_store_r is None:
                counts["palace_layout_rows"] = 0
                stores_status["palace_layout"] = "deleted"
            else:
                with StoreBoundary(
                    palace_layout_store_r.boundary_state,
                    palace_layout_store_r._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "palace_layout",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "palace_layout", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("palace_layout"),
                ) as palace_boundary:
                    erased_palace = (
                        palace_layout_store_r.erase_user_material(user)
                    )
                    recount_palace = (
                        palace_layout_store_r.erasure_recount(user)
                    )
                    if recount_palace["total"] != 0:
                        palace_boundary.mark_rollback_only(
                            "palace_layout recount inside the "
                            "boundary is not zero after "
                            "erase_user_material"
                        )
                    palace_boundary.assert_intact()
                counts["palace_layout_rows"] = sum(erased_palace.values())
                stores_status["palace_layout"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["palace_layout"] = str(exc)
            stores_status["palace_layout"] = "incomplete"
    if "twigs" in op_stores:
        # The twigs step (consolidated erasure correction,
        # /1.10): composed like the workspace step — gate, the
        # store's OWN erase primitive, and the step's own recount
        # inside one caller-owned boundary. The twigs are
        # derivative material (they exist because the user's
        # approved presence signals clustered in a domain), and
        # they erase in the same operation whose presence step
        # erases the signals they derive from — the derivative
        # closure DEC-2 established, extended to this store.
        try:
            if twigs_store_r is None:
                counts["twigs_rows"] = 0
                stores_status["twigs"] = "deleted"
            else:
                with StoreBoundary(
                    twigs_store_r.boundary_state,
                    twigs_store_r._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "twigs",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "twigs", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("twigs"),
                ) as twigs_boundary:
                    erased_twigs = twigs_store_r.erase_user_material(
                        user
                    )
                    recount_twigs = twigs_store_r.erasure_recount(user)
                    if recount_twigs["total"] != 0:
                        twigs_boundary.mark_rollback_only(
                            "twigs recount inside the boundary is "
                            "not zero after erase_user_material"
                        )
                    twigs_boundary.assert_intact()
                counts["twigs_rows"] = sum(erased_twigs.values())
                stores_status["twigs"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["twigs"] = str(exc)
            stores_status["twigs"] = "incomplete"
    if "you_profile" in op_stores:
        # The You-profile step (consolidated erasure correction,
        # /1.10): composed like the workspace step — gate, the
        # store's OWN erase primitive, and the step's own recount
        # inside one caller-owned boundary. The rows carry the
        # private echo names (which exist nowhere else) and the
        # pointer into the personality store's snapshots; they
        # erase in the same operation whose personality step
        # erases those snapshots, so neither the name nor a
        # dangling pointer survives.
        try:
            if you_profile_store_r is None:
                counts["you_profile_rows"] = 0
                stores_status["you_profile"] = "deleted"
            else:
                with StoreBoundary(
                    you_profile_store_r.boundary_state,
                    you_profile_store_r._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "you_profile",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "you_profile", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("you_profile"),
                ) as you_profile_boundary:
                    erased_you = you_profile_store_r.erase_user_material(
                        user
                    )
                    recount_you = you_profile_store_r.erasure_recount(
                        user
                    )
                    if recount_you["total"] != 0:
                        you_profile_boundary.mark_rollback_only(
                            "you_profile recount inside the "
                            "boundary is not zero after "
                            "erase_user_material"
                        )
                    you_profile_boundary.assert_intact()
                counts["you_profile_rows"] = sum(erased_you.values())
                stores_status["you_profile"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["you_profile"] = str(exc)
            stores_status["you_profile"] = "incomplete"
    if "pipeline" in op_stores:
        # The pipeline (journal) step (consolidated erasure
        # correction, /1.10): composed like the workspace step —
        # gate, the store's OWN erase primitive, and the step's
        # own recount inside one caller-owned boundary. The
        # primitive deletes the covered user's journal entries
        # (their own primary words) and derived taste profile
        # outright; the entries' provenance-registry twins are
        # erased by this same operation's registry step, which
        # runs after this one, so neither side of the pair can
        # survive the other. The store's retained-global table
        # (marker_stats) is outside the primitive's
        # classification by the §II governed exception and is
        # never touched.
        try:
            if pipeline_store_r is None:
                counts["pipeline_rows"] = 0
                stores_status["pipeline"] = "deleted"
            else:
                with StoreBoundary(
                    pipeline_store_r.boundary_state,
                    pipeline_store_r._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "pipeline",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "pipeline", ""
                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("pipeline"),
                ) as pipeline_boundary:
                    erased_pipeline = (
                        pipeline_store_r.erase_user_material(user)
                    )
                    recount_pipeline = (
                        pipeline_store_r.erasure_recount(user)
                    )
                    if recount_pipeline["total"] != 0:
                        pipeline_boundary.mark_rollback_only(
                            "pipeline recount inside the boundary "
                            "is not zero after erase_user_material"
                        )
                    pipeline_boundary.assert_intact()
                counts["pipeline_rows"] = sum(erased_pipeline.values())
                stores_status["pipeline"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["pipeline"] = str(exc)
            stores_status["pipeline"] = "incomplete"
    if "build_room" in op_stores:
        # The build-room step (consolidated erasure correction,
        # /1.10; owner-conditional mechanism, founder's
        # determinations 2026-12-10 §V): composed like the
        # activity step — the gate check, the census, the erase,
        # and the step's own recount, with no SQLite boundary
        # (the store is a directory of files; a directory of
        # deletions has no atomic-replace equivalent, so the
        # erase primitive collects per-file failures, a partial
        # execution reports incomplete here, and the step's gate
        # admits the sub-state resumption that completes it on a
        # later invocation). The step is owner-conditional: when
        # the erased user is not the owner account the room
        # operates under, the read set is defined as zero, the
        # step records the not-applicable outcome in its counts,
        # and the directory is not touched — the room is not
        # that account's material in any part.
        try:
            from local_ai.build_room import export as br_export

            _br_entries, _br_counts, br_payload = _store_readset(
                "build_room", user, **readset
            )
            if not br_payload.get("applicable"):
                counts["build_room_files"] = 0
                counts["build_room_applicable"] = False
                stores_status["build_room"] = "deleted"
            else:
                if new_generation and not _build_room_gate(
                    user,
                    bound_portion=bound_fingerprint.get(
                        "build_room", ""
                    ),
                    bound_files=build_room_bound_files,
                    bound_tables=build_room_bound_tables,
                    readset=readset,
                ):
                    raise RuntimeError(
                        "build room gate refused: the directory "
                        "no longer matches the classification and "
                        "does not stand executed or partially "
                        "executed under it"
                    )
                br_census = br_export.build_room_erasure_census(
                    build_room_dir_r
                )
                build_room_erased_ids.update(br_census["meeting_ids"])
                br_report = br_export.build_room_erase(build_room_dir_r)
                if br_report["failures"]:
                    raise RuntimeError(
                        "build room erase reported per-file "
                        f"failures: {br_report['failures']}"
                    )
                br_recount = br_export.build_room_erasure_recount(
                    build_room_dir_r
                )
                if br_recount["total"] != 0:
                    raise RuntimeError(
                        "build room recount inside the step is "
                        "not zero after the erase"
                    )
                counts["build_room_files"] = br_report["total"]
                counts["build_room_applicable"] = True
                stores_status["build_room"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["build_room"] = str(exc)
            stores_status["build_room"] = "incomplete"
    if "provenance" in op_stores:
        # The registry step (Foundation A): composed like the
        # other store steps — the gate check, the step, and the
        # step's own recount inside one caller-owned BEGIN
        # IMMEDIATE boundary on the registry store's connection.
        # The step executes the classification's determinate
        # dispositions (erase / sever / detach / recompute); held
        # rows are never written, and a nonzero determinate
        # recount inside the boundary marks it rollback-only.
        try:
            if prov_store is None:
                # No registry database exists: nothing to erase,
                # and the step has not created one.
                counts["provenance_artifacts"] = 0
                counts["provenance_held_records"] = 0
                stores_status["provenance"] = "deleted"
            else:
                # The audit's reference sets: this run's
                # classification, captured before the boundary
                # (the gate inside proves it is still the bound
                # one before anything is deleted).
                plan = prov_store.classify_for_erasure(user)
                prov_erased_ids.update(plan["erased_ids"])
                prov_erased_hashes.update(plan["erased_hashes"])
                prov_affected_ids.update(plan["affected_ids"])
                prov_held_ids.update(plan["held_ids"])
                with StoreBoundary(
                    prov_store.boundary_state,
                    prov_store._conn,
                    gate=(
                        (
                            lambda: _store_gate(
                                "provenance",
                                user,
                                bound_portion=bound_fingerprint.get(
                                    "provenance", ""

                                ),
                                readset=readset,
                            )
                        )
                        if new_generation
                        else None
                    ),
                    on_refusal=_refusal_recorder("provenance"),
                ) as prov_boundary:
                    prov_report = prov_store.erase_for_user(user)
                    prov_recount = prov_store.erasure_recount(user)
                    if prov_recount["determinate_entries"] != 0:
                        prov_boundary.mark_rollback_only(
                            "provenance recount inside the boundary "
                            "is not zero after erase_for_user"
                        )
                    prov_boundary.assert_intact()
                pc = prov_report["counts"]
                counts["provenance_artifacts"] = pc["artifacts"]
                counts["provenance_journal_twins"] = pc["journal_twins"]
                counts["provenance_links"] = pc["links"]
                counts["provenance_links_severed"] = pc["links_severed"]
                counts["provenance_events"] = pc["events"]
                counts["provenance_disputes"] = pc["disputes"]
                counts["provenance_reputation"] = pc["reputation"]
                counts["provenance_pointers_detached"] = pc[
                    "pointers_detached"
                ]
                counts["provenance_references_scrubbed"] = pc[
                    "references_scrubbed"
                ]
                counts["provenance_reach_recomputed"] = pc[
                    "reach_recomputed"
                ]
                counts["provenance_reach_recomputed_frozen"] = pc[
                    "reach_recomputed_frozen"
                ]
                counts["provenance_held_records"] = pc["held_records"]
                stores_status["provenance"] = "deleted"
        except Exception as exc:  # noqa: BLE001
            failures["provenance"] = str(exc)
            stores_status["provenance"] = "incomplete"

    try:
        with StoreBoundary(
            identity_store.boundary_state,
            identity_store._conn,
            gate=(
                (
                    lambda: _store_gate(
                        "identity",
                        user,
                        bound_portion=bound_fingerprint.get(
                            "identity", ""
                        ),
                        readset=readset,
                    )
                )
                if new_generation
                else None
            ),
            on_refusal=_refusal_recorder("identity"),
        ) as identity_boundary:
            n_scope_events = len(identity_store.list_scope_events())
            identity_store.clear_scope_events()
            identity_boundary.assert_intact()
            if lic is not None:
                identity_store.terminate_license()
        counts["scope_events"] = n_scope_events
        stores_status["identity"] = "deleted"
    except Exception as exc:  # noqa: BLE001
        failures["identity"] = str(exc)
        stores_status["identity"] = "incomplete"

    # -- Verification (§8.2 step 4 + §9.5): independent recount AND
    # a full-set provenance audit of the survivors, with the
    # bounded mop-up loop. Receipts are composed from these
    # numbers, never from the steps' own reports alone. (The
    # meeting rows the resolver needs were read BEFORE the step
    # phase — see above; under /1.6 they no longer exist here.)
    resolver = ProvenanceResolver(
        user,
        boundary,
        narrative_store=narrative_store,
        observation_store=observation_store,
        log_path=log_path,
        meeting_rows=meeting_rows,
    )
    if stores_status["presence"] == "deleted":
        pdata = _presence_data_dir()
        db_path = (
            Path(presence_db_path) if presence_db_path else pdata / "signals.db"
        )
        upload_root = (
            Path(presence_upload_root)
            if presence_upload_root
            else pdata / "uploads"
        )
        if not db_path.exists() and not upload_root.exists():
            stores_status["presence"] = "verified"
        else:
            stores_status["presence"] = "incomplete"
            failures.setdefault(
                "presence", "presence files remain after deletion"
            )
    if stores_status["narrative"] == "deleted":
        audit: dict[str, Any] = {"checked": 0, "removed": 0, "failures": []}
        verified = False
        for _ in range(_MAX_VERIFICATION_PASSES):
            audit = audit_narrative_store(narrative_store, user, resolver)
            recount = narrative_store.erasure_recount(user)
            if recount["total"] == 0 and not audit["failures"]:
                verified = True
                break
            if audit["removed"] == 0:
                break
        counts["narrative_audit_checked"] = audit["checked"]
        counts["narrative_audit_removed"] = audit["removed"]
        if verified:
            stores_status["narrative"] = "verified"
        else:
            stores_status["narrative"] = "incomplete"
            failures.setdefault(
                "narrative",
                "recount/provenance audit did not converge to zero",
            )
    if stores_status["observations"] == "deleted":
        audit_o: dict[str, Any] = {"checked": 0, "removed": 0, "failures": []}
        verified = False
        for _ in range(_MAX_VERIFICATION_PASSES):
            audit_o = audit_observation_store(
                observation_store, user, resolver
            )
            remaining = observation_store.count_for_user(user)
            if remaining == 0 and not audit_o["failures"]:
                verified = True
                break
            if audit_o["removed"] == 0:
                break
        counts["observations_audit_checked"] = audit_o["checked"]
        counts["observations_audit_removed"] = audit_o["removed"]
        if verified:
            stores_status["observations"] = "verified"
        else:
            stores_status["observations"] = "incomplete"
            failures.setdefault(
                "observations",
                "recount/provenance audit did not converge to zero",
            )
    if stores_status.get("conversations") == "deleted":
        # Verification is the independent recount (the
        # development precedent): no survivor-provenance audit
        # exists for this store — the eligibility audits cover
        # narrative, observations and the registry — and none is
        # claimed. The recount is complete verification here
        # because every covered table is user-keyed (or
        # parent-keyed through the user's own extraction jobs)
        # and deleted outright: zero rows for the user IS the
        # erased state.
        if conv_store is None:
            stores_status["conversations"] = "verified"
        else:
            recount = conv_store.erasure_recount(user)
            counts["conversations_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["conversations"] = "verified"
            else:
                stores_status["conversations"] = "incomplete"
                failures.setdefault(
                    "conversations", "recount did not converge to zero"
                )
    if stores_status.get("meetings") == "deleted":
        # Recount verification, same development precedent and
        # same reason as the conversations store above: every
        # covered table is user-keyed and deleted outright
        # (archives included), so a zero recount is the erased
        # state; no survivor audit exists for this store.
        if meet_store is None:
            stores_status["meetings"] = "verified"
        else:
            recount = meet_store.erasure_recount(user)
            counts["meetings_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["meetings"] = "verified"
            else:
                stores_status["meetings"] = "incomplete"
                failures.setdefault(
                    "meetings", "recount did not converge to zero"
                )
    if stores_status.get("chalk") == "deleted":
        # Recount verification, same development precedent and
        # same reason as the conversations store above: every
        # covered table is user-keyed and deleted outright, so a
        # zero recount is the erased state; no survivor audit
        # exists for this store and none is claimed.
        if chalk_store_r is None:
            stores_status["chalk"] = "verified"
        else:
            recount = chalk_store_r.erasure_recount(user)
            counts["chalk_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["chalk"] = "verified"
            else:
                stores_status["chalk"] = "incomplete"
                failures.setdefault(
                    "chalk", "recount did not converge to zero"
                )
    if stores_status.get("followthrough") == "deleted":
        # Recount verification, same development precedent: every
        # covered table is user-keyed and deleted outright —
        # commitments and their verbatim source quotes included —
        # so a zero recount is the erased state; no survivor
        # audit exists for this store and none is claimed.
        if followthrough_store_r is None:
            stores_status["followthrough"] = "verified"
        else:
            recount = followthrough_store_r.erasure_recount(user)
            counts["followthrough_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["followthrough"] = "verified"
            else:
                stores_status["followthrough"] = "incomplete"
                failures.setdefault(
                    "followthrough", "recount did not converge to zero"
                )
    if stores_status.get("feedback") == "deleted":
        # Recount verification, same development precedent: the
        # one covered table is user-keyed and deleted outright,
        # so a zero recount is the erased state; no survivor
        # audit exists for this store and none is claimed.
        if feedback_store_r is None:
            stores_status["feedback"] = "verified"
        else:
            recount = feedback_store_r.erasure_recount(user)
            counts["feedback_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["feedback"] = "verified"
            else:
                stores_status["feedback"] = "incomplete"
                failures.setdefault(
                    "feedback", "recount did not converge to zero"
                )
    if stores_status.get("vision_execution") == "deleted":
        if ve_conn is None:
            stores_status["vision_execution"] = "verified"
        else:
            from local_ai.vision_execution import storage as ve_storage

            audit_v: dict[str, Any] = {
                "checked": 0,
                "removed": 0,
                "failures": [],
            }
            verified = False
            for _ in range(_MAX_VERIFICATION_PASSES):
                audit_v = ve_storage.ve_erasure_audit_survivors(
                    ve_conn, user, ve_erased_ids
                )
                recount = ve_storage.ve_erasure_recount(ve_conn, user)
                if sum(recount.values()) == 0 and not audit_v["failures"]:
                    verified = True
                    break
                if audit_v["removed"] == 0:
                    break
            counts["vision_execution_audit_checked"] = audit_v["checked"]
            counts["vision_execution_audit_removed"] = audit_v["removed"]
            if verified:
                stores_status["vision_execution"] = "verified"
            else:
                stores_status["vision_execution"] = "incomplete"
                failures.setdefault(
                    "vision_execution",
                    "recount/provenance audit did not converge to zero",
                )
    if stores_status.get("activity") == "deleted":
        from local_ai import activity as activity_mod

        audit_a: dict[str, Any] = {"checked": 0, "removed": 0, "failures": []}
        verified = False
        reference_ids = ve_erased_ids | activity_erased_ids
        for _ in range(_MAX_VERIFICATION_PASSES):
            audit_a = activity_mod.activity_audit_survivors(
                user, reference_ids, log_path
            )
            recount_a = activity_mod.activity_event_count_for_actor(
                user, log_path
            )
            if recount_a == 0 and not audit_a["failures"]:
                verified = True
                break
            if audit_a["removed"] == 0:
                break
        counts["activity_audit_checked"] = audit_a["checked"]
        counts["activity_audit_removed"] = audit_a["removed"]
        if verified:
            stores_status["activity"] = "verified"
        else:
            stores_status["activity"] = "incomplete"
            failures.setdefault(
                "activity",
                "recount/provenance audit did not converge to zero",
            )
    if stores_status.get("development") == "deleted":
        # Verification for the development store is the
        # independent recount (the census's actionable count):
        # the store's rows are self-contained — its references
        # point outward at records this action does not erase —
        # so no survivor-provenance audit exists for it or is
        # claimed. Tombstone rows standing content-free are the
        # store's erased state, not a remainder.
        if dev_store is None:
            stores_status["development"] = "verified"
        else:
            recount = dev_store.erasure_census(user)
            counts["development_actionable_remaining"] = recount[
                "actionable"
            ]
            if recount["actionable"] == 0:
                stores_status["development"] = "verified"
            else:
                stores_status["development"] = "incomplete"
                failures.setdefault(
                    "development",
                    "recount did not converge to zero",
                )
    if stores_status.get("personality") == "deleted":
        # Recount verification, development precedent: the
        # store's rows are the visitor's own classified material
        # and its references do not create a survivor-audit
        # surface in the eligibility module, so no survivor
        # audit exists for it or is claimed; a zero recount over
        # every classified table is the erased state.
        if pers_store is None:
            stores_status["personality"] = "verified"
        else:
            recount = pers_store.erasure_recount(user)
            counts["personality_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["personality"] = "verified"
            else:
                stores_status["personality"] = "incomplete"
                failures.setdefault(
                    "personality", "recount did not converge to zero"
                )
    if stores_status.get("agent_intake") == "deleted":
        # Recount verification, development precedent: no
        # survivor-provenance audit exists for the intake
        # footprint (its stores are files, not participants in
        # the eligibility audits), so none is claimed. The
        # recount is the intake module's own: determinate
        # entries (erase / detach / redact) zero verifies the
        # step; retained entries — other users' holdings and
        # unattributed sidecar lines — are the executed
        # end-state and never count as residue.
        from local_ai.agent_intake import erasure as intake_erasure

        recount = intake_erasure.erasure_recount(user, **intake_kwargs)
        counts["agent_intake_determinate_remaining"] = recount[
            "determinate_entries"
        ]
        counts["agent_intake_retained_entries"] = recount[
            "retained_entries"
        ]
        if recount["determinate_entries"] == 0:
            stores_status["agent_intake"] = "verified"
        else:
            stores_status["agent_intake"] = "incomplete"
            failures.setdefault(
                "agent_intake",
                "recount did not converge to zero determinate entries",
            )
    if stores_status.get("isp_docgen") == "deleted":
        # Recount verification, development precedent: the
        # workspace store's rows are the covered user's own
        # classified material and its references do not create a
        # survivor-audit surface in the eligibility module, so no
        # survivor audit exists for it or is claimed; a zero
        # recount over every classified table is the erased
        # state.
        if docgen_store_r is None:
            stores_status["isp_docgen"] = "verified"
        else:
            recount = docgen_store_r.erasure_recount(user)
            counts["isp_docgen_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["isp_docgen"] = "verified"
            else:
                stores_status["isp_docgen"] = "incomplete"
                failures.setdefault(
                    "isp_docgen", "recount did not converge to zero"
                )
    if stores_status.get("palace_layout") == "deleted":
        # Recount verification, development precedent: the
        # store's rows are the covered user's own classified
        # material and its references do not create a
        # survivor-audit surface in the eligibility module, so
        # no survivor audit exists for it or is claimed; a zero
        # recount over every classified table is the erased
        # state. (The orphan question the step closes is
        # structural: the rows are gone with the account, so
        # none can outlive their vision execution projects.)
        if palace_layout_store_r is None:
            stores_status["palace_layout"] = "verified"
        else:
            recount = palace_layout_store_r.erasure_recount(user)
            counts["palace_layout_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["palace_layout"] = "verified"
            else:
                stores_status["palace_layout"] = "incomplete"
                failures.setdefault(
                    "palace_layout", "recount did not converge to zero"
                )
    if stores_status.get("twigs") == "deleted":
        # Recount verification, development precedent: no
        # survivor audit exists for the twigs store or is
        # claimed; a zero recount over its classified table is
        # the erased state — the derivative record is gone with
        # the presence material it derived from.
        if twigs_store_r is None:
            stores_status["twigs"] = "verified"
        else:
            recount = twigs_store_r.erasure_recount(user)
            counts["twigs_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["twigs"] = "verified"
            else:
                stores_status["twigs"] = "incomplete"
                failures.setdefault(
                    "twigs", "recount did not converge to zero"
                )
    if stores_status.get("you_profile") == "deleted":
        # Recount verification, development precedent: no
        # survivor audit exists for the You-profile store or is
        # claimed; a zero recount over its classified table is
        # the erased state — no echo row, and with it no
        # snapshot pointer, survives the personality erasure.
        if you_profile_store_r is None:
            stores_status["you_profile"] = "verified"
        else:
            recount = you_profile_store_r.erasure_recount(user)
            counts["you_profile_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["you_profile"] = "verified"
            else:
                stores_status["you_profile"] = "incomplete"
                failures.setdefault(
                    "you_profile", "recount did not converge to zero"
                )
    if stores_status.get("pipeline") == "deleted":
        # Recount verification, development precedent: no
        # survivor audit exists for the pipeline store in the
        # eligibility module or is claimed; a zero recount over
        # its classified tables is the erased state. The
        # journal's other half — the entries' registry twins —
        # is the registry step's own verification, over the
        # consistent post-step state of both stores.
        if pipeline_store_r is None:
            stores_status["pipeline"] = "verified"
        else:
            recount = pipeline_store_r.erasure_recount(user)
            counts["pipeline_remaining"] = recount["total"]
            if recount["total"] == 0:
                stores_status["pipeline"] = "verified"
            else:
                stores_status["pipeline"] = "incomplete"
                failures.setdefault(
                    "pipeline", "recount did not converge to zero"
                )
    if stores_status.get("build_room") == "deleted":
        # Recount + survivor-audit verification: when the step
        # was not applicable (the erased account is not the
        # room's owner), verification is the applicability
        # itself, re-resolved — the directory was never this
        # operation's to touch, and its standing content is the
        # owner's, not residue. When it applied, the store's
        # recount must be zero AND the survivor audit clean: no
        # record-class file remains anywhere under the directory
        # (migration backups included) and no surviving file
        # references an erased meeting id.
        _br_e, _br_c, br_v_payload = _store_readset(
            "build_room", user, **readset
        )
        if not br_v_payload.get("applicable"):
            stores_status["build_room"] = "verified"
        else:
            from local_ai.build_room import export as br_export

            recount = br_export.build_room_erasure_recount(
                build_room_dir_r
            )
            audit = br_export.build_room_audit_survivors(
                build_room_dir_r, build_room_erased_ids
            )
            counts["build_room_remaining"] = recount["total"]
            counts["build_room_audit_checked"] = audit["checked"]
            if recount["total"] == 0 and not audit["failures"]:
                stores_status["build_room"] = "verified"
            else:
                stores_status["build_room"] = "incomplete"
                failures.setdefault(
                    "build_room",
                    "recount/survivor audit did not converge to "
                    f"zero: {audit['failures']}",
                )
    if stores_status.get("provenance") == "deleted":
        if prov_store is None:
            stores_status["provenance"] = "verified"
        else:
            audit_p: dict[str, Any] = {
                "checked": 0,
                "removed": 0,
                "failures": [],
            }
            verified = False
            for _ in range(_MAX_VERIFICATION_PASSES):
                audit_p = audit_provenance_store(
                    prov_store,
                    user,
                    erased_ids=prov_erased_ids,
                    erased_hashes=prov_erased_hashes,
                    held_ids=prov_held_ids,
                )
                prov_recount = prov_store.erasure_recount(user)
                if (
                    prov_recount["determinate_entries"] == 0
                    and not audit_p["failures"]
                ):
                    verified = True
                    break
                # Mop-up: residue the audit can name is swept by
                # the store's own reference sweep, then re-audited.
                scrubbed = prov_store.scrub_erased_references(
                    prov_erased_ids,
                    prov_erased_hashes,
                    held_ids=prov_held_ids,
                )
                if scrubbed == 0:
                    break
            counts["provenance_audit_checked"] = audit_p["checked"]
            held_records = counts.get("provenance_held_records", 0)
            if verified and held_records:
                # Determinate material is erased and verified;
                # the store is incomplete SOLELY on the hold —
                # the receipt speaks the hold clause (§5.3), and
                # the held rows stand byte-identical.
                prov_hold_only = True
                stores_status["provenance"] = "incomplete"
                failures.setdefault(
                    "provenance",
                    f"{held_records} registered records held "
                    "(jointly held material is never deleted by "
                    "this operation)",
                )
            elif verified:
                stores_status["provenance"] = "verified"
            else:
                stores_status["provenance"] = "incomplete"
                failures.setdefault(
                    "provenance",
                    "recount/provenance audit did not converge to zero",

                )
    if stores_status["identity"] == "deleted":
        lic_after = identity_store.get_license()
        if not identity_store.list_scope_events() and (
            lic_after is None or lic_after.status == "terminated"
        ):
            stores_status["identity"] = "verified"
        else:
            stores_status["identity"] = "incomplete"
            failures.setdefault(
                "identity", "ledger not empty or license not terminated"
            )

    # -- VACUUM (§8.2 step 5): file hygiene for this store's file.
    for store_obj, name in (
        (narrative_store, "narrative"),
        (observation_store, "observations"),
        (prov_store, "provenance"),
        (conv_store, "conversations"),
        (meet_store, "meetings"),
        (chalk_store_r, "chalk"),
        (followthrough_store_r, "followthrough"),
        (feedback_store_r, "feedback"),
        (pers_store, "personality"),
        (docgen_store_r, "isp_docgen"),
        (palace_layout_store_r, "palace_layout"),
        (twigs_store_r, "twigs"),
        (you_profile_store_r, "you_profile"),
        (pipeline_store_r, "pipeline"),
    ):
        if store_obj is None or name not in op_stores:
            continue
        try:
            store_obj.vacuum()
        except Exception as exc:  # noqa: BLE001
            if stores_status[name] == "verified":
                stores_status[name] = "incomplete"
            failures.setdefault(name, f"VACUUM failed: {exc}")
    if ve_conn is not None and "vision_execution" in op_stores:
        try:
            ve_conn.execute("VACUUM")
        except Exception as exc:  # noqa: BLE001
            if stores_status["vision_execution"] == "verified":
                stores_status["vision_execution"] = "incomplete"
            failures.setdefault(
                "vision_execution", f"VACUUM failed: {exc}"
            )
    if dev_store is not None and "development" in op_stores:
        try:
            dev_store.vacuum()
        except Exception as exc:  # noqa: BLE001
            if stores_status["development"] == "verified":
                stores_status["development"] = "incomplete"
            failures.setdefault(
                "development", f"VACUUM failed: {exc}"
            )

    # -- Receipts (§8.2 step 6): composed last, from the recounts.
    complete = all(
        stores_status[name] == "verified" for name in op_stores
    )
    if failures:
        logger.warning(
            "erasure %s store failures: %s", operation_id, failures
        )
    if complete:
        narrative_store.set_erasure_tombstone_counts(user, counts)
        observation_store.set_erasure_tombstone_counts(user, counts)
        if prov_store is not None and "provenance" in op_stores:
            prov_store.set_erasure_tombstone_counts(user, counts)
        if new_generation:
            # Seal (FPC §1): the completion row — binding the
            # classification hash and the per-class counts — and
            # the work row's destruction commit in ONE
            # identity-store transaction. A seal failure leaves
            # the operation open and resumable (the incomplete
            # path below), never half-sealed.
            try:
                with StoreBoundary(
                    identity_store.boundary_state, identity_store._conn
                ):
                    _save_operation_row(
                        identity_store,
                        license_id=license_id,
                        operation_id=operation_id,
                        status="completed",
                        covered_user=user,
                        erased_at=boundary,
                        stores=stores_status,
                        counts=counts,
                        classification_sha256=classification_sha,
                        **binding,
                    )
                    identity_store.delete_operation_work(operation_id)
            except Exception as exc:  # noqa: BLE001 — resumable
                logger.warning(
                    "erasure %s: sealing failed (%s); the operation "
                    "remains open and resumable",
                    operation_id,
                    exc,
                )
                complete = False
                failures["identity"] = f"sealing failed: {exc}"
                stores_status["identity"] = "incomplete"
            if complete:
                # Speak the bound coverage, rendered by id after
                # hash verification (amendment §4). A binding that
                # does not verify fails closed: counts still
                # report, no coverage language is issued, and the
                # receipt carries the failure as its reason.
                rendered = render_bound_coverage(
                    binding.get("coverage_id"),
                    binding.get("coverage_sha256"),
                )
                if rendered is None:
                    return _user_receipt(
                        identity_store,
                        license_id=license_id,
                        counts=counts,
                        stores=stores_status,
                        coverage=_incomplete_coverage(
                            ["the coverage statement binding"],
                            list(op_stores),
                            five_store=(
                                "vision_execution" in op_stores
                                and "activity" not in op_stores
                            ),
                            six_store="activity" in op_stores,
                            conversations_covered="conversations" in op_stores,
                            provenance_held=(
                                counts.get("provenance_held_records", 0)
                                if prov_hold_only
                                else 0
                            ),
                        ),
                    )
                return _user_receipt(
                    identity_store,
                    license_id=license_id,
                    counts=counts,
                    stores=stores_status,
                    coverage=rendered,
                )
        else:
            _save_operation_row(
                identity_store,
                license_id=license_id,
                operation_id=operation_id,
                status="completed",
                covered_user=user,
                erased_at=boundary,
                stores=stores_status,
                counts=counts,
            )
            return _user_receipt(
                identity_store,
                license_id=license_id,
                counts=counts,
                stores=stores_status,
                coverage=COVERAGE_STATEMENT,
            )
    unverified = [
        name for name in op_stores if stores_status[name] != "verified"
    ]
    verified_names = [
        name for name in op_stores if stores_status[name] == "verified"
    ]
    _save_operation_row(
        identity_store,
        license_id=license_id,
        operation_id=operation_id,
        status="incomplete",
        covered_user=user,
        erased_at=boundary,
        stores=stores_status,
        counts=counts,
        classification_sha256=classification_sha,
        **binding,
    )
    return _user_receipt(
        identity_store,
        license_id=license_id,
        counts=counts,
        stores=stores_status,
        coverage=_incomplete_coverage(
            unverified,
            verified_names,
            five_store=(
                "vision_execution" in op_stores
                and "activity" not in op_stores
            ),
            six_store="activity" in op_stores,
            conversations_covered="conversations" in op_stores,
            provenance_held=(
                counts.get("provenance_held_records", 0)
                if prov_hold_only
                else 0
            ),
        ),
    )


def abandon_operation(
    *,
    requesting_user_id: str,
    identity_store: IdentityStore,
    owner_resolver: Any = None,
) -> DeletionReceipt:
    """Abandon the standing new-generation operation (FPC §1).

    Abandonment exists only from the pre-execution states —
    opened-unclassified and classified: no content store has been
    touched in either, or can have been. The signed ``abandoned``
    row (binding the classification hash if one existed, counts
    zero) and the work row's destruction commit in ONE
    identity-store transaction. From ``executing`` abandonment
    does not exist: the only exits are completion or the
    incomplete-receipt/resume path. The covered user alone may
    abandon, under the same §9.1 owner resolution as the flow.
    Returns the abandoned row.
    """
    resolver_fn = owner_resolver or _default_owner_resolver
    owner_id = resolver_fn()
    if not owner_id or requesting_user_id != owner_id:
        raise ErasureRefused(
            "Abandonment refused: the authenticated session does "
            "not resolve to this installation's owner record. "
            "Nothing was changed."
        )
    from local_ai.narrative.eligibility import read_operation_records

    records = read_operation_records(identity_store, owner_id)
    if records.conflict:
        raise ErasureRefused(
            f"Abandonment refused: {records.conflict}. "
            "Nothing was changed."
        )
    standing = records.standing
    if standing is None:
        raise ErasureRefused(
            "Abandonment refused: no operation stands open for "
            "the covered user. Nothing was changed."
        )
    if not _is_classified_generation(standing.scope):
        raise ErasureRefused(
            "Abandonment refused: the standing operation is a "
            "legacy-generation record; abandonment is a "
            "new-protocol act and no binding is invented for it. "
            "Nothing was changed."
        )
    work_present = identity_store.has_operation_work(standing.operation_id)
    lifecycle = standing.derive_lifecycle(work_present)
    if lifecycle not in ("opened-unclassified", "classified"):
        raise ErasureRefused(
            f"Abandonment refused: the standing operation is "
            f"{lifecycle}; abandonment exists only before "
            "execution begins. Nothing was changed."
        )
    binding = dict(
        scope_token=standing.scope,
        scope_version=(
            standing.scope_version or _GENERATIONS[standing.scope][0]
        ),
        coverage_id=standing.coverage_id,
        coverage_sha256=standing.coverage_sha256,
        source_fingerprint=dict(standing.source_fingerprint),
    )
    with StoreBoundary(
        identity_store.boundary_state, identity_store._conn
    ):
        row = _save_operation_row(
            identity_store,
            license_id=standing.license_id or "none",
            operation_id=standing.operation_id,
            status="abandoned",
            covered_user=owner_id,
            erased_at=standing.erased_at,
            stores={
                name: "not-attempted"
                for name in _generation_stores(standing.scope)
            },
            counts={},
            classification_sha256=standing.classification_sha256,
            **binding,
        )
        identity_store.delete_operation_work(standing.operation_id)
    return row
