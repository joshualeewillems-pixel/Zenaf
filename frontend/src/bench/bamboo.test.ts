/**
 * The bamboo procedure — the TASK form (founder, 2026-12-04
 * 14:55: "we need bamboo procedures for tasks also"; slice 2,
 * 2026-12-04 15:30: nesting, knuckle tie-ins, foliage
 * branches, knuckle colour; slice 3, 2026-12-04 16:07:
 * shoots from the ground, the growing pot).
 *
 * Pins, by leg of the dimension mapping (growth.ts's bamboo
 * section names each): HEIGHT follows the Garden's stalk law
 * exactly — the mirror is pinned EQUAL to gardenLogic's own
 * stalkHeightScale, so the two can never drift apart silently;
 * NESTING grows every child tier as its own shoot in the same
 * plant, sized by its own record, SPROUTING FROM THE GROUND
 * (2026-12-04 16:07 — slice 2's hosting-knuckle origin is
 * superseded and its pins restated below); THE POT GROWS to
 * contain the family's ground spread; KNUCKLES each carry
 * their own culm's handle and density; FOLIAGE BRANCHES
 * derive only from the foliage evidence, with the skeptic's
 * §7 exclusion enforced; KNUCKLE DENSITY spans the foliage
 * density range over the stalk law's volume axis; and the
 * plant paints in the Bench's compositions. Geometry claims
 * are proven here; on-device painting is the founder's eye.
 */
import { describe, it, expect } from 'vitest'
import {
  bambooKnuckleDensity,
  bambooStalkHeightScale,
  growBamboo,
  BAMBOO_BASE,
  BAMBOO_BASE_HEIGHT,
  BAMBOO_BASE_SEGMENTS,
  BAMBOO_GROUND_STEP,
  BAMBOO_KNUCKLE_DENSITY_MIN,
  BAMBOO_MAX_BRANCH_NODES,
  BAMBOO_MAX_SEGMENTS,
  BAMBOO_POT_MARGIN,
  BAMBOO_POT_MIN_HALF,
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
    // The parent link is the record's, kept in the model.
    expect(culmOf(g, 'F1A').parentCulm).toBe(0)
    expect(culmOf(g, 'F1A1').parentCulm).toBe(g.culms.indexOf(culmOf(g, 'F1A')))
    expect(culmOf(g, 'F1B').parentCulm).toBe(0)
    expect(culmOf(g, 'F1C').parentCulm).toBe(0)
    // A childless task is a plant of one culm, as before.
    expect(plant('T2').culms.length).toBe(1)
    expect(plant('T1').culms.length).toBe(5)
  })

  it('a shoot is sized by its OWN record, never a fraction of its parent’s', () => {
    const g = plant('F1')
    // F1C is saturated (volume 4): it stands at the law's
    // bound — TALLER than its parent (volume 3).
    expect(culmOf(g, 'F1C').height).toBeCloseTo(BAMBOO_BASE_HEIGHT * BAMBOO_STALK_MAX_SCALE, 9)
    expect(culmOf(g, 'F1C').height).toBeGreaterThan(g.culms[0].height)
    // F1B is untouched: the law's floor, from its own record.
    expect(culmOf(g, 'F1B').height).toBeCloseTo(BAMBOO_BASE_HEIGHT * BAMBOO_STALK_MIN_SCALE, 9)
    // Presentation only: a shoot's culm slims with depth.
    expect(culmOf(g, 'F1A').nodes[0].hw).toBeLessThan(g.culms[0].nodes[0].hw)
    expect(culmOf(g, 'F1A1').nodes[0].hw).toBeLessThan(culmOf(g, 'F1A').nodes[0].hw)
  })
})

describe('growBamboo — shoots sprout from the GROUND, not the bamboo (RULED, 2026-12-04 16:07)', () => {
  it('every culm’s foot stands on the soil line — no culm sprouts from another’s stalk', () => {
    for (const s of specs) {
      const g = growBamboo(s)
      for (const culm of g.culms) {
        // The foot is ON the ground: the shared soil line.
        expect(culm.base[1]).toBe(BAMBOO_BASE[1])
        expect(culm.nodes[0].c).toEqual(culm.base)
        // And it is no other culm's knuckle: the only point
        // a foot shares with another culm is the ground
        // itself — above the soil line, no foot appears.
        for (const other of g.culms) {
          if (other === culm) continue
          for (const n of other.nodes.slice(1)) {
            expect(culm.base).not.toEqual(n.c)
          }
        }
      }
    }
  })

  it('the family is dealt by ground position: in-order slots about the parent, one step apart', () => {
    const g = plant('F1')
    // The in-order spread: F1A leftmost with its own child
    // beside it, the parent at the station, then F1B, F1C.
    const byX = [...g.culms].sort((a, b) => a.base[0] - b.base[0])
    expect(byX.map((c) => c.handle)).toEqual(['F1A', 'F1A1', 'F1', 'F1B', 'F1C'])
    expect(g.culms[0].base).toEqual(BAMBOO_BASE)
    // Neighbours stand exactly one ground step apart, and
    // no two culms share a slot.
    for (let i = 1; i < byX.length; i++) {
      expect(byX[i].base[0] - byX[i - 1].base[0]).toBeCloseTo(BAMBOO_GROUND_STEP, 9)
    }
    expect(new Set(g.culms.map((c) => c.base[0])).size).toBe(g.culms.length)
    // Sides record where a shoot stands relative to its parent.
    expect(culmOf(g, 'F1A').side).toBe(-1)
    expect(culmOf(g, 'F1A1').side).toBe(1)
    expect(culmOf(g, 'F1B').side).toBe(1)
    expect(culmOf(g, 'F1').side).toBe(0)
    // The clump widens by generations: a deeper, wider
    // family spreads further from the station.
    const spread = (h: string) =>
      Math.max(...plant(h).culms.map((c) => Math.abs(c.base[0] - BAMBOO_BASE[0])))
    expect(spread('T3')).toBeGreaterThan(spread('F1'))
    expect(spread('F1')).toBeGreaterThan(spread('T2'))
  })

  it('a culm rises upright from its own ground position, leaning only gently', () => {
    for (const s of specs) {
      for (const culm of growBamboo(s).culms) {
        for (const n of culm.nodes) {
          expect(Math.abs(n.c[0] - culm.base[0])).toBeLessThan(9)
        }
      }
    }
  })
})

describe('growBamboo — the pot grows as necessary (RULED, 2026-12-04 16:07)', () => {
  it('a lone culm keeps the standard pot exactly', () => {
    expect(plant('T2').potHalfWidth).toBe(BAMBOO_POT_MIN_HALF)
    expect(BAMBOO_POT_MIN_HALF).toBe(44)
  })

  it('the pot contains the family’s ground spread, the margin past the outermost culm', () => {
    for (const s of specs) {
      const g = growBamboo(s)
      const need = Math.max(
        ...g.culms.map(
          (c) => Math.abs(c.base[0] - BAMBOO_BASE[0]) + c.nodes[0].hw,
        ),
      )
      expect(g.potHalfWidth).toBeCloseTo(
        Math.max(BAMBOO_POT_MIN_HALF, need + BAMBOO_POT_MARGIN),
        9,
      )
      // Every culm stands IN the pot: its base, with the
      // margin to spare, inside the rim.
      for (const culm of g.culms) {
        expect(
          Math.abs(culm.base[0] - BAMBOO_BASE[0]) + culm.nodes[0].hw,
        ).toBeLessThanOrEqual(g.potHalfWidth - BAMBOO_POT_MARGIN + 1e-9)
      }
    }
    // A wider family grows a wider pot.
    expect(plant('F1').potHalfWidth).toBeGreaterThan(BAMBOO_POT_MIN_HALF)
    expect(plant('T3').potHalfWidth).toBeGreaterThan(plant('F1').potHalfWidth)
  })
})

describe('growBamboo — knuckles carry their own culm’s record (RULED in kind, 2026-12-04 15:30; restated 16:07)', () => {
  it('every knuckle carries its own culm’s handle, volume and density — no knuckle carries another culm’s', () => {
    const g = plant('F1')
    // Slice 2 stamped the parent's knuckles with its
    // children's handles (the hosting joint); the 16:07
    // ruling removes the mechanism — a child's tie to the
    // family is its ground position, and every knuckle is
    // its own culm's throughout.
    const volumes: Record<string, number> = {
      F1: 3,
      F1A: 2,
      F1A1: 1,
      F1B: 0,
      F1C: 4,
    }
    for (const culm of g.culms) {
      for (const n of culm.nodes) {
        expect(n.handle).toBe(culm.handle)
        expect(n.volume).toBe(volumes[culm.handle])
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
  rects: Array<[number, number, number, number]> = []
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
  fillRect(x: number, y: number, w: number, h: number) {
    this.fills.push(String(this.fillStyle))
    this.rects.push([x, y, w, h])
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
    // Every culm of the plant paints its own body.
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

  it('knuckle colour deepens with its own culm’s density (founder, 2026-12-04 15:30)', () => {
    const ctx = paint('F1', { bare: true })
    // The full-density colour appears exactly at the
    // volume-4 knuckles — F1C's own three collars, foot
    // knuckle included: since 2026-12-04 16:07 every culm
    // paints from its own ground knuckle, and no knuckle
    // wears a hosted child's density.
    expect(ctx.fills.filter((f) => f === DEEP_FILL).length).toBe(3)
    // The floor's pure straw stands at F1B's three collars
    // (volume 0), plus the five culms' top rims.
    expect(ctx.fills.filter((f) => f === STRAW_FILL).length).toBe(8)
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

  it('the pot paints at the family’s grown width — the standard pot for a lone culm (founder, 2026-12-04 16:07)', () => {
    // The rim is the fillRect at the rim line (y = 540,
    // height 10): its width is twice the pot's half-width.
    const rimWidth = (ctx: RecordingContext) =>
      ctx.rects.find(([, y, , h]) => y === 540 && h === 10)?.[2]
    const lone = paint('T2', { bare: true })
    expect(rimWidth(lone)).toBe(2 * BAMBOO_POT_MIN_HALF)
    const family = paint('F1', { bare: true })
    expect(rimWidth(family)).toBeCloseTo(2 * plant('F1').potHalfWidth, 9)
    expect(rimWidth(family)!).toBeGreaterThan(rimWidth(lone)!)
    // And on the table alike: the underlay composition
    // takes the same grown pot.
    const roomed = paint('F1', {})
    expect(rimWidth(roomed)).toBeCloseTo(2 * plant('F1').potHalfWidth, 9)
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
