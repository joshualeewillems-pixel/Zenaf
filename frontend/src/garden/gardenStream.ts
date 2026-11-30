/**
 * The Garden's stream — Aria's water, in the plate's channel.
 *
 * The water is the Resonance Atelier's field engine itself
 * (aria-atelier/waterEngine — the Well's water), not a garden
 * engine: the founder's standing direction is that the plate's
 * transparent channel exists so Aria's water flows beneath it.
 * This module is only the compositing: each frame the field is
 * drawn over the study's own ground (exactly as the Atelier
 * composites it) and masked through the channel mask
 * (destination-in), so no water pixel can ever show outside
 * the channel — not at the banks, not at the bottom mouth,
 * where it leaves through the channel's own opening.
 *
 * The discipline is the garden's, the water is Aria's: water
 * only inside the channel, the flow present along the channel's
 * whole course, fail-soft where a 2d canvas is unavailable
 * (jsdom — the surface renders its structure without the water
 * rather than crashing), and a visitor who prefers reduced
 * motion gets the field's Movement II still, the same still
 * the Atelier shows.
 *
 * The mask's encoding (the 2026-11-30 teal-void root cause):
 * channel-mask.png carries the channel in LUMINANCE — white
 * channel on black, no alpha channel at all. Drawn raw into a
 * canvas it is opaque everywhere, and destination-in keys on
 * alpha, so an unconverted mask masks nothing: the water then
 * fills the whole plate rect under the painting, and through
 * the plate's transparent surround its flat body colour stands
 * where the Living Sky should be. The mask canvas is therefore
 * built by converting luminance to alpha (maskAlpha below);
 * with that, the water exists only in the channel and the sky
 * shows through the surround as the plate's design intends.
 */
import { ResonanceField, WATER_GROUND } from '../aria-atelier/waterEngine'

/**
 * Convert a luminance-encoded mask's pixel data in place:
 * each pixel's alpha becomes its luminance (times any alpha
 * it already carries), and its colour becomes white — so a
 * destination-in composite, which keys on alpha, keeps the
 * water exactly where the mask is bright. Pure — the gate
 * arithmetic lives here so tests assert it directly.
 */
export function maskAlphaFromLuminance(data: Uint8ClampedArray): void {
  for (let i = 0; i < data.length; i += 4) {
    const lum = Math.max(data[i], data[i + 1], data[i + 2])
    data[i] = 255
    data[i + 1] = 255
    data[i + 2] = 255
    data[i + 3] = Math.round(lum * (data[i + 3] / 255))
  }
}

/**
 * Flow direction (founder correction, 2026-11-30): painted raw,
 * the field's apparent drift runs UP-frame — its phases advance
 * against the wave vectors, so the ink climbs and leans left.
 * The Garden's channel runs the other way: in under the bridge
 * at the top, out the bottom mouth — downstream is down-frame,
 * leaning slightly left along the centreline's own net course.
 * The compositor therefore paints the field under a vertical
 * flip (this matrix: (x, y) → (x, h − y)), whose mirror turns
 * the drift downstream without touching the engine: the flip
 * is a property of this composite, never of Aria's water, and
 * her own screens are unchanged. The gate arithmetic lives
 * here, pure, so tests pin the direction against the recorded
 * centreline.
 */
export type CanvasMatrix = [number, number, number, number, number, number]

export function fieldOrientationTransform(w: number, h: number): CanvasMatrix {
  void w
  return [1, 0, 0, -1, 0, h]
}

/** A direction vector under a matrix from fieldOrientationTransform. */
export function orientDirection(
  m: CanvasMatrix,
  vx: number,
  vy: number,
): [number, number] {
  return [m[0] * vx + m[2] * vy, m[1] * vx + m[3] * vy]
}

export interface GardenStream {
  available: boolean
  start: () => void
  stop: () => void
}

const UNAVAILABLE: GardenStream = { available: false, start: () => {}, stop: () => {} }

export function createGardenStream(canvas: HTMLCanvasElement, mask: HTMLImageElement): GardenStream {
  const ctx = typeof canvas.getContext === 'function' ? canvas.getContext('2d') : null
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
    const dpr = Math.min(2, typeof window !== 'undefined' ? window.devicePixelRatio || 1 : 1)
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
      maskCtx.clearRect(0, 0, W, H)
      maskCtx.drawImage(mask, 0, 0, W, H)
      /* The shipped mask is luminance-encoded (no alpha):
       * convert, or destination-in would keep the water
       * everywhere and bury the sky under flat body colour. */
      const maskData = maskCtx.getImageData(0, 0, W, H)
      maskAlphaFromLuminance(maskData.data)
      maskCtx.putImageData(maskData, 0, 0)
    }
    return true
  }

  /* One frame of the stream: the field over its ground, masked
   * to the channel, blitted into the scene's water canvas. */
  const composite = () => {
    if (!resize()) return
    const W = scene.width
    const H = scene.height
    sceneCtx.clearRect(0, 0, W, H)
    sceneCtx.fillStyle = WATER_GROUND
    sceneCtx.fillRect(0, 0, W, H)
    /* The field is painted under the downstream flip (see
     * fieldOrientationTransform): its native drift climbs, the
     * channel's water must descend. */
    sceneCtx.save()
    sceneCtx.transform(...fieldOrientationTransform(W, H))
    field.paintField(sceneCtx, 0, 0, W, H)
    sceneCtx.restore()
    // The mask is the law: water exists only inside the channel.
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
