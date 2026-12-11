/**
 * The landing scene's water — Aria's water over the painting's
 * waterfalls and in its Well (founder directives, 2026-12-11).
 *
 * The water is the Resonance Atelier's field engine itself
 * (aria-atelier/waterEngine — the Well's water, Aria the
 * Weaver's seat colour carried in its voices), the same water
 * the Garden's stream runs (garden/gardenStream). This module
 * is only the compositing. The painted water stays underneath
 * as the form, so the field canvas is painted directly —
 * paintField draws the field itself, no ground composite — and
 * her moving water rides over the painted water, kept inside
 * each channel's measured mask by destination-in, so no water
 * pixel can show outside its channel.
 *
 * Flow direction is the Garden's recorded law (founder
 * correction, 2026-11-30): painted raw, the field's apparent
 * drift runs UP-frame, so each falling channel is painted
 * under a vertical flip about its own centreline and the water
 * runs DOWN. The Well's pool is not a fall: it carries the
 * field unflipped, exactly as the Atelier's own well does
 * (blitTo's centre-cropped draw). The flip is a property of
 * this composite, never of the engine; her own screens are
 * unchanged.
 *
 * The masks ship luminance-encoded (white channel on black, no
 * alpha), exactly like the Garden's channel mask, and are
 * converted with the stream's own maskAlphaFromLuminance —
 * destination-in keys on alpha, so an unconverted mask would
 * mask nothing (the 2026-11-30 teal-void root cause).
 *
 * SCROLL3 (2026-12-11, the zoom-crash fix): the composite used
 * to run on ONE full-frame canvas with full-frame offscreen
 * scene + mask canvases behind it — at device resolution that
 * is three full-frame surfaces repainted at the field's ~30fps,
 * a standing cost the WebKit renderer pays again on every
 * pinch-zoom repaint. The water now runs per channel: each
 * channel has its own small canvas (in the scene, positioned
 * over its channel rect) and its own small offscreens, and ONE
 * ResonanceField is shared by all four channels — the field's
 * per-instance precompute is the expensive part, and it is
 * built once. The engine calls the blit back per target
 * canvas, so each frame paints only that channel's entry.
 *
 * Fail-soft where a 2d canvas is unavailable (jsdom): the
 * scene renders its structure without the water rather than
 * crashing. A visitor who prefers reduced motion gets the
 * field's Movement II still, the same still the Atelier shows.
 */
import { ResonanceField } from '../aria-atelier/waterEngine'
import { maskAlphaFromLuminance } from '../garden/gardenStream'

export interface FallChannel {
  x: number
  y: number
  w: number
  h: number
}

/**
 * The two waterfall channels, in scene units, measured on the
 * source painting and converted by its scene mapping (see
 * skyGeometry.ts). RE-MEASURED 2026-12-11 (scroll2 fix): the
 * first build's boxes sat on the rock BESIDE the left channel
 * (its ink covered source x 110–160 where the cascade runs at
 * x 78–125) and covered only the left ~60% of the right fan —
 * the founder's zooms showed both painted falls bare with the
 * field running on bare rock. The channels are now traced on
 * the white water itself: left falls beside the red maples,
 * source box (74, 416)–(168, 588), lip to pool; the falls
 * under the bridge, source box (622, 874)–(788, 970), the
 * full fan, lip to the stall canopy. falls-channel-left.webp
 * / falls-channel-right.webp are exactly those boxes' crops:
 * a hand polygon around each cascade ∩ a water score
 * (luminance − 1.1·(R−B); measured water ≈170–249 against
 * rock/parchment ≈122–137), soft alpha, speckles removed,
 * feathered — the field runs on the water, nowhere else.
 */
export const FALL_CHANNELS: FallChannel[] = [
  { x: 31.5, y: 127.0, w: 40.0, h: 73.1 },
  { x: 264.4, y: 321.5, w: 70.6, h: 40.8 },
]

/**
 * The Well's two channels (founder directive, 2026-12-11 —
 * "we should also have the well have aria's water in it"),
 * measured on the placed painting the same way: the pool is
 * the violet water surface inside the stone rim, source box
 * (344, 1365)–(543, 1409); well-pool-mask.webp is that box's
 * crop carrying an ellipse fitted to the measured water
 * surface (source (352, 1373)–(535, 1401), inset inside the
 * rim, feathered) — the field rides the pool only, never the
 * stones. The spout is the bamboo pipe's falling stream, the
 * well's inflow, source box (420, 1298)–(490, 1404);
 * well-spout-mask.webp is traced on the stream's bright water
 * (a brightness score inside a tapering hand polygon, lip to
 * splash), and it is painted under the falls flip — it is a
 * fall in miniature.
 */
export const WELL_POOL_CHANNEL: FallChannel = {
  x: 146.2,
  y: 530.4,
  w: 84.6,
  h: 18.7,
}
export const WELL_SPOUT_CHANNEL: FallChannel = {
  x: 178.5,
  y: 501.9,
  w: 29.8,
  h: 45.1,
}

export type CanvasMatrix = [number, number, number, number, number, number]

/**
 * The downstream flip for one channel rect: (x, y) →
 * (x, 2·rect.y + rect.h − y) — a vertical mirror about the
 * rect's own horizontal centreline, turning the field's
 * native up-frame drift into a descent. Pure, so tests pin
 * the direction.
 */
export function fallsFlipTransform(rect: FallChannel): CanvasMatrix {
  return [1, 0, 0, -1, 0, 2 * rect.y + rect.h]
}

/** A direction vector under a matrix from fallsFlipTransform. */
export function orientDirection(
  m: CanvasMatrix,
  vx: number,
  vy: number,
): [number, number] {
  return [m[0] * vx + m[2] * vy, m[1] * vx + m[3] * vy]
}

export interface FallsWater {
  available: boolean
  start: () => void
  stop: () => void
}

const UNAVAILABLE: FallsWater = {
  available: false,
  start: () => {},
  stop: () => {},
}

/** One water channel: its own canvas in the scene, its mask
 *  image (the channel box's crop, luminance-encoded), the
 *  channel rect it covers, and whether the water falls
 *  (painted under the downstream flip) or rests (the pool,
 *  unflipped, as in the Atelier). */
export interface SceneWaterEntry {
  canvas: HTMLCanvasElement
  mask: HTMLImageElement | null
  channel: FallChannel
  flip: boolean
}

interface EntryState {
  entry: SceneWaterEntry
  ctx: CanvasRenderingContext2D
  scene: HTMLCanvasElement
  sceneCtx: CanvasRenderingContext2D
  maskCanvas: HTMLCanvasElement
}

export function createSceneWater(entries: SceneWaterEntry[]): FallsWater {
  const states: EntryState[] = []
  for (const entry of entries) {
    const ctx =
      typeof entry.canvas.getContext === 'function'
        ? entry.canvas.getContext('2d')
        : null
    if (!ctx) return UNAVAILABLE
    const scene = document.createElement('canvas')
    const sceneCtx = scene.getContext('2d')
    const maskCanvas = document.createElement('canvas')
    if (!sceneCtx || !maskCanvas.getContext('2d')) return UNAVAILABLE
    states.push({ entry, ctx, scene, sceneCtx, maskCanvas })
  }
  if (!states.length) return UNAVAILABLE

  const field = new ResonanceField()
  if (!field.available) return UNAVAILABLE

  /* Size one entry's surfaces to its canvas (device pixels,
   * DPR capped at 2 as before) and (re)build its mask: the
   * mask image IS the channel box's crop, drawn to fill the
   * entry, then converted from luminance to alpha. */
  const resize = (st: EntryState): boolean => {
    const { canvas } = st.entry
    const w = canvas.clientWidth || canvas.width
    const h = canvas.clientHeight || canvas.height
    if (!w || !h) return false
    const dpr = Math.min(
      2,
      typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1,
    )
    const W = Math.round(w * dpr)
    const H = Math.round(h * dpr)
    if (canvas.width !== W || canvas.height !== H) {
      canvas.width = W
      canvas.height = H
    }
    if (st.scene.width !== W || st.scene.height !== H) {
      st.scene.width = W
      st.scene.height = H
      st.maskCanvas.width = W
      st.maskCanvas.height = H
      const maskCtx = st.maskCanvas.getContext('2d')
      if (!maskCtx) return false
      maskCtx.clearRect(0, 0, W, H)
      if (st.entry.mask)
        maskCtx.drawImage(st.entry.mask, 0, 0, W, H)
      /* The shipped masks are luminance-encoded (no alpha):
       * convert, or destination-in would keep the water
       * everywhere (the stream's 2026-11-30 lesson). */
      const maskData = maskCtx.getImageData(0, 0, W, H)
      maskAlphaFromLuminance(maskData.data)
      maskCtx.putImageData(maskData, 0, 0)
    }
    return true
  }

  /* One channel's frame: the field painted into the entry
   *  under its flip (falls and the spout) or plain (the pool),
   *  masked to the channel, blitted over the painting — the
   *  canvas itself is transparent; the painted water beneath
   *  is the form. */
  const compositeEntry = (target: HTMLCanvasElement) => {
    const st = states.find((s) => s.entry.canvas === target)
    if (!st || !resize(st)) return
    const W = st.scene.width
    const H = st.scene.height
    const { sceneCtx } = st
    sceneCtx.clearRect(0, 0, W, H)
    if (st.entry.flip) {
      sceneCtx.save()
      sceneCtx.transform(
        ...fallsFlipTransform({ x: 0, y: 0, w: W, h: H }),
      )
      field.paintField(sceneCtx, 0, 0, W, H)
      sceneCtx.restore()
    } else {
      field.paintField(sceneCtx, 0, 0, W, H)
    }
    // The mask is the law: water exists only in its channel.
    sceneCtx.globalCompositeOperation = 'destination-in'
    sceneCtx.drawImage(st.maskCanvas, 0, 0)
    sceneCtx.globalCompositeOperation = 'source-over'
    st.ctx.clearRect(0, 0, st.entry.canvas.width, st.entry.canvas.height)
    st.ctx.drawImage(st.scene, 0, 0)
  }

  const compositeAll = () => {
    for (const st of states) compositeEntry(st.entry.canvas)
  }

  const reducedMotion =
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches

  let running = false

  return {
    available: true,
    start: () => {
      if (running) return
      /* Under reduced motion the field answers nothing (the
       * Atelier's spec §4): show its Movement II still, once. */
      field.reducedMotion = reducedMotion
      if (reducedMotion) {
        field.seek(20)
        compositeAll()
        return
      }
      running = true
      field.start(
        () => states.map((s) => s.entry.canvas),
        (_field, target) => compositeEntry(target),
      )
    },
    stop: () => {
      running = false
      field.stop()
    },
  }
}
