/**
 * The landing scene's waterfalls — Aria's water, over the
 * painting's falls (founder directive, 2026-12-11).
 *
 * The water is the Resonance Atelier's field engine itself
 * (aria-atelier/waterEngine — the Well's water, Aria the
 * Weaver's seat colour carried in its voices), the same water
 * the Garden's stream runs (garden/gardenStream). This module
 * is only the compositing, and it differs from the stream's in
 * one deliberate way: the Garden's channel is a transparent cut
 * in a plate, so the stream lays the field over the study's
 * ground; here the painted falls stay underneath as the form,
 * so the field canvas is painted directly — paintField draws
 * the field itself, no ground composite — and her moving water
 * rides over the painted cascade, kept inside the falls'
 * measured channel masks by destination-in, so no water pixel
 * can show outside the falls.
 *
 * Flow direction is the Garden's recorded law (founder
 * correction, 2026-11-30): painted raw, the field's apparent
 * drift runs UP-frame, so each channel is painted under a
 * vertical flip about its own centreline and the water runs
 * DOWN the falls. The flip is a property of this composite,
 * never of the engine; her own screens are unchanged.
 *
 * The masks ship luminance-encoded (white channel on black, no
 * alpha), exactly like the Garden's channel mask, and are
 * converted with the stream's own maskAlphaFromLuminance —
 * destination-in keys on alpha, so an unconverted mask would
 * mask nothing (the 2026-11-30 teal-void root cause).
 *
 * Fail-soft where a 2d canvas is unavailable (jsdom): the scene
 * renders its structure without the water rather than crashing.
 * A visitor who prefers reduced motion gets the field's
 * Movement II still, the same still the Atelier shows.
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

export function createFallsWater(
  canvas: HTMLCanvasElement,
  masks: HTMLImageElement[],
): FallsWater {
  const ctx =
    typeof canvas.getContext === 'function' ? canvas.getContext('2d') : null
  if (!ctx) return UNAVAILABLE

  const field = new ResonanceField()
  if (!field.available) return UNAVAILABLE

  const scene = document.createElement('canvas')
  const sceneCtx = scene.getContext('2d')
  const maskCanvas = document.createElement('canvas')
  const maskCtx = maskCanvas.getContext('2d')
  if (!sceneCtx || !maskCtx) return UNAVAILABLE

  const resize = () => {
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
    if (scene.width !== W || scene.height !== H) {
      scene.width = W
      scene.height = H
      maskCanvas.width = W
      maskCanvas.height = H
      const sx = W / 400
      const sy = H / 660
      maskCtx.clearRect(0, 0, W, H)
      FALL_CHANNELS.forEach((ch, i) => {
        const m = masks[i]
        if (m) maskCtx.drawImage(m, ch.x * sx, ch.y * sy, ch.w * sx, ch.h * sy)
      })
      /* The shipped masks are luminance-encoded (no alpha):
       * convert, or destination-in would keep the water
       * everywhere (the stream's 2026-11-30 lesson). */
      const maskData = maskCtx.getImageData(0, 0, W, H)
      maskAlphaFromLuminance(maskData.data)
      maskCtx.putImageData(maskData, 0, 0)
    }
    return true
  }

  /* One frame: the field painted into each channel under its
   * downstream flip, masked to the channels, blitted over the
   * painting (the canvas itself is transparent — the painted
   * falls beneath are the form). */
  const composite = () => {
    if (!resize()) return
    const W = scene.width
    const H = scene.height
    const sx = W / 400
    const sy = H / 660
    sceneCtx.clearRect(0, 0, W, H)
    for (const ch of FALL_CHANNELS) {
      const r = { x: ch.x * sx, y: ch.y * sy, w: ch.w * sx, h: ch.h * sy }
      sceneCtx.save()
      sceneCtx.transform(...fallsFlipTransform(r))
      field.paintField(sceneCtx, r.x, r.y, r.w, r.h)
      sceneCtx.restore()
    }
    // The masks are the law: water exists only in the falls.
    sceneCtx.globalCompositeOperation = 'destination-in'
    sceneCtx.drawImage(maskCanvas, 0, 0)
    sceneCtx.globalCompositeOperation = 'source-over'
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(scene, 0, 0)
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
        composite()
        return
      }
      running = true
      field.start(() => [canvas], () => composite())
    },
    stop: () => {
      running = false
      field.stop()
    },
  }
}
