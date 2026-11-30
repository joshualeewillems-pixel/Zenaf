/**
 * The board's sky (founder, 2026-11-30 — "We should also have
 * the sky above for this background. Sun moon stars."): the
 * Living Sky's celestial life rides in the campaign painting's
 * sky band, above the far ridge.
 *
 * ONE astronomy: every position, phase and gate comes from
 * the Living Sky's own module (living-tree/astro — stateAt,
 * Aptos coordinates, the founder's sun-arc law, the star
 * gate). Nothing is forked or re-derived here; this module
 * only RE-PROJECTS the astro scene (400 wide, horizon at
 * y=300) into the board painting's space (480 wide, horizon
 * at BOARD_SKY_HORIZON) with one uniform scale per axis, and
 * the scene clips the result to the painted skyline, so a
 * body is cut by the ridge exactly where the painting's land
 * begins — it sets behind the mountains, never across them.
 *
 * Fail-soft: any failure in the astronomy leaves an empty
 * sky; the board stands regardless.
 */
import {
  APTOS_LAT,
  APTOS_LON,
  starFill,
  stateAt,
} from '../living-tree/astro'

/** The board painting's width in board units (OV_W). */
export const BOARD_SKY_W = 480
/** Where the projection's horizon (astro y=300) lands in
 *  board units: the depth of the painting's sky band. The
 *  scene's skyline clip undulates a little around this line
 *  with the painted ridge; bodies near the horizon are cut
 *  by that clip, not by this number. */
export const BOARD_SKY_HORIZON = 104

const SX = BOARD_SKY_W / 400
const SY = BOARD_SKY_HORIZON / 300

/** Astro scene x (0..400) → board units. */
export const boardSkyX = (x: number): number => x * SX
/** Astro scene y (0..300, horizon at 300) → board units. */
export const boardSkyY = (y: number): number => y * SY

export interface BoardSkyBody {
  kind: 'sun' | 'moon'
  /** Centre, board units. */
  x: number
  y: number
  /** Moon only: illuminated fraction 0..1. */
  illum?: number
  /** Moon only: bright-limb angle, degrees. */
  angDeg?: number
  /** The day/night minute the rotations hang on. */
  minutes: number
}

export interface BoardSkyStar {
  x: number
  y: number
  r: number
  fill: string
}

export interface BoardSkyState {
  bodies: BoardSkyBody[]
  stars: BoardSkyStar[]
}

const EMPTY: BoardSkyState = { bodies: [], stars: [] }

/** The board's sky at a moment: sun and moon by the shared
 *  astronomy's own gates (the sun while it is up, the moon
 *  while she is up), stars only once night has fallen (the
 *  Tree's starF gate, not a fade). Pure in `now` — the view
 *  re-asks on a minute tick; reduced motion asks once. */
export function boardSkyAt(now: Date): BoardSkyState {
  try {
    const minutes =
      now.getHours() * 60 + now.getMinutes() + now.getSeconds() / 60
    const st = stateAt(minutes, now, APTOS_LAT, APTOS_LON)
    const bodies: BoardSkyBody[] = []
    if (st.sun.up && st.sun.pos) {
      bodies.push({
        kind: 'sun',
        x: boardSkyX(st.sun.pos.x),
        y: boardSkyY(st.sun.pos.y),
        minutes,
      })
    }
    if (st.moon.up) {
      bodies.push({
        kind: 'moon',
        x: boardSkyX(st.moon.x),
        y: boardSkyY(st.moon.y),
        illum: st.moon.illum,
        angDeg: st.moon.angDeg,
        minutes,
      })
    }
    const stars: BoardSkyStar[] =
      st.grades.starF > 0.5
        ? st.stars
            .map((s) => ({
              x: boardSkyX(s.x),
              y: boardSkyY(s.y),
              r: Math.max(0.7, s.r * SX),
              fill: starFill(s.mag),
            }))
            // The astronomy admits a few stars a breath past
            // its own frame's edge; the painting's band is the
            // board's frame — keep only what stands in it (the
            // scene's skyline clip does the rest, at the ridge).
            .filter((s) => s.x >= 0 && s.x <= BOARD_SKY_W && s.y >= 0 && s.y <= BOARD_SKY_HORIZON)
        : []
    return { bodies, stars }
  } catch {
    return EMPTY
  }
}
