/**
 * The Bench growth grammar — a faithful TypeScript port of the
 * canonical machinery:
 *
 * - growth_demo3.py: PARAMS, catmull-rom trunk + trunk_point, grow(),
 *   grow_forest(), cluster_pads(), build_pads(), pad_tints() with
 *   seat_tint() over stills_v2's TINTS.
 * - stills_v2.py: chaikin(), resample(), sweep_polygon().
 *
 * Geometry is a pure function of (elements, seeds): the same element
 * table the Python harness deals from the frozen fixture grows the
 * identical polylines here — proven point-for-point in growth.test.ts
 * against growthHarness.py's dump. Painting (paint.ts) consumes this
 * geometry; widths/heights the founder's §9 strand-weight rule deals
 * are applied at paint time so the grown model stays canonical.
 *
 * The demo's held voids belong to its passage data. The fixture and
 * the product record no voids, so VOID_LIST is empty; the void forces
 * inside grow() are ported and simply never trigger.
 */
import { PythonRandom, seedRng } from './rng'
import { seatRgb, type SeatId } from '../council/colors'

export type Pt = [number, number]
export type GeometryRegister = 'ink' | 'wire' | 'pencil'

export interface BenchElement {
  handle: string
  register: GeometryRegister
  /** 1 = grows to the right (east), -1 = to the left. */
  side: 1 | -1
  /** Station along the trunk, arc fraction 0..1 (dealt, see benchLogic). */
  tGrow: number
  /** Dealt elevation before grow_forest's 12..44 clamp. */
  elev: number
  /** Dealt length before the register's len_scale. */
  lenOld: number
  /** Cherry tint family index (stills_v2 TINTS), 0..4. */
  sprite: number
}

export interface WoodEntry {
  pts: Pt[]
  wRoot: number
  wTip: number
  gen: 0 | 1 | 2
  handle: string
  register: GeometryRegister
}

export interface Pad {
  c: Pt
  handle: string
  rx: number
  ry: number
  n: number
  reach?: boolean
  pair?: [string, string]
  /** Depth pads only (buildDepthPads): the handles of the two
   *  bunches this block interpolates between — provenance for the
   *  painters' composition filters, never a style input. */
  depthFrom?: [string, string]
  /** Faux pads only (buildBushFauxPads): the founder's FAUX
   *  foliage — his name for the layer (clarified 2026-12-04
   *  14:00): dispersed filler dealt procedurally over the
   *  central canopy, standing behind everything at full
   *  strength — background foliage (founder correction,
   *  2026-12-04 14:42: the 15% treatment belongs to the
   *  system-tied front foliage alone). The layer is the
   *  founder's named exception to the data-tied rule: it
   *  carries no record and encodes no dimension — it is
   *  fill, and the painters treat it as its own layer. */
  faux?: boolean
}

export interface Twig {
  p0: Pt
  p1: Pt
  handle: string
}

/**
 * A RECORD twig — the corrected Bench grammar's third level
 * (founder, 2026-11-24): a tree is an initiative, its branches are
 * the initiative's projects, and TASKS branch off their project's
 * branch as twigs. A twig spec names the task (handle), the branch
 * it grows from (parentHandle — null grows from the trunk itself,
 * which is how a loose project's own tree carries its tasks), and
 * its dealt station/length. The port grows it with grow() at
 * generation 2 — the machinery's own finest vocabulary (thinnest
 * wood, its own fan twigs and anchors) — so a record twig is
 * visually subordinate to its branch by construction, and its
 * foliage anchors accrue under the TASK's handle, which is where
 * the §7 evidence lives (origin provenance is a task field).
 */
export interface BenchTwigSpec {
  handle: string
  parentHandle: string | null
  register: GeometryRegister
  /** Station along the parent (branch primary, or the trunk when
   *  parentHandle is null), arc fraction 0..1 — dealt, see benchLogic. */
  station: number
  /** Fork side off the parent's direction of growth. */
  fork: 1 | -1
  /** Dealt length before the register's len_scale. */
  lenOld: number
  sprite: number
}

export interface RecordTwig {
  pts: Pt[]
  handle: string
  parentHandle: string | null
  register: GeometryRegister
}

export interface GrownTree {
  primaries: Map<string, Pt[]>
  wood: WoodEntry[]
  twigs: Twig[]
  recordTwigs: RecordTwig[]
  anchors: Map<string, Pt[]>
  padsByHandle: Map<string, Pad[]>
  /** Canopy pads (Ruling 3, 2026-12-02): foliage coverage derived
   *  from the developed WOOD itself — sampled along generation-1/2
   *  polylines — so canopy extent is a function of structural
   *  development. A pure, deterministic function of the grown wood;
   *  no record, score or discussion input. */
  canopyPads: Pad[]
  /** Middle pads (founder, 2026-12-04 13:42 — the MIDDLE
   *  dealing, buildBushMiddlePads): foliage assigned
   *  procedurally along the bush's FAN STEMS — the risers
   *  and diagonals, real branches of the form whose long
   *  bare runs cross the middle — under the stems' own
   *  handles, centres on the stems' own wood. Bush-form
   *  grows only; every other grow carries none. Like the
   *  depth pads they stand outside foliageCoverage: the
   *  coverage metric stays the record-derived sets' own. */
  middlePads?: Pad[]
  /** The bush's FAUX foliage (founder's name for the layer,
   *  clarified 2026-12-04 14:00; buildBushFauxPads):
   *  dispersed filler dealt procedurally over the CENTRAL
   *  canopy — the centre band of the canopy field the grown
   *  wood bounds — filling the gaps between the record
   *  foliage's columns so the middle reads continuous, and
   *  thinning to nothing toward the sides. Bush-form grows
   *  only; every other grow carries none. The founder's
   *  named exception to the 2026-12-04 11:42 data-tied
   *  rule: the record's sets stay all the record's own —
   *  this layer is fill, dealt in its own set, and like
   *  the depth pads it stands outside foliageCoverage. */
  fauxPads?: Pad[]
  bridges: Pad[]
  /** Depth pads (founder, 2026-12-03; placement corrected
   *  2026-12-03): interpolated foliage blocks derived ONLY from
   *  the bunch geometry above and the trunk's own lines
   *  (buildTrunkDepthPads) — pure rendering depth. They carry no
   *  record, encode no dimension, and are excluded from
   *  foliageCoverage: coverage stays a function of the structure.
   *  Each block stands ON the trunk's line, in the vertical gap
   *  between the most immediate layers along the trunk, and
   *  OCCUPIES that gap: on each axis it spans the layers'
   *  facing edges and reaches halfway into the foliage on
   *  either side — never at a free midpoint between group
   *  centres, where blocks walled up beside the trunk or
   *  floated off it. A BUSH grow's blocks are settled onto
   *  their mains after the derivation (the balance dealing,
   *  2026-12-03 22:42 — settleBushDepthPads): the mains are
   *  the bush canopy's floor, and no block hangs below them. */
  depthPads: Pad[]
  /** The Bench/table set: the same trunk-anchored derivation
   *  as depthPads (one placement rule for the whole form, read
   *  by paintScene under this name since the pairing era). The
   *  Bench paints it behind the trunk and wood, so the layers
   *  read stacked with depth between them. */
  depthPadsVertical: Pad[]
  trunkPath: Pt[]
  /** The bush trunk's right arm (TrunkSpec form 'bush'): painted
   *  as a second trunk stroke from the fork. The main trunkPath
   *  carries stem + left arm. Absent for tree trunks. */
  trunkArm?: Pt[]
  /** True when this grow took the coverage dealing (a
   *  bench-habit TREE-form grow — see dealCoveragePads): the
   *  foliage was re-dealt over twice the vertical range at the
   *  mass factor. The painters key the blend's rendering
   *  rebalance (TREE_FOLIAGE_DENSITY in paint.ts) on it, so
   *  the thinning follows the dealing's own scope exactly —
   *  bush, wide-habit and spec-less grows carry false. */
  coverageDealt?: boolean
}

/**
 * Golden-ratio geometry (Consolidation Ruling 3, 2026-12-02: "Integrate
 * the existing Living Tree golden-ratio mathematics rather than inventing
 * new geometry").
 *
 * The mathematics source is the Living Tree line: the generators in
 * `~/workspace/rendering-test-assets/gen-*.js` / `derived/model-*.json`
 * and their in-repo descendant `living-tree/LivingTree.tsx`, whose
 * recursive `place()` divides length AND width by PHI at every level
 * (`len / PHI`, `w / PHI`, PHI = 1.618). The Bench grammar's
 * generation step spans the equivalent of two of those recursion
 * levels (a secondary plus the fan it carries), so the dealt
 * child/parent length ratio is 1/PHI² = 0.381966… — replacing the
 * previous ad-hoc 0.38 / 0.40 pair with the exact φ-derived value.
 * The Python harness (growthHarness.py) applies the same PARAMS
 * override to the canonical machinery, so TS↔Python parity is proven
 * against THIS dealing; the upstream demo's own default ratio
 * (0.38, 0.40) is the one named divergence, documented in the harness.
 */
export const PHI = 1.618033988749895
export const INV_PHI = 1 / PHI
export const INV_PHI_SQ = INV_PHI * INV_PHI

export const PARAMS = {
  generations: 3,
  ratio: [INV_PHI_SQ, INV_PHI_SQ] as const,
  spread: [20.0, 21.0] as const,
  lift: [0.03, 0.028, 0.045] as const,
  jitter: [1.3, 1.7, 2.2] as const,
  wireBend: 30.0,
  padSpacing: { ink: 7.6, wire: 9.6, pencil: 12.5 } as Record<GeometryRegister, number>,
  woodW: { ink: 5.4, wire: 4.4, pencil: 3.8 } as Record<GeometryRegister, number>,
  lenScale: { ink: 1.04, wire: 0.97, pencil: 0.9 } as Record<GeometryRegister, number>,
  globalLen: 1.0,
  padMerge: 30.0,
}

/* ------------------------------------------------------------------ */
/* Geometry helpers (stills_v2)                                        */
/* ------------------------------------------------------------------ */

export function chaikin(points: readonly Pt[], iterations: number): Pt[] {
  let p: Pt[] = points.map(([x, y]) => [x, y])
  for (let it = 0; it < iterations; it++) {
    const out: Pt[] = [p[0]]
    for (let i = 0; i < p.length - 1; i++) {
      const [x0, y0] = p[i]
      const [x1, y1] = p[i + 1]
      out.push([0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1])
      out.push([0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1])
    }
    out.push(p[p.length - 1])
    p = out
  }
  return p
}

export function resample(path: readonly Pt[], step = 2.0): Pt[] {
  const out: Pt[] = [path[0]]
  let acc = 0.0
  let prev = path[0]
  for (let ci = 1; ci < path.length; ci++) {
    const cur = path[ci]
    const seg = Math.hypot(cur[0] - prev[0], cur[1] - prev[1])
    let t = step - acc
    while (t < seg) {
      const a = t / seg
      out.push([prev[0] + (cur[0] - prev[0]) * a, prev[1] + (cur[1] - prev[1]) * a])
      t += step
    }
    acc = seg ? (acc + seg) % step : acc
    prev = cur
  }
  const last = path[path.length - 1]
  const tail = out[out.length - 1]
  if (tail[0] !== last[0] || tail[1] !== last[1]) out.push(last)
  return out
}

export function sweepPolygon(
  path: readonly Pt[],
  wRoot: number,
  wTip: number,
  flare = 0.0,
): { polygon: Pt[]; widths: number[] } {
  const n = path.length
  const left: Pt[] = []
  const right: Pt[] = []
  const widths: number[] = []
  for (let i = 0; i < n; i++) {
    const [x, y] = path[i]
    const t = n > 1 ? i / (n - 1) : 0.0
    let w = wRoot + (wTip - wRoot) * t ** 0.85
    if (flare) w *= 1.0 + flare * Math.exp(-t * 9.0)
    widths.push(w)
    let dx: number, dy: number
    if (i === 0) {
      dx = path[1][0] - x
      dy = path[1][1] - y
    } else if (i === n - 1) {
      dx = x - path[i - 1][0]
      dy = y - path[i - 1][1]
    } else {
      dx = path[i + 1][0] - path[i - 1][0]
      dy = path[i + 1][1] - path[i - 1][1]
    }
    const L = Math.hypot(dx, dy) || 1.0
    const nx = -dy / L
    const ny = dx / L
    left.push([x + nx * w, y + ny * w])
    right.push([x - nx * w, y - ny * w])
  }
  return { polygon: [...left, ...right.reverse()], widths }
}

/* ------------------------------------------------------------------ */
/* Trunk (growth_demo3)                                                */
/* ------------------------------------------------------------------ */

export const TRUNK_CTRL: Pt[] = [
  [396, 548],
  [377, 488],
  [363, 428],
  [377, 372],
  [400, 318],
  [413, 262],
  [401, 208],
  [412, 160],
  [424, 124],
]

export function catmullRom(ctrl: readonly Pt[], samplesPerSeg = 14): Pt[] {
  const pts: Pt[] = []
  const ext: Pt[] = [ctrl[0], ...ctrl, ctrl[ctrl.length - 1]]
  for (let i = 0; i < ext.length - 3; i++) {
    const [p0, p1, p2, p3] = [ext[i], ext[i + 1], ext[i + 2], ext[i + 3]]
    for (let j = 0; j < samplesPerSeg; j++) {
      const t = j / samplesPerSeg
      const t2 = t * t
      const t3 = t2 * t
      const point: Pt = [0, 0]
      for (let k = 0; k < 2; k++) {
        point[k] =
          0.5 *
          (2 * p1[k] +
            (-p0[k] + p2[k]) * t +
            (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 +
            (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)
      }
      pts.push(point)
    }
  }
  pts.push(ctrl[ctrl.length - 1])
  return pts
}

export const TRUNK_PATH: Pt[] = resample(catmullRom(TRUNK_CTRL), 2.0)
const TRUNK_CUM: number[] = [0.0]
for (let i = 1; i < TRUNK_PATH.length; i++) {
  TRUNK_CUM.push(
    TRUNK_CUM[i - 1] + Math.hypot(TRUNK_PATH[i][0] - TRUNK_PATH[i - 1][0], TRUNK_PATH[i][1] - TRUNK_PATH[i - 1][1]),
  )
}
export const TRUNK_LEN = TRUNK_CUM[TRUNK_CUM.length - 1]

/** np.searchsorted (side='left'): first index whose value >= target. */
function searchsorted(sorted: readonly number[], target: number): number {
  let lo = 0
  let hi = sorted.length
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (sorted[mid] < target) lo = mid + 1
    else hi = mid
  }
  return lo
}

/** Point + unit tangent at arc fraction t of the trunk. */
export function trunkPoint(t: number): { point: Pt; tangent: Pt } {
  const target = t * TRUNK_LEN
  let i = searchsorted(TRUNK_CUM, target)
  i = Math.max(1, Math.min(i, TRUNK_PATH.length - 1))
  const seg = TRUNK_CUM[i] - TRUNK_CUM[i - 1] || 1.0
  const a = (target - TRUNK_CUM[i - 1]) / seg
  const x = TRUNK_PATH[i - 1][0] + (TRUNK_PATH[i][0] - TRUNK_PATH[i - 1][0]) * a
  const y = TRUNK_PATH[i - 1][1] + (TRUNK_PATH[i][1] - TRUNK_PATH[i - 1][1]) * a
  const dx = TRUNK_PATH[i][0] - TRUNK_PATH[i - 1][0]
  const dy = TRUNK_PATH[i][1] - TRUNK_PATH[i - 1][1]
  const L = Math.hypot(dx, dy) || 1.0
  return { point: [x, y], tangent: [dx / L, dy / L] }
}

/** Point + unit tangent at arc fraction t of an arbitrary polyline
 *  — trunkPoint's deal, for a branch's primary path. */
export function pointAlongPath(
  pts: readonly Pt[],
  t: number,
): { point: Pt; tangent: Pt } {
  const cum: number[] = [0.0]
  for (let i = 1; i < pts.length; i++) {
    cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
  }
  const total = cum[cum.length - 1] || 1.0
  const target = Math.max(0.0, Math.min(1.0, t)) * total
  let i = searchsorted(cum, target)
  i = Math.max(1, Math.min(i, pts.length - 1))
  const seg = cum[i] - cum[i - 1] || 1.0
  const a = (target - cum[i - 1]) / seg
  const x = pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * a
  const y = pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * a
  const dx = pts[i][0] - pts[i - 1][0]
  const dy = pts[i][1] - pts[i - 1][1]
  const L = Math.hypot(dx, dy) || 1.0
  return { point: [x, y], tangent: [dx / L, dy / L] }
}

/* ------------------------------------------------------------------ */
/* Trunk determination (founder ruling, 2026-12-03)                    */
/* ------------------------------------------------------------------ */

/**
 * The trunk is DATA-DRIVEN (founder ruling, 2026-12-03): its form
 * and height come from the record the growth consumes — never from
 * an invented number. The caller (benchLogic's tree builders, the
 * one place the hierarchy is on the record) deals the spec:
 *
 * - form 'tree' — an initiative-level form. nestedCount = how many
 *   PROJECTS nest under the initiative. The trunk keeps its
 *   S-curve character; only its height scales with the count.
 * - form 'bush' — a project-level form. nestedCount = how many
 *   TASKS nest under the project (the top-level tasks the growth
 *   deals). The S-curve becomes a Y almost immediately: a short
 *   stem forks into two arms, and the branches grow UP from the
 *   arms.
 *
 * No spec → the canonical trunk (TRUNK_PATH) exactly: the frozen
 * harness fixture grows spec-less, and idea/task roots — neither
 * level the ruling names — keep the canonical trunk as well.
 */
export interface TrunkSpec {
  form: 'tree' | 'bush'
  nestedCount: number
}

/**
 * The count → height calibration, in the engine's golden-ratio
 * language. The trunk's vertical extent (base to tip, canonical
 * 424 units) scales by
 *
 *   s(n) = 1/φ² + (φ − 2/φ²) · (1 − φ^(−n))
 *
 * - n = 0 → s = 1/φ² ≈ 0.382: a viable YOUNG form, never nothing.
 * - Each further nested record adds a φ-diminishing share of the
 *   remaining growth: s(1) ≈ 0.708, s(2) ≈ 0.910, s(3) ≈ 1.036,
 *   s(6) ≈ 1.193.
 * - Bounded: s → φ − 1/φ² ≈ 1.236 as n → ∞, an extent of ≈524 —
 *   the tip stays inside the 676-tall composition (base 548, tip
 *   ≈24) no matter how large the count grows. Monotonic in n.
 */
export function trunkHeightScale(nestedCount: number): number {
  const n = Math.max(0, Math.floor(nestedCount))
  const sMin = INV_PHI_SQ
  const sMax = PHI - INV_PHI_SQ
  return sMin + (sMax - sMin) * (1 - Math.pow(INV_PHI, n))
}

const TRUNK_BASE: Pt = TRUNK_CTRL[0]
/** The canonical trunk's vertical extent, base to tip. */
const TRUNK_EXTENT_PX = TRUNK_BASE[1] - TRUNK_CTRL[TRUNK_CTRL.length - 1][1]

/** The bush's fork split — the MAINS' ELEVATION off the
 *  ground (founder's fork-angles annotation, 2026-12-03
 *  19:21, drawn on the bush itself, correcting the
 *  near-vertical reading of the 15:50–15:56 synthesis):
 *  the stock forks almost immediately into LEFT and
 *  RIGHT MAINS, and each main leaves the fork at 15°
 *  ELEVATION — 15° above the GROUND (the horizontal),
 *  which is 75° off TRUE VERTICAL, the perpendicular to
 *  the ground, measured absolutely, never against the
 *  trunk's local direction. The three angles around the
 *  fork, stated plainly and in the founder's convention
 *  alike (his convention sketch, 2026-12-03 19:14:
 *  angles at a joint are measured on the UNDERSIDE,
 *  against the straight 180° line, between the branch
 *  LINES — the obtuse angle, 180° less the acute
 *  deviation):
 *
 *  - the OPENING between the mains across the top: 150°;
 *  - between each main and the downward stock: ≈105°
 *    (his annotation writes ~105 on both sides of the
 *    stock);
 *  - 105° + 105° + 150° = 360° around the fork.
 *
 *  The trap this constant's history teaches: "150°
 *  between the mains' lines" in the underside-obtuse
 *  measure is ALSO true of the rejected configuration
 *  (mains 15° off vertical — a 30° opening across the
 *  top, 165° main-to-stock), so that measure alone does
 *  not discriminate between the two forks. The
 *  discriminating measures are the OPENING across the
 *  top (150°, not 30°) and the main-to-stock angle
 *  (≈105°, not 165°); the pins in trunkForm.test.ts
 *  state all three on the painted wood.
 *
 *  The whole branch system keys off these mains:
 *  growTree deals every lateral's direction as an
 *  offset from the main that carries it, so this
 *  constant is the one angle the bush's wood answers
 *  to. The branches of the founder's drawing fork UP
 *  off the shallow mains — each lateral rises from its
 *  carrying main toward the vertical — forking again
 *  toward their ends. The mains are LONG besides: at
 *  the golden stem fraction below, an arm's reach from
 *  the fork is φ³ − 1 ≈ 3.24× the stock's length below
 *  the fork. */
export const FORK_ELEVATION_DEG = 15
const FORK_ELEVATION_RAD = (FORK_ELEVATION_DEG * Math.PI) / 180
/** The fork sits at 1/φ³ ≈ 0.236 of the bush's trunk extent —
 *  the S becomes a Y almost immediately. */
const BUSH_STEM_FRACTION = INV_PHI * INV_PHI * INV_PHI
/** The bush spends a golden step of stature on its fork: its
 *  trunk extent is the tree's extent at the same count × 1/φ, so
 *  at equal data the bush stands lower and spreads. */
const BUSH_EXTENT_FRACTION = INV_PHI

/** A built trunk: the painted paths plus the station lookup the
 *  growth deals branch and twig starts from. */
export interface TrunkForm {
  form: 'tree' | 'bush'
  /** The painted trunk path (tree: the S-curve; bush: stem + left
   *  arm as one continuous stroke). */
  path: Pt[]
  /** The bush's right arm, painted as a second trunk stroke from
   *  the fork. Absent for trees. */
  arm?: Pt[]
  /** The bush's fork point. Absent for trees. */
  fork?: Pt
  /** Point + tangent at station t for the given side. Tree: the
   *  one trunk (side ignored). Bush: that side's ARM — branches
   *  and trunk twigs grow up from the fork arms, never the stem. */
  pointAt(t: number, side: number): { point: Pt; tangent: Pt }
  /** The trunk's full base-to-tip lines, one per leader: the
   *  tree's single S-curve; the bush's stem+left-arm and
   *  stem+right-arm. The depth-pad derivation anchors its blocks
   *  to these lines (buildTrunkDepthPads): a block stands ON its
   *  line, in the vertical gap between the layers along it. */
  lines: Pt[][]
}

export function buildTrunk(spec?: TrunkSpec): TrunkForm {
  if (!spec) {
    return {
      form: 'tree',
      path: TRUNK_PATH,
      pointAt: (t) => trunkPoint(t),
      lines: [TRUNK_PATH],
    }
  }
  const s = trunkHeightScale(spec.nestedCount)
  if (spec.form === 'tree') {
    // The S-curve, its height scaled about the base: the control
    // points' heights scale, their sway does not — same character,
    // data-driven stature. (Catmull-Rom is linear in the control
    // points, so at s = 1 this is the canonical path exactly.)
    const ctrl = TRUNK_CTRL.map(
      ([x, y]) => [x, TRUNK_BASE[1] - (TRUNK_BASE[1] - y) * s] as Pt,
    )
    const path = resample(catmullRom(ctrl), 2.0)
    return { form: 'tree', path, pointAt: (t) => pointAlongPath(path, t), lines: [path] }
  }
  // Bush: the Y. A short straight stem from the base to the fork,
  // then the two MAINS leaving the fork as straight lines at
  // FORK_ELEVATION_DEG above the ground — 75° off true
  // vertical (see the constant) — the mains are the bush's
  // main stock, the structure the whole form reads by: a
  // wide, low fork whose opening across the top is 150°,
  // the laterals forking up off the mains. The mains are
  // not bowed: a bow spends the split's budget on curve the
  // founder never asked for — an earlier bowed build's
  // measured local angle drifted past its nominal.
  const extent = TRUNK_EXTENT_PX * s * BUSH_EXTENT_FRACTION
  const stemLen = extent * BUSH_STEM_FRACTION
  const fork: Pt = [TRUNK_BASE[0], TRUNK_BASE[1] - stemLen]
  const armLen = extent - stemLen
  const run = Math.cos(FORK_ELEVATION_RAD)
  const rise = Math.sin(FORK_ELEVATION_RAD)
  const armPath = (side: 1 | -1): Pt[] => {
    const dir: Pt = [side * run, -rise]
    const mid: Pt = [fork[0] + dir[0] * armLen * 0.5, fork[1] + dir[1] * armLen * 0.5]
    const tip: Pt = [fork[0] + dir[0] * armLen, fork[1] + dir[1] * armLen]
    return resample(catmullRom([fork, mid, tip]), 2.0)
  }
  const leftArm = armPath(-1)
  const rightArm = armPath(1)
  const stem: Pt[] = []
  const steps = Math.max(2, Math.ceil(stemLen / 2))
  for (let i = 0; i <= steps; i++) {
    stem.push([TRUNK_BASE[0], TRUNK_BASE[1] - (stemLen * i) / steps])
  }
  return {
    form: 'bush',
    path: [...stem, ...leftArm.slice(1)],
    arm: rightArm,
    fork,
    pointAt: (t, side) => pointAlongPath(side > 0 ? rightArm : leftArm, t),
    lines: [
      [...stem, ...leftArm.slice(1)],
      [...stem, ...rightArm.slice(1)],
    ],
  }
}

/* ------------------------------------------------------------------ */
/* Voids — none are dealt from the fixture or the product record.      */
/* ------------------------------------------------------------------ */

export interface VoidCircle {
  handle: string
  c: Pt
  r: number
}
export const VOID_LIST: VoidCircle[] = []

export function inVoid(x: number, y: number, pad = 1.0): VoidCircle | null {
  for (const v of VOID_LIST) {
    if (Math.hypot(x - v.c[0], y - v.c[1]) < v.r * pad) return v
  }
  return null
}

/* ------------------------------------------------------------------ */
/* grow() — the grammar itself                                         */
/* ------------------------------------------------------------------ */

function dir(phiDeg: number): Pt {
  const r = (phiDeg * Math.PI) / 180
  return [Math.cos(r), -Math.sin(r)]
}

/** Python 3 round(): half-to-even, as int(round(x)) in the machinery. */
function pyRound(x: number): number {
  const f = Math.floor(x)
  const diff = x - f
  if (diff < 0.5) return f
  if (diff > 0.5) return f + 1
  return f % 2 === 0 ? f : f + 1
}

function linspace(start: number, stop: number, num: number): number[] {
  if (num === 1) return [start]
  const out: number[] = []
  const step = (stop - start) / (num - 1)
  for (let i = 0; i < num; i++) out.push(start + step * i)
  out[num - 1] = stop
  return out
}

interface GrowCollector {
  wood: WoodEntry[]
  twigs: Twig[]
  anchors: Map<string, Pt[]>
}

type GrowParams = Omit<typeof PARAMS, 'spread' | 'lift' | 'ratio'> & {
  ratio: readonly [number, number]
  spread: readonly [number, number]
  lift: readonly [number, number, number]
  /** The direction (in grow()'s phi measure) a generation-0
   *  branch's lift eases toward, its wire bend bows away from,
   *  and its child dealing's small pull aims at. 90 — straight
   *  up — for every grow but a bush's laterals: theirs is the
   *  REST direction growTree deals per element, an offset from
   *  the main that carries them (see the dealing in growTree),
   *  so the bush's whole branch system hangs off the fork
   *  geometry. Generation-1/2 branches always ease toward 90:
   *  the end forks turning UP to vertical is the drawing's own
   *  behaviour, and their starts are already offsets from
   *  their parent's run, so the fork's geometry reaches them
   *  through the wood itself. */
  liftTarget?: number
}

/** The wide habit (ruled form §10.8: bushes grow WIDE instead of
 *  tall): the same grammar with a wider fork spread (×φ) and a
 *  weakened pull to vertical (×1/φ²), so a branch grown for a
 *  portrait spreads sideways. Used ONLY by the branch-portrait
 *  composition — the Bench tree itself always grows with PARAMS. */
export const WIDE_PARAMS: GrowParams = {
  ...PARAMS,
  spread: [PARAMS.spread[0] * PHI, PARAMS.spread[1] * PHI] as const,
  lift: [
    PARAMS.lift[0] * INV_PHI_SQ,
    PARAMS.lift[1] * INV_PHI_SQ,
    PARAMS.lift[2] * INV_PHI_SQ,
  ] as const,
}

/** The bush's LATERAL lift RATES (founder correction,
 *  2026-12-03 15:19–15:21 — the riser construction REFUTED;
 *  structure settled by the synthesis of 15:50–15:56; the
 *  branch system keyed to the fork by the rebuild of
 *  2026-12-03 evening, after the diagnosis found two
 *  unrelated skeletons; the fork angle itself settled by
 *  the founder's fork-angles annotation, 2026-12-03
 *  19:21): the bush's element branches are
 *  LATERALS forking off the two mains (the trunk arms at
 *  FORK_ELEVATION_DEG of elevation — the bush's main
 *  stock, spanning wide and low: a 150° opening between
 *  the mains across the top, ≈105° between each main
 *  and the stock). The laterals are the drawing's rising
 *  family: from their stations on the mains they fork UP
 *  off the main toward the vertical, forking again
 *  toward their ends, the end forks turning UPWARD.
 *
 *  These are RATES, not angles: the fraction of the
 *  remaining distance to the branch's target direction
 *  that each step's lift closes. The target itself is no
 *  longer an absolute angle universe — growTree deals each
 *  lateral's start AND rest directions as offsets from the
 *  main that carries it (GrowParams.liftTarget), so the
 *  fork geometry propagates through the whole branch
 *  system: change the mains and every lateral's dealing
 *  moves with them. What these rates still own is the
 *  SHAPE of the turn: the gentle generation-0 rate (0.1)
 *  draws a lateral in toward its rest direction along its
 *  run; the generation-1 rate (0.26, against the grammar's
 *  0.028) turns the END FORKS upward to vertical — every
 *  B1 generation-1 branch's tip direction is more vertical
 *  than the chord of the lateral carrying it. (At 0.19 the
 *  turn fell short for exactly one wide-habit fork — the
 *  cross-pulled B1-T3's widest child ended 2.3° LESS
 *  vertical than its carrier's chord; the fork-keyed
 *  dealing had drawn that carrier in to 33.4° off
 *  vertical, and the fork's tip must still out-turn it.
 *  0.26 — the generation-2 rate — restores the margin on
 *  every fork in both habits.) growTree
 *  substitutes the rates whenever the trunk form is
 *  'bush', over whichever habit's parameters the grow
 *  otherwise takes; a tree's growth never takes them —
 *  its branch behaviour is unchanged. The bush's width
 *  comes from the mains' own shallow span and from the
 *  laterals rising off them toward their tips. */
export const BUSH_LIFT: readonly [number, number, number] = [0.1, 0.26, 0.26]

/** The bush's wire bend RATE, at one golden step (×1/φ²):
 *  a wire-register lateral on a bush still bends — the wire
 *  is its character — but gently, so the branch bows inside
 *  the fan of laterals instead of drooping out of it. The
 *  bend pushes AWAY from the branch's own rest direction
 *  (its fork-derived target, above) through its middle
 *  run — never away from an absolute vertical it no longer
 *  answers to. At the full canonical strength the bend
 *  took a wire lateral's middle steps past horizontal —
 *  a drooping bow, not the drawing's diagonal; at ×1/φ²
 *  the bow stays inside the fan and the tip turns back
 *  toward the rest direction. */
export const BUSH_WIRE_BEND = PARAMS.wireBend * INV_PHI_SQ

/** The bush's RISERS (founder's riser annotation, 2026-12-03
 *  21:36 — red lines drawn on the fork-corrected render):
 *  TALL near-vertical stems rising from the fork itself and
 *  at intervals along the mains, far above the foliage
 *  masses into open sky, forking into Ys near their tops,
 *  and stepping DOWN as their stations move out along the
 *  mains — a fountain profile. The upward secondaries the
 *  grammar already grew stayed short and drowned inside
 *  the masses; the annotation wants them LONG and clear.
 *
 *  Measured on the annotation's own pixels (fork at the
 *  stock's head; heights above the fork, in units of one
 *  main's length): the two central risers — their feet at
 *  stations ≈0.13–0.14 of the mains' reach — tip at
 *  ≈1.10–1.19; the mid risers (stations ≈0.35 and ≈0.46)
 *  tip at ≈0.69 and ≈0.80; at the outer stations he draws
 *  no risers at all — the laterals' own masses stand
 *  there. The profile below is the straight fountain line
 *  through the measured centre and mid anchors:
 *  target(t) = armLen × (CROWN − STEP × t).
 *
 *  Riser PLACEMENT is growth-form, not record data: which
 *  stations carry a riser, and each riser's relative
 *  length, derive from the fork geometry (the lateral's
 *  station along its main, the main's length) — the
 *  record's own dealing is untouched (its stations stand
 *  as dealt, and the laterals' lengths, the record's
 *  progress dimension, are never scaled). A riser is
 *  dealt only where the profile stands CLEAR of the
 *  lateral's own grown reach — where the record's
 *  branches already reach higher (B1's outer laterals),
 *  they are the form there, and no riser is dealt.
 *
 *  WHERE a riser stands is the fan's (the centre-attach
 *  dealing in growTree, founder 2026-12-03 23:24): the
 *  central riser — the innermost carrier's — stands at
 *  the FORK itself, re-dealt onto the tip this founding
 *  dealing gives it; the middle risers stand ON THE MAIN
 *  at the fan's graduated stations. The founding dealing
 *  below remains the riser's measure: it is grown first,
 *  at its lateral's foot, to read the tip it answers to.
 *
 *  The riser itself is ordinary grammar: grow() at
 *  generation 1 under the lateral's own handle. Grown at
 *  its lateral's foot (RISER_FOOT of its run), its
 *  direction is the lateral's own direction there pulled
 *  toward vertical — it keeps RISER_LEAN of the lateral's
 *  deviation, the drawing's slight outward lean; grown
 *  on the main, the same lean is read off the main's
 *  direction instead. Its length is dealt so its CROWN
 *  (the tallest tip of its own generation-2 forks, the Y
 *  the drawing crowns each riser with) lands on the
 *  profile: a unit of riser length buys
 *  ≈RISER_CROWN_REACH of crown height from its foot. The
 *  riser deals no anchor foliage (see the dealing in
 *  growTree): the foliage masses remain the record's
 *  own, and the riser carries blossom only as the
 *  canopy's tip clusters at its ends, as the drawing
 *  draws it — a bare stem, crowned. */
export const BUSH_RISER_CROWN = 1.29
export const BUSH_RISER_STEP = 1.06
/** How far above the lateral's own grown reach (in arm
 *  lengths) the profile must stand before a riser is
 *  dealt at all. */
export const BUSH_RISER_CLEARANCE = 0.03
/** The riser stands this far along its lateral's run —
 *  at the lateral's foot, hard by the main it rises off. */
export const BUSH_RISER_FOOT = 0.16
/** The fraction of the lateral's local deviation from
 *  vertical the riser keeps as its lean. */
export const BUSH_RISER_LEAN = 0.22
/** Crown height bought per unit of riser length, from
 *  the riser's foot: the stem runs near-vertical (its
 *  lift eases it to straight up), and its tallest fork —
 *  dealt off-vertical near its tip — lands about at the
 *  stem's own height, so the buy is ≈1. */
export const BUSH_RISER_CROWN_REACH = 1.0

/** The bush's DIAGONALS (founder, 2026-12-03 22:12 — two red
 *  lines drawn on the riser render): "2 more longer branches
 *  splitting the difference in size and angle between the
 *  ones you just created and our original branches." ONE
 *  diagonal per main, standing ON the main at a mid station,
 *  between the shallow mains (15° elevation) and the
 *  near-vertical risers in both angle and length.
 *
 *  Measured on the annotation's own pixels (PCA fits of the
 *  two red strokes; the mains' reach in the same shot
 *  ≈420px): the left line stands at 62.4° elevation, the
 *  right at 68.9° — a ≈65° family — and the strokes run
 *  324–365px, ≈0.8 of a main's reach. Their feet stand at
 *  ≈0.49 and ≈0.59 of the mains' reach. The dealing below
 *  expresses the angle the fork-keyed way, as an OFFSET
 *  from the carrying main: 65° of elevation less the
 *  mains' 15° is a 50° rise from the main's line toward
 *  the vertical, so a change to the fork moves the
 *  diagonals with everything else. The host lateral — the
 *  element whose handle and register the diagonal grows
 *  under — is the side's lateral nearest the mid station
 *  (BUSH_DIAGONAL_STATION); on B1 those are the 0.52
 *  laterals. The FOOT is the fan's (the centre-attach
 *  dealing in growTree, founder 2026-12-03 23:24): the
 *  diagonal stands ON THE MAIN at the fan's graduated
 *  station for its side, not at its host's own station —
 *  the host lends its name, the fan places the stem.
 *  PLACEMENT is growth-form, like the risers': which
 *  main, at what angle, how long — all fork geometry;
 *  the record's dealing is untouched.
 *
 *  The diagonal HOLDS its dealt angle: its generation-1
 *  lift runs at the grammar's own gentle rate
 *  (BUSH_DIAGONAL_LIFT = PARAMS.lift[1]), not BUSH_LIFT's
 *  strong pull — his lines are straight at ≈65°, where
 *  the risers' pull would haul the chord past 75° toward
 *  the vertical the risers themselves answer to. Its own
 *  forks (generation 2) still turn up at the bush's rate.
 *  Like a riser, the diagonal deals no anchor foliage: the
 *  masses remain the record's own; its blossom is the
 *  canopy's tip clusters at its ends. */
export const BUSH_DIAGONAL_OFFSET_DEG = 50
/** The diagonal's stem length, in arm lengths — between a
 *  lateral's reach and a riser's crown, as drawn. */
export const BUSH_DIAGONAL_REACH = 0.8
/** The station the host lateral is chosen nearest to:
 *  the middle of the main. */
export const BUSH_DIAGONAL_STATION = 0.5
/** The generation-1 lift RATE the diagonal's stem turns
 *  at — the grammar's own, so the stem holds its angle. */
export const BUSH_DIAGONAL_LIFT = PARAMS.lift[1]

/** The bush's CONVERGED branch widths (founder, 2026-12-03
 *  22:12: "Make them all pretty close to the same
 *  thickness"). Above the fork, every structural branch of
 *  the bush — the mains, the laterals, the risers, the
 *  diagonals — paints at ONE root width tapering to ONE
 *  tip width: the mains slim down from the trunk strokes'
 *  12.5/φ≈7.7 (and the ≈9.3 the whole-path taper leaves at
 *  the fork), the risers and diagonals thicken up from
 *  grow()'s generation-1 2.3, and the laterals' register
 *  widths (3.8–5.4) meet at the same value — 4.6, inside
 *  the laterals' own band, is the middle they meet at.
 *  The branch widths are WoodEntry data, set here in
 *  growTree for the laterals and the growth-form stems;
 *  the MAINS' share of the convergence is paint-time (the
 *  trunk strokes' widths live in paintScene, which splits
 *  the bush's trunk stroke at the fork and paints the arms
 *  at these same widths — the stock below the fork keeps
 *  its 12.5 root and tapers to meet them). The fine forks
 *  (generation 1 children, generation 2) keep the
 *  grammar's widths: they are twigs on the branches, not
 *  branches. Tree-form grows never take these widths. */
export const BUSH_BRANCH_ROOT_W = 4.6
export const BUSH_BRANCH_TIP_W = 0.9

function grow(
  start: Pt,
  phi: number,
  length: number,
  gen: 0 | 1 | 2,
  el: { handle: string; register: GeometryRegister },
  rng: PythonRandom,
  out: GrowCollector,
  record = true,
  P: GrowParams = PARAMS,
): Pt[] {
  const handle = el.handle
  const n = [8, 6, 5][gen]
  const step = length / n
  const pts: Pt[] = [start]
  let pos = start
  const phis: number[] = [phi]
  const wired = el.register === 'wire' && gen === 0
  const bendLo = 0.42
  const bendHi = 0.64
  // The lift's target: a generation-0 branch eases toward
  // its dealt rest direction (P.liftTarget — for a bush's
  // lateral, an offset from its carrying main); the end
  // generations ease toward straight up, the drawing's
  // tips-turning-up. Every other grow leaves liftTarget
  // unset and eases toward 90 at every generation, exactly
  // as the canonical grammar does.
  const liftTarget = gen === 0 ? (P.liftTarget ?? 90.0) : 90.0
  for (let i = 0; i < n; i++) {
    const f = (i + 0.5) / n
    phi += (liftTarget - phi) * P.lift[gen] * (0.35 + 0.65 * f)
    if (wired && bendLo <= f && f <= bendHi) {
      const nwin = Math.max(1, Math.trunc(n * (bendHi - bendLo)))
      phi +=
        phi !== liftTarget
          ? -Math.sign(liftTarget - phi) * (P.wireBend / nwin)
          : -P.wireBend / nwin
    }
    phi += rng.uniform(-P.jitter[gen], P.jitter[gen])
    const d = dir(phi)
    pos = [pos[0] + d[0] * step, pos[1] + d[1] * step]
    pts.push(pos)
    phis.push(phi)
  }
  if (record && gen > 0) {
    const [wr, wt] = gen === 1 ? [2.3, 0.45] : [1.15, 0.28]
    out.wood.push({ pts, wRoot: wr, wTip: wt, gen, handle, register: el.register })
  }
  if (gen === 2) {
    const fanF = [0.62, 0.8, 0.93, 1.0]
    for (let fIdx = 0; fIdx < fanF.length; fIdx++) {
      const f = fanF[fIdx]
      const baseI = Math.min(Math.trunc(f * n), n)
      const [bx, by] = pts[baseI]
      const bphi = phis[baseI]
      const kCount = f > 0.85 ? 3 : 2
      for (let k = 0; k < kCount; k++) {
        const tphi = bphi + rng.uniform(-38, 38) + (90 - bphi) * 0.12
        let tl = rng.uniform(7.0, 13.0) * (1.0 - 0.25 * (fIdx === 0 ? 1 : 0))
        if (el.register === 'pencil') tl *= 0.82
        const td = dir(tphi)
        let tip: Pt = [bx + td[0] * tl, by + td[1] * tl]
        if (inVoid(bx, by, 1.0)) continue
        let sheared = false
        for (const v of VOID_LIST) {
          const dv = Math.hypot(tip[0] - v.c[0], tip[1] - v.c[1])
          if (dv < v.r * 0.97) {
            const db = Math.hypot(bx - v.c[0], by - v.c[1])
            const s = (db - v.r * 0.97) / Math.max(1e-6, db - dv)
            tl *= Math.max(0.1, Math.min(1.0, s))
            tip = [bx + td[0] * tl, by + td[1] * tl]
            sheared = true
            break
          }
        }
        void sheared
        out.twigs.push({ p0: [bx, by], p1: tip, handle })
        const mid: Pt = [(bx + tip[0]) / 2, (by + tip[1]) / 2]
        const anchors = out.anchors.get(handle)
        if (anchors) {
          if (!inVoid(tip[0], tip[1], 1.02)) anchors.push(tip)
          if (!inVoid(mid[0], mid[1], 1.02)) anchors.push(mid)
        }
      }
    }
    return pts
  }
  // children
  let nChild: number
  if (gen === 0) {
    const baseN = { ink: 5, wire: 4, pencil: 4 }[el.register]
    const mult = { ink: 1.1, wire: 1.0, pencil: 0.85 }[el.register]
    nChild = pyRound((baseN + length / 60.0 - 1.5) * mult)
    nChild = Math.max(2, Math.min(6, nChild))
  } else {
    nChild = el.register === 'ink' || el.register === 'wire' ? 3 : 2
  }
  const fracs = linspace(0.42, 0.95, nChild)
    .map((f) => Math.min(0.97, Math.max(0.4, f + rng.uniform(-0.045, 0.045))))
    .sort((a, b) => a - b)
  let sign: number = rng.choice([1, -1] as const)
  for (const f of fracs) {
    const idx = Math.min(Math.trunc(f * n), n)
    const cstart = pts[idx]
    let cphi = phis[idx] + sign * rng.uniform(P.spread[gen] * 0.82, P.spread[gen] * 1.3)
    cphi += (liftTarget - cphi) * 0.07
    const clen = length * P.ratio[gen] * (1.04 - 0.48 * f) * rng.uniform(0.85, 1.12)
    const cd = dir(cphi)
    const mid: Pt = [cstart[0] + cd[0] * clen * 0.55, cstart[1] + cd[1] * clen * 0.55]
    const v = inVoid(mid[0], mid[1], 1.12)
    if (v) {
      let best = cphi
      let bestd = -1
      for (const cand of [cphi - 24, cphi + 24]) {
        const cd2 = dir(cand)
        const m2: Pt = [cstart[0] + cd2[0] * clen * 0.55, cstart[1] + cd2[1] * clen * 0.55]
        const dd = Math.hypot(m2[0] - v.c[0], m2[1] - v.c[1])
        if (dd > bestd) {
          best = cand
          bestd = dd
        }
      }
      cphi = best
    }
    cphi = Math.max(-18.0, Math.min(198.0, cphi))
    grow(cstart, cphi, clen, (gen + 1) as 1 | 2, el, rng, out, true, P)
    sign = -sign
  }
  return pts
}

/* ------------------------------------------------------------------ */
/* cluster_pads / build_pads                                           */
/* ------------------------------------------------------------------ */

export function clusterPads(handle: string, anchors: readonly Pt[]): Pad[] {
  const raw: Array<{ c: Pt; pts: Pt[] }> = []
  for (const a of anchors) {
    let best: { c: Pt; pts: Pt[] } | null = null
    let bestd = PARAMS.padMerge
    for (const pd of raw) {
      const dd = Math.hypot(a[0] - pd.c[0], a[1] - pd.c[1])
      if (dd < bestd) {
        best = pd
        bestd = dd
      }
    }
    if (best === null) {
      raw.push({ c: a, pts: [a] })
    } else {
      best.pts.push(a)
      const n = best.pts.length
      best.c = [best.c[0] + (a[0] - best.c[0]) / n, best.c[1] + (a[1] - best.c[1]) / n]
    }
  }
  const out: Pad[] = raw.map((pd) => {
    const xs = pd.pts.map((p) => p[0])
    const ys = pd.pts.map((p) => p[1])
    const sx = pd.pts.length > 1 ? (Math.max(...xs) - Math.min(...xs)) / 2 : 10.0
    const sy = pd.pts.length > 1 ? (Math.max(...ys) - Math.min(...ys)) / 2 : 8.0
    return {
      c: pd.c,
      handle,
      rx: Math.max(15.0, Math.min(40.0, sx * 1.25 + 11)),
      ry: Math.max(12.0, Math.min(34.0, sy * 1.25 + 9)),
      n: pd.pts.length,
    }
  })
  const merged: Pad[] = []
  for (const pd of [...out].sort((a, b) => b.n - a.n)) {
    if (pd.n < 3 && merged.length) {
      let tgt = merged[0]
      let bestd = Infinity
      for (const q of merged) {
        const dd = Math.hypot(pd.c[0] - q.c[0], pd.c[1] - q.c[1])
        if (dd < bestd) {
          bestd = dd
          tgt = q
        }
      }
      tgt.rx = Math.min(46.0, tgt.rx + 3)
      tgt.n += pd.n
    } else {
      merged.push(pd)
    }
  }
  return merged
}

export function buildPads(
  elements: readonly BenchElement[],
  anchors: Map<string, Pt[]>,
  crosses: ReadonlyArray<readonly [string, string]>,
): { padsByHandle: Map<string, Pad[]>; bridges: Pad[] } {
  const padsByHandle = new Map<string, Pad[]>()
  for (const el of elements) {
    const pads = clusterPads(el.handle, anchors.get(el.handle) ?? [])
    padsByHandle.set(el.handle, pads.filter((p) => !inVoid(p.c[0], p.c[1], 1.0)))
  }
  if (anchors.get('apex')?.length) {
    padsByHandle.set('apex', clusterPads('apex', anchors.get('apex')!))
  }
  return { padsByHandle, bridges: buildBridges(padsByHandle, crosses) }
}

/**
 * Bridge pads: for each crossed pair of branches, one pad at
 * the midpoint of the pair's nearest standing pads — foliage
 * interpolated between the two branches it joins. Factored
 * out of buildPads so the coverage dealing can REBUILD the
 * bridges from the dealt bunches by this same construction
 * (a bridge belongs to two branches, so it is never dealt
 * along one branch's line — see dealCoveragePads).
 */
export function buildBridges(
  padsByHandle: ReadonlyMap<string, Pad[]>,
  crosses: ReadonlyArray<readonly [string, string]>,
): Pad[] {
  const bridges: Pad[] = []
  const seen = new Set<string>()
  for (const [a, b] of crosses) {
    if (seen.has(`${a}+${b}`)) continue
    seen.add(`${a}+${b}`)
    seen.add(`${b}+${a}`)
    const pa = padsByHandle.get(a) ?? []
    const pb = padsByHandle.get(b) ?? []
    if (!pa.length || !pb.length) continue
    let bx: Pad | null = null
    let by: Pad | null = null
    let bestd = Infinity
    for (const x of pa) {
      for (const y of pb) {
        const dd = Math.hypot(x.c[0] - y.c[0], x.c[1] - y.c[1])
        if (dd < bestd) {
          bestd = dd
          bx = x
          by = y
        }
      }
    }
    if (!bx || !by) continue
    const d = Math.hypot(bx.c[0] - by.c[0], bx.c[1] - by.c[1])
    bridges.push({
      c: [(bx.c[0] + by.c[0]) / 2, (bx.c[1] + by.c[1]) / 2 - 6],
      handle: `${a}+${b}`,
      pair: [a, b],
      rx: Math.max(14.0, Math.min(34.0, d * 0.3)),
      ry: Math.max(10.0, Math.min(22.0, d * 0.3 * 0.62)),
      n: 99,
      reach: d > 210,
    })
  }
  return bridges
}

/* ------------------------------------------------------------------ */
/* growTree — grow_forest over a dealt element table                   */
/* ------------------------------------------------------------------ */

/**
 * The tree canopy's COVERAGE DEALING, with its mass factor
 * (founder ruling, 2026-12-03, chosen from the four-panel
 * study sheet of the same day; rebalanced 2026-12-03 15:31):
 * the TREE's foliage is RE-DEALT over twice the vertical
 * range along the wood it grew on — anchor pads dealt along
 * their own branches, bridge pads rebuilt from the dealt
 * bunches, canopy pads standing where their tips dealt
 * them — and every pad stands at
 * TREE_FOLIAGE_VERTICAL_MASS (×1.25) vertical radius. The
 * ruling first took ×1.5 — "half as much as the picture on
 * the mass side", halfway between the grown ×1 and the
 * study's MASS panel at ×2 — and the 15:31 rebalance leaned
 * the blend further toward coverage ("the foliage is now
 * too dense"): the factor came down to ×1.25, and the
 * painter thins the dealt tree's blossom marks besides
 * (TREE_FOLIAGE_DENSITY in paint.ts). The founder first
 * asked for the foliage "twice as wide vertically"; the
 * span-stretch builds that reading produced (affine about
 * the base, then trunk-line-relative — both retired by this
 * ruling) moved pads into twice the span and off their
 * branches: a detached column above a mostly bare tree,
 * twice over. The study sheet put the readings side by
 * side — CURRENT / COVERAGE / MASS / FORM — and the ruling
 * took "between coverage and mass, mostly coverage": the
 * COVERAGE dealing below, plus the mass thickening at the
 * factor named above.
 *
 * THE DEALING (the study's COVERAGE construction, with the
 * founder's attribution correction, 2026-12-03 15:49):
 * heights are measured above the trunk's base over the
 * whole dealt set at once — the anchor pads, the set this
 * dealing owns (canopy and bridge pads stand outside it,
 * below). Each pad's height is remapped to
 * DOUBLE ITS DISTANCE BELOW THE CROWN — the crown pad's height
 * is the fixed point, a pad halfway down goes to the base —
 * so the set reaches twice as far down as it grew. The pad is
 * then RE-ANCHORED — but only along ITS OWN BRANCH: the
 * branch that dealt it (branchLinesByHandle: the wood grown
 * under the pad's handle, and the fan twigs its anchor points
 * sit on). It keeps its offset from its nearest point on
 * that branch, and its new anchor is that branch's point
 * nearest the pad's own vertical line at the target height —
 * a station remap along the branch, nothing more. The
 * doubled range is achieved by spreading the dealing across
 * the whole branch structure: every branch's pads slide down
 * their own branch, so the lower branches carry foliage too.
 * A pad is never moved off its branch, and never onto the
 * trunk; and the slide stops at the branch's foot — the
 * dealt centre never sits lower than the lowest point of
 * its own branch, so the pot zone is reached only by a
 * branch that is itself there.
 *
 * The correction, recorded plainly: the dealing as first
 * built searched the WHOLE wood network (trunk included) for
 * the new anchor. A pad remapped below its own branch's reach
 * landed on the nearest wood at that height — the trunk, low
 * over the pot — attributed to no branch and reading as
 * blossom floating over the pot. On the B1 fixture the worst
 * pad stood 221.6 units from its own branch, 18 of 28 pads
 * sat below their branch's base point, and two stood in the
 * pot zone at heights 9.9 and 13.5. The founder, on the
 * Bench scene render: "the foliage should be tied to the
 * branch that it's attributed to." Under the corrected
 * dealing every dealt pad's distance to its own branch is at
 * most its as-grown distance (the offset is preserved
 * exactly; measured on B1 in trunkForm.test.ts), and no pad
 * sits below its branch's foot. A pad whose remapped height
 * falls below the floor (COVERAGE_FLOOR_HEIGHT) is dealt at
 * the floor — subject always to the branch's-foot clamp.
 *
 * BRIDGE pads are not dealt at all: a bridge belongs to the
 * two branches it joins, not to one branch's line, so
 * growTree REBUILDS them from the dealt bunches by the same
 * construction that built them (buildBridges) — the pattern
 * the depth derivation follows — at the mass factor.
 *
 * CANOPY pads are not dealt either (founder placement rule,
 * 2026-12-03 15:50): a canopy pad is a cluster anchored at
 * its branch's outermost point, and a station remap along
 * the branch would break the anchor the rule sets. The
 * dealing may redistribute which branches carry how much —
 * the anchor dealing does exactly that, sliding the anchor
 * pads down their branches — but a canopy cluster stands at
 * its tip; the dealing reaches it only at the mass factor,
 * like the bridges. (The dealing's first corrected build
 * still slid the canopy's along-branch samples; the tip
 * rule retired that placement outright — buildCanopyPads.)
 *
 * The WOOD does not move — trunk height stays the record's
 * own (trunkHeightScale) and branch geometry is the grammar's
 * — and the depth pads are derived AFTER the dealing, from
 * the dealt bunches, so the back layer fills the gaps between
 * the layers as they now stand; the derived blocks take the
 * mass factor too (the ruling's own enumeration: anchor,
 * canopy and bridge pads, "and the depth pads derived from
 * them" — the study's MASS panel thickened its depth pads
 * likewise, at ×2). Applied in growTree to a bench-habit
 * TREE-form grow only: bush grows take no dealing, and neither
 * do spec-less grows (the frozen harness fixture; idea/task
 * roots, which keep the canonical trunk). Neither do
 * WIDE-habit grows: the branch portrait is its own composition
 * of the same record, with its own ruled calibration (its
 * pads already rescale ×1/φ at paint time); the dealing
 * belongs to the Bench tree and the whole forms grown in its
 * habit, the surfaces the ruling was given on.
 */
export const TREE_FOLIAGE_VERTICAL_MASS = 1.25

/** The coverage dealing's floor: no pad is dealt lower than
 *  this height above the trunk's base — below it lies the
 *  pot's rim zone, where no branch carries foliage. */
const COVERAGE_FLOOR_HEIGHT = 24

/** The nearest point on any of the given lines to p, with its
 *  distance — by the depth derivation's own station machinery
 *  (stationOnPath). */
function nearestPointOnLines(
  lines: readonly (readonly Pt[])[],
  p: Pt,
): { point: Pt; dist: number } {
  let best: { point: Pt; dist: number } = { point: lines[0][0], dist: Infinity }
  for (const line of lines) {
    const s = stationOnPath(line, p)
    if (s.dist < best.dist) best = { point: s.point, dist: s.dist }
  }
  return best
}

/**
 * The branch a handle's foliage is attributed to, as the
 * lines it may stand on: every wood polyline grown under the
 * handle — its primary, its generation-1/2 descendants, a
 * record twig's own growth likewise — plus the fan twig
 * segments dealt under it, which are the segments the anchor
 * points themselves sit on. A pad's handle IS its branch
 * identity (anchor pads carry their element's, canopy pads
 * the handle of the generation-1/2 wood they were sampled
 * along); this map makes the identity operational for the
 * dealing and for the tests that pin it. The trunk is in no
 * handle's lines: no foliage is attributed to the trunk.
 */
export function branchLinesByHandle(
  wood: readonly WoodEntry[],
  twigs: readonly Twig[],
): Map<string, Pt[][]> {
  const map = new Map<string, Pt[][]>()
  const push = (handle: string, line: Pt[]) => {
    const arr = map.get(handle) ?? []
    arr.push(line)
    map.set(handle, arr)
  }
  for (const w of wood) push(w.handle, w.pts)
  for (const t of twigs) push(t.handle, [t.p0, t.p1])
  return map
}

/**
 * Re-deal a coverage set of pads over twice the vertical range
 * along their OWN branches, at the mass factor — the composite
 * construction in the ruling above. `branchLines` attributes
 * each pad, by handle, to the branch that dealt it (see
 * branchLinesByHandle); `baseY` is the trunk base's y, the
 * heights' origin. Pure: the input pads are not mutated, and
 * the dealt pads come back in the input's order.
 */
export function dealCoveragePads(
  pads: readonly Pad[],
  branchLines: ReadonlyMap<string, readonly (readonly Pt[])[]>,
  baseY: number,
): Pad[] {
  if (!pads.length) return []
  const hMax = Math.max(...pads.map((p) => baseY - p.c[1]))
  return pads.map((p) => {
    const lines = branchLines.get(p.handle)
    if (!lines || !lines.length) {
      // No branch of its own on record: the pad is not moved.
      // The dealing never invents an attribution for it.
      // (Bridge pads never reach the dealing — growTree
      // rebuilds them from the dealt bunches.)
      return { ...p, ry: p.ry * TREE_FOLIAGE_VERTICAL_MASS }
    }
    // anchor: the nearest point of the pad's OWN branch; the
    // pad keeps its offset from that point throughout, so its
    // dealt distance to its branch is at most its as-grown one
    const anchor = nearestPointOnLines(lines, p.c).point
    const off: Pt = [p.c[0] - anchor[0], p.c[1] - anchor[1]]
    const hPad = baseY - p.c[1]
    // the remapped height: double the distance below the crown,
    // never below the floor
    let hT = hMax - (hMax - hPad) * 2
    if (hT < COVERAGE_FLOOR_HEIGHT) hT = COVERAGE_FLOOR_HEIGHT
    // the target anchor height keeps the pad's height above
    // its anchor; the new anchor is the point of the pad's own
    // branch nearest the pad's own vertical line at that
    // height — a station remap along that branch, and no
    // other wood is ever consulted
    const hAnchorT = hT - (hPad - (baseY - anchor[1]))
    const target: Pt = [anchor[0], baseY - hAnchorT]
    const np = nearestPointOnLines(lines, target).point
    let c: Pt = [np[0] + off[0], np[1] + off[1]]
    // the slide down its own branch stops at the branch's
    // foot: the dealt centre never sits lower than the lowest
    // point of the branch it belongs to
    let footH = Infinity
    for (const line of lines)
      for (const pt of line) footH = Math.min(footH, baseY - pt[1])
    if (baseY - c[1] < footH) c = [c[0], baseY - footH]
    return {
      ...p,
      c,
      ry: p.ry * TREE_FOLIAGE_VERTICAL_MASS,
    }
  })
}

/* ------------------------------------------------------------------ */
/* The bush's BALANCE dealing — the middle carries the mass          */
/* ------------------------------------------------------------------ */

/**
 * The bush's BALANCE dealing (founder, 2026-12-03 22:42, on the
 * refinement render: "Getting much closer but we need
 * considerably less going on at the edges and more going on in
 * the middle" — and his movement diagram of the same minute,
 * drawn on that render: a big X over the large mass hanging
 * BELOW the left main, arrows sweeping from the left mass, the
 * lower-left mass and the far right edge INTO the centre).
 *
 * The grown bush concentrated its full-strength foliage at the
 * two ends — the record's masses and the tip clusters standing
 * largest at the outermost stations, the centre (the innermost
 * laterals, the risers, the diagonals) comparatively sparse —
 * and its left depth block, centred on the arm with the
 * derivation's symmetric reach, hung half its bulk BELOW the
 * mains' line, down beside the stock: the X'd mass. (No bunch
 * or cluster centre stands below the line; the hang was the
 * back layer's alone.) His canopy outline of 22:12 already
 * drew the floor: the fill's bottom edge runs ALONG the mains.
 * Foliage does not belong below the mains' line.
 *
 * THE DEALING, bush-form grows only, in growTree — a pure
 * re-weighting of the dealt pads, like the coverage dealing
 * is for the Bench tree:
 *
 * - Every full-strength pad (the record's anchor bunches, the
 *   bridges rebuilt among them, the canopy's tip clusters) is
 *   scaled in AREA by a centre-weighted profile of its station
 *   along the form: BUSH_BALANCE_CENTRE at the fork, falling
 *   by the quartic (1 − u²)² to BUSH_BALANCE_EDGE at the
 *   form's edge, u the pad centre's horizontal distance from
 *   the fork against its own side's reach over the dealt set.
 *   The bush's mains run near-horizontal, so a pad's
 *   horizontal station IS its station along the form. Radii
 *   scale by the weight's square root, so painted area — and
 *   with it the blossom count paintPadSumi deals from area —
 *   scales by the weight itself. A conservation factor over
 *   the whole set keeps the total full-strength area the
 *   record grew: the dealing MOVES the mass, it does not mint
 *   or burn it. No centre moves — a tip cluster still stands
 *   at its branch's outermost point, a bunch where its branch
 *   dealt it; attribution is untouched, being a property of
 *   centres and handles, never of radii.
 * - The depth derivation then reads the BALANCED bunches, as
 *   it reads the coverage-dealt ones on the tree — the back
 *   layer is dealt against the canopy as it will stand.
 * - The derived blocks are SETTLED onto the mains
 *   (settleBushDepthPads): scaled by the same profile, then
 *   floored — a block's bottom edge comes to rest ON its
 *   main's line, its top edge where the derivation reached.
 *   The block still fills the gap between its layers and the
 *   arm; it simply no longer spends half of itself below the
 *   floor the canopy stands on. (For the tree the derivation's
 *   symmetric block stands as built: a tree's trunk is no
 *   canopy floor, and no ruling moves it.)
 *
 * The wood does not move either — fork, risers, diagonals and
 * the converged widths stand exactly as the earlier builds
 * left them. And the set the dealing moves is the record's
 * OWN foliage, all of it: the dealing touches nothing else.
 * (The geometry-dealt filler of 2026-12-03 22:12 — struck
 * at the founder's correction of 2026-12-04 11:42, when
 * every pad was to derive from the record — stands
 * restored since his clarification of 14:00 as the FAUX
 * layer, his named exception, in its own set:
 * buildBushFauxPads. No part of it stands in any set this
 * dealing moves.) Measured on the B1 fixture (both habits; the pins in
 * trunkForm.test.ts restate them): the centre third of the
 * full-strength foliage's span carries 21.0% (wide) / 22.8%
 * (bench) of its area before the dealing and 35.7% / 38.8%
 * after; the outermost stations' bunches (B1-b, B1-c) lose
 * ≈59% of their area; the innermost laterals' foliage
 * (B1-T1, B1-T2 — bunches and crowns together) gains ≈69%;
 * the left depth block's area halves (38.0k → 19.1k) and
 * stands on its main; and no full-strength pad — block,
 * bunch or cluster — crosses below the mains' line beyond
 * a hair's graze (≤0.25 measured on the fixture, inside
 * the 0.6 tolerance the trunk rule itself states).
 */
export const BUSH_BALANCE_CENTRE = 1.9
export const BUSH_BALANCE_EDGE = 0.3

/** The balance dealing's weights over one dealt set: the raw
 *  quartic profile of horizontal station, and the conservation
 *  factor that keeps the set's total area the record's own. */
export interface BushBalanceWeights {
  /** The area weight the dealing gives a pad standing at x. */
  weightAt(x: number): number
  /** Raw profile × this factor is the dealt area scale. */
  conserve: number
}

export function bushBalanceWeights(
  pads: readonly Pad[],
  forkX: number,
): BushBalanceWeights {
  let halfL = 0
  let halfR = 0
  for (const p of pads) {
    const d = Math.abs(p.c[0] - forkX)
    if (p.c[0] < forkX) halfL = Math.max(halfL, d)
    else halfR = Math.max(halfR, d)
  }
  const rawAt = (x: number): number => {
    const half = x < forkX ? halfL : halfR
    const u = half > 0 ? Math.min(1, Math.abs(x - forkX) / half) : 0
    return (
      BUSH_BALANCE_EDGE +
      (BUSH_BALANCE_CENTRE - BUSH_BALANCE_EDGE) * (1 - u * u) ** 2
    )
  }
  let total = 0
  let raw = 0
  for (const p of pads) {
    const a = Math.PI * p.rx * p.ry
    total += a
    raw += a * rawAt(p.c[0])
  }
  const conserve = raw > 0 ? total / raw : 1
  return { weightAt: (x) => conserve * rawAt(x), conserve }
}

/** One pad at a dealt area scale: radii by the scale's square
 *  root, centre and handle untouched. */
const scalePadArea = (p: Pad, s: number): Pad =>
  s === 1 ? p : { ...p, rx: p.rx * Math.sqrt(s), ry: p.ry * Math.sqrt(s) }

/**
 * The balance dealing over the bush's full-strength sets —
 * the record's bunches, the bridges and the canopy's tip
 * clusters — returning the dealt sets and the weights the
 * depth blocks settle by. Centres never move.
 */
export function balanceBushPads(
  padsByHandle: ReadonlyMap<string, Pad[]>,
  bridges: readonly Pad[],
  canopyPads: readonly Pad[],
  forkX: number,
): {
  padsByHandle: Map<string, Pad[]>
  bridges: Pad[]
  canopyPads: Pad[]
  weights: BushBalanceWeights
} {
  const all = [
    ...[...padsByHandle.values()].flat(),
    ...bridges,
    ...canopyPads,
  ]
  const weights = bushBalanceWeights(all, forkX)
  const deal = (p: Pad): Pad => scalePadArea(p, weights.weightAt(p.c[0]))
  const dealt = new Map<string, Pad[]>()
  for (const [h, pads] of padsByHandle) dealt.set(h, pads.map(deal))
  return {
    padsByHandle: dealt,
    bridges: bridges.map(deal),
    canopyPads: canopyPads.map(deal),
    weights,
  }
}

/**
 * The bush's depth blocks, settled onto the mains (the
 * balance dealing's second half): each block takes the
 * profile's area scale at its own station, then its bottom
 * edge comes to rest ON its main's line — the arm's own
 * straight line out of the fork, the flank's graze against
 * the climbing arm shaved so no part of the edge crosses
 * below — its top edge standing where the derivation
 * reached into the layer above. A
 * block centred on the stock itself (none is dealt on B1:
 * the layers ride the arms) keeps the derivation's form —
 * the floor is the mains' line, and the stock is not a main.
 */
export function settleBushDepthPads(
  depthPads: readonly Pad[],
  trunk: TrunkForm,
  weights: BushBalanceWeights,
): Pad[] {
  const fork = trunk.fork
  if (!fork) return [...depthPads]
  const tanE = Math.tan(FORK_ELEVATION_RAD)
  return depthPads.map((p) => {
    let q = scalePadArea(p, weights.weightAt(p.c[0]))
    if (Math.abs(q.c[0] - fork[0]) > 1) {
      const floorY = fork[1] - tanE * Math.abs(q.c[0] - fork[0])
      const top = q.c[1] - q.ry
      if (top < floorY && q.c[1] + q.ry > floorY) {
        q = { ...q, c: [q.c[0], (top + floorY) / 2] as Pt, ry: (floorY - top) / 2 }
        // The arm climbs away from the fork while an
        // axis-aligned ellipse's bottom is flat at its
        // centre: rested on the line at the centre, the
        // block would still graze below it on the outer
        // flank, by ry·(√(1+q²) − 1) with q = tanE·rx/ry
        // (≈3.8 on the B1 left block). Shave half the
        // graze off the vertical radius — the top edge,
        // the derivation's reach into the layer above,
        // stands where it was — and the whole lower edge
        // clears the line, touching it at the flank.
        const qq = (tanE * q.rx) / q.ry
        const graze = q.ry * (Math.sqrt(1 + qq * qq) - 1)
        if (graze > 0 && q.ry - graze / 2 > 0) {
          q = { ...q, c: [q.c[0], top + (q.ry - graze / 2)] as Pt, ry: q.ry - graze / 2 }
        }
      }
    }
    return q
  })
}

/* ------------------------------------------------------------------ */
/* The bush's MIDDLE dealing — foliage assigned to the middle        */
/* ------------------------------------------------------------------ */

/**
 * THE MIDDLE DEALING (founder, 2026-12-04 13:42): "figure
 * out a procedural way to fill up the middle better. I
 * don't care how you figure it out, exactly. Most of the
 * faux foliage you still have assigned to the sides, so
 * assign more to the middle one way or the other."
 *
 * The state it answers: the corrective build (2026-12-04
 * 11:42) struck the geometry-dealt veil and left the bush
 * carrying only the record's own foliage — and on this
 * record most of that foliage hangs on the SIDE branches,
 * so the middle of the form read sparse on the table: the
 * risers and diagonals, the form's central branches,
 * stood as long BARE runs through it, blossom only at
 * their tips (the fan dealing grows them into a scratch
 * collector and takes no anchors from them — the founding
 * choice that kept the fan from minting record-less
 * mass). The founder's answer delegates the mechanism and
 * keeps one boundary from the 11:42 ruling standing:
 * foliage hangs on REAL branches — every pad attributed
 * to a branch of the form, none dealt on a free-floating
 * grid. What is dealt here stands ON the wood. (The
 * grid-dealt filler itself — the founder's "faux
 * foliage" — returned later the same day, at his 14:00
 * clarification, as a separate layer with its own
 * assignment to the middle: buildBushFauxPads. It is no
 * part of this dealing, whose boundary stands as stated.)
 *
 * THE DEALING, bush-form grows only, in growTree after
 * the balance dealing (the record's sets keep the balance
 * dealing's own terms exactly — centres unmoved, total
 * conserved; this dealing ADDS to them, it does not
 * re-deal them):
 *
 * - The carriers are the FAN STEMS: every stem the fan
 *   dealing adopted — the risers and the diagonals — and
 *   the generation-2 forks they grew. These are real
 *   branches of the form, grown by the grammar under the
 *   record's own handles (the host lateral's), standing
 *   in the form's middle by the fan's own placement.
 * - Along each carrier's run, samples are walked at a
 *   fixed arc spacing (BUSH_MIDDLE_SPACING), starting a
 *   foot-fraction (BUSH_MIDDLE_FOOT) up the run — clear
 *   of the foot, so no pad hangs at the mains' line the
 *   canopy stands on — and clustered by the canopy's own
 *   merge machinery (clusterTipPads, per carrier, so a
 *   pad never merges across two branches), at the
 *   canopy's own sizes (the same caps buildCanopyPads
 *   applies: rx ≤ 30, ry ≤ 24).
 * - Each pad's AREA is weighted by its station's
 *   centrality — the balance dealing's quartic shape over
 *   the pad centre's horizontal distance from the fork,
 *   against the grown wood's own half-reach:
 *   BUSH_MIDDLE_CENTRE at the fork falling to
 *   BUSH_MIDDLE_EDGE at the wood's edge — so the
 *   assignment itself leans into the middle: the central
 *   risers carry the fullest blossom, the diagonals —
 *   standing between centre and side — less, and nothing
 *   is dealt on the side branches at all.
 *
 * Every middle pad therefore stands with its centre ON
 * its own branch's wood (the attribution bound the
 * founder ruled at 2026-12-03 15:49 holds by
 * construction — the pins in trunkForm.test.ts measure
 * it), under that branch's own handle, in front of the
 * branches at the same treatment as every other pad the
 * form carries (the painters take the set with the
 * front pass). The depth derivation never reads them —
 * the blocks stay the bunches' own, exactly as the
 * corrective build left them — and they stand outside
 * foliageCoverage, as the depth pads do: the metric
 * stays the record-derived sets' own measure.
 *
 * Measured on the B1 fixture (both habits; the pins in
 * trunkForm.test.ts restate them): the centre third of
 * the full-strength foliage's span — the balance
 * dealing's own measure, now over the full set, middle
 * pads included — carries 39.3% (wide) / 43.8% (bench)
 * of its area before this dealing and 53.2% / 57.2%
 * after it, the assignment dealing ≈84k of pad area
 * along the fan stems on a record whose own foliage
 * totals ≈83k / ≈77k; the sides' sets are untouched,
 * so the middle's rise is the assignment's own.
 */
/** Arc spacing between the samples walked along a fan
 *  stem's run — wider than the canopy merge distance, so
 *  each sample mostly stands as its own pad along the
 *  stem, a blossom column rather than a single mass. */
export const BUSH_MIDDLE_SPACING = 50
/** The first sample stands this far along a carrier's
 *  run: clear of the foot, where the stem leaves the
 *  main (or the fork), so no middle pad hangs at the
 *  mains' line. */
export const BUSH_MIDDLE_FOOT = 0.18
/** The middle assignment's area weight at the fork —
 *  the centre of the form carries the fullest blossom. */
export const BUSH_MIDDLE_CENTRE = 1.6
/** The middle assignment's area weight at the grown
 *  wood's edge — the diagonals' outer ends. */
export const BUSH_MIDDLE_EDGE = 0.9

export function buildBushMiddlePads(
  carriers: readonly WoodEntry[],
  fork: Pt,
  halfReach: number,
): Pad[] {
  const pads: Pad[] = []
  for (const w of carriers) {
    // The carrier's own length, from its polyline.
    let run = 0
    for (let i = 1; i < w.pts.length; i++)
      run += Math.hypot(w.pts[i][0] - w.pts[i - 1][0], w.pts[i][1] - w.pts[i - 1][1])
    if (run <= 0) continue
    const samples: Pt[] = []
    for (
      let d = run * BUSH_MIDDLE_FOOT;
      d <= run;
      d += BUSH_MIDDLE_SPACING
    ) {
      samples.push(pointAlongPath(w.pts, d / run).point)
    }
    if (!samples.length) continue
    for (const pad of clusterTipPads(w.handle, samples)) {
      const u =
        halfReach > 0
          ? Math.min(1, Math.abs(pad.c[0] - fork[0]) / halfReach)
          : 0
      const weight =
        BUSH_MIDDLE_EDGE +
        (BUSH_MIDDLE_CENTRE - BUSH_MIDDLE_EDGE) * (1 - u * u) ** 2
      const weighted = scalePadArea(pad, weight)
      // The canopy's own caps, applied last: no middle pad
      // outgrows the sizes buildCanopyPads itself deals.
      pads.push({
        ...weighted,
        rx: Math.min(weighted.rx, 30),
        ry: Math.min(weighted.ry, 24),
      })
    }
  }
  return pads
}

/* ------------------------------------------------------------------ */
/* The bush's FAUX foliage — the founder's filler, in the middle     */
/* ------------------------------------------------------------------ */

/**
 * THE FAUX FOLIAGE (the founder's name for the layer,
 * clarified 2026-12-04 14:00): "Yes, but I explicitly
 * mentioned the faux foliage... fill in the gaps with the
 * faux foliage" — drawn as a cloud outline over the bare
 * snapshot's central canopy, enclosing the blossom
 * columns AND the pale gaps between them.
 *
 * The vocabulary is the ruling: "faux foliage" is what
 * the founder calls the DISPERSED FILLER — a legitimate
 * layer of the form, not a defect. Its history: built
 * 2026-12-03 22:12 as an even spread over the whole
 * canopy; struck 2026-12-04 11:42 under a reading of
 * that morning's correction as banning any foliage no
 * record dealt; re-directed at 13:42 ("most of the faux
 * foliage you still have assigned to the sides, so
 * assign more to the middle") — a REASSIGNMENT of this
 * layer, which the middle dealing answered with branch-
 * borne foliage alone; and named outright at 14:00: the
 * gaps are to be filled with the faux foliage itself.
 * The layer therefore stands as the founder's NAMED
 * EXCEPTION to the 11:42 provenance rule: the record's
 * foliage is all the record's own (11:42 stands), and
 * this layer is procedural fill, dealt in its own set,
 * marked as what it is.
 *
 * THE DEALING, bush-form grows only, in growTree after
 * every other dealing — the recovered machinery of the
 * 22:12 spread (the grid, the field, the pad size),
 * re-scoped by the 14:00 assignment:
 *
 * - The FIELD is the grown wood's own, as before: its
 *   FLOOR is the two arm lines, its CEILING at each grid
 *   column the highest wood point in the column's band —
 *   the canopy's own silhouette, riser crowns and all —
 *   so the fill stands from the mains' line up to the
 *   crown, between and behind the real-foliage columns
 *   the middle dealing raised.
 * - The ASSIGNMENT is inverted toward the middle: a
 *   candidate stands only where the seeded draw falls
 *   under its station's centrality weight — full at the
 *   fork's line, falling to zero at BUSH_FAUX_BAND of
 *   the wood's half-span — and beyond the band none are
 *   dealt at all. The dealt fill
 *   therefore spans roughly the centre 60% of the
 *   canopy's width, dense at the centre, thinning
 *   outward to nothing: the sides keep their real
 *   foliage only, exactly the reassignment the 13:42
 *   direction named.
 * - Each pad is attributed to the nearest branch tip's
 *   handle (the style system's key; the foliage is
 *   neutral, so the attribution moves nothing but
 *   provenance) and marked faux.
 *
 * The painters stand the layer BEHIND everything — the
 * depth blocks, the wood and the record's front foliage
 * all paint over it — at the filler's own treatment
 * (BUSH_FAUX_OPACITY in paint.ts: 15% in ordinary
 * compositions; full strength under the snapshot flag,
 * where it closes the gaps into the continuous canopy
 * his outline shows). Like the depth pads it stands
 * outside foliageCoverage, and the depth derivation
 * never reads it: the blocks stay the bunches' own.
 */
/** The faux grid's horizontal pitch — the 22:12 spread's
 *  own, recovered: neighbouring pads overlap into one
 *  continuous fill. */
export const BUSH_FAUX_STEP_X = 40
/** The faux grid's vertical pitch. */
export const BUSH_FAUX_STEP_Y = 32
/** The faux pad's horizontal radius. */
export const BUSH_FAUX_PAD_RX = 34
/** The faux pad's vertical radius. */
export const BUSH_FAUX_PAD_RY = 26
/** The middle assignment's reach: the fill's centrality
 *  weight falls to zero at this fraction of the grown
 *  wood's half-span from the fork, so the dealt fill
 *  spans roughly the centre 60% of the canopy's width
 *  and the sides take none. */
export const BUSH_FAUX_BAND = 0.6

export function buildBushFauxPads(
  wood: readonly WoodEntry[],
  trunk: TrunkForm,
): Pad[] {
  if (!trunk.fork || trunk.lines.length < 2 || !wood.length) return []
  const fork = trunk.fork
  const leftEnd = trunk.lines[0][trunk.lines[0].length - 1]
  const rightEnd = trunk.lines[1][trunk.lines[1].length - 1]
  const floorY = (x: number): number => {
    if (x <= fork[0]) {
      const span = Math.max(1e-6, fork[0] - leftEnd[0])
      const t = Math.min(1, Math.max(0, (fork[0] - x) / span))
      return fork[1] + (leftEnd[1] - fork[1]) * t
    }
    const span = Math.max(1e-6, rightEnd[0] - fork[0])
    const t = Math.min(1, Math.max(0, (x - fork[0]) / span))
    return fork[1] + (rightEnd[1] - fork[1]) * t
  }
  let minX = Infinity
  let maxX = -Infinity
  for (const w of wood) {
    for (const p of w.pts) {
      minX = Math.min(minX, p[0])
      maxX = Math.max(maxX, p[0])
    }
  }
  const halfSpan = Math.max(1e-6, (maxX - minX) / 2)
  const tips: Array<{ p: Pt; handle: string }> = wood.map((w) => ({
    p: w.pts[w.pts.length - 1],
    handle: w.handle,
  }))
  const cols: number[] = []
  for (
    let x = minX + BUSH_FAUX_STEP_X / 2;
    x < maxX;
    x += BUSH_FAUX_STEP_X
  ) {
    cols.push(x)
  }
  // The ceiling at each column: the highest wood point in
  // the column's band. A band the wood never enters (a
  // narrow stem can thread between bands) inherits the
  // nearest entered band's ceiling, so the field stays
  // continuous across the span the wood bounds.
  const rawCeil: Array<number | null> = cols.map((x) => {
    let c: number | null = null
    for (const w of wood) {
      for (const p of w.pts) {
        if (Math.abs(p[0] - x) <= BUSH_FAUX_STEP_X * 0.75) {
          c = c === null ? p[1] : Math.min(c, p[1])
        }
      }
    }
    return c
  })
  if (rawCeil.every((c) => c === null)) return []
  const ceils: number[] = rawCeil.map((c, i) => {
    if (c !== null) return c
    for (let d = 1; d < rawCeil.length; d++) {
      if (rawCeil[i - d] != null) return rawCeil[i - d]!
      if (rawCeil[i + d] != null) return rawCeil[i + d]!
    }
    return fork[1]
  })
  const rng = seedRng('grammar5', 'faux')
  const pads: Pad[] = []
  for (let ci = 0; ci < cols.length; ci++) {
    const x = cols[ci]
    const ceil = ceils[ci]
    const floor = floorY(x)
    // A column too thin to hold a pad — the field's ends,
    // where floor and ceiling meet at the arm tips —
    // deals none.
    if (floor - ceil < BUSH_FAUX_STEP_Y * 0.5) continue
    for (
      let y = ceil + BUSH_FAUX_STEP_Y * 0.5;
      y <= floor + 6;
      y += BUSH_FAUX_STEP_Y
    ) {
      const jx = x + rng.uniform(-7, 7)
      const jy = y + rng.uniform(-5, 5)
      // The middle assignment (founder, 2026-12-04
      // 13:42/14:00): the candidate stands only where
      // the seeded draw falls under its station's
      // centrality weight — full at the fork's line,
      // falling to nothing at the band's edge — and
      // beyond the band no candidate stands at all.
      const u = Math.abs(jx - fork[0]) / halfSpan
      if (u >= BUSH_FAUX_BAND) continue
      const weight = 1 - (u / BUSH_FAUX_BAND) ** 2
      if (rng.uniform(0, 1) >= weight) continue
      let handle = tips[0].handle
      let bestd = Infinity
      for (const t of tips) {
        const d = Math.hypot(t.p[0] - jx, t.p[1] - jy)
        if (d < bestd) {
          bestd = d
          handle = t.handle
        }
      }
      pads.push({
        c: [jx, jy],
        handle,
        rx: BUSH_FAUX_PAD_RX,
        ry: BUSH_FAUX_PAD_RY,
        n: 0,
        faux: true,
      })
    }
  }
  return pads
}

export function growTree(
  elements: readonly BenchElement[],
  crosses: ReadonlyArray<readonly [string, string]> = [],
  twigSpecs: readonly BenchTwigSpec[] = [],
  opts: {
    habit?: 'bench' | 'wide'
    trunk?: TrunkSpec
  } = {},
): GrownTree {
  const trunk = buildTrunk(opts.trunk)
  const habitP: GrowParams = opts.habit === 'wide' ? WIDE_PARAMS : PARAMS
  // A bush's laterals answer to its fork (BUSH_LIFT and
  // BUSH_WIRE_BEND, above, are the rates they turn at):
  // the rate substitution keys on the trunk FORM, not the
  // habit, so the Bench's project tree, the sheet's whole
  // bush and a project's portrait all grow their laterals
  // the bush's way, while every tree-form and spec-less
  // grow keeps its parameters untouched. The fork spread
  // is NOT substituted: the end forks turn upward under
  // the bush's own generation-1 lift rate, dealt at the
  // habit's full spread. The laterals' DIRECTIONS are
  // dealt per element in the loop below, as offsets from
  // the main that carries each one.
  const P: GrowParams =
    trunk.form === 'bush'
      ? { ...habitP, lift: BUSH_LIFT, wireBend: BUSH_WIRE_BEND }
      : habitP
  const out: GrowCollector = { wood: [], twigs: [], anchors: new Map() }
  /** A bush lateral's facts for the FAN dealing below (the
   *  bush's risers and diagonals, dealt once every lateral
   *  stands): its dealt parameters, its own grown reach, and
   *  the fountain profile at its station — the riser gate's
   *  terms, exactly as the founding riser dealing read them
   *  in this loop. */
  interface FanFacts {
    el: BenchElement
    elP: GrowParams
    own: number
    target: number
    armLen: number
  }
  const fanFacts = new Map<string, FanFacts>()
  const crossPartner = new Map<string, string>()
  for (const [a, b] of crosses) {
    crossPartner.set(a, b)
    crossPartner.set(b, a)
  }
  const primaries = new Map<string, Pt[]>()
  for (const el of elements) {
    out.anchors.set(el.handle, [])
    const rng = seedRng('grammar5', el.handle)
    const { point: start, tangent } = trunk.pointAt(el.tGrow, el.side)
    const elev = Math.max(12.0, Math.min(44.0, el.elev))
    let phi: number
    let elP = P
    if (trunk.form === 'bush') {
      // A lateral's direction is an OFFSET FROM ITS MAIN
      // (founder's branch drawing, 2026-12-03; the fork-keyed
      // rebuild after the two-skeletons diagnosis): the main
      // at the lateral's own station sets the base direction
      // — the arm's tangent, in grow()'s phi measure — and
      // the record's elevation, clamped to its dealt band as
      // before, is now the angle the lateral RISES from that
      // main toward the vertical: the drawing's branches
      // fork UP off the shallow mains, so the offset turns
      // the lateral from its main's line toward straight
      // up, on the main's own side. In the founder's
      // underside-obtuse measure the lateral leaves its
      // main at 180° − elev between their lines (an acute
      // opening of elev from the main's line); with the
      // mains at 15° elevation (75° off vertical), a
      // lateral's start stands 75° − elev off vertical —
      // on B1, ≈41–50° up off the mains. The lateral then
      // eases toward its REST direction — the same offset
      // stepped in by 1/φ — which grow() takes as the
      // generation-0 lift target, so the whole run is an
      // interpolation between two fork-derived directions
      // and a change to the fork geometry moves every
      // lateral with it. Nothing in the dealing names an
      // absolute angle any more: the elevation clamp is
      // the offset's band, not an angle universe.
      const mainPhi = (Math.atan2(-tangent[1], tangent[0]) * 180) / Math.PI
      phi = mainPhi + el.side * elev
      elP = { ...P, liftTarget: mainPhi + el.side * elev * INV_PHI }
    } else {
      phi = el.side > 0 ? elev : 180.0 - elev
    }
    if (crossPartner.has(el.handle)) phi += 5.0 * (phi < 90 ? 1 : -1)
    const length = el.lenOld * PARAMS.lenScale[el.register] * PARAMS.globalLen
    const pts = grow(start, phi, length, 0, el, rng, out, true, elP)
    primaries.set(el.handle, pts)
    out.wood.push({
      pts,
      // A bush's laterals paint at the converged branch
      // width (BUSH_BRANCH_*_W, above): above the fork the
      // whole branch system shares one thickness. Every
      // other grow keeps the register's own wood width.
      wRoot:
        trunk.form === 'bush' ? BUSH_BRANCH_ROOT_W : PARAMS.woodW[el.register],
      wTip: trunk.form === 'bush' ? BUSH_BRANCH_TIP_W : 0.7,
      gen: 0,
      handle: el.handle,
      register: el.register,
    })
    if (trunk.form === 'bush') {
      // The lateral's facts for the FAN dealing below: the
      // arm it rides and its own grown reach — the tallest
      // tip its grown subtree (itself included) already
      // stands at, as a height above the fork — against the
      // fountain profile at its station. Which laterals
      // carry a riser is decided there, on these terms,
      // exactly as the founding riser dealing decided it
      // here in the loop.
      const fork = trunk.fork!
      const armTip = trunk.lines[el.side > 0 ? 1 : 0]
      const armEnd = armTip[armTip.length - 1]
      const armLen = Math.hypot(armEnd[0] - fork[0], armEnd[1] - fork[1])
      let own = fork[1] - pts[pts.length - 1][1]
      for (const w of out.wood) {
        if (w.handle !== el.handle || w.gen === 0) continue
        own = Math.max(own, fork[1] - w.pts[w.pts.length - 1][1])
      }
      fanFacts.set(el.handle, {
        el,
        elP,
        own,
        target: armLen * (BUSH_RISER_CROWN - BUSH_RISER_STEP * el.tGrow),
        armLen,
      })
    }
  }
  /** The fan's adopted wood — the MIDDLE dealing's
   *  carriers (buildBushMiddlePads), collected by the fan
   *  dealing below as each stem is adopted. Bush-form
   *  grows only; every other grow leaves it empty. */
  const fanWood: WoodEntry[] = []
  if (trunk.form === 'bush') {
    // The bush's FAN (founder, 2026-12-03 23:24 — the
    // centre-attach annotation: a red V drawn on the table
    // render, from the fork to the two central riser tips):
    // "Have the tips of the inner main branches stay where
    // they are but have it attach to the trunk considerably
    // closer to the middle. Then adjust the branches
    // between the center and outer ones to distribute
    // accordingly by angle and attachment to the branch."
    //
    // The bush's growth-form stems — its RISERS
    // (BUSH_RISER_*) and DIAGONALS (BUSH_DIAGONAL_*) — are
    // dealt here as ONE fan off the fork, once every
    // lateral stands:
    //
    // - The riser GATE is the founding dealing's: a lateral
    //   carries a riser where the fountain profile at its
    //   station stands clear of its own grown reach.
    // - The CENTRAL riser — the innermost carrier's, one
    //   per side — re-roots at the FORK itself: its stem is
    //   re-dealt from the fork onto the very tip the
    //   founding dealing (at its lateral's foot) gave it,
    //   solved against grow() under its own seed, so the
    //   tip stays where it was and the stem redraws as the
    //   annotation's V. Its forks are dealt by the grammar
    //   from the new stem, as always.
    // - The MIDDLE stems — the side's other risers and its
    //   diagonal — are ordered centre→outer by the tips
    //   their founding dealings give them (no stem crosses
    //   another) and re-dealt at GRADUATED stations: their
    //   feet divide the span from the fork to the side's
    //   outermost lateral station evenly, so no two feet
    //   crowd one station and no gap yawns before the
    //   outers. A middle riser stands ON THE MAIN at its
    //   station under its lateral's handle — its direction
    //   the main's own pulled toward vertical (the riser's
    //   lean, read off the main), its length dealt so its
    //   crown lands on the fountain profile read at the
    //   station it stands at. The diagonal keeps its
    //   fork-keyed offset and reach; only its foot moves
    //   to the fan's station, its host still lending the
    //   handle and register.
    //
    // Every fan stem grows into a SCRATCH collector: its
    // wood and fan twigs join the form — they paint, their
    // tips crown with canopy clusters like every branch
    // end, and they stand in their handles' branch lines
    // for attribution — but its fan anchors are NOT
    // collected, so it deals no anchor foliage. The masses
    // (and with them the coverage metric and the depth
    // derivation's layers) remain the record's own; the
    // fan is bare stems, blossom only at their ends — and,
    // since the founder's middle direction (2026-12-04
    // 13:42), the MIDDLE dealing's pads along their runs
    // (buildBushMiddlePads, above), dealt from the adopted
    // wood collected here.
    const fork = trunk.fork!
    const newScratch = (): GrowCollector => ({
      wood: [],
      twigs: [],
      anchors: new Map(),
    })
    const adopt = (scratch: GrowCollector): void => {
      // A fan stem paints at the converged branch width
      // (BUSH_BRANCH_*_W): one thickness above the fork.
      // Its own forks keep the grammar's widths.
      for (const w of scratch.wood) {
        if (w.gen === 1) {
          w.wRoot = BUSH_BRANCH_ROOT_W
          w.wTip = BUSH_BRANCH_TIP_W
        }
      }
      out.wood.push(...scratch.wood)
      out.twigs.push(...scratch.twigs)
      // The adopted wood — the stem and the forks it grew —
      // is the MIDDLE dealing's carrier set (buildBushMiddlePads,
      // above): the form's central branches, kept as they are
      // adopted so the dealing reads exactly the wood that
      // stands. Trial grows (the founding dealing's reads,
      // the central riser's misses) are never adopted, so
      // they never carry foliage.
      fanWood.push(...scratch.wood)
    }
    /** The tip of a scratch grow's own stem (its one
     *  generation-1 entry; its children are generation 2). */
    const stemTip = (scratch: GrowCollector): Pt => {
      const stem = scratch.wood.find((w) => w.gen === 1)!
      return stem.pts[stem.pts.length - 1]
    }
    /** A riser grown the founding way: at its lateral's
     *  foot (BUSH_RISER_FOOT of its run), the lateral's own
     *  direction there pulled toward vertical, its length
     *  dealt so its crown lands on the fountain profile.
     *  The fan grows it to READ the tip that dealing gives
     *  the riser — the central riser's unmoved anchor, and
     *  the middle stems' ordering measure. */
    const growRiserAtLateral = (facts: FanFacts): GrowCollector => {
      const prim = primaries.get(facts.el.handle)!
      const { point: foot, tangent: footTan } = pointAlongPath(
        prim,
        BUSH_RISER_FOOT,
      )
      const localPhi = (Math.atan2(-footTan[1], footTan[0]) * 180) / Math.PI
      const riserPhi = 90 + (localPhi - 90) * BUSH_RISER_LEAN
      const riserLen =
        (facts.target - (fork[1] - foot[1])) / BUSH_RISER_CROWN_REACH
      const scratch = newScratch()
      grow(
        foot,
        riserPhi,
        riserLen,
        1,
        facts.el,
        seedRng('grammar5', facts.el.handle, 'riser'),
        scratch,
        true,
        facts.elP,
      )
      return scratch
    }
    /** The central riser, re-dealt from the fork onto the
     *  tip the founding dealing gave it: (direction,
     *  length) solved against grow() itself — trial grows
     *  under the riser's own seed, the chord rotated toward
     *  the wanted tip and the length rescaled by the
     *  chords' ratio each round — until the stem grown
     *  from the fork ends where the riser ended. The
     *  winning trial IS the dealing (same seed, same
     *  grammar), so the stem that stands is ordinary grown
     *  wood. */
    const growCentralRiser = (
      facts: FanFacts,
      tipWanted: Pt,
    ): GrowCollector => {
      const el = facts.el
      const angOf = (p: Pt): number =>
        Math.atan2(-(p[1] - fork[1]), p[0] - fork[0])
      const wanted = Math.hypot(tipWanted[0] - fork[0], tipWanted[1] - fork[1])
      let phi = (angOf(tipWanted) * 180) / Math.PI
      let len = wanted * 1.02
      let best: GrowCollector | null = null
      let bestErr = Infinity
      for (let iter = 0; iter < 16; iter++) {
        const scratch = newScratch()
        grow(
          fork,
          phi,
          len,
          1,
          el,
          seedRng('grammar5', el.handle, 'riser'),
          scratch,
          true,
          facts.elP,
        )
        const tip = stemTip(scratch)
        const err = Math.hypot(tipWanted[0] - tip[0], tipWanted[1] - tip[1])
        if (err < bestErr) {
          bestErr = err
          best = scratch
        }
        if (err < 0.05) break
        let dDeg = ((angOf(tipWanted) - angOf(tip)) * 180) / Math.PI
        dDeg = ((dDeg + 540) % 360) - 180
        phi += dDeg
        len *=
          wanted /
          Math.max(1e-6, Math.hypot(tip[0] - fork[0], tip[1] - fork[1]))
      }
      return best!
    }
    for (const side of [-1, 1] as const) {
      const sideEls = elements.filter((e) => e.side === side)
      if (!sideEls.length) continue
      const armLine = trunk.lines[side > 0 ? 1 : 0]
      const armEnd = armLine[armLine.length - 1]
      const armLen = Math.hypot(armEnd[0] - fork[0], armEnd[1] - fork[1])
      /** The side's diagonal at a station of its main: the
       *  fork-keyed offset, the dealt reach, the grammar's
       *  gentle lift — the founding dealing, at the
       *  station it is given. */
      const growDiagonalAt = (
        host: BenchElement,
        station: number,
      ): GrowCollector => {
        const { point: foot, tangent } = trunk.pointAt(station, side)
        const mainPhi = (Math.atan2(-tangent[1], tangent[0]) * 180) / Math.PI
        const diagP: GrowParams = {
          ...P,
          lift: [P.lift[0], BUSH_DIAGONAL_LIFT, P.lift[2]],
        }
        const scratch = newScratch()
        grow(
          foot,
          mainPhi + side * BUSH_DIAGONAL_OFFSET_DEG,
          BUSH_DIAGONAL_REACH * armLen,
          1,
          { handle: host.handle, register: host.register },
          seedRng('grammar5', host.handle, 'diagonal'),
          scratch,
          true,
          diagP,
        )
        return scratch
      }
      const carriers = sideEls.filter((e) => {
        const f = fanFacts.get(e.handle)!
        return f.target - f.own >= BUSH_RISER_CLEARANCE * f.armLen
      })
      const central = carriers.reduce<BenchElement | null>(
        (a, e) => (a === null || e.tGrow < a.tGrow ? e : a),
        null,
      )
      if (central) {
        const facts = fanFacts.get(central.handle)!
        adopt(growCentralRiser(facts, stemTip(growRiserAtLateral(facts))))
      }
      type Middle =
        | { kind: 'riser'; facts: FanFacts; tipDx: number }
        | { kind: 'diagonal'; host: BenchElement; tipDx: number }
      const middles: Middle[] = []
      for (const e of carriers) {
        if (central && e.handle === central.handle) continue
        const facts = fanFacts.get(e.handle)!
        middles.push({
          kind: 'riser',
          facts,
          tipDx: Math.abs(stemTip(growRiserAtLateral(facts))[0] - fork[0]),
        })
      }
      // The diagonal's host: the side's lateral nearest the
      // main's middle lends its handle and register, as it
      // always has — the fan moves its foot, not its name.
      const host = sideEls
        .slice()
        .sort(
          (a, b) =>
            Math.abs(a.tGrow - BUSH_DIAGONAL_STATION) -
            Math.abs(b.tGrow - BUSH_DIAGONAL_STATION),
        )[0]
      middles.push({
        kind: 'diagonal',
        host,
        tipDx: Math.abs(stemTip(growDiagonalAt(host, host.tGrow))[0] - fork[0]),
      })
      middles.sort(
        (a, b) =>
          a.tipDx - b.tipDx ||
          (a.kind === b.kind ? 0 : a.kind === 'riser' ? -1 : 1),
      )
      const outerStation = Math.max(...sideEls.map((e) => e.tGrow))
      middles.forEach((m, i) => {
        const station = (outerStation * (i + 1)) / (middles.length + 1)
        if (m.kind === 'diagonal') {
          adopt(growDiagonalAt(m.host, station))
          return
        }
        // A middle riser stands ON THE MAIN at the fan's
        // station, under its lateral's handle: its
        // direction the main's own direction there pulled
        // toward vertical — the riser's lean, read off the
        // main instead of the lateral — and its length
        // dealt so its crown lands on the fountain profile
        // read at the station it stands at.
        const facts = m.facts
        const { point: foot, tangent } = trunk.pointAt(station, side)
        const mainPhi = (Math.atan2(-tangent[1], tangent[0]) * 180) / Math.PI
        const riserPhi = 90 + (mainPhi - 90) * BUSH_RISER_LEAN
        const target =
          armLen * (BUSH_RISER_CROWN - BUSH_RISER_STEP * station)
        const riserLen =
          (target - (fork[1] - foot[1])) / BUSH_RISER_CROWN_REACH
        const scratch = newScratch()
        grow(
          foot,
          riserPhi,
          riserLen,
          1,
          facts.el,
          seedRng('grammar5', facts.el.handle, 'riser'),
          scratch,
          true,
          facts.elP,
        )
        adopt(scratch)
      })
    }
  }
  // apex shoot: the trunk's own continuation, no element owns it.
  // A tree trunk has one tip to continue; a bush's Y has two arm
  // tips and no single apex — the arms are its leaders, so the
  // bush grows no apex shoot.
  out.anchors.set('apex', [])
  if (trunk.form !== 'bush') {
    const { point: tip, tangent: tan } = trunk.pointAt(1.0, 1)
    const elApex = { handle: 'apex', register: 'pencil' as GeometryRegister }
    const rngApex = seedRng('grammar5', 'apex')
    const phiApex = (Math.atan2(-tan[1], tan[0]) * 180) / Math.PI
    const apexPts = grow(tip, phiApex, 34.0, 1, elApex, rngApex, out, false, P)
    out.wood.push({ pts: apexPts, wRoot: 1.6, wTip: 0.4, gen: 1, handle: 'apex', register: 'pencil' })
  }
  // Record twigs (the grammar's third level): each grows from its
  // parent's primary — or the trunk, for a project standing as its
  // own tree — with grow() at generation 2, the machinery's finest
  // register: thinnest wood (1.15 -> 0.28), its own fan twigs, and
  // anchors under the task's own handle, so foliage pads cluster
  // per task. Each twig's seed is its own handle's, exactly as a
  // branch's is; the fork angle is dealt from the same uniform the
  // grammar's children draw their spread from. With no twig specs
  // the grown tree is the canonical one, untouched — the harness
  // equivalence in growth.test.ts grows without specs.
  const recordTwigs: RecordTwig[] = []
  const twigElements: BenchElement[] = []
  for (const spec of twigSpecs) {
    const parentPts =
      spec.parentHandle === null ? trunk.path : primaries.get(spec.parentHandle)
    if (!parentPts || parentPts.length < 2) continue
    // A trunk twig's station runs along the trunk form: the tree's
    // S, or — for a bush — the fork arm on the twig's own side.
    const { point: start, tangent: tan } =
      spec.parentHandle === null
        ? trunk.pointAt(spec.station, spec.fork)
        : pointAlongPath(parentPts, spec.station)
    out.anchors.set(spec.handle, [])
    const rng = seedRng('grammar5', spec.handle)
    const tanPhi = (Math.atan2(-tan[1], tan[0]) * 180) / Math.PI
    let phi = tanPhi + spec.fork * rng.uniform(34, 52)
    phi += (90.0 - phi) * 0.07
    phi = Math.max(-18.0, Math.min(198.0, phi))
    const length = spec.lenOld * PARAMS.lenScale[spec.register] * PARAMS.globalLen
    const el = { handle: spec.handle, register: spec.register }
    const pts = grow(start, phi, length, 2, el, rng, out, true, P)
    recordTwigs.push({
      pts,
      handle: spec.handle,
      parentHandle: spec.parentHandle,
      register: spec.register,
    })
    twigElements.push({
      handle: spec.handle,
      register: spec.register,
      side: spec.fork,
      tGrow: spec.station,
      elev: 0,
      lenOld: spec.lenOld,
      sprite: spec.sprite,
    })
  }
  const built = buildPads([...elements, ...twigElements], out.anchors, crosses)
  let padsByHandle = built.padsByHandle
  let bridges = built.bridges
  let canopyPads = buildCanopyPads(out.wood)
  // The coverage dealing, at the mass factor (founder ruling,
  // 2026-12-03; dealCoveragePads above): a bench-habit
  // TREE-form grow's ANCHOR foliage is re-dealt over twice the
  // vertical range along the branches that dealt it, BEFORE
  // the depth derivation below reads the bunches, so the back
  // layer is dealt against the canopy as it will stand.
  // CANOPY pads are not dealt: a tip cluster anchors at its
  // branch's outermost point (the founder's placement rule,
  // 2026-12-03 15:50), and sliding it along the branch would
  // break the anchor it stands on. The dealing reaches the
  // canopy only at the mass factor, exactly as it reaches the
  // bridges — which are likewise not dealt: each belongs to
  // two branches, so it is rebuilt from the dealt bunches by
  // buildBridges, at the mass factor. Bush, spec-less and
  // wide-habit grows are never dealt (the ruling's gate,
  // above).
  const coverageDealt =
    opts.trunk?.form === 'tree' && (opts.habit ?? 'bench') === 'bench'
  if (coverageDealt) {
    const branchLines = branchLinesByHandle(out.wood, out.twigs)
    const dealt = dealCoveragePads(
      [...padsByHandle.values()].flat(),
      branchLines,
      trunk.path[0][1],
    )
    let idx = 0
    const dealtByHandle = new Map<string, Pad[]>()
    for (const [h, pads] of padsByHandle) {
      dealtByHandle.set(h, dealt.slice(idx, idx + pads.length))
      idx += pads.length
    }
    padsByHandle = dealtByHandle
    canopyPads = canopyPads.map((p) => ({
      ...p,
      ry: p.ry * TREE_FOLIAGE_VERTICAL_MASS,
    }))
    bridges = buildBridges(padsByHandle, crosses).map((p) => ({
      ...p,
      ry: p.ry * TREE_FOLIAGE_VERTICAL_MASS,
    }))
  }
  // The bush's BALANCE dealing (founder, 2026-12-03 22:42;
  // balanceBushPads above): a bush-form grow's full-strength
  // foliage is re-weighted toward the middle of the form —
  // the edges quieter, the centre richer, the total the
  // record's own — BEFORE the depth derivation below reads
  // the bunches, so the back layer is dealt against the
  // canopy as it will stand, exactly as the coverage dealing
  // precedes the derivation on the Bench tree. Tree-form and
  // spec-less grows are never balanced.
  let balanceWeights: BushBalanceWeights | null = null
  if (trunk.form === 'bush') {
    const bal = balanceBushPads(
      padsByHandle,
      bridges,
      canopyPads,
      trunk.fork![0],
    )
    padsByHandle = bal.padsByHandle
    bridges = bal.bridges
    canopyPads = bal.canopyPads
    balanceWeights = bal.weights
  }
  const bunches = [...[...padsByHandle.values()].flat(), ...bridges]
  // Depth pads anchor to the trunk the tree actually grew on
  // (buildTrunkDepthPads): behind that trunk, in the vertical
  // gaps between its layers. Both painter-facing sets carry the
  // one derivation — the placement rule no longer splits by
  // pairing.
  const derivedDepth = buildTrunkDepthPads(bunches, trunk.lines)
  // The mass factor reaches the back layer too (the ruling's
  // own enumeration): under the coverage gate the derived
  // blocks stand at ×1.25 vertical radius — the study's MASS
  // treatment of its depth pads, at the blend's strength.
  // Every other grow keeps the derivation's own size.
  const derivedDepthPads = coverageDealt
    ? derivedDepth.map((p) => ({ ...p, ry: p.ry * TREE_FOLIAGE_VERTICAL_MASS }))
    : derivedDepth
  // The bush's blocks settle onto their mains (the balance
  // dealing's second half): no block hangs below the line
  // the canopy stands on. Every other grow keeps the
  // derivation's blocks exactly as dealt.
  const depthPads = balanceWeights
    ? settleBushDepthPads(derivedDepthPads, trunk, balanceWeights)
    : derivedDepthPads
  // Provenance (founder correction, 2026-12-04 11:42,
  // restated at his clarification of 14:00): the record's
  // own sets — anchor bunches, bridges, tip clusters —
  // are all the record dealt, re-weighted toward the
  // middle by the balance dealing above, exactly the
  // foliage sources the tree carries. The one exception
  // is the founder's own: the FAUX layer dealt below —
  // his name for the dispersed filler, struck at 11:42
  // under a banning reading and restored at 14:00 as his
  // named exception, assigned to the middle — procedural
  // fill standing in its own set, never in the record's.
  // The MIDDLE dealing (founder, 2026-12-04 13:42;
  // buildBushMiddlePads above): foliage assigned along
  // the fan stems' own wood — the form's central
  // branches — under their own handles. Dealt last, from
  // the adopted fan wood and the grown wood's half-reach,
  // so no earlier dealing's terms move: the balance
  // dealing's sets keep their centres and their conserved
  // total, the depth derivation has already read the
  // bunches it reads, and the middle's mass is this
  // dealing's own addition, standing on real branches.
  const middlePads =
    trunk.form === 'bush' && trunk.fork
      ? buildBushMiddlePads(
          fanWood,
          trunk.fork,
          Math.max(
            0,
            ...out.wood.flatMap((w) =>
              w.pts.map((p) => Math.abs(p[0] - trunk.fork![0])),
            ),
          ),
        )
      : []
  // The FAUX dealing (founder, 2026-12-04 14:00;
  // buildBushFauxPads above): the dispersed filler —
  // his "faux foliage" — restored as his named exception
  // to the 11:42 provenance rule and assigned to the
  // middle: dealt over the central canopy, behind
  // everything, filling the gaps between the record
  // foliage's columns. Dealt last, from the grown wood
  // alone, so no earlier dealing's terms move: the
  // balance dealing's sets keep their centres and their
  // conserved total, the middle dealing's pads stand as
  // dealt, and the depth derivation has already read
  // the bunches it reads — it never reads this set.
  const fauxPads =
    trunk.form === 'bush' ? buildBushFauxPads(out.wood, trunk) : undefined
  return {
    primaries,
    wood: out.wood,
    twigs: out.twigs,
    recordTwigs,
    anchors: out.anchors,
    padsByHandle,
    canopyPads,
    middlePads,
    fauxPads,
    bridges,
    depthPads,
    depthPadsVertical: depthPads,
    trunkPath: trunk.path,
    trunkArm: trunk.arm,
    coverageDealt,
  }
}

/* ------------------------------------------------------------------ */
/* Canopy — foliage coverage from the developed structure itself     */
/* ------------------------------------------------------------------ */

/**
 * The canopy's tip clusters (founder rule, 2026-12-03 15:50):
 * a branch's foliage SPAWNS AT THE BRANCH'S OUTERMOST POINT —
 * its tip — and clusters around it. The tips of one handle's
 * generation-1/2 branches are clustered by the machinery's
 * own merge (PARAMS.padMerge, the running-centroid merge
 * clusterPads deals from), and each cluster's pad takes the
 * size clusterPads' formula deals a bunch of that spread.
 * One machinery difference from clusterPads, deliberate: NO
 * small-cluster fold. clusterPads folds a bunch of fewer
 * than three anchors into its nearest neighbour — sound for
 * twig anchors, which are many to a branch, but a branch tip
 * is ONE point: folding would strip a lone branch of the
 * cluster its own tip dealt and leave its foliage standing
 * on a neighbour's tip instead. Every tip cluster here
 * stands, however small.
 */
function clusterTipPads(handle: string, tips: readonly Pt[]): Pad[] {
  const raw: Array<{ c: Pt; pts: Pt[] }> = []
  for (const a of tips) {
    let best: { c: Pt; pts: Pt[] } | null = null
    let bestd = PARAMS.padMerge
    for (const pd of raw) {
      const dd = Math.hypot(a[0] - pd.c[0], a[1] - pd.c[1])
      if (dd < bestd) {
        best = pd
        bestd = dd
      }
    }
    if (best === null) {
      raw.push({ c: a, pts: [a] })
    } else {
      best.pts.push(a)
      const n = best.pts.length
      best.c = [best.c[0] + (a[0] - best.c[0]) / n, best.c[1] + (a[1] - best.c[1]) / n]
    }
  }
  return raw.map((pd) => {
    const xs = pd.pts.map((p) => p[0])
    const ys = pd.pts.map((p) => p[1])
    const sx = pd.pts.length > 1 ? (Math.max(...xs) - Math.min(...xs)) / 2 : 10.0
    const sy = pd.pts.length > 1 ? (Math.max(...ys) - Math.min(...ys)) / 2 : 8.0
    return {
      c: pd.c,
      handle,
      rx: Math.max(15.0, Math.min(40.0, sx * 1.25 + 11)),
      ry: Math.max(12.0, Math.min(34.0, sy * 1.25 + 9)),
      n: pd.pts.length,
    }
  })
}

/**
 * The canopy (Ruling 3, placement corrected by the founder's
 * tip rule, 2026-12-03 15:50): foliage coverage derived from
 * the developed WOOD itself — one cluster at the OUTERMOST
 * POINT of every generation-1/2 branch, clustered around
 * that tip (clusterTipPads). More developed structure — more
 * branches, each ending in a tip — therefore yields more
 * canopy, monotonically; a bare sapling yields almost none.
 * The clusters stand at the branches' own ends, so the
 * canopy's coverage follows the structure's reach exactly:
 * nothing is dealt along the wood, and nothing stands where
 * no branch ends. This layer is a product-side derivation
 * over the canonical geometry (like the §9 paint-time
 * widths): it is NOT part of the Python harness's grammar
 * dump, and the parity suite pins the grammar geometry it
 * derives from.
 *
 * The placement this replaces sampled points ALONG each
 * branch and clustered those — foliage spread over the
 * branch's whole run. The founder's rule is the tip: "have
 * the foliage spawn at the outermost point of its respective
 * branch initially and then cluster around it."
 */
export function buildCanopyPads(wood: readonly WoodEntry[]): Pad[] {
  const tips = new Map<string, Pt[]>()
  for (const w of wood) {
    if (w.gen === 0) continue
    const arr = tips.get(w.handle) ?? []
    arr.push(w.pts[w.pts.length - 1])
    tips.set(w.handle, arr)
  }
  const pads: Pad[] = []
  for (const [handle, pts] of tips) {
    for (const pad of clusterTipPads(handle, pts)) {
      // Canopy pads hug the wood: cap their spread so coverage reads
      // as a canopy ON the structure, not a cloud around it.
      pads.push({ ...pad, rx: Math.min(pad.rx, 30), ry: Math.min(pad.ry, 24) })
    }
  }
  return pads
}

/* ------------------------------------------------------------------ */
/* Depth pads — interpolated foliage between bunches                 */
/* ------------------------------------------------------------------ */

/** Radial distance from an ellipse pad's centre to its edge along
 *  the unit direction (ux, uy) — the pad's extent that way. */
function padExtentAlong(p: { rx: number; ry: number }, ux: number, uy: number): number {
  const a = ux / p.rx
  const b = uy / p.ry
  return 1 / Math.sqrt(a * a + b * b)
}

/** How far a group's visible mass reaches from its centre along
 *  the unit direction (ux, uy): the furthest member pad's edge
 *  that way. Measured on the member pads themselves, not the
 *  group's bounding ellipse — the ellipse bulges past the mass
 *  toward its corners, and a reach solved against it stops short
 *  of the foliage the eye actually sees. */
function groupExtentToward(g: FoliageGroup, ux: number, uy: number): number {
  let e = 0
  for (const m of g.members) {
    const proj = (m.c[0] - g.c[0]) * ux + (m.c[1] - g.c[1]) * uy
    e = Math.max(e, proj + padExtentAlong(m, ux, uy))
  }
  return e
}

/** One foliage GROUP: a visible blossom mass. clusterPads deals
 *  several overlapping pads per mass, so the group is the union of
 *  pads that touch or overlap along their centre axis, taken as
 *  its bounding ellipse; its handle is its largest member's. */
export interface FoliageGroup {
  c: Pt
  rx: number
  ry: number
  handle: string
  /** The pads whose union this group is — the visible mass the
   *  halfway reach is measured into. The bounding ellipse above
   *  overstates the mass toward its corners, where no pad sits. */
  members: readonly Pad[]
}

export function foliageGroups(bunches: readonly Pad[]): FoliageGroup[] {
  const parent = bunches.map((_, i) => i)
  const find = (i: number): number => {
    while (parent[i] !== i) {
      parent[i] = parent[parent[i]]
      i = parent[i]
    }
    return i
  }
  for (let i = 0; i < bunches.length; i++) {
    for (let j = i + 1; j < bunches.length; j++) {
      const a = bunches[i]
      const b = bunches[j]
      const dx = b.c[0] - a.c[0]
      const dy = b.c[1] - a.c[1]
      const d = Math.hypot(dx, dy)
      if (d <= 0) {
        parent[find(j)] = find(i)
        continue
      }
      const ux = dx / d
      const uy = dy / d
      if (d < padExtentAlong(a, ux, uy) + padExtentAlong(b, ux, uy)) {
        parent[find(j)] = find(i)
      }
    }
  }
  const byRoot = new Map<number, Pad[]>()
  bunches.forEach((p, i) => {
    const root = find(i)
    const arr = byRoot.get(root) ?? []
    arr.push(p)
    byRoot.set(root, arr)
  })
  const groups: FoliageGroup[] = []
  for (const members of byRoot.values()) {
    let minX = Infinity
    let minY = Infinity
    let maxX = -Infinity
    let maxY = -Infinity
    let dominant = members[0]
    for (const m of members) {
      minX = Math.min(minX, m.c[0] - m.rx)
      maxX = Math.max(maxX, m.c[0] + m.rx)
      minY = Math.min(minY, m.c[1] - m.ry)
      maxY = Math.max(maxY, m.c[1] + m.ry)
      if (m.n > dominant.n) dominant = m
    }
    groups.push({
      c: [(minX + maxX) / 2, (minY + maxY) / 2],
      rx: (maxX - minX) / 2,
      ry: (maxY - minY) / 2,
      handle: dominant.handle,
      members,
    })
  }
  return groups
}

/**
 * Depth pads (founder, 2026-12-03): the grown canopy read as sparse
 * and two-dimensional, so arbitrary blocks of foliage now stand
 * BETWEEN the existing foliage groups — at the geometric midpoint
 * of each group and its nearest neighbouring group, sized to REACH
 * INTO each of those groups halfway, bridging them. It is NOT
 * half a group's size — between distant groups the block is large;
 * between groups that already meet past their halfway depth no
 * block is dealt at all.
 *
 * The rule is IN-PLANE (founder clarification, 2026-12-03): the
 * block's centre is the exact 2D midpoint of the two group
 * centres — halfway horizontally AND halfway vertically, each
 * axis separately — and its in-plane extent reaches halfway into
 * EACH group, the groups' depths measured on their member pads
 * (groupExtentToward), not their bounding ellipses. One ellipse
 * centred on the midpoint extends equally toward both groups, so
 * its extent is the FARTHER of the two halfway distances: sizing
 * to the average (the first build) reached halfway into one group
 * and floated short of the other on every asymmetric pair. The
 * only out-of-plane element is the painters' layer: behind the
 * wood in every table-side instance (see DepthLayer in paint.ts).
 *
 * Pure rendering depth: the derivation reads ONLY bunch geometry
 * (the anchor pads and bridge pads, grouped into the masses they
 * form; canopy pads are coverage dressing along the wood, not
 * groups). No record, no dimension, no new foliage where no group
 * stands: a tree with fewer than two groups gains none. Like the
 * canopy, this is a product-side derivation over the canonical
 * geometry, not part of the Python harness's grammar dump. The
 * positions are computed once, here; which layer they paint on is
 * the painters' law, stated at DepthLayer in paint.ts.
 *
 * PAIRING (founder correction, 2026-12-03): one derivation, two
 * pairings. 'nearest' (the default) pairs each group with its
 * nearest neighbour in any direction. 'vertical' admits only a
 * partner predominantly ABOVE or BELOW the group (its vertical
 * separation strictly exceeds its horizontal) — the layer
 * immediately above or below it in the vertical stack.
 *
 * This free-standing derivation is now the BRANCH PORTRAIT's
 * own: a single branch has no trunk to anchor to, so its blocks
 * stand between its own bunches at their midpoints. A whole
 * grown tree's depth pads come from buildTrunkDepthPads
 * instead (founder correction, 2026-12-03): on a tree the free
 * midpoint is the wrong reference — the blocks belong behind
 * the trunk itself, in the vertical gaps along it.
 */
export type DepthPairing = 'nearest' | 'vertical'

export function buildDepthPads(
  bunches: readonly Pad[],
  pairing: DepthPairing = 'nearest',
): Pad[] {
  const bunchesG = foliageGroups(bunches)
  if (bunchesG.length < 2) return []
  // Neighbouring = nearest ELIGIBLE by centre distance; unordered
  // pairs, each dealt once, in group order (deterministic).
  // Eligibility is the pairing's: 'nearest' admits every other
  // group; 'vertical' admits only groups predominantly above or
  // below (|dy| > |dx| between centres).
  const eligible = (a: FoliageGroup, b: FoliageGroup): boolean => {
    if (pairing === 'nearest') return true
    const dx = Math.abs(b.c[0] - a.c[0])
    const dy = Math.abs(b.c[1] - a.c[1])
    return dy > dx
  }
  const pairs = new Map<string, readonly [FoliageGroup, FoliageGroup]>()
  for (let i = 0; i < bunchesG.length; i++) {
    let best = -1
    let bestd = Infinity
    for (let j = 0; j < bunchesG.length; j++) {
      if (j === i) continue
      if (!eligible(bunchesG[i], bunchesG[j])) continue
      const dd = Math.hypot(
        bunchesG[j].c[0] - bunchesG[i].c[0],
        bunchesG[j].c[1] - bunchesG[i].c[1],
      )
      if (dd < bestd) {
        bestd = dd
        best = j
      }
    }
    if (best < 0) continue
    const lo = Math.min(i, best)
    const hi = Math.max(i, best)
    pairs.set(`${lo}:${hi}`, [bunchesG[lo], bunchesG[hi]])
  }
  const out: Pad[] = []
  for (const [a, b] of pairs.values()) {
    const dx = b.c[0] - a.c[0]
    const dy = b.c[1] - a.c[1]
    const d = Math.hypot(dx, dy)
    if (d <= 0) continue
    const ux = dx / d
    const uy = dy / d
    // Distance from the midpoint to the point halfway INTO each
    // group along the axis, the group's depth measured on its
    // member pads (groupExtentToward). Non-positive means the
    // midpoint already sits past that group's halfway depth —
    // the groups meet on their own and no bridge is dealt.
    const reachA = d / 2 - groupExtentToward(a, ux, uy) / 2
    const reachB = d / 2 - groupExtentToward(b, -ux, -uy) / 2
    if (reachA <= 0 || reachB <= 0) continue
    // One ellipse centred on the midpoint extends equally toward
    // both groups, so its extent along the axis is the FARTHER
    // halfway distance — the nearer group is sunk into past its
    // halfway point by exactly the difference, inside foliage
    // that covers it. (Averaging the reaches, as the first build
    // did, fell short of one side of every asymmetric pair.)
    const r = Math.max(reachA, reachB)
    out.push(
      depthBlockPad([(a.c[0] + b.c[0]) / 2, (a.c[1] + b.c[1]) / 2], ux, uy, r, a, b),
    )
  }
  return out
}

/**
 * One depth block: an ellipse centred at `centre` whose radial
 * extent along the unit axis (ux, uy) is exactly r and along the
 * perpendicular is r·k, k the pair's mean bunch aspect — solved
 * for (rx, ry) exactly where the solve is sound. Shared by the
 * free-standing derivation above and the trunk-anchored one
 * below: a block's SHAPE never depends on which derivation
 * placed it.
 */
function depthBlockPad(
  centre: Pt,
  ux: number,
  uy: number,
  r: number,
  a: FoliageGroup,
  b: FoliageGroup,
): Pad {
  const k = (a.ry / a.rx + b.ry / b.rx) / 2
  const alpha = ux * ux
  const beta = uy * uy
  let rx = r
  let ry = r * k
  const det = alpha * alpha - beta * beta
  if (Math.abs(det) > 1e-9) {
    const X = (alpha / (r * r) - beta / (r * r * k * k)) / det
    const Y = (alpha / (r * r * k * k) - beta / (r * r)) / det
    if (X > 0 && Y > 0) {
      rx = 1 / Math.sqrt(X)
      ry = 1 / Math.sqrt(Y)
    }
  }
  // The solve must actually deliver extent r along the axis:
  // near the diagonal it degenerates, and the unsolved (r, r·k)
  // ellipse falls short along the axis. A circle of radius r
  // delivers r in every direction — take it whenever the solved
  // ellipse misses, runs away, or is not finite.
  if (
    !Number.isFinite(rx) ||
    !Number.isFinite(ry) ||
    rx > 4 * r ||
    ry > 4 * r ||
    Math.abs(padExtentAlong({ rx, ry }, ux, uy) - r) > 1e-6 * Math.max(1, r)
  ) {
    rx = r
    ry = r
  }
  const { handle, pair } = depthBlockAttribution(a, b)
  return { c: centre, handle, pair, rx, ry, n: 0, depthFrom: [a.handle, b.handle] }
}

/** Style attribution for a depth block, following the bridge
 *  idiom: a pair pad over the two bunches' handles, unless a
 *  bunch is the apex (which padStyleFor resolves by its own
 *  rule, never as a pair half) — then the block takes the other
 *  bunch's handle, or the apex's. Shared by every derivation
 *  that deals a block: a block's STYLE never depends on which
 *  derivation placed it. */
function depthBlockAttribution(
  a: FoliageGroup,
  b: FoliageGroup,
): { handle: string; pair?: [string, string] } {
  const ha = a.handle
  const hb = b.handle
  if (ha !== 'apex' && hb !== 'apex' && ha !== hb) {
    return { handle: `${ha}+${hb}`, pair: [ha, hb] }
  }
  if (ha === 'apex' && hb !== 'apex') return { handle: hb }
  return { handle: ha }
}

/**
 * The points halfway INTO a foliage group on one axis, measured
 * from its FACING EDGE on that axis — the edge toward C — to its
 * centre, returned as C-relative signed positions along the axis
 * unit e. One point normally; two when the group's centre sits
 * exactly on C's coordinate for the axis (both edges face C
 * then). Depths are measured on the group's member pads
 * (groupExtentToward), never its bounding ellipse: the ellipse
 * bulges past the mass toward its corners, where no foliage
 * sits, and a reach solved against it stops short of the
 * foliage the eye actually sees.
 */
function halfwayPointsOnAxis(g: FoliageGroup, C: Pt, e: Pt): number[] {
  const p = (g.c[0] - C[0]) * e[0] + (g.c[1] - C[1]) * e[1]
  if (p > 0) return [p - groupExtentToward(g, -e[0], -e[1]) / 2]
  if (p < 0) return [p + groupExtentToward(g, e[0], e[1]) / 2]
  return [
    groupExtentToward(g, e[0], e[1]) / 2,
    -groupExtentToward(g, -e[0], -e[1]) / 2,
  ]
}

/** A depth block never reads as a ribbon: past this aspect
 *  (long side : short side) the eye sees a smear laid across
 *  the gap, not a foliage mass standing in it. When a pair's
 *  facing-edge coverage comes out thinner than the cap, the
 *  short side GROWS to it — coverage is a floor, never a
 *  ceiling, so growing only ever tucks the block further into
 *  the layers it bridges. */
const DEPTH_BLOCK_MAX_ASPECT = 2.2

/** The arc fraction of the point on a polyline nearest to p,
 *  with that point and its distance — a group's station along
 *  its trunk line. */
function stationOnPath(
  pts: readonly Pt[],
  p: Pt,
): { t: number; point: Pt; dist: number } {
  const cum: number[] = [0.0]
  for (let i = 1; i < pts.length; i++) {
    cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
  }
  const total = cum[cum.length - 1] || 1.0
  let best = { t: 0, point: pts[0], dist: Infinity }
  for (let i = 1; i < pts.length; i++) {
    const [ax, ay] = pts[i - 1]
    const dx = pts[i][0] - ax
    const dy = pts[i][1] - ay
    const segLen2 = dx * dx + dy * dy
    const a = segLen2 > 0 ? Math.max(0, Math.min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / segLen2)) : 0
    const q: Pt = [ax + dx * a, ay + dy * a]
    const dist = Math.hypot(p[0] - q[0], p[1] - q[1])
    if (dist < best.dist) {
      best = { t: (cum[i - 1] + Math.sqrt(segLen2) * a) / total, point: q, dist }
    }
  }
  return best
}

/**
 * Depth pads ANCHORED TO THE TRUNK (founder correction,
 * 2026-12-03, confirmed verbatim after two misses): the blocks
 * do NOT belong at free 2D midpoints between foliage-group
 * centres — placed there they wall up beside the trunk or float
 * off it in the sky. Each block belongs BEHIND THE TRUNK ITSELF,
 * in the vertical gap between the most immediate vertical
 * layers ALONG THE TRUNK:
 *
 * - the layers are the foliage groups ordered by their station
 *   along a trunk line (TrunkForm.lines — the tree's one curve;
 *   the bush's two stem+arm lines, each group riding the line
 *   that passes nearest it); "most immediate" = adjacent in
 *   that order, never a pair that skips a layer;
 * - the block's centre is the trunk point at the station halfway
 *   between the two layers' stations — ON the trunk's line, its
 *   horizontal position the trunk path's own at that height;
 * - the block OCCUPIES the gap (founder annotation, 2026-12-03:
 *   the blocks stood on the trunk but left the outlined gap
 *   regions showing sky). Its extent on EACH axis — halfway
 *   horizontally AND halfway vertically, each axis separately —
 *   spans the full edge-to-edge distance between the layers'
 *   FACING edges on that axis and continues halfway into EACH
 *   layer, the penetration measured into the layer's depth
 *   from its facing edge, on its member pads
 *   (halfwayPointsOnAxis). The first trunk build keyed the
 *   extent to the layers' centres projected on the trunk
 *   chord: on slanted reaches that left the block short of the
 *   upper layer's halfway depth and far too narrow to fill
 *   the gap sideways. A ribbon guard (DEPTH_BLOCK_MAX_ASPECT)
 *   keeps the shape a mass, and a final uniform growth
 *   guarantees the trunk chord's own halfway measure, so no
 *   reading of the rule is left short.
 *
 * A pair of groups whose free midpoint would fall far from the
 * trunk — two sideways bunches at one height, say — produces no
 * floating block here: their stations coincide, the chord
 * degenerates, and nothing is dealt. A gap the layers already
 * close past halfway around the trunk point deals no block
 * either. The trunk is the reference for every placement; the
 * group centres only set the layers' order and depths. Pure
 * rendering depth, like the derivation above: no record, no
 * dimension, excluded from foliageCoverage.
 */
export function buildTrunkDepthPads(
  bunches: readonly Pad[],
  lines: readonly (readonly Pt[])[],
): Pad[] {
  const groups = foliageGroups(bunches)
  if (groups.length < 2 || lines.length === 0) return []
  interface Placed {
    g: FoliageGroup
    line: number
    t: number
  }
  const placed: Placed[] = groups.map((g) => {
    let best = { line: 0, t: 0, dist: Infinity }
    lines.forEach((line, li) => {
      const s = stationOnPath(line, g.c)
      if (s.dist < best.dist) best = { line: li, t: s.t, dist: s.dist }
    })
    return { g, line: best.line, t: best.t }
  })
  const out: Pad[] = []
  for (let li = 0; li < lines.length; li++) {
    const line = lines[li]
    const layers = placed
      .filter((p) => p.line === li)
      .sort((a, b) => a.t - b.t)
    for (let i = 0; i + 1 < layers.length; i++) {
      const L = layers[i]
      const U = layers[i + 1]
      const PL = pointAlongPath(line, L.t).point
      const PU = pointAlongPath(line, U.t).point
      const dx = PU[0] - PL[0]
      const dy = PU[1] - PL[1]
      const dAxis = Math.hypot(dx, dy)
      if (dAxis < 1e-6) continue
      const ux = dx / dAxis
      const uy = dy / dAxis
      // The block's centre: the trunk point halfway between the
      // layers' stations — on the line by construction.
      const C = pointAlongPath(line, (L.t + U.t) / 2).point
      // Layers at (nearly) ONE station are one layer: two
      // crown masses at the trunk's tip, say, have no vertical
      // gap between them ALONG THE TRUNK, however far apart
      // they sit sideways — bridging them would float a block
      // at a sideways midpoint the trunk never sanctioned.
      // Stations are this derivation's own coordinate; within
      // a sixty-fourth of the trunk's length the two layers
      // stand at one height on it.
      if (U.t - L.t <= 1 / 64) continue
      // The reaches of each layer's halfway depth along the
      // chord, from C: the block is dealt only when at least
      // one side still has a gap along the trunk — when both
      // reaches are spent, the layers already meet past
      // halfway around the trunk point along the chord itself.
      // (One spent reach is fine: a layer whose mass runs
      // along the trunk past C still faces a real gap on the
      // other side, and the per-axis extents below are what
      // fill it.)
      const projU = (U.g.c[0] - C[0]) * ux + (U.g.c[1] - C[1]) * uy
      const projL = (C[0] - L.g.c[0]) * ux + (C[1] - L.g.c[1]) * uy
      const reachU = projU - groupExtentToward(U.g, -ux, -uy) / 2
      const reachL = projL - groupExtentToward(L.g, ux, uy) / 2
      if (reachU <= 0 && reachL <= 0) continue
      // Nor a block where the trunk point already sits past
      // halfway into BOTH layers along their own directions —
      // the masses close around the trunk there on their own,
      // and no back foliage is missing.
      const dirNeed = (g: FoliageGroup): number => {
        const vx = g.c[0] - C[0]
        const vy = g.c[1] - C[1]
        const d = Math.hypot(vx, vy)
        if (d <= 0) return 0
        return d - groupExtentToward(g, -vx / d, -vy / d) / 2
      }
      if (dirNeed(L.g) <= 0 && dirNeed(U.g) <= 0) continue
      // The block's half-extent on each axis: the farther of the
      // two layers' halfway-into points on that axis, measured
      // from their facing edges — so the block spans the whole
      // edge-to-edge gap and sinks halfway into the foliage on
      // either side of it, horizontally and vertically alike.
      const needOn = (e: Pt): number => {
        let need = 0
        for (const g of [L.g, U.g]) {
          for (const h of halfwayPointsOnAxis(g, C, e)) {
            need = Math.max(need, Math.abs(h))
          }
        }
        return need
      }
      let rx = needOn([1, 0])
      let ry = needOn([0, 1])
      // Ribbon guard: past the aspect cap the block reads as a
      // smear across the gap, not a mass standing in it — grow
      // the short side to the cap. Growth only: every coverage
      // floor above still holds.
      if (rx > DEPTH_BLOCK_MAX_ASPECT * ry) ry = rx / DEPTH_BLOCK_MAX_ASPECT
      if (ry > DEPTH_BLOCK_MAX_ASPECT * rx) rx = ry / DEPTH_BLOCK_MAX_ASPECT
      // The trunk chord's own halfway measure, guaranteed: the
      // block's extent along the chord between the layers'
      // line points reaches halfway into EACH layer along it
      // (the reaches whose positivity the straddle check above
      // required). If the per-axis ellipse falls short along
      // the chord, grow it uniformly until it does not.
      const reqChord = Math.max(reachU, reachL)
      if (reqChord > 0) {
        const ext = padExtentAlong({ rx, ry }, ux, uy)
        if (ext < reqChord) {
          const s = reqChord / ext
          rx *= s
          ry *= s
        }
      }
      const { handle, pair } = depthBlockAttribution(L.g, U.g)
      out.push({
        c: C,
        handle,
        pair,
        rx,
        ry,
        n: 0,
        depthFrom: [L.g.handle, U.g.handle],
      })
    }
  }
  return out
}

/** Total foliage coverage of a grown tree (pad ellipse areas,
 *  anchor pads + canopy pads + bridges) — the monotonicity metric:
 *  more developed structure never yields less coverage. */
export function foliageCoverage(grown: GrownTree): number {
  let area = 0
  const add = (p: Pad) => {
    area += Math.PI * p.rx * p.ry
  }
  for (const pads of grown.padsByHandle.values()) pads.forEach(add)
  grown.canopyPads.forEach(add)
  grown.bridges.forEach(add)
  return area
}

/* ------------------------------------------------------------------ */
/* Foliage tints (growth_demo3.pad_tints / seat_tint, stills_v2 TINTS) */
/* ------------------------------------------------------------------ */

/**
 * Foliage tint RGB triples, keyed by seat name — DERIVED from the
 * canonical palette (`council/colors.ts: SEAT_COLORS`) by parsing
 * each canonical hex (`seatRgb`), never a private RGB table.
 *
 * DELIBERATE SEMANTIC EXCLUSION: Severine (the `skeptic` seat) is
 * absent on purpose, not by omission. She is the examiner; her
 * colour never foliates her own Bench (§7). Do not "complete"
 * this map with her row — `SEAT_NAME_TO_SEAT_ID` intentionally
 * has no Severine entry.
 */
const SEAT_NAME_TO_SEAT_ID: Record<string, SeatId> = {
  Rumi: 'mentor',
  Valen: 'champion',
  Maeve: 'guardian',
  Jynx: 'maverick',
  Lucian: 'ambassador',
  Aria: 'conductor',
  // Severine: 'skeptic' deliberately excluded — see note above.
}

export const SEAT_COLOURS: Record<string, [number, number, number]> = Object.fromEntries(
  Object.entries(SEAT_NAME_TO_SEAT_ID).map(([name, id]) => [name, seatRgb(id)]),
)

export const TINTS: Record<number, [[number, number, number], [number, number, number]]> = {
  0: [
    [214, 158, 198],
    [172, 100, 158],
  ],
  1: [
    [230, 138, 152],
    [182, 80, 100],
  ],
  2: [
    [234, 164, 178],
    [190, 100, 118],
  ],
  3: [
    [232, 178, 204],
    [190, 124, 164],
  ],
  4: [
    [220, 170, 214],
    [176, 112, 176],
  ],
}

type RGB = [number, number, number]

function mix(a: RGB, b: RGB, f: number): RGB {
  return [
    Math.trunc(a[0] * (1.0 - f) + b[0] * f),
    Math.trunc(a[1] * (1.0 - f) + b[1] * f),
    Math.trunc(a[2] * (1.0 - f) + b[2] * f),
  ]
}

function saturate(rgb: RGB, f = 1.45): RGB {
  const m = (rgb[0] + rgb[1] + rgb[2]) / 3.0
  return [
    Math.max(0, Math.min(255, Math.trunc(m + (rgb[0] - m) * f))),
    Math.max(0, Math.min(255, Math.trunc(m + (rgb[1] - m) * f))),
    Math.max(0, Math.min(255, Math.trunc(m + (rgb[2] - m) * f))),
  ]
}

export function seatTint(basePetal: RGB, baseCentre: RGB, seat: string): [RGB, RGB] {
  const sc = saturate(SEAT_COLOURS[seat])
  const petal = mix(basePetal, sc, 0.62)
  const deep: RGB = [Math.trunc(sc[0] * 0.8), Math.trunc(sc[1] * 0.8), Math.trunc(sc[2] * 0.8)]
  const centre = mix(baseCentre, deep, 0.66)
  return [petal, centre]
}

export interface PadStyle {
  spacing: number
  tints: Array<[RGB, RGB]>
  density: number
}

/**
 * The foliage rule (Consolidation Rulings 3 + 6, 2026-12-02, with the
 * founder's pink clarification of the same evening): foliage is
 * NEUTRAL — the pink family throughout (pink is neutral because no
 * seat uses pink; "neutral" never means grey/cream) — dense and
 * naturalistic. Density and colour encode NO score: there is no
 * seat-colour tinting and no 1.0/0.65 density step. A style therefore
 * exists for EVERY pad the structure grows (anchor pads, canopy
 * pads, bridge pads alike); coverage — how much foliage there is —
 * is carried by the structure itself (buildCanopyPads), never by a
 * per-pad density. The `discussion` map (attention: which seats'
 * readings touch a task) is still computed by benchLogic and still
 * shown in inspection, but it no longer moves the foliage at all.
 * `seatTint`/`SEAT_COLOURS` remain exported for the wire/inspection
 * derivations that legitimately use seat colours — foliage is not
 * one of them any more.
 */
export function padStyleFor(
  pad: Pad,
  elementsByHandle: ReadonlyMap<string, BenchElement>,
  _discussion?: ReadonlyMap<string, readonly string[]>,
): PadStyle | null {
  void _discussion
  if (pad.pair) {
    const [a, b] = pad.pair
    const ea = elementsByHandle.get(a)
    const eb = elementsByHandle.get(b)
    if (!ea || !eb) return null
    const sp = (PARAMS.padSpacing[ea.register] + PARAMS.padSpacing[eb.register]) / 2
    return { spacing: sp, tints: neutralTints(ea.sprite), density: 1.0 }
  }
  if (pad.handle === 'apex') {
    return { spacing: PARAMS.padSpacing.pencil, tints: neutralTints(1), density: 1.0 }
  }
  const el = elementsByHandle.get(pad.handle)
  if (!el) return null
  return {
    spacing: PARAMS.padSpacing[el.register],
    tints: neutralTints(el.sprite),
    density: 1.0,
  }
}

/** The neutral pink family for one pad: its own cherry family plus
 *  the family two steps round the TINTS wheel — both pink, for
 *  natural variation within the family. Never a seat colour. */
export function neutralTints(sprite: number): Array<[RGB, RGB]> {
  const a = TINTS[sprite] ?? TINTS[1]
  const b = TINTS[(sprite + 2) % 5] ?? TINTS[1]
  return [a, b]
}

/* ------------------------------------------------------------------ */
/* Bamboo — the TASK form (founder, 2026-12-04 14:55: "we need       */
/* bamboo procedures for tasks also"; slice 2, 2026-12-04 15:30:     */
/* nesting, knuckle tie-ins, foliage branches, knuckle colour;       */
/* slice 3, 2026-12-04 16:07: shoots from the ground, growing pot)    */
/* ------------------------------------------------------------------ */

/**
 * The bamboo procedure: a TASK grown as a bamboo PLANT — the
 * third procedural form of the Bench line, beside the tree
 * (initiative) and the bush (project). A PROTOTYPE for the
 * founder's eye: nothing in the Garden or the live Bench
 * consumes it yet; promotion is a separate step.
 *
 * Slice 2 (founder, 2026-12-04 15:30): "we should be able to
 * nest other tiers under tasks now also. With that, we can
 * have new chutes sprout up in the same plant. Have the
 * knuckles tie in like branches do and conversations grow
 * bamboo foliage branches in parallel with the other plants.
 * Have the knuckles change color with seat conversation
 * density same as foliage of other things." ("Chutes" =
 * shoots.)
 *
 * Slice 3 (founder, 2026-12-04 16:07): "Sprout from the
 * ground not the bamboo the pot can grow as necessary."
 * Slice 2 grew each shoot out of a knuckle up its parent's
 * stalk; that origin is SUPERSEDED — every culm now rises
 * from the soil, and the pot widens to hold the family.
 *
 * The dimension mapping, each leg named RULED or PROPOSED:
 *
 * - HEIGHT ← discussion evidence (RULED). The Garden's stalk
 *   law (founder refinement, 2026-11-30; gardenLogic.ts's
 *   stalkHeightScale): a bounded scale over the count of
 *   DISTINCT SEATS whose steward readings touch the task —
 *   the bench_foliage.py derivation, the same evidence that
 *   foliates the Bench's trees. The law is MIRRORED below,
 *   not imported: growth.ts is a pure geometry module (rng +
 *   council colours only) and gardenLogic sits above the
 *   chat/vision-map layer. The mirror carries a
 *   cross-reference, and bamboo.test.ts pins the two
 *   implementations EQUAL at the clamp points, so a
 *   divergence fails the suite rather than drifting silently.
 *
 * - NESTING ← the task's children (RULED, 2026-12-04 15:30;
 *   origin RULED, 2026-12-04 16:07). A task's nested tiers
 *   (VE Task.parent_task_id, recursively — benchLogic
 *   already counts a task's children exactly this way)
 *   sprout as SHOOTS in the same plant: each child grows as
 *   its own culm by this same procedure from its own record
 *   — its own height under the stalk law, its own foliage
 *   branches. Slice 2 sprouted each shoot from a knuckle of
 *   its parent culm; the founder's 16:07 correction
 *   supersedes that origin: "Sprout from the ground not the
 *   bamboo." Every culm now emerges from the SOIL inside
 *   the pot, at ground level beside its parent, and grows
 *   upright from its own ground position (a slight natural
 *   lean aside). A shoot is slimmer in presentation, as
 *   befits a younger culm, but its size is its own record's,
 *   never a fixed fraction of the parent's. This in turn
 *   SUPERSEDES slice 1's dealing, under which a task's
 *   subtasks dealt extra internodes onto the parent culm
 *   and grew nothing themselves.
 *
 * - GROUND LAYOUT (PROPOSED dealing): the family's spread is
 *   dealt by ground position. Culms take successive slots
 *   along the soil in the family's in-order — the first
 *   half of a culm's children to its left, the culm itself,
 *   then the rest — so a parent stands among its children,
 *   generations stay adjacent, no two culms share a slot,
 *   and none crosses another at the base. Slots step by
 *   BAMBOO_GROUND_STEP and the whole span centres on the
 *   pot's station, so the clump widens by generations as
 *   the family grows. A child's tie to the family is this
 *   ground position in the shared pot (2026-12-04 16:07) —
 *   together with its parent link in the grown model, as a
 *   branch's record keeps its trunk.
 *
 * - THE POT GROWS (RULED, 2026-12-04 16:07): "the pot can
 *   grow as necessary." The pot — and its soil line — widens
 *   to contain the family's ground spread with a comfortable
 *   margin (BAMBOO_POT_MARGIN past the outermost culm's
 *   base): GrownBamboo.potHalfWidth is the family's own
 *   dealing, computed here and consumed by the painter. A
 *   single-culm plant keeps the standard pot exactly. The
 *   tree and the bush are untouched by this: their pot is
 *   the standard one, as ever.
 *
 * - SEGMENTS / KNUCKLES ← the culm's own articulation
 *   (PROPOSED dealing): a baseline culm plus one internode
 *   per child, capped — the same nested-count family the
 *   trunk law speaks (a tree trunk's height by its nested
 *   projects, a bush's by its nested tasks; founder,
 *   2026-12-03). Slice 2 dealt the extra internodes so a
 *   parent grew enough knuckles to host its children; with
 *   shoots on the ground (16:07) the hosting rationale is
 *   gone, but the articulation dealing stands as the
 *   culm's own growth.
 *
 * - KNUCKLES (RULED in kind, 2026-12-04 15:30; restated
 *   16:07): knuckles tie in like branches do in the sense
 *   that stands — every knuckle carries its own culm's
 *   record handle and that record's conversation density
 *   (below), the way a branch carries its handle for the
 *   systems that key off it; foliage branches likewise
 *   carry their culm's handle, as a pad carries its
 *   branch's. Slice 2's hosting knuckle — a knuckle on the
 *   parent carrying the child's handle as the sprouting
 *   joint — is GONE under the 16:07 ruling: no knuckle
 *   carries another culm's handle, and no culm sprouts from
 *   one.
 *
 * - FOLIAGE BRANCHES ← the same discussion evidence (RULED
 *   source, PROPOSED carriage): conversations grow foliage
 *   branches — leafy branchlets at a culm's upper knuckles,
 *   more and larger as the distinct-seat count rises, in
 *   parallel with the other plants. Slice 1's leaf sprays,
 *   grown into branches under the founder's word. The
 *   carriage is structural, never colour: under Rulings 3+6
 *   (2026-12-02, padStyleFor above) Bench foliage encodes
 *   no seat colour and discussion moves no foliage tint, so
 *   the leaves wear bamboo's own green — the culm's
 *   morphology, like its brown wood neighbours — and the
 *   evidence shows in how much branch there is, not in
 *   whose colour it wears. Severine's exclusion is
 *   preserved (§7): the skeptic's archetype id never
 *   foliates, and neither do the non-seat authors (steward,
 *   user) — the endpoint's own semantics, enforced again
 *   here so the procedure is honest over any
 *   caller-supplied list.
 *
 * - KNUCKLE COLOUR ← seat conversation density (RULED in
 *   kind, 2026-12-04 15:30 — "same as foliage of other
 *   things": a plant's surface treatment deepens with the
 *   conversation its record carries; PROPOSED in
 *   calibration): each knuckle carries a density factor
 *   (bambooKnuckleDensity) spanning the foliage density
 *   range the painters work in — 0.65 at no conversation,
 *   rising to the full 1.0 at the stalk law's full volume —
 *   and the painter walks the collar from pale straw toward
 *   a deep amber across it, in bamboo's own material. Every
 *   knuckle wears its own culm's density — since 16:07 no
 *   knuckle ties in another culm, so there is no hosted
 *   child's density to wear. Never a seat colour (Rulings
 *   3+6 stand).
 *
 * - UNASSIGNED, deliberately: standing (the task's VE
 *   status) and progress/effort (estimated_hours) exist as
 *   fields, but no ruled encoding for them exists in the
 *   growth grammar, and attention beyond the discussion
 *   evidence has no field at all. They move nothing in this
 *   form — the house honesty of Step 2B, where attention
 *   stood unassigned rather than invented.
 */

/** The stalk law, mirrored from gardenLogic.ts (STALK_MIN_SCALE):
 *  an untouched task's culm stands at this scale — short. */
export const BAMBOO_STALK_MIN_SCALE = 0.62
/** Mirrored (STALK_MAX_SCALE): the tallest a culm stands,
 *  reached at BAMBOO_STALK_FULL_VOLUME. */
export const BAMBOO_STALK_MAX_SCALE = 1.75
/** Mirrored (STALK_FULL_VOLUME): distinct discussing seats at
 *  which a culm reaches full height; past it, clamped. */
export const BAMBOO_STALK_FULL_VOLUME = 4

/**
 * Volume → culm height scale: the Garden's stalk law, mirrored
 * line for line from gardenLogic.ts's stalkHeightScale. Bounded,
 * deterministic, monotonic non-decreasing, clamped. Pinned equal
 * to the Garden's own function in bamboo.test.ts.
 */
export function bambooStalkHeightScale(volume: number): number {
  const v = Math.max(0, Math.floor(Number.isFinite(volume) ? volume : 0))
  const step = (BAMBOO_STALK_MAX_SCALE - BAMBOO_STALK_MIN_SCALE) / BAMBOO_STALK_FULL_VOLUME
  return BAMBOO_STALK_MIN_SCALE + step * Math.min(v, BAMBOO_STALK_FULL_VOLUME)
}

/** PROPOSED Bench-unit calibration: a culm's height at scale
 *  1.0, in the scene's units — so the law's range stands
 *  ≈146 (untouched) to ≈411 (fully discussed) against the tree
 *  trunk's canonical 424-unit extent: the tallest bamboo stands
 *  about a young tree's height, never over the room. Every culm
 *  in a plant is calibrated by this same base: a shoot's height
 *  is its own record's, not a fraction of its parent's. */
export const BAMBOO_BASE_HEIGHT = 235
/** PROPOSED dealing: a childless task still grows a viable
 *  culm — the trunk law's own principle (n = 0 → a young form,
 *  never nothing) applied to segments. */
export const BAMBOO_BASE_SEGMENTS = 3
/** PROPOSED dealing: the segment cap — past it a culm is
 *  fully articulated and further children add no more rings. */
export const BAMBOO_MAX_SEGMENTS = 9
/** PROPOSED dealing: at most this many upper knuckles carry
 *  foliage branches, however many seats discussed the task. */
export const BAMBOO_MAX_BRANCH_NODES = 3
/** PROPOSED presentation: a shoot's culm slims by this factor
 *  per nesting depth — younger culms read younger. Presentation
 *  only: heights and counts stay the record's own. */
export const BAMBOO_SHOOT_SLIM = 0.85
/** PROPOSED dealing (founder, 2026-12-04 16:07 — shoots from
 *  the ground): the ground step between neighbouring culms'
 *  slots along the soil — a primary culm's base is 24 wide, a
 *  shoot's ~20, so a step of 30 stands the family as a clump:
 *  close at the base, never crossing, never merged. */
export const BAMBOO_GROUND_STEP = 30
/** The standard pot's rim half-width (paint.ts's POT_BOUNDS:
 *  rim 356..444 about the station x = 400) — the pot a
 *  single-culm bamboo keeps, and the floor the family's pot
 *  grows from. */
export const BAMBOO_POT_MIN_HALF = 44
/** PROPOSED margin (founder, 2026-12-04 16:07 — "the pot can
 *  grow as necessary"): the grown pot's soil extends at
 *  least this far past the outermost culm's base, so the
 *  family stands IN its pot with room to spare. */
export const BAMBOO_POT_MARGIN = 16

/** The knuckle density range (founder, 2026-12-04 15:30;
 *  PROPOSED calibration of a RULED kind): the floor of the
 *  foliage density range the painters work in — a knuckle
 *  whose record carries no conversation stands at this
 *  density, and the factor rises to the full 1.0 at the
 *  stalk law's full volume. The painter turns the factor
 *  into collar colour in bamboo's own straw material. */
export const BAMBOO_KNUCKLE_DENSITY_MIN = 0.65

/**
 * Volume → knuckle density factor: linear over the stalk
 * law's volume axis (0 → BAMBOO_STALK_FULL_VOLUME, clamped),
 * spanning [BAMBOO_KNUCKLE_DENSITY_MIN, 1]. Monotonic
 * non-decreasing; the colour mapping lives in paint.ts.
 */
export function bambooKnuckleDensity(volume: number): number {
  const v = Math.max(0, Math.floor(Number.isFinite(volume) ? volume : 0))
  const t = Math.min(v, BAMBOO_STALK_FULL_VOLUME) / BAMBOO_STALK_FULL_VOLUME
  return BAMBOO_KNUCKLE_DENSITY_MIN + (1 - BAMBOO_KNUCKLE_DENSITY_MIN) * t
}

/** The seat archetype ids that foliate (§7): the six
 *  non-skeptic seats. The skeptic ('skeptic'), the Steward and
 *  the visitor are absent on purpose — bench_foliage.py's own
 *  semantics, mirrored so the procedure enforces them itself. */
const BAMBOO_FOLIATING_SEATS: ReadonlySet<string> = new Set([
  'mentor',
  'champion',
  'guardian',
  'maverick',
  'ambassador',
  'conductor',
])

/** A record's discussion volume: its distinct foliating seats
 *  after the §7 exclusion — the stalk law's input and the
 *  density's, for a culm and for a hosted child alike. */
function bambooVolume(seats: readonly string[]): number {
  return new Set(seats.filter((s) => BAMBOO_FOLIATING_SEATS.has(s))).size
}

/** The plant's base: the trunk base's own station — the pot's
 *  centreline (x = 400) at the trunk's soil line (y = 548, the
 *  TRUNK_PATH's first point), so a bamboo plant stands in the
 *  same pot soil as every other Bench form. */
export const BAMBOO_BASE: Pt = [400, 548]

export interface BambooSpec {
  /** The task's handle (its record id in product use). */
  handle: string
  /** The discussion evidence for this task: the seat
   *  archetype ids whose steward readings touch it — the
   *  bench-foliage endpoint's per-task list, verbatim. */
  discussionSeats: readonly string[]
  /** The task's nested tiers: its VE children
   *  (parent_task_id), each a spec of its own, recursively.
   *  Each child sprouts as a shoot in the same plant. */
  children?: readonly BambooSpec[]
}

export interface BambooNode {
  /** Centreline point at this knuckle (base first, top last). */
  c: Pt
  /** Culm half-width at this knuckle. */
  hw: number
  /** The handle this knuckle carries: its own culm's,
   *  always (RULED in kind, 2026-12-04 15:30; restated
   *  2026-12-04 16:07 — slice 2's hosting knuckle carried a
   *  child's handle here; with shoots on the ground, no
   *  knuckle carries another culm's). */
  handle: string
  /** The discussion volume of the culm this knuckle belongs
   *  to — the knuckle colour's evidence. */
  volume: number
  /** bambooKnuckleDensity(volume): the collar's density
   *  factor, which the painter turns into colour. */
  density: number
}

export interface BambooLeaf {
  /** The leaf's closed outline (a pointed lanceolate polygon,
   *  base first, tip midway). */
  pts: Pt[]
  /** Shade step into the painter's green ramp (0 deepest). */
  shade: number
}

/** A foliage branch (founder, 2026-12-04 15:30): a leafy
 *  branchlet grown from a knuckle by the culm's conversation
 *  evidence — slice 1's leaf spray, grown into a branch. */
export interface BambooBranch {
  /** Index into the culm's nodes of the knuckle it grows from. */
  node: number
  /** The culm's handle: foliage attributes to its culm, as a
   *  pad attributes to its branch. */
  handle: string
  side: 1 | -1
  /** The branchlet's line, knuckle to tip. */
  branchlet: Pt[]
  leaves: BambooLeaf[]
}

export interface GrownCulm {
  /** The task's handle this culm grows from. */
  handle: string
  /** The culm's foot: its own GROUND position in the plant's
   *  pot — every culm, primary and shoot alike, rises from
   *  the soil at the shared soil line (founder, 2026-12-04
   *  16:07: "Sprout from the ground not the bamboo"). */
  base: Pt
  /** Total culm height in scene units (foot to top node). */
  height: number
  /** The stalk-law scale the height was grown at. */
  heightScale: number
  /** Distinct foliating seats — the height law's volume and
   *  the foliage branches' evidence mass, after §7. */
  volume: number
  /** The task's nested children (its shoots in this plant). */
  childCount: number
  /** Internode count (knuckle-bounded segments). */
  segments: number
  /** Centreline knuckles, foot → top: segments + 1 of them.
   *  A collar stands at every knuckle but the top, which
   *  takes the cut rim. */
  nodes: BambooNode[]
  /** The culm's foliage branches, top knuckle downward. */
  branches: BambooBranch[]
  /** Index into GrownBamboo.culms of the parent culm this
   *  shoot's task nests under; null for the primary culm.
   *  The tie is the record's (and the shared pot's) — since
   *  2026-12-04 16:07 the shoot's foot is on the ground, not
   *  on this culm, so there is no parent-node index. */
  parentCulm: number | null
  /** Nesting depth: 0 for the task itself, +1 per tier down. */
  depth: number
  /** The side of its parent's ground position this shoot
   *  stands on (0 for the primary culm). */
  side: 1 | -1 | 0
}

export interface GrownBamboo {
  /** The root task's handle. */
  handle: string
  /** The plant's base — the primary culm's foot, in the pot. */
  base: Pt
  /** Every culm in the plant, growth order: the primary culm
   *  first, then each shoot and its own shoots, pre-order. */
  culms: GrownCulm[]
  /** The pot this plant stands in: its rim half-width about
   *  the station (founder, 2026-12-04 16:07 — "the pot can
   *  grow as necessary"). BAMBOO_POT_MIN_HALF (the standard
   *  pot) for a lone culm; wider as the family's ground
   *  spread demands, BAMBOO_POT_MARGIN past the outermost
   *  culm's base. The painter consumes it; the tree's and
   *  the bush's pots are never this — theirs is the standard
   *  pot, ungrown. */
  potHalfWidth: number
}

/**
 * Grow one culm's geometry (no children grown — growBamboo
 * recurses). The culm rises from its own ground position in
 * the pot (founder, 2026-12-04 16:07): the centreline is
 * closed-form, so a culm reads grown rather than ruled — a
 * slight natural lean, keyed on the culm's handle, and the
 * family's gentle sway over the whole height. Every culm
 * takes this same carriage, primary and shoot alike: what
 * differs between them is the record they grow from, never
 * an origin up another culm.
 */
function growCulm(
  spec: BambooSpec,
  ground: Pt,
  side: 1 | -1 | 0,
  depth: number,
  parentCulm: number | null,
): GrownCulm {
  const volume = bambooVolume(spec.discussionSeats)
  const heightScale = bambooStalkHeightScale(volume)
  const height = BAMBOO_BASE_HEIGHT * heightScale
  const children = spec.children ?? []
  const childCount = children.length
  const segments = Math.min(
    BAMBOO_BASE_SEGMENTS + childCount,
    BAMBOO_MAX_SEGMENTS,
  )
  const widthScale = Math.pow(BAMBOO_SHOOT_SLIM, depth)

  // Internode lengths: near-even, each higher one a shade
  // shorter (weight 1 − 0.05·i), normalised to the height.
  const weights: number[] = []
  let wSum = 0
  for (let i = 0; i < segments; i++) {
    const w = 1 - 0.05 * i
    weights.push(w)
    wSum += w
  }
  // The lean: a few units of drift over the whole height,
  // seeded on the culm's own handle so each culm in the
  // clump leans its own way, gently.
  const lean = seedRng('bamboo', spec.handle, 'lean').uniform(-3, 3)
  const centreAt = (h: number): Pt => {
    const t = height === 0 ? 0 : h / height
    return [ground[0] + lean * t + 2.5 * Math.sin(Math.PI * t), ground[1] - h]
  }
  const nodes: BambooNode[] = []
  let acc = 0
  for (let i = 0; i <= segments; i++) {
    const t = height === 0 ? 0 : acc / height
    nodes.push({
      c: centreAt(acc),
      hw: (12 + (6.5 - 12) * t) * widthScale,
      handle: spec.handle,
      volume,
      density: bambooKnuckleDensity(volume),
    })
    if (i < segments) acc += (height * weights[i]) / wSum
  }

  // Foliage branches at the upper knuckles: the top
  // min(volume, BAMBOO_MAX_BRANCH_NODES, segments) interior
  // knuckles foliate — the evidence mass made visible, more
  // and larger branches as the conversation grows — sides
  // alternating from the top down, as the knuckle references
  // (garden-composition-study-2026-12-02/assets/
  // bamboo-knuckle-*) carry them. No discussion → a bare
  // culm: honest, not decorated.
  const branches: BambooBranch[] = []
  const branchCount = Math.min(volume, BAMBOO_MAX_BRANCH_NODES, segments)
  const leavesPerBranch = 3 + Math.min(volume, BAMBOO_STALK_FULL_VOLUME)
  const branchGrow = 0.9 + 0.09 * Math.min(volume, BAMBOO_STALK_FULL_VOLUME)
  for (let k = 0; k < branchCount; k++) {
    const nodeIdx = segments - k
    const branchSide: 1 | -1 = k % 2 === 0 ? 1 : -1
    const originPt = nodes[nodeIdx].c
    const rng = seedRng('bamboo', spec.handle, 'branch', nodeIdx)
    const elev = (38 + rng.uniform(-5, 5)) * (Math.PI / 180)
    const blen = (34 + rng.uniform(0, 10)) * branchGrow
    const tip: Pt = [
      originPt[0] + branchSide * Math.cos(elev) * blen,
      originPt[1] - Math.sin(elev) * blen,
    ]
    const mid: Pt = [
      (originPt[0] + tip[0]) / 2,
      (originPt[1] + tip[1]) / 2 - 2.5,
    ]
    const branchlet: Pt[] = [originPt, mid, tip]
    const leaves: BambooLeaf[] = []
    for (let j = 0; j < leavesPerBranch; j++) {
      // Leaves stand along the branchlet's outer reach and at
      // its tip, fanning around its direction with a droop —
      // the reference sprays' loose handful of blades.
      const f = leavesPerBranch === 1 ? 1 : 0.45 + 0.55 * (j / (leavesPerBranch - 1))
      // On the branchlet's own bowed line (the quadratic
      // through origin, mid, tip: the mid's −2.5 bow enters
      // with weight 2f(1−f)).
      const bp: Pt = [
        originPt[0] + (tip[0] - originPt[0]) * f,
        originPt[1] + (tip[1] - originPt[1]) * f - 5 * f * (1 - f),
      ]
      const fan = rng.uniform(-0.5, 0.62)
      const ang = Math.atan2(tip[1] - originPt[1], tip[0] - originPt[0]) + fan
      const len = rng.uniform(36, 56)
      const hw = rng.uniform(4.2, 5.6)
      const ux = Math.cos(ang)
      const uy = Math.sin(ang)
      const nx = -uy
      const ny = ux
      const profile: Array<[number, number]> = [
        [0, 0],
        [0.3, 0.62],
        [0.6, 1],
        [0.85, 0.45],
        [1, 0],
      ]
      const edge = (s: 1 | -1): Pt[] =>
        profile.map(([pf, pw]) => {
          const cxp = bp[0] + ux * len * pf
          const cyp = bp[1] + uy * len * pf + 4.5 * pf * pf
          return [cxp + s * nx * hw * pw, cyp + s * ny * hw * pw]
        })
      leaves.push({
        pts: [...edge(1), ...edge(-1).slice(1, -1).reverse()],
        shade: Math.floor(rng.uniform(0, 3)) % 3,
      })
    }
    branches.push({
      node: nodeIdx,
      handle: spec.handle,
      side: branchSide,
      branchlet,
      leaves,
    })
  }

  return {
    handle: spec.handle,
    base: [...ground] as Pt,
    height,
    heightScale,
    volume,
    childCount,
    segments,
    nodes,
    branches,
    parentCulm,
    depth,
    side,
  }
}

/**
 * Grow a task as a bamboo plant: the task's own culm from
 * the ground, and every nested tier sprouting as a shoot
 * from the ground beside its parent, recursively — one
 * plant in one pot, the pot grown to hold it (founder,
 * 2026-12-04 16:07). Pure and deterministic: the same spec
 * always grows the same plant (the lean and branch dealings
 * draw on the module's seeded rng, keyed on the handle).
 *
 * Morphology from the founder's knuckle references
 * (garden-composition-study-2026-12-02/assets/bamboo-knuckle-*):
 * smooth internodes of near-even length, shortening gently
 * upward; a raised collar knuckle at each segment's foot;
 * leafy branchlets at the upper knuckles, sides alternating.
 */
export function growBamboo(spec: BambooSpec): GrownBamboo {
  // The ground layout (PROPOSED dealing): every culm in the
  // family takes a slot along the soil, dealt in-order —
  // the first half of a culm's children to its left, the
  // culm itself, then the rest — and the span of slots
  // centres on the pot's station. A parent stands among its
  // children, a child's own children cluster beside it (the
  // clump widens by generations), and no two culms share a
  // slot, so none crosses another at the base.
  const slots = new Map<BambooSpec, number>()
  let slotCount = 0
  const assignSlots = (s: BambooSpec): void => {
    const kids = s.children ?? []
    const leftCount = Math.floor(kids.length / 2)
    kids.slice(0, leftCount).forEach(assignSlots)
    slots.set(s, slotCount++)
    kids.slice(leftCount).forEach(assignSlots)
  }
  assignSlots(spec)
  const groundX = (s: BambooSpec): number =>
    BAMBOO_BASE[0] + (slots.get(s)! - (slotCount - 1) / 2) * BAMBOO_GROUND_STEP

  const culms: GrownCulm[] = []
  const growInto = (
    s: BambooSpec,
    depth: number,
    parentCulm: number | null,
    parentGroundX: number,
  ): void => {
    const gx = groundX(s)
    const side: 1 | -1 | 0 =
      parentCulm === null ? 0 : gx < parentGroundX ? -1 : 1
    const idx = culms.length
    culms.push(growCulm(s, [gx, BAMBOO_BASE[1]], side, depth, parentCulm))
    ;(s.children ?? []).forEach((child) => growInto(child, depth + 1, idx, gx))
  }
  growInto(spec, 0, null, BAMBOO_BASE[0])

  // The pot grows as necessary (founder, 2026-12-04 16:07):
  // its rim half-width covers the family's ground spread —
  // the outermost culm's base plus the margin — and never
  // shrinks below the standard pot a lone culm keeps.
  let potHalfWidth = BAMBOO_POT_MIN_HALF
  for (const culm of culms) {
    potHalfWidth = Math.max(
      potHalfWidth,
      Math.abs(culm.base[0] - BAMBOO_BASE[0]) + culm.nodes[0].hw + BAMBOO_POT_MARGIN,
    )
  }
  return { handle: spec.handle, base: [...culms[0].base] as Pt, culms, potHalfWidth }
}
