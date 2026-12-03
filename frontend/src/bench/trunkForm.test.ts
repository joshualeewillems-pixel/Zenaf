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
 * direction), and branches growing UP from the fork arms; the
 * bush's width comes from arm length and those branches, not
 * from splayed arms. The count → height calibration is
 * golden-ratio, monotonic and bounded.
 */
import { describe, it, expect } from 'vitest'
import {
  buildTrunk,
  extendLinePastTip,
  growTree,
  pointAlongPath,
  trunkHeightScale,
  FORK_HALF_ANGLE_DEG,
  INV_PHI,
  INV_PHI_SQ,
  PHI,
  TREE_CANOPY_VERTICAL_STRETCH,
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

describe('growTree — the bush’s branches grow predominantly UPWARDS (founder addition, 2026-12-03)', () => {
  // The frozen B1 record, grown as the whole forms grow it: the
  // same six elements, the same count — tree on its S-trunk,
  // bush on its Y with the wide habit.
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
  const meanAngle = (
    grown: ReturnType<typeof growTree>,
    gen: 0 | 1,
  ): number => {
    const angs = grown.wood.filter((w) => w.gen === gen).map((w) => angleFromVertical(w.pts))
    return angs.reduce((s, a) => s + a, 0) / angs.length
  }

  it('bush branch directions are predominantly upward — far tighter to vertical than the tree’s at the same record', () => {
    const tree = growTree(elements, crosses, [], {
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    const bush = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    // generation 0 — the branches off the arms themselves
    expect(meanAngle(bush, 0)).toBeLessThan(45)
    expect(meanAngle(bush, 0)).toBeLessThan(meanAngle(tree, 0) - 15)
    // generation 1 — the secondary branching up the arms
    expect(meanAngle(bush, 1)).toBeLessThan(45)
    expect(meanAngle(bush, 1)).toBeLessThan(meanAngle(tree, 1) - 15)
  })

  it('the bias keys on the bush FORM, not the habit — and never touches a tree grow', () => {
    // the Bench's own project tree grows with the bench habit;
    // its branches climb the same way
    const bushBench = growTree(elements, crosses, [], {
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    expect(meanAngle(bushBench, 0)).toBeLessThan(45)
    // a tree grown with the wide habit keeps the tree's own
    // branch behaviour — the wide spread and weak lift of the
    // portrait grammar, no bush bias
    const treeWide = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    const treeBench = growTree(elements, crosses, [], {
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    expect(meanAngle(treeWide, 0)).toBeGreaterThan(meanAngle(treeBench, 0))
  })
})

describe('growTree — bush primaries are STEEP RISERS, laterals branch from them (founder correction, 2026-12-03)', () => {
  // The founder's annotation of the same-data sheet: vertical
  // strokes rising from the bush's fork through its foliage,
  // and an X over the low splayed primary on its right. Under
  // the lift-only build (the describe above) the primaries
  // still chorded ≈40° on average and the wire primary B1-T2
  // ≈63° — branches lying out sideways from the arms, with the
  // spread arriving at generation 0 instead of from the risen
  // branches. The riser build: a primary's dealt deviation from
  // vertical is taken at the golden ratio and the wire bend at
  // the golden step, so generation 0 climbs; the fork spread
  // stays the habit's own, dealt to the children up the risers.
  // SECOND ROUND (founder, 2026-12-03 14:20, repeating the
  // directive): the initial branches should be ALMOST VERTICAL
  // — the first riser build's ≈18° mean still read as lean in
  // the render. The deviation is now taken at ×1/φ², the
  // generation-0 lift strengthened to 0.5 and the wire bend
  // taken at ×1/φ⁴: every B1 primary chords within ≈9° of
  // TRUE VERTICAL (mean ≈7.6°) — comparable to the fork arms
  // themselves (15/φ ≈ 9.3°) — and the pins below hold the
  // whole generation to ≈10°, mean AND max.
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
  const angleFromVertical = (pts: readonly Pt[]): number => {
    const dx = pts[pts.length - 1][0] - pts[0][0]
    const dy = pts[pts.length - 1][1] - pts[0][1]
    return (Math.atan2(Math.abs(dx), -dy) * 180) / Math.PI
  }
  const angles = (grown: ReturnType<typeof growTree>, gen: 0 | 1): number[] =>
    grown.wood.filter((w) => w.gen === gen).map((w) => angleFromVertical(w.pts))
  const mean = (xs: number[]): number => xs.reduce((s, a) => s + a, 0) / xs.length
  const bush = growTree(elements, crosses, [], {
    habit: 'wide',
    trunk: { form: 'bush', nestedCount: elements.length },
  })

  it('every primary chords ALMOST VERTICAL — within ≈10° of true vertical, mean and max', () => {
    const g0 = angles(bush, 0)
    expect(g0.length).toBe(elements.length)
    // measured on this fixture: mean ≈7.6°, max ≈8.9° — the
    // pins hold the founder's ≈10° bound, not the measurements
    expect(mean(g0)).toBeLessThanOrEqual(10)
    for (const a of g0) expect(a).toBeLessThanOrEqual(10)
  })

  it('the wire primary B1-T2 — the branch the founder crossed out — climbs with the rest', () => {
    const t2 = bush.wood.find((w) => w.gen === 0 && w.handle === 'B1-T2')!
    // ≈63° under the lift-only build, ≈24° at the first riser
    // build; the bend at two golden steps (×1/φ⁴) keeps the
    // wire's character without undoing the riser — it now
    // chords ≈8.9°, in line with the other primaries
    expect(angleFromVertical(t2.pts)).toBeLessThanOrEqual(10)
  })

  it('lateral spread appears in generation 1 and beyond, not in generation 0', () => {
    const g0 = angles(bush, 0)
    const g1 = angles(bush, 1)
    // the children fork wider than the primaries climb: the
    // left-and-right branching lives up the risers
    expect(mean(g1)).toBeGreaterThan(mean(g0))
    // but the laterals still belong to a bush — they branch
    // from risen wood, they do not lie out horizontally
    expect(mean(g1)).toBeLessThanOrEqual(35)
  })
})

describe('growTree — the TREE canopy occupies twice the vertical span (founder directive, 2026-12-03)', () => {
  // "Make the tree foliage twice as wide vertically." The
  // foliage AS A WHOLE — anchor pads, canopy pads and bridges,
  // the coverage set foliageCoverage sums — occupies twice
  // the vertical span, and the wood does not move. The map is
  // TRUNK-LINE-RELATIVE (rebuild 3b): each pad's station along
  // the trunk's line doubles (along the line continued past
  // its tip) and its lateral offset from the line is
  // preserved, so the foliage rides up the trunk into a
  // column that hugs it. The first build's affine map about
  // the base sheared pads off their sideways branches — a
  // detached column over a bare tree. The before-measure is
  // the same record grown with the stretch factor at 1 (the
  // span as grown). The back layer re-derives against the
  // taller canopy; its placement rule is pinned in
  // foliageDepth.test.ts.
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
  const bboxOf = (pads: Pad[]): { w: number; h: number } => {
    let minX = Infinity
    let maxX = -Infinity
    let minY = Infinity
    let maxY = -Infinity
    for (const p of pads) {
      minX = Math.min(minX, p.c[0] - p.rx)
      maxX = Math.max(maxX, p.c[0] + p.rx)
      minY = Math.min(minY, p.c[1] - p.ry)
      maxY = Math.max(maxY, p.c[1] + p.ry)
    }
    return { w: maxX - minX, h: maxY - minY }
  }
  const ser = (g: GrownTree): string =>
    JSON.stringify({
      pads: [...g.padsByHandle.values()],
      canopy: g.canopyPads,
      bridges: g.bridges,
      depth: g.depthPads,
    })
  const grow = (canopyStretch?: number): GrownTree =>
    growTree(elements, crosses, [], {
      trunk: { form: 'tree', nestedCount: elements.length },
      ...(canopyStretch === undefined ? {} : { canopyStretch }),
    })

  it('the B1 tree’s foliage bounding height ≈ doubles — the trunk-relative measure, honestly banded', () => {
    expect(TREE_CANOPY_VERTICAL_STRETCH).toBe(2)
    const before = bboxOf(foliageOf(grow(1)))
    const after = bboxOf(foliageOf(grow()))
    // measured on this fixture: 522.00 → 1003.18, ratio
    // 1.9218. The trunk-relative map doubles each pad's
    // STATION — arc length along a curving line — and
    // preserves its lateral offset unscaled, so the bounding
    // HEIGHT lands a shade under the exact factor: the
    // S-curve spends some of its arc on sway, and the
    // offsets' own vertical shares do not double. The band
    // states ≈2× honestly around that measure; the affine
    // build's exact 2.00 (522.00 → 1044.01) was the number
    // that came with the sheared-off foliage.
    const ratio = after.h / before.h
    expect(ratio).toBeGreaterThanOrEqual(1.9)
    expect(ratio).toBeLessThanOrEqual(2.05)
    // The width is NOT the grown width any more: the column
    // rides the S-curve's sway and its end tangent, so the
    // bounding width grows modestly — measured on this
    // fixture: 334.28 → 383.17, ratio 1.1463.
    const wRatio = after.w / before.w
    expect(wRatio).toBeGreaterThanOrEqual(1.1)
    expect(wRatio).toBeLessThanOrEqual(1.2)
  })

  it('every stretched pad stays as close to the trunk’s line as it grew — the foliage is carried, never sheared off', () => {
    const plain = grow(1)
    const stretched = grow()
    const line = plain.trunkPath
    let len = 0
    for (let i = 1; i < line.length; i++) {
      len += Math.hypot(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1])
    }
    const ext = extendLinePastTip(line, (TREE_CANOPY_VERTICAL_STRETCH - 1) * len)
    const distTo = (pts: readonly Pt[], p: Pt): number => {
      let best = Infinity
      for (let i = 1; i < pts.length; i++) {
        const [ax, ay] = pts[i - 1]
        const dx = pts[i][0] - ax
        const dy = pts[i][1] - ay
        const l2 = dx * dx + dy * dy
        const a =
          l2 > 0 ? Math.max(0, Math.min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / l2)) : 0
        best = Math.min(best, Math.hypot(p[0] - (ax + dx * a), p[1] - (ay + dy * a)))
      }
      return best
    }
    const beforePads = foliageOf(plain)
    const afterPads = foliageOf(stretched)
    expect(afterPads.length).toBe(beforePads.length)
    beforePads.forEach((p, i) => {
      // The stretched centre stands on the continued line plus
      // the pad's own grown offset, so its distance to that
      // line can never exceed the distance it grew with.
      expect(distTo(ext, afterPads[i].c)).toBeLessThanOrEqual(distTo(line, p.c) + 1e-6)
    })
  })

  it('the back layer still deals blocks against the taller canopy', () => {
    expect(grow().depthPads.length).toBeGreaterThan(0)
    expect(grow().depthPadsVertical).toEqual(grow().depthPads)
  })

  it('the bush takes no stretch, even when the factor is passed', () => {
    const plain = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    const passed = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'bush', nestedCount: elements.length },
      canopyStretch: 2,
    })
    expect(ser(passed)).toBe(ser(plain))
  })

  it('a wide-habit tree grow takes no stretch — the portrait keeps the grown span', () => {
    const plain = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    const passed = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'tree', nestedCount: elements.length },
      canopyStretch: 2,
    })
    expect(ser(passed)).toBe(ser(plain))
  })

  it('a spec-less grow takes no stretch — the canonical trunk keeps the grown span', () => {
    const plain = growTree(elements, crosses)
    const passed = growTree(elements, crosses, [], { canopyStretch: 2 })
    expect(ser(passed)).toBe(ser(plain))
  })
})
