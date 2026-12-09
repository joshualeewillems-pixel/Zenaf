import { describe, it, expect } from 'vitest'
import {
  canRetrySection,
  captureFormatLabel,
  dispatchText,
  formatSubstitutions,
  inputStatusText,
  isPdfFileName,
  restrictionText,
  restrictionsForOverride,
  sectionStatusLabel,
  sectionToEditableText,
  withheldText,
} from './docgenLogic'
import type { DispatchResolution, DocGenInput, DocGenSection } from './api'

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
    restrictions: { v: 1, provenance: 'unknown', constraints: [], via: null },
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

describe('restrictionsForOverride', () => {
  it('maps each override choice to the capture body — automatic sends none', () => {
    expect(restrictionsForOverride('automatic')).toBeNull()
    expect(restrictionsForOverride('cleared')).toEqual([])
    expect(restrictionsForOverride('no_external')).toEqual(['no_external'])
    expect(restrictionsForOverride('local_only')).toEqual(['local_only'])
    expect(restrictionsForOverride('no_training')).toEqual(['no_training'])
    expect(restrictionsForOverride('local_only+no_training')).toEqual([
      'local_only',
      'no_training',
    ])
  })
})

describe('restrictionText', () => {
  it('states the automatic determination plainly for undetermined material', () => {
    const text = restrictionText({ v: 1, provenance: 'unknown', constraints: [], via: null })
    expect(text).toContain('Protection (automatic)')
    expect(text).toContain('does not clear this material for an external model')
    expect(restrictionText(null)).toContain('no determination recorded')
  })
  it('states a system-determined confinement when constraints were determined', () => {
    const text = restrictionText({
      v: 1,
      provenance: 'unknown',
      constraints: ['local_only', 'no_external'],
      via: null,
    })
    expect(text).toContain('cannot leave the protected environment')
    expect(text).toContain('local_only')
  })
  it('names established constraints as carried with the material', () => {
    const text = restrictionText({
      v: 1,
      provenance: 'established',
      constraints: ['no_external'],
      via: null,
    })
    expect(text).toContain('no_external')
    expect(text).toContain('enforced by the system')
  })
  it('reports an established unrestricted state as cleared under the evaluation', () => {
    const text = restrictionText({ v: 1, provenance: 'established', constraints: [], via: null })
    expect(text).toContain('no restrictions recorded')
  })
})

describe('dispatchText', () => {
  const base: DispatchResolution = {
    kind: 'generation',
    outcome: 'dispatched',
    destination: 'external',
    provider: 'openai',
    model: 'gpt-test',
    tier: 'cloud',
    detector_identity: 'identity_wash_v5',
    assurance_version: 'coverage_assurance_v1',
    assertion_count: 0,
    gate_reasons: [],
    refusal_reasons: [],
    restrictions: null,
    withheld: [],
  }
  it('renders a dispatched resolution with destination and detector', () => {
    const text = dispatchText(base) ?? ''
    expect(text).toContain('external — openai / gpt-test')
    expect(text).toContain('identity_wash_v5')
    expect(text).toContain('0 coverage assertion(s)')
  })
  it('renders a local-fallback allocation as a system action', () => {
    const text =
      dispatchText({
        ...base,
        destination: 'local',
        provider: 'ollama',
        model: 'qwen-local',
        tier: 'local',
        allocation: {
          mode: 'local_fallback',
          primary_destination: 'external',
          primary_provider: 'openai',
          external_withheld: [{ id: 'i9', label: 'clinic-notes.txt', reason: 'x' }],
        },
      }) ?? ''
    expect(text).toContain('local — ollama / qwen-local')
    expect(text).toContain('the system ran this on the local model')
    expect(text).toContain('cannot leave the protected environment')
  })
  it('renders a refusal with its reason classes and the no-send statement', () => {
    const text =
      dispatchText({
        ...base,
        outcome: 'refused',
        refusal_reasons: ['coverage_assertion:phone_shaped'],
      }) ?? ''
    expect(text).toContain('Dispatch refused')
    expect(text).toContain('coverage_assertion:phone_shaped')
    expect(text).toContain('Nothing was sent to the model')
  })
  it('renders nothing when there is no resolution', () => {
    expect(dispatchText(null)).toBeNull()
    expect(dispatchText(undefined)).toBeNull()
  })
})

describe('canRetrySection', () => {
  it('offers retry for a section whose model call failed', () => {
    expect(
      canRetrySection(
        section({ status: 'incomplete', generation: { error: 'RuntimeError: HTTP 500' } }),
      ),
    ).toBe(true)
  })
  it('offers retry for a dispatch-refused section', () => {
    expect(
      canRetrySection(
        section({
          status: 'incomplete',
          generation: { dispatch_refused: true, refusal_reasons: ['coverage_assertion'] },
        }),
      ),
    ).toBe(true)
  })
  it('never offers retry for an edited section', () => {
    expect(
      canRetrySection(
        section({ edited_text: 'Reviewer wording.', generation: { error: 'x' } }),
      ),
    ).toBe(false)
  })
  it('does not offer retry for a populated or never-attempted section', () => {
    expect(canRetrySection(section({ status: 'complete', generation: null }))).toBe(false)
    expect(canRetrySection(section({ status: 'incomplete', generation: null }))).toBe(false)
  })
})

describe('withheldText', () => {
  it('names kept-back material with its reasons, as a system action', () => {
    const text = withheldText([
      { id: 'i9', label: 'clinic-notes.txt', reason: 'carries no_external — barred' },
    ])
    expect(text).toContain('clinic-notes.txt')
    expect(text).toContain('no_external')
    expect(text).toContain('Kept inside the protected environment')
    expect(text).toContain('The system did not send it to the external model')
  })
  it('renders nothing when nothing was withheld', () => {
    expect(withheldText([])).toBeNull()
    expect(withheldText(undefined)).toBeNull()
  })
})
