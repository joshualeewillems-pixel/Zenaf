/**
 * ISP Document Generator — pure display logic (unit-tested).
 */
import type {
  DispatchResolution,
  DocGenInput,
  DocGenSection,
  RestrictionEnvelope,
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
  return `Washed at capture — ${formatSubstitutions(input.substitutions)}${rec}`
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
 * Capture attestation choices for an upload's material-carried
 * restrictions. "unknown" (the default) records NO attestation: the
 * input's provenance stays unknown, and unknown is never treated as
 * cleared for a cloud-model dispatch — the material is withheld from
 * external dispatches until its provenance is attested.
 */
export const ATTESTATION_OPTIONS: { value: string; label: string }[] = [
  { value: 'unknown', label: 'Not attested — provenance unknown' },
  { value: 'cleared', label: 'Attested — no restrictions' },
  { value: 'no_external', label: 'Attested — never to an external (cloud) model' },
  { value: 'local_only', label: 'Attested — local processing only' },
  { value: 'no_training', label: 'Attested — never used for training' },
  { value: 'local_only+no_training', label: 'Attested — local only, and never for training' },
]

/** The restrictions body for an attestation choice (null = unattested). */
export function restrictionsForAttestation(choice: string): string[] | null {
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

/** One plain line stating an input's recorded restriction state. */
export function restrictionText(env: RestrictionEnvelope | null | undefined): string {
  if (!env || env.provenance === 'unknown') {
    return 'Restrictions: provenance not attested — this material is not cleared for a cloud model and is withheld from external dispatches until attested.'
  }
  if (env.provenance === 'partial') {
    return 'Restrictions: provenance partially established — not cleared for a cloud model.'
  }
  if (!env.constraints.length) {
    return 'Restrictions: attested — no restrictions recorded; cleared for dispatch under the governed release evaluation.'
  }
  return `Restrictions: attested — ${env.constraints.join(', ')} (carried with this material and enforced at dispatch).`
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
  return `Dispatch: ${where} — governed release evaluation passed (${res.detector_identity ?? 'detector recorded'}${assertions}).`
}

/** Withheld material, named plainly — never silently dropped. */
export function withheldText(withheld: WithheldInput[] | null | undefined): string | null {
  if (!withheld || withheld.length === 0) return null
  const parts = withheld.map((w) => `${w.label} (${w.reason})`)
  return `Withheld from this dispatch: ${parts.join('; ')}. It was not sent to the model.`
}
