/**
 * Trunk determination (founder ruling, 2026-12-03): trunk height
 * is data-driven — a TREE's (initiative-level) height follows how
 * many projects nest under it; a BUSH's (project-level) follows
 * how many tasks nest under it. The tree keeps its S-curve, only
 * its height scales. The bush's S becomes a Y almost immediately:
 * a short stem, a NARROW fork (arms diverging ≤15° from TRUE
 * VERTICAL — founder refinement, 2026-12-03, its reference
 * corrected the same day: the split is measured against the
 * perpendicular to the ground, never the trunk's local
 * direction), and branches fanning DIAGONALLY off the fork
 * arms (founder correction, 2026-12-03 15:19 — the diagonal
 * replaces the near-vertical riser construction of the same
 * day's earlier rounds); the bush's width comes from arm
 * length and that fan, not from splayed arms. The count →
 * height calibration is golden-ratio, monotonic and bounded.
 */
import { describe, it, expect } from 'vitest'
import {
  buildCanopyPads,
  buildPads,
  buildTrunk,
  buildTrunkDepthPads,
  dealCoveragePads,
  growTree,
  pointAlongPath,
  trunkHeightScale,
  FORK_HALF_ANGLE_DEG,
  INV_PHI,
  INV_PHI_SQ,
  PHI,
  TREE_FOLIAGE_VERTICAL_MASS,
  TRUNK_PATH,
  type BenchElement,
  type GrownTree,
  type Pad,
  type Pt,
} from './growth'
import fixture from './__fixtures__/growth-fixture.json'

const BASE_Y = 548
const CANONICAL_EXTENT = 424 // TRUNK_CTRL base (548) to tip (124)

const extentOf = (pts: readonly Pt[]): number =>
  BASE_Y - Math.min(...pts.map((p) => p[1]))

const el = (handle: string, side: 1 | -1, tGrow: number): BenchElement => ({
  handle,
  register: 'ink',
  side,
  tGrow,
  elev: 30,
  lenOld: 120,
  sprite: 1,
})

/** Distance from a point to a polyline (segment-wise). */
function distToPath(p: Pt, path: readonly Pt[]): number {
  let best = Infinity
  for (let i = 1; i < path.length; i++) {
    const [ax, ay] = path[i - 1]
    const [bx, by] = path[i]
    const dx = bx - ax
    const dy = by - ay
    const L2 = dx * dx + dy * dy
    const t = L2 === 0 ? 0 : Math.max(0, Math.min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    best = Math.min(best, Math.hypot(p[0] - (ax + dx * t), p[1] - (ay + dy * t)))
  }
  return best
}

describe('trunkHeightScale — the count → height calibration', () => {
  it('a count of zero still yields a viable young form', () => {
    expect(trunkHeightScale(0)).toBeCloseTo(INV_PHI_SQ, 12)
    expect(trunkHeightScale(0)).toBeGreaterThan(0.3)
  })

  it('is monotonic in the nested count', () => {
    const seq = [0, 1, 2, 3, 4, 6, 8, 12].map(trunkHeightScale)
    for (let i = 1; i < seq.length; i++) expect(seq[i]).toBeGreaterThan(seq[i - 1])
  })

  it('is bounded — very large counts cannot run off the composition', () => {
    const cap = PHI - INV_PHI_SQ
    expect(trunkHeightScale(1000)).toBeLessThanOrEqual(cap + 1e-9)
    expect(trunkHeightScale(1000)).toBeGreaterThan(trunkHeightScale(8))
    // extent at the cap still leaves the tip inside the 676 frame
    expect(BASE_Y - CANONICAL_EXTENT * cap).toBeGreaterThan(0)
  })
})

describe('buildTrunk — tree form', () => {
  it('keeps the base fixed and scales only the height with the count', () => {
    for (const n of [0, 2, 6]) {
      const trunk = buildTrunk({ form: 'tree', nestedCount: n })
      expect(trunk.path[0]).toEqual([396, BASE_Y])
      expect(
        Math.abs(extentOf(trunk.path) - CANONICAL_EXTENT * trunkHeightScale(n)),
      ).toBeLessThan(1.5)
      expect(trunk.arm).toBeUndefined()
    }
    const tipY = (n: number) =>
      Math.min(...buildTrunk({ form: 'tree', nestedCount: n }).path.map((p) => p[1]))
    expect(tipY(6)).toBeLessThan(tipY(2))
    expect(tipY(2)).toBeLessThan(tipY(0))
  })

  it('keeps the S-curve character — the sway survives the scaling', () => {
    const path = buildTrunk({ form: 'tree', nestedCount: 3 }).path
    const xs = path.map((p) => p[0])
    expect(Math.max(...xs) - Math.min(...xs)).toBeGreaterThan(30)
  })

  it('no spec is the canonical trunk, exactly', () => {
    expect(buildTrunk().path).toBe(TRUNK_PATH)
    const grown = growTree([el('A', -1, 0.4)])
    expect(grown.trunkPath).toBe(TRUNK_PATH)
    expect(grown.trunkArm).toBeUndefined()
  })
})

describe('buildTrunk — bush form (the Y)', () => {
  const bush = (n: number) => buildTrunk({ form: 'bush', nestedCount: n })

  it('forks almost immediately — the fork sits near the base', () => {
    const trunk = bush(4)
    expect(trunk.fork).toBeDefined()
    const total = Math.max(extentOf(trunk.path), extentOf(trunk.arm!))
    const stem = BASE_Y - trunk.fork![1]
    expect(stem / total).toBeLessThan(0.3)
    expect(stem / total).toBeGreaterThan(0.1)
  })

  it('the fork split is narrow — arms within 15° of TRUE VERTICAL, measured absolutely', () => {
    expect(FORK_HALF_ANGLE_DEG).toBeLessThanOrEqual(15)
    const trunk = bush(4)
    const fork = trunk.fork!
    const arms: Array<readonly Pt[]> = [
      trunk.path.slice(trunk.path.findIndex((p) => p[1] <= fork[1])),
      trunk.arm!,
    ]
    for (const arm of arms) {
      // Chords from the fork at several reaches, each measured
      // against the VERTICAL AXIS (atan2 of horizontal over
      // vertical displacement) — never against the trunk's local
      // direction or tangent: the reference is the perpendicular
      // to the ground, so a leaning stem could not compound the
      // split. In the founder's terms the split is 15° off the
      // ground: the obtuse angle between the arm and the
      // DOWNWARD stem is at least 165°.
      for (const frac of [0.25, 0.5, 0.75, 1]) {
        const { point } = pointAlongPath(arm, frac)
        const dx = Math.abs(point[0] - fork[0])
        const dy = Math.abs(point[1] - fork[1])
        const deg = (Math.atan2(dx, dy) * 180) / Math.PI
        expect(deg).toBeLessThanOrEqual(15)
        expect(deg).toBeGreaterThan(0)
        expect(180 - deg).toBeGreaterThanOrEqual(165)
      }
      // Local tangents along the arm stay within the bound too:
      // a bowed arm could pass every chord test while leaning
      // out mid-reach. The arms are straight, so none does.
      for (let i = 1; i < arm.length; i++) {
        const dx = Math.abs(arm[i][0] - arm[i - 1][0])
        const dy = Math.abs(arm[i][1] - arm[i - 1][1])
        if (dy < 1e-9) continue
        expect((Math.atan2(dx, dy) * 180) / Math.PI).toBeLessThanOrEqual(15)
      }
    }
  })

  it('stands a golden step lower than the tree at the same count', () => {
    for (const n of [1, 4, 8]) {
      const treeExtent = extentOf(buildTrunk({ form: 'tree', nestedCount: n }).path)
      const b = bush(n)
      const bushExtent = Math.max(extentOf(b.path), extentOf(b.arm!))
      // the arms' cosine costs ~1% of the nominal × 1/φ extent
      expect(Math.abs(bushExtent - treeExtent * INV_PHI)).toBeLessThan(treeExtent * 0.02)
      expect(bushExtent).toBeLessThan(treeExtent)
    }
  })

  it('carries a second arm stroke and no apex shoot grows', () => {
    const grown = growTree([el('A', -1, 0.4), el('B', 1, 0.6)], [], [], {
      trunk: { form: 'bush', nestedCount: 2 },
    })
    expect(grown.trunkArm).toBeDefined()
    expect(grown.trunkArm!.length).toBeGreaterThan(2)
    expect(grown.wood.some((w) => w.handle === 'apex')).toBe(false)
    const treeGrown = growTree([el('A', -1, 0.4)], [], [], {
      trunk: { form: 'tree', nestedCount: 2 },
    })
    expect(treeGrown.wood.some((w) => w.handle === 'apex')).toBe(true)
  })
})

describe('growTree — bush branches grow up from the fork arms', () => {
  it('every branch primary starts on its own side’s arm, above the fork', () => {
    const trunk = buildTrunk({ form: 'bush', nestedCount: 3 })
    const fork = trunk.fork!
    const leftArm = trunk.path.slice(trunk.path.findIndex((p) => p[1] <= fork[1]))
    const grown = growTree(
      [el('L', -1, 0.3), el('R', 1, 0.55), el('L2', -1, 0.8)],
      [],
      [],
      { trunk: { form: 'bush', nestedCount: 3 } },
    )
    const startOf = (h: string) => grown.primaries.get(h)![0]
    // left-side branches start on the left arm; right on the right
    expect(distToPath(startOf('L'), leftArm)).toBeLessThan(1e-6)
    expect(distToPath(startOf('L2'), leftArm)).toBeLessThan(1e-6)
    expect(distToPath(startOf('R'), grown.trunkArm!)).toBeLessThan(1e-6)
    // and every start is above the fork — growth is UP the arms,
    // never off the stem
    for (const h of ['L', 'R', 'L2']) {
      expect(startOf(h)[1]).toBeLessThan(fork[1])
    }
  })

  it('is deterministic', () => {
    const a = growTree([el('A', -1, 0.4), el('B', 1, 0.6)], [], [], {
      trunk: { form: 'bush', nestedCount: 5 },
    })
    const b = growTree([el('A', -1, 0.4), el('B', 1, 0.6)], [], [], {
      trunk: { form: 'bush', nestedCount: 5 },
    })
    expect(JSON.stringify(a.trunkPath)).toBe(JSON.stringify(b.trunkPath))
    expect(JSON.stringify(a.trunkArm)).toBe(JSON.stringify(b.trunkArm))
    expect(JSON.stringify(a.wood)).toBe(JSON.stringify(b.wood))
  })
})

describe('growTree — the bush’s branches FAN DIAGONALLY off the fork (founder correction, 2026-12-03)', () => {
  // The founder's path here, in full: the 10:11 addition first
  // asked for branches growing predominantly upwards off the
  // arms; two riser rounds then forced the primaries to ≈10°
  // and finally ≈8° of vertical — a narrow column — and the
  // founder rejected it on his own annotation of that render
  // (15:19): red branch lines drawn over the column, angling
  // OUTWARD AND UP from the low fork at roughly 40–50° from
  // vertical, reaching well past the column on both sides,
  // forking again toward their ends with the end forks turning
  // upward. Confirmed 15:21: the diagonal REPLACES the
  // vertical — "instead of the vertical, not alongside it."
  // The pins below hold the fan: primaries in the diagonal
  // band, the wire primary bowing inside it without drooping,
  // every end fork's tip more vertical than the branch
  // carrying it, and a foliage mass wide rather than
  // columnar. The frozen B1 record, grown as the whole forms
  // grow it: the same six elements, the same count — tree on
  // its S-trunk, bush on its Y with the wide habit.
  const b1 = (
    fixture as unknown as {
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
  ).trees.B1
  const elements: BenchElement[] = b1.elements.map((e) => ({
    handle: e.handle,
    register: e.register,
    side: e.side,
    tGrow: e.t_grow,
    elev: e.elev,
    lenOld: e.len_old,
    sprite: e.sprite,
  }))
  const crosses: Array<readonly [string, string]> = b1.crosses.map(
    (c) => [c[0], c[1]] as const,
  )
  /** A branch's chord angle from TRUE VERTICAL: 0° is straight
   *  up, 90° is horizontal, beyond 90° it droops. */
  const angleFromVertical = (pts: readonly Pt[]): number => {
    const dx = pts[pts.length - 1][0] - pts[0][0]
    const dy = pts[pts.length - 1][1] - pts[0][1]
    return (Math.atan2(Math.abs(dx), -dy) * 180) / Math.PI
  }
  /** A branch's TIP direction: the angle from vertical over
   *  its last two segments — where the branch is heading as
   *  it ends, as against its whole-run chord. */
  const tipAngleFromVertical = (pts: readonly Pt[]): number => {
    const a = pts[Math.max(0, pts.length - 3)]
    const b = pts[pts.length - 1]
    return (Math.atan2(Math.abs(b[0] - a[0]), -(b[1] - a[1])) * 180) / Math.PI
  }
  const mean = (xs: number[]): number => xs.reduce((s, a) => s + a, 0) / xs.length
  const bush = growTree(elements, crosses, [], {
    habit: 'wide',
    trunk: { form: 'bush', nestedCount: elements.length },
  })

  it('every primary chords in the DIAGONAL band — mean at the drawing’s ≈40–50°', () => {
    const g0 = bush.wood
      .filter((w) => w.gen === 0)
      .map((w) => angleFromVertical(w.pts))
    expect(g0.length).toBe(elements.length)
    // measured on this fixture: 43.0 / 59.0 / 46.2 / 44.6 /
    // 43.0 / 51.9 — mean ≈48.0°, against the riser build's
    // ≈7.6° and the tree's ≈60.5° at the same record
    expect(mean(g0)).toBeGreaterThanOrEqual(40)
    expect(mean(g0)).toBeLessThanOrEqual(50)
    for (const a of g0) {
      expect(a).toBeGreaterThanOrEqual(35)
      expect(a).toBeLessThanOrEqual(65)
    }
  })

  it('the wire primary B1-T2 bows inside the fan — it never droops past horizontal', () => {
    const t2 = bush.wood.find((w) => w.gen === 0 && w.handle === 'B1-T2')!
    // at the full canonical bend its middle steps ran to
    // ≈103° — past horizontal, a droop — and its chord to
    // ≈77°; at the bush's ×1/φ² bend it chords ≈59°, the
    // widest primary on the form, its bow peaking at ≈68°
    expect(angleFromVertical(t2.pts)).toBeLessThanOrEqual(65)
    for (let i = 1; i < t2.pts.length; i++) {
      expect(angleFromVertical([t2.pts[i - 1], t2.pts[i]])).toBeLessThan(90)
    }
  })

  it('the end forks turn UPWARD — every generation-1 tip is more vertical than its carrying primary’s chord', () => {
    const carrier = new Map(
      bush.wood
        .filter((w) => w.gen === 0)
        .map((w) => [w.handle, angleFromVertical(w.pts)]),
    )
    const g1 = bush.wood.filter((w) => w.gen === 1)
    expect(g1.length).toBeGreaterThan(0)
    // measured on this fixture: 28 of 28, the tightest margin
    // ≈3.5° — the turn is the bush lift's generation-1 step
    // (0.19 against the grammar's 0.028) bending each fork up
    // through its run
    for (const w of g1) {
      expect(tipAngleFromVertical(w.pts)).toBeLessThan(carrier.get(w.handle)!)
    }
    expect(mean(g1.map((w) => tipAngleFromVertical(w.pts)))).toBeLessThan(
      mean([...carrier.values()]),
    )
  })

  it('the foliage follows the fan OUT — wide, not the outgoing column', () => {
    const pads = [
      ...[...bush.padsByHandle.values()].flat(),
      ...bush.canopyPads,
      ...bush.bridges,
      ...bush.depthPads,
    ]
    let minX = Infinity
    let maxX = -Infinity
    for (const p of pads) {
      minX = Math.min(minX, p.c[0] - p.rx)
      maxX = Math.max(maxX, p.c[0] + p.rx)
    }
    // measured on this fixture: ≈358.7 wide, against the
    // riser column's ≈193.4 at the same record
    expect(maxX - minX).toBeGreaterThan(300)
  })

  it('the fan keys on the bush FORM, not the habit — and never touches a tree grow', () => {
    // the Bench's own project tree grows with the bench habit;
    // its primaries fan the same way — the dealing is identical
    // (the habit's spread differs; the generation-0 chords
    // measure the same ≈48.0° mean here)
    const bushBench = growTree(elements, crosses, [], {
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    const g0Bench = bushBench.wood
      .filter((w) => w.gen === 0)
      .map((w) => angleFromVertical(w.pts))
    expect(mean(g0Bench)).toBeGreaterThanOrEqual(40)
    expect(mean(g0Bench)).toBeLessThanOrEqual(50)
    // a tree at the same record keeps the tree's own branch
    // behaviour — wider and unlifted, no fan dealing
    const tree = growTree(elements, crosses, [], {
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    const g0Tree = tree.wood
      .filter((w) => w.gen === 0)
      .map((w) => angleFromVertical(w.pts))
    expect(mean(g0Tree)).toBeGreaterThan(55)
    expect(mean(g0Tree)).toBeGreaterThan(mean(g0Bench) + 5)
  })
})

describe('dealCoveragePads — the study construction, exactly', () => {
  // One straight wood line, x = 400, from the base (y = 548) to
  // the tip (y = 124); heights are measured above the base.
  const line: Pt[] = [
    [400, 548],
    [400, 124],
  ]
  const baseY = 548
  const mk = (handle: string, x: number, y: number, rx = 30, ry = 24): Pad => ({
    c: [x, y],
    handle,
    rx,
    ry,
    n: 5,
  })

  it('the crown is the fixed point; each pad’s distance below it doubles', () => {
    // heights 400 / 350 / 300 — distances below the crown 0 / 50 / 100
    const pads = [mk('A', 400, 148), mk('B', 430, 198), mk('C', 370, 248)]
    const dealt = dealCoveragePads(pads, [line], baseY)
    // the crown pad stands where it grew
    expect(dealt[0].c[0]).toBeCloseTo(400, 9)
    expect(dealt[0].c[1]).toBeCloseTo(148, 9)
    // B: height 350 → 300, re-anchored on the wood at that
    // height, its +30 offset from the wood preserved
    expect(dealt[1].c[0]).toBeCloseTo(430, 9)
    expect(dealt[1].c[1]).toBeCloseTo(248, 9)
    // C: height 300 → 200, its −30 offset preserved
    expect(dealt[2].c[0]).toBeCloseTo(370, 9)
    expect(dealt[2].c[1]).toBeCloseTo(348, 9)
  })

  it('never deals a pad below the floor height', () => {
    const pads = [mk('A', 400, 148), mk('D', 415, 448)]
    // D's height is 100; doubling its distance below the crown
    // (300) would put it at −200 — under the base entirely.
    // The floor deals it at 24 above the base instead.
    const dealt = dealCoveragePads(pads, [line], baseY)
    expect(baseY - dealt[1].c[1]).toBeCloseTo(24, 9)
    expect(dealt[1].c[0]).toBeCloseTo(415, 9)
  })

  it('the mass factor: every pad’s vertical radius ×1.25, horizontal untouched, inputs unmutated', () => {
    expect(TREE_FOLIAGE_VERTICAL_MASS).toBe(1.25)
    const pads = [mk('A', 400, 148, 30, 24), mk('B', 430, 198, 20, 16)]
    const dealt = dealCoveragePads(pads, [line], baseY)
    for (let i = 0; i < pads.length; i++) {
      expect(dealt[i].ry).toBeCloseTo(pads[i].ry * TREE_FOLIAGE_VERTICAL_MASS, 9)
      expect(dealt[i].rx).toBe(pads[i].rx)
    }
    expect(pads[0].ry).toBe(24)
    expect(pads[0].c).toEqual([400, 148])
  })
})

describe('growTree — the TREE canopy is dealt for coverage, at the mass factor (founder ruling, 2026-12-03)', () => {
  // The founder's path here: "make the tree foliage twice as
  // wide vertically" first built two span stretches — affine
  // about the base, then trunk-line-relative — and both moved
  // the blossom off its branches into empty span. The study
  // sheet (CURRENT / COVERAGE / MASS / FORM) put the readings
  // side by side, and the ruling took the composite: "between
  // coverage and mass, mostly coverage, but half as much as
  // the picture on the mass side" — the factor first stood at
  // ×1.5, and the 15:31 rebalance leaned it further toward
  // coverage (×1.25) with a painter-side density thinning
  // besides. So a bench-habit tree-form grow's foliage is
  // re-dealt along its own wood by dealCoveragePads
  // (coverage) with every pad at the mass factor's vertical
  // radius, and the back layer re-derives from the dealt
  // bunches at the same factor. The before-measure is the
  // as-grown set, reconstructed from the grown tree's own
  // anchors and wood by the same builders growTree dealt
  // from (buildPads / buildCanopyPads).
  const b1 = (
    fixture as unknown as {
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
  ).trees.B1
  const elements: BenchElement[] = b1.elements.map((e) => ({
    handle: e.handle,
    register: e.register,
    side: e.side,
    tGrow: e.t_grow,
    elev: e.elev,
    lenOld: e.len_old,
    sprite: e.sprite,
  }))
  const crosses: Array<readonly [string, string]> = b1.crosses.map(
    (c) => [c[0], c[1]] as const,
  )
  const foliageOf = (grown: GrownTree): Pad[] => [
    ...[...grown.padsByHandle.values()].flat(),
    ...grown.canopyPads,
    ...grown.bridges,
  ]
  const asGrown = (grown: GrownTree): Pad[] => {
    const built = buildPads(elements, grown.anchors, crosses)
    return [
      ...[...built.padsByHandle.values()].flat(),
      ...buildCanopyPads(grown.wood),
      ...built.bridges,
    ]
  }
  const grow = (): GrownTree =>
    growTree(elements, crosses, [], {
      trunk: { form: 'tree', nestedCount: elements.length },
    })

  it('the dealt set is exactly the composite construction over the as-grown pads', () => {
    const grown = grow()
    const lines = [...grown.wood.map((w) => w.pts), grown.trunkPath]
    const expected = dealCoveragePads(asGrown(grown), lines, grown.trunkPath[0][1])
    expect(foliageOf(grown)).toHaveLength(expected.length)
    expect(JSON.stringify(foliageOf(grown))).toBe(JSON.stringify(expected))
  })

  it('the read: blossom dealt down the whole trunk, still on its wood', () => {
    const grown = grow()
    const before = asGrown(grown)
    const after = foliageOf(grown)
    const baseY = grown.trunkPath[0][1]
    const heights = (pads: Pad[]) => pads.map((p) => baseY - p.c[1])
    const span = (pads: Pad[]) => Math.max(...heights(pads)) - Math.min(...heights(pads))
    // the crown height is the dealing's fixed point
    expect(Math.max(...heights(after))).toBeCloseTo(Math.max(...heights(before)), 9)
    // measured on this fixture: centre-height span 474.1 →
    // 553.9 (×1.168) — the dealing reaches twice as far down
    // from the crown; the span grows by less than the factor
    // because the lowest pads meet the floor and the crown
    // end does not move
    const ratio = span(after) / span(before)
    expect(ratio).toBeGreaterThanOrEqual(1.14)
    expect(ratio).toBeLessThanOrEqual(1.2)
    // and nothing detached: measured mean centre-to-wood
    // distance 3.90 as grown → 3.13 dealt
    const lines = [...grown.wood.map((w) => w.pts), grown.trunkPath]
    const meanDist = (pads: Pad[]) =>
      pads.reduce(
        (s, p) => s + Math.min(...lines.map((L) => distToPath(p.c, L))),
        0,
      ) / pads.length
    expect(meanDist(before)).toBeGreaterThan(3.5)
    expect(meanDist(after)).toBeLessThan(meanDist(before))
    expect(meanDist(after)).toBeLessThan(3.5)
  })

  it('the back layer re-derives from the dealt bunches, at the mass factor', () => {
    const grown = grow()
    expect(grown.coverageDealt).toBe(true)
    // the composite deals three blocks on this fixture (two
    // at the factor's first strength, ×1.5: the thicker
    // bunches merged one more layer pair past bridging; at
    // ×1.25 the pair stands apart again and bridges)
    expect(grown.depthPads.length).toBe(3)
    const bunches = [...[...grown.padsByHandle.values()].flat(), ...grown.bridges]
    const raw = buildTrunkDepthPads(bunches, [grown.trunkPath])
    expect(grown.depthPads.map((p) => p.c)).toEqual(raw.map((p) => p.c))
    for (let i = 0; i < raw.length; i++) {
      expect(grown.depthPads[i].ry).toBeCloseTo(
        raw[i].ry * TREE_FOLIAGE_VERTICAL_MASS,
        9,
      )
    }
    expect(grown.depthPadsVertical).toEqual(grown.depthPads)
  })

  it('the bush takes no dealing — as-grown pads, the derivation’s own block size', () => {
    const bush = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    expect(bush.coverageDealt).toBe(false)
    const built = buildPads(elements, bush.anchors, crosses)
    expect(JSON.stringify([...bush.padsByHandle.values()])).toBe(
      JSON.stringify([...built.padsByHandle.values()]),
    )
    expect(JSON.stringify(bush.canopyPads)).toBe(
      JSON.stringify(buildCanopyPads(bush.wood)),
    )
    expect(JSON.stringify(bush.bridges)).toBe(JSON.stringify(built.bridges))
    const bunches = [...[...bush.padsByHandle.values()].flat(), ...bush.bridges]
    const lines = buildTrunk({ form: 'bush', nestedCount: elements.length }).lines
    expect(JSON.stringify(bush.depthPads)).toBe(
      JSON.stringify(buildTrunkDepthPads(bunches, lines)),
    )
  })

  it('a wide-habit tree grow takes no dealing — the portrait keeps the grown span', () => {
    const wide = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    expect(wide.coverageDealt).toBe(false)
    const built = buildPads(elements, wide.anchors, crosses)
    expect(JSON.stringify([...wide.padsByHandle.values()])).toBe(
      JSON.stringify([...built.padsByHandle.values()]),
    )
    expect(JSON.stringify(wide.canopyPads)).toBe(
      JSON.stringify(buildCanopyPads(wide.wood)),
    )
    const bunches = [...[...wide.padsByHandle.values()].flat(), ...wide.bridges]
    expect(JSON.stringify(wide.depthPads)).toBe(
      JSON.stringify(buildTrunkDepthPads(bunches, [wide.trunkPath])),
    )
  })

  it('a spec-less grow takes no dealing — the canonical trunk keeps the grown span', () => {
    const plain = growTree(elements, crosses)
    expect(plain.coverageDealt).toBe(false)
    const built = buildPads(elements, plain.anchors, crosses)
    expect(JSON.stringify([...plain.padsByHandle.values()])).toBe(
      JSON.stringify([...built.padsByHandle.values()]),
    )
    expect(JSON.stringify(plain.canopyPads)).toBe(
      JSON.stringify(buildCanopyPads(plain.wood)),
    )
    const bunches = [...[...plain.padsByHandle.values()].flat(), ...plain.bridges]
    expect(JSON.stringify(plain.depthPads)).toBe(
      JSON.stringify(buildTrunkDepthPads(bunches, [plain.trunkPath])),
    )
  })
})
