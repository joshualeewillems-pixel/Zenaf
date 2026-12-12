/**
 * ISP Document Generator — API client.
 *
 * Same-origin, cookie-authenticated, following the settings api.ts
 * convention. The endpoints never return a token map or unwashed
 * stored text (none is stored); draft/message views arrive restored
 * into the founder's own session server-side.
 */

const BASE = '/isp-docgen'

export interface DocGenProject {
  id: string
  label: string
  services: string[]
  created_at: string
  updated_at: string
  drafts?: Record<string, DraftSummary>
  /** Per-project source counts for the caseload roster. */
  inputs?: { washed: number; refused: number }
}

export interface DraftSummary {
  complete: number
  preliminary: number
  incomplete: number
  edited: number
  total: number
  questions: number
  origin: string
  updated_at: string
  /** Sections carrying content — generated text OR the reviewer's
   * own written/pasted text (population credits manual writing, not
   * only generation). */
  populated?: number
  /** Attested review record: set only by the founder's explicit
   * "mark reviewed" action; null when never recorded. Distinct from
   * readiness-for-review, which is derived. */
  reviewed_at?: string | null
  reviewed_by?: string | null
  /** Derived standing of that attestation against the document as
   * it now stands: true = covers the current substantive document;
   * false = attested, but the document has changed since; null or
   * absent = no fingerprint-backed standing to derive. */
  review_current?: boolean | null
}

/** How an input arrived at capture (provenance recorded server-side
 * alongside the wash trace — shape only, never content). */
export interface CaptureInfo {
  format: string
  pages?: number
  extracted_chars?: number
}

export interface RestrictionEnvelope {
  v: number
  provenance: 'established' | 'partial' | 'unknown'
  constraints: string[]
  via: string | null
}

export interface WithheldInput {
  id: string
  label: string
  reason: string
}

/** How the system allocated a dispatch when the account's external
 * destination could not take all the material: it ran the work on the
 * account's authorized local tier over the full material instead. */
export interface AllocationInfo {
  mode: string
  primary_destination?: string
  primary_provider?: string
  external_withheld?: WithheldInput[]
}

export interface DispatchResolution {
  kind: string
  outcome: string
  destination: 'local' | 'external'
  provider: string
  model: string | null
  tier: string
  detector_identity?: string
  assurance_version?: string
  assertion_count?: number
  gate_reasons?: string[]
  refusal_reasons?: string[]
  restrictions: RestrictionEnvelope | null
  withheld: WithheldInput[]
  allocation?: AllocationInfo | null
  limitation?: string | null
}

/** The audit record of how an input's restriction state was
 * determined at capture: by the system (from the boundary policy) or
 * by the founder's optional override. */
export interface RestrictionDetermination {
  determined_by: string
  policy_version: string
  policy_profile: string
  policy_require_local: boolean
  override_applied: boolean
  provenance: string
  constraints: string[]
}

/** A content-free gap marker for one segment refused at capture
 * (segmented capture, 2026-12-11): the segment's position in the
 * document, its character length, and the washing gate's reason
 * codes. Never the segment's text, never a hash of it. */
export interface CaptureGap {
  ordinal: number
  chars: number
  reasons: string[]
}

export interface DocGenInput {
  id: string
  filename: string
  input_type: string
  period: string
  source: string
  historical: boolean
  status: 'washed' | 'refused'
  refusal_reasons: string[]
  washed_text: string | null
  capture: CaptureInfo | null
  capture_gaps?: CaptureGap[]
  substitutions: Record<string, number>
  recognizer_available: boolean | null
  identity_version: string | null
  restriction_determination?: RestrictionDetermination | null
  restrictions: RestrictionEnvelope
  created_at: string
}

/** One person-name form a project's identity layer is reasoning
 * about: the token's original form, and the input it came from.
 * (The token itself rides along for identity, never for display.) */
export interface IdentityFormRef {
  input_id: string
  filename: string
  token: string
  form: string
}

/** A proposed identity link: name forms of the document's
 * SUBJECT that may be one person, awaiting the founder's
 * decision. The identity layer only ever proposes the subject —
 * the person a plan document's header name field declares; every
 * other person in the material stays washed tokens and is never
 * proposed or named here. Proposing changes nothing; only his
 * confirmation links the forms. */
export interface IdentityCandidate {
  key: string
  canonical_name: string
  forms: IdentityFormRef[]
}

/** A founder-confirmed identity link: the forms are one person,
 * shown under the canonical name. */
export interface IdentityLink {
  id: string
  canonical_name: string
  forms: IdentityFormRef[]
  confirmed_at: string | null
}

export interface IdentityView {
  candidates: IdentityCandidate[]
  links: IdentityLink[]
}

/** The detail payload's `inputs` is the input list itself; the list
 * payload's `inputs` is the washed/refused counts. Same key, two
 * shapes — the detail type omits the counts field it replaces. */
export interface DocGenProjectDetail extends Omit<DocGenProject, 'inputs'> {
  inputs: DocGenInput[]
  identity?: IdentityView
}

/** One input's contribution to a section's SELECTED material. This
 * is a selection record only — it never claims what was exposed to
 * any model or incorporated into generated text; governed exposure
 * lives in the dispatch resolutions. */
export interface SelectionEntry {
  input_id: string | null
  input_type: string | null
  period: string | null
  via: 'heading' | 'score'
  score: number | null
  chunks: number
}

export interface SelectionManifest {
  historical: SelectionEntry[]
  current: SelectionEntry[]
}

/** Optional per-section material-selection overrides (input
 * granularity). Absent/null = the established selection. Overrides
 * never change an input's own disclosure rules. */
export interface SelectionOverrides {
  exclude_input_ids: string[]
  include_input_ids: string[]
}

export interface DocGenSection {
  title: string
  status: 'complete' | 'preliminary-only' | 'incomplete'
  established: string[]
  historical: string[]
  preliminary: string[]
  changes: string[]
  to_establish: string[]
  edited_text: string | null
  generation: {
    error?: string
    dispatch_refused?: boolean
    refusal_reasons?: string[]
  } | null
  selection?: SelectionManifest | null
  selection_overrides?: SelectionOverrides | null
  /** Canonical-document block fields. Absent on legacy sections. */
  kind?: 'header' | 'goal' | string
  header_fields?: Record<string, string>
  category?: string
  goal_title?: string
  goal_text?: string
  baseline_text?: string
  baseline_pending?: boolean
  indicators?: string[]
  authored?: Partial<Record<'goal' | 'baseline' | 'indicators', boolean>>
  proposal_applied?: Partial<Record<'goal' | 'baseline' | 'indicators', boolean>>
}

export interface ArchivedDraft {
  sections: DocGenSection[]
  questions: { coaches: string[]; client: string[] }
  origin: string
}

/** A structured proposal returned by a discussion turn. It is a
 * suggestion only until the founder explicitly applies it. */
export interface DocGenProposal {
  target: 'header' | 'goal' | 'new_goal' | string
  service?: string
  field?: string
  value?: string
  goal?: number
  element?: 'goal' | 'baseline' | 'indicators' | string
  text?: string
  lines?: string[]
  category?: string
  title?: string
  baseline?: string
  indicators?: string[]
  [key: string]: unknown
}

export interface DocGenDraft {
  project_id: string
  service: string
  label: string
  sections: DocGenSection[]
  questions: { coaches: string[]; client: string[] }
  origin: string
  updated_at: string
  reviewed_at?: string | null
  reviewed_by?: string | null
  review_current?: boolean | null
  archived?: ArchivedDraft | null
  /** Present on scaffold responses only: whether this call created
   * the scaffold (or found an existing draft untouched). */
  scaffolded?: boolean
  already_existed?: boolean
  unresolved_tokens: string[]
  model_errors?: number
  preserved_edited_sections?: number
  preserved_completed_sections?: number
  restrictions?: RestrictionEnvelope
  dispatch?: DispatchResolution | null
  dispatch_refusals?: number
  withheld_inputs?: WithheldInput[]
  allocation?: AllocationInfo | null
  limitation?: string | null
}

export interface DocGenMessage {
  id: string
  role: 'founder' | 'system'
  text: string
  created_at: string
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    const d = await res.json().catch(() => ({}))
    throw new Error(d.detail || `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

export function listProjects(): Promise<{ projects: DocGenProject[] }> {
  return req('/projects')
}

/** The docgen-scoped drafting configuration as the founder sees it.
 * The key is write-only: it is sent on save and NEVER returned —
 * `key_present` and `key_source` are all a view ever learns about
 * it. `key_source` names where the drafting key resolves from:
 * 'docgen' (a key saved for the generator itself), 'account' (the
 * Anthropic key saved in the account's model connections), or null
 * (no key resolves). `clearance` is the recorded founder ruling
 * under which this workspace's washed material is cleared for
 * dispatch to the configured target. */
export interface ProviderConfig {
  configured: boolean
  provider: string
  model: string
  key_present: boolean
  key_source: 'docgen' | 'account' | null
  clearance: {
    ruling: string
    ruled_on: string
    scope: string
    statement: string
    recorded_at?: string
  } | null
  updated_at: string | null
}

export function getProviderConfig(): Promise<ProviderConfig> {
  return req('/provider-config')
}

export function saveProviderConfig(body: {
  provider: string
  model: string
  api_key: string
}): Promise<ProviderConfig> {
  return req('/provider-config', {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export function clearProviderConfig(): Promise<ProviderConfig> {
  return req('/provider-config', { method: 'DELETE' })
}

export function createProject(label: string, services: string[]): Promise<DocGenProjectDetail> {
  return req('/projects', {
    method: 'POST',
    body: JSON.stringify({ label, services }),
  })
}

export function getProject(id: string): Promise<DocGenProjectDetail> {
  return req(`/projects/${id}`)
}

/** The signed deletion receipt for one deleted workspace: counts
 * and classes only (store, act, per-table deleted-row counts,
 * compaction outcome) — it carries no project identifier and
 * nothing from which a client association can be reconstructed. */
export interface ProjectDeletionReceipt {
  receipt_id: string
  ts: string
  summary: {
    store: string
    act: string
    projects: number
    tables: Record<string, number>
    vacuum: string
  }
  signature: string
}

export interface DeleteProjectResult {
  deleted: boolean
  receipt: ProjectDeletionReceipt | null
}

export function deleteProject(id: string): Promise<DeleteProjectResult> {
  return req(`/projects/${id}`, { method: 'DELETE' })
}

export function addInput(
  projectId: string,
  body: {
    filename: string
    input_type: string
    period: string
    source: string
    text: string
    restrictions?: string[] | null
  },
): Promise<DocGenInput> {
  return req(`/projects/${projectId}/inputs`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

/**
 * Upload one PDF document. The file travels as multipart form data;
 * the server extracts its text in-process and washes it at capture
 * through the same path as pasted text. The PDF itself is not kept.
 */
export async function addInputPdf(
  projectId: string,
  file: File,
  meta: {
    input_type: string
    period: string
    source: string
    restrictions?: string[] | null
  },
): Promise<DocGenInput> {
  const form = new FormData()
  form.append('file', file)
  form.append('input_type', meta.input_type)
  form.append('period', meta.period)
  form.append('source', meta.source)
  if (meta.restrictions) form.append('restrictions', meta.restrictions.join(','))
  const res = await fetch(`${BASE}/projects/${projectId}/inputs/pdf`, {
    method: 'POST',
    credentials: 'include',
    body: form,
  })
  if (!res.ok) {
    const d = await res.json().catch(() => ({}))
    throw new Error(d.detail || `Request failed (${res.status})`)
  }
  return res.json() as Promise<DocGenInput>
}

export function deleteInput(projectId: string, inputId: string): Promise<void> {
  return req(`/projects/${projectId}/inputs/${inputId}`, { method: 'DELETE' })
}

/** The project's identity state (proposed candidates + confirmed
 * links). Detection is deterministic and local — fetching this runs
 * no model call. The project detail payload also carries it. */
export function getIdentity(projectId: string): Promise<IdentityView> {
  return req(`/projects/${projectId}/identity`)
}

/** Confirm one identity candidate: the named forms are one person.
 * The link is recorded, and the canonical header's name field — if
 * still empty — is populated with the canonical name. */
export function confirmIdentityLink(
  projectId: string,
  candidateKey: string,
): Promise<IdentityView> {
  return req(`/projects/${projectId}/identity/confirm`, {
    method: 'POST',
    body: JSON.stringify({ candidate_key: candidateKey }),
  })
}

/** Keep one candidate's forms separate, permanently for this
 * project: the candidate is never proposed again. */
export function dismissIdentityCandidate(
  projectId: string,
  candidateKey: string,
): Promise<IdentityView> {
  return req(`/projects/${projectId}/identity/dismiss`, {
    method: 'POST',
    body: JSON.stringify({ candidate_key: candidateKey }),
  })
}

export function listMessages(projectId: string): Promise<{ messages: DocGenMessage[] }> {
  return req(`/projects/${projectId}/messages`)
}

/** One discussion turn's result, from either a fresh message or a
 * retried reply. */
export interface DiscussResult {
  /** Null when the message was captured into the working packet but
   * no reply could be produced (governed dispatch refused or no
   * eligible resource): `captured` is then true and `limitation`
   * states the specific reason. A captured message is not a
   * completed discussion turn. */
  reply: string | null
  captured?: boolean
  /** True when the model WAS called and its reply came back empty
   * (thinking consumed the whole output budget): a failed turn, not
   * a message — nothing empty is stored, and the view offers a
   * retry of the reply. */
  reply_failed?: boolean
  messages: DocGenMessage[]
  dispatch: DispatchResolution
  withheld_inputs: WithheldInput[]
  allocation?: AllocationInfo | null
  limitation?: string | null
  proposals?: DocGenProposal[]
}

export function discuss(
  projectId: string,
  message: string,
): Promise<DiscussResult> {
  return req(`/projects/${projectId}/discuss`, {
    method: 'POST',
    body: JSON.stringify({ message }),
  })
}

/** Re-run the reply for the founder's latest message when it stands
 * unanswered (after an empty reply). The message is not sent again —
 * it already stands in the working packet. */
export function retryDiscuss(projectId: string): Promise<DiscussResult> {
  return req(`/projects/${projectId}/discuss/retry`, {
    method: 'POST',
  })
}

export function generate(projectId: string, service: string): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/generate`, {
    method: 'POST',
    body: JSON.stringify({ service }),
  })
}

export function getDraft(projectId: string, service: string): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}`)
}

/** Create the deterministic writing scaffold for a service, with NO
 * model call and NO dispatch evaluation. The default is the legacy
 * template-section scaffold; `canonical` creates the canonical
 * document skeleton (header block + zero goal blocks). A no-op when
 * a draft already exists. Works with zero inputs and with inference
 * unavailable — the desk is open from minute one. */
export function scaffoldDraft(
  projectId: string,
  service: string,
  format: 'legacy' | 'canonical' = 'legacy',
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/scaffold`, {
    method: 'POST',
    body: JSON.stringify({ format }),
  })
}

export function addGoal(
  projectId: string,
  service: string,
  category: string,
  goalTitle: string,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/goals`, {
    method: 'POST',
    body: JSON.stringify({ category, goal_title: goalTitle }),
  })
}

export function updateGoal(
  projectId: string,
  service: string,
  index: number,
  changes: { category?: string; goal_title?: string },
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/blocks/${index}`, {
    method: 'PUT',
    body: JSON.stringify(changes),
  })
}

export function removeGoal(
  projectId: string,
  service: string,
  index: number,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/blocks/${index}`, {
    method: 'DELETE',
  })
}

export function moveGoal(
  projectId: string,
  service: string,
  index: number,
  newIndex: number,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/blocks/${index}/move`, {
    method: 'POST',
    body: JSON.stringify({ new_index: newIndex }),
  })
}

export function renameCategory(
  projectId: string,
  service: string,
  oldName: string,
  newName: string,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/categories/rename`, {
    method: 'POST',
    body: JSON.stringify({ old: oldName, new: newName }),
  })
}

export function moveCategory(
  projectId: string,
  service: string,
  category: string,
  direction: 'up' | 'down',
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/categories/move`, {
    method: 'POST',
    body: JSON.stringify({ category, direction }),
  })
}

export function removeCategory(
  projectId: string,
  service: string,
  category: string,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/categories/remove`, {
    method: 'POST',
    body: JSON.stringify({ category }),
  })
}

export function editHeader(
  projectId: string,
  service: string,
  fields: Record<string, string>,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/header`, {
    method: 'PUT',
    body: JSON.stringify({ fields }),
  })
}

export function editElement(
  projectId: string,
  service: string,
  index: number,
  body: {
    element: 'goal' | 'baseline' | 'indicators'
    text?: string
    lines?: string[]
    baseline_pending?: boolean
  },
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/blocks/${index}/element`, {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}

export function applyProposal(
  projectId: string,
  service: string,
  proposal: DocGenProposal,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/proposals/apply`, {
    method: 'POST',
    body: JSON.stringify(proposal),
  })
}

export function supersedeDraft(projectId: string, service: string): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/supersede`, {
    method: 'POST',
  })
}

/** Record completed professional review of a draft — an attested
 * fact entered by this explicit action, distinct from the derived
 * readiness-for-review state. */
export function markReviewed(projectId: string, service: string): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/reviewed`, {
    method: 'POST',
  })
}

/** Record a section's material-selection overrides, consulted by the
 * next generation or retry for that section. */
export function setSelectionOverrides(
  projectId: string,
  service: string,
  sectionIndex: number,
  overrides: SelectionOverrides,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/sections/${sectionIndex}/selection`, {
    method: 'PUT',
    body: JSON.stringify(overrides),
  })
}

/** One input's restored text for the owner's own viewing: computed
 * on request server-side, never stored. The washed view is the
 * default; this serves an explicit per-input request only. */
export function getInputRestored(
  projectId: string,
  inputId: string,
): Promise<{ id: string; text: string; unresolved_tokens: string[] }> {
  return req(`/projects/${projectId}/inputs/${inputId}/restored`)
}

/** Regenerate one section of an existing draft (the retry path for
 * a section whose model call failed). Other sections are untouched;
 * an edited section is never overwritten. */
export function retrySection(
  projectId: string,
  service: string,
  sectionIndex: number,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/sections/${sectionIndex}/retry`, {
    method: 'POST',
  })
}

export function editSection(
  projectId: string,
  service: string,
  sectionIndex: number,
  text: string,
): Promise<DocGenDraft> {
  return req(`/projects/${projectId}/draft/${service}/sections/${sectionIndex}`, {
    method: 'PUT',
    body: JSON.stringify({ text }),
  })
}

export type ExportFormat =
  | 'md'
  | 'html'
  | 'canonical-md'
  | 'canonical-html'
  | 'archived-md'
  | 'archived-html'

export function exportUrl(projectId: string, service: string, format: ExportFormat): string {
  return `${BASE}/projects/${projectId}/export/${service}?format=${format}`
}
