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
  BRIDGE_REGION,
  GARDEN_CONVERSATION_ID,
  GARDEN_STONES,
  GARDEN_WORKS,
  PAVILION_REGION,
  PLATE_H,
  PLATE_W,
  STREAM_CENTERLINE,
  focusLabel,
  SKY_PLATE_H,
  SKY_PLATE_W,
  gardenChatContext,
  gardenCoverTransform,
  platePointToScreen,
  sameFocus,
  skyBackdropRect,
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

describe('the cover transform (founder correction, 2026-11-30)', () => {
  /* A tall phone viewport — the founder's own screen size class. */
  const PHONE = { w: 390, h: 844 }

  it('covers every corner of a 390×844 phone viewport — no plate edge shows', () => {
    const t = gardenCoverTransform(PHONE.w, PHONE.h)
    // The layer is at least viewport-sized on both axes…
    expect(t.layerW).toBeGreaterThanOrEqual(PHONE.w)
    expect(t.layerH).toBeGreaterThanOrEqual(PHONE.h)
    // …uniformly scaled (the painting never distorts)…
    expect(t.layerW / PLATE_W).toBeCloseTo(t.scale, 9)
    expect(t.layerH / PLATE_H).toBeCloseTo(t.scale, 9)
    // …and positioned so each screen corner falls inside the plate:
    // the inverse map of every corner lands within [0,1]².
    for (const [sx, sy] of [
      [0, 0],
      [PHONE.w, 0],
      [0, PHONE.h],
      [PHONE.w, PHONE.h],
    ]) {
      const nx = (sx - t.offsetX) / t.layerW
      const ny = (sy - t.offsetY) / t.layerH
      expect(nx).toBeGreaterThanOrEqual(0)
      expect(nx).toBeLessThanOrEqual(1)
      expect(ny).toBeGreaterThanOrEqual(0)
      expect(ny).toBeLessThanOrEqual(1)
    }
    expect(t.offsetX).toBeLessThanOrEqual(0)
    expect(t.offsetY).toBeLessThanOrEqual(0)
  })

  it('keeps the pavilion and the bridge in frame on the tall phone', () => {
    const t = gardenCoverTransform(PHONE.w, PHONE.h)
    for (const region of [PAVILION_REGION, BRIDGE_REGION]) {
      const [x0, y0] = platePointToScreen(t, region.x0, region.y0)
      const [x1, y1] = platePointToScreen(t, region.x1, region.y1)
      expect(x0).toBeGreaterThanOrEqual(0)
      expect(y0).toBeGreaterThanOrEqual(0)
      expect(x1).toBeLessThanOrEqual(PHONE.w)
      expect(y1).toBeLessThanOrEqual(PHONE.h)
    }
  })

  it('lands every work and stone on screen at 390×844, on its painted ground', () => {
    const t = gardenCoverTransform(PHONE.w, PHONE.h)
    for (const item of [...GARDEN_WORKS, ...GARDEN_STONES]) {
      const [sx, sy] = platePointToScreen(t, item.x, item.y)
      expect(sx).toBeGreaterThan(0)
      expect(sx).toBeLessThan(PHONE.w)
      expect(sy).toBeGreaterThan(0)
      expect(sy).toBeLessThan(PHONE.h)
      // The mapping is the placement itself, scaled — the token's
      // screen position is its plate position under the transform.
      expect(sx).toBeCloseTo(t.offsetX + item.x * t.layerW, 9)
      expect(sy).toBeCloseTo(t.offsetY + item.y * t.layerH, 9)
    }
    // The stream's whole course stays on screen too.
    for (const [nx, ny] of STREAM_CENTERLINE) {
      const [sx, sy] = platePointToScreen(t, nx, ny)
      expect(sx).toBeGreaterThan(0)
      expect(sx).toBeLessThan(PHONE.w)
      expect(sy).toBeGreaterThanOrEqual(0)
      expect(sy).toBeLessThanOrEqual(PHONE.h)
    }
  })

  it('covers wide and short viewports too, anchored on the same heart', () => {
    for (const view of [
      { w: 1440, h: 900 },
      { w: 760, h: 880 },
      { w: 844, h: 390 },
    ]) {
      const t = gardenCoverTransform(view.w, view.h)
      expect(t.layerW).toBeGreaterThanOrEqual(view.w)
      expect(t.layerH).toBeGreaterThanOrEqual(view.h)
      expect(t.offsetX).toBeLessThanOrEqual(0)
      expect(t.offsetY).toBeLessThanOrEqual(0)
      expect(t.offsetX + t.layerW).toBeGreaterThanOrEqual(view.w)
      expect(t.offsetY + t.layerH).toBeGreaterThanOrEqual(view.h)
      // The focal point — the pavilion∪bridge heart — is on screen
      // at every aspect.
      const [fx, fy] = platePointToScreen(t, 0.405, 0.31)
      expect(fx).toBeGreaterThanOrEqual(0)
      expect(fx).toBeLessThanOrEqual(view.w)
      expect(fy).toBeGreaterThanOrEqual(0)
      expect(fy).toBeLessThanOrEqual(view.h)
    }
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

describe('the sky backdrop rect (founder correction, 2026-11-30)', () => {
  it('covers the viewport on both axes, at the plate’s own aspect', () => {
    for (const [w, h] of [
      [390, 844],
      [1440, 900],
      [760, 880],
      [844, 390],
    ]) {
      const r = skyBackdropRect(w, h)
      expect(r.width).toBeGreaterThanOrEqual(w)
      expect(r.height).toBeGreaterThanOrEqual(h)
      // One axis fits exactly; the plate never distorts.
      expect(Math.min(r.width - w, r.height - h)).toBeCloseTo(0, 6)
      expect(r.width / r.height).toBeCloseTo(SKY_PLATE_W / SKY_PLATE_H, 9)
      // Centred on the cropped axis — object-cover's own placement.
      expect(r.left).toBeCloseTo((w - r.width) / 2, 6)
      expect(r.top).toBeCloseTo((h - r.height) / 2, 6)
    }
  })

  it('at phone size the plate fits the height and overflows the sides', () => {
    const r = skyBackdropRect(390, 844)
    expect(r.width).toBeCloseTo(562.7, 0)
    expect(r.height).toBeCloseTo(844, 6)
    expect(r.top).toBeCloseTo(0, 6)
    expect(r.left).toBeLessThan(0)
  })
})
