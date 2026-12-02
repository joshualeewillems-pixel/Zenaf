import { describe, it, expect } from 'vitest'
import {
  groupItems,
  kindLabel,
  parseItemId,
  precisionSummary,
  summarizePayload,
  verdictPath,
  type StewardReviewItem,
} from './stewardReviewLogic'

function item(partial: Partial<StewardReviewItem>): StewardReviewItem {
  return {
    item_id: 'reading:r1',
    item_kind: 'reading',
    thread_id: 't1',
    surface: 'queue_card',
    status: 'proposed',
    title: 'A reading',
    payload: {},
    ...partial,
  }
}

describe('verdictPath', () => {
  it('builds accept / reject / unresolve paths from item_id', () => {
    const it1 = item({ item_id: 'birth:thread-9', item_kind: 'birth' })
    expect(verdictPath(it1, 'accept')).toBe('/steward/review/birth/thread-9/accept')
    expect(verdictPath(it1, 'reject')).toBe('/steward/review/birth/thread-9/reject')
    expect(verdictPath(it1, 'unresolve')).toBe('/steward/review/birth/thread-9/unresolve')
  })

  it('keeps row ids containing colons intact and encodes segments', () => {
    const it1 = item({ item_id: 'reading:r:1', item_kind: 'reading' })
    expect(parseItemId(it1)).toEqual({ kind: 'reading', rowId: 'r:1' })
    expect(verdictPath(it1, 'accept')).toBe('/steward/review/reading/r%3A1/accept')
  })

  it('falls back to item_kind when item_id has no kind prefix', () => {
    const it1 = item({ item_id: 'row-7', item_kind: 'fitting' })
    expect(verdictPath(it1, 'reject')).toBe('/steward/review/fitting/row-7/reject')
  })
})

describe('groupItems / kindLabel', () => {
  it('groups by kind in first-appearance order, preserving item order', () => {
    const groups = groupItems([
      item({ item_id: 'reading:r1' }),
      item({ item_id: 'birth:b1', item_kind: 'birth' }),
      item({ item_id: 'reading:r2' }),
    ])
    expect(groups.map((g) => g.kind)).toEqual(['reading', 'birth'])
    expect(groups[0].items.map((i) => i.item_id)).toEqual(['reading:r1', 'reading:r2'])
    expect(groups[0].label).toBe('Reading')
  })

  it('labels known kinds and humanises unknown ones', () => {
    expect(kindLabel('reconsideration')).toBe('Reconsideration')
    expect(kindLabel('some_new_kind')).toBe('Some new kind')
  })
})

describe('summarizePayload', () => {
  it('diagnosis payloads show project title, version and state', () => {
    const lines = summarizePayload(
      item({
        item_kind: 'revision',
        payload: { diagnosis: { project_title: 'Depot refit', version: 3, state: 'proposed' } },
      }),
    )
    expect(lines).toEqual(['Project: Depot refit', 'Version: 3', 'State: proposed'])
  })

  it('diagnosis nested under content with a project record also summarises', () => {
    const lines = summarizePayload(
      item({
        payload: {
          content: { diagnosis: { project: { title: 'Winter season' }, version_no: '2', status: 'in_review' } },
        },
      }),
    )
    expect(lines).toEqual(['Project: Winter season', 'Version: 2', 'State: in_review'])
  })

  it('other kinds get a compact key/value rendering, skipping empties', () => {
    const lines = summarizePayload(
      item({
        payload: { lens_id: 'hero-journey', proposed_by: 'steward', evidence_refs: [], reason: '' },
      }),
    )
    expect(lines).toEqual(['lens id: hero-journey', 'proposed by: steward'])
  })

  it('nested records summarise by their title when they have one', () => {
    const lines = summarizePayload(item({ payload: { reading: { title: 'A progression' } } }))
    expect(lines).toEqual(['reading: A progression'])
  })
})

describe('precisionSummary', () => {
  it('formats overall precision with the decided count', () => {
    expect(precisionSummary({ overall: { precision: 0.75, decided: 4 } })).toBe(
      'Proposal precision so far: 75% (4 decided)',
    )
  })

  it('is null when there is no decided verdict yet', () => {
    expect(precisionSummary({ overall: { precision: null, decided: 0 } })).toBeNull()
    expect(precisionSummary(null)).toBeNull()
    expect(precisionSummary(undefined)).toBeNull()
  })
})
