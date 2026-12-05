/**
 * Bench painting — canvas ports of the canonical painters:
 *
 * - stills_v2.draw_wood: a bark-textured sweep per branch. The bark
 *   stroke colours are sampled from the machinery's own texture
 *   source (the brush-kit strip stills_v2 samples into BARK_PIXELS;
 *   28 representative pixels are carried here as data). Base fill and
 *   edge are stills_v2's computed BARK_BASE / BARK_EDGE.
 * - build_sumi_bonsai2.paint_branch: tiered ink sweep + darker core +
 *   dry strokes + paper breaths (tiers 0.95 / 0.60 / 0.32).
 * - growth_demo3.draw_pad (wood foliage: blossom stamps tinted toward
 *   the discussing seat) and build_sumi_bonsai2.paint_pad (sumi
 *   foliage: stipple in the seats' own colours).
 * - build_bench_scene: the bench / pot / soil environment, the wire
 *   coil (in the proposing seat's colour, per the definitions §2 —
 *   the scene's COPPER was Valen's red because his was the standing
 *   proposal), the pencil sumi stroke, and the footing — rendered
 *   per the CORRECTED §4: ONE triangle with root textures, never the
 *   scene script's older fan of separate roots.
 *
 * Painting consumes growth.ts geometry and the ports of the Python
 * RNG, so a given tree paints identically on every load. Painting is
 * verified structurally in paint.test.ts (a recording context);
 * on-device painting is the founder's acceptance, still owed.
 *
 * The bench scene's ground is the shared scenery (scenery.ts —
 * founder construction, 2026-11-29) when the view supplies it as
 * the model's underlay: one wide background, one long fence, one
 * gravel ground, Severine's table. The tree, pot and every painter
 * above the ground are unchanged.
 */
import { seedRng, type PythonRandom } from './rng'
import {
  buildDepthPads,
  chaikin,
  INV_PHI,
  BAMBOO_KNUCKLE_DENSITY_MIN,
  padStyleFor,
  resample,
  sweepPolygon,
  trunkPoint,
  BUSH_BRANCH_ROOT_W,
  BUSH_BRANCH_TIP_W,
  PARAMS,
  type BenchElement,
  type GrownBamboo,
  type GrownTree,
  type Pad,
  type Pt,
} from './growth'
import type { BenchRegister, Footing } from './benchLogic'

export const SCENE_W = 800
export const SCENE_H = 676

/**
 * The Bench scene's front-foliage opacity (founder ruling,
 * 2026-12-03; calibrated 2026-12-03 16:07): on the Bench —
 * the tree standing in its room — any foliage painted IN
 * FRONT OF the branches renders at this opacity, so the wood
 * reads through the blossom it carries. The ruling first set
 * 25%; the founder, on the scene render at that strength,
 * calibrated it down: "we can't exactly see our branches to
 * work with them... make them a 15% opacity" — the branches
 * are the working structure, and the blossom in front of
 * them must stay light enough to work through. The back
 * layer (the depth pads, painted behind the wood) stays at
 * full opacity: it stands behind the branches, not in front
 * of them, and its mass is what gives the canopy depth.
 * Bare compositions — the whole-form sheet, the Shelf — are
 * not the Bench scene and keep full-opacity foliage, as does
 * the branch portrait (paintBranchPortrait, its own painter).
 */
export const BENCH_FRONT_FOLIAGE_OPACITY = 0.15

/**
 * The bush's FAUX foliage (founder's name for the layer,
 * clarified 2026-12-04 14:00) is BACKGROUND foliage: the
 * dispersed filler (growth.ts's faux pads) paints at FULL
 * strength, behind the wood, in every composition — the
 * depth blocks' own treatment. The 15% transparency
 * belongs to the SYSTEM-TIED front foliage in the Bench
 * scene alone (BENCH_FRONT_FOLIAGE_OPACITY, above); the
 * background never takes it. (Founder correction,
 * 2026-12-04 14:42: an earlier build gave the faux layer
 * the 15% treatment too, so the visible middle fill read
 * as system-tied foliage rather than the background faux
 * he named. That constant is gone; there is no faux
 * opacity.) Scoped to the bush alone: the tree carries no
 * such layer.
 */

/**
 * The dealt tree's foliage density (founder rebalance,
 * 2026-12-03 15:31: "lean it more towards coverage also; the
 * foliage is now too dense"): a coverage-dealt tree's pads
 * paint with their blossom-mark counts — the neutral density
 * the pad painters consume — scaled by this factor, ~70% of
 * the grown count. The scope is the blend's own: paintScene
 * applies it only when the grown tree carries the dealing
 * (GrownTree.coverageDealt — a bench-habit tree-form grow),
 * so bush grows, wide-habit portraits and spec-less grows
 * paint at the full neutral density, exactly as before. The
 * pad STYLE's density stays the neutral 1.0 (padStyleFor:
 * density encodes no score); this factor is the blend's
 * rendering calibration, applied by the painter.
 */
export const TREE_FOLIAGE_DENSITY = 0.7

/**
 * The Bench scene's fit margin: the grown form — wood and
 * foliage together — is contained inside the scene frame with
 * this much air around it (founder, 2026-12-03: "keep it
 * contained in the frame whatever that takes").
 */
export const SCENE_FIT_MARGIN = 12

/**
 * The Bench scene's plant width (founder, 2026-12-04):
 * "Shrink everything by 40%" — corrected in the same breath:
 * "Not the pot just the plant", then "just horizontally."
 * The grown plant — wood and foliage together — stands 40%
 * NARROWER on the Bench: its width scales by this factor,
 * its height is untouched, and the pot keeps its full size.
 * The scale is horizontal-only, about the trunk's centreline
 * (the base point benchSceneFit already scales about), so
 * the trunk base never shifts sideways off the pot and the
 * plant stays rooted in it. It composes with the fit in
 * paintScene's one plant transform — (fit × SCALE_X)
 * horizontally, fit vertically. A property of the Bench
 * scene's presentation of a plant, both forms alike: bare
 * compositions (the sheet, the Shelf) and the branch
 * portrait keep the plant at its grown width.
 */
export const BENCH_SCENE_PLANT_SCALE_X = 0.6

/**
 * The Bench scene's fit-to-frame (founder, 2026-12-03): the
 * whole grown form — every wood polyline, the trunk and its
 * arm, the twigs, and every foliage pad including the back
 * layer — must sit INSIDE the 800×676 scene frame. The
 * coverage-dealt tree outgrew it: its dealt crown stands
 * above y=0 and paints off the top of the room. The fit is a
 * single uniform scale about the trunk's BASE — the one point
 * the trunk, the footing and the pot all share, so the tree
 * still stands in its pot on the table — shrunk just enough
 * that the form's full bounding box (foliage included) sits
 * within the frame at SCENE_FIT_MARGIN. "Shrink a curve a
 * little": the B1 tree fits at ≈0.89. A form that already
 * fits is not enlarged (the scale never exceeds 1), and
 * because a uniform scale can always contain a finite form,
 * the founder's fallback — limiting the top foliage — is
 * never needed: no foliage is clipped, dropped or re-dealt.
 * Bare compositions take no fit: their callers compose (and
 * fit) their own frames, as the sheet harness does.
 */
export function benchSceneFit(grown: GrownTree): { scale: number; base: Pt } {
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  const eat = (x: number, y: number) => {
    minX = Math.min(minX, x)
    minY = Math.min(minY, y)
    maxX = Math.max(maxX, x)
    maxY = Math.max(maxY, y)
  }
  for (const w of grown.wood) for (const [x, y] of w.pts) eat(x, y)
  for (const [x, y] of grown.trunkPath) eat(x, y)
  if (grown.trunkArm) for (const [x, y] of grown.trunkArm) eat(x, y)
  for (const t of grown.twigs) {
    eat(t.p0[0], t.p0[1])
    eat(t.p1[0], t.p1[1])
  }
  const pads: Pad[] = [
    ...[...grown.padsByHandle.values()].flat(),
    ...grown.canopyPads,
    ...(grown.middlePads ?? []),
    ...(grown.fauxPads ?? []),
    ...grown.bridges,
    ...grown.depthPadsVertical,
  ]
  for (const p of pads) {
    eat(p.c[0] - p.rx, p.c[1] - p.ry)
    eat(p.c[0] + p.rx, p.c[1] + p.ry)
  }
  const base: Pt = grown.trunkPath[0]
  let scale = 1
  const limit = (room: number, reach: number) => {
    if (reach > room) scale = Math.min(scale, room / reach)
  }
  limit(base[1] - SCENE_FIT_MARGIN, base[1] - minY)
  limit(SCENE_H - SCENE_FIT_MARGIN - base[1], maxY - base[1])
  limit(base[0] - SCENE_FIT_MARGIN, base[0] - minX)
  limit(SCENE_W - SCENE_FIT_MARGIN - base[0], maxX - base[0])
  return { scale, base }
}

type RGB = [number, number, number]
const PAPER: RGB = [243, 236, 220]
const SUMI_GROUND: RGB = [247, 241, 222]
const BARK_BASE: RGB = [115, 94, 76]
const BARK_EDGE: RGB = [58, 42, 28]
const TWIGC: RGB = [74, 54, 38]
const JIN: RGB = [207, 196, 174]
const JIN_EDGE: RGB = [168, 156, 130]
const SUMI_INK: RGB = [26, 24, 22]
const PENCIL_FILL: RGB = [46, 38, 34]

const BARK_PALETTE: RGB[] = [
  [223, 209, 198], [150, 123, 104], [210, 187, 169], [125, 98, 79],
  [220, 210, 198], [179, 153, 128], [108, 87, 70], [106, 83, 67],
  [153, 123, 97], [143, 115, 94], [171, 145, 122], [72, 58, 49],
  [122, 104, 90], [161, 133, 111], [154, 140, 129], [120, 93, 74],
  [86, 70, 55], [110, 92, 78], [135, 112, 94], [130, 109, 92],
  [84, 65, 51], [88, 70, 60], [112, 87, 67], [114, 93, 74],
  [109, 90, 75], [86, 72, 61], [122, 114, 111], [154, 143, 137],
]

const A_TRUNK = 0.95
const A_BRANCH = 0.6
const A_TWIG = 0.32

function rgba(c: RGB, a: number): string {
  return `rgba(${c[0]},${c[1]},${c[2]},${a})`
}

function pyRound(x: number): number {
  const f = Math.floor(x)
  const d = x - f
  if (d < 0.5) return f
  if (d > 0.5) return f + 1
  return f % 2 === 0 ? f : f + 1
}

function tracePolygon(ctx: CanvasRenderingContext2D, poly: readonly Pt[]) {
  ctx.beginPath()
  poly.forEach(([x, y], i) => {
    if (i === 0) ctx.moveTo(x, y)
    else ctx.lineTo(x, y)
  })
  ctx.closePath()
}

function strokePath(ctx: CanvasRenderingContext2D, pts: readonly Pt[]) {
  ctx.beginPath()
  pts.forEach(([x, y], i) => {
    if (i === 0) ctx.moveTo(x, y)
    else ctx.lineTo(x, y)
  })
  ctx.stroke()
}

/* ------------------------------------------------------------------ */
/* Wood (stills_v2.draw_wood)                                          */
/* ------------------------------------------------------------------ */

export function drawWoodBranch(
  ctx: CanvasRenderingContext2D,
  rawPoints: readonly Pt[],
  wRoot: number,
  wTip: number,
  rng: PythonRandom,
  flare = 0.0,
): void {
  const path = resample(chaikin(rawPoints, 3), 2.0)
  const { polygon, widths } = sweepPolygon(path, wRoot, wTip, flare)
  ctx.save()
  tracePolygon(ctx, polygon)
  ctx.fillStyle = rgba(BARK_BASE, 1)
  ctx.fill()
  ctx.clip()
  const n = path.length
  for (let i = 0; i < n; i++) {
    const [x, y] = path[i]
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
    const ux = dx / L
    const uy = dy / L
    const nx = -uy
    const ny = ux
    const w = widths[i]
    ctx.lineCap = 'round'
    for (let s = 0; s < 6; s++) {
      const off = rng.uniform(-0.82, 0.82) * w
      const ln = rng.uniform(5.0, 15.0)
      const back = rng.uniform(0.0, ln * 0.5)
      const cx = x + nx * off
      const cy = y + ny * off
      const col = rng.choice(BARK_PALETTE)
      ctx.strokeStyle = rgba(col, rng.randint(95, 175) / 255)
      ctx.lineWidth = Math.max(0.5, rng.uniform(0.9, 2.0) / 2)
      strokePath(ctx, [
        [cx - ux * back, cy - uy * back],
        [cx + ux * (ln - back), cy + uy * (ln - back)],
      ])
    }
    const shading: Array<[number, RGB, number]> = [
      [0.55, [52, 38, 24], 55],
      [-0.55, [255, 240, 214], 45],
    ]
    for (const [offF, col, al] of shading) {
      const ln = rng.uniform(6.0, 13.0)
      const cx = x + nx * offF * w
      const cy = y + ny * offF * w
      ctx.strokeStyle = rgba(col, al / 255)
      ctx.lineWidth = 0.55
      strokePath(ctx, [
        [cx, cy],
        [cx + ux * ln, cy + uy * ln],
      ])
    }
    if (rng.random() < 0.35) {
      const off = rng.uniform(-0.5, 0.5) * w
      const ln = rng.uniform(4.0, 9.0)
      const cx = x + nx * off
      const cy = y + ny * off
      ctx.strokeStyle = rgba([52, 38, 24], 130 / 255)
      ctx.lineWidth = 0.5
      strokePath(ctx, [
        [cx, cy],
        [cx + ux * ln, cy + uy * ln],
      ])
    }
  }
  ctx.restore()
  tracePolygon(ctx, polygon)
  ctx.strokeStyle = rgba(BARK_EDGE, 150 / 255)
  ctx.lineWidth = 0.5
  ctx.stroke()
}

/* ------------------------------------------------------------------ */
/* Sumi ink (build_sumi_bonsai2.paint_branch)                          */
/* ------------------------------------------------------------------ */

export function paintSumiBranch(
  ctx: CanvasRenderingContext2D,
  rawPoints: readonly Pt[],
  wRoot: number,
  wTip: number,
  tier: number,
  rng: PythonRandom,
  flare = 0.0,
): void {
  const path = resample(chaikin(rawPoints, 3), 1.6)
  const { polygon, widths } = sweepPolygon(path, wRoot, wTip, flare)
  const core = sweepPolygon(path, wRoot * 0.55, wTip * 0.55, flare).polygon
  tracePolygon(ctx, polygon)
  ctx.fillStyle = rgba(SUMI_INK, tier)
  ctx.fill()
  tracePolygon(ctx, core)
  ctx.fillStyle = rgba(SUMI_INK, Math.min(0.97, tier * 1.5))
  ctx.fill()
  ctx.save()
  tracePolygon(ctx, polygon)
  ctx.clip()
  const n = path.length
  for (let i = 0; i < n; i++) {
    const [x, y] = path[i]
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
    const ux = dx / L
    const uy = dy / L
    const nx = -uy
    const ny = ux
    const w = widths[i]
    ctx.lineCap = 'round'
    for (let s = 0; s < 4; s++) {
      const off = rng.uniform(-0.8, 0.8) * w
      const ln = rng.uniform(4.0, 13.0)
      const back = rng.uniform(0.0, ln * 0.5)
      const cx = x + nx * off
      const cy = y + ny * off
      ctx.strokeStyle = rgba(SUMI_INK, rng.randint(35, 105) / 255)
      ctx.lineWidth = Math.max(0.4, rng.uniform(0.35, 0.9) / 2)
      strokePath(ctx, [
        [cx - ux * back, cy - uy * back],
        [cx + ux * (ln - back), cy + uy * (ln - back)],
      ])
    }
    if (tier >= A_BRANCH) {
      const off = rng.uniform(-0.5, 0.5) * w
      const ln = rng.uniform(5.0, 11.0)
      const cx = x + nx * off
      const cy = y + ny * off
      ctx.strokeStyle = rgba(SUMI_GROUND, rng.randint(22, 48) / 255)
      ctx.lineWidth = 0.5
      strokePath(ctx, [
        [cx, cy],
        [cx + ux * ln, cy + uy * ln],
      ])
    }
  }
  ctx.restore()
}

/* ------------------------------------------------------------------ */
/* Jin — pale deadwood (§5)                                            */
/* ------------------------------------------------------------------ */

export function drawJinBranch(
  ctx: CanvasRenderingContext2D,
  rawPoints: readonly Pt[],
  wRoot: number,
  wTip: number,
): void {
  const path = resample(chaikin(rawPoints, 2), 2.0)
  const { polygon } = sweepPolygon(path, wRoot, wTip)
  tracePolygon(ctx, polygon)
  ctx.fillStyle = rgba(JIN, 1)
  ctx.fill()
  ctx.strokeStyle = rgba(JIN_EDGE, 1)
  ctx.lineWidth = 0.5
  ctx.stroke()
}

/* ------------------------------------------------------------------ */
/* Foliage pads                                                        */
/* ------------------------------------------------------------------ */

function drawBlossom(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  r: number,
  petal: RGB,
  centre: RGB,
  rng: PythonRandom,
): void {
  const rot = rng.uniform(0, Math.PI * 2)
  ctx.fillStyle = rgba(petal, 0.92)
  for (let k = 0; k < 5; k++) {
    const a = rot + (k * 2 * Math.PI) / 5
    const px = cx + Math.cos(a) * r * 0.52
    const py = cy + Math.sin(a) * r * 0.52
    ctx.beginPath()
    ctx.ellipse(px, py, r * 0.52, r * 0.38, a, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.beginPath()
  ctx.fillStyle = rgba(centre, 0.95)
  ctx.arc(cx, cy, r * 0.3, 0, Math.PI * 2)
  ctx.fill()
}

/** Wood-register foliage (growth_demo3.draw_pad). */
export function drawPadWood(
  ctx: CanvasRenderingContext2D,
  pad: Pad,
  style: { spacing: number; tints: Array<[RGB, RGB]>; density: number },
  rng: PythonRandom,
): void {
  let spacing = style.spacing
  if (pad.reach) spacing *= 1.5
  const { tints, density } = style
  const [cx, cy] = pad.c
  const { rx, ry } = pad
  const shadows: RGB[] = tints.map(([p]) => [
    Math.trunc(p[0] * 0.52 + 116 * 0.48),
    Math.trunc(p[1] * 0.52 + 82 * 0.48),
    Math.trunc(p[2] * 0.52 + 94 * 0.48),
  ])
  const area = Math.PI * rx * ry
  const nDots = Math.trunc(Math.max(16, Math.min(58, area / 30.0)) * density)
  for (let di = 0; di < nDots; di++) {
    const gx = rng.gauss(0, rx * 0.52)
    const gy = rng.gauss(0, ry * 0.52)
    if ((gx / (rx * 1.02)) ** 2 + (gy / (ry * 1.02)) ** 2 > 1) continue
    const x = cx + gx
    const y = cy + gy
    const r = rng.uniform(5.0, 11.0)
    let col: RGB
    let al: number
    let yy = y
    if (rng.random() < 0.15) {
      col = [96, 118, 70]
      al = rng.randint(30, 54)
      yy += ry * 0.22
    } else {
      col = shadows[di % shadows.length]
      al = rng.randint(34, 66)
    }
    ctx.beginPath()
    ctx.fillStyle = rgba(col, al / 255)
    ctx.ellipse(x, yy, r / 2, (r / 2) * 0.8, 0, 0, Math.PI * 2)
    ctx.fill()
  }
  const nSt = Math.trunc(Math.max(6, area / (spacing * spacing)) * density)
  let si = 0
  for (let s = 0; s < nSt; s++) {
    const gx = rng.gauss(0, rx * 0.55)
    const gy = rng.gauss(0, ry * 0.55)
    if ((gx / (rx * 1.06)) ** 2 + (gy / (ry * 1.06)) ** 2 > 1) continue
    const x = cx + gx
    const y = cy + gy
    const [petal, centre] = tints[si % tints.length]
    si += 1
    const r = rng.uniform(8.0, 15.0)
    if (rng.random() < 0.14) {
      ctx.beginPath()
      ctx.fillStyle = rgba(centre, 235 / 255)
      ctx.arc(x, y, r * 0.3, 0, Math.PI * 2)
      ctx.fill()
    } else {
      drawBlossom(ctx, x, y, r, petal, centre, rng)
    }
  }
}

function deep(rgb: RGB, f = 0.7): RGB {
  return [Math.trunc(rgb[0] * f), Math.trunc(rgb[1] * f), Math.trunc(rgb[2] * f)]
}
function light(rgb: RGB, f = 0.38): RGB {
  const g: RGB = [255, 252, 244]
  return [
    Math.trunc(rgb[0] + (g[0] - rgb[0]) * f),
    Math.trunc(rgb[1] + (g[1] - rgb[1]) * f),
    Math.trunc(rgb[2] + (g[2] - rgb[2]) * f),
  ]
}

/** Sumi-register foliage (build_sumi_bonsai2.paint_pad): stipple —
 *  since Rulings 3+6 in the neutral pink family, never a seat colour. */
export function paintPadSumi(
  ctx: CanvasRenderingContext2D,
  pad: Pad,
  colours: RGB[],
  density: number,
  rng: PythonRandom,
): void {
  let dens = density
  if (pad.reach) dens *= 0.8
  const [cx, cy] = pad.c
  const { rx, ry } = pad
  const area = Math.PI * rx * ry
  const nUnder = Math.trunc(Math.max(10, area / 26.0) * dens)
  for (let i = 0; i < nUnder; i++) {
    const gx = rng.gauss(0, rx * 0.5)
    const gy = rng.gauss(0, ry * 0.5)
    if ((gx / rx) ** 2 + (gy / ry) ** 2 > 1.0) continue
    const x = cx + gx
    const y = cy + gy
    const r = rng.uniform(3.5, 8.0)
    ctx.beginPath()
    ctx.fillStyle = rgba(deep(colours[i % colours.length]), rng.randint(24, 48) / 255)
    ctx.ellipse(x, y, r / 2, (r / 2) * 0.82, 0, 0, Math.PI * 2)
    ctx.fill()
  }
  const nSt = Math.trunc(Math.max(24, area / 6.5) * dens)
  for (let i = 0; i < nSt; i++) {
    const gx = rng.gauss(0, rx * 0.55)
    const gy = rng.gauss(0, ry * 0.55)
    if ((gx / (rx * 1.04)) ** 2 + (gy / (ry * 1.04)) ** 2 > 1.0) continue
    const x = cx + gx
    const y = cy + gy
    const base = colours[i % colours.length]
    const pick = rng.random()
    const col = pick < 0.58 ? base : pick < 0.82 ? deep(base, 0.68) : light(base)
    const r = rng.uniform(0.9, 2.7)
    ctx.beginPath()
    ctx.fillStyle = rgba(col, rng.randint(120, 215) / 255)
    ctx.ellipse(x, y, r, r * 0.85, 0, 0, Math.PI * 2)
    ctx.fill()
  }
}

/* ------------------------------------------------------------------ */
/* Wire coil (§2) — in the proposing seat's colour                     */
/* ------------------------------------------------------------------ */

export function drawCoil(
  ctx: CanvasRenderingContext2D,
  primaryPts: readonly Pt[],
  colour: RGB,
): void {
  const path = resample(chaikin(primaryPts, 2), 1.6)
  const n = path.length
  const wr = PARAMS.woodW.wire
  const coil: Pt[] = []
  ctx.lineCap = 'round'
  for (let i = 0; i < n; i++) {
    const f = i / (n - 1)
    if (!(0.06 <= f && f <= 0.62)) continue
    const [x, y] = path[i]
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
    const w = wr + (0.7 - wr) * f ** 0.85 + 1.1
    coil.push([x + nx * w, y + ny * w])
    if (i % 4 === 0) {
      const ux = dx / L
      const uy = dy / L
      ctx.strokeStyle = rgba(colour, 190 / 255)
      ctx.lineWidth = 1.0
      strokePath(ctx, [
        [x + nx * w + ux * 2.6, y + ny * w + uy * 2.6],
        [x - nx * w - ux * 2.6, y - ny * w - uy * 2.6],
      ])
    }
  }
  if (coil.length > 1) {
    ctx.strokeStyle = rgba(colour, 215 / 255)
    ctx.lineWidth = 1.6
    strokePath(ctx, coil)
  }
}

/* ------------------------------------------------------------------ */
/* Pencil — one sumi stroke (§3, build_bench_scene.draw_sumi_stroke)   */
/* ------------------------------------------------------------------ */

/**
 * The stroke's filled outline for a proposed branch's dealt line:
 * a tapered sumi sweep ALONG the polyline (thick at the root,
 * hairline at the tip — the brush lifting). Pure geometry, so the
 * stroke-follows-the-branch law is testable without a canvas.
 */
export function pencilStrokePolygon(pts: readonly Pt[]): Pt[] {
  if (pts.length < 2) return []
  const path = resample(chaikin(pts, 2), 1.6)
  return sweepPolygon(path, 3.4, 0.35).polygon
}

/** The proposed branch's centreline, smoothed — the line the
 *  stroke follows and the tap target's midpoint is taken from. */
export function pencilStrokeLine(pts: readonly Pt[]): Pt[] {
  if (pts.length < 2) return []
  return resample(chaikin(pts, 2), 1.6)
}

export function drawSumiStroke(
  ctx: CanvasRenderingContext2D,
  pts: readonly Pt[],
): void {
  const polygon = pencilStrokePolygon(pts)
  if (!polygon.length) return
  tracePolygon(ctx, polygon)
  ctx.fillStyle = rgba(PENCIL_FILL, 235 / 255)
  ctx.fill()
  // one paper breath along the stroke's first stretch
  const line = pencilStrokeLine(pts)
  const breath = line.slice(2, Math.max(3, Math.floor(line.length * 0.6)))
  if (breath.length > 1) {
    ctx.strokeStyle = rgba([150, 138, 124], 70 / 255)
    ctx.lineWidth = 0.5
    strokePath(ctx, breath)
  }
}

/* ------------------------------------------------------------------ */
/* Footing — ONE triangle with root textures (§4, corrected)           */
/* ------------------------------------------------------------------ */

/** The pot's bounds, as drawPot paints it (rim 356..444 × 540,
 *  body 362..438 at the rim narrowing to 372..428 at 584, soil
 *  surface inside the rim at y≈543..550). The root fan is anchored
 *  INSIDE these bounds (ruled form §10.2, repaired 2026-12-02: the
 *  old fan was an abstract triangle growing irrespective of the
 *  pot — base half-width up to 56 against the pot's 44, apex up to
 *  86 above the soil). */
export const POT_BOUNDS = {
  rimLeft: 356,
  rimRight: 444,
  rimY: 540,
  bodyTopLeft: 362,
  bodyTopRight: 438,
  bodyBottomLeft: 372,
  bodyBottomRight: 428,
  bottomY: 584,
  soilY: 552,
} as const

/** The footing's geometry (§4, ruled form §10.2): a fan of ROOTS
 *  rising from the soil up the trunk, anchored inside the pot.
 *  Size carries the amount of prose in the record, within a small
 *  limit — the soil spread widens with prose but never leaves the
 *  pot's soil width; the apex sits ON the trunk just above the rim,
 *  where the roots converge into it. Assumed footing = no fan at
 *  all. Pure — the view's tap target uses the same box, and the
 *  notebook tap on the roots keeps working off it. */
export function footingTriangle(
  footing: Footing,
): { tri: Pt[]; box: { x: number; y: number; w: number; h: number }; cx: number; baseHalf: number; apexH: number } | null {
  if (footing.kind === 'assumed') return null
  const s = footing.proseScale
  // Soil spread: 30..62 wide — always inside the pot's soil span
  // (body top 362..438, so |offset| <= 31 keeps roots in the soil).
  const baseHalf = 15 + 16 * s
  const baseY = POT_BOUNDS.soilY
  const { point: trunkBase } = trunkPoint(0.02)
  const cx = trunkBase[0]
  // Apex ON the trunk, a short rise above the rim — roots climb the
  // trunk, they do not hover beside it.
  const apex: Pt = [...trunkPoint(0.055).point]
  const tri: Pt[] = [
    [cx - baseHalf, baseY],
    [cx + baseHalf, baseY],
    apex,
  ]
  const apexH = baseY - apex[1]
  return {
    tri,
    box: { x: cx - baseHalf, y: apex[1], w: baseHalf * 2, h: baseY - apex[1] },
    cx,
    baseHalf,
    apexH,
  }
}

/** The individual root paths of the fan: each root runs from its
 *  soil point up to the shared apex on the trunk, bowing slightly
 *  outward mid-way. Documented footing grows more, stronger roots;
 *  reported fewer, slighter — the fan's mass still tracks prose
 *  (footing.proseScale sets the spread, footing.kind the count). */
export function footingRoots(footing: Footing): Pt[][] {
  const ft = footingTriangle(footing)
  if (!ft) return []
  const { cx, baseHalf } = ft
  const apex = ft.tri[2]
  const baseY = POT_BOUNDS.soilY
  const count = footing.kind === 'documented' ? 7 : 4
  const roots: Pt[][] = []
  for (let i = 0; i < count; i++) {
    const f = i / (count - 1)
    const bx = cx - baseHalf + 2 * baseHalf * f
    const mid: Pt = [
      bx + (apex[0] - bx) * 0.5 + (f - 0.5) * 5,
      baseY - ft.apexH * 0.45,
    ]
    roots.push([[bx, baseY], mid, [apex[0], apex[1] + 3]])
  }
  return roots
}

export function drawFooting(
  ctx: CanvasRenderingContext2D,
  footing: Footing,
  register: BenchRegister,
): { x: number; y: number; w: number; h: number } | null {
  const ft = footingTriangle(footing)
  if (!ft) return null
  const { tri } = ft
  const documented = footing.kind === 'documented'
  // A faint soil mound inside the triangle — the roots themselves
  // carry the form now; the fill only grounds them in the soil.
  tracePolygon(ctx, tri)
  ctx.fillStyle =
    register === 'wood'
      ? rgba([72, 53, 36], documented ? 0.35 : 0.22)
      : rgba(SUMI_INK, documented ? 0.3 : 0.18)
  ctx.fill()
  // Tapered roots: thick where they meet the trunk, hairline at
  // the soil tip — swept polygons along each root path.
  for (const root of footingRoots(footing)) {
    const path = resample(chaikin(root, 2), 2.0)
    const { polygon } = sweepPolygon(path, documented ? 0.5 : 0.35, documented ? 2.1 : 1.4)
    tracePolygon(ctx, polygon)
    ctx.fillStyle =
      register === 'wood'
        ? rgba([101, 76, 50], documented ? 0.95 : 0.6)
        : rgba(SUMI_INK, documented ? A_BRANCH : A_TWIG)
    ctx.fill()
  }
  return ft.box
}

/* ------------------------------------------------------------------ */
/* Environment (build_bench_scene §12)                                 */
/* ------------------------------------------------------------------ */

function drawWoodSurface(ctx: CanvasRenderingContext2D): void {
  ctx.fillStyle = rgba([150, 120, 86], 1)
  ctx.fillRect(0, 584, SCENE_W, 16)
  ctx.fillStyle = rgba([120, 93, 64], 1)
  ctx.fillRect(0, 600, SCENE_W, SCENE_H - 600)
  ctx.strokeStyle = rgba([98, 74, 50], 1)
  ctx.lineWidth = 1
  for (const gx of [90, 260, 470, 640]) {
    strokePath(ctx, [
      [gx, 604],
      [gx + 26, SCENE_H - 8],
    ])
  }
  ctx.strokeStyle = rgba([84, 62, 40], 1)
  ctx.lineWidth = 2
  strokePath(ctx, [
    [0, 584],
    [SCENE_W, 584],
  ])
}

/** The pot's rim half-width about the station x = 400, as
 *  POT_BOUNDS has it — the standard pot every Bench form
 *  stands in, and the default below. Only the bamboo family
 *  ever passes a wider one (founder, 2026-12-04 16:07). */
const POT_RIM_HALF = POT_BOUNDS.rimRight - 400

/** The pot's contact shadow: a soft pool of shade where the pot
 *  meets the surface it stands on — Severine's table slab on the
 *  bench, a shelf board on the shelf. Painted with the pot, over
 *  whatever surface the scene composes beneath it, so the tree
 *  stands IN its room in either register. The pool widens with
 *  a grown pot (the bamboo family's, 2026-12-04 16:07); at the
 *  standard width the ellipses are the room's own, unchanged. */
function drawPotShadow(
  ctx: CanvasRenderingContext2D,
  rimHalf: number = POT_RIM_HALF,
): void {
  ctx.save()
  ctx.beginPath()
  ctx.fillStyle = rgba([58, 40, 22], 0.16)
  ctx.ellipse(400, 587, rimHalf + 32, 8, 0, 0, Math.PI * 2)
  ctx.fill()
  ctx.beginPath()
  ctx.fillStyle = rgba([58, 40, 22], 0.22)
  ctx.ellipse(400, 586, rimHalf + 14, 6, 0, 0, Math.PI * 2)
  ctx.fill()
  ctx.restore()
}

/** The pot + rim + soil — the tree's own furniture, painted over
 *  whatever surface the scene stands on (the procedural bench, or
 *  Severine's table when the scenery underlay is present). The
 *  geometry is dealt from the rim half-width: at the standard
 *  44 every point is POT_BOUNDS exactly; a wider rimHalf is the
 *  bamboo family's grown pot (founder, 2026-12-04 16:07 — the
 *  family's own dealing in growth.ts, never the tree's or the
 *  bush's). */
function drawPot(
  ctx: CanvasRenderingContext2D,
  register: BenchRegister,
  rimHalf: number = POT_RIM_HALF,
): void {
  const body: Pt[] = [
    [400 - (rimHalf - 6), 548],
    [400 + (rimHalf - 6), 548],
    [400 + (rimHalf - 16), 584],
    [400 - (rimHalf - 16), 584],
  ]
  if (register === 'wood') {
    tracePolygon(ctx, body)
    ctx.fillStyle = rgba([162, 103, 74], 1)
    ctx.fill()
    ctx.strokeStyle = rgba([124, 76, 51], 1)
    ctx.lineWidth = 1
    ctx.stroke()
    ctx.fillStyle = rgba([138, 86, 56], 1)
    ctx.fillRect(400 - rimHalf, 540, rimHalf * 2, 10)
    ctx.fillStyle = rgba([76, 58, 40], 1)
    ctx.fillRect(400 - rimHalf + 3, 543, rimHalf * 2 - 6, 7)
    // moss speckles in the soil (scene seed)
    const rng = seedRng('scene1', 'moss')
    for (let i = 0; i < 42; i++) {
      const x = 400 - rimHalf + 5 + rng.uniform(0, rimHalf * 2 - 10)
      const y = 543.5 + rng.uniform(0, 5.5)
      const r = rng.uniform(0.7, 1.9)
      ctx.beginPath()
      ctx.fillStyle = rgba(rng.choice([[96, 118, 70], [110, 132, 80], [84, 104, 62]] as RGB[]), 0.8)
      ctx.arc(x, y, r, 0, Math.PI * 2)
      ctx.fill()
    }
  } else {
    tracePolygon(ctx, body)
    ctx.fillStyle = rgba(SUMI_INK, A_TRUNK)
    ctx.fill()
    ctx.fillStyle = rgba(SUMI_INK, A_TRUNK)
    ctx.fillRect(400 - rimHalf, 540, rimHalf * 2, 10)
    ctx.fillStyle = rgba(SUMI_INK, 0.75)
    ctx.fillRect(400 - rimHalf + 3, 543, rimHalf * 2 - 6, 7)
  }
}

function drawEnvironment(
  ctx: CanvasRenderingContext2D,
  register: BenchRegister,
  potHalf: number = POT_RIM_HALF,
): void {
  if (register === 'wood') {
    drawWoodSurface(ctx)
    drawPot(ctx, register, potHalf)
  } else {
    // Sumi register: the environment in ink, as study 2 paints it.
    ctx.beginPath()
    ctx.fillStyle = rgba(SUMI_INK, A_TWIG * 0.6)
    ctx.ellipse(400, 591, 105, 9, 0, 0, Math.PI * 2)
    ctx.fill()
    drawPot(ctx, register, potHalf)
    ctx.strokeStyle = rgba(SUMI_INK, A_BRANCH)
    ctx.lineWidth = 1.4
    strokePath(ctx, [
      [0, 584],
      [SCENE_W, 584],
    ])
  }
}

/* ------------------------------------------------------------------ */
/* The whole scene                                                     */
/* ------------------------------------------------------------------ */

export interface SceneBranchInfo {
  id: string
  jin: boolean
  /** §9 emphasis factor: painted width multiplier for this branch. */
  widthScale: number
  /** Pending proposals on this branch (wire shown when > 0). */
  wireSeatColour: RGB | null
}

export interface SceneModel {
  grown: GrownTree
  register: BenchRegister
  elementsByHandle: Map<string, BenchElement>
  discussion: Map<string, string[]>
  branches: SceneBranchInfo[]
  /** Record twigs (tasks) — same per-record paint facts as a
   *  branch: jin, §9 width, wire colour. Their wood, fan twigs and
   *  foliage pads all carry the task's handle, so the painters
   *  below look branches and twigs up in one map. */
  twigs: SceneBranchInfo[]
  footing: Footing
  showExploratory: boolean
  selectedId: string | null
  /** The proposed branch under consideration, as its DEALT LINE
   *  (the branch's own grown primary/twig polyline): the pencil
   *  stroke is painted along exactly this line (ruled form §10.1). */
  pencil: { pts: Pt[] } | null
  /** The shared-scenery underlay (scenery.ts): the wide background,
   *  the long fence, the one gravel ground and Severine's table,
   *  painted in place of the paper fill + procedural bench surface.
   *  The room serves EVERY tree — a tree's painting register does
   *  not change the room it stands in (founder correction,
   *  2026-11-30: the sumi carve-out was a builder flag, never a
   *  ruling). The pot is still painted by the scene, over the
   *  table, with its contact shadow on the slab. Absent (or still
   *  loading), the scene paints exactly as before. */
  underlay?: ((ctx: CanvasRenderingContext2D) => void) | null
  /** Bare composition (the Shelf): paint ONLY the tree itself —
   *  contact shadow, pot, wood, footing — with no background fill,
   *  no surface, and no clear, so the caller can compose the room
   *  (scenery, shelf boards) and stand several bare trees side by
   *  side on one canvas. The tree is an object in the caller's
   *  world, never a picture on a filled card. */
  bare?: boolean
  /** The SNAPSHOT treatment (founder, 2026-12-04; corrected
   *  the same day, 11:42): paint the form as the captured
   *  snapshot the Garden would receive — the form's foliage
   *  in FRONT of its wood at FULL strength, exactly as the
   *  tree's sheet paints it. The Bench scene's 15% front
   *  treatment is a depth cue of the room and does not
   *  travel with the captured form: under this flag the
   *  front pass keeps full opacity even in the scene. The
   *  Bench scene's plant composition (the fit and the 40%
   *  horizontal narrowing) still applies, in bare
   *  compositions too: the snapshot is the form as it stands
   *  on the Bench, pot unscaled as ever. The bush's FAUX
   *  layer (the founder's dispersed filler, restored
   *  2026-12-04 14:00) is background at full strength in
   *  every composition, the snapshot included — solid
   *  behind the wood, closing the middle's gaps, as his
   *  outline of that hour draws them. */
  snapshot?: boolean
}

/** Seat colour hex (#rrggbb) -> RGB for the coil. */
export function hexToRgb(hex: string): RGB {
  const m = /^#([0-9a-f]{6})$/i.exec(hex.trim())
  if (!m) return [184, 115, 51]
  const v = parseInt(m[1], 16)
  return [(v >> 16) & 255, (v >> 8) & 255, v & 255]
}

export function paintScene(ctx: CanvasRenderingContext2D, model: SceneModel): void {
  const { grown, register } = model
  ctx.save()
  if (model.bare) {
    // The Shelf's composition: the caller has painted the room and
    // the board this tree stands on; paint only the tree itself,
    // and clear nothing — bare trees composite side by side.
    drawPotShadow(ctx)
    drawPot(ctx, register)
  } else if (model.underlay) {
    ctx.clearRect(0, 0, SCENE_W, SCENE_H)
    model.underlay(ctx)
    drawPotShadow(ctx)
    drawPot(ctx, register)
  } else {
    ctx.clearRect(0, 0, SCENE_W, SCENE_H)
    ctx.fillStyle = rgba(register === 'wood' ? PAPER : SUMI_GROUND, 1)
    ctx.fillRect(0, 0, SCENE_W, SCENE_H)
    drawEnvironment(ctx, register)
  }

  // Fit-to-frame (benchSceneFit, above): the Bench scene
  // shrinks the whole form about its trunk base until wood
  // and foliage sit inside the frame — the room (underlay,
  // pot, surface) is already painted and never scales. Bare
  // compositions are the caller's to fit and take none.
  //
  // Composed with the fit, the founder's horizontal shrink
  // (BENCH_SCENE_PLANT_SCALE_X, above): the plant — never
  // the pot, which is already painted — stands 40% narrower
  // in the scene. One transform about the trunk base carries
  // both: (fit × SCALE_X) horizontally, fit vertically. The
  // base sits on the trunk's centreline, so the plant narrows
  // toward the pot's middle and its base does not move; its
  // height is the fit's own. The transform now applies
  // whenever the scene composes the plant (a form whose fit
  // is 1 still takes the width), where before a fitting form
  // painted untransformed.
  // A snapshot (SceneModel.snapshot) takes the scene's plant
  // composition even in a bare composition: the captured form
  // is the form as it stands on the Bench, narrowing included.
  const fit = model.bare && !model.snapshot ? null : benchSceneFit(grown)
  ctx.save()
  if (fit) {
    ctx.translate(fit.base[0], fit.base[1])
    ctx.scale(fit.scale * BENCH_SCENE_PLANT_SCALE_X, fit.scale)
    ctx.translate(-fit.base[0], -fit.base[1])
  }

  const infoByHandle = new Map(
    [...model.branches, ...model.twigs].map((b) => [b.id, b]),
  )
  const dimmed = (handle: string) =>
    model.selectedId !== null && handle !== model.selectedId && handle !== 'apex'

  // One foliage pad, in the scene's register. Shared by the
  // back layer behind the wood (the depth blocks) and the
  // front pass after it: same style, same seeds — only the
  // layer differs, and with it the opacity: the Bench scene's
  // FRONT foliage paints at BENCH_FRONT_FOLIAGE_OPACITY
  // (founder ruling, 2026-12-03) so the branches read
  // through it, while the back layer behind the wood keeps
  // full opacity. Bare compositions (the sheet, the Shelf)
  // are not the Bench scene: their front foliage keeps full
  // opacity too, as does a snapshot's, in any composition.
  // Every form takes this same treatment — a bush's foliage
  // stands in front of its wood exactly as a tree's does
  // (founder correction, 2026-12-04 11:42). The bush's FAUX
  // filler (founder, 2026-12-04 14:00) is background: it
  // paints in the back layer at full strength, never at
  // the front treatment (founder correction, 2026-12-04
  // 14:42). The selection dim compounds with any.
  const paintPad = (pad: Pad, front: boolean) => {
    const style = padStyleFor(pad, model.elementsByHandle, model.discussion)
    if (!style) return
    // The blend's density rebalance (TREE_FOLIAGE_DENSITY,
    // above): a coverage-dealt tree's blossom marks thin to
    // ~70% — front layer and back layer alike, in either
    // register; every other grow paints at the style's own
    // neutral density.
    const density = grown.coverageDealt
      ? style.density * TREE_FOLIAGE_DENSITY
      : style.density
    ctx.save()
    let alpha = 1
    // The Bench scene's front treatment (above) — waived for
    // a snapshot (SceneModel.snapshot): the captured form's
    // front foliage keeps full strength, as on the sheet.
    if (front && !model.bare && !model.snapshot) alpha *= BENCH_FRONT_FOLIAGE_OPACITY
    if (dimmed(pad.handle)) alpha *= 0.38
    if (alpha !== 1) ctx.globalAlpha = alpha
    if (register === 'wood') {
      drawPadWood(ctx, pad, { ...style, density }, seedRng('grammar5', pad.handle, 'pad', pyRound(pad.c[0]), pyRound(pad.c[1])))
    } else {
      const colours = style.tints.map(([petal]) => petal)
      paintPadSumi(ctx, pad, colours, density, seedRng('sumi2', 'pad', pad.handle, pyRound(pad.c[0]), pyRound(pad.c[1])))
    }
    ctx.restore()
  }

  // The form's full-strength foliage — the neutral pink
  // family throughout (Rulings 3+6): anchor pads, canopy
  // pads (coverage from the developed structure) and bridge
  // pads all foliate; attention (model.discussion) is
  // inspection provenance and moves no foliage. Every pad
  // in the set derives from the record, for a bush exactly
  // as for a tree (founder correction, 2026-12-04 11:42) —
  // and, since the founder's middle direction (2026-12-04
  // 13:42), a bush's MIDDLE pads stand in the set beside
  // them: foliage assigned along the fan stems' own wood,
  // under the stems' own handles, taking this same front
  // pass at this same treatment. The set paints after the
  // wood — the one layering both forms share.
  const allPads: Pad[] = []
  for (const pads of grown.padsByHandle.values()) allPads.push(...pads)
  allPads.push(...grown.canopyPads)
  allPads.push(...(grown.middlePads ?? []))
  allPads.push(...grown.bridges)

  // The bush's FAUX layer (founder's name for it,
  // 2026-12-04 14:00): the dispersed filler, assigned to
  // the middle — painted FIRST, behind everything, at
  // full strength (background foliage; the 15% treatment
  // belongs to the front pass alone, 2026-12-04 14:42),
  // so the depth blocks, the wood and the record's own
  // front foliage all stand in front of the fill that
  // closes the gaps between the middle's columns.
  // Bush-form grows only; every other form carries none.
  for (const pad of grown.fauxPads ?? []) paintPad(pad, false)

  // Depth pads (founder, 2026-12-03): the interpolated blocks
  // sit BEHIND the tree on the Bench — painted before the wood,
  // so the trunk, branches and bunches in front cover roughly
  // half of each block and the canopy reads with depth instead
  // of flat. Their placement is the trunk's (founder correction,
  // 2026-12-03): each block stands on the trunk's line, in the
  // vertical gap between the most immediate layers along the
  // trunk — never at a free midpoint between bunches, where
  // blocks walled up beside the trunk or floated off it.
  for (const pad of grown.depthPadsVertical) paintPad(pad, false)

  // branches, finest generation first (the machinery's draw order)
  for (const gen of [2, 1, 0] as const) {
    for (const w of grown.wood) {
      if (w.gen !== gen) continue
      const info = infoByHandle.get(w.handle)
      const scale = info?.widthScale ?? 1
      ctx.save()
      if (dimmed(w.handle)) ctx.globalAlpha = 0.38
      const seedParts: Array<string | number> = [
        'grammar5',
        w.handle,
        'wood',
        gen,
        pyRound(w.wRoot * 10) / 10,
        pyRound(w.pts[0][0]),
        pyRound(w.pts[0][1]),
      ]
      if (info?.jin) {
        drawJinBranch(ctx, w.pts, w.wRoot * scale, w.wTip * scale)
      } else if (register === 'wood') {
        drawWoodBranch(ctx, w.pts, w.wRoot * scale, w.wTip * scale, seedRng(...seedParts))
      } else {
        paintSumiBranch(
          ctx,
          w.pts,
          w.wRoot * scale,
          w.wTip * scale,
          A_BRANCH,
          seedRng(...seedParts),
        )
      }
      ctx.restore()
    }
  }
  // trunk over all roots
  ctx.save()
  const paintTrunkStroke = (
    pts: readonly Pt[],
    wRoot: number,
    wTip: number,
    seed: string,
    flare: number,
  ) => {
    if (register === 'wood') {
      drawWoodBranch(ctx, pts, wRoot, wTip, seedRng('grammar5', 'trunk', seed), flare)
    } else {
      paintSumiBranch(ctx, pts, wRoot, wTip, A_TRUNK, seedRng('grammar5', 'trunk', seed), flare)
    }
  }
  // The bush's fork split (founder, 2026-12-03 22:12 — the
  // converged thickness, growth.ts's BUSH_BRANCH_*_W): a
  // bush's trunkPath is stock + left main in ONE stroke, so
  // the stroke is split AT THE FORK — the arm's first point
  // is the stock's last. Below the fork the stock keeps its
  // form (its 12.5 root, its flare), tapering to the
  // converged branch width at the fork; both mains then
  // paint at that one width, the thickness the laterals,
  // risers and diagonals above the fork share. A tree trunk
  // carries no arm and paints as one stroke, exactly as
  // before; the fallback below it keeps the old arm stroke
  // for any hand-built form whose path carries no fork
  // point to split at.
  const forkIdx = grown.trunkArm
    ? grown.trunkPath.findIndex(
        (p) => p[0] === grown.trunkArm![0][0] && p[1] === grown.trunkArm![0][1],
      )
    : -1
  if (grown.trunkArm && forkIdx >= 1) {
    paintTrunkStroke(grown.trunkPath.slice(0, forkIdx + 1), 12.5, BUSH_BRANCH_ROOT_W, 'wood', 0.55)
    paintTrunkStroke(grown.trunkPath.slice(forkIdx), BUSH_BRANCH_ROOT_W, BUSH_BRANCH_TIP_W, 'left-arm', 0)
    paintTrunkStroke(grown.trunkArm, BUSH_BRANCH_ROOT_W, BUSH_BRANCH_TIP_W, 'arm', 0)
  } else {
    paintTrunkStroke(grown.trunkPath, 12.5, 1.6, 'wood', 0.55)
    // The bush trunk's second arm (trunk determination,
    // 2026-12-03): the Y's right arm rises from the fork as
    // its own stroke, a golden step slimmer than the stem
    // it forks from. Tree trunks carry no arm.
    if (grown.trunkArm) {
      paintTrunkStroke(grown.trunkArm, 12.5 * INV_PHI, 1.6, 'arm', 0.55)
    }
  }
  ctx.restore()
  // twigs
  ctx.lineCap = 'round'
  for (const t of grown.twigs) {
    ctx.save()
    if (dimmed(t.handle)) ctx.globalAlpha = 0.38
    const info = infoByHandle.get(t.handle)
    if (info?.jin) {
      ctx.strokeStyle = rgba(JIN_EDGE, 1)
      ctx.lineWidth = 0.55
    } else if (register === 'wood') {
      ctx.strokeStyle = rgba(TWIGC, 1)
      ctx.lineWidth = 0.55
    } else {
      ctx.strokeStyle = rgba(SUMI_INK, A_TWIG)
      ctx.lineWidth = 0.8
    }
    strokePath(ctx, [t.p0, t.p1])
    ctx.restore()
  }
  // footing (over the trunk base, as the scene composes it)
  drawFooting(ctx, model.footing, register)
  // wire coils (exploratory layer) — on a branch's primary, and on
  // a twig's own path: a proposal on a task coils its twig (§2).
  if (model.showExploratory) {
    for (const b of model.branches) {
      if (!b.wireSeatColour) continue
      const primary = grown.primaries.get(b.id)
      if (!primary) continue
      ctx.save()
      if (dimmed(b.id)) ctx.globalAlpha = 0.38
      drawCoil(ctx, primary, b.wireSeatColour)
      ctx.restore()
    }
    for (const t of model.twigs) {
      if (!t.wireSeatColour) continue
      const path = grown.recordTwigs.find((r) => r.handle === t.id)?.pts
      if (!path) continue
      ctx.save()
      if (dimmed(t.id)) ctx.globalAlpha = 0.38
      drawCoil(ctx, path, t.wireSeatColour)
      ctx.restore()
    }
  }
  // The front pass: the form's foliage paints here, after
  // the wood, at the composition's front strength — full on
  // the sheet, BENCH_FRONT_FOLIAGE_OPACITY in the Bench
  // scene, full again under the snapshot flag. A bush takes
  // exactly this pass, exactly as a tree does (founder
  // correction, 2026-12-04 11:42 — superseding the
  // behind-the-wood bush layering of 2026-12-03 23:03):
  // its branches read THROUGH the scene's 15% front canopy,
  // never around a full-strength back layer.
  for (const pad of allPads) paintPad(pad, true)
  // and the same line paints as wood by the ordinary flow — no
  // stroke is left behind, because the stroke was never furniture)
  if (model.showExploratory && model.pencil) {
    drawSumiStroke(ctx, model.pencil.pts)
  }
  ctx.restore()
  ctx.restore()
}

/* ------------------------------------------------------------------ */
/* Branch portrait — one project's branch as a standalone form       */
/* ------------------------------------------------------------------ */

/** The handles a branch portrait carries: the branch itself plus
 *  its record twigs (its tasks). A null handle is a loose project's
 *  own portrait — every grown handle paints. */
export function portraitHandles(grown: GrownTree, handle: string | null): string[] {
  if (handle === null) {
    return [...new Set(grown.wood.map((w) => w.handle))]
  }
  const handles = [handle]
  for (const t of grown.recordTwigs) {
    if (t.parentHandle === handle) handles.push(t.handle)
  }
  return handles
}

/**
 * Depth layering law (founder, 2026-12-03): interpolated depth
 * foliage paints BEHIND the wood in every table-side instance —
 * the Bench scene, whole forms, and the branch portrait alike.
 * Putting foliage behind the existing trunk is the feature's
 * whole point: the back layer is what makes the tree read
 * three-dimensional. The ONE front instance is the GARDEN
 * SNAPSHOT — the frame captured from the table and placed in the
 * Garden — where the same blocks paint in front of everything.
 * No snapshot painter exists yet (the pipeline is unwired); when
 * it is built, it passes 'front'. Every current caller takes the
 * default, 'behind'.
 */
export type DepthLayer = 'behind' | 'front'

/**
 * Paint ONE branch as a standalone form (ruled forms §10.7/§10.8:
 * bushes are branch-portraits, not the whole tree scaled down;
 * bushes grow WIDE — the caller grows the portrait tree with
 * growTree's wide habit). The portrait is the SHARED botanical
 * form (founder amendment, 2026-12-02): wood + neutral foliage
 * only — no pot, no scenery, no wire, no pencil, no footing: the
 * Bench-local interaction marks do not travel with the form.
 * Painted bare onto the caller's canvas inside `frame`, fitted and
 * centred; returns the painted form's size, or null when the
 * branch grew no wood.
 */
export function paintBranchPortrait(
  ctx: CanvasRenderingContext2D,
  grown: GrownTree,
  handle: string | null,
  elementsByHandle: ReadonlyMap<string, BenchElement>,
  frame: { x: number; y: number; w: number; h: number },
  depthLayer: DepthLayer = 'behind',
): { width: number; height: number } | null {
  const handles = new Set(portraitHandles(grown, handle))
  const wood = grown.wood.filter((w) => handles.has(w.handle))
  if (!wood.length) return null
  // Portrait composition: pads are drawn at a reduced scale
  // (×1/φ) so the branch's WOOD carries the form and the foliage
  // dresses it — at Bench scale the same pads read as canopy, but
  // a standalone branch fitted to a frame would otherwise be all
  // blossom and no branch.
  const bunches: Pad[] = []
  for (const h of handles) bunches.push(...(grown.padsByHandle.get(h) ?? []))
  const pads: Pad[] = [...bunches]
  pads.push(...grown.canopyPads.filter((p) => handles.has(p.handle)))
  // A bush's middle pads (growth.ts's middle dealing) stand
  // under their stems' handles, so a portrait carrying a fan
  // stem's handle carries its assigned foliage too.
  pads.push(...(grown.middlePads ?? []).filter((p) => handles.has(p.handle)))
  for (let i = 0; i < pads.length; i++) {
    pads[i] = { ...pads[i], rx: pads[i].rx * INV_PHI, ry: pads[i].ry * INV_PHI }
  }
  // Depth pads (founder, 2026-12-03): the interpolated blocks
  // between this branch's own bunches travel with the portrait.
  // They are derived HERE, from the portrait's own scaled bunches,
  // by the shared derivation — the whole tree's blocks cannot be
  // rescaled into the composition: the portrait shrinks every pad
  // about its own centre, which moves the groups and their
  // halfway points, so a rescaled block falls short of both
  // bunches and floats between them. Derived from the scaled
  // bunches, the midpoint and the halfway reach hold exactly in
  // the geometry actually painted. Only the portrait's own
  // bunches take part (the portrait paints no bridge pads), so
  // every block stands between two of the form's own masses.
  const depthPads: Pad[] = buildDepthPads(pads.slice(0, bunches.length))
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  const eat = (x: number, y: number) => {
    minX = Math.min(minX, x)
    minY = Math.min(minY, y)
    maxX = Math.max(maxX, x)
    maxY = Math.max(maxY, y)
  }
  for (const w of wood) for (const [x, y] of w.pts) eat(x, y)
  for (const p of pads) {
    eat(p.c[0] - p.rx, p.c[1] - p.ry)
    eat(p.c[0] + p.rx, p.c[1] + p.ry)
  }
  for (const p of depthPads) {
    eat(p.c[0] - p.rx, p.c[1] - p.ry)
    eat(p.c[0] + p.rx, p.c[1] + p.ry)
  }
  const bw = Math.max(1, maxX - minX)
  const bh = Math.max(1, maxY - minY)
  const scale = Math.min(frame.w / bw, frame.h / bh)
  ctx.save()
  ctx.translate(
    frame.x + (frame.w - bw * scale) / 2 - minX * scale,
    frame.y + (frame.h - bh * scale) / 2 - minY * scale,
  )
  ctx.scale(scale, scale)
  const paintDepthPad = (pad: Pad) => {
    const style = padStyleFor(pad, elementsByHandle)
    if (!style) return
    drawPadWood(ctx, pad, style, seedRng('grammar5', pad.handle, 'pad', pyRound(pad.c[0]), pyRound(pad.c[1])))
  }
  // Depth layering (DepthLayer, above): behind the wood by
  // default — the portrait is a table-side form, and the back
  // layer is the feature's purpose. 'front' is the garden
  // snapshot's seam, taken by no current caller.
  if (depthLayer === 'behind') {
    for (const pad of depthPads) paintDepthPad(pad)
  }
  // The portrait's foliage paints AFTER the wood, for every
  // form — a bush-form portrait (a loose project's own, the
  // bush form buildProjectPortrait grows) takes the same
  // order as a tree-form one (founder correction, 2026-12-04
  // 11:42, superseding the portrait's share of the
  // behind-the-wood bush layering of 2026-12-03 23:03).
  for (const gen of [2, 1, 0] as const) {
    for (const w of wood) {
      if (w.gen !== gen) continue
      drawWoodBranch(
        ctx,
        w.pts,
        w.wRoot,
        w.wTip,
        seedRng('grammar5', w.handle, 'wood', gen, pyRound(w.wRoot * 10) / 10, pyRound(w.pts[0][0]), pyRound(w.pts[0][1])),
      )
    }
  }
  for (const pad of pads) {
    const style = padStyleFor(pad, elementsByHandle)
    if (!style) continue
    drawPadWood(ctx, pad, style, seedRng('grammar5', pad.handle, 'pad', pyRound(pad.c[0]), pyRound(pad.c[1])))
  }
  if (depthLayer === 'front') {
    for (const pad of depthPads) paintDepthPad(pad)
  }
  ctx.restore()
  return { width: bw * scale, height: bh * scale }
}
  // (exploratory layer; on acceptance the record's state changes

/* ------------------------------------------------------------------ */
/* Bamboo — the task form's painter (founder, 2026-12-04 14:55;      */
/* slice 2, 2026-12-04 15:30: the plant, knuckle colour;             */
/* slice 3, 2026-12-04 16:07: ground-grown shoots, the grown pot)     */
/* ------------------------------------------------------------------ */

/**
 * The bamboo fit-to-frame: benchSceneFit's contract for the
 * plant — one uniform scale about the base (never above 1),
 * shrunk just enough that every culm and foliage branch sits
 * inside the frame at SCENE_FIT_MARGIN. The WHOLE composition
 * is the fit's charge (founder, 2026-12-04 16:07): the grown
 * pot and its contact shadow stand in the bounds beside the
 * plant, though the pot itself never scales — the fit only
 * guarantees the frame can hold them both. A plant grown
 * under the stalk law's bound already fits; the fit is the
 * room's guarantee, not an expectation.
 */
export function bambooSceneFit(bamboo: GrownBamboo): { scale: number; base: Pt } {
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  const eat = (x: number, y: number) => {
    minX = Math.min(minX, x)
    minY = Math.min(minY, y)
    maxX = Math.max(maxX, x)
    maxY = Math.max(maxY, y)
  }
  for (const culm of bamboo.culms) {
    for (const n of culm.nodes) {
      eat(n.c[0] - n.hw * 1.3, n.c[1])
      eat(n.c[0] + n.hw * 1.3, n.c[1])
    }
    for (const b of culm.branches) {
      for (const [x, y] of b.branchlet) eat(x, y)
      for (const leaf of b.leaves) for (const [x, y] of leaf.pts) eat(x, y)
    }
  }
  // The grown pot and its shadow (drawPot / drawPotShadow at
  // bamboo.potHalfWidth): rim corners at the rim line, the
  // shadow's pool at the surface.
  const potHalf = bamboo.potHalfWidth
  eat(400 - potHalf, POT_BOUNDS.rimY)
  eat(400 + potHalf, POT_BOUNDS.rimY)
  eat(400 - (potHalf + 32), 587)
  eat(400 + (potHalf + 32), 587)
  const base = bamboo.base
  const m = SCENE_FIT_MARGIN
  let scale = 1
  const need = (dist: number, room: number) => {
    if (dist > room && dist > 0) scale = Math.min(scale, room / dist)
  }
  need(base[0] - minX, base[0] - m)
  need(maxX - base[0], SCENE_W - m - base[0])
  need(base[1] - minY, base[1] - m)
  need(maxY - base[1], SCENE_H - m - base[1])
  return { scale, base }
}

export interface BambooSceneModel {
  bamboo: GrownBamboo
  register: BenchRegister
  /** The shared-scenery underlay, exactly as SceneModel's:
   *  the room serves every form in it alike. */
  underlay?: ((ctx: CanvasRenderingContext2D) => void) | null
  /** Bare composition: pot and form only, the caller composes
   *  the room — the sheet's and the Shelf's treatment. */
  bare?: boolean
  /** The snapshot treatment: the scene's plant composition
   *  applies even in a bare composition, as SceneModel's does. */
  snapshot?: boolean
}

/** The culm's green ramp (the knuckle references' watercolour:
 *  a deep green in shadow, a pale straw-green in the light)
 *  and the knuckle collar's straw. Morphology colours — the
 *  form's own, like the wood's browns; never a seat colour. */
const BAMBOO_GREENS: Array<RGB> = [
  [86, 116, 56],
  [110, 140, 72],
  [140, 168, 96],
]
const BAMBOO_CULM: RGB = [104, 134, 68]
const BAMBOO_CULM_SHADE: RGB = [74, 102, 48]
const BAMBOO_HIGHLIGHT: RGB = [196, 208, 148]
const BAMBOO_STRAW: RGB = [209, 181, 128]
const BAMBOO_STRAW_LINE: RGB = [150, 124, 80]
/** The collar's deep end (founder, 2026-12-04 15:30): the
 *  amber a knuckle darkens toward as its record's seat
 *  conversation density rises to the full factor — bamboo's
 *  own material at its deepest, still no seat colour. */
export const BAMBOO_COLLAR_DEEP: RGB = [148, 102, 46]
const BAMBOO_COLLAR_DEEP_LINE: RGB = [96, 64, 26]

function mixRgb(a: RGB, b: RGB, f: number): RGB {
  const t = Math.max(0, Math.min(1, f))
  return [
    Math.round(a[0] * (1 - t) + b[0] * t),
    Math.round(a[1] * (1 - t) + b[1] * t),
    Math.round(a[2] * (1 - t) + b[2] * t),
  ]
}

/** A knuckle's collar colour at its density factor: pale
 *  straw at the density floor, BAMBOO_COLLAR_DEEP at the
 *  full 1.0 — the density made visible in the collar, the
 *  way the foliage painters turn density into mark counts. */
function bambooCollarColour(density: number): { fill: RGB; line: RGB } {
  const f =
    (density - BAMBOO_KNUCKLE_DENSITY_MIN) / (1 - BAMBOO_KNUCKLE_DENSITY_MIN)
  return {
    fill: mixRgb(BAMBOO_STRAW, BAMBOO_COLLAR_DEEP, f),
    line: mixRgb(BAMBOO_STRAW_LINE, BAMBOO_COLLAR_DEEP_LINE, f),
  }
}

/**
 * Paint one task's bamboo plant in the Bench's room: the same
 * compositions as paintScene's — bare (pot + form), underlay
 * (the shared scenery), or the paper room — and the same plant
 * presentation in the scene (the fit, and the 40% horizontal
 * narrowing about the base; the pot never scales). The pot is
 * the family's own (founder, 2026-12-04 16:07): grown in
 * growth.ts to hold the family's ground spread, painted here
 * at bamboo.potHalfWidth in every composition — the standard
 * pot for a lone culm, wider for a family. The tree and the
 * bush never take this pot: theirs is the standard one.
 * Each culm paints as the references carry it: smooth shaded
 * internodes rising from its own ground position, a straw
 * collar ring at every knuckle — coloured by its own record's
 * conversation density (founder, 2026-12-04 15:30) — the cut
 * rim at the top; then every culm's foliage branches in front.
 * Leaves paint at full strength in every composition: they
 * stand beside the culms, not over the wood the 15% front
 * treatment exists to reveal.
 */
export function paintBambooScene(
  ctx: CanvasRenderingContext2D,
  model: BambooSceneModel,
): void {
  const { bamboo, register } = model
  const potHalf = bamboo.potHalfWidth
  ctx.save()
  if (model.bare) {
    drawPotShadow(ctx, potHalf)
    drawPot(ctx, register, potHalf)
  } else if (model.underlay) {
    ctx.clearRect(0, 0, SCENE_W, SCENE_H)
    model.underlay(ctx)
    drawPotShadow(ctx, potHalf)
    drawPot(ctx, register, potHalf)
  } else {
    ctx.clearRect(0, 0, SCENE_W, SCENE_H)
    ctx.fillStyle = rgba(register === 'wood' ? PAPER : SUMI_GROUND, 1)
    ctx.fillRect(0, 0, SCENE_W, SCENE_H)
    drawEnvironment(ctx, register, potHalf)
  }

  const fit = model.bare && !model.snapshot ? null : bambooSceneFit(bamboo)
  ctx.save()
  if (fit) {
    ctx.translate(fit.base[0], fit.base[1])
    ctx.scale(fit.scale * BENCH_SCENE_PLANT_SCALE_X, fit.scale)
    ctx.translate(-fit.base[0], -fit.base[1])
  }

  const ink = register !== 'wood'
  for (const culm of bamboo.culms) {
    const nodes = culm.nodes
    // The culm body: one tapered silhouette, foot to top.
    const left: Pt[] = nodes.map((n): Pt => [n.c[0] - n.hw, n.c[1]])
    const right: Pt[] = nodes.map((n): Pt => [n.c[0] + n.hw, n.c[1]]).reverse()
    tracePolygon(ctx, [...left, ...right])
    ctx.fillStyle = ink ? rgba(SUMI_INK, 0.8) : rgba(BAMBOO_CULM, 1)
    ctx.fill()
    if (!ink) {
      // Watercolour banding: alternate internodes a shade
      // deeper, and the references' glossy pale band down the
      // culm's face.
      for (let i = 0; i < culm.segments; i++) {
        if (i % 2 === 0) continue
        const a = nodes[i]
        const b = nodes[i + 1]
        tracePolygon(ctx, [
          [a.c[0] - a.hw, a.c[1]],
          [a.c[0] + a.hw, a.c[1]],
          [b.c[0] + b.hw, b.c[1]],
          [b.c[0] - b.hw, b.c[1]],
        ])
        ctx.fillStyle = rgba(BAMBOO_CULM_SHADE, 0.28)
        ctx.fill()
      }
      const hl: Pt[] = nodes.map((n): Pt => [n.c[0] - n.hw * 0.34, n.c[1]])
      const hr: Pt[] = nodes.map((n): Pt => [n.c[0] + n.hw * 0.3, n.c[1]]).reverse()
      tracePolygon(ctx, [...hl, ...hr])
      ctx.fillStyle = rgba(BAMBOO_HIGHLIGHT, 0.32)
      ctx.fill()
    }

    // Knuckle collars: a raised band at every knuckle but the
    // top, flared past the culm's width, edged with the double
    // line the references draw — coloured by the density of
    // the culm's own record. Every culm paints from its foot
    // knuckle up: since 2026-12-04 16:07 a shoot's foot stands
    // on the ground in the shared pot, not on a parent's
    // knuckle, so no collar is ever another culm's to paint.
    for (let i = 0; i < nodes.length - 1; i++) {
      const n = nodes[i]
      const hw = n.hw * 1.24
      const colour = bambooCollarColour(n.density)
      tracePolygon(ctx, [
        [n.c[0] - hw, n.c[1] + 3],
        [n.c[0] + hw, n.c[1] + 3],
        [n.c[0] + hw, n.c[1] - 2.6],
        [n.c[0] - hw, n.c[1] - 2.6],
      ])
      ctx.fillStyle = ink ? rgba(SUMI_INK, 0.92) : rgba(colour.fill, 1)
      ctx.fill()
      ctx.strokeStyle = ink ? rgba(SUMI_INK, 1) : rgba(colour.line, 0.9)
      ctx.lineWidth = 1.1
      strokePath(ctx, [
        [n.c[0] - hw, n.c[1] + 3],
        [n.c[0] + hw, n.c[1] + 3],
      ])
      strokePath(ctx, [
        [n.c[0] - hw, n.c[1] - 2.6],
        [n.c[0] + hw, n.c[1] - 2.6],
      ])
    }
    // The cut rim at the top: the references' open, pale lip.
    const top = nodes[nodes.length - 1]
    ctx.save()
    ctx.beginPath()
    ctx.ellipse(top.c[0], top.c[1], top.hw * 0.98, 2.8, 0, 0, Math.PI * 2)
    ctx.fillStyle = ink ? rgba(SUMI_INK, 0.9) : rgba(BAMBOO_STRAW, 1)
    ctx.fill()
    ctx.strokeStyle = ink ? rgba(SUMI_INK, 1) : rgba(BAMBOO_STRAW_LINE, 0.9)
    ctx.lineWidth = 1.1
    ctx.stroke()
    ctx.restore()
  }

  // Foliage branches, in front: branchlet first, then its
  // leaves, each with its midrib — every culm's branches over
  // the whole plant.
  for (const culm of bamboo.culms) {
    for (const branch of culm.branches) {
      ctx.strokeStyle = ink ? rgba(SUMI_INK, 0.85) : rgba([104, 116, 62], 1)
      ctx.lineWidth = 2
      strokePath(ctx, branch.branchlet)
      for (const leaf of branch.leaves) {
        tracePolygon(ctx, leaf.pts)
        ctx.fillStyle = ink
          ? rgba(SUMI_INK, 0.85)
          : rgba(BAMBOO_GREENS[leaf.shade] ?? BAMBOO_GREENS[1], 0.96)
        ctx.fill()
        // The leaf's centreline: the averages of its two edges
        // (the outline stores edge points only — base, the
        // .3/.6 stations of each side, and the shared tip).
        const mid = (a: Pt, b: Pt): Pt => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
        const midrib: Pt[] = [
          leaf.pts[0],
          mid(leaf.pts[1], leaf.pts[7]),
          mid(leaf.pts[2], leaf.pts[6]),
          leaf.pts[4],
        ]
        ctx.strokeStyle = ink ? rgba(SUMI_INK, 0.5) : rgba(BAMBOO_CULM_SHADE, 0.45)
        ctx.lineWidth = 0.8
        strokePath(ctx, midrib)
      }
    }
  }

  ctx.restore()
  ctx.restore()
}
