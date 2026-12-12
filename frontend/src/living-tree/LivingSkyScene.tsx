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
 * Scene (400×660 units, layers bottom → top): the founder's v3
 * painting (sky band cut; see the painting paragraph below) →
 * ink-wash dawn/dusk + night/tint grades → celestial group
 * (mountain-masked: clock tracks, stars, moon, ensō sun) → seat
 * glow stack → transparent hit overlay carrying the 15 medallion tap
 * groups, the attention/invitation badges, and the user's photo over
 * the YOU disc.
 *
 * Increment 1 scope: weather fixed to Clear (the study's Clear row
 * of every dimmer table). The paper-moon variant is NOT ported
 * (founder reverted it 2026-11-16 01:11 PT: "purple was better").
 *
 * Increment 2 (2026-12-09): the weather is live. skyWeather.ts
 * fetches Open-Meteo for the D1 default location and maps the WMO
 * code onto the study's six states; this component paints the
 * study's weather layers in the study's own order (sky svg →
 * cloud shadows → clouds → painted stack → fog → precip canvas →
 * hit overlay): paper-toned cloud divs drifting on the study's
 * wind with their terrain shadows, the rain/snow/storm grades and
 * the snow band, the fog gradient, one shared precip canvas (rain
 * ≤ 200 drops, snow ≤ 130 flakes), storm lightning as opacity
 * pulses on two rects (≥ ~3.8 s apart, softened peaks), and the
 * study's per-state moon/wash dimmer tables. WebAudio thunder is
 * NOT ported (D5) — the lightning is visual only. Reduced motion
 * stills the weather motion too: no drift, no falling precip, no
 * bolts; the grades, dimmers and fog (state, not motion) remain.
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
 * The painting itself (2026-12-10, founder ruling — "Put in the
 * picture", refined the same evening): the layered rebuilds (v3
 * repaint, blending pass, Fable build) never reduplicated the
 * founder's v3 master painting to his eye, so the painting itself
 * is now the world layer. Per his refinement its painted sky —
 * wordmark, red ensō sun, cloud swirls — is removed ALONG THE
 * MOUNTAIN-RIDGE CONTOUR (amendment 2026-12-10: the founder
 * rejected the first build's straight cut, which took the ridge's
 * highest tips with the sky): the asset keeps the painting's full
 * 941×1670 frame with alpha above the ridge silhouette, every tip
 * preserved, so the built sky shows through and keeps the whole
 * region above the ridge. The painting (world-scroll.webp)
 * replaces the plate, the plate-frame tree/place layers and the
 * paint stack's tree layers in this scene only (the Garden keeps
 * plate.webp). It sits contained in the scene frame — full width,
 * bottom flush with the frame's bottom — so nothing below the
 * contour is cropped on any side. The
 * seat light pulses did not retire with the layers: the glow stack
 * (glow-colour + the rAF-pulsed glow-white) still renders in the
 * paint stack's frame, re-seated on the amended seat anchors. (An
 * ambient CSS leaf layer ran here from 2026-12-10 to 2026-12-11;
 * the founder removed it — see the scroll-completion paragraph
 * below.)
 * The seat anchors were re-measured onto the painting on the
 * founder's word (amendment 2026-12-10) as an equidistant arc of
 * the same character as the old arc — see skyGeometry.ts; YOU and
 * the place nodes did not move. See PROVENANCE.md in
 * the assets folder and the build report
 * (landing-scroll-implementation-report-2026-12-10).
 *
 * Live-expression fix (2026-12-11, founder's dawn screenshot): the
 * accepted composition did not express live in three ways. (1) The
 * dawn wash veiled the painting's mountains and canopy: the sky
 * mask was still the study plate's traced silhouette, whose
 * boundary reached y=242 — deep into the canopy — so the wash
 * (opacity up to 0.88 across the blaze window) painted over the
 * world. The mask is regenerated from the painting's own ridge
 * contour (see skyData.ts; boundary y ≈ 67–129) and the wash
 * raster is re-scoped to the painting's sky band (height 150, so
 * its horizon blaze pools at the ridge instead of ending at the
 * old plate's y=250 horizon). The night/tint grades are unchanged
 * — at dawn they are ≈0, and their night state is the accepted
 * one. (2) The seat medallions never rendered: the overlay drew
 * only hit circles for seat nodes, on the retired assumption that
 * the paint carried the emblems — the founder's painting carries
 * none. The overlay now renders each seat's mark like the place
 * logos: the seat's logo (resolveSeatLogo, passed in by the view)
 * once the seat is met, and its initials in a dark disc until
 * then — the computational tree's own logo-or-letters law. (3)
 * The "stray logo" on the bonsai plaque was this component's
 * falling-leaf ambience: the green leaf's lane (x=70) fell dead
 * through the plaque (centre x≈67.6) and read as a misplaced
 * Hands mark. Its lane moves to x=24, clear of the bonsai and
 * board plaques; no place logo has ever rendered at a painting
 * position — the bottom line is their only home.
 *
 * Scroll completion (2026-12-11, founder directives on his
 * annotated screenshot): five changes. (1) The ambient falling-
 * leaves layer is REMOVED entirely — rendering and code path;
 * in the live scene the leaves read as static floating leaves,
 * and he wants them gone, not paused (this also retires the
 * lane fix in the live-expression note above). (2) The
 * painting's seven plaques are LETTERED with the places' quality
 * words (PLAQUE_LABELS in skyGeometry.ts, measured on the
 * painting) and are tappable to the same destinations as the
 * bottom-line logos, which stand. (3) The two waterfalls carry
 * ARIA'S WATER — the ResonanceField engine itself, composited
 * by fallsWater.ts over the painted falls inside their measured
 * channel masks, flowing DOWNWARD under the Garden's recorded
 * flip law; reduced motion shows the field's still. (4) The
 * painting's matte is EXTENDED: the cream scroll-parchment
 * behind and between the branches and trunk is cut away (the
 * asset's alpha; the sky mask is regenerated from it — see
 * skyData.ts), so the built sky, and the sun as it crosses,
 * show through behind the tree; mountains, tree, buildings and
 * ground stay opaque. (5) The painting's TOP SCROLL ROLLER is
 * restored across the scene's top (scroll-top-roller.webp,
 * extracted from the source painting's top band, parchment
 * keyed out), so the scene reads as one scroll between its two
 * rollers; the wordmark and painted ensō do not come back, and
 * the bar clears the XII station and the canopy top.
 *
 * Scroll2 fix (2026-12-11, founder's on-device report on the
 * build above): four defects. (1) THE SUN PAINTED OVER THE
 * TREE: the celestial group rode above the painting inside the
 * sky mask, and the extended matte's pockets admitted the disc
 * in front of the foliage. The celestial group now rides BELOW
 * the painting, unmasked — the painting's own alpha occludes
 * the sun, moon and stars, which show through the openings
 * only. The grades paint twice (backdrop under the celestial
 * group; world pass over the painting inside the inverse world
 * mask) so neither the sky in the openings nor the world loses
 * its grade, and the wash stays with the sky below the painting
 * (see the layer-order note at the sky group). (2) ARIA'S WATER
 * MISSED THE FALLS: the channel masks sat on the rock beside
 * the left cascade and covered half the right fan; both are
 * re-traced on the white water (fallsWater.ts). (3) THE WORDS
 * SAT POORLY IN THEIR PLAQUES: they were fitted to outer border
 * boxes that were themselves mis-measured; each word is now
 * centred in its plaque's measured INNER cartouche (flood-fill
 * on the placed asset — PLAQUE_LABELS in skyGeometry.ts).
 * (4) PLAQUE TAPS: each plaque now carries the same data-node-id
 * as its bottom-line group and an explicit full-bounds hit rect
 * (pointer-events: all) whose own click handler stops
 * propagation — the tap is claimed by the plaque itself, with
 * exactly the bottom line's dispatch.
 *
 * Scroll3 fix (2026-12-11, founder's on-device reports on the
 * build above — "Getting closer!"): three items. (1) LEAVES,
 * INVERTED: the scroll-completion build had removed the
 * animated falling leaves while the painting's own static
 * mid-air leaves remained; the founder wants the opposite. The
 * falling-leaves layer is RESTORED exactly as it stood before
 * that build (LEAF_SPEC/LEAF_PATH_D, the #662 lane correction
 * included), and the painted static leaves are cut OUT of
 * world-scroll.webp itself — five isolated leaf+halo motifs
 * hanging in the sky pockets around the trunk and by the
 * bridge, severed at their bridges to the parchment wisps
 * (inventory in PROVENANCE.md; one further purple leaf sits on
 * opaque parchment right of the trunk and is NOT cut — cutting
 * it would open a leaf-shaped hole in the parchment field; it
 * is recorded in the scroll3 report as protected). The sky
 * path is regenerated from the new alpha (skyData.ts).
 * (2) THE WELL CARRIES ARIA'S WATER: the ResonanceField now
 * also runs in the Well — unflipped on the basin's pool
 * surface, flipped down the spout's falling stream — through
 * fallsWater.ts's per-channel composite (WELL_POOL_CHANNEL /
 * WELL_SPOUT_CHANNEL). (3) THE ZOOM CRASH: pinch-zooming the
 * scene killed the device's WebKit renderer repeatedly. The
 * scene has no zoom of its own — the zoom is the browser's
 * visual-viewport zoom, under which every layer rescales and
 * repaints, so the scene's standing layer cost is the lever.
 * The scroll2 world grade pass (five full-frame blend rects
 * inside a 30-loop vector mask, repainted over the whole
 * frame) now runs as HTML divs above the sky svg, scoped by a
 * pre-rendered RASTER mask derived from the painting's alpha
 * (world-grade-mask.webp, a CSS mask-image — not a raster
 * inside an SVG mask, so the founder's mask law stands: the
 * only SVG mask left is the wash's, holding vector paths and
 * one bounded 400×150 image). The water composite runs per
 * channel on small canvases instead of three full-frame
 * surfaces; the precip canvas hides outside precipitation
 * (it was cleared full-frame every frame in every state); the
 * fog's backdrop-filter and the clouds'/shadows' filters and
 * layer promotion now exist only while their weather is
 * actually showing. What a visitor sees at rest is unchanged:
 * same grades at the same strengths over the same painting,
 * same wash, same falls. The crash itself is a device WebKit
 * behaviour this environment cannot reproduce — the fix is a
 * cost reduction aimed at its established causes, and its
 * confirmation is the founder's zoom on device.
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
import { useSkyWeather, type SkyWeatherState } from './skyWeather'
import { SKY_PATH_D, STARS } from './skyData'
import { HIT_NODES, PAINTSTACK_TRANSFORM, PLAQUE_LABELS, STRUCTURE_REGIONS } from './skyGeometry'
import {
  createSceneWater,
  FALL_CHANNELS,
  WELL_POOL_CHANNEL,
  WELL_SPOUT_CHANNEL,
  type FallChannel,
  type FallsWater,
  type SceneWaterEntry,
} from './fallsWater'
import { resolveStrandLogo, type StrandKey } from './strands'
import { USER_WEAVE_COLOR } from '../council/colors'
import worldScrollUrl from '../assets/living-sky/world-scroll.webp'
import scrollTopRollerUrl from '../assets/living-sky/scroll-top-roller.webp'
import fallsMaskLeftUrl from '../assets/living-sky/falls-channel-left.webp'
import fallsMaskRightUrl from '../assets/living-sky/falls-channel-right.webp'
import wellPoolMaskUrl from '../assets/living-sky/well-pool-mask.webp'
import wellSpoutMaskUrl from '../assets/living-sky/well-spout-mask.webp'
import worldGradeMaskUrl from '../assets/living-sky/world-grade-mask.webp'
import washUrl from '../assets/living-sky/wash-dawn.webp'
import glowColourUrl from '../assets/living-sky/glow-colour.webp'
import glowWhiteUrl from '../assets/living-sky/glow-white.webp'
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

/** Which class of painted target a tap landed on (founder ruling,
 *  2026-12-11): on this screen the LOGOS — seat emblems and the
 *  bottom-line place logos — open conversations only; the painted
 *  STRUCTURES and their lettered PLAQUES open the places'
 *  interfaces. The scene reports the class; the view routes it. */
export type SkyTapTarget = 'logo' | 'plaque' | 'structure'

export interface LivingSkySceneProps {
  /** Badges keyed by archetype id (seats only). */
  badges: Record<string, SkyBadge>
  /** Seat logos keyed by archetype id, resolved by the view with
   *  the same reveal gate the computational tree used
   *  (resolveSeatLogo): a met seat's logo URL, null/absent for an
   *  unmet seat — the overlay then keeps the seat's initials.
   *  Optional: absent = every seat keeps its initials (tests that
   *  mount the scene directly are untouched). */
  seatLogos?: Record<string, string | null>
  /** The signed-in user's profile photo for the YOU disc overlay. */
  userAvatarUrl?: string | null
  /** The photo failed to load — the painted YOU disc shows instead. */
  youImgBroken: boolean
  onYouImgError: () => void
  /** The view's tap handler, receiving the production datum id
   *  and the class of target tapped (see SkyTapTarget). */
  onTap: (id: string, target: SkyTapTarget) => void
  /** The study toggles (Increment 3). Optional: absent = the study
   *  defaults, so existing mounts and tests are untouched. */
  prefs?: SkyPrefs
  /** Live weather (Increment 2). Optional: absent = the scene reads
   *  its own skyWeather hook (Open-Meteo, fail-soft to Clear);
   *  present = the given state is painted as-is (tests). */
  weather?: SkyWeatherState
}

/* The study's per-state dimmer tables (gen-page.py:936, :972):
 * how much of the moon / the dawn-dusk wash survives each weather
 * state. Clear is the Increment 1 constant row. */
const MOON_DIM: Record<SkyWeatherState, number> = {
  Clear: 1,
  Cloud: 0.55,
  Fog: 0.3,
  Rain: 0.25,
  Storm: 0.18,
  Snow: 0.35,
}
const WASH_DIM: Record<SkyWeatherState, number> = {
  Clear: 1,
  Cloud: 0.65,
  Fog: 0.4,
  Rain: 0.45,
  Storm: 0.35,
  Snow: 0.6,
}

/* The study's cloud field (gen-page.py:760): six pre-rendered soft
 * shapes — left/top/width/height in %, a drift speed and a phase —
 * shared by the clouds and their terrain shadows (the shadow of a
 * cloud is the same spec, offset and enlarged, in the markup). */
const CLOUD_SPEC = [
  { l: -12, t: 4, w: 62, h: 9, sp: 0.011, ph: 0.0 },
  { l: 30, t: 9, w: 55, h: 8, sp: 0.008, ph: 2.1 },
  { l: 58, t: 2, w: 66, h: 10, sp: 0.013, ph: 4.2 },
  { l: 8, t: 15, w: 48, h: 7, sp: 0.009, ph: 1.2 },
  { l: 66, t: 16, w: 52, h: 7, sp: 0.007, ph: 5.3 },
  { l: 40, t: 20, w: 44, h: 6, sp: 0.01, ph: 3.4 },
] as const

/* Falling leaves (founder direction, 2026-12-10): the v3 painting's
 * sprites carried painted mid-air leaves; those were painted OUT of
 * the shipped layers and the fall itself became this ambient layer —
 * seven leaves, one per canopy cluster, in the clusters' own colours
 * (sampled from the tree sprite's lit foliage), drifting down from
 * the canopy to the ground on slow CSS loops. Sparse by design: one
 * leaf per cluster, staggered so only a few are ever mid-fall. Pure
 * CSS transforms (no rAF work); the browser stills CSS animation in
 * a hidden tab on its own. Reduced motion removes the layer
 * entirely — no leaves hang frozen mid-air. The green leaf's lane
 * is x=24 (moved 2026-12-11): its original lane (x=70) fell dead
 * through the bonsai plaque (centre x≈67.6, y≈335–359) and read in
 * the founder's dawn screenshot as a stray Hands logo on the
 * plaque; x=24 clears that plaque and the board's (x≈40–104).
 *
 * REMOVED 2026-12-11 (founder directive, scroll-completion
 * build) and RESTORED the same day (scroll3 fix): the removal
 * took the animated leaves while the painting's static ones
 * stayed — the opposite of the founder's intent. The layer
 * returns exactly as it stood, and the painted leaves are cut
 * from the asset instead (see the header's scroll3 note).
 */
const LEAF_SPEC = [
  { x: 24, color: '#74913a', fall: 16, sway: 2.6, delay: -3, s: 1.0 },
  { x: 120, color: '#ad1f26', fall: 19, sway: 3.1, delay: -11, s: 1.15 },
  { x: 165, color: '#f09a48', fall: 14.5, sway: 2.4, delay: -6.5, s: 0.9 },
  { x: 215, color: '#cf5cd0', fall: 17.5, sway: 2.9, delay: -14, s: 1.05 },
  { x: 265, color: '#5b9cf5', fall: 15.5, sway: 2.7, delay: -8.5, s: 0.95 },
  { x: 315, color: '#a3a8e0', fall: 18.5, sway: 3.3, delay: -1.5, s: 1.1 },
  { x: 345, color: '#9a5fb8', fall: 13.5, sway: 2.2, delay: -10, s: 0.85 },
] as const

/* One leaf silhouette, centred on its origin (the sway rotation
 * turns about the leaf's own centre). */
const LEAF_PATH_D =
  'M0,-8 C4.6,-4.6 6.2,0.8 0,8.6 C-6.2,0.8 -4.6,-4.6 0,-8 Z'
/* The study's shared wind (gen-page.py:768): clouds and shadows
 * ride the same drift function of the frame timestamp. */
function driftX(cd: { sp: number; ph: number }, ts: number): number {
  return (
    Math.sin(ts * 0.0001 * cd.sp * 60 + cd.ph) * 26 +
    Math.sin(ts * 0.000013 + cd.ph) * 14
  )
}

/* The study's lightning envelope (gen-page.py:840): a fast strike
 * decaying over ~70 ms with a softer second peak at +130 ms —
 * the softened-peak, light-sensitivity discipline of the study. */
function boltEnv(dt: number): number {
  if (dt < 0) return 0
  let e = Math.exp(-dt / 70)
  if (dt > 130) e += 0.55 * Math.exp(-(dt - 130) / 110)
  return Math.min(1, e)
}

interface Drop {
  x: number
  y: number
  v: number
  l: number
}
interface Flake {
  x: number
  y: number
  v: number
  ph: number
  r: number
}

const YOU_NODE = HIT_NODES.find((n) => n.id === 'you')!

/* The place nodes (founder ruling 2026-12-10): their strand logos
 * render in the hit overlay at the bottom line — the only visible
 * per-node rendering on this surface besides the YOU photo. The
 * strand key is the node's id minus its `agent-` prefix, the same
 * key the sheets resolve logos through. All seven place nodes
 * share one disc radius, so one clip circle serves them all. */
const PLACE_DISC_R = HIT_NODES.find((n) => n.id.startsWith('agent-'))!.discR
/* All seven seat nodes share one disc radius too (the arc's
 * discs), so one clip circle serves the seat logos as well. */
const SEAT_DISC_R = HIT_NODES.find((n) => n.archetypeId)!.discR
const strandKeyOf = (id: string): StrandKey | undefined =>
  id.startsWith('agent-') ? (id.slice('agent-'.length) as StrandKey) : undefined

/* The YOU photo's golden ring (founder directive, 2026-12-11):
 * every seat emblem carries a coloured band inside a thin dark
 * finished edge; the visitor's photo sat bare. The ring mirrors
 * the emblems' treatment, measured on the seat logo art: the
 * band spans ≈0.07 of the disc radius at the disc's rim (the
 * guardian/maverick/mentor art: band ≈0.905R–0.975R), and the
 * finished edge is the same dark circle the seat and place
 * logos get in the overlay below (r = discR, strokeWidth 1.2,
 * rgba(11,10,9,0.55)). YOU's disc is 28.8, so the band is 2.0
 * wide centred on r = discR − 1.0. The gold is a clear ring
 * gold in the painting's own gold family (the clock's #a07c2c,
 * the guardian band's #b58466). */
const YOU_RING_GOLD = '#c9a227'
const YOU_RING_BAND_W = 2.0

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

/* The world grade pass's mask (scroll3): the painting's alpha
 * as a pre-rendered raster in frame coordinates, carried as a
 * CSS mask-image on each grade div — gray AND alpha both encode
 * the painting's alpha, so the mask reads the same in the
 * alpha and luminance mask modes. A CSS mask is not a raster
 * inside an SVG mask; the founder's on-device law stands. */
const WORLD_GRADE_MASK_STYLE = {
  maskImage: `url(${worldGradeMaskUrl})`,
  WebkitMaskImage: `url(${worldGradeMaskUrl})`,
  maskSize: '100% 100%',
  WebkitMaskSize: '100% 100%',
} as const

/* One water channel's canvas placement: its channel rect as
 * percentages of the 400×660 frame. */
const waterCanvasStyle = (ch: FallChannel) => ({
  left: `${((ch.x / 400) * 100).toFixed(3)}%`,
  top: `${((ch.y / 660) * 100).toFixed(3)}%`,
  width: `${((ch.w / 400) * 100).toFixed(3)}%`,
  height: `${((ch.h / 660) * 100).toFixed(3)}%`,
})

export function LivingSkyScene({
  badges,
  seatLogos,
  userAvatarUrl,
  youImgBroken,
  onYouImgError,
  onTap,
  prefs = SKY_PREFS_DEFAULTS,
  weather: weatherProp,
}: LivingSkySceneProps) {
  const reducedMotion = usePrefersReducedMotion()
  /* The weather input: the live hook unless a state is handed in
   * (tests). The hook fails soft to Clear, so an absent prop can
   * never break the sky. */
  const hookWeather = useSkyWeather()
  const weather = weatherProp ?? hookWeather
  const washRef = useRef<SVGImageElement | null>(null)
  /* The grades paint TWICE (2026-12-11, scroll2 fix): once as the
   * backdrop under the celestial group — the sky seen through the
   * painting's transparency must carry the time-of-day grade, or
   * the openings would glow cream at midnight — and once over the
   * painting itself, scoped to the painting's opaque region, so
   * the world darkens exactly as before while the multiply stack
   * never sits on the sun, moon or stars (they ride ABOVE the
   * backdrop grades and BELOW the painting, whose own alpha
   * occludes them). SCROLL3 (the zoom-crash fix): the backdrop
   * copy is still SVG rects inside the sky svg, but the world
   * pass is now HTML divs above the svg, scoped by the raster
   * world-grade-mask (a CSS mask-image derived from the
   * painting's alpha) instead of five full-frame rects inside
   * the 30-loop vector world mask — the vector mask's repaint
   * over the whole frame was the scene's largest standing cost
   * under pinch zoom. Both copies register here — rects and
   * divs in the same lists; the frame loop sets every
   * registered element (attribute on rects, style on divs). */
  type GradeEl = SVGRectElement | HTMLDivElement
  const gradeNightEls = useRef<GradeEl[]>([])
  const gradeTintEls = useRef<GradeEl[]>([])
  const gradeReg =
    (list: { current: GradeEl[] }) =>
    (el: GradeEl | null) => {
      if (el && !list.current.includes(el)) list.current.push(el)
    }
  const setGradeOpacity = (
    list: { current: GradeEl[] },
    v: string,
  ) => {
    for (const el of list.current) {
      if (el instanceof SVGElement) el.setAttribute('opacity', v)
      else el.style.opacity = v
    }
  }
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
  /* Weather layers (Increment 2): the rain/snow grades and the
   * lightning rects in the sky svg, the cloud + shadow divs, the
   * fog div and the shared precip canvas. */
  const gradeRainEls = useRef<GradeEl[]>([])
  const gradeSnowEls = useRef<GradeEl[]>([])
  const gradeSnowBandEls = useRef<GradeEl[]>([])
  const boltSkyRef = useRef<SVGRectElement | null>(null)
  const boltAllRef = useRef<SVGRectElement | null>(null)
  const cloudElsRef = useRef<Array<HTMLDivElement | null>>([])
  const shadowElsRef = useRef<Array<HTMLDivElement | null>>([])
  const fogRef = useRef<HTMLDivElement | null>(null)
  const precipRef = useRef<HTMLCanvasElement | null>(null)
  /* The water canvases (2026-12-11): Aria's water over the
   * painted falls and in the Well — one small canvas per
   * channel since the scroll3 fix, composited by fallsWater.ts
   * from ONE shared field. */
  const fallsLeftRef = useRef<HTMLCanvasElement | null>(null)
  const fallsRightRef = useRef<HTMLCanvasElement | null>(null)
  const wellSpoutRef = useRef<HTMLCanvasElement | null>(null)
  const wellPoolRef = useRef<HTMLCanvasElement | null>(null)
  /* The animation loop below is built once (empty deps); the
   * Increment 3 preferences reach it through these refs, and a
   * change repaints immediately through repaintRef rather than
   * waiting for the next 1 Hz tick — the study's toggles likewise
   * re-ran update() on change. */
  const prefsRef = useRef(prefs)
  const reducedRef = useRef(reducedMotion)
  const weatherRef = useRef(weather)
  const repaintRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    let clockKey = ''
    let clock: ReturnType<typeof tickMarks> | null = null
    let sunStations: Station[] = []
    let moonStations: Station[] = []
    let lastLitKey = -1
    let lastSec = -1
    let raf = 0

    /* Precipitation (Increment 2): ONE canvas, capped pools —
     * rain 200 drops, snow 130 flakes (the study's budget,
     * gen-page.py:782). The context is guarded exactly as the
     * study guards it: where a canvas cannot draw (jsdom), every
     * precip path below is a no-op and the rest of the sky is
     * unaffected. */
    let precipCtx: CanvasRenderingContext2D | null = null
    let sizePrecip: (() => void) | null = null
    const drops: Drop[] = []
    const flakes: Flake[] = []
    const cv = precipRef.current
    if (cv) {
      try {
        precipCtx = cv.getContext('2d')
      } catch {
        precipCtx = null
      }
      if (precipCtx) {
        sizePrecip = () => {
          const r = cv.getBoundingClientRect()
          cv.width = Math.max(2, Math.round(r.width))
          cv.height = Math.max(2, Math.round(r.height))
        }
        sizePrecip()
        if (typeof window !== 'undefined')
          window.addEventListener('resize', sizePrecip)
        for (let i = 0; i < 200; i++)
          drops.push({
            x: Math.random(),
            y: Math.random(),
            v: 0.55 + Math.random() * 0.5,
            l: 9 + Math.random() * 8,
          })
        for (let j = 0; j < 130; j++)
          flakes.push({
            x: Math.random(),
            y: Math.random(),
            v: 0.16 + Math.random() * 0.22,
            ph: Math.random() * 6.283,
            r: 0.8 + Math.random() * 1.5,
          })
      }
    }
    /* Lightning state: a bolt's start timestamp and the earliest
     * the next may strike (≥ ~3.8 s later, the study's cadence). */
    let boltT0 = 0
    let nextBoltAt = 0
    let lastTs: number | null = null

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

    /* The weather's 1 Hz paint (Increment 2): everything about the
     * state that is not motion — the cloud/shadow/fog opacities,
     * the rain/snow grades, the snow band. The dimmers ride along
     * in update() itself (moon + wash). Verbatim from the study's
     * update() (gen-page.py:978-1001): clouds show in Cloud (0.88)
     * and Storm (0.6, darkened), their shadows only while the sun
     * can cast them (nightF fades them out), fog at 0.95. Leaving
     * Storm resets the bolt, as the study does. */
    const paintWeather = (st: ReturnType<typeof stateAt>) => {
      const w = weatherRef.current
      const nightDim = 1 - 0.5 * st.grades.nightF
      /* SCROLL3 (the zoom-crash fix): the clouds', shadows' and
       * fog's filters, backdrop-filter and layer promotion exist
       * only while their weather is actually showing. Before,
       * every cloud carried a live blur filter and a will-change
       * layer in every state (invisible but composited), the
       * shadows carried a permanent 14px blur, and the fog's
       * full-frame backdrop-filter was always in the tree — all
       * of it repainted on every pinch-zoom frame. */
      const cloudsShown = w === 'Cloud' || w === 'Storm'
      cloudElsRef.current.forEach((el) => {
        if (!el) return
        el.style.opacity = w === 'Cloud' ? '0.88' : w === 'Storm' ? '0.6' : '0'
        el.style.filter = cloudsShown
          ? 'blur(9px) brightness(' +
            (nightDim * (w === 'Storm' ? 0.8 : 1)).toFixed(2) +
            ')'
          : 'none'
        el.style.willChange = cloudsShown ? 'transform' : 'auto'
      })
      const shadowMaster =
        w === 'Cloud'
          ? 0.95 * (1 - st.grades.nightF)
          : w === 'Storm'
            ? 0.38 * (1 - st.grades.nightF)
            : 0
      shadowElsRef.current.forEach((el) => {
        if (!el) return
        el.style.opacity = shadowMaster.toFixed(3)
        el.style.filter = shadowMaster > 0 ? 'blur(14px)' : 'none'
        el.style.willChange = shadowMaster > 0 ? 'transform' : 'auto'
      })
      if (fogRef.current) {
        fogRef.current.style.opacity = w === 'Fog' ? '0.95' : '0'
        const bd = w === 'Fog' ? 'blur(1.6px)' : 'none'
        fogRef.current.style.backdropFilter = bd
        fogRef.current.style.setProperty('-webkit-backdrop-filter', bd)
      }
      /* The precip canvas likewise leaves the compositor
       * outside precipitation — before, the frame loop cleared
       * it full-frame every frame in every state. Becoming
       * visible re-sizes it first (a hidden canvas measures
       * 0×0). */
      const pc = precipRef.current
      if (pc) {
        const wantShown = w === 'Rain' || w === 'Storm' || w === 'Snow'
        const shown = pc.style.display !== 'none'
        if (wantShown && !shown) {
          pc.style.display = ''
          sizePrecip?.()
        } else if (!wantShown && shown) {
          pc.style.display = 'none'
        }
      }
      setGradeOpacity(
        gradeRainEls,
        w === 'Rain' ? '0.16' : w === 'Storm' ? '0.34' : '0',
      )
      setGradeOpacity(gradeSnowEls, w === 'Snow' ? '0.18' : '0')
      setGradeOpacity(gradeSnowBandEls, w === 'Snow' ? '0.5' : '0')
      if (w !== 'Storm') {
        boltT0 = 0
        boltSkyRef.current?.setAttribute('opacity', '0')
        boltAllRef.current?.setAttribute('opacity', '0')
      }
    }

    /* One astronomy step (1 Hz): positions, phases, grades, clocks,
     * and the weather state's still paint. The moon and the wash
     * dim by the study's per-state tables (MOON_DIM / WASH_DIM). */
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
          mg.setAttribute(
            'opacity',
            MOON_DIM[weatherRef.current].toFixed(2),
          )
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

      /* grades + ink wash: the world alone is graded; the wash is
       * baked strong at the sunrise (right) side and mirrors past
       * the day's midpoint so the blaze follows the setting sun */
      const wEl = washRef.current
      if (wEl) {
        wEl.setAttribute(
          'opacity',
          (washF(st.sun.elev) * 0.88 * WASH_DIM[weatherRef.current]).toFixed(3),
        )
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
      setGradeOpacity(gradeNightEls, st.grades.nightOp.toFixed(3))
      setGradeOpacity(gradeTintEls, st.grades.tintOp.toFixed(3))

      paintWeather(st)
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

    /* The weather's per-frame paint (Increment 2): the motion —
     * cloud/shadow drift on the shared wind, storm lightning, and
     * the precip canvas — verbatim from the study's loop
     * (gen-page.py:1014-1070). Reduced motion stills all of it:
     * the drift freezes, the canvas clears, no bolt strikes; the
     * state's still paint (grades, dimmers, fog) is update()'s
     * and is unaffected. Weather elements sit in % / full-frame
     * layers, so the Wide projection has nothing to remap here —
     * the projected things (sun, moon, stars, tracks) already pass
     * through the single mapping point in update(). */
    const paintWeatherMotion = (ts: number) => {
      const w = weatherRef.current
      const reduced = reducedRef.current
      if (!reduced && (w === 'Cloud' || w === 'Storm')) {
        cloudElsRef.current.forEach((el, i) => {
          if (el)
            el.style.transform =
              'translateX(' + driftX(CLOUD_SPEC[i], ts).toFixed(1) + 'px)'
        })
        shadowElsRef.current.forEach((el, i) => {
          if (el)
            el.style.transform =
              'translateX(' + driftX(CLOUD_SPEC[i], ts).toFixed(1) + 'px)'
        })
      }
      if (!reduced && w === 'Storm') {
        if (!boltT0 && ts >= nextBoltAt) {
          boltT0 = ts
          nextBoltAt = ts + 3800 + Math.random() * 7200
        }
        if (boltT0) {
          const env = boltEnv(ts - boltT0)
          boltSkyRef.current?.setAttribute('opacity', (env * 0.3).toFixed(3))
          boltAllRef.current?.setAttribute('opacity', (env * 0.09).toFixed(3))
          if (ts - boltT0 > 700) {
            boltT0 = 0
            boltSkyRef.current?.setAttribute('opacity', '0')
            boltAllRef.current?.setAttribute('opacity', '0')
          }
        }
      }
      const canvas = precipRef.current
      if (!precipCtx || !canvas) return
      /* Hidden outside precipitation (paintWeather gates the
       * display): no full-frame clear on a canvas nobody sees. */
      if (canvas.style.display === 'none') return
      const dt = lastTs === null ? 0 : Math.min(100, ts - lastTs)
      if (!reduced && (w === 'Rain' || w === 'Storm')) {
        const W = canvas.width
        const H = canvas.height
        precipCtx.clearRect(0, 0, W, H)
        precipCtx.strokeStyle = 'rgba(96,72,48,0.45)'
        precipCtx.lineWidth = 1
        precipCtx.beginPath()
        for (const dr of drops) {
          dr.y += (dr.v * dt) / 420
          dr.x -= dt / 9000
          if (dr.y > 1) {
            dr.y = -0.03
            dr.x = Math.random() * 1.05
          }
          const x = dr.x * W
          const y = dr.y * H
          const len = dr.l * (H / 660)
          precipCtx.moveTo(x, y)
          precipCtx.lineTo(x - len * 0.18, y + len)
        }
        precipCtx.stroke()
      } else if (!reduced && w === 'Snow') {
        const W = canvas.width
        const H = canvas.height
        precipCtx.clearRect(0, 0, W, H)
        precipCtx.fillStyle = 'rgba(243,203,148,0.88)'
        for (const f of flakes) {
          f.y += (f.v * dt) / 2400
          if (f.y > 1.02) {
            f.y = -0.02
            f.x = Math.random()
          }
          const x = (f.x + Math.sin(ts * 0.0006 + f.ph) * 0.006) * W
          const y = f.y * H
          precipCtx.beginPath()
          precipCtx.arc(x, y, Math.max(0.5, f.r * (H / 660)), 0, 6.2832)
          precipCtx.fill()
        }
      } else {
        precipCtx.clearRect(0, 0, canvas.width, canvas.height)
      }
    }

    const loop = (ts: number) => {
      raf = requestAnimationFrame(loop)
      if (typeof document !== 'undefined' && document.hidden) {
        lastSec = -1
        lastTs = null
        return
      }
      const now = new Date()
      paintRotations(now)
      paintGlowPulse(now)
      paintWeatherMotion(ts)
      lastTs = ts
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
      if (sizePrecip && typeof window !== 'undefined')
        window.removeEventListener('resize', sizePrecip)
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
  /* Weather changes likewise repaint at once (the 1 Hz paint
   * carries the new state's grades/dimmers/opacities; the frame
   * loop picks up its motion from the same ref). */
  useEffect(() => {
    weatherRef.current = weather
    repaintRef.current?.()
  }, [weather])

  /* The scene's water (2026-12-11; per-channel since the
   * scroll3 fix): Aria's water over the painted falls and in
   * the Well, from ONE shared ResonanceField (fallsWater.ts).
   * The channel masks load as images; when all have settled,
   * the water starts on its four small canvases (fail-soft —
   * where a 2d canvas is unavailable, createSceneWater reports
   * unavailable and the painted water simply stands). Reduced
   * motion is read inside fallsWater (the field's still). */
  useEffect(() => {
    const specs: Array<{
      canvas: HTMLCanvasElement | null
      url: string
      channel: FallChannel
      flip: boolean
    }> = [
      { canvas: fallsLeftRef.current, url: fallsMaskLeftUrl, channel: FALL_CHANNELS[0], flip: true },
      { canvas: fallsRightRef.current, url: fallsMaskRightUrl, channel: FALL_CHANNELS[1], flip: true },
      { canvas: wellSpoutRef.current, url: wellSpoutMaskUrl, channel: WELL_SPOUT_CHANNEL, flip: true },
      { canvas: wellPoolRef.current, url: wellPoolMaskUrl, channel: WELL_POOL_CHANNEL, flip: false },
    ]
    if (specs.some((s) => !s.canvas)) return
    let water: FallsWater | null = null
    let cancelled = false
    const masks: Array<HTMLImageElement | null> = specs.map(() => null)
    let settled = 0
    const maybeStart = () => {
      if (cancelled || settled < specs.length) return
      const entries: SceneWaterEntry[] = specs.map((s, i) => ({
        canvas: s.canvas!,
        mask: masks[i],
        channel: s.channel,
        flip: s.flip,
      }))
      water = createSceneWater(entries)
      water.start()
    }
    specs.forEach((s, i) => {
      const img = new Image()
      img.onload = () => {
        masks[i] = img
        settled += 1
        maybeStart()
      }
      img.onerror = () => {
        settled += 1
        maybeStart()
      }
      img.src = s.url
    })
    return () => {
      cancelled = true
      water?.stop()
    }
  }, [])

  const youPhoto = userAvatarUrl && !youImgBroken ? userAvatarUrl : null

  return (
    <div className="lsky">
      <style>{`
.lsky{position:relative;width:100%;aspect-ratio:400/660;border-radius:6px;overflow:hidden;background:#e7d9b8;isolation:isolate}
.lsky svg.lsky-sky{position:absolute;inset:0;width:100%;height:100%;display:block}
.lsky-paint{position:absolute;inset:0;pointer-events:none;transform-origin:0 0}
.lsky-paint img{position:absolute;inset:0;width:100%;height:100%}
.lsky svg.lsky-hit{position:absolute;inset:0;width:100%;height:100%;display:block}
.lsky-clouds,.lsky-shadows{position:absolute;inset:0;pointer-events:none}
.lsky-cloud{position:absolute;border-radius:50%;pointer-events:none;opacity:0;background:radial-gradient(ellipse at 50% 32%, rgba(243,203,148,.95) 0%, rgba(233,183,122,.62) 45%, rgba(233,183,122,0) 72%),radial-gradient(ellipse at 50% 82%, rgba(178,138,92,.45) 0%, rgba(178,138,92,0) 62%);transition:opacity 1.2s ease}
.lsky-shadow{position:absolute;border-radius:50%;pointer-events:none;opacity:0;background:radial-gradient(ellipse at center, rgba(43,29,18,.42) 0%, rgba(43,29,18,.20) 52%, rgba(43,29,18,0) 74%);transition:opacity 1.1s ease}
.lsky-fog{position:absolute;inset:0;pointer-events:none;opacity:0;transition:opacity 1.4s ease;background:linear-gradient(to bottom, rgba(233,183,122,0) 28%, rgba(233,183,122,.46) 50%, rgba(218,164,102,.70) 66%, rgba(199,150,95,.32) 84%, rgba(199,150,95,0) 98%)}
.lsky-precip{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.lsky-grades{position:absolute;inset:0;pointer-events:none}
.lsky-grade{position:absolute;inset:0}
.lsky-water{position:absolute;pointer-events:none}
.lsky svg.lsky-leaves{position:absolute;inset:0;width:100%;height:100%;display:block;pointer-events:none}
.lsky-leaf-fall{animation-name:lskyLeafFall;animation-timing-function:linear;animation-iteration-count:infinite;will-change:transform}
.lsky-leaf-sway{animation-name:lskyLeafSway;animation-timing-function:ease-in-out;animation-iteration-count:infinite;animation-direction:alternate;will-change:transform}
@keyframes lskyLeafFall{0%{transform:translateY(64px);opacity:0}7%{opacity:.92}88%{opacity:.92}100%{transform:translateY(632px);opacity:0}}
@keyframes lskyLeafSway{from{transform:translateX(-9px) rotate(-26deg)}to{transform:translateX(9px) rotate(24deg)}}
.lsky .lnode{cursor:pointer}
.lsky .lnode text{fill:#f5f0e8;text-anchor:middle;pointer-events:none}
.lsky .lplaque{cursor:pointer}
.lsky .lplaque text{fill:#4a2f18;font-family:Georgia,'Times New Roman',serif;font-weight:600;text-anchor:middle;pointer-events:none}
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
          {/* The world mask that used to sit here (the sky path's
              inverse, scoping the over-painting grade pass) is
              GONE (scroll3, the zoom-crash fix): the world grade
              pass now runs as HTML divs above this svg, scoped by
              the raster world-grade-mask.webp as a CSS mask-image
              — a pre-rendered bitmap where the 30-loop vector mask
              repainted the full frame on every zoom frame. No
              raster sits inside THIS svg's masks: the one mask
              left (the sky mask above) holds only the vector sky
              path and scopes the bounded wash image, per the
              founder's on-device law. */}
          <radialGradient id="lsky-sun-glow">
            <stop offset="0%" stopColor="#f4a58c" stopOpacity=".5" />
            <stop offset="55%" stopColor="#ee9a7d" stopOpacity=".16" />
            <stop offset="100%" stopColor="#ee9a7d" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="lsky-moon-glow">
            <stop offset="0%" stopColor="#dcbfff" stopOpacity=".3" />
            <stop offset="100%" stopColor="#dcbfff" stopOpacity="0" />
          </radialGradient>
          {/* The snow band's ground-line lightening (the study's
              snowBandGrad, verbatim stops). A gradient def — no
              raster sits in it, per the mask law. */}
          <linearGradient
            id="lsky-snow-band"
            gradientUnits="userSpaceOnUse"
            x1={0}
            y1={476}
            x2={0}
            y2={508}
          >
            <stop offset="0%" stopColor="#f3cb94" stopOpacity={0} />
            <stop offset="50%" stopColor="#f3cb94" stopOpacity={0.8} />
            <stop offset="100%" stopColor="#f3cb94" stopOpacity={0} />
          </linearGradient>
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
          {/* LAYER ORDER (2026-12-11, scroll2 fix — the sun painted
              OVER the tree): the celestial group used to ride ABOVE
              the painting, clipped by the sky mask; when the matte
              was extended behind the tree, the mask's pockets
              admitted the disc in front of the foliage. The bodies
              now sit BEHIND the painting and the painting's own
              alpha occludes them: the sun shows through the cut
              openings and is hidden by opaque tree and mountain.
              The stack, bottom to top:
                1. backdrop grades — the time-of-day and weather
                   grades over the whole frame, so the sky seen
                   through the painting's transparency is graded
                   like the sky above the ridge;
                2. the ink wash, still scoped by the sky mask to
                   the painting's transparent region — it lives in
                   the sky, and the painting's alpha hides it
                   wherever the world is opaque, exactly as the
                   mask alone used to scope it (its blaze still
                   pools at the ridge, PR #662);
                3. the celestial group, UNMASKED — occlusion comes
                   from the painting's alpha, never from a mask
                   drawn above the paint;
                4. the painting itself;
                5. the world grades — the same five grades again,
                   over the painting, scoped to its opaque region:
                   since the scroll3 fix they ride ABOVE this svg
                   as HTML divs under the raster world-grade-mask
                   (see the grade stack after the svg), at the
                   exact strengths they always had;
                6. the full-frame lightning pass and the top
                   scroll roller, as before. (The bolt pass now
                   sits below the world grade divs — inside a
                   storm bolt the world's flash is graded with the
                   world for its ~100 ms; at rest nothing
                   differs.)
              The multiply/tint stack therefore never sits on the
              sun, moon or stars from either side (the settled
              study law), and no raster image sits inside any
              mask (the founder's on-device law): the masks scope
              vector rects and the wash only. */}
          <g>
            <rect
              ref={gradeReg(gradeNightEls)}
              x={0}
              y={0}
              width={400}
              height={660}
              fill="#2b3c66"
              opacity={0}
              style={{ mixBlendMode: 'multiply' }}
            />
            <rect
              ref={gradeReg(gradeTintEls)}
              x={0}
              y={0}
              width={400}
              height={660}
              fill="#26365e"
              opacity={0}
            />
            <rect
              ref={gradeReg(gradeRainEls)}
              x={0}
              y={0}
              width={400}
              height={660}
              fill="#3c4652"
              opacity={0}
              style={{ mixBlendMode: 'multiply' }}
            />
            <rect
              ref={gradeReg(gradeSnowEls)}
              x={0}
              y={0}
              width={400}
              height={660}
              fill="#becbc4"
              opacity={0}
              style={{ mixBlendMode: 'multiply' }}
            />
            <rect
              ref={gradeReg(gradeSnowBandEls)}
              x={0}
              y={476}
              width={400}
              height={32}
              fill="url(#lsky-snow-band)"
              opacity={0}
            />
          </g>
          <g mask="url(#lsky-sky-mask)">
            {/* The wash raster is re-scoped to the painting's sky
                band (2026-12-11): at its old height (250) its
                horizon blaze ended at the study plate's horizon,
                far below the painting's ridge; at 150 the gradient
                spans the true sky (ridge y ≈ 67–129) and the blaze
                pools at the ridge, where the mask — now the
                painting's own contour — feathers it. Strength is
                unchanged: washF · 0.88 in the sky only. */}
            {/* preserveAspectRatio="none" is LOAD-BEARING (founder
                find, 2026-12-11): an SVG <image> defaults to
                "xMidYMid meet", and the wash asset's aspect
                (1200×750 = 1.6) does not match this box
                (400×150 = 2.67), so the default letterboxed the
                wash to a 240-wide centred rectangle (x 80–320)
                and the dusk sky showed as a rectangle flanked by
                the scene's bare parchment background. The box is
                the design (the gradient spans the sky band); the
                image must stretch to fill it edge-to-edge. Every
                other <image> in this scene sits in a box whose
                aspect equals its asset's, so this is the only
                element that needs the attribute. */}
            <image
              ref={washRef}
              href={washUrl}
              x={0}
              y={0}
              width={400}
              height={150}
              preserveAspectRatio="none"
              opacity={0}
            />
          </g>
          {/* The celestial group — ticks, constellation lines,
              stars, moon, sun and the sky lightning pass. It is
              deliberately UNMASKED now: the painting above it does
              the occluding (scroll2 fix, see the layer-order note
              at the top of this group). */}
          <g>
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
            {/* Lightning, sky pass (Increment 2): the study's
                boltSky — a screen-blend brightening of the sky,
                driven by boltEnv in the frame loop. It rides with
                the celestial group below the painting now, so a
                bolt lights the sky seen through the openings and
                never washes over the world (the full-frame pass
                above the painting keeps that role). Visual only;
                thunder is not ported (D5). */}
            <rect
              ref={boltSkyRef}
              x={0}
              y={0}
              width={400}
              height={660}
              fill="#f3cb94"
              opacity={0}
              style={{ mixBlendMode: 'screen' }}
            />
          </g>
          {/* The founder's v3 painting as the world layer (ruling
              2026-12-10, contour amendment the same evening): its
              sky is removed along the mountain-ridge contour —
              the asset keeps the full 941×1670 frame with alpha
              above the ridge silhouette — and it is placed
              contained in the 400×660 frame: full width at the
              painting's own aspect (height 1670 × 400/941 =
              709.88), bottom flush with the frame's bottom
              (y = 660 − 709.88 = −49.88), the frame clip cropping
              the transparent band's overflow. Every painting row
              keeps the scene position the first build's mapping
              gave it, so nothing below the contour moves; the
              built sky shows through the alpha above the ridge —
              and, since the scroll2 fix, THROUGH the pockets
              behind the tree, with the painting's opaque foliage
              and mountain occluding the sun, moon and stars that
              ride beneath it. It replaces the plate, the
              plate-frame tree/place layers and the stack's tree
              layers in this scene; the seat glows stay in the
              paint stack further down. */}
          <image
            href={worldScrollUrl}
            x={0}
            y={-49.88}
            width={400}
            height={709.88}
          />
          {/* The world grades used to paint here, as five rects
              inside the inverse world mask (scroll2). They now
              ride above this svg as HTML divs under the raster
              world-grade-mask (scroll3, the zoom-crash fix — see
              the grade stack after the svg). The world darkens
              at night and weathers exactly as before, and the
              grade stack still never touches the celestial
              bodies showing through the openings: the mask is
              the painting's own alpha, opaque region only. */}
          {/* Lightning, full-frame pass: the study's boltAll, a
              ninth of the sky pass's strength. */}
          <rect
            ref={boltAllRef}
            x={0}
            y={0}
            width={400}
            height={660}
            fill="#f3cb94"
            opacity={0}
            style={{ mixBlendMode: 'screen' }}
          />
          {/* The top scroll roller (2026-12-11): the source
              painting's own top band — cylinder, end knobs and
              lotus emblem, its parchment keyed out — laid across
              the scene's top inside the frame clip, so the scene
              reads as one scroll between this bar and the
              painting's bottom roller. It renders above the sky
              group (the noon sun passes behind the bar) and its
              band (scene y 0–32.3; the cylinder at ≈8–26) clears
              the XII station (≈58–68) and the canopy top (≈111).
              The wordmark and painted ensō do not come back. */}
          <image
            href={scrollTopRollerUrl}
            x={0}
            y={0}
            width={400}
            height={32.31}
          />
        </g>
      </svg>
      {/* The world grade pass (scroll3): the same five grades as
          the backdrop pass, over the painting, as HTML divs
          scoped by the raster world-grade-mask (the painting's
          alpha in frame coordinates) — they replace five
          full-frame blend rects inside the 30-loop vector world
          mask, the scene's largest standing repaint cost under
          pinch zoom. Strengths, fills and blend modes are the
          rects' own; the snow band's gradient is the svg
          gradient's stops restated as a CSS gradient in the
          same 476–508 band. Above the sky svg, below the water
          and weather layers, exactly where the masked group
          rode relative to them. */}
      <div className="lsky-grades" aria-hidden="true">
        <div
          ref={gradeReg(gradeNightEls)}
          className="lsky-grade"
          style={{
            background: '#2b3c66',
            mixBlendMode: 'multiply',
            opacity: 0,
            ...WORLD_GRADE_MASK_STYLE,
          }}
        />
        <div
          ref={gradeReg(gradeTintEls)}
          className="lsky-grade"
          style={{
            background: '#26365e',
            opacity: 0,
            ...WORLD_GRADE_MASK_STYLE,
          }}
        />
        <div
          ref={gradeReg(gradeRainEls)}
          className="lsky-grade"
          style={{
            background: '#3c4652',
            mixBlendMode: 'multiply',
            opacity: 0,
            ...WORLD_GRADE_MASK_STYLE,
          }}
        />
        <div
          ref={gradeReg(gradeSnowEls)}
          className="lsky-grade"
          style={{
            background: '#becbc4',
            mixBlendMode: 'multiply',
            opacity: 0,
            ...WORLD_GRADE_MASK_STYLE,
          }}
        />
        <div
          ref={gradeReg(gradeSnowBandEls)}
          className="lsky-grade"
          style={{
            background:
              'linear-gradient(to bottom, rgba(243,203,148,0) 0%, rgba(243,203,148,0.8) 50%, rgba(243,203,148,0) 100%)',
            backgroundSize: '100% 4.848%',
            backgroundPosition: '0 75.8%',
            backgroundRepeat: 'no-repeat',
            opacity: 0,
            ...WORLD_GRADE_MASK_STYLE,
          }}
        />
      </div>
      {/* The water canvases (2026-12-11; per-channel since the
          scroll3 fix): Aria's water over the painted falls and
          in the Well — one small canvas per channel, above the
          sky svg and the grades, below the weather layers;
          pointer-events none — the hit overlay takes every
          tap. */}
      <canvas
        ref={fallsLeftRef}
        className="lsky-falls lsky-water"
        style={waterCanvasStyle(FALL_CHANNELS[0])}
        aria-hidden="true"
      />
      <canvas
        ref={fallsRightRef}
        className="lsky-falls lsky-water"
        style={waterCanvasStyle(FALL_CHANNELS[1])}
        aria-hidden="true"
      />
      <canvas
        ref={wellSpoutRef}
        className="lsky-well lsky-water"
        style={waterCanvasStyle(WELL_SPOUT_CHANNEL)}
        aria-hidden="true"
      />
      <canvas
        ref={wellPoolRef}
        className="lsky-well lsky-water"
        style={waterCanvasStyle(WELL_POOL_CHANNEL)}
        aria-hidden="true"
      />
      {/* Weather HTML layers (Increment 2), in the study's order:
          the clouds' terrain shadows and the clouds themselves
          drift between the sky and the painting; fog and the
          precip canvas sit above the paint. All pointer-events
          none — the hit overlay above them takes every tap. */}
      <div className="lsky-shadows" aria-hidden="true">
        {CLOUD_SPEC.map((cs, i) => (
          <div
            key={i}
            className="lsky-shadow"
            ref={(el) => {
              shadowElsRef.current[i] = el
            }}
            style={{
              left: `${cs.l + 2}%`,
              top: `${cs.t + 37}%`,
              width: `${cs.w * 1.35}%`,
              height: `${cs.h * 2.1}%`,
            }}
          />
        ))}
      </div>
      <div className="lsky-clouds" aria-hidden="true">
        {CLOUD_SPEC.map((cs, i) => (
          <div
            key={i}
            className="lsky-cloud"
            ref={(el) => {
              cloudElsRef.current[i] = el
            }}
            style={{
              left: `${cs.l}%`,
              top: `${cs.t}%`,
              width: `${cs.w}%`,
              height: `${cs.h}%`,
            }}
          />
        ))}
      </div>
      {/* The paint stack now carries only the seat light pulses:
          glow-colour's rings and the rAF-pulsed glow-white, still in
          the stack frame at the seven seat anchors (founder
          refinement 2026-12-10 — the pulses stay). */}
      <div className="lsky-paint" style={{ transform: PAINTSTACK_TRANSFORM }}>
        <img src={glowColourUrl} alt="" />
        <img ref={glowWhiteRef} src={glowWhiteUrl} alt="" />
      </div>
      <div ref={fogRef} className="lsky-fog" aria-hidden="true" />
      {/* Falling leaves (2026-12-10; removed by the
          scroll-completion build and restored by scroll3 the
          same day — see the LEAF_SPEC note): above the paint,
          below the precip and the hit overlay; pointer-events
          none and aria-hidden — pure ambience, never a tap
          target. Absent under reduced motion. */}
      {!reducedMotion && (
        <svg
          className="lsky-leaves"
          viewBox="0 0 400 660"
          preserveAspectRatio="xMidYMid meet"
          aria-hidden="true"
        >
          {LEAF_SPEC.map((leaf, i) => (
            <g key={i} transform={`translate(${leaf.x} 0)`}>
              <g
                className="lsky-leaf-fall"
                style={{
                  animationDuration: `${leaf.fall}s`,
                  animationDelay: `${leaf.delay}s`,
                }}
              >
                <g
                  className="lsky-leaf-sway"
                  style={{
                    animationDuration: `${leaf.sway}s`,
                    animationDelay: `${leaf.delay}s`,
                  }}
                >
                  <path
                    d={LEAF_PATH_D}
                    fill={leaf.color}
                    opacity={0.92}
                    transform={`scale(${leaf.s})`}
                  />
                  <path
                    d="M0,-6.4 L0,7"
                    stroke="rgba(60,40,20,0.35)"
                    strokeWidth={0.9}
                    transform={`scale(${leaf.s})`}
                  />
                </g>
              </g>
            </g>
          ))}
        </svg>
      )}
      <canvas ref={precipRef} className="lsky-precip" aria-hidden="true" />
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
          <clipPath id="lsky-place-clip">
            <circle r={PLACE_DISC_R} />
          </clipPath>
          <clipPath id="lsky-seat-clip">
            <circle r={SEAT_DISC_R} />
          </clipPath>
        </defs>
        {/* The painted structures (founder ruling, 2026-12-11):
            each place's painted form — rotunda, bonsai bench,
            scroll stall, strategy board, bamboo grove, well, tea
            table — is a tap target for that place's INTERFACE,
            where its logo (below) opens only the conversation.
            These groups render FIRST in the hit overlay, so the
            node discs and plaques rendered after them win every
            overlap (the #664 rule): a logo sitting on its
            structure keeps its own tap, and each plaque claims
            its own rect. Each rect claims its tap exactly as the
            plaques' hit rects do (pointer-events: all + its own
            stopPropagation handler — the scroll2 hardening). */}
        {STRUCTURE_REGIONS.map((r) => {
          const place = HIT_NODES.find((n) => n.id === r.nodeId)
          return (
            <g
              key={r.nodeId}
              className="lstructure"
              data-structure-for={r.nodeId}
              data-node-id={r.nodeId}
              onClick={() => onTap(r.nodeId, 'structure')}
              role="button"
              aria-label={`${place?.name ?? r.nodeId} — open its interface`}
            >
              <rect
                className="lstructure-hit"
                x={r.x}
                y={r.y}
                width={r.w}
                height={r.h}
                fill="transparent"
                style={{ pointerEvents: 'all' }}
                onClick={(e) => {
                  e.stopPropagation()
                  onTap(r.nodeId, 'structure')
                }}
              />
            </g>
          )
        })}
        {HIT_NODES.map((n) => {
          const badge = n.archetypeId ? badges[n.archetypeId] : undefined
          const isYou = n.id === 'you'
          const strandKey = strandKeyOf(n.id)
          /* A seat's mark (2026-12-11): its logo once met, its
           * initials until then — see the header note. */
          const seatLogo = n.archetypeId
            ? (seatLogos?.[n.archetypeId] ?? null)
            : null
          return (
            <g
              key={n.id}
              className="lnode"
              data-node-id={n.id}
              transform={`translate(${n.x},${n.y})`}
              onClick={() => onTap(n.id, 'logo')}
              role="button"
              aria-label={n.name}
            >
              <circle r={n.hitR} fill="transparent" />
              {isYou && youPhoto ? (
                <>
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
                  {/* The golden ring (founder directive,
                      2026-12-11): the band at the photo's rim
                      plus the seats' own finished edge — see
                      YOU_RING_GOLD above. */}
                  <circle
                    r={n.discR - YOU_RING_BAND_W / 2}
                    fill="none"
                    stroke={YOU_RING_GOLD}
                    strokeWidth={YOU_RING_BAND_W}
                  />
                  <circle
                    r={n.discR}
                    fill="none"
                    stroke="rgba(11,10,9,0.55)"
                    strokeWidth={1.2}
                  />
                </>
              ) : null}
              {n.archetypeId ? (
                seatLogo ? (
                  <>
                    <image
                      href={seatLogo}
                      x={-n.discR}
                      y={-n.discR}
                      width={n.discR * 2}
                      height={n.discR * 2}
                      clipPath="url(#lsky-seat-clip)"
                      preserveAspectRatio="xMidYMid slice"
                    />
                    <circle
                      r={n.discR}
                      fill="none"
                      stroke="rgba(11,10,9,0.55)"
                      strokeWidth={1.2}
                    />
                  </>
                ) : (
                  <>
                    <circle
                      r={n.discR}
                      fill="#141210"
                      stroke="rgba(245,240,232,0.35)"
                      strokeWidth={1.2}
                    />
                    <text y={5.5} style={{ fontSize: '15px', fontWeight: 700 }}>
                      {n.name.slice(0, 2)}
                    </text>
                  </>
                )
              ) : null}
              {strandKey ? (
                <>
                  <image
                    href={resolveStrandLogo(strandKey)}
                    x={-n.discR}
                    y={-n.discR}
                    width={n.discR * 2}
                    height={n.discR * 2}
                    clipPath="url(#lsky-place-clip)"
                    preserveAspectRatio="xMidYMid slice"
                  />
                  <circle
                    r={n.discR}
                    fill="none"
                    stroke="rgba(11,10,9,0.55)"
                    strokeWidth={1.2}
                  />
                </>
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
        {/* The lettered plaques (2026-12-11): each place's quality
            word set on its painted cartouche at the painting
            position (PLAQUE_LABELS, measured), in the painting's
            own lettering register — a dark umber serif, fitted to
            the plaque's INNER panel with textLength. Each plaque
            is a tap target dispatching the same node id as the
            place's bottom-line logo; the line stands — the
            plaques are an additional, visible, working expression
            of the places. These groups are NOT lnode groups: the
            node count and the bottom line are untouched.
            TAP HARDENING (2026-12-11, scroll2 fix — plaque taps
            reached the world/trunk conversation on device): the
            plaque group now mirrors the lnode groups exactly —
            same data-node-id, group click dispatch — AND its hit
            rect claims the tap itself: pointer-events: all makes
            the rect's full bounds the target regardless of paint
            (the old rect relied on a transparent fill being
            hit-testable, the group's only painted content being
            the word), and the rect's own click handler stops
            propagation, so within the plaque's bounds the plaque
            wins over every other handler. A plaque dispatches
            its place's id with the 'plaque' target class
            (founder ruling, 2026-12-11: plaques open the
            place's interface; only the logos open conversations).
            The groups render
            after the lnode groups, so a plaque also wins the
            small overlaps where a cartouche's tap box crosses a
            bottom-line hit circle's edge. */}
        {PLAQUE_LABELS.map((p) => (
          <g
            key={p.nodeId}
            className="lplaque"
            data-plaque-for={p.nodeId}
            data-node-id={p.nodeId}
            transform={`translate(${p.x},${p.y})`}
            onClick={() => onTap(p.nodeId, 'plaque')}
            role="button"
            aria-label={p.word}
          >
            <rect
              className="lplaque-hit"
              x={-p.w / 2}
              y={-p.hitH / 2}
              width={p.w}
              height={p.hitH}
              fill="transparent"
              style={{ pointerEvents: 'all' }}
              onClick={(e) => {
                e.stopPropagation()
                onTap(p.nodeId, 'plaque')
              }}
            />
            <text
              style={{ fontSize: `${p.fontSize}px` }}
              textLength={p.textW}
              lengthAdjust="spacingAndGlyphs"
              dominantBaseline="central"
            >
              {p.word}
            </text>
          </g>
        ))}
      </svg>
    </div>
  )
}
