/**
 * The Workshop staging logic — pins:
 *
 * * The closed focus set is exactly the three painted pieces,
 *   named as objects (never as stages of a repair), and matches
 *   the server's closed set (workshop_room._FOCUS_PHRASES) id
 *   for id — the two sides are pinned to each other here and in
 *   tests/test_lucian_workshop_pass.py.
 * * Every hotspot lies on the plate, and the three pieces stand
 *   apart (no two hotspots overlap), so a tap can never stage
 *   the wrong piece.
 * * The chat context names the sheet always and carries the
 *   staged focus only while a piece stands staged — staging
 *   itself is presentation state, not a write.
 */
import { describe, it, expect } from 'vitest'
import {
  WORKSHOP_PIECES,
  arrivedSubjectLabel,
  isWorkshopFocus,
  pieceForFocus,
  workshopChatContext,
} from './workshopLogic'

describe('the closed focus set', () => {
  it('is exactly the three painted pieces', () => {
    expect(WORKSHOP_PIECES.map((p) => p.focus)).toEqual([
      'broken_bowl',
      'seamed_vessel',
      'whole_vessel',
    ])
  })

  it('names objects, not repair stages', () => {
    expect(WORKSHOP_PIECES.map((p) => p.label)).toEqual([
      'the broken bowl',
      'the vessel with the gold seam',
      'the unbroken vessel',
    ])
    for (const piece of WORKSHOP_PIECES) {
      expect(piece.label).not.toMatch(/mend|repair|examine|fix/i)
    }
  })

  it('validates only the closed set', () => {
    expect(isWorkshopFocus('broken_bowl')).toBe(true)
    expect(isWorkshopFocus('seamed_vessel')).toBe(true)
    expect(isWorkshopFocus('whole_vessel')).toBe(true)
    expect(isWorkshopFocus('loose_shards')).toBe(false)
    expect(isWorkshopFocus('gold_dish')).toBe(false)
    expect(isWorkshopFocus('brushes')).toBe(false)
    expect(isWorkshopFocus('guest:ambassador')).toBe(false)
    expect(isWorkshopFocus('')).toBe(false)
    expect(isWorkshopFocus(null)).toBe(false)
    expect(isWorkshopFocus(42)).toBe(false)
  })

  it('resolves each focus to its piece', () => {
    for (const piece of WORKSHOP_PIECES) {
      expect(pieceForFocus(piece.focus)).toBe(piece)
    }
  })
})

describe('the hotspots', () => {
  it('all lie on the plate', () => {
    for (const p of WORKSHOP_PIECES) {
      expect(p.cx - p.rx).toBeGreaterThanOrEqual(0)
      expect(p.cx + p.rx).toBeLessThanOrEqual(1)
      expect(p.cy - p.ry).toBeGreaterThanOrEqual(0)
      expect(p.cy + p.ry).toBeLessThanOrEqual(1)
    }
  })

  it('stand apart — no two overlap', () => {
    for (let i = 0; i < WORKSHOP_PIECES.length; i++) {
      for (let j = i + 1; j < WORKSHOP_PIECES.length; j++) {
        const a = WORKSHOP_PIECES[i]
        const b = WORKSHOP_PIECES[j]
        const apart =
          Math.abs(a.cx - b.cx) > (a.rx + b.rx) * 0.8 ||
          Math.abs(a.cy - b.cy) > (a.ry + b.ry) * 0.8
        expect(apart).toBe(true)
      }
    }
  })
})

describe('the chat context', () => {
  it('names the sheet and carries no focus while nothing is staged', () => {
    expect(workshopChatContext(null)).toEqual({ sheet_type: 'lucian_workshop' })
  })

  it('carries the staged focus while a piece stands staged', () => {
    expect(workshopChatContext('broken_bowl')).toEqual({
      sheet_type: 'lucian_workshop',
      workshop_focus: 'broken_bowl',
    })
  })

  it('carries a subject the visitor brought in, through the same construction', () => {
    expect(
      workshopChatContext(null, { entityType: 'task', entityId: 't-9' }),
    ).toEqual({
      sheet_type: 'lucian_workshop',
      entity_type: 'task',
      entity_id: 't-9',
    })
  })

  it('names the carried subject by what the visitor did, never an invented title', () => {
    expect(arrivedSubjectLabel({ entityType: 'task', entityId: 't-9' })).toBe(
      'the task you brought with you',
    )
    expect(arrivedSubjectLabel({ entityType: 'project', entityId: 'p-2' })).toBe(
      'the project you brought with you',
    )
  })
})
