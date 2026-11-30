// @vitest-environment jsdom
/**
 * The board's sky (founder, 2026-11-30): ONE astronomy —
 * the board's sun, moon and stars are the Living Sky's own
 * state (living-tree/astro, Aptos), re-projected into the
 * painting's band. These tests pin the anti-fork guarantee
 * (every body the board draws is the shared stateAt output,
 * mapped — never re-derived), the projection itself, and
 * the band containment the skyline clip finishes.
 */
import { describe, it, expect } from 'vitest'
import { APTOS_LAT, APTOS_LON, stateAt } from '../living-tree/astro'
import {
  BOARD_SKY_HORIZON,
  BOARD_SKY_W,
  boardSkyAt,
  boardSkyX,
  boardSkyY,
} from './boardSky'

describe('the projection', () => {
  it('maps the astro frame onto the painting’s band, corner to corner', () => {
    expect(boardSkyX(0)).toBe(0)
    expect(boardSkyX(400)).toBe(BOARD_SKY_W)
    expect(boardSkyY(0)).toBe(0)
    // The astro horizon (y=300) lands on the band's horizon.
    expect(boardSkyY(300)).toBe(BOARD_SKY_HORIZON)
    // The sun-arc peak (astro y=78) stands in the band's upper sky.
    expect(boardSkyY(78)).toBeCloseTo(27.04, 2)
  })
})

describe('one astronomy — the board draws the shared state, mapped', () => {
  const instants = [
    new Date(Date.UTC(2026, 5, 15, 8, 0)),
    new Date(Date.UTC(2026, 5, 15, 20, 8)),
    new Date(Date.UTC(2026, 11, 15, 10, 0)),
    new Date(Date.UTC(2026, 11, 15, 20, 0)),
    new Date(Date.UTC(2026, 0, 1, 0, 0)),
    new Date(Date.UTC(2026, 6, 4, 16, 40)),
  ]
  for (const now of instants) {
    it(`matches stateAt at ${now.toISOString()}`, () => {
      const minutes = now.getHours() * 60 + now.getMinutes() + now.getSeconds() / 60
      const st = stateAt(minutes, now, APTOS_LAT, APTOS_LON)
      const sky = boardSkyAt(now)

      const sun = sky.bodies.find((b) => b.kind === 'sun')
      if (st.sun.up && st.sun.pos) {
        expect(sun).toBeTruthy()
        expect(sun!.x).toBeCloseTo(boardSkyX(st.sun.pos.x), 6)
        expect(sun!.y).toBeCloseTo(boardSkyY(st.sun.pos.y), 6)
      } else {
        expect(sun).toBeUndefined()
      }

      const moon = sky.bodies.find((b) => b.kind === 'moon')
      if (st.moon.up) {
        expect(moon).toBeTruthy()
        expect(moon!.x).toBeCloseTo(boardSkyX(st.moon.x), 6)
        expect(moon!.y).toBeCloseTo(boardSkyY(st.moon.y), 6)
        expect(moon!.illum).toBe(st.moon.illum)
      } else {
        expect(moon).toBeUndefined()
      }

      // Stars ride the Tree's gate: none until night has fallen.
      if (st.grades.starF > 0.5) {
        expect(sky.stars.length).toBeGreaterThan(0)
      } else {
        expect(sky.stars).toHaveLength(0)
      }
    })
  }

  it('keeps every star inside the painting’s band', () => {
    const sky = boardSkyAt(new Date(Date.UTC(2026, 5, 15, 8, 0)))
    expect(sky.stars.length).toBeGreaterThan(0)
    for (const s of sky.stars) {
      expect(s.x).toBeGreaterThanOrEqual(0)
      expect(s.x).toBeLessThanOrEqual(BOARD_SKY_W)
      expect(s.y).toBeGreaterThanOrEqual(0)
      expect(s.y).toBeLessThanOrEqual(BOARD_SKY_HORIZON)
      expect(s.r).toBeGreaterThan(0)
    }
  })

  it('carries a real moon, in the band, with her true phase', () => {
    const sky = boardSkyAt(new Date(Date.UTC(2026, 5, 15, 20, 8)))
    const moon = sky.bodies.find((b) => b.kind === 'moon')
    expect(moon).toBeTruthy()
    expect(moon!.x).toBeGreaterThan(0)
    expect(moon!.x).toBeLessThan(BOARD_SKY_W)
    expect(moon!.y).toBeGreaterThan(0)
    expect(moon!.y).toBeLessThan(BOARD_SKY_HORIZON)
    expect(moon!.illum).toBeGreaterThanOrEqual(0)
    expect(moon!.illum).toBeLessThanOrEqual(1)
  })
})
