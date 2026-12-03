/**
 * Foliage depth interpolation (founder, 2026-12-03): the refined
 * Bench canopy read as sparse and two-dimensional, so interpolated
 * blocks of foliage now stand between the existing bunches — at
 * the geometric midpoint of neighbouring bunches, sized to reach
 * INTO each bunch halfway (never half a bunch's size), carrying no
 * data and encoding no dimension. The halfway rule is in-plane:
 * the centre is the exact 2D midpoint (halfway horizontally and
 * vertically, each axis separately) and the extent reaches
 * halfway into EACH bunch, measured on the bunches' own pads.
 * Layering is the painters' law (DepthLayer in paint.ts): behind
 * the wood in every table-side instance — Bench scene, whole
 * forms, branch portrait; in front only in the garden snapshot,
 * whose painter is not built yet.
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
  type FoliageGroup,
  type GrownTree,
  type Pad,
} from './growth'
import { paintBranchPortrait, paintScene, type SceneModel } from './paint'
import fixture from './__fixtures__/growth-fixture.json'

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

  it('sits halfway horizontally AND halfway vertically — each axis separately', () => {
    // unequal bunches on a diagonal: the centre is the midpoint
    // of the centres on the x axis and on the y axis independently
    // (the rule is in-plane; nothing about the pair axis or a
    // depth axis enters the placement)
    const blocks = buildDepthPads([pad('A', 10, 300, 44, 20), pad('B', 250, 60, 24, 40)])
    expect(blocks).toHaveLength(1)
    expect(blocks[0].c[0]).toBeCloseTo((10 + 250) / 2, 9)
    expect(blocks[0].c[1]).toBeCloseTo((300 + 60) / 2, 9)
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

  it('reaches halfway into BOTH bunches of an asymmetric pair — no floating side', () => {
    const a = pad('A', 0, 0, 40, 32)
    const b = pad('B', 240, 0, 20, 16)
    const [block] = buildDepthPads([a, b])
    const ea = extentAlong(a, 1, 0)
    const eb = extentAlong(b, 1, 0)
    const blockExtent = extentAlong(block, 1, 0)
    const penA = blockExtent - (120 - ea)
    const penB = blockExtent - (120 - eb)
    // the smaller bunch is reached exactly halfway…
    expect(penB).toBeCloseTo(eb / 2, 6)
    // …and the larger is reached AT LEAST halfway — sunk past
    // halfway by half the pair's extent difference, never short
    // of it. (The first build averaged the two reaches and fell
    // short of one side of every asymmetric pair: floating.)
    expect(penA).toBeGreaterThanOrEqual(ea / 2 - 1e-9)
    expect(penA - ea / 2).toBeCloseTo(Math.abs(ea - eb) / 2, 6)
  })

  it('deals no block where the bunches already meet past halfway', () => {
    // centres 30 apart, extents 40: the midpoint already sits
    // deeper than halfway into both — nothing to bridge
    expect(buildDepthPads([pad('A', 0, 0, 40, 32), pad('B', 30, 0, 40, 32)])).toEqual([])
  })
})

/* ---------------------------------------------------------------- */
/* The halfway rule as an invariant, on every dealt block            */
/* ---------------------------------------------------------------- */

/** A group's extent toward (ux, uy), measured on its member pads
 *  — the visible mass, not the bounding ellipse. */
const groupExtentToward = (g: FoliageGroup, ux: number, uy: number): number => {
  let e = 0
  for (const m of g.members) {
    const proj = (m.c[0] - g.c[0]) * ux + (m.c[1] - g.c[1]) * uy
    e = Math.max(e, proj + extentAlong(m, ux, uy))
  }
  return e
}

/** Assert the founder's rule for one dealt block: centre at the
 *  exact per-axis midpoint of the two groups it bridges, and
 *  in-plane extent reaching halfway into EACH of them. */
const expectBlockBridges = (block: Pad, groups: FoliageGroup[]) => {
  let found = false
  for (const a of groups) {
    for (const b of groups) {
      if (a === b) continue
      if (Math.abs(block.c[0] - (a.c[0] + b.c[0]) / 2) > 1e-9) continue
      if (Math.abs(block.c[1] - (a.c[1] + b.c[1]) / 2) > 1e-9) continue
      found = true
      const dx = b.c[0] - a.c[0]
      const dy = b.c[1] - a.c[1]
      const d = Math.hypot(dx, dy)
      const ux = dx / d
      const uy = dy / d
      const extent = extentAlong(block, ux, uy)
      const needA = d / 2 - groupExtentToward(a, ux, uy) / 2
      const needB = d / 2 - groupExtentToward(b, -ux, -uy) / 2
      expect(extent).toBeGreaterThanOrEqual(needA - 1e-6)
      expect(extent).toBeGreaterThanOrEqual(needB - 1e-6)
    }
  }
  expect(found).toBe(true)
}

const expectRuleHolds = (bunches: Pad[], pairing?: 'nearest' | 'vertical') => {
  const groups = foliageGroups(bunches)
  const blocks = buildDepthPads(bunches, pairing)
  for (const block of blocks) expectBlockBridges(block, groups)
  return blocks
}

describe('buildDepthPads — the halfway rule holds on every block', () => {
  it('equal, asymmetric, and diagonal pairs', () => {
    expectRuleHolds([pad('A', 0, 0, 30, 24), pad('B', 200, 0, 30, 24)])
    expectRuleHolds([pad('A', 0, 0, 40, 32), pad('B', 240, 0, 20, 16)])
    // a 45° pair — the case where the ellipse solve degenerates
    const diagonal = expectRuleHolds([pad('A', 0, 0, 30, 24), pad('B', 150, 150, 30, 24)])
    expect(diagonal).toHaveLength(1)
    // a diagonal asymmetric pair, off-axis
    expectRuleHolds([pad('A', 0, 0, 44, 20), pad('B', 210, 130, 22, 38)])
  })

  it('a multi-pad group is measured on its pads, not its bounding ellipse', () => {
    const blocks = expectRuleHolds([
      pad('A', 0, 0, 30, 24),
      pad('A', 40, 10, 30, 24),
      pad('B', 260, -30, 26, 20),
    ])
    expect(blocks).toHaveLength(1)
  })

  it('a three-layer stack, under both pairings', () => {
    const stack = [
      pad('A', 300, 100, 34, 27),
      pad('B', 310, 280, 34, 27),
      pad('C', 295, 460, 34, 27),
    ]
    expectRuleHolds(stack)
    expectRuleHolds(stack, 'vertical')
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

  it('every grown depth pad reaches halfway into both its groups — both pairings', () => {
    const grown = growTree(elements, [])
    const bunches = [...[...grown.padsByHandle.values()].flat(), ...grown.bridges]
    const groups = foliageGroups(bunches)
    expect(grown.depthPads.length).toBeGreaterThan(0)
    for (const dp of grown.depthPads) expectBlockBridges(dp, groups)
    for (const dp of grown.depthPadsVertical) expectBlockBridges(dp, groups)
  })
})

/* ---------------------------------------------------------------- */
/* The frozen B1 fixture — the rule on the real grown forms          */
/* ---------------------------------------------------------------- */

const b1Dump = fixture as unknown as {
  trees: Record<
    string,
    {
      elements: Array<{
        handle: string
        register: BenchElement['register']
        side: 1 | -1
        t_grow: number
        elev: number
        len_old: number
        sprite: number
      }>
      crosses: Array<[string, string]>
    }
  >
}
const b1 = b1Dump.trees.B1
const b1Elements: BenchElement[] = b1.elements.map((e) => ({
  handle: e.handle,
  register: e.register,
  side: e.side,
  tGrow: e.t_grow,
  elev: e.elev,
  lenOld: e.len_old,
  sprite: e.sprite,
}))
const b1Crosses: Array<readonly [string, string]> = b1.crosses.map(
  (c) => [c[0], c[1]] as const,
)
const bunchesOf = (grown: GrownTree): Pad[] => [
  ...[...grown.padsByHandle.values()].flat(),
  ...grown.bridges,
]

describe('B1 fixture — the halfway rule on the real forms', () => {
  it('the Bench/table set (vertical pairing): every block reaches both its layers', () => {
    const grown = growTree(b1Elements, b1Crosses, [], {
      trunk: { form: 'tree', nestedCount: b1Elements.length },
    })
    const groups = foliageGroups(bunchesOf(grown))
    expect(grown.depthPadsVertical.length).toBeGreaterThan(0)
    for (const dp of grown.depthPadsVertical) expectBlockBridges(dp, groups)
  })

  it('the whole forms — tree and bush: every block reaches both its groups', () => {
    const tree = growTree(b1Elements, b1Crosses, [], {
      habit: 'bench',
      trunk: { form: 'tree', nestedCount: b1Elements.length },
    })
    const bush = growTree(b1Elements, b1Crosses, [], {
      habit: 'wide',
      trunk: { form: 'bush', nestedCount: b1Elements.length },
    })
    for (const grown of [tree, bush]) {
      const groups = foliageGroups(bunchesOf(grown))
      expect(grown.depthPads.length).toBeGreaterThan(0)
      for (const dp of grown.depthPads) expectBlockBridges(dp, groups)
    }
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

describe('paintBranchPortrait — depth pads behind the wood (table-side form)', () => {
  const grownWith = (bunches: Pad[], depthPads: Pad[] = []): GrownTree => ({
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
  const firstBark = (fills: string[]) => fills.findIndex((f) => f.startsWith(BARK))
  // two bunches of the branch's own, far enough apart to bridge
  const bridged = [pad('A', 20, 60, 30, 24), pad('A', 110, 20, 30, 24)]
  // the same two bunches overlapping into ONE mass — nothing to bridge
  const merged = [pad('A', 20, 60, 30, 24), pad('A', 45, 50, 30, 24)]

  it('derives the block from the portrait’s own bunches and paints it before the wood', () => {
    // grown.depthPads is empty: the block exists only because the
    // portrait derives it from its own (scaled) bunches
    const withBlock = recordingCtx()
    paintBranchPortrait(withBlock.ctx, grownWith(bridged), 'A', elementsByHandle, frame)
    const noBlock = recordingCtx()
    paintBranchPortrait(noBlock.ctx, grownWith(merged), 'A', elementsByHandle, frame)
    expect(withBlock.fills.length).toBeGreaterThan(noBlock.fills.length)
    // behind: the block's fills precede the first wood (bark) fill,
    // where the unbridged portrait starts painting wood at once
    expect(firstBark(withBlock.fills)).toBeGreaterThan(0)
    expect(firstBark(noBlock.fills)).toBe(0)
  })

  it('the garden-snapshot seam: ’front’ paints the same block after everything', () => {
    // 'front' is reserved for the garden snapshot painter (not yet
    // built — DepthLayer in paint.ts); this pins that the seam
    // exists and means what it documents, nothing more.
    const behind = recordingCtx()
    paintBranchPortrait(behind.ctx, grownWith(bridged), 'A', elementsByHandle, frame)
    const front = recordingCtx()
    paintBranchPortrait(front.ctx, grownWith(bridged), 'A', elementsByHandle, frame, 'front')
    // same paint, two orders: in front, the wood paints first and
    // the block's fills all land after it
    expect(front.fills.length).toBe(behind.fills.length)
    expect(firstBark(front.fills)).toBe(0)
    expect(firstBark(behind.fills)).toBeGreaterThan(0)
  })

  it('never paints a block the whole tree derived for a neighbouring branch', () => {
    // grown.depthPads carries an A–B block, but the portrait of A
    // holds only A's own bunch — it derives its blocks from its
    // own bunches, so the foreign block never appears
    const foreign = buildDepthPads([pad('A', 20, 60, 30, 24), pad('B', 110, 20, 30, 24)])
    expect(foreign).toHaveLength(1)
    const rec = recordingCtx()
    const out = paintBranchPortrait(
      rec.ctx,
      grownWith([pad('A', 20, 60, 30, 24)], foreign),
      'A',
      elementsByHandle,
      frame,
    )
    expect(out).not.toBeNull()
    const bare = recordingCtx()
    paintBranchPortrait(bare.ctx, grownWith([pad('A', 20, 60, 30, 24)]), 'A', elementsByHandle, frame)
    expect(rec.fills).toEqual(bare.fills)
  })
})
