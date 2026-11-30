/**
 * Garden logic — the fixture and staging rules, as pure data.
 *
 * The planted works are the Scene 1 frozen fixture's formations;
 * the placements were fitted to the v8 plate's geography (works
 * in soil, stones on raked gravel). These tests pin the shape of
 * that fixture and the tentative-population carriage: a staged
 * thing rides the turn context through the existing LiveContext
 * entity fields, and nothing staged ever asks a store to
 * resolve it.
 */
import { describe, it, expect } from 'vitest'
import {
  GARDEN_CONVERSATION_ID,
  GARDEN_STONES,
  GARDEN_WORKS,
  STREAM_CENTERLINE,
  focusLabel,
  gardenChatContext,
  sameFocus,
} from './gardenLogic'

describe('the garden fixture', () => {
  it('plants six works and five stones, each standing inside the plate', () => {
    expect(GARDEN_WORKS).toHaveLength(6)
    expect(GARDEN_STONES).toHaveLength(5)
    for (const item of [...GARDEN_WORKS, ...GARDEN_STONES]) {
      expect(item.x).toBeGreaterThan(0)
      expect(item.x).toBeLessThan(1)
      expect(item.y).toBeGreaterThan(0)
      expect(item.y).toBeLessThan(1)
      expect(item.width).toBeGreaterThan(0.04)
      expect(item.width).toBeLessThan(0.2)
      // The whole token/stone stands on the painting, never over its edge.
      expect(item.x - item.width / 2).toBeGreaterThanOrEqual(0)
      expect(item.x + item.width / 2).toBeLessThanOrEqual(1)
    }
  })

  it('carries the Scene 1 fixture formations as the planted works', () => {
    expect(GARDEN_WORKS.map((w) => w.id)).toEqual(['B1', 'X1', 'C1', 'B3', 'B2', 'R1'])
    expect(GARDEN_WORKS.map((w) => w.name)).toContain('Winter client season')
    const tokens = new Set(GARDEN_WORKS.map((w) => w.token))
    expect(tokens).toEqual(new Set(['growing', 'settled', 'sprout', 'potted', 'resting']))
  })

  it('keeps works and stones apart: no two artifacts share a standing place', () => {
    const points = [...GARDEN_WORKS, ...GARDEN_STONES].map((i) => [i.x, i.y] as const)
    for (let a = 0; a < points.length; a++) {
      for (let b = a + 1; b < points.length; b++) {
        const d = Math.hypot(points[a][0] - points[b][0], points[a][1] - points[b][1])
        expect(d).toBeGreaterThan(0.08)
      }
    }
  })

  it('traces the stream from its top entry to the bottom mouth', () => {
    expect(STREAM_CENTERLINE.length).toBeGreaterThan(8)
    let lastY = -1
    for (const [x, y] of STREAM_CENTERLINE) {
      expect(x).toBeGreaterThan(0.2)
      expect(x).toBeLessThan(0.85)
      expect(y).toBeGreaterThan(lastY)
      lastY = y
    }
    expect(STREAM_CENTERLINE[0][1]).toBeLessThan(0.25)
    expect(STREAM_CENTERLINE[STREAM_CENTERLINE.length - 1][1]).toBeGreaterThan(0.95)
  })
})

describe('tentative population carriage', () => {
  it('an unstaged garden sends only the sheet', () => {
    expect(gardenChatContext(null)).toEqual({ sheet_type: 'rumi_garden' })
  })

  it('a staged work rides the factual focus fields under its fixture id', () => {
    expect(gardenChatContext({ kind: 'work', id: 'B1' })).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'garden_work',
      entity_id: 'B1',
    })
  })

  it('a staged stone and the stream ride the same seam', () => {
    expect(gardenChatContext({ kind: 'stone', id: 'stone-round' })).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'garden_stone',
      entity_id: 'stone-round',
    })
    expect(gardenChatContext({ kind: 'stream' })).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'garden_feature',
      entity_id: 'stream',
    })
  })

  it('names the staged thing for the chat chip in the fixture’s own words', () => {
    expect(focusLabel({ kind: 'work', id: 'B1' })).toBe('Winter client season')
    expect(focusLabel({ kind: 'stone', id: 'stone-round' })).toBe('The round stone')
    expect(focusLabel({ kind: 'stream' })).toBe('The stream')
  })

  it('compares focuses by kind and id (the set-it-down toggle)', () => {
    expect(sameFocus({ kind: 'work', id: 'B1' }, { kind: 'work', id: 'B1' })).toBe(true)
    expect(sameFocus({ kind: 'work', id: 'B1' }, { kind: 'work', id: 'X1' })).toBe(false)
    expect(sameFocus({ kind: 'work', id: 'B1' }, { kind: 'stone', id: 'B1' })).toBe(false)
    expect(sameFocus({ kind: 'stream' }, { kind: 'stream' })).toBe(true)
    expect(sameFocus(null, null)).toBe(true)
    expect(sameFocus({ kind: 'stream' }, null)).toBe(false)
  })

  it('keeps one conversation for the garden', () => {
    expect(GARDEN_CONVERSATION_ID).toBe('rumi-garden:garden')
  })
})
