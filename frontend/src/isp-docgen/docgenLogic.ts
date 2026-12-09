/**
 * ISP Document Generator — pure display logic (unit-tested).
 */
import type { DocGenInput, DocGenSection } from './api'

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
