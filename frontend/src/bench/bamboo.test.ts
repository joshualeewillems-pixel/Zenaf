/**
 * The bamboo procedure — the TASK form (founder, 2026-12-04
 * 14:55: "we need bamboo procedures for tasks also").
 *
 * Pins, by leg of the dimension mapping (growth.ts's bamboo
 * section names each): HEIGHT follows the Garden's stalk law
 * exactly — the mirror is pinned EQUAL to gardenLogic's own
 * stalkHeightScale, so the two can never drift apart silently;
 * SEGMENTS follow the task's subtask count over the proposed
 * baseline/cap dealing; LEAVES derive only from the foliage
 * evidence, with the skeptic's §7 exclusion enforced; and the
 * form paints in the Bench's compositions. Geometry claims
 * are proven here; on-device painting is the founder's eye.
 */
import { describe, it, expect } from 'vitest'
import {
  bambooStalkHeightScale,
  growBamboo,
  BAMBOO_BASE,
  BAMBOO_BASE_HEIGHT,
  BAMBOO_BASE_SEGMENTS,
  BAMBOO_MAX_SEGMENTS,
  BAMBOO_MAX_SPRAY_NODES,
  BAMBOO_STALK_FULL_VOLUME,
  BAMBOO_STALK_MAX_SCALE,
  BAMBOO_STALK_MIN_SCALE,
  type BambooSpec,
} from './growth'
import { bambooSceneFit, paintBambooScene, SCENE_H, SCENE_W } from './paint'
import { stalkHeightScale } from '../garden/gardenLogic'
import bambooFixture from './__fixtures__/bamboo-fixture.json'

const specs = bambooFixture.tasks as unknown as BambooSpec[]
const byHandle = new Map(specs.map((s) => [s.handle, s]))
const spec = (h: string): BambooSpec => byHandle.get(h)!

describe('growBamboo — the height law is the Garden’s stalk law (RULED, 2026-11-30)', () => {
  it('the mirrored scale equals gardenLogic’s stalkHeightScale at and past the clamps', () => {
    for (const v of [0, 1, 2, 3, 4, 5, 9, 10_000]) {
      expect(bambooStalkHeightScale(v)).toBeCloseTo(stalkHeightScale(v), 12)
    }
    expect(bambooStalkHeightScale(0)).toBeCloseTo(BAMBOO_STALK_MIN_SCALE, 12)
    expect(bambooStalkHeightScale(BAMBOO_STALK_FULL_VOLUME)).toBeCloseTo(
      BAMBOO_STALK_MAX_SCALE,
      12,
    )
    expect(bambooStalkHeightScale(-3)).toBeCloseTo(BAMBOO_STALK_MIN_SCALE, 12)
  })

  it('height is the base height at the law’s scale — monotonic in the seat count', () => {
    let prev = -1
    for (const v of [0, 1, 2, 3, 4, 7]) {
      const g = growBamboo({
        handle: 'H',
        subtaskCount: 0,
        discussionSeats: ['mentor', 'champion', 'guardian', 'conductor', 'maverick', 'ambassador'].slice(0, v),
      })
      expect(g.volume).toBe(Math.min(v, 6))
      expect(g.heightScale).toBeCloseTo(bambooStalkHeightScale(g.volume), 12)
      expect(g.height).toBeCloseTo(BAMBOO_BASE_HEIGHT * g.heightScale, 9)
      // Non-decreasing everywhere; strictly rising until the
      // law's full-volume clamp, flat past it.
      expect(g.height).toBeGreaterThanOrEqual(prev)
      if (g.volume <= BAMBOO_STALK_FULL_VOLUME && prev > 0) {
        expect(g.height).toBeGreaterThan(prev)
      }
      prev = g.height
    }
    // Untouched stands short; fully discussed stands at the bound.
    const bare = growBamboo(spec('T2'))
    expect(bare.height).toBeCloseTo(BAMBOO_BASE_HEIGHT * BAMBOO_STALK_MIN_SCALE, 9)
    const full = growBamboo(spec('T3'))
    expect(full.height).toBeCloseTo(BAMBOO_BASE_HEIGHT * BAMBOO_STALK_MAX_SCALE, 9)
  })
})

describe('growBamboo — segments follow the task’s structure (nested-count family)', () => {
  it('baseline plus one internode per subtask, capped', () => {
    expect(growBamboo(spec('T2')).segments).toBe(BAMBOO_BASE_SEGMENTS)
    expect(growBamboo(spec('T1')).segments).toBe(BAMBOO_BASE_SEGMENTS + 4)
    expect(growBamboo(spec('T3')).segments).toBe(BAMBOO_MAX_SEGMENTS)
    expect(
      growBamboo({ handle: 'X', subtaskCount: 500, discussionSeats: [] }).segments,
    ).toBe(BAMBOO_MAX_SEGMENTS)
  })

  it('nodes bound the segments: base at the shared soil point, top at the height', () => {
    const g = growBamboo(spec('T1'))
    expect(g.nodes.length).toBe(g.segments + 1)
    expect(g.nodes[0].c).toEqual(BAMBOO_BASE)
    const top = g.nodes[g.nodes.length - 1]
    expect(top.c[1]).toBeCloseTo(BAMBOO_BASE[1] - g.height, 9)
    // Internodes shorten gently upward, never lengthen.
    const lens: number[] = []
    for (let i = 0; i < g.segments; i++) {
      lens.push(g.nodes[i].c[1] - g.nodes[i + 1].c[1])
    }
    for (let i = 1; i < lens.length; i++) expect(lens[i]).toBeLessThan(lens[i - 1])
    // The culm tapers and stays near its centreline (a bow, not a lean).
    expect(g.nodes[0].hw).toBeGreaterThan(top.hw)
    for (const n of g.nodes) expect(Math.abs(n.c[0] - BAMBOO_BASE[0])).toBeLessThan(9)
  })

  it('the same spec grows the same culm, point for point', () => {
    expect(growBamboo(spec('T1'))).toEqual(growBamboo(spec('T1')))
    expect(growBamboo(spec('T3'))).toEqual(growBamboo(spec('T3')))
  })
})

describe('growBamboo — leaves derive only from the foliage evidence (§7)', () => {
  it('the skeptic never foliates: named in the raw list, she moves neither height nor leaf', () => {
    const withSkeptic = growBamboo(spec('T3'))
    const without = growBamboo({
      ...spec('T3'),
      discussionSeats: spec('T3').discussionSeats.filter((s) => s !== 'skeptic'),
    })
    expect(withSkeptic.volume).toBe(4)
    expect(withSkeptic.height).toBe(without.height)
    expect(withSkeptic.sprays.length).toBe(without.sprays.length)
    // Non-seat authors (steward, user) foliate nothing either.
    const noise = growBamboo({
      handle: 'N',
      subtaskCount: 0,
      discussionSeats: ['steward', 'user'],
    })
    expect(noise.volume).toBe(0)
    expect(noise.sprays).toEqual([])
  })

  it('sprays stand at the upper knuckles only, sides alternating, count bounded by the evidence', () => {
    const g = growBamboo(spec('T1'))
    expect(g.sprays.length).toBe(Math.min(3, BAMBOO_MAX_SPRAY_NODES))
    expect(g.sprays.map((s) => s.node)).toEqual([g.segments, g.segments - 1, g.segments - 2])
    expect(g.sprays.map((s) => s.side)).toEqual([1, -1, 1])
    for (const s of g.sprays) {
      expect(s.leaves.length).toBe(3 + Math.min(g.volume, BAMBOO_STALK_FULL_VOLUME))
      // Every leaf is a closed lanceolate outline standing off the culm.
      for (const leaf of s.leaves) {
        expect(leaf.pts.length).toBe(8)
        expect(leaf.shade).toBeGreaterThanOrEqual(0)
        expect(leaf.shade).toBeLessThanOrEqual(2)
      }
    }
    // One seat foliates exactly one node; none, none.
    const one = growBamboo({ handle: 'O', subtaskCount: 2, discussionSeats: ['guardian'] })
    expect(one.sprays.length).toBe(1)
    expect(one.sprays[0].node).toBe(one.segments)
    expect(growBamboo(spec('T2')).sprays).toEqual([])
  })
})

/* Painting — structural, against a recording context (the
 * paint.test.ts pattern: jsdom has no rasteriser). */
class RecordingContext {
  fills: string[] = []
  strokes: string[] = []
  fillStyle: string | CanvasGradient | CanvasPattern = ''
  strokeStyle: string | CanvasGradient | CanvasPattern = ''
  lineWidth = 1
  lineCap: CanvasLineCap = 'butt'
  globalAlpha = 1
  save() {}
  restore() {}
  translate() {}
  scale() {}
  beginPath() {}
  moveTo() {}
  lineTo() {}
  closePath() {}
  clip() {}
  clearRect() {}
  fillRect() {
    this.fills.push(String(this.fillStyle))
  }
  fill() {
    this.fills.push(String(this.fillStyle))
  }
  stroke() {
    this.strokes.push(String(this.strokeStyle))
  }
  ellipse() {}
  arc() {}
  setTransform() {}
}

const CULM_FILL = 'rgba(104,134,68,1)'
const STRAW_FILL = 'rgba(209,181,128,1)'

describe('paintBambooScene — the form paints in the Bench’s compositions', () => {
  const paint = (extra: object) => {
    const ctx = new RecordingContext()
    paintBambooScene(ctx as unknown as CanvasRenderingContext2D, {
      bamboo: growBamboo(spec('T1')),
      register: 'wood',
      ...extra,
    })
    return ctx
  }

  it('bare: the culm, a straw collar per knuckle, and leaf-green fills all paint', () => {
    const g = growBamboo(spec('T1'))
    const ctx = paint({ bare: true })
    expect(ctx.fills).toContain(CULM_FILL)
    // One collar fill per interior node (segments of them),
    // plus the top rim.
    expect(ctx.fills.filter((f) => f === STRAW_FILL).length).toBe(g.segments + 1)
    const leafFills = ctx.fills.filter(
      (f) =>
        f.startsWith('rgba(86,116,56') ||
        f.startsWith('rgba(110,140,72') ||
        f.startsWith('rgba(140,168,96'),
    )
    expect(leafFills.length).toBe(
      g.sprays.reduce((n, s) => n + s.leaves.length, 0),
    )
  })

  it('roomed and snapshot compositions paint the same form', () => {
    for (const extra of [{}, { snapshot: true }, { bare: true, snapshot: true }]) {
      const ctx = paint(extra)
      expect(ctx.fills).toContain(CULM_FILL)
      expect(ctx.fills).toContain(STRAW_FILL)
    }
  })

  it('a bare task paints a leafless culm — collars only, no leaf fills', () => {
    const ctx = new RecordingContext()
    paintBambooScene(ctx as unknown as CanvasRenderingContext2D, {
      bamboo: growBamboo(spec('T2')),
      register: 'wood',
      bare: true,
    })
    expect(ctx.fills).toContain(CULM_FILL)
    expect(
      ctx.fills.some(
        (f) =>
          f.startsWith('rgba(86,116,56') ||
          f.startsWith('rgba(110,140,72') ||
          f.startsWith('rgba(140,168,96'),
      ),
    ).toBe(false)
  })

  it('the fit never enlarges and keeps the grown form inside the frame', () => {
    for (const s of specs) {
      const g = growBamboo(s)
      const fit = bambooSceneFit(g)
      expect(fit.scale).toBeLessThanOrEqual(1)
      expect(fit.base).toEqual(g.base)
      expect(g.base[1] - g.height * fit.scale).toBeGreaterThanOrEqual(0)
      expect(g.height * fit.scale).toBeLessThan(SCENE_H)
      expect(g.base[0]).toBeGreaterThan(0)
      expect(g.base[0]).toBeLessThan(SCENE_W)
    }
  })
})
