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
 * Walking the fence line: a bounded horizontal pan — the fence
 * (the 3× loopable painting) travels at full rate, the background
 * drifts at a fraction of it (parallax).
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

/** How far the fence line can be walked in this slice (scene units). */
export const PAN_MAX = 420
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

export function clampPan(pan: number): number {
  return Math.min(PAN_MAX, Math.max(0, pan))
}

export function sceneryLayout(panRaw: number, sceneW: number, sceneH: number): SceneryLayout {
  const pan = clampPan(panRaw)
  // Background: painted 2:1; drawn at frame height, cropped by parallax.
  const bg: DrawRect = { x: -pan * PARALLAX, y: 0, w: sceneH * 2, h: sceneH }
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
