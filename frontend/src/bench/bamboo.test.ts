/**
 * The bamboo procedure — the TASK form (founder, 2026-12-04
 * 14:55: "we need bamboo procedures for tasks also"; slice 2,
 * 2026-12-04 15:30: nesting, knuckle tie-ins, foliage
 * branches, knuckle colour).
 *
 * Pins, by leg of the dimension mapping (growth.ts's bamboo
 * section names each): HEIGHT follows the Garden's stalk law
 * exactly — the mirror is pinned EQUAL to gardenLogic's own
 * stalkHeightScale, so the two can never drift apart silently;
 * NESTING grows every child tier as its own shoot in the same
 * plant, sized by its own record; KNUCKLES tie in like
 * branches — a hosting knuckle carries the child's handle and
 * the child's density; FOLIAGE BRANCHES derive only from the
 * foliage evidence, with the skeptic's §7 exclusion enforced;
 * KNUCKLE DENSITY spans the foliage density range over the
 * stalk law's volume axis; and the plant paints in the
 * Bench's compositions. Geometry claims are proven here;
 * on-device painting is the founder's eye.
 */
import { describe, it, expect } from 'vitest'
import {
  bambooKnuckleDensity,
  bambooStalkHeightScale,
  growBamboo,
  BAMBOO_BASE,
  BAMBOO_BASE_HEIGHT,
  BAMBOO_BASE_SEGMENTS,
  BAMBOO_KNUCKLE_DENSITY_MIN,
  BAMBOO_MAX_BRANCH_NODES,
  BAMBOO_MAX_SEGMENTS,
  BAMBOO_STALK_FULL_VOLUME,
  BAMBOO_STALK_MAX_SCALE,
  BAMBOO_STALK_MIN_SCALE,
  type BambooSpec,
  type GrownBamboo,
  type GrownCulm,
} from './growth'
import {
  bambooSceneFit,
  paintBambooScene,
  BAMBOO_COLLAR_DEEP,
  SCENE_H,
  SCENE_W,
} from './paint'
import { stalkHeightScale } from '../garden/gardenLogic'
import bambooFixture from './__fixtures__/bamboo-fixture.json'

const specs = bambooFixture.tasks as unknown as BambooSpec[]
const byHandle = new Map(specs.map((s) => [s.handle, s]))
const spec = (h: string): BambooSpec => byHandle.get(h)!
const plant = (h: string): GrownBamboo => growBamboo(spec(h))
const primary = (h: string): GrownCulm => plant(h).culms[0]
const culmOf = (g: GrownBamboo, h: string): GrownCulm =>
  g.culms.find((c) => c.handle === h)!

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
        discussionSeats: ['mentor', 'champion', 'guardian', 'conductor', 'maverick', 'ambassador'].slice(0, v),
      }).culms[0]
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
    expect(primary('T2').height).toBeCloseTo(BAMBOO_BASE_HEIGHT * BAMBOO_STALK_MIN_SCALE, 9)
    expect(primary('T3').height).toBeCloseTo(BAMBOO_BASE_HEIGHT * BAMBOO_STALK_MAX_SCALE, 9)
  })
})

describe('growBamboo — segments articulate the culm (baseline + one per child, capped)', () => {
  it('baseline plus one internode per child, capped', () => {
    expect(primary('T2').segments).toBe(BAMBOO_BASE_SEGMENTS)
    expect(primary('T1').segments).toBe(BAMBOO_BASE_SEGMENTS + 4)
    expect(primary('T3').segments).toBe(BAMBOO_MAX_SEGMENTS)
    const many: BambooSpec = {
      handle: 'X',
      discussionSeats: [],
      children: Array.from({ length: 500 }, (_, i) => ({
        handle: `X${i}`,
        discussionSeats: [],
      })),
    }
    expect(growBamboo(many).culms[0].segments).toBe(BAMBOO_MAX_SEGMENTS)
  })

  it('nodes bound the segments: base at the shared soil point, top at the height', () => {
    const g = primary('T1')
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

  it('the same spec grows the same plant, point for point', () => {
    expect(growBamboo(spec('T1'))).toEqual(growBamboo(spec('T1')))
    expect(growBamboo(spec('F1'))).toEqual(growBamboo(spec('F1')))
  })
})

describe('growBamboo — nesting: tiers sprout as shoots in the same plant (RULED, 2026-12-04 15:30)', () => {
  it('every tier grows its own culm, pre-order, one plant', () => {
    const g = plant('F1')
    expect(g.handle).toBe('F1')
    expect(g.base).toEqual(BAMBOO_BASE)
    expect(g.culms.map((c) => c.handle)).toEqual(['F1', 'F1A', 'F1A1', 'F1B', 'F1C'])
    expect(g.culms.map((c) => c.depth)).toEqual([0, 1, 2, 1, 1])
    // A childless task is a plant of one culm, as before.
    expect(plant('T2').culms.length).toBe(1)
    expect(plant('T1').culms.length).toBe(5)
  })

  it('a shoot sprouts from its hosting knuckle: its foot IS the knuckle’s point', () => {
    const g = plant('F1')
    const parent = g.culms[0]
    const f1a = culmOf(g, 'F1A')
    expect(f1a.parentCulm).toBe(0)
    expect(f1a.parentNode).toBe(1)
    expect(f1a.base).toEqual(parent.nodes[1].c)
    const f1a1 = culmOf(g, 'F1A1')
    expect(f1a1.parentCulm).toBe(g.culms.indexOf(f1a))
    expect(f1a1.parentNode).toBe(1)
    expect(f1a1.base).toEqual(f1a.nodes[1].c)
    // Children take successive knuckles up the parent.
    expect(culmOf(g, 'F1B').parentNode).toBe(2)
    expect(culmOf(g, 'F1C').parentNode).toBe(3)
    // And the parent grew enough knuckles to host them all.
    expect(parent.segments).toBe(BAMBOO_BASE_SEGMENTS + 3)
    expect(culmOf(g, 'F1A').segments).toBe(BAMBOO_BASE_SEGMENTS + 1)
  })

  it('a shoot is sized by its OWN record, never a fraction of its parent’s', () => {
    const g = plant('F1')
    // F1C is saturated (volume 4): it stands at the law's
    // bound — TALLER than its parent (volume 3), though it
    // sprouts from the parent's third knuckle.
    expect(culmOf(g, 'F1C').height).toBeCloseTo(BAMBOO_BASE_HEIGHT * BAMBOO_STALK_MAX_SCALE, 9)
    expect(culmOf(g, 'F1C').height).toBeGreaterThan(g.culms[0].height)
    // F1B is untouched: the law's floor, from its own record.
    expect(culmOf(g, 'F1B').height).toBeCloseTo(BAMBOO_BASE_HEIGHT * BAMBOO_STALK_MIN_SCALE, 9)
    // Presentation only: a shoot's culm slims with depth.
    expect(culmOf(g, 'F1A').nodes[0].hw).toBeLessThan(g.culms[0].nodes[0].hw)
    expect(culmOf(g, 'F1A1').nodes[0].hw).toBeLessThan(culmOf(g, 'F1A').nodes[0].hw)
  })
})

describe('growBamboo — knuckles tie in like branches (RULED, 2026-12-04 15:30)', () => {
  it('a hosting knuckle carries the child’s handle and the child’s density; plain knuckles carry the culm’s own', () => {
    const g = plant('F1')
    const parent = g.culms[0]
    // The foot knuckle and every unhosted knuckle are the
    // culm's own (volume 3).
    expect(parent.nodes[0].handle).toBe('F1')
    expect(parent.nodes[4].handle).toBe('F1')
    expect(parent.nodes[5].handle).toBe('F1')
    expect(parent.nodes[0].volume).toBe(3)
    // Hosting knuckles: the children's handles, the
    // children's volumes (F1A 2, F1B 0, F1C 4).
    expect(parent.nodes[1].handle).toBe('F1A')
    expect(parent.nodes[1].volume).toBe(2)
    expect(parent.nodes[2].handle).toBe('F1B')
    expect(parent.nodes[2].volume).toBe(0)
    expect(parent.nodes[3].handle).toBe('F1C')
    expect(parent.nodes[3].volume).toBe(4)
    // The tie-in is recursive: F1A's first knuckle hosts F1A1.
    const f1a = culmOf(g, 'F1A')
    expect(f1a.nodes[1].handle).toBe('F1A1')
    expect(f1a.nodes[1].volume).toBe(1)
    expect(f1a.nodes[0].handle).toBe('F1A')
    // Every knuckle's density is the density of what it ties in.
    for (const culm of g.culms) {
      for (const n of culm.nodes) {
        expect(n.density).toBeCloseTo(bambooKnuckleDensity(n.volume), 12)
      }
    }
  })
})

describe('bambooKnuckleDensity — the foliage density range over the volume axis (2026-12-04 15:30)', () => {
  it('spans [0.65, 1] from no conversation to full volume, clamped and monotonic', () => {
    expect(bambooKnuckleDensity(0)).toBeCloseTo(BAMBOO_KNUCKLE_DENSITY_MIN, 12)
    expect(BAMBOO_KNUCKLE_DENSITY_MIN).toBe(0.65)
    expect(bambooKnuckleDensity(2)).toBeCloseTo(0.825, 12)
    expect(bambooKnuckleDensity(BAMBOO_STALK_FULL_VOLUME)).toBeCloseTo(1, 12)
    expect(bambooKnuckleDensity(9)).toBeCloseTo(1, 12)
    let prev = -1
    for (const v of [0, 1, 2, 3, 4, 5]) {
      expect(bambooKnuckleDensity(v)).toBeGreaterThanOrEqual(prev)
      prev = bambooKnuckleDensity(v)
    }
  })
})

describe('growBamboo — foliage branches derive only from the foliage evidence (§7)', () => {
  it('the skeptic never foliates: named in the raw list, she moves neither height nor leaf', () => {
    const withSkeptic = primary('T3')
    const without = growBamboo({
      ...spec('T3'),
      discussionSeats: spec('T3').discussionSeats.filter((s) => s !== 'skeptic'),
    }).culms[0]
    expect(withSkeptic.volume).toBe(4)
    expect(withSkeptic.height).toBe(without.height)
    expect(withSkeptic.branches.length).toBe(without.branches.length)
    // Non-seat authors (steward, user) foliate nothing either.
    const noise = growBamboo({
      handle: 'N',
      discussionSeats: ['steward', 'user'],
    }).culms[0]
    expect(noise.volume).toBe(0)
    expect(noise.branches).toEqual([])
  })

  it('branches stand at the upper knuckles only, sides alternating, count bounded by the evidence', () => {
    const g = primary('T1')
    expect(g.branches.length).toBe(Math.min(3, BAMBOO_MAX_BRANCH_NODES))
    expect(g.branches.map((b) => b.node)).toEqual([g.segments, g.segments - 1, g.segments - 2])
    expect(g.branches.map((b) => b.side)).toEqual([1, -1, 1])
    // Foliage attributes to its culm, as a pad to its branch.
    for (const b of g.branches) expect(b.handle).toBe('T1')
    for (const b of g.branches) {
      expect(b.leaves.length).toBe(3 + Math.min(g.volume, BAMBOO_STALK_FULL_VOLUME))
      // Every leaf is a closed lanceolate outline standing off the culm.
      for (const leaf of b.leaves) {
        expect(leaf.pts.length).toBe(8)
        expect(leaf.shade).toBeGreaterThanOrEqual(0)
        expect(leaf.shade).toBeLessThanOrEqual(2)
      }
    }
    // One seat foliates exactly one knuckle; none, none.
    const one = growBamboo({ handle: 'O', discussionSeats: ['guardian'], children: [{ handle: 'O1', discussionSeats: [] }] }).culms[0]
    expect(one.branches.length).toBe(1)
    expect(one.branches[0].node).toBe(one.segments)
    expect(primary('T2').branches).toEqual([])
  })

  it('every culm foliates in parallel, from its own record', () => {
    const g = plant('F1')
    expect(g.culms[0].branches.length).toBe(3) // volume 3
    expect(culmOf(g, 'F1A').branches.length).toBe(2) // volume 2
    expect(culmOf(g, 'F1A1').branches.length).toBe(1) // volume 1
    expect(culmOf(g, 'F1B').branches).toEqual([]) // volume 0
    expect(culmOf(g, 'F1C').branches.length).toBe(3) // volume 4, capped
    for (const culm of g.culms) {
      for (const b of culm.branches) expect(b.handle).toBe(culm.handle)
    }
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
const DEEP_FILL = `rgba(${BAMBOO_COLLAR_DEEP[0]},${BAMBOO_COLLAR_DEEP[1]},${BAMBOO_COLLAR_DEEP[2]},1)`
const LEAF_FILLS = ['rgba(86,116,56', 'rgba(110,140,72', 'rgba(140,168,96']
const leafFillCount = (ctx: RecordingContext) =>
  ctx.fills.filter((f) => LEAF_FILLS.some((p) => f.startsWith(p))).length

describe('paintBambooScene — the plant paints in the Bench’s compositions', () => {
  const paint = (handle: string, extra: object) => {
    const ctx = new RecordingContext()
    paintBambooScene(ctx as unknown as CanvasRenderingContext2D, {
      bamboo: plant(handle),
      register: 'wood',
      ...extra,
    })
    return ctx
  }

  it('bare: the culm, a straw collar per knuckle, and leaf-green fills all paint', () => {
    const g = plant('T1')
    const ctx = paint('T1', { bare: true })
    expect(ctx.fills).toContain(CULM_FILL)
    // T1's primary culm is undiscussed at its own knuckles
    // only in part — but its children are shoots now; the
    // pure-straw fills are the five rims plus the barest
    // hosting knuckles. The pin that carries slice 1's
    // meaning stands on T2 below; here: every culm paints.
    expect(ctx.fills.filter((f) => f === CULM_FILL).length).toBe(g.culms.length)
    const totalLeaves = g.culms.reduce(
      (n, c) => n + c.branches.reduce((m, b) => m + b.leaves.length, 0),
      0,
    )
    expect(leafFillCount(ctx)).toBe(totalLeaves)
  })

  it('a bare task paints a leafless culm — collars at the density floor, pure straw, plus the rim', () => {
    const g = primary('T2')
    const ctx = paint('T2', { bare: true })
    expect(ctx.fills).toContain(CULM_FILL)
    // One collar fill per interior knuckle (segments of
    // them), all at the floor's pure straw, plus the top rim.
    expect(ctx.fills.filter((f) => f === STRAW_FILL).length).toBe(g.segments + 1)
    expect(leafFillCount(ctx)).toBe(0)
  })

  it('knuckle colour deepens with the tied item’s density (founder, 2026-12-04 15:30)', () => {
    const ctx = paint('F1', { bare: true })
    // The full-density colour appears exactly at the
    // volume-4 knuckles: F1's hosting knuckle for F1C, and
    // F1C's own two painted collars (its foot knuckle is
    // the hosting one, already counted on the parent).
    expect(ctx.fills.filter((f) => f === DEEP_FILL).length).toBe(3)
    // And the floor's pure straw still stands at F1B's
    // hosting knuckle (with the five culms' rims).
    expect(ctx.fills.filter((f) => f === STRAW_FILL).length).toBeGreaterThanOrEqual(6)
    // Between the ends, the parent's own volume-3 collars
    // take an intermediate colour: the collar fills are not
    // all one colour.
    const collarish = new Set(
      ctx.fills.filter(
        (f) => f !== CULM_FILL && !LEAF_FILLS.some((p) => f.startsWith(p)),
      ),
    )
    expect(collarish.size).toBeGreaterThanOrEqual(4)
  })

  it('roomed and snapshot compositions paint the same plant', () => {
    for (const extra of [{}, { snapshot: true }, { bare: true, snapshot: true }]) {
      const ctx = paint('F1', extra)
      expect(ctx.fills).toContain(CULM_FILL)
      expect(ctx.fills).toContain(DEEP_FILL)
    }
  })

  it('the fit never enlarges and keeps the grown plant inside the frame', () => {
    for (const s of specs) {
      const g = growBamboo(s)
      const fit = bambooSceneFit(g)
      expect(fit.scale).toBeLessThanOrEqual(1)
      expect(fit.base).toEqual(g.base)
      expect(g.culms[0].height * fit.scale).toBeLessThan(SCENE_H)
      expect(g.base[0]).toBeGreaterThan(0)
      expect(g.base[0]).toBeLessThan(SCENE_W)
    }
  })
})
