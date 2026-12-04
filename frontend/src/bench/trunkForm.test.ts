/**
 * Trunk determination (founder ruling, 2026-12-03): trunk height
 * is data-driven — a TREE's (initiative-level) height follows how
 * many projects nest under it; a BUSH's (project-level) follows
 * how many tasks nest under it. The tree keeps its S-curve, only
 * its height scales. The bush's S becomes a Y almost immediately:
 * a short stock, then LEFT and RIGHT MAINS spanning almost
 * vertically — 150° between their lines in the founder's
 * underside-obtuse angle measure (15° off TRUE VERTICAL
 * each; founder synthesis, 2026-12-03 15:50–15:56,
 * the final reading of his annotated branch drawing: the mains
 * ARE the bush's main stock, and the drawing's diagonal branches
 * are LATERALS forking off them, forking again toward their ends
 * with the end forks turning upward). The count → height
 * calibration is golden-ratio, monotonic and bounded.
 */
import { describe, it, expect } from 'vitest'
import {
  branchLinesByHandle,
  buildBridges,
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
  PARAMS,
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

  it('the mains span almost vertically — 15° off TRUE VERTICAL each, measured absolutely', () => {
    expect(FORK_HALF_ANGLE_DEG).toBe(15)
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
      // split. In the founder's angle convention (his sketch,
      // 2026-12-03 19:14: angles at a joint are measured on
      // the UNDERSIDE, against the straight 180° line, between
      // the branch LINES — the obtuse angle, 180° less the
      // acute deviation) the angle between a main's line and
      // the stem's line is 165°, and between the two mains'
      // lines 150° (the structure pins in the bush-structure
      // describe below measure both on the B1 form). The 1e-6
      // slack is float dust on the resampled straight lines,
      // nothing more.
      for (const frac of [0.25, 0.5, 0.75, 1]) {
        const { point } = pointAlongPath(arm, frac)
        const dx = Math.abs(point[0] - fork[0])
        const dy = Math.abs(point[1] - fork[1])
        const deg = (Math.atan2(dx, dy) * 180) / Math.PI
        expect(deg).toBeLessThanOrEqual(15 + 1e-6)
        expect(deg).toBeGreaterThan(14)
        expect(180 - deg).toBeGreaterThanOrEqual(165 - 1e-6)
      }
      // Local tangents along the main stay at the angle too:
      // a bowed main could pass every chord test while leaning
      // out mid-reach. The mains are straight, so none does.
      for (let i = 1; i < arm.length; i++) {
        const dx = Math.abs(arm[i][0] - arm[i - 1][0])
        const dy = Math.abs(arm[i][1] - arm[i - 1][1])
        if (dy < 1e-9) continue
        expect((Math.atan2(dx, dy) * 180) / Math.PI).toBeLessThanOrEqual(15 + 1e-6)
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

describe('growTree — bush laterals grow off the two mains', () => {
  it('every lateral starts on its own side’s main, above the fork', () => {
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
    // left-side laterals start on the left main; right on the right
    expect(distToPath(startOf('L'), leftArm)).toBeLessThan(1e-6)
    expect(distToPath(startOf('L2'), leftArm)).toBeLessThan(1e-6)
    expect(distToPath(startOf('R'), grown.trunkArm!)).toBeLessThan(1e-6)
    // and every start is above the fork — growth is off the
    // MAINS, never off the stock below the fork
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

describe('growTree — the bush’s structure: two mains, diagonal laterals (founder synthesis, 2026-12-03)', () => {
  // The founder's path here, in full: the 10:11 addition first
  // asked for branches growing predominantly upwards off the
  // arms; two riser rounds then forced the primaries to ≈10°
  // and finally ≈8° of vertical — a narrow column — and the
  // founder rejected it on his own annotation of that render
  // (15:19): red branch lines drawn over the column. The
  // 15:19–15:21 correction dealt the drawing's DIAGONALS as
  // the primaries (f250e6b, the fan build) — and that still
  // missed the point, because the drawing's structure is TWO
  // things, not one: near-vertical lines rising from the fork
  // through the middle, AND diagonals forking off them. The
  // synthesis (15:50–15:56, with the placement rule of 15:50
  // and the angle named at 15:56): "the main stock of the
  // tree should be essentially the main left and right
  // branches that should span almost vertically"; "there
  // should be a ~150 degree angle between the left and right
  // branches." So: the stock forks almost immediately into
  // LEFT and RIGHT MAINS — 150° between their lines in the
  // founder's underside-obtuse measure (15° off true
  // vertical each, a 30° acute opening at the crown) — and
  // the mains ARE the bush's main stock, long (reach ≈3.24×
  // the stock below the fork on this fixture; the drawing's
  // ≈2.3×, the ruled floor 2×). The diagonals are LATERALS
  // forking off the mains, forking again toward their ends,
  // the end forks turning upward; the foliage clusters at
  // the outermost points (the tip-cluster pins in the last
  // describe).
  //
  // The evening rebuild (2026-12-03, after the founder's
  // "there is definitely not 150° between the branches"
  // and his angle-convention sketch of 19:14): the
  // diagnosis found the painted bush had TWO unrelated
  // skeletons — the mains' reference lines, painted as two
  // thick strokes but carrying almost nothing, and the
  // dealt branches, which carried all the foliage under an
  // independent angle system (the record's elevations read
  // as absolute angles above horizontal, clamped to
  // [12°, 44°]) and never consulted the fork. The dealing
  // is now ONE skeleton: every lateral's start and rest
  // directions are dealt as offsets from the main that
  // carries it (growTree), so the fork geometry is the
  // only angle the bush's wood answers to. The pins below
  // hold the structure ON THE PAINTED WOOD — the grown
  // form's own polylines, the geometry paintScene paints:
  // the mains' span and their 150° (his measure), each
  // lateral's start direction derived from its carrying
  // main (the regression pin against the old independent
  // system), the laterals' chords in the drawing's family,
  // the wire lateral bowing inside it without drooping,
  // every end fork's tip more vertical than the lateral
  // carrying it, and a foliage mass wide rather than
  // columnar. Angles are stated in the founder's
  // convention FIRST — the obtuse angle between LINES,
  // measured on the underside — with the acute deviation
  // in parentheses. The frozen B1 record, grown as the
  // whole forms grow it: the same six elements, the same
  // count — tree on its S-trunk, bush on its Y with the
  // wide habit.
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

  it('the MAINS are the stock: 150° between their lines (15° off vertical each), long', () => {
    const trunk = buildTrunk({ form: 'bush', nestedCount: elements.length })
    const fork = trunk.fork!
    const stock = BASE_Y - fork[1]
    const chords: number[] = []
    for (const line of trunk.lines) {
      // the main: this line's run from the fork to its tip
      let fi = 0
      let bd = Infinity
      line.forEach((p, j) => {
        const d = Math.hypot(p[0] - fork[0], p[1] - fork[1])
        if (d < bd) {
          bd = d
          fi = j
        }
      })
      const main = line.slice(fi)
      const tip = main[main.length - 1]
      const chord =
        (Math.atan2(Math.abs(tip[0] - fork[0]), Math.abs(tip[1] - fork[1])) * 180) /
        Math.PI
      chords.push(chord)
      // each main spans almost vertically — measured exactly
      // 15.0° on this fixture, inside the ruled ≤ ~20°
      expect(chord).toBeLessThanOrEqual(20)
      expect(chord).toBeCloseTo(15, 1)
      // and it is LONG: its reach from the fork is ≈3.24×
      // the stock's length below the fork (the drawing's
      // ≈2.3×; the ruled floor is 2×)
      let reach = 0
      for (let i = 1; i < main.length; i++) {
        reach += Math.hypot(main[i][0] - main[i - 1][0], main[i][1] - main[i - 1][1])
      }
      expect(reach / stock).toBeGreaterThanOrEqual(2)
      expect(reach / stock).toBeCloseTo(3.24, 1)
    }
    // the angle between the two mains' LINES in the
    // founder's convention — measured on the underside,
    // against the straight 180° line: the obtuse angle,
    // 180° less the two acute deviations. This is his
    // ~150°: a property of the two lines themselves, the
    // same measure his sketch draws — NOT an interior
    // opening (the acute opening at the crown is the
    // other 30°, and no pin here reports it as the angle
    // between the branches).
    const betweenLines = 180 - (chords[0] + chords[1])
    expect(betweenLines).toBeGreaterThanOrEqual(140)
    expect(betweenLines).toBeLessThanOrEqual(160)
    expect(betweenLines).toBeCloseTo(150, 1)
    // the grown form carries the same mains: stem + left
    // main as the trunk path, the right main as its arm
    expect(bush.trunkPath[bush.trunkPath.length - 1]).toEqual(
      trunk.lines[0][trunk.lines[0].length - 1],
    )
    expect(bush.trunkArm![bush.trunkArm!.length - 1]).toEqual(
      trunk.lines[1][trunk.lines[1].length - 1],
    )
  })

  it('every LATERAL is dealt FROM its carrying main — its start line opens off the main’s line by the record’s offset', () => {
    // The regression pin against the two-skeletons dealing
    // the diagnosis found: before the fork-keyed rebuild, a
    // lateral's direction came from the record's elevation
    // read as an ABSOLUTE angle (its first step stood
    // 90° − elev off vertical — 56–65° on this fixture),
    // and nothing in the branch system consulted the fork.
    // Now the dealt start direction must equal the carrying
    // main's own direction — measured here on the GROWN
    // form's painted trunk strokes (stem + left main as
    // trunkPath, the right main as trunkArm) — plus the
    // record's offset (its clamped elevation, less the
    // cross-pairing's 5° rise where a cross applies). The
    // 3° tolerance covers the first step's lift toward the
    // rest direction and the grammar's ±1.3° root jitter;
    // a return to absolute dealing would miss by ≈17–25°
    // on every branch of this fixture.
    const trunk = buildTrunk({ form: 'bush', nestedCount: elements.length })
    const fork = trunk.fork!
    const mainDev = (side: 1 | -1): number => {
      const arm =
        side < 0
          ? bush.trunkPath[bush.trunkPath.length - 1]
          : bush.trunkArm![bush.trunkArm!.length - 1]
      return (
        (Math.atan2(Math.abs(arm[0] - fork[0]), Math.abs(arm[1] - fork[1])) * 180) /
        Math.PI
      )
    }
    const crossed = new Set(crosses.flat())
    const g0 = bush.wood.filter((w) => w.gen === 0)
    expect(g0.length).toBe(elements.length)
    for (const w of g0) {
      const elx = elements.find((e) => e.handle === w.handle)!
      const firstStep = angleFromVertical([w.pts[0], w.pts[1]])
      const offset = firstStep - mainDev(elx.side)
      const dealt = Math.max(12.0, Math.min(44.0, elx.elev)) - (crossed.has(elx.handle) ? 5 : 0)
      expect(Math.abs(offset - dealt), w.handle).toBeLessThanOrEqual(3)
      // in the founder's measure the lateral leaves its
      // main at 180° − offset between their lines — on
      // this fixture ≈147–162° (acute offsets ≈18–33°)
      expect(180 - offset, w.handle).toBeGreaterThanOrEqual(140)
      expect(180 - offset, w.handle).toBeLessThanOrEqual(170)
    }
  })

  it('every LATERAL chords in the drawing’s diagonal family — 180° − chord against the vertical line at a mean of ≈139°', () => {
    const g0 = bush.wood
      .filter((w) => w.gen === 0)
      .map((w) => angleFromVertical(w.pts))
    expect(g0.length).toBe(elements.length)
    // measured on this fixture, as acute deviations from
    // vertical: 37.5 / 46.2 / 33.4 / 46.6 / 45.0 / 39.1 —
    // mean ≈41.3°, the drawing's diagonal family, eased in
    // from start lines at the mains' 15° + the record's
    // offsets (39.8–48.6°). In the founder's measure —
    // the obtuse angle between each chord's line and the
    // vertical line — that is 133.4–146.6°, mean ≈138.7°.
    // (Against the riser build's ≈7.6° primaries — 172° in
    // his measure — and the tree's ≈60.5° branches at the
    // same record — ≈119.5°.)
    const obtuse = g0.map((a) => 180 - a)
    expect(mean(obtuse)).toBeGreaterThanOrEqual(134)
    expect(mean(obtuse)).toBeLessThanOrEqual(144)
    for (const a of obtuse) {
      expect(a).toBeGreaterThanOrEqual(128)
      expect(a).toBeLessThanOrEqual(150)
    }
  })

  it('the wire lateral B1-T2 bows inside the fan — it never droops past horizontal', () => {
    const t2 = bush.wood.find((w) => w.gen === 0 && w.handle === 'B1-T2')!
    // the bend now bows the lateral away from its own rest
    // direction (the fork-derived target), at the bush's
    // ×1/φ² rate: it chords ≈46.2° off vertical — 133.8°
    // against the vertical line in the founder's measure —
    // its bow peaking at ≈56° mid-run and its tip easing
    // back to ≈48°, never a step past horizontal. (At the
    // full canonical bend, in the old absolute dealing, its
    // middle steps ran to ≈103° — a droop.)
    expect(angleFromVertical(t2.pts)).toBeLessThanOrEqual(65)
    for (let i = 1; i < t2.pts.length; i++) {
      expect(angleFromVertical([t2.pts[i - 1], t2.pts[i]])).toBeLessThan(90)
    }
  })

  it('the end forks turn UPWARD — every generation-1 tip is more vertical than its carrying lateral’s chord', () => {
    const carrier = new Map(
      bush.wood
        .filter((w) => w.gen === 0)
        .map((w) => [w.handle, angleFromVertical(w.pts)]),
    )
    const g1 = bush.wood.filter((w) => w.gen === 1)
    expect(g1.length).toBeGreaterThan(0)
    // measured on this fixture: 28 of 28, the tightest margin
    // ≈6.6° in the wide habit (≈11.8° in the bench habit) —
    // the turn is the bush lift's generation-1 rate (0.26
    // against the grammar's 0.028) bending each fork up
    // toward vertical through its run; tip directions mean
    // ≈15.0° off vertical (≈165° against the vertical line
    // in the founder's measure) against the carriers' ≈41.3°
    for (const w of g1) {
      expect(tipAngleFromVertical(w.pts)).toBeLessThan(carrier.get(w.handle)!)
    }
    expect(mean(g1.map((w) => tipAngleFromVertical(w.pts)))).toBeLessThan(
      mean([...carrier.values()]),
    )
  })

  it('the foliage follows the laterals OUT — wide, not the outgoing column', () => {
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
    // measured on this fixture: ≈392.3 wide — the fan build
    // measured ≈358.7 with its along-branch canopy, and the
    // tip clusters carry the mass to the branch ends; the
    // riser column measured ≈193.4 at the same record
    expect(maxX - minX).toBeGreaterThan(350)
  })

  it('the lateral dealing keys on the bush FORM, not the habit — and never touches a tree grow', () => {
    // the Bench's own project tree grows with the bench habit;
    // its laterals fork the same way — the dealing is identical
    // (the habit's spread differs, but a generation-0 run never
    // draws on the spread, so the chords measure the same
    // ≈41.3° mean — ≈138.7° in the founder's measure — here)
    const bushBench = growTree(elements, crosses, [], {
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    const g0Bench = bushBench.wood
      .filter((w) => w.gen === 0)
      .map((w) => angleFromVertical(w.pts))
    expect(mean(g0Bench)).toBeGreaterThanOrEqual(38)
    expect(mean(g0Bench)).toBeLessThanOrEqual(46)
    // a tree at the same record keeps the tree's own branch
    // behaviour — wider and unlifted, no lateral dealing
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

describe('dealCoveragePads — the coverage remap, along the pad’s own branch only', () => {
  // One straight wood line, x = 400, from the base (y = 548) to
  // the tip (y = 124); heights are measured above the base.
  // Each pad is attributed to the line under its own handle.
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
  const onLine = (pads: Pad[]): Map<string, Pt[][]> =>
    new Map(pads.map((p) => [p.handle, [line]]))

  it('the crown is the fixed point; each pad’s distance below it doubles', () => {
    // heights 400 / 350 / 300 — distances below the crown 0 / 50 / 100
    const pads = [mk('A', 400, 148), mk('B', 430, 198), mk('C', 370, 248)]
    const dealt = dealCoveragePads(pads, onLine(pads), baseY)
    // the crown pad stands where it grew
    expect(dealt[0].c[0]).toBeCloseTo(400, 9)
    expect(dealt[0].c[1]).toBeCloseTo(148, 9)
    // B: height 350 → 300, re-anchored on its branch at that
    // height, its +30 offset from the branch preserved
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
    const dealt = dealCoveragePads(pads, onLine(pads), baseY)
    expect(baseY - dealt[1].c[1]).toBeCloseTo(24, 9)
    expect(dealt[1].c[0]).toBeCloseTo(415, 9)
  })

  it('the mass factor: every pad’s vertical radius ×1.25, horizontal untouched, inputs unmutated', () => {
    expect(TREE_FOLIAGE_VERTICAL_MASS).toBe(1.25)
    const pads = [mk('A', 400, 148, 30, 24), mk('B', 430, 198, 20, 16)]
    const dealt = dealCoveragePads(pads, onLine(pads), baseY)
    for (let i = 0; i < pads.length; i++) {
      expect(dealt[i].ry).toBeCloseTo(pads[i].ry * TREE_FOLIAGE_VERTICAL_MASS, 9)
      expect(dealt[i].rx).toBe(pads[i].rx)
    }
    expect(pads[0].ry).toBe(24)
    expect(pads[0].c).toEqual([400, 148])
  })

  it('a pad remapped below its branch’s reach stays on its branch — never on the trunk (founder correction, 2026-12-03 15:49)', () => {
    // The pad's own branch is SHORT and HIGH: x = 400, heights
    // 100..200 — it leaves the trunk at height 100. A second
    // line at x = 430 runs the trunk's whole height; it is NOT
    // in the pad's attribution, so the dealing must never
    // consult it. (The network-wide dealing this replaces
    // landed the pad on that line at height 24 — blossom over
    // the pot, tied to no branch.)
    const branch: Pt[] = [
      [400, 448],
      [400, 348],
    ]
    const trunkLine: Pt[] = [
      [430, 548],
      [430, 124],
    ]
    const crownLine: Pt[] = [
      [500, 548],
      [500, 148],
    ]
    const pads = [mk('CROWN', 500, 148), mk('A', 400, 398)]
    const lines = new Map<string, Pt[][]>([
      ['CROWN', [crownLine]],
      ['A', [branch]],
    ])
    const dealt = dealCoveragePads(pads, lines, baseY)
    // A's remapped height is the floor (24), far below its
    // branch's foot (100): it comes to rest AT the foot, on
    // its own branch — height 100, x still 400, distance 0
    // to its branch and 30 to the trunk line it never touched
    expect(dealt[1].c[0]).toBeCloseTo(400, 9)
    expect(baseY - dealt[1].c[1]).toBeCloseTo(100, 9)
    expect(distToPath(dealt[1].c, branch)).toBeCloseTo(0, 9)
    expect(distToPath(dealt[1].c, trunkLine)).toBeCloseTo(30, 9)
  })

  it('the slide stops at the branch’s foot even when the pad’s own offset points past it', () => {
    // The pad stands 22 BELOW its branch's foot as grown (its
    // offset from the branch points down past the foot). Dealt
    // to the floor, its anchor slides to the foot and the
    // centre is clamped to the foot's height — the dealing
    // never leaves a pad lower than its own branch reaches.
    const branch: Pt[] = [
      [400, 448],
      [400, 348],
    ]
    const crownLine: Pt[] = [
      [500, 548],
      [500, 148],
    ]
    const pads = [mk('CROWN', 500, 148), mk('A', 400, 470)]
    const lines = new Map<string, Pt[][]>([
      ['CROWN', [crownLine]],
      ['A', [branch]],
    ])
    const dealt = dealCoveragePads(pads, lines, baseY)
    expect(dealt[1].c[0]).toBeCloseTo(400, 9)
    expect(baseY - dealt[1].c[1]).toBeCloseTo(100, 9)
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
  // besides. So a bench-habit tree-form grow's ANCHOR foliage
  // is re-dealt along its own wood by dealCoveragePads
  // (coverage) with every pad at the mass factor's vertical
  // radius, and the back layer re-derives from the dealt
  // bunches at the same factor. The canopy stands outside
  // the dealing since the founder's tip rule (15:50, the
  // describe after the attribution pins): its clusters
  // anchor at their branches' outermost points and are never
  // slid — the dealing reaches them at the mass factor only.
  // The before-measure is the as-grown set, reconstructed from
  // the grown tree's own anchors and wood by the same builders
  // growTree dealt from (buildPads / buildCanopyPads).
  //
  // The attribution correction (founder, 2026-12-03 15:49,
  // on the Bench scene render): the dealing as first built
  // re-anchored each pad over the WHOLE wood network, trunk
  // included — pads remapped below their branch's reach
  // landed on the trunk low over the pot, "floating over the
  // pot... the foliage should be tied to the branch that
  // it's attributed to." The dealing now moves a pad only
  // along its own branch (branchLinesByHandle), the slide
  // stops at the branch's foot, and bridges — attributed to
  // two branches, not one — are rebuilt from the dealt
  // bunches. The dedicated pins are the describe after this
  // one ('foliage attribution').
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
    const baseY = grown.trunkPath[0][1]
    // the construction, restated from its parts: ANCHOR pads
    // dealt along their own branches (branchLinesByHandle
    // over the grown wood and twigs); CANOPY pads NOT dealt —
    // a tip cluster anchors at its branch's outermost point
    // (the founder's placement rule, 2026-12-03 15:50) — they
    // stand as buildCanopyPads dealt them, at the mass
    // factor's vertical radius; bridges rebuilt from the
    // dealt bunches by buildBridges, at the mass factor
    const built = buildPads(elements, grown.anchors, crosses)
    const branchLines = branchLinesByHandle(grown.wood, grown.twigs)
    const dealtAnchors = dealCoveragePads(
      [...built.padsByHandle.values()].flat(),
      branchLines,
      baseY,
    )
    let idx = 0
    const dealtByHandle = new Map<string, Pad[]>()
    for (const [h, pads] of built.padsByHandle) {
      dealtByHandle.set(h, dealtAnchors.slice(idx, idx + pads.length))
      idx += pads.length
    }
    const expected = [
      ...[...dealtByHandle.values()].flat(),
      ...buildCanopyPads(grown.wood).map((p) => ({
        ...p,
        ry: p.ry * TREE_FOLIAGE_VERTICAL_MASS,
      })),
      ...buildBridges(dealtByHandle, crosses).map((p) => ({
        ...p,
        ry: p.ry * TREE_FOLIAGE_VERTICAL_MASS,
      })),
    ]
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
    // measured on this fixture: centre-height span 476.8 →
    // 485.0 (×1.017), and the lowest centre 87.1 → 78.8 —
    // the lowest branch's own foot. The span the earlier,
    // network-wide dealing reported (553.9) was bought by
    // dealing pads onto the trunk at the floor — blossom over
    // the pot, the 15:49 defect — so it is not the measure
    // any more. Attributed to their branches, the dealing's
    // reach shows instead as every branch's anchor pads
    // sliding down that branch toward its foot: coverage
    // along the trunk via the branches that stand along it.
    // (The canopy's tip clusters do not slide at all — the
    // tip rule pins them to their branches' outermost
    // points, so they stand in both sets identically.)
    const ratio = span(after) / span(before)
    expect(ratio).toBeGreaterThanOrEqual(1.0)
    expect(ratio).toBeLessThanOrEqual(1.05)
    expect(Math.min(...heights(after))).toBeLessThan(Math.min(...heights(before)))
    expect(Math.min(...heights(after))).toBeGreaterThan(75)
    // and nothing detached — every anchor and canopy pad
    // stands on its OWN branch (the attribution pins in full
    // are the describe below; measured maxima here: 3.04
    // anchor, 3.38 canopy)
    const branchLines = branchLinesByHandle(grown.wood, grown.twigs)
    const ownDist = (p: Pad) =>
      Math.min(...(branchLines.get(p.handle) ?? []).map((L) => distToPath(p.c, L)))
    const dealtBranches = [
      ...[...grown.padsByHandle.values()].flat(),
      ...grown.canopyPads,
    ]
    for (const p of dealtBranches) expect(ownDist(p)).toBeLessThanOrEqual(8)
  })

  it('the back layer re-derives from the dealt bunches, at the mass factor', () => {
    const grown = grow()
    expect(grown.coverageDealt).toBe(true)
    // the composite deals five blocks on this fixture (three
    // under the network-wide dealing this replaced: with the
    // bunches standing on their own branches again, two more
    // layer pairs along the trunk stand apart far enough to
    // bridge)
    expect(grown.depthPads.length).toBe(5)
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

describe('foliage attribution — every pad tied to the branch that dealt it (founder correction, 2026-12-03 15:49)', () => {
  // The founder, on the Bench scene render of the network-wide
  // dealing: blossom stood over the pot tied to no branch —
  // "the foliage should be tied to the branch that it's
  // attributed to." These pins state the tie on the B1 record,
  // for the dealt tree and the (undealt) bush in both habits:
  //
  // (1) every anchor and canopy pad's centre stands within
  //     OWN_BRANCH_BOUND of its own branch's lines
  //     (branchLinesByHandle: the wood and fan twigs grown
  //     under the pad's handle). Measured maxima on B1 —
  //     tree, dealt: anchor 3.04, canopy 3.38 (tip clusters
  //     since the founder's 15:50 placement rule — the
  //     along-branch samples they replaced measured 4.21);
  //     bush, wide habit as grown: anchor 5.18, canopy 6.60;
  //     bush, bench habit as grown: anchor 4.85, canopy 6.74.
  //     The bound is 8. (The dealing this replaced put the
  //     worst B1 pad 221.6 units from its own branch.)
  // (2) no pad's centre sits below the lowest point of its
  //     own branch, and none sits in the pot zone (centre
  //     height under the dealing's floor, 24): the lowest
  //     branch-pad centres on B1 stand at 78.8 on the tree
  //     and ≈169 on the bush in either habit — against two
  //     pot-zone pads (centre heights 9.9 and 13.5) before
  //     the fix.
  // (3) a bridge pad interpolates between its two branches:
  //     its centre is the midpoint of the pair's nearest
  //     standing pads, so it stands between them in height —
  //     never below both, never in the pot zone on its own.
  const OWN_BRANCH_BOUND = 8
  const POT_FLOOR = 24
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
  const forms: Array<[string, GrownTree]> = [
    [
      'tree, dealt',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'tree', nestedCount: elements.length },
      }),
    ],
    [
      'bush, wide habit',
      growTree(elements, crosses, [], {
        habit: 'wide',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
    [
      'bush, bench habit',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
  ]
  const branchPads = (grown: GrownTree): Pad[] => [
    ...[...grown.padsByHandle.values()].flat(),
    ...grown.canopyPads,
  ]
  const allPads = (grown: GrownTree): Pad[] => [
    ...branchPads(grown),
    ...grown.bridges,
  ]
  const ownLines = (grown: GrownTree, p: Pad): Pt[][] => {
    const lines = branchLinesByHandle(grown.wood, grown.twigs)
    return (p.pair ?? [p.handle]).flatMap((h) => lines.get(h) ?? [])
  }

  it('every anchor and canopy pad stands within the bound of its own branch', () => {
    for (const [name, grown] of forms) {
      const lines = branchLinesByHandle(grown.wood, grown.twigs)
      const pads = branchPads(grown)
      expect(pads.length, name).toBeGreaterThan(0)
      for (const p of pads) {
        const own = lines.get(p.handle) ?? []
        expect(own.length, `${name}: ${p.handle} has a branch`).toBeGreaterThan(0)
        const d = Math.min(...own.map((L) => distToPath(p.c, L)))
        expect(d, `${name}: ${p.handle}`).toBeLessThanOrEqual(OWN_BRANCH_BOUND)
      }
    }
  })

  it('no pad sits below its own branch’s foot, and none in the pot zone', () => {
    for (const [name, grown] of forms) {
      const baseY = grown.trunkPath[0][1]
      for (const p of allPads(grown)) {
        const own = ownLines(grown, p)
        expect(own.length, `${name}: ${p.handle} has a branch`).toBeGreaterThan(0)
        const foot = Math.min(...own.flat().map((pt) => baseY - pt[1]))
        const h = baseY - p.c[1]
        expect(h, `${name}: ${p.handle} at its branch’s foot`).toBeGreaterThanOrEqual(
          foot - 1e-9,
        )
        expect(h, `${name}: ${p.handle} clear of the pot`).toBeGreaterThanOrEqual(
          POT_FLOOR,
        )
      }
    }
  })

  it('a bridge interpolates between its two branches’ standing pads', () => {
    for (const [name, grown] of forms) {
      const baseY = grown.trunkPath[0][1]
      expect(grown.bridges.length, name).toBeGreaterThan(0)
      for (const b of grown.bridges) {
        const [a, other] = b.pair!
        const pa = grown.padsByHandle.get(a) ?? []
        const pb = grown.padsByHandle.get(other) ?? []
        let src: [Pad, Pad] | null = null
        let best = Infinity
        for (const x of pa) {
          for (const y of pb) {
            const d = Math.hypot(x.c[0] - y.c[0], x.c[1] - y.c[1])
            if (d < best) {
              best = d
              src = [x, y]
            }
          }
        }
        expect(src, `${name}: ${b.handle} sources`).not.toBeNull()
        const [x, y] = src!
        // the midpoint construction, exactly (buildBridges)
        expect(b.c[0]).toBeCloseTo((x.c[0] + y.c[0]) / 2, 9)
        expect(b.c[1]).toBeCloseTo((x.c[1] + y.c[1]) / 2 - 6, 9)
        // so it stands between them in height — never below
        // both, never in the pot zone on its own
        const h = baseY - b.c[1]
        expect(h).toBeGreaterThanOrEqual(
          Math.min(baseY - x.c[1], baseY - y.c[1]),
        )
        expect(h).toBeGreaterThanOrEqual(POT_FLOOR)
      }
    }
  })
})

describe('tip-cluster canopy placement (founder rule, 2026-12-03 15:50)', () => {
  // The founder's placement rule, stated on the Bench scene
  // render an hour after the attribution correction: "have
  // the foliage spawn at the outermost point of its
  // respective branch initially and then cluster around it."
  // Branch foliage (the canopy) is therefore placed as a
  // cluster anchored at its attributed branch's TIP — the
  // outermost point of a generation-1/2 branch — replacing
  // the along-branch sampling buildCanopyPads dealt before
  // (samples at a fixed arc spacing along each branch,
  // clustered where they fell: foliage spread over the
  // branch's whole run, its centre wherever the samples
  // landed). The pins, on the frozen B1 record in the three
  // forms the attribution pins use:
  //
  // (1) every canopy cluster's centre stands within the
  //     cluster's own bunch radius — max(rx, ry) — of a tip
  //     of its own handle: measured maxima of the centre →
  //     nearest-own-tip distance are 9.10 (tree), 12.09
  //     (bush, wide habit), 9.41 (bush, bench habit),
  //     against bunch radii of at least 15.
  // (2) every generation-1/2 branch tip CARRIES a cluster:
  //     some pad of its own handle stands within the
  //     machinery's merge distance (PARAMS.padMerge, 30) of
  //     it — the distance at which its tip dealt into a
  //     cluster; measured worst tip → its cluster's centre
  //     is 26.79. No branch ends bare, and no cluster stands
  //     where no branch ends.
  // (3) the coverage dealing never slides a canopy pad: in
  //     the dealt tree the canopy centres are EXACTLY the
  //     as-grown buildCanopyPads centres, the mass factor's
  //     vertical radius the only change (the composite
  //     construction pin in the coverage describe above
  //     restates the same fact over the whole dealt set).
  // Cluster counts on B1: 17 (tree), 16 (bush, wide), 15
  // (bush, bench) — against 10 / 9 / 9 along-branch pads:
  // the tips are more numerous than the samples were,
  // because every branch end now speaks. (The wide bush
  // counted 18 before the fork-keyed rebuild: the new
  // dealing and the stronger end-fork turn stand two of
  // its tip pairs close enough to merge into one cluster
  // each — the count is a fixture measurement, not a
  // rule; the rules are the distance pins below, which
  // hold on every form.)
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
  const forms: Array<[string, GrownTree, number]> = [
    [
      'tree, dealt',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'tree', nestedCount: elements.length },
      }),
      17,
    ],
    [
      'bush, wide habit',
      growTree(elements, crosses, [], {
        habit: 'wide',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
      16,
    ],
    [
      'bush, bench habit',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
      15,
    ],
  ]
  /** The outermost point of every generation-1/2 branch,
   *  by the handle the branch grew under. */
  const tipsByHandle = (grown: GrownTree): Map<string, Pt[]> => {
    const m = new Map<string, Pt[]>()
    for (const w of grown.wood) {
      if (w.gen === 0) continue
      const arr = m.get(w.handle) ?? []
      arr.push(w.pts[w.pts.length - 1])
      m.set(w.handle, arr)
    }
    return m
  }

  it('every cluster’s centre stands within its bunch radius of a tip of its own branch', () => {
    for (const [name, grown, count] of forms) {
      expect(grown.canopyPads.length, name).toBe(count)
      const tips = tipsByHandle(grown)
      for (const p of grown.canopyPads) {
        const own = tips.get(p.handle) ?? []
        expect(own.length, `${name}: ${p.handle} has branch tips`).toBeGreaterThan(0)
        const d = Math.min(
          ...own.map((t) => Math.hypot(t[0] - p.c[0], t[1] - p.c[1])),
        )
        expect(d, `${name}: ${p.handle} cluster at its tip`).toBeLessThanOrEqual(
          Math.max(p.rx, p.ry),
        )
      }
    }
  })

  it('every branch tip carries a cluster of its own handle', () => {
    for (const [name, grown] of forms) {
      const tips = tipsByHandle(grown)
      for (const [handle, ts] of tips) {
        const pads = grown.canopyPads.filter((p) => p.handle === handle)
        expect(pads.length, `${name}: ${handle} clusters`).toBeGreaterThan(0)
        for (const t of ts) {
          const d = Math.min(
            ...pads.map((p) => Math.hypot(t[0] - p.c[0], t[1] - p.c[1])),
          )
          expect(d, `${name}: ${handle} tip carries its cluster`).toBeLessThanOrEqual(
            PARAMS.padMerge,
          )
        }
      }
    }
  })

  it('the coverage dealing never slides a canopy pad — centres are the as-grown ones', () => {
    const [, dealt] = forms[0]
    const asGrown = buildCanopyPads(dealt.wood)
    expect(dealt.canopyPads.map((p) => p.c)).toEqual(asGrown.map((p) => p.c))
    for (let i = 0; i < asGrown.length; i++) {
      expect(dealt.canopyPads[i].ry).toBeCloseTo(
        asGrown[i].ry * TREE_FOLIAGE_VERTICAL_MASS,
        9,
      )
      expect(dealt.canopyPads[i].rx).toBe(asGrown[i].rx)
    }
  })
})
