import { describe, it, expect } from 'vitest'
import {
  captureFormatLabel,
  formatSubstitutions,
  inputStatusText,
  isPdfFileName,
  sectionStatusLabel,
  sectionToEditableText,
} from './docgenLogic'
import type { DocGenInput, DocGenSection } from './api'

function input(partial: Partial<DocGenInput>): DocGenInput {
  return {
    id: 'i1',
    filename: 'prev.txt',
    input_type: 'prev-isp',
    period: '2025',
    source: 'previous plan',
    historical: true,
    status: 'washed',
    refusal_reasons: [],
    washed_text: 'washed',
    capture: null,
    substitutions: {},
    recognizer_available: true,
    identity_version: 'identity_wash_v5',
    created_at: '2026-12-09T00:00:00Z',
    ...partial,
  }
}

function section(partial: Partial<DocGenSection>): DocGenSection {
  return {
    title: 'Introduction',
    status: 'complete',
    established: [],
    historical: [],
    preliminary: [],
    changes: [],
    to_establish: [],
    edited_text: null,
    generation: null,
    ...partial,
  }
}

describe('formatSubstitutions', () => {
  it('renders class counts without the stage prefix', () => {
    expect(
      formatSubstitutions({ 'identity:person_name': 3, 'identity:email': 1 }),
    ).toBe('email ×1, person_name ×3')
  })
  it('reports an empty summary honestly', () => {
    expect(formatSubstitutions({})).toBe('no substitutions')
  })
})

describe('inputStatusText', () => {
  it('describes a washed input with its substitution counts', () => {
    const text = inputStatusText(input({ substitutions: { 'identity:person_name': 2 } }))
    expect(text).toContain('Washed at capture')
    expect(text).toContain('person_name ×2')
  })
  it('names the degradation when recognition was unavailable', () => {
    const text = inputStatusText(input({ recognizer_available: false }))
    expect(text).toContain('pattern detection only')
  })
  it('carries the gate reasons for a refused input', () => {
    const text = inputStatusText(
      input({ status: 'refused', refusal_reasons: ['residual_identity:person_name'] }),
    )
    expect(text).toContain('Refused by the washing gate')
    expect(text).toContain('residual_identity:person_name')
  })
})

describe('isPdfFileName', () => {
  it('matches .pdf case-insensitively and nothing else', () => {
    expect(isPdfFileName('previous-isp.pdf')).toBe(true)
    expect(isPdfFileName('Previous ISP.PDF')).toBe(true)
    expect(isPdfFileName('notes.txt')).toBe(false)
    expect(isPdfFileName('plan.pdf.txt')).toBe(false)
    expect(isPdfFileName('pasted-text')).toBe(false)
  })
})

describe('captureFormatLabel', () => {
  it('is null for pasted/plain-text uploads', () => {
    expect(captureFormatLabel(input({}))).toBeNull()
  })
  it('labels a PDF arrival with its page count', () => {
    expect(
      captureFormatLabel(input({ capture: { format: 'pdf', pages: 3 } })),
    ).toBe('PDF · 3 pages')
    expect(
      captureFormatLabel(input({ capture: { format: 'pdf', pages: 1 } })),
    ).toBe('PDF · 1 page')
    expect(captureFormatLabel(input({ capture: { format: 'pdf' } }))).toBe('PDF')
  })
})

describe('sectionStatusLabel', () => {
  it('labels the three generation states and edits', () => {
    expect(sectionStatusLabel(section({ status: 'complete' }))).toBe('Populated')
    expect(sectionStatusLabel(section({ status: 'preliminary-only' }))).toBe(
      'Preliminary only',
    )
    expect(sectionStatusLabel(section({ status: 'incomplete' }))).toBe(
      'Incomplete — nothing invented',
    )
    expect(sectionStatusLabel(section({ edited_text: 'text' }))).toBe('Edited')
  })
})

describe('sectionToEditableText', () => {
  it('prefers an existing edit', () => {
    expect(sectionToEditableText(section({ edited_text: 'mine' }))).toBe('mine')
  })
  it('composes the grouped shape for a populated section', () => {
    const text = sectionToEditableText(
      section({
        established: ['fact one'],
        historical: ['old fact'],
        changes: ['a change'],
      }),
    )
    expect(text).toContain('Established (current material):\n- fact one')
    expect(text).toContain('Historical (previous ISP / prior period')
    expect(text).toContain('Changes from baseline: a change')
  })
  it('starts empty for an incomplete section', () => {
    expect(sectionToEditableText(section({ status: 'incomplete' }))).toBe('')
  })
})
