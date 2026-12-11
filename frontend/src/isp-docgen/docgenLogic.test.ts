import { describe, it, expect } from 'vitest'
import {
  canRetrySection,
  captureFormatLabel,
  caseloadIndicators,
  deletionNoticeText,
  dispatchText,
  formatSubstitutions,
  inputStatusText,
  isPdfFileName,
  restrictionText,
  restrictionsForOverride,
  sectionStatusLabel,
  sectionToEditableText,
  selectionStateFor,
  withheldText,
} from './docgenLogic'
import type { DispatchResolution, DocGenInput, DocGenSection, DraftSummary } from './api'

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
  it('states the gaps of a segmented capture with their total size', () => {
    const text = inputStatusText(
      input({
        substitutions: { 'identity:person_name': 2 },
        capture_gaps: [
          { ordinal: 2, chars: 137, reasons: ['remediation_overlap_ambiguity'] },
        ],
      }),
    )
    expect(text).toContain('Washed at capture')
    expect(text).toContain('Stored with 1 gap')
    expect(text).toContain("couldn't be washed and wasn't stored")
    expect(text).toContain('137 characters in total')
  })
  it('pluralizes multiple gaps and sums their characters', () => {
    const text = inputStatusText(
      input({
        capture_gaps: [
          { ordinal: 2, chars: 100, reasons: ['remediation_overlap_ambiguity'] },
          { ordinal: 5, chars: 50, reasons: ['remediation_exhausted'] },
        ],
      }),
    )
    expect(text).toContain('Stored with 2 gaps')
    expect(text).toContain("weren't stored")
    expect(text).toContain('150 characters in total')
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

function summary(partial: Partial<DraftSummary>): DraftSummary {
  return {
    complete: 0,
    preliminary: 0,
    incomplete: 10,
    edited: 0,
    total: 10,
    questions: 0,
    origin: 'generated',
    updated_at: '2026-12-10T00:00:00Z',
    populated: 0,
    reviewed_at: null,
    reviewed_by: null,
    ...partial,
  }
}

describe('caseloadIndicators', () => {
  it('no draft: material fact plus drafting not started', () => {
    const kinds = caseloadIndicators(undefined, { washed: 2, refused: 0 }).map((i) => i.kind)
    expect(kinds).toEqual(['material', 'drafting'])
  })
  it('material is a neutral fact, never a requirement', () => {
    const [material] = caseloadIndicators(undefined, { washed: 0, refused: 0 })
    expect(material.label).toBe('No source material')
    expect(material.label).not.toMatch(/need|required|must/i)
    const [withSources] = caseloadIndicators(undefined, { washed: 3, refused: 1 })
    expect(withSources.label).toContain('3 sources')
    expect(withSources.label).toContain('1 refused at capture')
  })
  it('drafting incomplete counts manually written sections', () => {
    const inds = caseloadIndicators(
      summary({ populated: 4, edited: 4, incomplete: 10 }),
      { washed: 1, refused: 0 },
    )
    const drafting = inds.find((i) => i.kind === 'drafting')
    expect(drafting?.label).toContain('4/10')
  })
  it('questions outstanding and ready-for-review COEXIST', () => {
    const inds = caseloadIndicators(
      summary({ populated: 10, questions: 3 }),
      { washed: 2, refused: 0 },
    )
    const kinds = inds.map((i) => i.kind)
    expect(kinds).toContain('answers')
    expect(kinds).toContain('review')
    // Fully populated: the material indicator steps aside entirely.
    expect(kinds).not.toContain('material')
    expect(kinds).not.toContain('drafting')
  })
  it('manual authoring: fully populated with zero inputs shows no material indicator', () => {
    const inds = caseloadIndicators(summary({ populated: 10 }), { washed: 0, refused: 0 })
    expect(inds.map((i) => i.kind)).toEqual(['review'])
  })
  it('reviewed is an attested fact, distinct from readiness', () => {
    const ready = caseloadIndicators(summary({ populated: 10 }), undefined)
    expect(ready.map((i) => i.kind)).toEqual(['review'])
    const reviewed = caseloadIndicators(
      summary({ populated: 10, reviewed_at: '2026-12-10T10:00:00Z', reviewed_by: 'u1' }),
      undefined,
    )
    expect(reviewed.map((i) => i.kind)).toEqual(['reviewed'])
    expect(reviewed[0].label).toBe('Reviewed')
  })
  it('review standing: current attestation reads Reviewed; changed reads changed-since', () => {
    const current = caseloadIndicators(
      summary({
        populated: 10,
        reviewed_at: '2026-12-10T10:00:00Z',
        reviewed_by: 'u1',
        review_current: true,
      }),
      undefined,
    )
    expect(current.map((i) => i.kind)).toEqual(['reviewed'])
    expect(current[0].label).toBe('Reviewed')
    const changed = caseloadIndicators(
      summary({
        populated: 10,
        reviewed_at: '2026-12-10T10:00:00Z',
        reviewed_by: 'u1',
        review_current: false,
      }),
      undefined,
    )
    expect(changed.map((i) => i.kind)).toEqual(['reviewed-changed'])
    expect(changed[0].label).toBe('Reviewed · changed since')
  })
  it('changed standing surfaces even when the change left drafting incomplete', () => {
    const inds = caseloadIndicators(
      summary({
        populated: 4,
        reviewed_at: '2026-12-10T10:00:00Z',
        reviewed_by: 'u1',
        review_current: false,
      }),
      { washed: 1, refused: 0 },
    )
    expect(inds.map((i) => i.kind)).toContain('reviewed-changed')
    expect(inds.map((i) => i.kind)).toContain('drafting')
  })
})

describe('selectionStateFor', () => {
  it('auto when no overrides recorded', () => {
    expect(selectionStateFor('i1', null)).toBe('auto')
    expect(selectionStateFor('i1', undefined)).toBe('auto')
    expect(selectionStateFor('i1', { exclude_input_ids: [], include_input_ids: [] })).toBe('auto')
  })
  it('excluded when named in the exclude list', () => {
    expect(
      selectionStateFor('i1', { exclude_input_ids: ['i1'], include_input_ids: [] }),
    ).toBe('excluded')
  })
  it('include-only: named inputs are only, unnamed are excluded', () => {
    const ov = { exclude_input_ids: [], include_input_ids: ['i2'] }
    expect(selectionStateFor('i2', ov)).toBe('only')
    expect(selectionStateFor('i1', ov)).toBe('excluded')
  })
})

describe('deletionNoticeText', () => {
  const receipt = {
    receipt_id: 'del-abc123def456',
    ts: '2026-12-10T00:00:00Z',
    summary: {
      store: 'isp_docgen',
      act: 'project_delete',
      projects: 1,
      tables: {
        projects: 1,
        token_maps: 2,
        inputs: 2,
        drafts: 1,
        messages: 2,
        dispatch_resolutions: 1,
      },
      vacuum: 'completed',
    },
    signature: 'sig',
  }

  it('states the removal count and the recorded receipt', () => {
    expect(deletionNoticeText(receipt)).toBe(
      'Workspace deleted. 9 records removed. ' +
        'Deletion receipt del-abc123def456 recorded.',
    )
  })

  it('adds the compaction limitation when the vacuum failed', () => {
    const failed = {
      ...receipt,
      summary: { ...receipt.summary, vacuum: 'failed' },
    }
    expect(deletionNoticeText(failed)).toContain(
      'Database compaction did not complete',
    )
  })

  it('falls back to the bare confirmation without a receipt', () => {
    expect(deletionNoticeText(null)).toBe('Workspace deleted.')
    expect(deletionNoticeText(undefined)).toBe('Workspace deleted.')
  })
})
