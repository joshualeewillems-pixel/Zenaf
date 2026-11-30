/**
 * The Garden's sky — the Living Sky's own sun and moon, standing
 * over Rumi's garden (founder correction, 2026-11-30).
 *
 * The #543 fix stood the Living Sky PLATE behind the garden as
 * its backdrop, but the plate is only the painting: the sky's
 * celestial bodies are not in it. Where they do appear — the
 * Living Tree — they are rendered live from the sky's astronomy
 * (`living-tree/astro.stateAt`: the founder's sun-arc law, the
 * moon's projected position, phase and bright-limb angle, the
 * ensō rings turning with the minute). This layer renders the
 * same bodies from the same state, with the same assets at the
 * same sizes, over the Garden's backdrop: the layer's frame is
 * the plate's own rect in sky space (SKY_PLATE_RECT — the rect
 * LivingSkyScene paints the plate into), mapped onto where the
 * backdrop plate actually lands in this viewport
 * (gardenLogic.skyBackdropRect). One astronomy, one geometry —
 * the Garden and the Tree show the same sky at the same moment,
 * and the garden painting itself, layered in front, occludes
 * the bodies where its pavilion and banks stand.
 *
 * The clock furniture (tracks, ticks, the XII) is NOT carried
 * over: it belongs to the Tree scene's mountain-masked clock,
 * not to the bodies. Stars likewise stay the Tree's — the
 * founder's correction names the sun and the moon.
 *
 * Discipline mirrors the scene's own: fail-soft (any failure
 * leaves the bare backdrop, never a crash), and a visitor who
 * prefers reduced motion gets the bodies at their static
 * position for the current time — painted once, no loop.
 */
import { useEffect, useRef, useState } from 'react'
import {
  APTOS_LAT,
  APTOS_LON,
  ensoAngleDeg,
  moonLitPoints,
  moonRingAngleDeg,
  stateAt,
} from '../living-tree/astro'
import { SKY_PLATE_RECT } from '../living-tree/skyGeometry'
import ensoSunUrl from '../assets/living-sky/enso-sun.webp'
import ensoMoonUrl from '../assets/living-sky/enso-moon.webp'
import moonFaceUrl from '../assets/living-sky/moon-face.webp'
import { skyBackdropRect } from './gardenLogic'

/* The moon's lit-boundary path in local coords (r = 20, pre-×1.5)
 * — the same serialization LivingSkyScene applies to
 * astro.moonLitPoints. */
function moonPathD(k: number, r: number): string {
  const pts = moonLitPoints(k)
  let d = ''
  pts.forEach((p, i) => {
    d += (i ? 'L' : 'M') + (p[0] * r).toFixed(2) + ' ' + (p[1] * r).toFixed(2)
  })
  return pts.length ? d + 'Z' : ''
}
const MOON_DARK_D = moonPathD(1, 20)

export default function GardenSky({ width, height }: { width: number; height: number }) {
  const sunGRef = useRef<SVGGElement | null>(null)
  const sunDiscRef = useRef<SVGImageElement | null>(null)
  const moonGRef = useRef<SVGGElement | null>(null)
  const moonRotRef = useRef<SVGGElement | null>(null)
  const moonLitRef = useRef<SVGPathElement | null>(null)
  const moonDarkRef = useRef<SVGPathElement | null>(null)
  const moonRingRef = useRef<SVGImageElement | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    const reducedMotion =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches

    let lastLitKey = -1
    let lastSec = -1
    let raf = 0
    let stopped = false

    /* One astronomy step (1 Hz, as the Tree's scene): the sun on
     * the founder's arc, the moon at her projected place, her
     * terminator clipped from the live illumination. */
    const update = (now: Date) => {
      const minutes =
        now.getHours() * 60 + now.getMinutes() + now.getSeconds() / 60
      const st = stateAt(minutes, now, APTOS_LAT, APTOS_LON)

      const sunG = sunGRef.current
      if (sunG) {
        if (st.sun.up && st.sun.pos) {
          sunG.setAttribute('opacity', '1')
          sunG.setAttribute(
            'transform',
            `translate(${st.sun.pos.x.toFixed(1)} ${st.sun.pos.y.toFixed(1)})`,
          )
        } else {
          sunG.setAttribute('opacity', '0')
        }
      }

      const mg = moonGRef.current
      if (mg) {
        if (st.moon.up) {
          mg.setAttribute('opacity', '1')
          mg.setAttribute(
            'transform',
            `translate(${st.moon.x.toFixed(1)} ${st.moon.y.toFixed(1)})`,
          )
          moonRotRef.current?.setAttribute(
            'transform',
            `rotate(${st.moon.angDeg.toFixed(1)})`,
          )
          const litKey = Math.round(st.moon.illum * 40)
          if (litKey !== lastLitKey) {
            lastLitKey = litKey
            moonLitRef.current?.setAttribute('d', moonPathD(st.moon.illum, 20))
          }
          moonDarkRef.current?.setAttribute(
            'opacity',
            (0.16 * (1 - st.moon.illum * 0.5)).toFixed(3),
          )
        } else {
          mg.setAttribute('opacity', '0')
        }
      }
    }

    /* The ensō rotations are pure functions of the minute —
     * applied every frame so the creep stays smooth. */
    const paintRotations = (now: Date) => {
      const minutes =
        now.getHours() * 60 +
        now.getMinutes() +
        now.getSeconds() / 60 +
        now.getMilliseconds() / 60000
      sunDiscRef.current?.setAttribute(
        'transform',
        `rotate(${ensoAngleDeg(minutes).toFixed(2)})`,
      )
      moonRingRef.current?.setAttribute(
        'transform',
        `rotate(${moonRingAngleDeg(minutes).toFixed(2)})`,
      )
    }

    try {
      const t0 = new Date()
      update(t0)
      paintRotations(t0)
      if (reducedMotion) return
      const loop = () => {
        raf = requestAnimationFrame(loop)
        if (stopped) return
        if (typeof document !== 'undefined' && document.hidden) {
          lastSec = -1
          return
        }
        const now = new Date()
        paintRotations(now)
        if (now.getSeconds() !== lastSec) {
          lastSec = now.getSeconds()
          update(now)
        }
      }
      raf = requestAnimationFrame(loop)
    } catch {
      /* Fail-soft: the bare backdrop stands; no bodies, no crash. */
      setFailed(true)
    }
    return () => {
      stopped = true
      if (raf) cancelAnimationFrame(raf)
    }
  }, [])

  if (failed || width <= 0 || height <= 0) return null
  const rect = skyBackdropRect(width, height)

  return (
    <div
      data-testid="garden-sky-bodies"
      aria-hidden="true"
      className="absolute overflow-hidden"
      style={{
        left: rect.left,
        top: rect.top,
        width: rect.width,
        height: rect.height,
        pointerEvents: 'none',
      }}
    >
      <svg
        data-testid="garden-sky-svg"
        viewBox={`${SKY_PLATE_RECT.x} ${SKY_PLATE_RECT.y} ${SKY_PLATE_RECT.w} ${SKY_PLATE_RECT.h}`}
        preserveAspectRatio="none"
        className="block h-full w-full"
      >
        <defs>
          <radialGradient id="garden-sun-glow">
            <stop offset="0%" stopColor="#f4a58c" stopOpacity=".5" />
            <stop offset="55%" stopColor="#ee9a7d" stopOpacity=".16" />
            <stop offset="100%" stopColor="#ee9a7d" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="garden-moon-glow">
            <stop offset="0%" stopColor="#dcbfff" stopOpacity=".3" />
            <stop offset="100%" stopColor="#dcbfff" stopOpacity="0" />
          </radialGradient>
          {/* Moon phase clip: the sampled lit-boundary path clips
              the static face asset, as on the Tree — vector path
              only, no image inside the clip. */}
          <clipPath id="garden-moon-clip">
            <path ref={moonLitRef} />
          </clipPath>
        </defs>
        <g ref={moonGRef} data-testid="garden-sky-moon" opacity={0}>
          <g transform="scale(1.5)">
            <circle r={42} fill="url(#garden-moon-glow)" />
            <g ref={moonRotRef}>
              <path ref={moonDarkRef} d={MOON_DARK_D} fill="#2e1b47" />
              <image href={moonFaceUrl} x={-20} y={-20} width={40} height={40} opacity={0.05} />
              <g clipPath="url(#garden-moon-clip)">
                <image href={moonFaceUrl} x={-20} y={-20} width={40} height={40} />
              </g>
            </g>
            <image ref={moonRingRef} href={ensoMoonUrl} x={-31} y={-31} width={62} height={62} />
          </g>
        </g>
        <g ref={sunGRef} data-testid="garden-sky-sun" opacity={0}>
          <circle r={147} fill="url(#garden-sun-glow)" />
          <image ref={sunDiscRef} href={ensoSunUrl} x={-63} y={-63} width={126} height={126} />
        </g>
      </svg>
    </div>
  )
}
