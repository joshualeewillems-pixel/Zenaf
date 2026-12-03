/**
 * Foliage depth interpolation (founder, 2026-12-03): the refined
 * Bench canopy read as sparse and two-dimensional, so interpolated
 * blocks of foliage now stand between the existing bunches — at
 * the geometric midpoint of neighbouring bunches, sized to reach
 * INTO each bunch halfway (never half a bunch's size), carrying no
 * data and encoding no dimension. Layering is the painter's: the
 * Bench (table) paints them behind the tree; the branch portrait
 * paints them in front of everything.
 *
 * Pairing (founder correction, 2026-12-03): the Bench pairs
 * VERTICALLY — each group with the layer immediately above or
 * below it — because sideways nearest-neighbour bridges merged
 * the canopy into one mass. The portrait keeps the nearest
 * pairing. One derivation (buildDepthPads), parameterized by
 * pairing mode; grown trees carry both sets.
 */
import { describe, it, expect } from 'vitest'
import {
  buildDepthPads,
  foliageCoverage,
  foliageGroups,
  growTree,
  type BenchElement,
  type GrownTree,
  type Pad,
} from './growth'
import { paintBranchPortrait, paintScene, type SceneModel } from './paint'

const pad = (handle: string, x: number, y: number, rx = 30, ry = 24): Pad => ({
  c: [x, y],
  handle,
  rx,
  ry,
  n: 5,
})

/** A pad's radial extent along the unit direction (ux, uy). */
const extentAlong = (p: Pad, ux: number, uy: number): number =>
  1 / Math.sqrt((ux / p.rx) ** 2 + (uy / p.ry) ** 2)

describe('buildDepthPads — midpoint position', () => {
  it('places the block at the exact geometric midpoint of the pair', () => {
    const blocks = buildDepthPads([pad('A', 0, 0), pad('B', 200, 80)])
    expect(blocks).toHaveLength(1)
    expect(blocks[0].c[0]).toBeCloseTo(100, 9)
    expect(blocks[0].c[1]).toBeCloseTo(40, 9)
    expect(blocks[0].depthFrom).toEqual(['A', 'B'])
  })

  it('pairs each bunch with its NEAREST neighbour only', () => {
    const blocks = buildDepthPads([
      pad('A', 0, 0, 20, 16),
      pad('B', 100, 0, 20, 16),
      pad('C', 400, 0, 20, 16),
    ])
    const xs = blocks.map((b) => b.c[0]).sort((x, y) => x - y)
    // A-B and B-C midpoints; never the A-C midpoint (200)
    expect(xs).toEqual([50, 250])
  })

  it('a tree with one bunch gains none; none gain none', () => {
    expect(buildDepthPads([pad('A', 0, 0)])).toEqual([])
    expect(buildDepthPads([])).toEqual([])
  })

  it('overlapping pads are ONE group — no block inside a single mass', () => {
    // two pads 30 apart with extents 38/34 overlap into one mass,
    // and a lone mass has no neighbour to bridge to
    const mass = [pad('A', 0, 0, 38, 34), pad('A', 30, 4, 33, 34)]
    expect(foliageGroups(mass)).toHaveLength(1)
    expect(buildDepthPads(mass)).toEqual([])
  })
})

describe('buildDepthPads — halfway reach, not half size', () => {
  it('reaches exactly halfway into two equal bunches', () => {
    const a = pad('A', 0, 0, 30, 24)
    const b = pad('B', 200, 0, 30, 24)
    const [block] = buildDepthPads([a, b])
    const ux = 1
    const uy = 0
    const blockExtent = extentAlong(block, ux, uy)
    const distToA = Math.hypot(block.c[0] - a.c[0], block.c[1] - a.c[1])
    // penetration past A's near edge = halfway depth of A
    const penetration = blockExtent - (distToA - extentAlong(a, ux, uy))
    expect(penetration).toBeCloseTo(extentAlong(a, ux, uy) / 2, 6)
    const distToB = Math.hypot(block.c[0] - b.c[0], block.c[1] - b.c[1])
    const penB = blockExtent - (distToB - extentAlong(b, ux, uy))
    expect(penB).toBeCloseTo(extentAlong(b, ux, uy) / 2, 6)
  })

  it('is NOT half the nearest bunch’s size — distant bunches bridge large', () => {
    const a = pad('A', 0, 0, 20, 16)
    const b = pad('B', 200, 0, 20, 16)
    const [block] = buildDepthPads([a, b])
    // half of A would be rx 10; the bridging block is far larger
    expect(block.rx).toBeGreaterThan(a.rx)
    expect(block.rx).toBeCloseTo(90, 6) // 100 (half the gap) − 10 (half of A's extent)
  })

  it('reaches halfway into asymmetric bunches within the pair’s extent difference', () => {
    const a = pad('A', 0, 0, 40, 32)
    const b = pad('B', 240, 0, 20, 16)
    const [block] = buildDepthPads([a, b])
    const ea = extentAlong(a, 1, 0)
    const eb = extentAlong(b, 1, 0)
    const blockExtent = extentAlong(block, 1, 0)
    const penA = blockExtent - (120 - ea)
    const penB = blockExtent - (120 - eb)
    expect(Math.abs(penA - ea / 2)).toBeLessThanOrEqual(Math.abs(ea - eb) / 4 + 1e-9)
    expect(Math.abs(penB - eb / 2)).toBeLessThanOrEqual(Math.abs(ea - eb) / 4 + 1e-9)
  })

  it('deals no block where the bunches already meet past halfway', () => {
    // centres 30 apart, extents 40: the midpoint already sits
    // deeper than halfway into both — nothing to bridge
    expect(buildDepthPads([pad('A', 0, 0, 40, 32), pad('B', 30, 0, 40, 32)])).toEqual([])
  })
})

describe('buildDepthPads — vertical pairing (the Bench/table)', () => {
  it('a purely horizontal neighbour pair produces NO Bench block but does produce a portrait block', () => {
    const bunches = [pad('A', 300, 200, 34, 27), pad('B', 500, 200, 34, 27)]
    expect(buildDepthPads(bunches, 'vertical')).toEqual([])
    expect(buildDepthPads(bunches, 'nearest')).toHaveLength(1)
    // and the default pairing is the portrait's
    expect(buildDepthPads(bunches)).toHaveLength(1)
  })

  it('bridges only vertically-adjacent layers in a mixed canopy', () => {
    // A over B (a vertical stack); C purely sideways of B, nearer
    // to B than A is not — C is B's horizontal neighbour.
    const bunches = [
      pad('A', 300, 100, 34, 27),
      pad('B', 310, 280, 34, 27),
      pad('C', 540, 280, 34, 27),
    ]
    const vertical = buildDepthPads(bunches, 'vertical')
    // exactly one Bench block: between the stacked layers A and B
    expect(vertical).toHaveLength(1)
    expect(vertical[0].c[0]).toBeCloseTo(305, 9)
    expect(vertical[0].c[1]).toBeCloseTo(190, 9)
    expect(vertical[0].depthFrom).toEqual(['A', 'B'])
    // the portrait pairing also bridges B–C sideways
    const nearest = buildDepthPads(bunches, 'nearest')
    expect(nearest).toHaveLength(2)
    expect(nearest.map((p) => p.depthFrom).sort()).toEqual([
      ['A', 'B'],
      ['B', 'C'],
    ])
  })

  it('pairs each layer with the immediately adjacent one, never across a layer', () => {
    const bunches = [
      pad('A', 300, 100, 34, 27),
      pad('B', 300, 260, 34, 27),
      pad('C', 300, 420, 34, 27),
    ]
    const vertical = buildDepthPads(bunches, 'vertical')
    expect(vertical).toHaveLength(2)
    const ys = vertical.map((p) => p.c[1]).sort((x, y) => x - y)
    // A–B and B–C midpoints; never the A–C midpoint (260)
    expect(ys).toEqual([180, 340])
    for (const p of vertical) expect(p.c[0]).toBeCloseTo(300, 9)
  })

  it('still reaches halfway into each group along the vertical axis', () => {
    const a = pad('A', 0, 0, 30, 24)
    const b = pad('B', 0, 200, 30, 24)
    const [block] = buildDepthPads([a, b], 'vertical')
    expect(block.c[0]).toBeCloseTo(0, 9)
    expect(block.c[1]).toBeCloseTo(100, 9)
    const blockExtent = extentAlong(block, 0, 1)
    const penetration = blockExtent - (100 - extentAlong(a, 0, 1))
    expect(penetration).toBeCloseTo(extentAlong(a, 0, 1) / 2, 6)
  })

  it('a diagonal-dominant neighbour is not a vertical layer', () => {
    // B sits down-right of A, further sideways than down: not the
    // layer above/below, so no Bench block (the portrait bridges)
    const bunches = [pad('A', 100, 100, 30, 24), pad('B', 320, 210, 30, 24)]
    expect(buildDepthPads(bunches, 'vertical')).toEqual([])
    expect(buildDepthPads(bunches, 'nearest')).toHaveLength(1)
  })
})

/* ---------------------------------------------------------------- */
/* growTree integration                                              */
/* ---------------------------------------------------------------- */

const el = (handle: string, weight: number, side: 1 | -1, tGrow: number): BenchElement => ({
  handle,
  register: 'ink',
  side,
  tGrow,
  elev: 16 + weight * 2.2,
  lenOld: 46 + weight * 15,
  sprite: 1,
})

describe('growTree — depth pads derive only from grown bunches', () => {
  const elements = [el('A', 8, -1, 0.3), el('B', 6, 1, 0.62), el('C', 5, -1, 0.78)]

  it('every depth pad centre is the midpoint of two grown foliage groups', () => {
    const grown = growTree(elements, [])
    const groups = foliageGroups([
      ...[...grown.padsByHandle.values()].flat(),
      ...grown.bridges,
    ])
    expect(groups.length).toBeGreaterThan(1)
    expect(grown.depthPads.length).toBeGreaterThan(0)
    for (const dp of grown.depthPads) {
      const isMidpoint = groups.some((a) =>
        groups.some(
          (b) =>
            a !== b &&
            Math.abs(dp.c[0] - (a.c[0] + b.c[0]) / 2) < 1e-9 &&
            Math.abs(dp.c[1] - (a.c[1] + b.c[1]) / 2) < 1e-9,
        ),
      )
      expect(isMidpoint).toBe(true)
    }
  })

  it('is deterministic and stays out of the coverage metric', () => {
    const a = growTree(elements, [])
    const b = growTree(elements, [])
    expect(JSON.stringify(a.depthPads)).toBe(JSON.stringify(b.depthPads))
    // coverage remains anchor + canopy + bridge areas only
    let area = 0
    const add = (p: Pad) => {
      area += Math.PI * p.rx * p.ry
    }
    for (const pads of a.padsByHandle.values()) pads.forEach(add)
    a.canopyPads.forEach(add)
    a.bridges.forEach(add)
    expect(foliageCoverage(a)).toBeCloseTo(area, 9)
  })

  it('the Bench set bridges only vertically-adjacent grown groups', () => {
    const grown = growTree(elements, [])
    const groups = foliageGroups([
      ...[...grown.padsByHandle.values()].flat(),
      ...grown.bridges,
    ])
    for (const dp of grown.depthPadsVertical) {
      // every Bench block is the midpoint of two groups whose
      // vertical separation exceeds their horizontal separation
      const ok = groups.some((a) =>
        groups.some(
          (b) =>
            a !== b &&
            Math.abs(dp.c[0] - (a.c[0] + b.c[0]) / 2) < 1e-9 &&
            Math.abs(dp.c[1] - (a.c[1] + b.c[1]) / 2) < 1e-9 &&
            Math.abs(b.c[1] - a.c[1]) > Math.abs(b.c[0] - a.c[0]),
        ),
      )
      expect(ok).toBe(true)
    }
    // deterministic, like the nearest set
    const again = growTree(elements, [])
    expect(JSON.stringify(again.depthPadsVertical)).toBe(
      JSON.stringify(grown.depthPadsVertical),
    )
  })
})

/* ---------------------------------------------------------------- */
/* Layer order — recording context                                   */
/* ---------------------------------------------------------------- */

function recordingCtx() {
  const fills: string[] = []
  const state: Record<string, unknown> = {}
  const ctx = new Proxy(
    {},
    {
      get(_t, prop) {
        if (prop in state) return state[prop as string]
        return (..._args: unknown[]) => {
          if (prop === 'fill' || prop === 'fillRect') fills.push(String(state.fillStyle))
          if (prop === 'createLinearGradient' || prop === 'createRadialGradient') {
            return { addColorStop() {} }
          }
          return undefined
        }
      },
      set(_t, prop, v) {
        state[prop as string] = v
        return true
      },
    },
  )
  return { ctx: ctx as unknown as CanvasRenderingContext2D, fills }
}

const BARK = 'rgba(115,94,76'

const elementFor = (handle: string): BenchElement => ({
  handle,
  register: 'ink',
  side: 1,
  tGrow: 0.5,
  elev: 24,
  lenOld: 90,
  sprite: 1,
})

function handGrown(depthPadsVertical: Pad[]): GrownTree {
  const bunchA = pad('A', 300, 200, 34, 27)
  const bunchB = pad('B', 500, 200, 34, 27)
  return {
    primaries: new Map(),
    wood: [
      { pts: [[320, 420], [330, 320], [310, 220]], wRoot: 3, wTip: 0.7, gen: 0, handle: 'A', register: 'ink' },
      { pts: [[480, 420], [470, 320], [490, 220]], wRoot: 3, wTip: 0.7, gen: 0, handle: 'B', register: 'ink' },
    ],
    twigs: [],
    recordTwigs: [],
    anchors: new Map(),
    padsByHandle: new Map([
      ['A', [bunchA]],
      ['B', [bunchB]],
    ]),
    canopyPads: [],
    bridges: [],
    depthPads: [],
    depthPadsVertical,
    trunkPath: [
      [400, 600],
      [400, 300],
    ],
  }
}

const elementsByHandle = new Map([
  ['A', elementFor('A')],
  ['B', elementFor('B')],
])

describe('paintScene — depth pads behind the tree (the table)', () => {
  it('paints the interpolated blocks before the first wood fill', () => {
    // the Bench paints the VERTICAL pairing: two stacked groups
    const depth = buildDepthPads(
      [pad('A', 300, 140, 34, 27), pad('B', 340, 320, 34, 27)],
      'vertical',
    )
    expect(depth).toHaveLength(1)
    const model = (grown: GrownTree): SceneModel => ({
      grown,
      register: 'wood',
      elementsByHandle,
      discussion: new Map(),
      branches: [
        { id: 'A', jin: false, widthScale: 1, wireSeatColour: null },
        { id: 'B', jin: false, widthScale: 1, wireSeatColour: null },
      ],
      twigs: [],
      footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
      showExploratory: false,
      selectedId: null,
      pencil: null,
      bare: true,
    })
    const withDepth = recordingCtx()
    paintScene(withDepth.ctx, model(handGrown(depth)))
    const without = recordingCtx()
    paintScene(without.ctx, model(handGrown([])))
    const firstBark = (fills: string[]) => fills.findIndex((f) => f.startsWith(BARK))
    expect(firstBark(withDepth.fills)).toBeGreaterThan(firstBark(without.fills))
    expect(withDepth.fills.length).toBeGreaterThan(without.fills.length)
  })
})

describe('paintBranchPortrait — depth pads in front of everything', () => {
  it('paints the branch’s own interpolated blocks after the wood and bunches', () => {
    const bunches = [pad('A', 20, 60, 30, 24), pad('A', 110, 20, 30, 24)]
    const depth = buildDepthPads(bunches)
    expect(depth).toHaveLength(1)
    const grown = (depthPads: Pad[]): GrownTree => ({
      primaries: new Map(),
      wood: [
        { pts: [[0, 110], [45, 60], [100, 10]], wRoot: 3, wTip: 0.7, gen: 0, handle: 'A', register: 'ink' },
      ],
      twigs: [],
      recordTwigs: [],
      anchors: new Map(),
      padsByHandle: new Map([['A', bunches]]),
      canopyPads: [],
      bridges: [],
      depthPads,
      depthPadsVertical: [],
      trunkPath: [],
    })
    const frame = { x: 0, y: 0, w: 380, h: 300 }
    const withDepth = recordingCtx()
    paintBranchPortrait(withDepth.ctx, grown(depth), 'A', elementsByHandle, frame)
    const without = recordingCtx()
    paintBranchPortrait(without.ctx, grown([]), 'A', elementsByHandle, frame)
    // the no-depth fill sequence is a strict prefix: the depth
    // block's fills are appended in front, after everything else
    expect(withDepth.fills.length).toBeGreaterThan(without.fills.length)
    expect(withDepth.fills.slice(0, without.fills.length)).toEqual(without.fills)
  })

  it('leaves out blocks reaching in from a neighbouring branch', () => {
    const bunches = [pad('A', 20, 60, 30, 24), pad('B', 110, 20, 30, 24)]
    const depth = buildDepthPads(bunches)
    expect(depth).toHaveLength(1)
    const grown: GrownTree = {
      primaries: new Map(),
      wood: [
        { pts: [[0, 110], [45, 60], [100, 10]], wRoot: 3, wTip: 0.7, gen: 0, handle: 'A', register: 'ink' },
      ],
      twigs: [],
      recordTwigs: [],
      anchors: new Map(),
      padsByHandle: new Map([['A', [bunches[0]]]]),
      canopyPads: [],
      bridges: [],
      depthPads: depth,
      depthPadsVertical: [],
      trunkPath: [],
    }
    const rec = recordingCtx()
    const out = paintBranchPortrait(rec.ctx, grown, 'A', elementsByHandle, { x: 0, y: 0, w: 380, h: 300 })
    expect(out).not.toBeNull()
    const bare = recordingCtx()
    paintBranchPortrait(bare.ctx, { ...grown, depthPads: [] }, 'A', elementsByHandle, { x: 0, y: 0, w: 380, h: 300 })
    expect(rec.fills).toEqual(bare.fills)
  })
})
