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
  substitutions: Record<string, number>
  recognizer_available: boolean | null
  identity_version: string | null
  restriction_determination?: RestrictionDetermination | null
  restrictions: RestrictionEnvelope
  created_at: string
}

export interface DocGenProjectDetail extends DocGenProject {
  inputs: DocGenInput[]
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
}

export interface DocGenDraft {
  project_id: string
  service: string
  label: string
  sections: DocGenSection[]
  questions: { coaches: string[]; client: string[] }
  origin: string
  updated_at: string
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

export function createProject(label: string, services: string[]): Promise<DocGenProjectDetail> {
  return req('/projects', {
    method: 'POST',
    body: JSON.stringify({ label, services }),
  })
}

export function getProject(id: string): Promise<DocGenProjectDetail> {
  return req(`/projects/${id}`)
}

export function deleteProject(id: string): Promise<void> {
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

export function listMessages(projectId: string): Promise<{ messages: DocGenMessage[] }> {
  return req(`/projects/${projectId}/messages`)
}

export function discuss(
  projectId: string,
  message: string,
): Promise<{
  reply: string
  messages: DocGenMessage[]
  dispatch: DispatchResolution
  withheld_inputs: WithheldInput[]
  allocation?: AllocationInfo | null
  limitation?: string | null
}> {
  return req(`/projects/${projectId}/discuss`, {
    method: 'POST',
    body: JSON.stringify({ message }),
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

export function exportUrl(projectId: string, service: string, format: 'md' | 'html'): string {
  return `${BASE}/projects/${projectId}/export/${service}?format=${format}`
}
