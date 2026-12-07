/**
 * Pure logic for the steward review surface (GET /steward/review).
 *
 * Item shape mirrors api/routes/steward_review_routes.py `_item_to_dict`:
 * item_id is "kind:row_id", plus item_kind, thread_id, surface, status,
 * title and a free-form payload whose shape varies by kind.
 */

export type StewardReviewItem = {
  item_id: string
  item_kind: string
  thread_id: string
  surface: string
  status: string
  title: string
  payload: Record<string, unknown>
}

export type StewardVerdict = 'accept' | 'reject' | 'unresolve'

export type StewardReviewGroup = {
  kind: string
  label: string
  items: StewardReviewItem[]
}

const KIND_LABELS: Record<string, string> = {
  birth: 'Birth',
  reading: 'Reading',
  change: 'Change',
  fitting: 'Fitting',
  revision: 'Revision',
  oversight: 'Oversight',
  correspondence: 'Correspondence',
  reconsideration: 'Reconsideration',
  diagnosis: 'Diagnosis',
  note: 'Note',
}

export function kindLabel(kind: string): string {
  const hit = KIND_LABELS[kind]
  if (hit) return hit
  const human = kind.replace(/_/g, ' ').trim()
  return human ? human.charAt(0).toUpperCase() + human.slice(1) : 'Proposal'
}

/** Split an item into the (kind, row_id) pair its verdict route needs. */
export function parseItemId(item: Pick<StewardReviewItem, 'item_id' | 'item_kind'>): {
  kind: string
  rowId: string
} {
  const idx = item.item_id.indexOf(':')
  if (idx > 0 && idx < item.item_id.length - 1) {
    return { kind: item.item_id.slice(0, idx), rowId: item.item_id.slice(idx + 1) }
  }
  return { kind: item.item_kind, rowId: item.item_id }
}

/** POST path for one verdict: /steward/review/{kind}/{row_id}/{verdict} */
export function verdictPath(item: Pick<StewardReviewItem, 'item_id' | 'item_kind'>, verdict: StewardVerdict): string {
  const { kind, rowId } = parseItemId(item)
  return `/steward/review/${encodeURIComponent(kind)}/${encodeURIComponent(rowId)}/${verdict}`
}

/** Group items by kind, preserving first-appearance order of kinds and items. */
export function groupItems(items: StewardReviewItem[]): StewardReviewGroup[] {
  const groups: StewardReviewGroup[] = []
  const byKind = new Map<string, StewardReviewGroup>()
  for (const item of items) {
    let group = byKind.get(item.item_kind)
    if (!group) {
      group = { kind: item.item_kind, label: kindLabel(item.item_kind), items: [] }
      byKind.set(item.item_kind, group)
      groups.push(group)
    }
    group.items.push(item)
  }
  return groups
}

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v)
}

function asText(v: unknown): string | null {
  if (typeof v === 'string') return v.trim() ? v : null
  if (typeof v === 'number' || typeof v === 'boolean') return String(v)
  return null
}

function truncate(text: string, cap = 160): string {
  return text.length > cap ? `${text.slice(0, cap - 1)}…` : text
}

function compactValue(v: unknown): string | null {
  const text = asText(v)
  if (text !== null) return truncate(text)
  if (Array.isArray(v)) {
    if (v.length === 0) return null
    const parts = v.map((entry) => compactValue(entry)).filter((p): p is string => p !== null)
    if (parts.length === 0) return `${v.length} items`
    return truncate(parts.join(', '))
  }
  if (isRecord(v)) {
    const named = asText(v.title) ?? asText(v.name) ?? asText(v.id)
    if (named) return truncate(named)
    const entries = Object.entries(v)
      .map(([k, val]) => {
        const rendered = compactValue(val)
        return rendered === null ? null : `${k}: ${rendered}`
      })
      .filter((p): p is string => p !== null)
    if (entries.length === 0) return null
    return truncate(entries.join('; '))
  }
  return null
}

/** The diagnosis record carried by a payload, if this is a diagnosis payload. */
function diagnosisRecord(payload: Record<string, unknown>): Record<string, unknown> | null {
  if (isRecord(payload.diagnosis)) return payload.diagnosis
  if (isRecord(payload.content) && isRecord(payload.content.diagnosis)) return payload.content.diagnosis
  if (payload.kind === 'diagnosis') return payload
  return null
}

function isDiagnosisItem(item: StewardReviewItem): boolean {
  return item.item_kind === 'diagnosis' || diagnosisRecord(item.payload ?? {}) !== null
}

function isNoteItem(item: StewardReviewItem): boolean {
  return item.item_kind === 'note'
}

/**
 * Readable summary lines for one item's payload.
 *
 * Diagnosis payloads show the project title / version / state. Note
 * payloads (noting -> inbox) show the seat's interpretation and the
 * visitor's verbatim words as visibly SEPARATE labelled lines, plus
 * seat / conversation / date context — the two are never merged.
 * Every other kind gets a compact key/value rendering (empty values
 * skipped, nested values summarised, long values truncated).
 */
export function summarizePayload(item: StewardReviewItem): string[] {
  const payload = item.payload ?? {}
  if (isNoteItem(item)) {
    const lines: string[] = []
    const statement = asText(payload.statement)
    if (statement) lines.push(`Seat's interpretation: ${truncate(statement)}`)
    const quote = asText(payload.evidence_quote)
    if (quote) lines.push(`Visitor's words, verbatim: "${truncate(quote)}"`)
    const noteKind = asText(payload.kind)
    if (noteKind) lines.push(`Note kind: ${noteKind}`)
    const seat = asText(payload.author) ?? asText(payload.archetype_id)
    if (seat) lines.push(`Seat: ${seat}`)
    const conversation = asText(payload.conversation_id)
    if (conversation) lines.push(`Conversation: ${conversation}`)
    const created = asText(payload.created_at)
    if (created) lines.push(`Noted: ${created}`)
    if (lines.length > 0) return lines
    // A note payload with none of the expected fields falls
    // through to the generic rendering rather than showing nothing.
  }
  if (isDiagnosisItem(item)) {
    const diag = diagnosisRecord(payload) ?? payload
    const project = isRecord(diag.project) ? diag.project : null
    const projectTitle =
      asText(diag.project_title) ?? (project ? asText(project.title) ?? asText(project.name) : null) ?? asText(payload.project_title)
    const version = asText(diag.version) ?? asText(diag.version_no) ?? asText(payload.version) ?? asText(payload.version_no)
    const state = asText(diag.state) ?? asText(diag.status) ?? asText(payload.state)
    const lines: string[] = []
    if (projectTitle) lines.push(`Project: ${projectTitle}`)
    if (version) lines.push(`Version: ${version}`)
    if (state) lines.push(`State: ${state}`)
    if (lines.length > 0) return lines
    // A diagnosis payload with none of the expected fields falls
    // through to the generic rendering rather than showing nothing.
  }
  const lines: string[] = []
  for (const [key, value] of Object.entries(payload)) {
    const rendered = compactValue(value)
    if (rendered === null) continue
    lines.push(`${key.replace(/_/g, ' ')}: ${rendered}`)
    if (lines.length >= 6) break
  }
  return lines
}

/** One-line proposal-precision summary from GET /steward/review, or null. */
export function precisionSummary(precision: unknown): string | null {
  if (!isRecord(precision)) return null
  const overall = isRecord(precision.overall) ? precision.overall : precision
  const value = overall.precision
  if (typeof value !== 'number') return null
  const decided = asText(overall.decided)
  const pct = `${Math.round(value * 100)}%`
  return decided ? `Proposal precision so far: ${pct} (${decided} decided)` : `Proposal precision so far: ${pct}`
}
