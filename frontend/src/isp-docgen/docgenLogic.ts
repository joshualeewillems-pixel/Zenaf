/**
 * ISP Document Generator — pure display logic (unit-tested).
 */
import type {
  DispatchResolution,
  DocGenInput,
  DocGenProposal,
  DocGenSection,
  DraftSummary,
  ProjectDeletionReceipt,
  RestrictionEnvelope,
  SelectionOverrides,
  WithheldInput,
} from './api'

/** "person_name ×3, email ×1" from a wash trace's substitution counts.
 * Trace keys arrive as "identity:person_name" / "security:api_key". */
export function formatSubstitutions(subs: Record<string, number>): string {
  const parts = Object.entries(subs)
    .filter(([, n]) => n > 0)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([k, n]) => `${k.split(':').pop()} ×${n}`)
  return parts.length ? parts.join(', ') : 'no substitutions'
}

/** A chosen file is a PDF by name — PDFs are uploaded as files for
 * server-side extraction, never read as text in the browser. */
export function isPdfFileName(name: string): boolean {
  return name.trim().toLowerCase().endsWith('.pdf')
}

/** Provenance chip for an input card: how the material arrived
 * (e.g. "PDF · 3 pages"), or null for pasted/plain-text uploads. */
export function captureFormatLabel(input: DocGenInput): string | null {
  const cap = input.capture
  if (!cap) return null
  if (cap.format === 'pdf') {
    return cap.pages ? `PDF · ${cap.pages} page${cap.pages === 1 ? '' : 's'}` : 'PDF'
  }
  return cap.format.toUpperCase()
}

export function inputStatusText(input: DocGenInput): string {
  if (input.status === 'refused') {
    return `Refused by the washing gate — ${input.refusal_reasons.join('; ') || 'no reason recorded'}`
  }
  const rec =
    input.recognizer_available === false
      ? ' (recognition unavailable — pattern detection only)'
      : ''
  const gaps = input.capture_gaps ?? []
  const gapNote = gaps.length
    ? ` Stored with ${gaps.length} gap${gaps.length > 1 ? 's' : ''} — ` +
      `${gaps.length > 1 ? 'parts' : 'a part'} of this document couldn't ` +
      `be washed and ${gaps.length > 1 ? "weren't" : "wasn't"} stored ` +
      `(${gaps.reduce((n, g) => n + g.chars, 0)} characters in total).`
    : ''
  return `Washed at capture — ${formatSubstitutions(input.substitutions)}${rec}${gapNote}`
}

/**
 * A section can be regenerated on its own when its generation failed
 * (a model error or a refused dispatch) and the reviewer has not
 * edited it — an edited section is never overwritten by regeneration.
 */
export function canRetrySection(section: DocGenSection): boolean {
  if (section.edited_text != null) return false
  const g = section.generation
  return !!(g && (g.error || g.dispatch_refused))
}

export function sectionStatusLabel(section: DocGenSection): string {
  if (section.edited_text != null) return 'Edited'
  switch (section.status) {
    case 'complete':
      return 'Populated'
    case 'preliminary-only':
      return 'Preliminary only'
    default:
      return 'Incomplete — nothing invented'
  }
}

/**
 * The plain-text starting point for a section edit: the section's own
 * rendered shape (the same grouping the export uses), so what the
 * reviewer edits is what the document will carry.
 */
export function sectionToEditableText(section: DocGenSection): string {
  if (section.edited_text != null) return section.edited_text
  if (section.status === 'incomplete') {
    return ''
  }
  const out: string[] = []
  if (section.established.length) {
    out.push('Established (current material):')
    out.push(...section.established.map((x) => `- ${x}`))
    out.push('')
  }
  if (section.historical.length) {
    out.push('Historical (previous ISP / prior period — not current observation):')
    out.push(...section.historical.map((x) => `- ${x}`))
    out.push('')
  }
  if (section.preliminary.length) {
    out.push('Preliminary — interpretation, requires confirmation:')
    out.push(...section.preliminary.map((x) => `- ${x}`))
    out.push('')
  }
  for (const ch of section.changes) {
    out.push(`Changes from baseline: ${ch}`)
  }
  return out.join('\n').trim()
}

export const INPUT_TYPE_OPTIONS: { value: string; label: string }[] = [
  { value: 'prev-isp', label: 'Previous ISP (historical)' },
  { value: 'observations', label: 'Observations (current)' },
  { value: 'coach-note', label: 'Coach note' },
  { value: 'client-info', label: 'Client information' },
  { value: 'other', label: 'Other' },
]

/**
 * OPTIONAL override choices for an upload's material-carried
 * restrictions. Protection is automatic: the system determines every
 * upload's restriction state itself at capture (undetermined
 * provenance is never treated as cleared for a cloud model), and
 * "automatic" (the default) sends NO override — the normal flow asks
 * the user nothing. The override exists as an accessible granular
 * control for tightening a state, or explicitly clearing material the
 * user knows may go to an external model.
 */
export const OVERRIDE_OPTIONS: { value: string; label: string }[] = [
  { value: 'automatic', label: 'Automatic' },
  { value: 'cleared', label: 'Clear for external models' },
  { value: 'no_external', label: 'Never send to an external model' },
  { value: 'local_only', label: 'Local processing only' },
  { value: 'no_training', label: 'Never use for training' },
  { value: 'local_only+no_training', label: 'Local only, never for training' },
]

/** The restrictions body for an override choice (null = automatic:
 * the system's own determination at capture applies). */
export function restrictionsForOverride(choice: string): string[] | null {
  switch (choice) {
    case 'cleared':
      return []
    case 'no_external':
      return ['no_external']
    case 'local_only':
      return ['local_only']
    case 'no_training':
      return ['no_training']
    case 'local_only+no_training':
      return ['local_only', 'no_training']
    default:
      return null
  }
}

/** One short line stating an input's restriction state — a status,
 * not an explanation. */
export function restrictionText(env: RestrictionEnvelope | null | undefined): string {
  if (!env) {
    return 'Protection: no determination recorded — not cleared for an external model.'
  }
  const cons = env.constraints ?? []
  if (env.provenance === 'established') {
    if (!cons.length) {
      return 'Protection: no restrictions recorded.'
    }
    return `Protection: ${cons.join(', ')} — enforced by the system at every dispatch.`
  }
  if (cons.length) {
    return `Protection (automatic): cannot leave the protected environment (${cons.join(', ')}).`
  }
  if (env.provenance === 'partial') {
    return 'Protection (automatic): provenance partly determined — the system does not clear this material for an external model.'
  }
  return 'Protection (automatic): provenance undetermined — the system does not clear this material for an external model.'
}

/** The recorded dispatch resolution as one plain line, or null. */
export function dispatchText(res: DispatchResolution | null | undefined): string | null {
  if (!res) return null
  const where =
    res.destination === 'external'
      ? `external — ${res.provider}${res.model ? ` / ${res.model}` : ''}`
      : `local — ${res.provider}${res.model ? ` / ${res.model}` : ''}`
  if (res.outcome === 'refused') {
    return `Dispatch refused by the governed release evaluation (${where}): ${(res.refusal_reasons ?? []).join('; ') || 'no reason recorded'}. Nothing was sent to the model.`
  }
  if (res.outcome === 'no_dispatch') {
    return `No dispatch was made (${where}) — no eligible material was composed into a model call.`
  }
  const assertions =
    res.assertion_count != null
      ? `, ${res.assertion_count} coverage assertion(s) on the exact payload`
      : ''
  const allocation =
    res.allocation?.mode === 'local_fallback'
      ? ' Allocation: the system ran this on the local model because some material in this project cannot leave the protected environment — the full material was used.'
      : ''
  return `Dispatch: ${where} — governed release evaluation passed (${res.detector_identity ?? 'detector recorded'}${assertions}).${allocation}`
}

/** Material the system kept inside the protected environment for a
 * dispatch, named plainly — a system action, never silently dropped. */
export function withheldText(withheld: WithheldInput[] | null | undefined): string | null {
  if (!withheld || withheld.length === 0) return null
  const parts = withheld.map((w) => `${w.label} (${w.reason})`)
  return `Kept inside the protected environment for this dispatch: ${parts.join('; ')}. The system did not send it to the external model.`
}

/**
 * Caseload indicators for one service of one person, as a SET of
 * coexisting facts (founder direction 2026-12-10 §III) — never a
 * single linear pipeline stage:
 *
 * - material: how much source material the project holds. A FACT,
 *   never worded as a requirement — a professional may legitimately
 *   author a document with no supplied material. Omitted entirely
 *   when the draft is fully populated (authoring from knowledge
 *   needs no nagging about sources).
 * - drafting: not started / incomplete (population credits manually
 *   written sections, not only generation).
 * - answers: questions outstanding — coexists with ready-for-review
 *   (a draft can be complete and still carry questions).
 * - review / reviewed: readiness for review is DERIVED (every
 *   section populated); reviewed is an ATTESTED fact recorded by the
 *   founder's explicit action. The two are distinct kinds so the UI
 *   renders them distinctly — readiness never reads as reviewed.
 */
export type CaseloadIndicatorKind =
  | 'material'
  | 'drafting'
  | 'answers'
  | 'review'
  | 'reviewed'
  | 'reviewed-changed'

export interface CaseloadIndicator {
  kind: CaseloadIndicatorKind
  label: string
}

export function caseloadIndicators(
  summary: DraftSummary | undefined,
  inputs: { washed: number; refused: number } | undefined,
): CaseloadIndicator[] {
  const out: CaseloadIndicator[] = []
  const total = summary?.total ?? 0
  const populated = summary?.populated ?? summary?.edited ?? 0
  const fullyPopulated = !!summary && total > 0 && populated >= total

  if (!fullyPopulated) {
    const washed = inputs?.washed ?? 0
    const refused = inputs?.refused ?? 0
    if (washed > 0) {
      const refusedPart = refused > 0 ? ` · ${refused} refused at capture` : ''
      out.push({
        kind: 'material',
        label: `${washed} source${washed === 1 ? '' : 's'}${refusedPart}`,
      })
    } else {
      out.push({ kind: 'material', label: 'No source material' })
    }
  }

  if (!summary) {
    out.push({ kind: 'drafting', label: 'Drafting not started' })
  } else if (!fullyPopulated) {
    out.push({
      kind: 'drafting',
      label: `Drafting incomplete — ${populated}/${total} sections have content`,
    })
  }

  if (summary && summary.questions > 0) {
    out.push({
      kind: 'answers',
      label: `${summary.questions} question${summary.questions === 1 ? '' : 's'} outstanding`,
    })
  }

  if (summary?.reviewed_at && summary.review_current === false) {
    // The attestation stands as a historical fact, but it no longer
    // covers the document as it now stands — a distinct indicator,
    // shown even when the change also left drafting incomplete.
    out.push({ kind: 'reviewed-changed', label: 'Reviewed · changed since' })
  } else if (fullyPopulated) {
    if (summary?.reviewed_at) {
      out.push({ kind: 'reviewed', label: 'Reviewed' })
    } else {
      out.push({ kind: 'review', label: 'Ready for review' })
    }
  }

  return out
}

/** Canonical header fields, mirroring the backend's field order and
 * labels exactly — the header block is edited field by field. */
export const HEADER_FIELD_DEFS: { key: string; label: string }[] = [
  { key: 'conserved', label: 'Conserved' },
  { key: 'date_written', label: 'Date written' },
  { key: 'uci', label: 'UCI #' },
  { key: 'name', label: 'Name' },
  { key: 'dob', label: 'D.O.B' },
  { key: 'age', label: 'Age' },
  { key: 'email', label: 'Email' },
  { key: 'phone', label: 'Phone' },
  { key: 'parents', label: 'Parent(s)/Guardian(s)' },
  { key: 'address', label: 'Address' },
  { key: 'service_coordinator', label: 'Service Coordinator' },
  { key: 'service_coordinator_email', label: 'Service Coordinator Email' },
]

/** Whether a draft's sections are canonical blocks (header + goals)
 * rather than legacy template sections. */
export function isCanonicalSections(
  sections: DocGenSection[] | null | undefined,
): boolean {
  return !!sections?.some((s) => s.kind === 'header' || s.kind === 'goal')
}

/** Goal blocks in document order with their render-time numbers:
 * numbering is derived from position among goal blocks (header
 * excluded), continuous across category boundaries. */
export function numberedGoals(
  sections: DocGenSection[],
): { section: DocGenSection; index: number; number: number }[] {
  const out: { section: DocGenSection; index: number; number: number }[] = []
  sections.forEach((section, index) => {
    if (section.kind === 'goal') {
      out.push({ section, index, number: out.length + 1 })
    }
  })
  return out
}

/** Distinct goal categories in document order. */
export function goalCategories(sections: DocGenSection[]): string[] {
  const seen: string[] = []
  for (const s of sections) {
    if (s.kind === 'goal') {
      const c = s.category ?? ''
      if (!seen.includes(c)) seen.push(c)
    }
  }
  return seen
}

/** One-line plain summary of a discussion proposal, for the founder's
 * accept decision. Proposals change nothing until accepted. */
export function proposalSummary(proposal: DocGenProposal): string {
  if (proposal.target === 'header') {
    const label =
      HEADER_FIELD_DEFS.find((f) => f.key === proposal.field)?.label ??
      proposal.field ??
      'Header'
    return `Header · ${label}: ${proposal.value ?? ''}`
  }
  if (proposal.target === 'new_goal') {
    return `New goal${proposal.category ? ` in ${proposal.category}` : ''}: ${proposal.title ?? ''}`
  }
  if (proposal.target === 'goal') {
    const element = proposal.element ?? 'goal'
    const content =
      element === 'indicators'
        ? (proposal.lines ?? []).join('; ')
        : (proposal.text ?? '')
    return `Goal ${proposal.goal ?? ''} · ${element}: ${content}`
  }
  return 'Proposal'
}

/** One input's selection state for a section, from its overrides:
 * 'only' (include-only list names it), 'excluded', or 'auto' (the
 * established selection decides). */
export function selectionStateFor(
  inputId: string,
  overrides: SelectionOverrides | null | undefined,
): 'auto' | 'only' | 'excluded' {
  if (!overrides) return 'auto'
  if (overrides.exclude_input_ids.includes(inputId)) return 'excluded'
  if (overrides.include_input_ids.length > 0) {
    return overrides.include_input_ids.includes(inputId) ? 'only' : 'excluded'
  }
  return 'auto'
}

/** The factual confirmation shown after a workspace deletion, from
 * its signed deletion receipt: what was removed, that the receipt
 * was recorded, and — when the post-deletion compaction did not
 * complete — the limitation that follows from that. Status at the
 * moment something happens; no reassurance prose. */
export function deletionNoticeText(
  receipt: ProjectDeletionReceipt | null | undefined,
): string {
  if (!receipt) return 'Workspace deleted.'
  const removed = Object.values(receipt.summary.tables).reduce(
    (sum, n) => sum + n,
    0,
  )
  let text =
    `Workspace deleted. ${removed} record${removed === 1 ? '' : 's'} removed. ` +
    `Deletion receipt ${receipt.receipt_id} recorded.`
  if (receipt.summary.vacuum === 'failed') {
    text +=
      ' Database compaction did not complete — deleted content may' +
      ' remain in the database file until the next compaction.'
  }
  return text
}
