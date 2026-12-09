/**
 * LivingSkyScene — the accepted Living Sky painting as the Living
 * Tree's visual renderer (port plan §1, §5, §8 Increment 1; founder
 * ruling 2026-11-16 08:53 PT).
 *
 * LivingTreeView remains the home-view controller; this component is
 * only its current visual renderer. It consumes the view's existing
 * data (attention/invitation badges, the user's photo) and routes
 * every tap through the view's existing `onTap` handler — no second
 * tree engine, no separate chat mode. The living model underneath
 * (depth, decay, twigs, panels) is untouched and keeps functioning;
 * the painting is the first visible expression of the tree, not its
 * replacement.
 *
 * Scene (400×660 units, layers bottom → top): world plate → ink-wash
 * dawn/dusk + night/tint grades (plate only) → celestial group
 * (mountain-masked: clock tracks, stars, moon, ensō sun) → painted
 * tree stack → transparent hit overlay carrying the 15 medallion tap
 * groups, the attention/invitation badges, and the user's photo over
 * the YOU disc.
 *
 * Increment 1 scope: weather fixed to Clear (the study's Clear row
 * of every dimmer table). The paper-moon variant is NOT ported
 * (founder reverted it 2026-11-16 01:11 PT: "purple was better").
 *
 * Increment 3 (2026-12-08): the study's four toggles are live
 * preferences (skyPrefs.ts, persisted in localStorage; defaults
 * unchanged — turns ON, ticks ON, lines OFF, Wide OFF), switched
 * from the YOU sheet's tree options per §10 D4. The constellation
 * lines draw through the live path below (the projected figures
 * stateAt already computes), in the study's style: one path, paper
 * tones, full opacity once night has fallen. Wide sky remaps every
 * celestial x through astro's wideX/projectWide — the single
 * mapping point; with Wide off the original paths are untouched.
 * prefers-reduced-motion stills the glow pulse and the ensō creep.
 *
 * Animation discipline (the study's): the SVG is built once and
 * mutated via refs from one rAF loop — astronomy recomputed at 1 Hz,
 * the ensō rotations (pure functions of the minute) every frame, and
 * no work at all while the tab is hidden. No raster image sits
 * inside any mask or clipPath (the founder's on-device law).
 */
import { useEffect, useRef } from 'react'
import {
  APTOS_LAT,
  APTOS_LON,
  bodyTimes,
  ensoAngleDeg,
  moonDarkOpacity,
  moonLitKey,
  moonPathD,
  moonRingAngleDeg,
  projectWide,
  stateAt,
  starFill,
  sunArcPos,
  tickMarks,
  washF,
  wideX,
  type TickSeg,
} from './astro'
import {
  SKY_PREFS_DEFAULTS,
  usePrefersReducedMotion,
  type SkyPrefs,
} from './skyPrefs'
import { SKY_PATH_D, STARS } from './skyData'
import { HIT_NODES, PAINTSTACK_TRANSFORM, SKY_PLATE_RECT } from './skyGeometry'
import { USER_WEAVE_COLOR } from '../council/colors'
import plateUrl from '../assets/living-sky/plate.webp'
import washUrl from '../assets/living-sky/wash-dawn.webp'
import canopyBackUrl from '../assets/living-sky/canopy-back.webp'
import glowColourUrl from '../assets/living-sky/glow-colour.webp'
import glowWhiteUrl from '../assets/living-sky/glow-white.webp'
import treePaintedUrl from '../assets/living-sky/tree-painted.webp'
import canopyForeUrl from '../assets/living-sky/canopy-fore.webp'
import ensoSunUrl from '../assets/living-sky/enso-sun.webp'
import ensoMoonUrl from '../assets/living-sky/enso-moon.webp'
import moonFaceUrl from '../assets/living-sky/moon-face.webp'

/**
 * One seat's badge state, computed by LivingTreeView from the same
 * live data (archetype status + keystone attention) and the same
 * helpers (`markerTitle`, `invitationIndicatorLabel`) the
 * computational tree used — the scene renders, the view decides.
 */
export interface SkyBadge {
  /** Attention "!" aria label + title; present iff the marker shows. */
  attentionTitle?: string
  /** Invitation aria label; null/absent renders no indicator. */
  inviteLabel?: string | null
  /** Invitation count for the indicator's text (capped at '9+'). */
  inviteCount?: number
}

export interface LivingSkySceneProps {
  /** Badges keyed by archetype id (seats only). */
  badges: Record<string, SkyBadge>
  /** The signed-in user's profile photo for the YOU disc overlay. */
  userAvatarUrl?: string | null
  /** The photo failed to load — the painted YOU disc shows instead. */
  youImgBroken: boolean
  onYouImgError: () => void
  /** The view's existing tap handler, receiving production datum ids. */
  onTap: (id: string) => void
  /** The study toggles (Increment 3). Optional: absent = the study
   *  defaults, so existing mounts and tests are untouched. */
  prefs?: SkyPrefs
}

const YOU_NODE = HIT_NODES.find((n) => n.id === 'you')!

/* The moon's full dark disc (r = 20, pre-×1.5), drawn through the
 * shared serializer in astro (moonPathD). */
const MOON_DARK_D = moonPathD(1, 20)

/* CSS ease-in-out = cubic-bezier(0.42, 0, 0.58, 1), solved for the
 * given x (Newton iterations on the bezier parameter). Used to drive
 * the glow pulse from the rAF loop with the exact easing the retired
 * CSS keyframes carried. */
function easeInOutCubic(x: number): number {
  const X1 = 0.42
  const X2 = 0.58
  let t = x
  for (let i = 0; i < 5; i++) {
    const u = 1 - t
    const cx = 3 * u * u * t * X1 + 3 * u * t * t * X2 + t * t * t
    const dx = 3 * u * u * X1 + 6 * u * t * (X2 - X1) + 3 * t * t * (1 - X2)
    if (dx < 1e-6) break
    t -= (cx - x) / dx
  }
  const u = 1 - t
  return 3 * u * t * t + t * t * t
}

/* Clock stations: a tick segment starts ON the body's path at an
 * hour point and runs along the path normal; a station is the
 * crossbar centred on that point (study clock redesign). */
interface Station {
  x: number
  y: number
  nx: number
  ny: number
}
function stationOf(s: TickSeg): Station {
  const dx = s.x2 - s.x1
  const dy = s.y2 - s.y1
  const L = Math.hypot(dx, dy) || 1
  return { x: s.x1, y: s.y1, nx: dx / L, ny: dy / L }
}
function stationSeg(st: Station, len: number): string {
  const h = len / 2
  return (
    'M' +
    (st.x - st.nx * h).toFixed(1) +
    ' ' +
    (st.y - st.ny * h).toFixed(1) +
    'L' +
    (st.x + st.nx * h).toFixed(1) +
    ' ' +
    (st.y + st.ny * h).toFixed(1)
  )
}

export function LivingSkyScene({
  badges,
  userAvatarUrl,
  youImgBroken,
  onYouImgError,
  onTap,
  prefs = SKY_PREFS_DEFAULTS,
}: LivingSkySceneProps) {
  const reducedMotion = usePrefersReducedMotion()
  const washRef = useRef<SVGImageElement | null>(null)
  const gradeNightRef = useRef<SVGRectElement | null>(null)
  const gradeTintRef = useRef<SVGRectElement | null>(null)
  const sunClockRef = useRef<SVGGElement | null>(null)
  const moonClockRef = useRef<SVGGElement | null>(null)
  const sunTrackRef = useRef<SVGPathElement | null>(null)
  const moonTrackRef = useRef<SVGPathElement | null>(null)
  const tickSunRef = useRef<SVGPathElement | null>(null)
  const tickMoonRef = useRef<SVGPathElement | null>(null)
  const tickSunNowRef = useRef<SVGPathElement | null>(null)
  const tickMoonNowRef = useRef<SVGPathElement | null>(null)
  const tickNoonRef = useRef<SVGTextElement | null>(null)
  const starElsRef = useRef<Array<SVGCircleElement | null>>([])
  const moonGRef = useRef<SVGGElement | null>(null)
  const moonRotRef = useRef<SVGGElement | null>(null)
  const moonLitRef = useRef<SVGPathElement | null>(null)
  const moonDarkRef = useRef<SVGPathElement | null>(null)
  const moonRingRef = useRef<SVGImageElement | null>(null)
  const sunGRef = useRef<SVGGElement | null>(null)
  const sunDiscRef = useRef<SVGImageElement | null>(null)
  const glowWhiteRef = useRef<HTMLImageElement | null>(null)
  const ticksRef = useRef<SVGGElement | null>(null)
  const linesRef = useRef<SVGPathElement | null>(null)
  /* The animation loop below is built once (empty deps); the
   * Increment 3 preferences reach it through these refs, and a
   * change repaints immediately through repaintRef rather than
   * waiting for the next 1 Hz tick — the study's toggles likewise
   * re-ran update() on change. */
  const prefsRef = useRef(prefs)
  const reducedRef = useRef(reducedMotion)
  const repaintRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    let clockKey = ''
    let clock: ReturnType<typeof tickMarks> | null = null
    let sunStations: Station[] = []
    let moonStations: Station[] = []
    let lastLitKey = -1
    let lastSec = -1
    let raf = 0

    /* A path tangent's unit normal, for the Wide clock geometry. */
    const wideNormal = (tx: number, ty: number): { nx: number; ny: number } => {
      const L = Math.hypot(tx, ty) || 1
      return { nx: -ty / L, ny: tx / L }
    }

    /* Static-per-date clock geometry: tracks, stations, the XII.
     * Under Wide sky the geometry follows the study's rule (its
     * dump-wide.js, mirrored in gen-page.py): each station point
     * is carried through wideX and its crossbar normal is
     * recomputed from the tangent of the wide path — not merely by
     * squeezing the true-projection segment. With Wide off, the
     * stations are the true ones, exactly as Increment 1 built
     * them. */
    const buildClock = (now: Date) => {
      const TK = tickMarks(now, APTOS_LAT, APTOS_LON)
      clock = TK
      const wide = prefsRef.current.wide
      if (wide) {
        const T0 = bodyTimes(now, APTOS_LAT, APTOS_LON)
        sunStations = TK.sun.map((s, i) => {
          if (T0.sunrise === null || T0.sunset === null) return stationOf(s)
          const t = (TK.sunHours[i] * 60 - T0.sunrise) / (T0.sunset - T0.sunrise)
          const p = sunArcPos(t)
          const pa = sunArcPos(Math.max(0, t - 0.004))
          const pb = sunArcPos(Math.min(1, t + 0.004))
          const n = wideNormal(wideX(pb.x) - wideX(pa.x), pb.y - pa.y)
          return { x: wideX(p.x), y: p.y, nx: n.nx, ny: n.ny }
        })
        const mPts = TK.moon.map((s) => ({ x: wideX(s.x1), y: s.y1 }))
        moonStations = mPts.map((p, i) => {
          const pa = mPts[Math.max(0, i - 1)]
          const pb = mPts[Math.min(mPts.length - 1, i + 1)]
          const n = wideNormal(pb.x - pa.x, pb.y - pa.y)
          return { x: p.x, y: p.y, nx: n.nx, ny: n.ny }
        })
      } else {
        sunStations = TK.sun.map(stationOf)
        moonStations = TK.moon.map(stationOf)
      }
      tickSunRef.current?.setAttribute(
        'd',
        sunStations.map((s) => stationSeg(s, 8)).join(''),
      )
      tickMoonRef.current?.setAttribute(
        'd',
        moonStations.map((s) => stationSeg(s, 8)).join(''),
      )
      let d = ''
      for (let i = 0; i <= 60; i++) {
        const p = sunArcPos(i / 60)
        d += (i ? 'L' : 'M') + (wide ? wideX(p.x) : p.x).toFixed(1) + ' ' + p.y.toFixed(1)
      }
      sunTrackRef.current?.setAttribute('d', d)
      moonTrackRef.current?.setAttribute(
        'd',
        moonStations
          .map((s, i) => (i ? 'L' : 'M') + s.x.toFixed(1) + ' ' + s.y.toFixed(1))
          .join(''),
      )
      /* The clock's only numeral: XII above the sun's noon station —
       * the hour nearest the day's midpoint. */
      const T = bodyTimes(now, APTOS_LAT, APTOS_LON)
      if (T.sunrise !== null && T.sunset !== null && sunStations.length) {
        const mid = (T.sunrise + T.sunset) / 2
        let best = 1e9
        let noonIdx = 0
        TK.sunHours.forEach((h, i) => {
          const dt = Math.abs(h * 60 - mid)
          if (dt < best) {
            best = dt
            noonIdx = i
          }
        })
        const np = sunStations[noonIdx]
        if (np) {
          tickNoonRef.current?.setAttribute('x', np.x.toFixed(1))
          tickNoonRef.current?.setAttribute('y', (np.y - 10).toFixed(1))
        }
      }
    }

    const nowSeg = (
      el: SVGPathElement | null,
      stations: Station[],
      hours: number[],
      minutes: number,
    ) => {
      if (!el) return
      let idx = -1
      for (let i = 0; i < hours.length; i++) if (hours[i] * 60 <= minutes) idx = i
      el.setAttribute('d', idx < 0 ? '' : stationSeg(stations[idx], 11))
    }

    /* One astronomy step (1 Hz): positions, phases, grades, clocks.
     * Weather is fixed to Clear in Increment 1 — the study's Clear
     * dimmers (moon 1, wash 1) are the constants here. */
    const update = (now: Date) => {
      const minutes =
        now.getHours() * 60 + now.getMinutes() + now.getSeconds() / 60
      const st = stateAt(minutes, now, APTOS_LAT, APTOS_LON)
      /* The clock geometry is static per date AND per projection:
       * toggling Wide sky rebuilds it through the same path a date
       * change takes. */
      const key = `${now.getFullYear()}-${now.getMonth()}-${now.getDate()}|${prefsRef.current.wide ? 'w' : 't'}`
      if (key !== clockKey) {
        clockKey = key
        buildClock(now)
      }
      /* The single Wide mapping point for positions: every
       * celestial x passes through PX; with Wide off PX is the
       * identity and the original paths are untouched. */
      const PX = (x: number) => (prefsRef.current.wide ? wideX(x) : x)

      /* sun — the founder's arc, masked by the mountains */
      const sunG = sunGRef.current
      if (sunG) {
        if (st.sun.up && st.sun.pos) {
          sunG.setAttribute('opacity', '1')
          sunG.setAttribute(
            'transform',
            `translate(${PX(st.sun.pos.x).toFixed(1)} ${st.sun.pos.y.toFixed(1)})`,
          )
        } else {
          sunG.setAttribute('opacity', '0')
        }
      }

      /* stars: day paper at full opacity once night has fallen
       * (starF gate, not a fade) */
      const night = st.grades.starF > 0.5
      const vis = new Map(st.stars.map((s) => [s.i, s]))
      starElsRef.current.forEach((el, idx) => {
        if (!el) return
        const rec = vis.get(idx)
        if (rec && night) {
          el.setAttribute('cx', PX(rec.x).toFixed(1))
          el.setAttribute('cy', rec.y.toFixed(1))
          el.setAttribute('r', rec.r.toFixed(2))
          el.setAttribute('opacity', '1')
        } else {
          el.setAttribute('opacity', '0')
        }
      })

      /* constellation lines: the study's single path over the star
       * field — the projected figures stateAt computes, drawn in
       * full paper tones once night has fallen (the same starF
       * gate as the stars, never a fade), and emptied when the
       * toggle is off. */
      const lp = linesRef.current
      if (lp) {
        let ld = ''
        if (prefsRef.current.lines) {
          for (const chain of st.lines) {
            chain.forEach((p, i2) => {
              ld += (i2 ? 'L' : 'M') + PX(p[0]).toFixed(1) + ' ' + p[1].toFixed(1)
            })
          }
        }
        lp.setAttribute('d', ld)
        lp.setAttribute('opacity', night ? '1' : '0')
      }

      /* moon — lavender face clipped by the live terminator. Under
       * Wide sky she is placed by projectWide from her alt/az (the
       * study's own choice for the moon; wideX of her projected x
       * agrees to float precision). */
      const mg = moonGRef.current
      if (mg) {
        if (st.moon.up) {
          const mp = prefsRef.current.wide
            ? projectWide(st.moon.az, st.moon.alt)
            : st.moon
          mg.setAttribute('opacity', '1')
          mg.setAttribute(
            'transform',
            `translate(${mp.x.toFixed(1)} ${mp.y.toFixed(1)})`,
          )
          moonRotRef.current?.setAttribute(
            'transform',
            `rotate(${st.moon.angDeg.toFixed(1)})`,
          )
          const litKey = moonLitKey(st.moon.illum)
          if (litKey !== lastLitKey) {
            lastLitKey = litKey
            moonLitRef.current?.setAttribute('d', moonPathD(st.moon.illum, 20))
          }
          moonDarkRef.current?.setAttribute(
            'opacity',
            moonDarkOpacity(st.moon.illum).toFixed(3),
          )
        } else {
          mg.setAttribute('opacity', '0')
        }
      }

      /* clock discipline: the sun's clock shows while the sun is up
       * or in twilight; the moon's while she is up at night. The
       * Clock ticks toggle governs the whole layer above both. */
      if (ticksRef.current)
        ticksRef.current.style.display = prefsRef.current.ticks ? '' : 'none'
      if (sunClockRef.current)
        sunClockRef.current.style.display = st.sun.elev > -12 ? '' : 'none'
      if (moonClockRef.current)
        moonClockRef.current.style.display =
          st.moon.up && st.sun.elev < 0 ? '' : 'none'
      if (clock) {
        nowSeg(tickSunNowRef.current, sunStations, clock.sunHours, minutes)
        nowSeg(tickMoonNowRef.current, moonStations, clock.moonHours, minutes)
      }

      /* grades + ink wash: the plate alone is graded; the wash is
       * baked strong at the sunrise (right) side and mirrors past
       * the day's midpoint so the blaze follows the setting sun */
      const wEl = washRef.current
      if (wEl) {
        wEl.setAttribute('opacity', (washF(st.sun.elev) * 0.88).toFixed(3))
        const T = st.times
        wEl.setAttribute(
          'transform',
          T.sunrise !== null &&
            T.sunset !== null &&
            minutes > (T.sunrise + T.sunset) / 2
            ? 'translate(400 0) scale(-1 1)'
            : '',
        )
      }
      gradeNightRef.current?.setAttribute('opacity', st.grades.nightOp.toFixed(3))
      gradeTintRef.current?.setAttribute('opacity', st.grades.tintOp.toFixed(3))
    }

    /* The ensō rotations are pure functions of the (fractional)
     * minute — applied every frame so the creep stays smooth.
     * Two stillings: the Ensō turns toggle off rests both rings at
     * zero (the study's own off state), and reduced motion rests
     * them likewise — the creep is the scene's continuous motion,
     * so it is what a reduced-motion visitor is spared. */
    const paintRotations = (now: Date) => {
      if (!prefsRef.current.turns || reducedRef.current) {
        sunDiscRef.current?.setAttribute('transform', 'rotate(0)')
        moonRingRef.current?.setAttribute('transform', 'rotate(0)')
        return
      }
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

    /* The medallion glow pulse — the same law the retired CSS
     * keyframes carried (1.65 s period, ease-in-out, opacity
     * .10 ↔ 1), driven from this loop instead: iOS drops CSS
     * animations on large raster layers when the page is
     * pinch-zoomed and never restarts them, which killed the glow
     * permanently (founder report, 2026-11-17). */
    const paintGlowPulse = (now: Date) => {
      const el = glowWhiteRef.current
      if (!el) return
      if (reducedRef.current) {
        /* Stilled: the crossfade held at its midpoint blend. */
        el.style.opacity = '0.55'
        return
      }
      const p = (now.getTime() % 1650) / 1650
      const e = easeInOutCubic(p < 0.5 ? p * 2 : p * 2 - 1)
      el.style.opacity = (p < 0.5 ? 0.1 + 0.9 * e : 1 - 0.9 * e).toFixed(3)
    }

    const loop = () => {
      raf = requestAnimationFrame(loop)
      if (typeof document !== 'undefined' && document.hidden) {
        lastSec = -1
        return
      }
      const now = new Date()
      paintRotations(now)
      paintGlowPulse(now)
      if (now.getSeconds() !== lastSec) {
        lastSec = now.getSeconds()
        update(now)
      }
    }
    const t0 = new Date()
    update(t0)
    paintRotations(t0)
    paintGlowPulse(t0)
    /* Preference changes repaint through here (see the refs above):
     * one full paint with the new settings, clock rebuild included
     * when Wide flipped (the rebuild key carries the projection). */
    repaintRef.current = () => {
      const now = new Date()
      update(now)
      paintRotations(now)
      paintGlowPulse(now)
    }
    raf = requestAnimationFrame(loop)
    return () => {
      repaintRef.current = null
      cancelAnimationFrame(raf)
    }
  }, [])

  /* Preference + reduced-motion changes reach the loop through the
   * refs and repaint at once. */
  useEffect(() => {
    prefsRef.current = prefs
    repaintRef.current?.()
  }, [prefs])
  useEffect(() => {
    reducedRef.current = reducedMotion
    repaintRef.current?.()
  }, [reducedMotion])

  const youPhoto = userAvatarUrl && !youImgBroken ? userAvatarUrl : null

  return (
    <div className="lsky">
      <style>{`
.lsky{position:relative;width:100%;aspect-ratio:400/660;border-radius:6px;overflow:hidden;background:#e7d9b8}
.lsky svg.lsky-sky{position:absolute;inset:0;width:100%;height:100%;display:block}
.lsky-paint{position:absolute;inset:0;pointer-events:none;transform-origin:0 0}
.lsky-paint img{position:absolute;inset:0;width:100%;height:100%}
.lsky svg.lsky-hit{position:absolute;inset:0;width:100%;height:100%;display:block}
.lsky .lnode{cursor:pointer}
.lsky .lnode text{fill:#f5f0e8;text-anchor:middle;pointer-events:none}
      `}</style>
      <svg
        className="lsky-sky"
        viewBox="0 0 400 660"
        preserveAspectRatio="xMidYMid meet"
        aria-hidden="true"
      >
        <defs>
          <mask
            id="lsky-sky-mask"
            maskUnits="userSpaceOnUse"
            x="0"
            y="0"
            width="400"
            height="660"
          >
            <rect x="0" y="0" width="400" height="660" fill="#000" />
            <path d={SKY_PATH_D} fill="#fff" fillRule="evenodd" />
          </mask>
          <radialGradient id="lsky-sun-glow">
            <stop offset="0%" stopColor="#f4a58c" stopOpacity=".5" />
            <stop offset="55%" stopColor="#ee9a7d" stopOpacity=".16" />
            <stop offset="100%" stopColor="#ee9a7d" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="lsky-moon-glow">
            <stop offset="0%" stopColor="#dcbfff" stopOpacity=".3" />
            <stop offset="100%" stopColor="#dcbfff" stopOpacity="0" />
          </radialGradient>
          {/* Moon phase clip: the sampled lit-boundary path clips the
              static face asset, so the terminator crops the face
              itself. Vector path only — no image inside this clip. */}
          <clipPath id="lsky-moon-clip">
            <path ref={moonLitRef} />
          </clipPath>
          <clipPath id="lsky-frame-clip">
            <rect x="0" y="0" width="400" height="660" />
          </clipPath>
        </defs>
        <g clipPath="url(#lsky-frame-clip)">
          <image
            href={plateUrl}
            x={SKY_PLATE_RECT.x}
            y={SKY_PLATE_RECT.y}
            width={SKY_PLATE_RECT.w}
            height={SKY_PLATE_RECT.h}
          />
          {/* Grades paint the PLATE ONLY: the celestial group sits
              above them, so the multiply/tint stack never crushes
              the sun, moon and stars (settled layer order). */}
          <g mask="url(#lsky-sky-mask)">
            <image
              ref={washRef}
              href={washUrl}
              x={0}
              y={0}
              width={400}
              height={250}
              opacity={0}
            />
          </g>
          <rect
            ref={gradeNightRef}
            x={0}
            y={0}
            width={400}
            height={660}
            fill="#2b3c66"
            opacity={0}
            style={{ mixBlendMode: 'multiply' }}
          />
          <rect
            ref={gradeTintRef}
            x={0}
            y={0}
            width={400}
            height={660}
            fill="#26365e"
            opacity={0}
          />
          <g mask="url(#lsky-sky-mask)">
            <g ref={ticksRef} className="lsky-ticks">
              <g ref={sunClockRef}>
                <path
                  ref={sunTrackRef}
                  fill="none"
                  stroke="#a07c2c"
                  strokeWidth={0.8}
                  strokeLinecap="round"
                  strokeDasharray="0.5 2.5"
                  opacity={0.35}
                />
                <path
                  ref={tickSunRef}
                  fill="none"
                  stroke="#a07c2c"
                  strokeWidth={1.3}
                  strokeLinecap="round"
                  opacity={0.75}
                />
                <path
                  ref={tickSunNowRef}
                  fill="none"
                  stroke="#a07c2c"
                  strokeWidth={1.3}
                  strokeLinecap="round"
                />
                <text
                  ref={tickNoonRef}
                  textAnchor="middle"
                  fontFamily="Georgia, 'Times New Roman', serif"
                  fontSize={11}
                  fill="#a07c2c"
                >
                  XII
                </text>
              </g>
              <g ref={moonClockRef}>
                <path
                  ref={moonTrackRef}
                  fill="none"
                  stroke="#bf92f2"
                  strokeWidth={0.8}
                  strokeLinecap="round"
                  strokeDasharray="0.5 2.5"
                  opacity={0.35}
                />
                <path
                  ref={tickMoonRef}
                  fill="none"
                  stroke="#bf92f2"
                  strokeWidth={1.3}
                  strokeLinecap="round"
                  opacity={0.75}
                />
                <path
                  ref={tickMoonNowRef}
                  fill="none"
                  stroke="#bf92f2"
                  strokeWidth={1.3}
                  strokeLinecap="round"
                />
              </g>
            </g>
            {/* Constellation lines (Increment 3): the live path —
                update() fills it from stateAt's projected figures
                when the toggle is on, gated by nightfall like the
                stars; the study's stroke, verbatim. */}
            <path
              ref={linesRef}
              className="lsky-lines"
              fill="none"
              stroke="#e9b77a"
              strokeWidth={0.55}
              opacity={0}
            />
            <g>
              {STARS.map((s, i) => (
                <circle
                  key={i}
                  ref={(el) => {
                    starElsRef.current[i] = el
                  }}
                  fill={starFill(s[2])}
                  opacity={0}
                />
              ))}
            </g>
            <g ref={moonGRef} opacity={0}>
              <g transform="scale(1.5)">
                <circle r={42} fill="url(#lsky-moon-glow)" />
                <g ref={moonRotRef}>
                  <path ref={moonDarkRef} d={MOON_DARK_D} fill="#2e1b47" />
                  <image
                    href={moonFaceUrl}
                    x={-20}
                    y={-20}
                    width={40}
                    height={40}
                    opacity={0.05}
                  />
                  <g clipPath="url(#lsky-moon-clip)">
                    <image href={moonFaceUrl} x={-20} y={-20} width={40} height={40} />
                  </g>
                </g>
                <image
                  ref={moonRingRef}
                  href={ensoMoonUrl}
                  x={-31}
                  y={-31}
                  width={62}
                  height={62}
                />
              </g>
            </g>
            <g ref={sunGRef} opacity={0}>
              <circle r={147} fill="url(#lsky-sun-glow)" />
              <image
                ref={sunDiscRef}
                href={ensoSunUrl}
                x={-63}
                y={-63}
                width={126}
                height={126}
              />
            </g>
          </g>
        </g>
      </svg>
      <div className="lsky-paint" style={{ transform: PAINTSTACK_TRANSFORM }}>
        <img src={canopyBackUrl} alt="" />
        <img src={glowColourUrl} alt="" />
        <img ref={glowWhiteRef} src={glowWhiteUrl} alt="" />
        <img src={treePaintedUrl} alt="" />
        <img src={canopyForeUrl} alt="" />
      </div>
      <svg
        className="lsky-hit"
        viewBox="0 0 400 660"
        preserveAspectRatio="xMidYMid meet"
        role="group"
        aria-label="Living tree — tap a medallion"
      >
        <defs>
          <clipPath id="lsky-you-clip">
            <circle r={YOU_NODE.discR} />
          </clipPath>
        </defs>
        {HIT_NODES.map((n) => {
          const badge = n.archetypeId ? badges[n.archetypeId] : undefined
          const isYou = n.id === 'you'
          return (
            <g
              key={n.id}
              className="lnode"
              data-node-id={n.id}
              transform={`translate(${n.x},${n.y})`}
              onClick={() => onTap(n.id)}
              role="button"
              aria-label={n.name}
            >
              <circle r={n.hitR} fill="transparent" />
              {isYou && youPhoto ? (
                <image
                  href={youPhoto}
                  x={-n.discR}
                  y={-n.discR}
                  width={n.discR * 2}
                  height={n.discR * 2}
                  clipPath="url(#lsky-you-clip)"
                  preserveAspectRatio="xMidYMid slice"
                  onError={() => onYouImgError()}
                />
              ) : null}
              {badge?.attentionTitle && (
                <g
                  className="attn"
                  transform={`translate(${n.discR * 0.78}, ${-n.discR * 0.78})`}
                  role="img"
                  aria-label={badge.attentionTitle}
                >
                  <title>{badge.attentionTitle}</title>
                  <circle
                    className="attndot"
                    r={7.5}
                    fill={USER_WEAVE_COLOR}
                    stroke="#0b0a09"
                    strokeWidth={1.5}
                  />
                  <text
                    className="attnt"
                    y={3.8}
                    style={{ fontSize: '10.5px', fontWeight: 800, fill: '#0b0a09' }}
                  >
                    !
                  </text>
                </g>
              )}
              {badge?.inviteLabel && (
                <g
                  className="inv"
                  transform={`translate(${-n.discR * 0.78}, ${-n.discR * 0.78})`}
                  role="img"
                  aria-label={badge.inviteLabel}
                >
                  <title>{badge.inviteLabel}</title>
                  <circle
                    className="invdot"
                    r={7.5}
                    fill="#5aa897"
                    stroke="#0b0a09"
                    strokeWidth={1.5}
                  />
                  <text
                    className="invt"
                    y={3.8}
                    style={{ fontSize: '10.5px', fontWeight: 800, fill: '#0b0a09' }}
                  >
                    {(badge.inviteCount ?? 0) > 9 ? '9+' : String(badge.inviteCount ?? 0)}
                  </text>
                </g>
              )}
            </g>
          )
        })}
      </svg>
    </div>
  )
}
