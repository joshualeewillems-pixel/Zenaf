/**
 * Trunk determination (founder ruling, 2026-12-03): trunk height
 * is data-driven — a TREE's (initiative-level) height follows how
 * many projects nest under it; a BUSH's (project-level) follows
 * how many tasks nest under it. The tree keeps its S-curve, only
 * its height scales. The bush's S becomes a Y almost immediately:
 * a short stock, then LEFT and RIGHT MAINS leaving the fork at
 * 15° ELEVATION — 15° above the ground, 75° off TRUE
 * VERTICAL each — for a 150° OPENING between them across
 * the top and ≈105° between each main and the stock
 * (105 + 105 + 150 = 360 around the fork; founder's
 * fork-angles annotation, 2026-12-03 19:21, drawn on the
 * bush itself, correcting the near-vertical reading of the
 * 15:50–15:56 synthesis). The mains ARE the bush's main
 * stock, and the drawing's branches are LATERALS forking
 * UP off them, forking again toward their ends with the
 * end forks turning upward. Above them stand the bush's
 * RISERS (founder annotation, 2026-12-03 21:36): tall
 * near-vertical stems rising from the fork itself and at
 * intervals along the mains, far above the masses,
 * tallest at the fork and stepping down outward — pinned
 * in their own describe below. Angles are stated in the
 * founder's convention FIRST — the obtuse angle between
 * LINES, measured on the underside against the straight
 * 180° line — with the acute deviation alongside, and the
 * fork pins state the discriminating measures (the
 * opening, the main-to-stock angle), since the
 * between-lines measure alone is 150° under BOTH fork
 * configurations. The count → height calibration is
 * golden-ratio, monotonic and bounded.
 */
import { describe, it, expect } from 'vitest'
import {
  balanceBushPads,
  branchLinesByHandle,
  buildBridges,
  buildCanopyPads,
  buildPads,
  buildTrunk,
  buildTrunkDepthPads,
  dealCoveragePads,
  growTree,
  settleBushDepthPads,
  pointAlongPath,
  trunkHeightScale,
  BUSH_BRANCH_ROOT_W,
  BUSH_BRANCH_TIP_W,
  BUSH_FAUX_BAND,
  FORK_ELEVATION_DEG,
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
    // measured along the trunk LINE (stem + one main, the
    // full base-to-tip run of either of the trunk's lines):
    // the stem is 1/φ³ ≈ 0.236 of it. (Against the form's
    // VERTICAL extent the fork now stands at ≈0.54 — the
    // mains run shallow at 15° elevation, so the form is
    // low; "almost immediate" is a property of the stock,
    // which is the line.)
    const lineLen = (pts: readonly Pt[]): number => {
      let L = 0
      for (let i = 1; i < pts.length; i++)
        L += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
      return L
    }
    const total = lineLen(trunk.lines[0])
    const stem = BASE_Y - trunk.fork![1]
    expect(stem / total).toBeLessThan(0.3)
    expect(stem / total).toBeGreaterThan(0.1)
  })

  it('the mains leave the fork at 15° ELEVATION — 75° off TRUE VERTICAL each, measured absolutely', () => {
    expect(FORK_ELEVATION_DEG).toBe(15)
    const trunk = bush(4)
    const fork = trunk.fork!
    const arms: Array<readonly Pt[]> = [
      trunk.path.slice(trunk.path.findIndex((p) => p[1] <= fork[1])),
      trunk.arm!,
    ]
    for (const arm of arms) {
      // Chords from the fork at several reaches, each measured
      // against the GROUND and the VERTICAL AXIS absolutely
      // (atan2 of vertical rise over horizontal run for the
      // elevation; of horizontal over vertical displacement
      // for the deviation) — never against the trunk's local
      // direction or tangent: the references are the ground
      // and its perpendicular, so a leaning stem could not
      // compound the split. The three angles of the fork,
      // stated plainly and in the founder's angle convention
      // alike (his sketches, 2026-12-03 19:14 and 19:21:
      // angles at a joint are measured on the UNDERSIDE,
      // against the straight 180° line, between the branch
      // LINES — the obtuse angle, 180° less the acute
      // deviation): the main's ELEVATION above the ground
      // is 15° (75° off vertical); the angle between the
      // main's line and the downward stock's line is ≈105°
      // (180° less the 75° deviation — his annotation's
      // ~105); and the opening between the mains across the
      // top is 150° (the structure pins in the bush-structure
      // describe below measure all three on the B1 form).
      // The 1e-6 slack is float dust on the resampled
      // straight lines, nothing more.
      for (const frac of [0.25, 0.5, 0.75, 1]) {
        const { point } = pointAlongPath(arm, frac)
        const dx = Math.abs(point[0] - fork[0])
        const dy = Math.abs(point[1] - fork[1])
        const elev = (Math.atan2(dy, dx) * 180) / Math.PI
        expect(elev).toBeLessThanOrEqual(15 + 1e-6)
        expect(elev).toBeGreaterThan(14)
        const dev = (Math.atan2(dx, dy) * 180) / Math.PI
        expect(dev).toBeGreaterThanOrEqual(75 - 1e-6)
        expect(dev).toBeLessThan(76)
        // main to downward stock, the founder's ~105
        expect(180 - dev).toBeLessThanOrEqual(105 + 1e-6)
        expect(180 - dev).toBeGreaterThan(104)
      }
      // Local tangents along the main stay at the angle too:
      // a bowed main could pass every chord test while leaning
      // out mid-reach. The mains are straight, so none does.
      for (let i = 1; i < arm.length; i++) {
        const dx = Math.abs(arm[i][0] - arm[i - 1][0])
        const dy = Math.abs(arm[i][1] - arm[i - 1][1])
        if (dx < 1e-9) continue
        expect((Math.atan2(dy, dx) * 180) / Math.PI).toBeLessThanOrEqual(15 + 1e-6)
      }
    }
  })

  it('stands a golden step lower than the tree at the same count', () => {
    const lineLen = (pts: readonly Pt[]): number => {
      let L = 0
      for (let i = 1; i < pts.length; i++)
        L += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
      return L
    }
    for (const n of [1, 4, 8]) {
      const treeExtent = extentOf(buildTrunk({ form: 'tree', nestedCount: n }).path)
      const b = bush(n)
      // the golden step is in the trunk LINE: stem + one
      // main runs the tree's extent × 1/φ at the same count
      const bushLine = lineLen(b.lines[0])
      expect(Math.abs(bushLine - treeExtent * INV_PHI)).toBeLessThan(treeExtent * 0.02)
      // and the form stands far lower than the tree: the
      // mains' shallow rise (sin 15° of their run) leaves
      // the bush's vertical extent at ≈0.27× the tree's
      const bushExtent = Math.max(extentOf(b.path), extentOf(b.arm!))
      expect(bushExtent).toBeLessThan(treeExtent * 0.35)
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

describe('growTree — the bush’s structure: two mains, laterals forking up (founder synthesis, 2026-12-03)', () => {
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
  // LEFT and RIGHT MAINS, and the mains ARE the bush's main
  // stock, long (reach ≈3.24× the stock below the fork on
  // this fixture; the ruled floor is 2×). The diagonals are
  // LATERALS forking off the mains, forking again toward
  // their ends, the end forks turning upward; the foliage
  // clusters at the outermost points (the tip-cluster pins
  // in the last describe). The synthesis's first build read
  // the mains' ANGLE as near-vertical — 15° off true
  // vertical each, a 30° acute opening at the crown, with
  // the 150° surviving only as the underside-obtuse angle
  // between their lines. That reading was wrong, and the
  // founder's fork-angles annotation (19:21, drawn on the
  // bush itself) corrected it: ~105° written between each
  // main and the stock, the 150° across the top — 105 +
  // 105 + 150 = 360 around the fork — which is satisfiable
  // ONLY by mains at 15° ELEVATION: 15° above the ground,
  // 75° off true vertical, opening in a wide fan, the
  // laterals forking UP off them. (The between-lines
  // measure does not discriminate: it is 150° under both
  // configurations. The opening and the main-to-stock
  // angle do.) The fork now stands at that geometry —
  // FORK_ELEVATION_DEG in growth.ts — and the one-skeleton
  // dealing below propagates it through every lateral.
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
  // the fork's three angles (the 150° opening across the
  // top, ≈105° main-to-stock, 15° elevation), each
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

  it('the MAINS are the stock: a 150° opening across the top, ≈105° to the stock, 15° elevation, long', () => {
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
      // each main leaves the fork SHALLOW: measured exactly
      // 75.0° off true vertical on this fixture — an
      // ELEVATION of 15.0° above the ground
      expect(chord).toBeGreaterThanOrEqual(70)
      expect(chord).toBeLessThanOrEqual(80)
      expect(chord).toBeCloseTo(75, 1)
      expect(90 - chord).toBeCloseTo(15, 1)
      // the angle between the main and the DOWNWARD STOCK:
      // 180° less the deviation from vertical — the
      // founder's ~105, written on both sides of the stock
      // in his fork-angles annotation (2026-12-03 19:21)
      const mainToStock = 180 - chord
      expect(mainToStock).toBeGreaterThanOrEqual(95)
      expect(mainToStock).toBeLessThanOrEqual(115)
      expect(mainToStock).toBeCloseTo(105, 1)
      // and it is LONG: its reach from the fork is ≈3.24×
      // the stock's length below the fork (the ruled
      // floor is 2×)
      let reach = 0
      for (let i = 1; i < main.length; i++) {
        reach += Math.hypot(main[i][0] - main[i - 1][0], main[i][1] - main[i - 1][1])
      }
      expect(reach / stock).toBeGreaterThanOrEqual(2)
      expect(reach / stock).toBeCloseTo(3.24, 1)
    }
    // the OPENING between the mains across the top: the
    // two deviations from vertical, summed — the founder's
    // 150°, the angle his annotation draws across the fork.
    // (The underside-obtuse angle between the mains' LINES
    // is also 150° in this configuration — but it was
    // equally 150° under the rejected near-vertical fork,
    // whose opening was 30° and whose main-to-stock was
    // 165°; that is why this pin states the opening and
    // the main-to-stock angle, the measures that
    // discriminate, and not the between-lines measure
    // alone. Around the fork: 105° + 105° + 150° = 360°.)
    const opening = chords[0] + chords[1]
    expect(opening).toBeGreaterThanOrEqual(140)
    expect(opening).toBeLessThanOrEqual(160)
    expect(opening).toBeCloseTo(150, 1)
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
    // trunkPath, the right main as trunkArm) — turned from
    // it toward the vertical by the record's offset (its
    // clamped elevation, plus the cross-pairing's 5° rise
    // toward vertical where a cross applies: the offset is
    // the main's deviation from vertical LESS the first
    // step's). The 3° tolerance covers the first step's
    // lift toward the rest direction and the grammar's
    // ±1.3° root jitter; a return to absolute dealing
    // would miss by ≈15–20° on every branch of this
    // fixture.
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
      const offset = mainDev(elx.side) - firstStep
      const dealt = Math.max(12.0, Math.min(44.0, elx.elev)) + (crossed.has(elx.handle) ? 5 : 0)
      expect(Math.abs(offset - dealt), w.handle).toBeLessThanOrEqual(3)
      // in the founder's measure the lateral leaves its
      // main at 180° − offset between their lines — on
      // this fixture ≈146–156° (acute offsets ≈24–34°)
      expect(180 - offset, w.handle).toBeGreaterThanOrEqual(140)
      expect(180 - offset, w.handle).toBeLessThanOrEqual(160)
    }
  })

  it('every LATERAL chords in the drawing’s rising family — 180° − chord against the vertical line at a mean of ≈134°', () => {
    const g0 = bush.wood
      .filter((w) => w.gen === 0)
      .map((w) => angleFromVertical(w.pts))
    expect(g0.length).toBe(elements.length)
    // measured on this fixture, as acute deviations from
    // vertical: 44.2 / 38.5 / 48.1 / 45.2 / 43.6 / 53.8 —
    // mean ≈45.5°, the drawing's family of branches rising
    // off the shallow mains, eased from start lines at the
    // mains' 75° less the record's offsets (≈41–50°)
    // toward rest lines at 75° less the offsets stepped
    // in by 1/φ. In the founder's measure — the obtuse
    // angle between each chord's line and the vertical
    // line — that is 126.3–141.5°, mean ≈134.5°.
    // (Against the riser build's ≈7.6° primaries — 172° in
    // his measure — and the tree's ≈60.5° branches at the
    // same record — ≈119.5°.)
    const obtuse = g0.map((a) => 180 - a)
    expect(mean(obtuse)).toBeGreaterThanOrEqual(131)
    expect(mean(obtuse)).toBeLessThanOrEqual(138)
    for (const a of obtuse) {
      expect(a).toBeGreaterThanOrEqual(123)
      expect(a).toBeLessThanOrEqual(145)
    }
  })

  it('the wire lateral B1-T2 bows inside the fan — it never droops past horizontal', () => {
    const t2 = bush.wood.find((w) => w.gen === 0 && w.handle === 'B1-T2')!
    // the bend now bows the lateral away from its own rest
    // direction (the fork-derived target), at the bush's
    // ×1/φ² rate: it chords ≈38.5° off vertical — 141.5°
    // against the vertical line in the founder's measure —
    // its steps peaking at ≈50° (the first step) and its
    // tip easing back to ≈32°, never a step past
    // horizontal. (At the full canonical bend, in the old
    // absolute dealing, its middle steps ran to ≈103° — a
    // droop.)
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
    // measured on this fixture: 31 of 31 — the 28 record
    // forks plus the three risers, whose tips the same rate
    // turns up (they end 1.5–3.5° off vertical, the
    // straightest ends on the form) — the tightest margin
    // ≈11.8° in the wide habit (≈16.0° in the bench habit) —
    // the turn is the bush lift's generation-1 rate (0.26
    // against the grammar's 0.028) bending each fork up
    // toward vertical through its run; tip directions mean
    // ≈15.1° off vertical (≈165° against the vertical line
    // in the founder's measure) against the carriers' ≈45.5°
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
    let minY = Infinity
    let maxY = -Infinity
    for (const p of pads) {
      minX = Math.min(minX, p.c[0] - p.rx)
      maxX = Math.max(maxX, p.c[0] + p.rx)
      minY = Math.min(minY, p.c[1] - p.ry)
      maxY = Math.max(maxY, p.c[1] + p.ry)
    }
    // measured on this fixture: ≈627.0 wide × ≈260.3 tall
    // — the shallow fork carries the mass out over the
    // mains' span, the tip clusters at the branch ends;
    // the height is the risers' (their crowns stand above
    // the mass — at the fork build it measured ≈306.0
    // tall), the width is the fork's. (At the refinement
    // build it measured ≈650.6 × ≈366.7; the balance
    // dealing, 2026-12-03 22:42, drew the edges in — the
    // outermost pads at the profile's cut weight — and
    // settled the depth blocks onto the mains, so the
    // height no longer counts the left block's hang below
    // the arm: its bottom edge stood ≈139 under the line
    // it now rests on.) The near-vertical fork measured
    // ≈392.3 wide, the fan build ≈358.7 with its
    // along-branch canopy, and the riser column ≈193.4
    // at the same record
    expect(maxX - minX).toBeGreaterThan(600)
    expect(maxX - minX).toBeGreaterThan(maxY - minY)
  })

  it('the lateral dealing keys on the bush FORM, not the habit — and never touches a tree grow', () => {
    // the Bench's own project tree grows with the bench habit;
    // its laterals fork the same way — the dealing is identical
    // (the habit's spread differs, but a generation-0 run never
    // draws on the spread, so the chords measure the same
    // ≈45.5° mean — ≈134.5° in the founder's measure — here)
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

describe('growTree — the bush’s RISERS (founder annotation, 2026-12-03 21:36)', () => {
  // The founder, drawing on the fork-corrected bush: TALL
  // near-vertical RISERS rising from the fork itself and at
  // intervals along the mains — the two central risers start
  // essentially AT the fork, rise far above the foliage
  // masses into open sky, and fork into Ys near their tops;
  // the risers step DOWN as their stations move out along
  // the mains (a fountain profile). The upward secondaries
  // the grammar already grew stayed short and drowned
  // inside the masses.
  //
  // Measured on the annotation's own pixels (fork at the
  // stock's head; heights above the fork in units of one
  // main's length): the central risers — feet at stations
  // ≈0.13–0.14 of the mains' reach — tip at ≈1.10–1.19;
  // the mid risers (stations ≈0.35, ≈0.46) tip at ≈0.69
  // and ≈0.80; at the outer stations he draws no risers —
  // the laterals' own masses stand there.
  //
  // The dealing (growTree, BUSH_RISER_*): one generation-1
  // stem per lateral whose station's fountain profile —
  // target(t) = armLen × (1.29 − 1.06t), the straight line
  // through the measured centre and mid anchors — stands
  // clear of the lateral's own grown reach. Riser
  // PLACEMENT is growth-form, derived from the fork
  // geometry (station, arm length), not record data: the
  // record's stations stand as dealt and its laterals'
  // lengths are never scaled. The riser deals no anchor
  // foliage — the masses remain the record's own, and with
  // them the coverage metric and the depth derivation's
  // layers (the depth pins elsewhere in this file and in
  // foliageDepth.test.ts hold on the riser form exactly as
  // on the fork build); its blossom is the canopy's tip
  // clusters at its ends.
  //
  // THE CENTRE-ATTACH (founder, 2026-12-03 23:24 — a red V
  // drawn on the table render, from the fork to the two
  // central riser tips): "Have the tips of the inner main
  // branches stay where they are but have it attach to the
  // trunk considerably closer to the middle. Then adjust
  // the branches between the center and outer ones to
  // distribute accordingly by angle and attachment to the
  // branch." The dealing is now the FAN (growTree): the
  // central riser — the innermost carrier's, one per side —
  // stands AT THE FORK, its stem solved onto the very tip
  // the founding dealing gave it (the pins below hold the
  // stem tips to their pre-build coordinates, measured on
  // the founding form); the middle stems — the side's other
  // risers and its diagonal — stand ON THE MAIN at
  // graduated stations dividing the fork-to-outer span
  // evenly (on B1: the left mid riser at 0.88/3 ≈ 0.293,
  // the left diagonal at 2·0.88/3 ≈ 0.587, the right
  // diagonal at 0.88/2 = 0.44), ordered centre→outer by
  // their founding tips so no stem crosses another.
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
  const trunk = buildTrunk({ form: 'bush', nestedCount: elements.length })
  const fork = trunk.fork!
  const armEnd = trunk.lines[1][trunk.lines[1].length - 1]
  const armLen = Math.hypot(armEnd[0] - fork[0], armEnd[1] - fork[1])
  const tipAngleFromVertical = (pts: readonly Pt[]): number => {
    const a = pts[Math.max(0, pts.length - 3)]
    const b = pts[pts.length - 1]
    return (Math.atan2(Math.abs(b[0] - a[0]), -(b[1] - a[1])) * 180) / Math.PI
  }
  const forms: Array<[string, GrownTree]> = [
    [
      'wide',
      growTree(elements, crosses, [], {
        habit: 'wide',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
    [
      'bench',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
  ]
  type Wood = GrownTree['wood'][number]
  /** A wood entry's foot station along its side's arm:
   *  the projection of its first point onto the fork→tip
   *  line, as a fraction of the arm. */
  const stationOf = (w: Wood, side: 1 | -1): number => {
    const line = trunk.lines[side > 0 ? 1 : 0]
    const end = line[line.length - 1]
    return (
      ((w.pts[0][0] - fork[0]) * (end[0] - fork[0]) +
        (w.pts[0][1] - fork[1]) * (end[1] - fork[1])) /
      (armLen * armLen)
    )
  }
  /** The CENTRAL riser dealt for a handle: the generation-1
   *  entry standing AT THE FORK (the centre-attach dealing).
   *  Nothing else stands there — the record's own
   *  generation-1 children stand on their parents, out along
   *  the branches. */
  const centralRiserOf = (grown: GrownTree, handle: string): Wood | undefined =>
    grown.wood.find(
      (w) =>
        w.gen === 1 &&
        w.handle === handle &&
        Math.hypot(w.pts[0][0] - fork[0], w.pts[0][1] - fork[1]) <= 0.6,
    )
  /** A fan stem dealt for a handle at a station of its
   *  main: the generation-1 entry whose foot stands on the
   *  arm line at that station. (A middle riser and its
   *  side's diagonal share a handle on B1's left; their
   *  stations tell them apart.) */
  const mainStemOf = (
    grown: GrownTree,
    handle: string,
    side: 1 | -1,
    station: number,
  ): Wood | undefined =>
    grown.wood.find(
      (w) =>
        w.gen === 1 &&
        w.handle === handle &&
        Math.abs(stationOf(w, side) - station) <= 0.03 &&
        distToPath(w.pts[0], trunk.lines[side > 0 ? 1 : 0]) <= 0.6,
    )
  /** A handle's crown: the tallest generation-1/2 tip of
   *  its subtree, as a height above the fork in arm
   *  lengths. */
  const crownOf = (grown: GrownTree, handle: string): number =>
    Math.max(
      ...grown.wood
        .filter((w) => w.gen > 0 && w.handle === handle)
        .map((w) => (fork[1] - w.pts[w.pts.length - 1][1]) / armLen),
    )

  it('the fan’s feet: the central risers stand at the fork, the middle stems on the mains at graduated stations — and no outer lateral carries a riser', () => {
    for (const [name, grown] of forms) {
      // the central pair stands AT the fork (the
      // centre-attach): a generation-1 stem under each
      // innermost lateral's handle, rooted at the fork
      // point itself
      for (const h of ['B1-T1', 'B1-T2']) {
        expect(
          centralRiserOf(grown, h),
          `${name}: ${h} carries the central riser at the fork`,
        ).toBeDefined()
      }
      // the left middle riser stands ON its main at the
      // fan's first graduated station — the fork-to-outer
      // span (0.88) divided by its three stems' shares:
      // 0.88/3 ≈ 0.293 (the diagonal, the next share out,
      // is pinned in its own describe below)
      expect(
        mainStemOf(grown, 'B1-T3', -1, 0.88 / 3),
        `${name}: B1-T3's riser stands on the main at the graduated station`,
      ).toBeDefined()
      // the outer laterals (and B1-a, whose own reach
      // already stands at the profile) are dealt no riser:
      // no stem of theirs stands at the fork, and none
      // stands on a main — B1-a's one main-standing stem
      // is its diagonal (pinned in the diagonal describe),
      // told apart from a riser by its station and its
      // shallow chord there
      for (const h of ['B1-a', 'B1-b', 'B1-c']) {
        expect(
          centralRiserOf(grown, h),
          `${name}: ${h} carries no riser at the fork`,
        ).toBeUndefined()
      }
      for (const h of ['B1-b', 'B1-c']) {
        const elx = elements.find((e) => e.handle === h)!
        for (const w of grown.wood) {
          if (w.gen !== 1 || w.handle !== h) continue
          expect(
            distToPath(w.pts[0], trunk.lines[elx.side > 0 ? 1 : 0]),
            `${name}: ${h} has no stem on its main`,
          ).toBeGreaterThan(0.6)
        }
      }
    }
  })

  it('the central tips stay where they were; the fountain steps down from them', () => {
    for (const [name, grown] of forms) {
      // THE CENTRE-ATTACH INVARIANT: the central stem tips
      // stand where the founding dealing put them —
      // measured on the pre-build form (both habits):
      // B1-T1 (322.900, 209.105), B1-T2 (471.813, 209.533).
      // The solved re-deal lands within a hair of them
      // (≤0.03 measured); the pin allows 1.5.
      const wanted: Record<string, Pt> = {
        'B1-T1': [322.9, 209.105],
        'B1-T2': [471.813, 209.533],
      }
      for (const h of ['B1-T1', 'B1-T2']) {
        const r = centralRiserOf(grown, h)!
        const tip = r.pts[r.pts.length - 1]
        expect(
          Math.hypot(tip[0] - wanted[h][0], tip[1] - wanted[h][1]),
          `${name}: ${h} central tip unmoved`,
        ).toBeLessThanOrEqual(1.5)
        // the redrawn stem is the annotation's V: its chord
        // leaves the fork at ≈74–75° elevation (74.6 / 74.0
        // measured), and its end still turns up toward
        // vertical — 8.4° / 9.4° off it over the last
        // points, inside the founding pin's ≤10°
        const a = r.pts[0]
        const elev =
          (Math.atan2(-(tip[1] - a[1]), Math.abs(tip[0] - a[0])) * 180) / Math.PI
        expect(elev, `${name}: ${h} central chord elevation`).toBeGreaterThanOrEqual(70)
        expect(elev, `${name}: ${h} central chord elevation`).toBeLessThanOrEqual(79)
        expect(tipAngleFromVertical(r.pts), `${name}: ${h} central end`).toBeLessThanOrEqual(10)
        const tipH = (fork[1] - tip[1]) / armLen
        expect(tipH, `${name}: ${h} riser height`).toBeGreaterThanOrEqual(1.0)
        expect(tipH, `${name}: ${h} riser height`).toBeLessThanOrEqual(1.2)
      }
      // the middle riser, re-stationed inward: its crown
      // now lands on the profile read at 0.293 — stem tip
      // ≈0.97 of an arm (measured), its end near-vertical
      const r3 = mainStemOf(grown, 'B1-T3', -1, 0.88 / 3)!
      const t3H = (fork[1] - r3.pts[r3.pts.length - 1][1]) / armLen
      expect(t3H, `${name}: B1-T3 riser height`).toBeGreaterThanOrEqual(0.9)
      expect(t3H, `${name}: B1-T3 riser height`).toBeLessThanOrEqual(1.03)
      expect(tipAngleFromVertical(r3.pts), `${name}: B1-T3 riser end`).toBeLessThanOrEqual(10)
      // crowns (the risers' own forks reach a little past
      // their stems): the centre pair ≈1.13–1.15, and the
      // fountain orders each side: centre above mid, mid
      // at or above the outer mass. (B1-T3's crown band is
      // re-pinned: it was set by the diagonal it hosts,
      // ≈0.90–0.92 over its riser's 0.77; under the fan its
      // own riser — re-stationed inward, where the profile
      // stands higher — sets it, at ≈1.01–1.02 measured.)
      const crowns = new Map(
        elements.map((e) => [e.handle, crownOf(grown, e.handle)]),
      )
      expect(crowns.get('B1-T1')!, name).toBeGreaterThanOrEqual(1.05)
      expect(crowns.get('B1-T1')!, name).toBeLessThanOrEqual(1.25)
      expect(crowns.get('B1-T2')!, name).toBeGreaterThanOrEqual(1.05)
      expect(crowns.get('B1-T2')!, name).toBeLessThanOrEqual(1.25)
      expect(crowns.get('B1-T3')!, name).toBeGreaterThanOrEqual(0.95)
      expect(crowns.get('B1-T3')!, name).toBeLessThanOrEqual(1.1)
      expect(crowns.get('B1-T1')!, name).toBeGreaterThan(crowns.get('B1-T3')!)
      expect(crowns.get('B1-T2')!, name).toBeGreaterThan(crowns.get('B1-a')!)
      const tallest = Math.max(...crowns.values())
      expect(
        Math.max(crowns.get('B1-T1')!, crowns.get('B1-T2')!),
        `${name}: the centre pair stands tallest`,
      ).toBe(tallest)
    }
  })
})

describe('growTree — the bush’s DIAGONALS and converged widths (founder, 2026-12-03 22:12)', () => {
  // The founder, on the riser render, in four parts: "2
  // more longer branches splitting the difference in size
  // and angle between the ones you just created and our
  // original branches" — one DIAGONAL per main, at a mid
  // station, midway between the shallow mains and the
  // near-vertical risers in angle and length alike. "Make
  // them all pretty close to the same thickness" — the
  // branches above the fork CONVERGE on one width. (The
  // same direction's third part — the foliage dispersed
  // evenly BEHIND the branches as a geometry-dealt veil —
  // was superseded by the founder's correction of
  // 2026-12-04 11:42: ALL the foliage is tied to system
  // data and ALL of it paints in front, the same as the
  // tree. The veil was removed from growth.ts under that
  // correction — and restored the same day at 14:00 under
  // the founder's own name for it, the FAUX foliage,
  // re-scoped to the middle as his named exception (its
  // own describe below); what the correction settled for
  // good is the RECORD foliage's provenance and place,
  // pinned by the last test in this describe.)
  //
  // Measured on his diagonals annotation's own pixels
  // (PCA fits): the two red lines stand at 62.4° and 68.9°
  // ELEVATION and run 324–365px against the mains' ≈420px
  // reach (0.77–0.87 of an arm), their feet at ≈0.49 and
  // ≈0.59 of the reach. The dealing (growTree,
  // BUSH_DIAGONAL_*): the side's lateral nearest the mid
  // station hosts — on B1 the 0.52 laterals, B1-T3 (left)
  // and B1-a (right) — and the diagonal stands ON THE MAIN,
  // rises 50° from the main's line toward the vertical
  // (15° + 50° = the drawn ≈65° family), runs 0.8 of an
  // arm, and holds its angle at the grammar's gentle
  // generation-1 lift. Like the risers it is growth-form
  // and deals no anchor foliage: the record's masses, the
  // coverage metric and the depth derivation's bunches are
  // untouched by it, and its blossom is the canopy's tip
  // clusters at its ends.
  //
  // THE CENTRE-ATTACH (founder, 2026-12-03 23:24) moved
  // the diagonal's FOOT: it stands at the fan's graduated
  // station for its side — on B1, 2·0.88/3 ≈ 0.587 on the
  // left (outside the mid riser's 0.293 share) and
  // 0.88/2 = 0.44 on the right — not at its host's own
  // 0.52 station. The host still lends the handle and
  // register; the angle, reach and lift are the founding
  // dealing's, so the chord/length pins below hold as
  // first measured, and the tip heights move only by the
  // new feet's own heights on the mains (0.869 → 0.886
  // left, 0.888 → 0.868 right — inside their band).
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
  const trunk = buildTrunk({ form: 'bush', nestedCount: elements.length })
  const fork = trunk.fork!
  const armEnd = trunk.lines[1][trunk.lines[1].length - 1]
  const armLen = Math.hypot(armEnd[0] - fork[0], armEnd[1] - fork[1])
  const forms: Array<[string, GrownTree]> = [
    [
      'wide',
      growTree(elements, crosses, [], {
        habit: 'wide',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
    [
      'bench',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
  ]
  type Wood = GrownTree['wood'][number]
  /** A wood entry's foot station along its side's arm. */
  const stationOf = (w: Wood, side: 1 | -1): number => {
    const line = trunk.lines[side > 0 ? 1 : 0]
    const end = line[line.length - 1]
    return (
      ((w.pts[0][0] - fork[0]) * (end[0] - fork[0]) +
        (w.pts[0][1] - fork[1]) * (end[1] - fork[1])) /
      (armLen * armLen)
    )
  }
  /** The fan's graduated station of a side's diagonal:
   *  the middle stems divide the fork-to-outer span
   *  evenly — the left side's two middles (riser, then
   *  diagonal) take shares 1/3 and 2/3 of 0.88; the right
   *  side's one middle (the diagonal) takes 1/2. */
  const diagonalStation = (side: 1 | -1): number =>
    side < 0 ? (2 * 0.88) / 3 : 0.88 / 2
  /** The diagonal dealt for a side: the generation-1 entry
   *  under the host lateral's handle standing ON the side's
   *  main at the fan's graduated station. (The central
   *  risers stand at the fork; ordinary generation-1
   *  children stand on their parents; the only other
   *  main-standing stem is the mid riser, at the inner
   *  share and under its own handle.) */
  const diagonalOf = (grown: GrownTree, side: 1 | -1): Wood | undefined => {
    const host = elements
      .filter((e) => e.side === side)
      .sort((a, b) => Math.abs(a.tGrow - 0.5) - Math.abs(b.tGrow - 0.5))[0]
    return grown.wood.find(
      (w) =>
        w.gen === 1 &&
        w.handle === host.handle &&
        Math.abs(stationOf(w, side) - diagonalStation(side)) <= 0.03 &&
        distToPath(w.pts[0], trunk.lines[side > 0 ? 1 : 0]) <= 0.6,
    )
  }
  const pathLen = (pts: readonly Pt[]): number => {
    let L = 0
    for (let i = 1; i < pts.length; i++)
      L += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
    return L
  }

  it('one diagonal per main, standing on the main at the fan’s graduated station', () => {
    for (const [name, grown] of forms) {
      for (const side of [-1, 1] as const) {
        const host = elements
          .filter((e) => e.side === side)
          .sort((a, b) => Math.abs(a.tGrow - 0.5) - Math.abs(b.tGrow - 0.5))[0]
        expect(host.handle, `${name}: side ${side} host`).toBe(
          side < 0 ? 'B1-T3' : 'B1-a',
        )
        expect(
          diagonalOf(grown, side),
          `${name}: side ${side} carries a diagonal`,
        ).toBeDefined()
        // the fan's whole main-standing inventory beyond
        // the fork, per side: the left main carries its
        // two middle stems (the mid riser at the inner
        // share, the diagonal at the outer), the right
        // main its one (the diagonal) — the central risers
        // stand at the fork itself (station ≈ 0) and the
        // record's children stand on their parents, so
        // nothing else stands on a main
        const line = trunk.lines[side > 0 ? 1 : 0]
        const onMain = grown.wood.filter(
          (w) =>
            w.gen === 1 &&
            distToPath(w.pts[0], line) <= 0.6 &&
            stationOf(w, side) > 0.02 &&
            Math.sign(w.pts[w.pts.length - 1][0] - fork[0]) === side,
        )
        expect(onMain.length, `${name}: side ${side} fan stems on the main`).toBe(
          side < 0 ? 2 : 1,
        )
      }
    }
  })

  it('the diagonals split the difference — ≈65° elevation, four-fifths of an arm', () => {
    for (const [name, grown] of forms) {
      for (const side of [-1, 1] as const) {
        const d = diagonalOf(grown, side)!
        const a = d.pts[0]
        const b = d.pts[d.pts.length - 1]
        // chord elevation, measured on the painted wood:
        // 66.6° (left) and 70.6° (right) on this fixture,
        // against the annotation's drawn 62.4° / 68.9° —
        // the band holds both the drawing and the build
        const elev =
          (Math.atan2(-(b[1] - a[1]), Math.abs(b[0] - a[0])) * 180) / Math.PI
        expect(elev, `${name}: side ${side} chord elevation`).toBeGreaterThanOrEqual(60)
        expect(elev, `${name}: side ${side} chord elevation`).toBeLessThanOrEqual(73)
        // length: the dealt 0.8 of an arm, inside the
        // annotation's measured 0.77–0.87
        const len = pathLen(d.pts) / armLen
        expect(len, `${name}: side ${side} length`).toBeGreaterThanOrEqual(0.75)
        expect(len, `${name}: side ${side} length`).toBeLessThanOrEqual(0.85)
        // its tip stands between the laterals' reach and
        // the riser crowns: 0.886 (left) / 0.868 (right) of
        // an arm above the fork on this fixture — 0.869 /
        // 0.888 before the centre-attach moved the feet to
        // the fan's stations; the band holds both
        const tipH = (fork[1] - b[1]) / armLen
        expect(tipH, `${name}: side ${side} tip height`).toBeGreaterThanOrEqual(0.8)
        expect(tipH, `${name}: side ${side} tip height`).toBeLessThanOrEqual(0.95)
      }
    }
  })

  it('every branch above the fork carries the converged width — a tree keeps its own', () => {
    for (const [name, grown] of forms) {
      // the laterals (generation 0)
      for (const w of grown.wood) {
        if (w.gen !== 0) continue
        expect(w.wRoot, `${name}: ${w.handle} lateral root width`).toBe(BUSH_BRANCH_ROOT_W)
        expect(w.wTip, `${name}: ${w.handle} lateral tip width`).toBe(BUSH_BRANCH_TIP_W)
      }
      // the riser stems and the diagonal stems alike
      for (const side of [-1, 1] as const) {
        const d = diagonalOf(grown, side)!
        expect(d.wRoot, `${name}: side ${side} diagonal root width`).toBe(BUSH_BRANCH_ROOT_W)
        expect(d.wTip, `${name}: side ${side} diagonal tip width`).toBe(BUSH_BRANCH_TIP_W)
      }
      for (const h of ['B1-T1', 'B1-T2', 'B1-T3']) {
        // the riser stems as the fan deals them (the
        // centre-attach): T1/T2's at the fork, T3's on its
        // main at the graduated station
        const riser =
          h === 'B1-T3'
            ? grown.wood.find(
                (w) =>
                  w.gen === 1 &&
                  w.handle === h &&
                  Math.abs(stationOf(w, -1) - 0.88 / 3) <= 0.03 &&
                  distToPath(w.pts[0], trunk.lines[0]) <= 0.6,
              )!
            : grown.wood.find(
                (w) =>
                  w.gen === 1 &&
                  w.handle === h &&
                  Math.hypot(w.pts[0][0] - fork[0], w.pts[0][1] - fork[1]) <= 0.6,
              )!
        expect(riser.wRoot, `${name}: ${h} riser root width`).toBe(BUSH_BRANCH_ROOT_W)
        expect(riser.wTip, `${name}: ${h} riser tip width`).toBe(BUSH_BRANCH_TIP_W)
      }
    }
    // a tree-form grow at the same record: the register's
    // own widths, untouched by the convergence
    const tree = growTree(elements, crosses, [], {
      habit: 'bench',
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    for (const w of tree.wood) {
      if (w.gen !== 0) continue
      const el = elements.find((e) => e.handle === w.handle)!
      expect(w.wRoot, `tree: ${w.handle} root width`).toBe(PARAMS.woodW[el.register])
      expect(w.wTip, `tree: ${w.handle} tip width`).toBe(0.7)
    }
  })

  it('the record’s foliage is all the record’s own — and the FAUX layer stands as the founder’s named exception (2026-12-04 11:42, restated 14:00)', () => {
    // The 11:42 correction: "the transparent foliage
    // should all be tied to system data and should all be
    // in front of the branches, not behind it the same as
    // the tree." Under it the 22:12 veil — a grid of pads
    // dealt from the wood's geometry alone, no record
    // behind it — was struck, and this pin asserted no
    // such layer was dealt. The founder's clarification
    // of the same day (14:00) restates the rule with its
    // exception named: "faux foliage" is HIS name for
    // that filler layer — a legitimate layer of the form,
    // restored and assigned to the middle ("fill in the
    // gaps with the faux foliage"). The rule as it now
    // stands, and as this pin states it: every pad in the
    // RECORD's sets is the record's own, under a record
    // handle — the bunches, bridges and tip clusters, or,
    // since the middle direction (2026-12-04 13:42,
    // pinned in its own describe below), the MIDDLE set:
    // foliage assigned along the fan stems' own wood,
    // still under a record handle, still on a real branch
    // of the form. The FAUX layer stands apart in its own
    // set: every pad in it marked faux, none of the
    // record's pads marked, the old dispersion field name
    // gone for good — and the layer's own dealing pinned
    // in its own describe below.
    // every handle the record's own sets may carry: the
    // record's elements, plus 'apex' — the trunk's own
    // shoot, the grammar's standing handle for the form's
    // continuation, which the tree carries identically
    const recordHandles = new Set([...elements.map((e) => e.handle), 'apex'])
    for (const [name, grown] of forms) {
      expect(
        (grown as unknown as Record<string, unknown>).dispersionPads,
        `${name}: the struck layer's field name stays gone`,
      ).toBeUndefined()
      const own = [
        ...[...grown.padsByHandle.values()].flat(),
        ...grown.bridges,
        ...grown.canopyPads,
        ...(grown.middlePads ?? []),
      ]
      expect(own.length, `${name}: the record's foliage stands`).toBeGreaterThan(0)
      for (const p of own) {
        // a pad stands under a record handle — or, for a
        // bridge, under the joined names of the two record
        // branches it interpolates between (its pair)
        const tied =
          recordHandles.has(p.handle) ||
          (p.pair !== undefined && p.pair.every((h) => recordHandles.has(h)))
        expect(tied, `${name}: pad tied to the record (${p.handle})`).toBe(true)
        // and no pad of the record's sets wears the fill's
        // mark: the exception stands in its own set only
        expect(p.faux, `${name}: record pad unmarked (${p.handle})`).toBeUndefined()
      }
      // the faux layer itself: dealt, marked, and inside
      // its middle assignment — no faux centre stands
      // beyond the band the dealing names
      const faux = grown.fauxPads ?? []
      expect(faux.length, `${name}: the faux layer is dealt`).toBeGreaterThan(0)
      let minX = Infinity
      let maxX = -Infinity
      for (const w of grown.wood) {
        for (const p of w.pts) {
          minX = Math.min(minX, p[0])
          maxX = Math.max(maxX, p[0])
        }
      }
      const halfSpan = (maxX - minX) / 2
      for (const p of faux) {
        expect(p.faux, `${name}: faux pad marked`).toBe(true)
        expect(
          Math.abs(p.c[0] - fork[0]),
          `${name}: faux centre inside the middle band`,
        ).toBeLessThanOrEqual(BUSH_FAUX_BAND * halfSpan + 1)
      }
      // the depth derivation stands untouched beside the
      // correction: the same two blocks the fork build dealt
      expect(grown.depthPads.length, `${name}: depth blocks unchanged`).toBe(2)
    }
  })
})

describe('growTree — the bush’s BALANCE dealing (founder, 2026-12-03 22:42)', () => {
  // The founder, on the refinement render: "Getting much
  // closer but we need considerably less going on at the
  // edges and more going on in the middle." His movement
  // diagram of the same minute, drawn on that render: a
  // big X over the large mass hanging BELOW the left main,
  // and arrows sweeping from the left mass, the lower-left
  // mass and the far right edge INTO the centre. The
  // hanging mass was the left DEPTH BLOCK — centred on the
  // arm by the trunk derivation, half its bulk (area
  // ≈38.0k, ry ≈139) below the mains' line beside the
  // stock. His canopy outline of 22:12 had already drawn
  // the floor: the fill's bottom edge runs along the mains.
  //
  // The dealing (growTree, balanceBushPads +
  // settleBushDepthPads in growth.ts): every full-strength
  // pad — anchor bunches, bridges, tip clusters — is scaled
  // in area by a centre-weighted quartic profile of its
  // horizontal station, conservation-normalized so the
  // total is the record's own; the depth derivation reads
  // the balanced bunches; the blocks settle onto their
  // mains, bottom edge on the line, top reach kept. No
  // centre moves; the wood does not move; and the set the
  // dealing moves is the record's own foliage, all of it
  // (the geometry-dealt dispersion veil of 22:12 was
  // removed under the founder correction of 2026-12-04
  // 11:42 — and restored at 14:00 as the FAUX layer, his
  // named exception, in its own set: no part of it stands
  // in any set this dealing moves). The pins below state
  // the shift on the frozen B1 record in both habits,
  // measured from the dealt pads.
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
  const trunk = buildTrunk({ form: 'bush', nestedCount: elements.length })
  const fork = trunk.fork!
  const lineY = (x: number): number =>
    fork[1] - Math.tan((FORK_ELEVATION_DEG * Math.PI) / 180) * Math.abs(x - fork[0])
  const forms: Array<[string, GrownTree]> = [
    [
      'wide',
      growTree(elements, crosses, [], {
        habit: 'wide',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
    [
      'bench',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
  ]
  const fullStrength = (grown: GrownTree): Pad[] => [
    ...[...grown.padsByHandle.values()].flat(),
    ...grown.bridges,
    ...grown.canopyPads,
  ]
  const asGrown = (grown: GrownTree): Pad[] => {
    const built = buildPads(elements, grown.anchors, crosses)
    return [
      ...[...built.padsByHandle.values()].flat(),
      ...built.bridges,
      ...buildCanopyPads(grown.wood),
    ]
  }
  const area = (pads: readonly Pad[]): number =>
    pads.reduce((s, p) => s + Math.PI * p.rx * p.ry, 0)
  const centreShare = (pads: readonly Pad[]): number => {
    const xs = pads.map((p) => p.c[0])
    const minX = Math.min(...xs)
    const maxX = Math.max(...xs)
    const t1 = minX + (maxX - minX) / 3
    const t2 = maxX - (maxX - minX) / 3
    const mid = pads.filter((p) => p.c[0] >= t1 && p.c[0] <= t2)
    return area(mid) / area(pads)
  }

  it('the middle carries the mass: the centre third’s share rises substantially, the total conserved', () => {
    for (const [name, grown] of forms) {
      const before = asGrown(grown)
      const after = fullStrength(grown)
      // measured on this fixture: 23.5% → 39.3% (wide),
      // 26.2% → 43.8% (bench). The BEFORE share itself
      // rose under the centre-attach build (2026-12-03
      // 23:24 — it stood at 21.0% / 22.8% when this
      // dealing was pinned): the fan's stems now stand
      // over the middle, so the as-grown form starts
      // centre-heavier, and the dealing's rise on top of
      // it — 15.8 / 17.7 points here — is what the pins
      // below hold (≥12 points, and ≥33% after)
      expect(centreShare(before), `${name}: before`).toBeGreaterThanOrEqual(0.19)
      expect(centreShare(before), `${name}: before`).toBeLessThanOrEqual(0.27)
      expect(centreShare(after), `${name}: after`).toBeGreaterThanOrEqual(
        centreShare(before) + 0.12,
      )
      expect(centreShare(after), `${name}: after`).toBeGreaterThanOrEqual(0.33)
      // the dealing moves the record's mass; it mints none
      expect(
        Math.abs(area(after) - area(before)) / area(before),
        `${name}: total conserved`,
      ).toBeLessThan(1e-9)
      // and no centre moved doing it — the shift is size
      // and density by station, never relocation
      expect(after.map((p) => p.c), `${name}: centres unmoved`).toEqual(
        before.map((p) => p.c),
      )
    }
  })

  it('the edges go quiet, the innermost laterals fill in', () => {
    for (const [name, grown] of forms) {
      const before = asGrown(grown)
      const after = fullStrength(grown)
      const bunchesBefore = [...buildPads(elements, grown.anchors, crosses).padsByHandle.values()].flat()
      const bunchesAfter = [...grown.padsByHandle.values()].flat()
      const outer = (pads: readonly Pad[]): number =>
        area(pads.filter((p) => p.handle === 'B1-b' || p.handle === 'B1-c'))
      const inner = (pads: readonly Pad[]): number =>
        area(pads.filter((p) => p.handle === 'B1-T1' || p.handle === 'B1-T2'))
      // measured: the outermost stations' bunches fall to
      // ≈41% of their as-grown area; the innermost
      // laterals' foliage (bunches and crowns) rises ≈1.69×
      expect(outer(bunchesAfter), `${name}: outer bunches`).toBeLessThanOrEqual(
        0.5 * outer(bunchesBefore),
      )
      expect(inner(after), `${name}: inner foliage`).toBeGreaterThanOrEqual(
        1.5 * inner(before),
      )
    }
  })

  it('nothing hangs below the mains’ line — the X’d mass stands on its main', () => {
    for (const [name, grown] of forms) {
      // every full-strength pad, blocks included: sampled
      // across its width, its lower edge crosses the mains'
      // line by no more than the trunk rule's own tolerance
      // (measured worst graze on this fixture: 0.22, a
      // centre-boosted bunch's flank in the wide habit)
      for (const p of [...fullStrength(grown), ...grown.depthPads]) {
        for (let i = -10; i <= 10; i++) {
          const f = i / 10
          const x = p.c[0] + f * p.rx
          const edge = p.c[1] + p.ry * Math.sqrt(Math.max(0, 1 - f * f))
          expect(edge, `${name}: ${p.handle} below the line`).toBeLessThanOrEqual(
            lineY(x) + 0.6,
          )
        }
      }
      // the blocks themselves: still two, still bridging
      // the same pairs — but settled. The left block's area
      // halves against the derivation's unsettled block
      // over the as-grown bunches (38.0k → 19.1k wide,
      // 38.2k → 18.9k bench), and its bottom edge rests on
      // the line its centre used to straddle
      expect(grown.depthPads.length, `${name}: two blocks`).toBe(2)
      const builtRaw = buildPads(elements, grown.anchors, crosses)
      const raw = buildTrunkDepthPads(
        [...[...builtRaw.padsByHandle.values()].flat(), ...builtRaw.bridges],
        trunk.lines,
      )
      const left = grown.depthPads.find((p) => p.handle === 'B1-T1+B1-b')!
      const leftRaw = raw.find((p) => p.handle === 'B1-T1+B1-b')!
      expect(
        (Math.PI * left.rx * left.ry) / (Math.PI * leftRaw.rx * leftRaw.ry),
        `${name}: the hanging mass, halved`,
      ).toBeLessThanOrEqual(0.55)
      expect(
        Math.abs(left.c[1] + left.ry - lineY(left.c[0])),
        `${name}: bottom edge at the line`,
      ).toBeLessThanOrEqual(5)
    }
  })
})

describe('growTree — the bush’s MIDDLE dealing (founder, 2026-12-04 13:42)', () => {
  // The founder, on the corrected table render — the
  // record's own foliage only, and most of it hanging on
  // this record's side branches: "figure out a procedural
  // way to fill up the middle better. I don't care how you
  // figure it out, exactly. Most of the faux foliage you
  // still have assigned to the sides, so assign more to
  // the middle one way or the other."
  //
  // The dealing (growTree, buildBushMiddlePads in
  // growth.ts): the fan stems — the risers and diagonals,
  // real branches of the form that stood as long bare runs
  // through the middle, blossom only at their tips — now
  // carry foliage along their runs: samples walked at a
  // fixed arc spacing, clustered by the canopy's own
  // merge machinery per carrier, sized at the canopy's own
  // caps, area-weighted by centrality (the balance
  // dealing's quartic shape). The 11:42 boundary stands
  // for THIS dealing: every pad it deals hangs on a real
  // branch of the form — centre ON its own stem's wood,
  // under the stem's own handle — and nothing in it is
  // dealt on a free-floating grid. (The grid-dealt filler
  // itself returned at 14:00 as the FAUX layer — the
  // founder's named exception, assigned to the middle in
  // its own dealing, pinned in its own describe below.)
  // The record's own sets are not
  // re-dealt: the balance dealing's centres and conserved
  // total stand as pinned above; the middle's mass is
  // this dealing's addition, and the depth derivation
  // never reads it.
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
  const trunk = buildTrunk({ form: 'bush', nestedCount: elements.length })
  const fork = trunk.fork!
  const lineY = (x: number): number =>
    fork[1] - Math.tan((FORK_ELEVATION_DEG * Math.PI) / 180) * Math.abs(x - fork[0])
  const forms: Array<[string, GrownTree]> = [
    [
      'wide',
      growTree(elements, crosses, [], {
        habit: 'wide',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
    [
      'bench',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
  ]
  const area = (pads: readonly Pad[]): number =>
    pads.reduce((s, p) => s + Math.PI * p.rx * p.ry, 0)
  const centreShare = (pads: readonly Pad[]): number => {
    const xs = pads.map((p) => p.c[0])
    const minX = Math.min(...xs)
    const maxX = Math.max(...xs)
    const t1 = minX + (maxX - minX) / 3
    const t2 = maxX - (maxX - minX) / 3
    const mid = pads.filter((p) => p.c[0] >= t1 && p.c[0] <= t2)
    return area(mid) / area(pads)
  }
  const recordSets = (grown: GrownTree): Pad[] => [
    ...[...grown.padsByHandle.values()].flat(),
    ...grown.bridges,
    ...grown.canopyPads,
  ]
  const arcLen = (pts: readonly Pt[]): number => {
    let L = 0
    for (let i = 1; i < pts.length; i++)
      L += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
    return L
  }

  it('bush grows deal the middle set; tree and spec-less grows deal none', () => {
    for (const [name, grown] of forms) {
      expect(
        (grown.middlePads ?? []).length,
        `${name}: middle pads dealt`,
      ).toBeGreaterThan(0)
    }
    const tree = growTree(elements, crosses, [], {
      habit: 'bench',
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    expect(tree.middlePads ?? [], 'tree: no middle dealing').toEqual([])
    const plain = growTree(elements, crosses, [])
    expect(plain.middlePads ?? [], 'spec-less: no middle dealing').toEqual([])
  })

  it('the middle carries the mass: the centre third’s share passes half', () => {
    for (const [name, grown] of forms) {
      const before = recordSets(grown)
      const after = [...before, ...(grown.middlePads ?? [])]
      // measured on this fixture: 39.3% → 53.2% (wide),
      // 43.8% → 57.2% (bench) — the before share is the
      // balance dealing's own after, restated from its
      // describe above; the rise is the assignment's alone,
      // the record's sets being exactly as that dealing
      // left them
      expect(centreShare(before), `${name}: before`).toBeGreaterThanOrEqual(0.36)
      expect(centreShare(before), `${name}: before`).toBeLessThanOrEqual(0.46)
      expect(centreShare(after), `${name}: after`).toBeGreaterThanOrEqual(0.5)
      expect(centreShare(after), `${name}: after`).toBeGreaterThanOrEqual(
        centreShare(before) + 0.1,
      )
    }
  })

  it('every middle pad stands on its own branch’s wood, under its own handle', () => {
    for (const [name, grown] of forms) {
      const lines = branchLinesByHandle(grown.wood, grown.twigs)
      for (const p of grown.middlePads ?? []) {
        const own = lines.get(p.handle) ?? []
        expect(own.length, `${name}: ${p.handle} has a branch`).toBeGreaterThan(0)
        const d = Math.min(...own.map((L) => distToPath(p.c, L)))
        expect(d, `${name}: ${p.handle} on its branch`).toBeLessThanOrEqual(8)
      }
      // and every fan stem — the long generation-1 runs
      // the fan dealing adopted (the risers and diagonals,
      // ≥100 of arc on this fixture, where the laterals'
      // own children run ≤92) — carries the assignment:
      // pads of its own handle standing on its own line
      const stems = grown.wood.filter((w) => w.gen === 1 && arcLen(w.pts) >= 100)
      expect(stems.length, `${name}: fan stems stand`).toBeGreaterThanOrEqual(4)
      for (const s of stems) {
        const onStem = (grown.middlePads ?? []).filter(
          (p) => p.handle === s.handle && distToPath(p.c, s.pts) <= 8,
        )
        expect(
          onStem.length,
          `${name}: ${s.handle} stem carries middle pads`,
        ).toBeGreaterThanOrEqual(3)
      }
    }
  })

  it('no middle pad hangs below the mains’ line', () => {
    for (const [name, grown] of forms) {
      // the balance pin's own check, over the middle set:
      // sampled across each pad's width, its lower edge
      // crosses the mains' line by no more than the trunk
      // rule's tolerance
      for (const p of grown.middlePads ?? []) {
        for (let i = -10; i <= 10; i++) {
          const f = i / 10
          const x = p.c[0] + f * p.rx
          const edge = p.c[1] + p.ry * Math.sqrt(Math.max(0, 1 - f * f))
          expect(edge, `${name}: ${p.handle} below the line`).toBeLessThanOrEqual(
            lineY(x) + 0.6,
          )
        }
      }
    }
  })
})

describe('growTree — the bush’s FAUX foliage (founder, 2026-12-04 14:00)', () => {
  // The founder, on the middle-filled snapshot — the
  // blossom columns standing with pale gaps between
  // them, his cloud outline drawn around the central
  // canopy and the gaps alike: "Yes, but I explicitly
  // mentioned the faux foliage... fill in the gaps with
  // the faux foliage."
  //
  // "Faux foliage" is his name for the dispersed FILLER:
  // built 2026-12-03 22:12 as an even spread over the
  // whole canopy; struck 2026-12-04 11:42 under a reading
  // of that morning's correction as banning foliage no
  // record dealt; re-directed at 13:42 as an assignment
  // to be moved to the middle; and named outright at
  // 14:00. The layer stands as his NAMED EXCEPTION to
  // the 11:42 provenance rule (the record's sets stay
  // all the record's own — the provenance pin above
  // states both halves), restored in its own set with
  // the 22:12 machinery recovered and its assignment
  // inverted: dealt over the central canopy only — the
  // centre band of the field the grown wood bounds,
  // floor the mains' lines, ceiling the wood's own
  // silhouette — full at the fork's line, thinning to
  // nothing at the band's edge, and nothing beyond it:
  // the sides keep their real foliage only. The pins
  // below state the assignment on the frozen B1 record
  // in both habits, measured from the dealt pads.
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
  const trunk = buildTrunk({ form: 'bush', nestedCount: elements.length })
  const fork = trunk.fork!
  const forms: Array<[string, GrownTree]> = [
    [
      'wide',
      growTree(elements, crosses, [], {
        habit: 'wide',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
    [
      'bench',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
  ]
  const spanOf = (grown: GrownTree): { minX: number; halfSpan: number } => {
    let minX = Infinity
    let maxX = -Infinity
    for (const w of grown.wood) {
      for (const p of w.pts) {
        minX = Math.min(minX, p[0])
        maxX = Math.max(maxX, p[0])
      }
    }
    return { minX, halfSpan: (maxX - minX) / 2 }
  }
  const uOf = (grown: GrownTree, p: Pad): number =>
    Math.abs(p.c[0] - fork[0]) / spanOf(grown).halfSpan
  // the canopy field at x, as the dealing itself reads
  // it: the arm line for its floor, the wood's silhouette
  // (highest wood point within the column's band) for its
  // ceiling
  const floorY = (x: number): number => {
    const [left, right] = [trunk.lines[0], trunk.lines[1]]
    const lEnd = left[left.length - 1]
    const rEnd = right[right.length - 1]
    if (x <= fork[0]) {
      const t = Math.min(1, Math.max(0, (fork[0] - x) / Math.max(1e-6, fork[0] - lEnd[0])))
      return fork[1] + (lEnd[1] - fork[1]) * t
    }
    const t = Math.min(1, Math.max(0, (x - fork[0]) / Math.max(1e-6, rEnd[0] - fork[0])))
    return fork[1] + (rEnd[1] - fork[1]) * t
  }
  const ceilY = (grown: GrownTree, x: number): number | null => {
    let c: number | null = null
    for (const w of grown.wood) {
      for (const p of w.pts) {
        if (Math.abs(p[0] - x) <= 30) c = c === null ? p[1] : Math.min(c, p[1])
      }
    }
    return c
  }
  const insideAny = (pads: readonly Pad[], x: number, y: number): boolean =>
    pads.some((p) => ((x - p.c[0]) / p.rx) ** 2 + ((y - p.c[1]) / p.ry) ** 2 <= 1)
  const coverage = (grown: GrownTree, withFaux: boolean): number => {
    const { halfSpan } = spanOf(grown)
    const sets: Pad[] = [
      ...[...grown.padsByHandle.values()].flat(),
      ...grown.bridges,
      ...grown.canopyPads,
      ...(grown.middlePads ?? []),
      ...grown.depthPads,
      ...(withFaux ? (grown.fauxPads ?? []) : []),
    ]
    let total = 0
    let covered = 0
    for (
      let x = fork[0] - BUSH_FAUX_BAND * halfSpan;
      x <= fork[0] + BUSH_FAUX_BAND * halfSpan;
      x += 15
    ) {
      const ceil = ceilY(grown, x)
      if (ceil === null) continue
      const floor = floorY(x)
      for (let y = ceil; y <= floor; y += 15) {
        total++
        if (insideAny(sets, x, y)) covered++
      }
    }
    return covered / total
  }

  it('bush grows deal the faux set; tree and spec-less grows deal none', () => {
    for (const [name, grown] of forms) {
      expect(
        (grown.fauxPads ?? []).length,
        `${name}: faux pads dealt`,
      ).toBeGreaterThan(0)
      for (const p of grown.fauxPads ?? []) {
        expect(p.faux, `${name}: faux pad marked`).toBe(true)
      }
    }
    const tree = growTree(elements, crosses, [], {
      habit: 'bench',
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    expect(tree.fauxPads ?? [], 'tree: no faux layer').toEqual([])
    const plain = growTree(elements, crosses, [])
    expect(plain.fauxPads ?? [], 'spec-less: no faux layer').toEqual([])
  })

  it('the assignment spans the centre band and thins toward its edges — the sides take none', () => {
    for (const [name, grown] of forms) {
      const faux = grown.fauxPads ?? []
      const us = faux.map((p) => uOf(grown, p))
      // nothing beyond the band the dealing names
      expect(Math.max(...us), `${name}: reach within the band`).toBeLessThanOrEqual(
        BUSH_FAUX_BAND,
      )
      // and the fill genuinely spans the band — it is not
      // a knot at the fork's line (measured: reach ≈0.51
      // of the half-span in both habits)
      expect(Math.max(...us), `${name}: the fill spans the band`).toBeGreaterThanOrEqual(0.4)
      // density per unit width in the band's inner half
      // against its outer half: the assignment leans into
      // the middle (measured ≈3.6 in both habits)
      const inner = us.filter((u) => u <= BUSH_FAUX_BAND / 2).length
      const outer = us.filter((u) => u > BUSH_FAUX_BAND / 2).length
      expect(outer, `${name}: the outer half still takes some`).toBeGreaterThan(0)
      expect(
        inner / outer,
        `${name}: centre-weighted density`,
      ).toBeGreaterThanOrEqual(2.5)
    }
  })

  it('the gaps inside the outline close: sampled coverage of the central field passes 0.93', () => {
    for (const [name, grown] of forms) {
      // measured on this fixture: 0.810 → 0.956 (bench),
      // 0.840 → 0.968 (wide) — the sampled points are the
      // central field his outline draws (the band, floor
      // to ceiling); the fill's own rise is the second pin
      const before = coverage(grown, false)
      const after = coverage(grown, true)
      expect(before, `${name}: the gaps stand before`).toBeLessThanOrEqual(0.9)
      expect(after, `${name}: the field reads continuous`).toBeGreaterThanOrEqual(0.93)
      expect(after - before, `${name}: the fill’s own rise`).toBeGreaterThanOrEqual(0.1)
    }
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

  it('the bush takes no COVERAGE dealing — its pads are the as-grown ones at the BALANCE dealing’s weights, its blocks the derivation’s, settled', () => {
    // The bush is never coverage-dealt (coverageDealt stays
    // false, and no pad slides along a branch). Since the
    // balance dealing (founder, 2026-12-03 22:42 — its own
    // describe below) its full-strength sets are the as-grown
    // ones re-weighted toward the middle, centres unmoved;
    // its depth blocks are the trunk derivation's over the
    // BALANCED bunches, settled onto the mains. Both facts
    // are pinned here as exact composite constructions over
    // the as-grown parts, the same idiom as the tree's
    // composite pin above.
    const bush = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    expect(bush.coverageDealt).toBe(false)
    const built = buildPads(elements, bush.anchors, crosses)
    const trunk = buildTrunk({ form: 'bush', nestedCount: elements.length })
    const bal = balanceBushPads(
      built.padsByHandle,
      built.bridges,
      buildCanopyPads(bush.wood),
      trunk.fork![0],
    )
    expect(JSON.stringify([...bush.padsByHandle.values()])).toBe(
      JSON.stringify([...bal.padsByHandle.values()]),
    )
    expect(JSON.stringify(bush.canopyPads)).toBe(JSON.stringify(bal.canopyPads))
    expect(JSON.stringify(bush.bridges)).toBe(JSON.stringify(bal.bridges))
    const bunches = [...[...bush.padsByHandle.values()].flat(), ...bush.bridges]
    expect(JSON.stringify(bush.depthPads)).toBe(
      JSON.stringify(
        settleBushDepthPads(
          buildTrunkDepthPads(bunches, trunk.lines),
          trunk,
          bal.weights,
        ),
      ),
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
  //     bush, wide habit as grown: anchor 7.05, canopy 7.04;
  //     bush, bench habit as grown: anchor 3.60, canopy 7.56.
  //     The bound is 8. (The dealing this replaced put the
  //     worst B1 pad 221.6 units from its own branch.)
  // (2) no pad's centre sits below the lowest point of its
  //     own branch, and none sits in the pot zone (centre
  //     height under the dealing's floor, 24): the lowest
  //     branch-pad centres on B1 stand at 78.8 on the tree
  //     and ≈136 on the bush in either habit — against two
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
  //     nearest-own-tip distance are 9.10 (tree), 13.45
  //     (bush, wide habit), 10.76 (bush, bench habit),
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
  // Cluster counts on B1: 17 (tree), 27 (bush, wide), 24
  // (bush, bench) — against 10 / 9 / 9 along-branch pads:
  // the tips are more numerous than the samples were,
  // because every branch end now speaks. (The wide bush
  // counted 18 before the fork-keyed rebuild and 16 after
  // it: the new dealing and the stronger end-fork turn
  // stood two of its tip pairs close enough to merge into
  // one cluster each. The riser build (2026-12-03 21:36)
  // raised the bush counts again — each riser is a branch
  // end of its own, and its forks' ends speak too — and
  // the diagonal build (2026-12-03 22:12) raised them once
  // more, 24 → 27 and 22 → 24: each diagonal is likewise
  // a branch end, with its own forks' ends. The
  // centre-attach build (2026-12-03 23:24) raised them
  // again, 27 → 28 and 24 → 27: the fan re-dealt the
  // stems, and their forks' tips land at new merge
  // distances — a few ends that shared a cluster now
  // stand far enough apart to speak separately. The count is
  // a fixture measurement, not a rule; the rules are the
  // distance pins below, which hold on every form — their
  // measured maxima above are unchanged by the risers.)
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
      28,
    ],
    [
      'bush, bench habit',
      growTree(elements, crosses, [], {
        habit: 'bench',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
      27,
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
