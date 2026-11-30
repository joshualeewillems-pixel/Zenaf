/**
 * The Garden's stream — animated water that lives only in the
 * plate's channel.
 *
 * The water is drawn on an offscreen canvas and composited
 * through the channel mask (destination-in), so no water pixel
 * can ever show outside the channel — not at the banks, not at
 * the bottom mouth, where it leaves through the channel's own
 * opening. The register is the plate's own grey-teal watercolor
 * family (#5f7a74 deep, #75918b body, #b7c9c6 light — sampled
 * from the founder's plates): a soft body wash, broken light
 * streaks drifting downstream along the channel's centreline,
 * and a few slow sparkles. No flat fields, no hard stripes.
 *
 * The engine is fail-soft, on the Atelier's convention: where a
 * 2d canvas is unavailable (jsdom), `available` is false and
 * every method is a no-op, so the surface renders its structure
 * without the water rather than crashing. A visitor who prefers
 * reduced motion gets one still frame.
 */
import { STREAM_CENTERLINE } from './gardenLogic'

export interface GardenWater {
  available: boolean
  start: () => void
  stop: () => void
}

const DEEP = '#5f7a74'
const BODY = '#75918b'
const LIGHT = '183,201,198'
const SPARK = '224,236,232'

interface Streak {
  /** Distance along the centreline, 0..1. */
  t: number
  /** Perpendicular offset, normalized plate widths. */
  off: number
  /** Downstream speed, centreline-lengths per second. */
  speed: number
  /** Length along the flow, normalized plate heights. */
  len: number
  light: boolean
  alpha: number
  phase: number
}

/** Deterministic pseudo-random from a seed (stable per streak). */
function rand(seed: number): number {
  const v = Math.sin(seed * 127.1 + 311.7) * 43758.5453
  return v - Math.floor(v)
}

function makeStreaks(count: number): Streak[] {
  const out: Streak[] = []
  for (let i = 0; i < count; i++) {
    out.push({
      t: rand(i + 1),
      off: (rand(i + 101) - 0.5) * 0.036,
      speed: 0.008 + rand(i + 201) * 0.014,
      len: 0.018 + rand(i + 301) * 0.035,
      light: rand(i + 401) > 0.32,
      alpha: 0.1 + rand(i + 501) * 0.16,
      phase: rand(i + 601) * Math.PI * 2,
    })
  }
  return out
}

/** Point + tangent at distance t along the normalized centreline. */
function centrelineAt(t: number): { x: number; y: number; dx: number; dy: number } {
  const pts = STREAM_CENTERLINE
  const scaled = Math.min(0.9999, Math.max(0, t)) * (pts.length - 1)
  const i = Math.floor(scaled)
  const f = scaled - i
  const [x0, y0] = pts[i]
  const [x1, y1] = pts[Math.min(i + 1, pts.length - 1)]
  const dx = x1 - x0
  const dy = y1 - y0
  const m = Math.hypot(dx, dy) || 1
  return { x: x0 + dx * f, y: y0 + dy * f, dx: dx / m, dy: dy / m }
}

export function createGardenWater(canvas: HTMLCanvasElement, mask: HTMLImageElement): GardenWater {
  const ctx = typeof canvas.getContext === 'function' ? canvas.getContext('2d') : null
  if (!ctx) {
    return { available: false, start: () => {}, stop: () => {} }
  }

  const scene = document.createElement('canvas')
  const sceneCtx = scene.getContext('2d')
  const maskCanvas = document.createElement('canvas')
  const maskCtx = maskCanvas.getContext('2d')
  if (!sceneCtx || !maskCtx) {
    return { available: false, start: () => {}, stop: () => {} }
  }

  const streaks = makeStreaks(52)
  let raf = 0
  let running = false
  let lastTs = 0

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
    }
    return true
  }

  const draw = (nowMs: number, dt: number) => {
    if (!resize()) return
    const W = scene.width
    const H = scene.height
    const tSec = nowMs / 1000

    sceneCtx.clearRect(0, 0, W, H)
    // The body wash — a soft vertical fall of grey-teal.
    const grad = sceneCtx.createLinearGradient(0, 0, 0, H)
    grad.addColorStop(0, DEEP)
    grad.addColorStop(0.35, BODY)
    grad.addColorStop(0.75, '#7e9c95')
    grad.addColorStop(1, BODY)
    sceneCtx.fillStyle = grad
    sceneCtx.fillRect(0, 0, W, H)

    // Broken light (and a few deep) streaks drifting downstream.
    for (const s of streaks) {
      s.t += s.speed * dt
      if (s.t > 1.02) s.t -= 1.04
      const c = centrelineAt(s.t)
      // Perpendicular in plate space (x normalized by width, y by height —
      // the offset is applied in x only, scaled by the plate aspect).
      const px = (c.x - c.dy * s.off) * W
      const py = (c.y + c.dx * s.off * (W / H)) * H
      const lenPx = s.len * H
      const wobble = Math.sin(tSec * 0.7 + s.phase) * 0.25
      const angle = Math.atan2(c.dy * H, c.dx * W) + wobble * 0.2
      sceneCtx.save()
      sceneCtx.translate(px, py)
      sceneCtx.rotate(angle)
      const flicker = 0.75 + 0.25 * Math.sin(tSec * 0.9 + s.phase * 3)
      sceneCtx.fillStyle = s.light
        ? `rgba(${LIGHT},${(s.alpha * flicker).toFixed(3)})`
        : `rgba(70,95,90,${(s.alpha * 0.8 * flicker).toFixed(3)})`
      sceneCtx.beginPath()
      sceneCtx.ellipse(0, 0, lenPx / 2, Math.max(1.2, lenPx * 0.09), 0, 0, Math.PI * 2)
      sceneCtx.fill()
      sceneCtx.restore()
    }

    // A few slow sparkles.
    for (let i = 0; i < 9; i++) {
      const s = streaks[i * 5]
      const c = centrelineAt((s.t + 0.013 * i) % 1)
      const a = 0.1 + 0.12 * (0.5 + 0.5 * Math.sin(tSec * 1.3 + i * 1.7))
      sceneCtx.fillStyle = `rgba(${SPARK},${a.toFixed(3)})`
      sceneCtx.beginPath()
      sceneCtx.ellipse(c.x * W, c.y * H, W * 0.006, H * 0.0022, 0, 0, Math.PI * 2)
      sceneCtx.fill()
    }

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

  const loop = (ts: number) => {
    if (!running) return
    const dt = lastTs ? Math.min(0.05, (ts - lastTs) / 1000) : 0.016
    lastTs = ts
    draw(ts, dt)
    raf = requestAnimationFrame(loop)
  }

  return {
    available: true,
    start: () => {
      if (running) return
      if (reducedMotion) {
        draw(1200, 0)
        return
      }
      running = true
      lastTs = 0
      raf = requestAnimationFrame(loop)
    },
    stop: () => {
      running = false
      if (raf) cancelAnimationFrame(raf)
      raf = 0
    },
  }
}
