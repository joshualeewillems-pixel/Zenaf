/**
 * The shared sky serializer (Visual Convergence S2, 2026-12-02).
 *
 * Before this consolidation, the moon-terminator path serializer
 * existed as three copy-duplicated functions — `moonPathD` in
 * LivingSkyScene.tsx, `moonPathD` in garden/GardenSky.tsx, and
 * `boardMoonPathD` in campaign-board/CampaignBoardView.tsx — and
 * the dark-disc opacity law and the lit-redraw key were inlined at
 * the same three paint sites. All of it now lives once in astro.ts.
 *
 * The three old copies are reproduced VERBATIM below (captured
 * from base d7eb365 before deletion) and the shared serializer is
 * pinned against every one of them over a sweep of moon phases
 * and every radius any renderer uses, so the consolidation cannot
 * silently change what any painting shows.
 */
import { describe, it, expect } from 'vitest'
import {
  moonDarkOpacity,
  moonLitKey,
  moonLitPoints,
  moonPathD,
} from './astro'

/* --- The three old copies, verbatim from base d7eb365 --- */

/* living-tree/LivingSkyScene.tsx (was: function moonPathD) */
function oldLivingMoonPathD(k: number, r: number): string {
  const pts = moonLitPoints(k)
  let d = ''
  pts.forEach((p, i) => {
    d += (i ? 'L' : 'M') + (p[0] * r).toFixed(2) + ' ' + (p[1] * r).toFixed(2)
  })
  return pts.length ? d + 'Z' : ''
}

/* garden/GardenSky.tsx (was: function moonPathD) — body identical
 * to the Living copy; kept as its own function so a future drift
 * in either captured copy is visible here. */
function oldGardenMoonPathD(k: number, r: number): string {
  const pts = moonLitPoints(k)
  let d = ''
  pts.forEach((p, i) => {
    d += (i ? 'L' : 'M') + (p[0] * r).toFixed(2) + ' ' + (p[1] * r).toFixed(2)
  })
  return pts.length ? d + 'Z' : ''
}

/* campaign-board/CampaignBoardView.tsx (was: function boardMoonPathD) */
function oldBoardMoonPathD(k: number, r: number): string {
  const pts = moonLitPoints(k)
  let d = ''
  pts.forEach((p, i) => {
    d += (i ? 'L' : 'M') + (p[0] * r).toFixed(2) + ' ' + (p[1] * r).toFixed(2)
  })
  return pts.length ? d + 'Z' : ''
}

/* The old inlined formulas: the dark-disc opacity as it stood at
 * all three paint sites, and the lit-redraw key as it stood in the
 * Living and Garden 1 Hz loops. */
const oldDarkOpacity = (illum: number): string =>
  (0.16 * (1 - illum * 0.5)).toFixed(3)
const oldLitKey = (illum: number): number => Math.round(illum * 40)

/* Phase sweep: the full [0, 1] range at 1/1000 steps, plus the
 * exact thresholds moonLitPoints branches on (0.005, 0.5, 0.995)
 * and their immediate neighbours. */
const PHASES: number[] = []
for (let i = 0; i <= 1000; i++) PHASES.push(i / 1000)
PHASES.push(0.0049, 0.005, 0.0051, 0.4999, 0.5, 0.5001, 0.9949, 0.995, 0.9951)

/* Every radius a renderer serializes at: 20 (Living + Garden),
 * 17 (the Board's BOARD_MOON_R), plus a fractional radius so the
 * pin is not fitted to integers. */
const RADII = [17, 20, 13.5]

describe('the shared moon serializer (astro.moonPathD)', () => {
  it('matches the Living Sky scene\u2019s old copy across the phase sweep', () => {
    for (const r of RADII)
      for (const k of PHASES)
        expect(moonPathD(k, r)).toBe(oldLivingMoonPathD(k, r))
  })

  it('matches the Garden sky\u2019s old copy across the phase sweep', () => {
    for (const r of RADII)
      for (const k of PHASES)
        expect(moonPathD(k, r)).toBe(oldGardenMoonPathD(k, r))
  })

  it('matches the Campaign Board\u2019s old copy across the phase sweep', () => {
    for (const r of RADII)
      for (const k of PHASES)
        expect(moonPathD(k, r)).toBe(oldBoardMoonPathD(k, r))
  })

  it('the full-moon dark disc (MOON_DARK_D) is unchanged', () => {
    expect(moonPathD(1, 20)).toBe(oldLivingMoonPathD(1, 20))
    expect(moonPathD(1, 20)).toBe(oldGardenMoonPathD(1, 20))
    expect(moonPathD(1, 20).endsWith('Z')).toBe(true)
  })

  it('a new moon serializes to the empty path, as every old copy did', () => {
    for (const r of RADII) {
      expect(moonPathD(0, r)).toBe('')
      expect(moonPathD(0, r)).toBe(oldBoardMoonPathD(0, r))
    }
  })
})

describe('the shared moon scene laws', () => {
  it('moonDarkOpacity reproduces the old inlined opacity at every phase', () => {
    for (const k of PHASES)
      expect(moonDarkOpacity(k).toFixed(3)).toBe(oldDarkOpacity(k))
  })

  it('moonLitKey reproduces the old inlined redraw key at every phase', () => {
    for (const k of PHASES) expect(moonLitKey(k)).toBe(oldLitKey(k))
  })
})
