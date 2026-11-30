/**
 * Severine's Bench — the shared scenery (founder construction,
 * 2026-11-29): ONE wide Zenaf background and ONE long bamboo fence
 * serve both Bench scenes; scene 2 stands on ONE gravel ground (the
 * apron) with Severine's own table as the stage. The paintings are
 * the founder-accepted assets from the bench-scenes sitting
 * (rendering-test-assets/bench-scenes-2026-11-29, MANIFEST there):
 * the fence is the graded, off-white-rope version (ruled 23:28 PT).
 *
 * This module owns the scenery's geometry, painting and loading;
 * paint.ts knows it only as an underlay hook, so the canonical
 * tree painters are untouched. The layout is pure so the stage
 * scale law is testable: Severine's table spans ~92% of the frame
 * width, low and close, its slab surface on the line the tree's
 * pot stands on (stage scale, ruled 23:20 PT, accepted 23:26 PT).
 *
 * Which screen moves (founder correction, 2026-11-30): the fence
 * dynamic belongs to the SHELF (scene 1) — walking the fence line
 * is how you move along the shelf, the fence travelling at full
 * rate and the background drifting at a fraction of it (parallax).
 * The BENCH (scene 2) is a still room: one tree, work happens
 * there, the world does not slide around behind it — its scenery
 * is this same layout painted at pan 0, fixed. PR #539 put the
 * drag-pan on the wrong screen; this module now serves the walk
 * to the shelf only.
 *
 * KNOWN CONFLICT (flagged, not hidden): the table painting is wide
 * and low (content ≈2.9:1). At 92% of the live scene's fixed
 * 800×676 frame with its slab on the pot's line, the table's feet
 * fall past the frame's bottom edge and are cropped by it. The
 * alternative — the whole table visible — puts it at ~33% width,
 * violating stage scale. This slice keeps stage scale + slab
 * alignment; the founder's word decides any reframing.
 */
import bgWideUrl from './assets/bench-bg-wide.webp'
import fenceLongUrl from './assets/bench-fence-long.webp'
import apronUrl from './assets/bench-apron.webp'
import tableUrl from './assets/severine-table.webp'

export { bgWideUrl, fenceLongUrl }

export interface BenchSceneryImages {
  bg: HTMLImageElement
  fence: HTMLImageElement
  apron: HTMLImageElement
  table: HTMLImageElement
}

/** The background drifts at this fraction of the fence's travel. */
export const PARALLAX = 0.35

/* The pot paint.ts draws stands with its base at y 584 in scene
 * coordinates; the table's slab surface sits just under that line. */
export const POT_BASE_Y = 584
const SLAB_TOP_Y = 571

/* Severine's table, content bounds in its 1536×1024 painting
 * (alpha>10): x 187–1346, y 363–764 — measured on the accepted
 * asset (feet cleaned, MANIFEST §10/§12). */
const TABLE_CONTENT = { x0: 187, x1: 1346, y0: 363, y1: 764 }
const TABLE_SRC = { w: 1536, h: 1024 }
/** Stage scale: the table's content spans this fraction of frame width. */
export const TABLE_WIDTH_FRACTION = 0.92

const FENCE_TOP = 64
const FENCE_H = 400

export interface DrawRect {
  x: number
  y: number
  w: number
  h: number
}

export interface SceneryLayout {
  /** Background draw rect (wider than the frame; parallax-cropped). */
  bg: DrawRect
  /** Fence tile rects covering the frame at this pan (looped). */
  fenceTiles: DrawRect[]
  /** The one gravel ground. */
  apron: DrawRect
  /** Severine's table (full painting rect; content per TABLE_CONTENT). */
  table: DrawRect
  tableScale: number
  /** Where the table content's feet land (past sceneH = cropped). */
  tableFeetY: number
  /** Where the slab's top edge lands — the pot stands on this line. */
  tableSlabTopY: number
}

/** Clamp a fence-line walk to its stretch: [0, max]. */
export function clampPan(pan: number, max: number): number {
  return Math.min(max, Math.max(0, pan))
}

export function sceneryLayout(panRaw: number, sceneW: number, sceneH: number): SceneryLayout {
  const pan = Math.max(0, panRaw)
  // Background: painted 2:1; drawn at frame height, cropped by
  // parallax. The shelf's walk can run longer than the painting's
  // slack, so the drift pins at the painting's right edge rather
  // than exposing the frame — the fence keeps walking, the
  // background simply arrives.
  const bgW = sceneH * 2
  const bg: DrawRect = {
    x: -Math.min(pan * PARALLAX, Math.max(0, bgW - sceneW)),
    y: 0,
    w: bgW,
    h: sceneH,
  }
  // Fence: painted 3:1 and loopable — tiles at the band height.
  const tileW = FENCE_H * 3
  const off = -(pan % tileW)
  const fenceTiles: DrawRect[] = []
  for (let x = off - tileW; x < sceneW; x += tileW) {
    fenceTiles.push({ x, y: FENCE_TOP, w: tileW, h: FENCE_H })
  }
  // Apron: painted 3:2, transparent head — drawn full width at the
  // frame's foot so its gravel is the scene's one ground.
  const apronH = (sceneW / 3) * 2
  const apron: DrawRect = { x: 0, y: sceneH - apronH, w: sceneW, h: apronH }
  // Severine's table at stage scale, slab on the pot's line.
  const contentW = TABLE_CONTENT.x1 - TABLE_CONTENT.x0
  const scale = (sceneW * TABLE_WIDTH_FRACTION) / contentW
  const contentLeft = (sceneW - contentW * scale) / 2
  const table: DrawRect = {
    x: contentLeft - TABLE_CONTENT.x0 * scale,
    y: SLAB_TOP_Y - TABLE_CONTENT.y0 * scale,
    w: TABLE_SRC.w * scale,
    h: TABLE_SRC.h * scale,
  }
  return {
    bg,
    fenceTiles,
    apron,
    table,
    tableScale: scale,
    tableFeetY: SLAB_TOP_Y + (TABLE_CONTENT.y1 - TABLE_CONTENT.y0) * scale,
    tableSlabTopY: SLAB_TOP_Y,
  }
}

/** Paint the scenery underlay: background, fence band, the one
 *  ground, Severine's table. The tree's pot is NOT painted here —
 *  paint.ts draws it over the table, as the scene composes it. */
export function drawScenery(
  ctx: CanvasRenderingContext2D,
  images: BenchSceneryImages,
  pan: number,
  sceneW: number,
  sceneH: number,
): void {
  const layout = sceneryLayout(pan, sceneW, sceneH)
  const { bg, fenceTiles, apron, table } = layout
  ctx.drawImage(images.bg, bg.x, bg.y, bg.w, bg.h)
  for (const tile of fenceTiles) {
    ctx.drawImage(images.fence, tile.x, tile.y, tile.w, tile.h)
  }
  ctx.drawImage(images.apron, apron.x, apron.y, apron.w, apron.h)
  ctx.drawImage(images.table, table.x, table.y, table.w, table.h)
}

/** The Shelf's room: the same wide background, the same long
 *  fence, the same gravel ground — without the bench's table.
 *  The shelf's boards hang on this fence (drawShelfBoard), and
 *  walking the shelf line pans this room: fence at full rate,
 *  background at the parallax fraction. */
export function drawShelfRoom(
  ctx: CanvasRenderingContext2D,
  images: BenchSceneryImages,
  pan: number,
  sceneW: number,
  sceneH: number,
): void {
  const { bg, fenceTiles, apron } = sceneryLayout(pan, sceneW, sceneH)
  ctx.drawImage(images.bg, bg.x, bg.y, bg.w, bg.h)
  for (const tile of fenceTiles) {
    ctx.drawImage(images.fence, tile.x, tile.y, tile.w, tile.h)
  }
  ctx.drawImage(images.apron, apron.x, apron.y, apron.w, apron.h)
}

/* ------------------------------------------------------------------ */
/* The Shelf (scene 1) — shelf boards along the fence line.         */
/*                                                                  */
/* The shelf is not a grid of pictures: it is boards mounted on     */
/* the shared fence, and the record's trees STAND on the boards as  */
/* objects in the room — pot base on the board's top edge, contact  */
/* shadow under the pot, name set on the ground beneath. Moving     */
/* along the shelf is walking the fence line (the pan above). Two   */
/* boards: the trees alternate along the walk — upper board, lower  */
/* board, upper, lower — the lower board offset by half a spacing,  */
/* so reading the line left to right reads the shelf in order, and  */
/* a lower tree's canopy rises between the upper board's pots.      */
/* ------------------------------------------------------------------ */

/** Shelf trees are the small trees: the grown scene at this scale. */
export const SHELF_TREE_SCALE = 0.3
/** Horizontal spacing between neighbouring pots on a board. */
export const SHELF_SPACING = 210
/** The board's thickness (its front face). */
export const SHELF_BOARD_H = 15
/** Board top edges: both stand on the fence band (y 64–464 in the
 *  room layout); the lower board stands at the fence's foot. */
export const SHELF_BOARD_TOPS: readonly [number, number] = [218, 452]
/** Clear space at each end of the walked line. */
const SHELF_MARGIN = 130
/** Canopy apex to pot base in grown scene coordinates: the growth
 *  grammar's apex is fixed (measured y ≈ 69 against the pot base
 *  at POT_BASE_Y, on wood and sumi trees alike), so every tree
 *  rises the same height above the board it stands on. */
export const SHELF_RISE = POT_BASE_Y - 69

export interface ShelfPlacement {
  /** Index into the shelf's tree list (shelf order). */
  index: number
  /** 0 = upper board, 1 = lower board. */
  board: 0 | 1
  /** Pot centre in walked-world coordinates (before the pan). */
  worldX: number
  /** The top edge of the board this tree stands on. */
  boardTopY: number
}

export interface ShelfLayout {
  placements: ShelfPlacement[]
  /** How far the shelf line can be walked (scene units). */
  panMax: number
}

export function shelfLayout(count: number, sceneW: number): ShelfLayout {
  const placements: ShelfPlacement[] = []
  const perBoard: [number, number] = [0, 0]
  for (let i = 0; i < count; i++) {
    const board = (i % 2) as 0 | 1
    const k = perBoard[board]++
    placements.push({
      index: i,
      board,
      worldX: SHELF_MARGIN + (board === 1 ? SHELF_SPACING / 2 : 0) + k * SHELF_SPACING,
      boardTopY: SHELF_BOARD_TOPS[board],
    })
  }
  let rightmost = 0
  for (const p of placements) rightmost = Math.max(rightmost, p.worldX + SHELF_SPACING / 2)
  return { placements, panMax: Math.max(0, rightmost + SHELF_MARGIN - sceneW) }
}

/** One shelf board, painted as a board: a lit top edge, a warm
 *  front face, and the soft shadow it throws on the fence below.
 *  The board runs the whole walked line (x0–x1 in screen coords). */
export function drawShelfBoard(
  ctx: CanvasRenderingContext2D,
  x0: number,
  x1: number,
  topY: number,
): void {
  const grad = ctx.createLinearGradient(0, topY, 0, topY + SHELF_BOARD_H)
  grad.addColorStop(0, '#a07c50')
  grad.addColorStop(0.27, '#8a6a44')
  grad.addColorStop(1, '#6e5233')
  ctx.fillStyle = grad
  ctx.fillRect(x0, topY, x1 - x0, SHELF_BOARD_H)
  ctx.fillStyle = 'rgba(255,255,255,0.35)'
  ctx.fillRect(x0, topY, x1 - x0, 1)
  ctx.fillStyle = 'rgba(60,40,10,0.22)'
  ctx.fillRect(x0, topY + SHELF_BOARD_H + 2, x1 - x0, 5)
}

/* ------------------------------------------------------------------ */
/* Loading — module-cached; the canvas paints scenery once the      */
/* paintings arrive, and paints the plain scene until then.         */
/* ------------------------------------------------------------------ */

let cache: Promise<BenchSceneryImages> | null = null

function loadOne(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => reject(new Error(`bench scenery failed to load: ${url}`))
    img.src = url
  })
}

export function loadScenery(): Promise<BenchSceneryImages> {
  if (!cache) {
    cache = Promise.all([
      loadOne(bgWideUrl),
      loadOne(fenceLongUrl),
      loadOne(apronUrl),
      loadOne(tableUrl),
    ]).then(([bg, fence, apron, table]) => ({ bg, fence, apron, table }))
    // A failed load must not wedge the surface on the plain scene
    // forever — clear the cache so a later mount can retry.
    cache.catch(() => {
      cache = null
    })
  }
  return cache
}
