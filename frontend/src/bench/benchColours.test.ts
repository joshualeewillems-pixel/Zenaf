/**
 * Canonical colour derivations — exact-equality gate (Visual
 * Convergence consolidation, Item 3 / finding S4, 2026-12-02).
 *
 * Before this change the Bench held two private tables:
 *   - benchLogic.SEAT_COLOUR_BY_ARCHETYPE (hex, by archetype id)
 *   - growth.SEAT_COLOURS (RGB triples, by seat name, for tinting)
 * Both are now derivations from the canonical source
 * (`council/colors.ts: SEAT_COLORS`). The tables below are the
 * EXACT values those private tables held before the change,
 * extracted first-hand from the pristine base (d7eb365). If a
 * derived value ever differs from them, the rendered Bench colour
 * would change — that is a failure here, not an update to make
 * silently in this file without checking which source diverged.
 *
 * Severine's absence is a DELIBERATE SEMANTIC EXCLUSION, not a
 * missing row: she is the examiner and her colour never foliates
 * her own Bench (§7). Both derived maps must keep excluding her.
 */
import { describe, it, expect } from 'vitest'
import { SEAT_COLORS, hexToRgbTuple } from '../council/colors'
import { SEAT_COLOUR_BY_ARCHETYPE, SEAT_NAME_BY_ARCHETYPE } from './benchLogic'
import { SEAT_COLOURS } from './growth'

/** Exact pre-change benchLogic.SEAT_COLOUR_BY_ARCHETYPE (d7eb365). */
const OLD_HEX_BY_ARCHETYPE: Record<string, string> = {
  mentor: '#92b692',
  champion: '#e24e4e',
  guardian: '#ac7c5b',
  ambassador: '#5c9cea',
  conductor: '#8892c3',
  maverick: '#a55cce',
}

/** Exact pre-change growth.SEAT_COLOURS (d7eb365), as decimal RGB. */
const OLD_RGB_BY_NAME: Record<string, [number, number, number]> = {
  Rumi: [0x92, 0xb6, 0x92],
  Valen: [0xe2, 0x4e, 0x4e],
  Maeve: [0xac, 0x7c, 0x5b],
  Jynx: [0xa5, 0x5c, 0xce],
  Lucian: [0x5c, 0x9c, 0xea],
  Aria: [0x88, 0x92, 0xc3],
}

describe('Bench hex palette — derived from canonical SEAT_COLORS, exact equality', () => {
  it('equals the exact pre-change Bench hex table for every seat', () => {
    expect(SEAT_COLOUR_BY_ARCHETYPE).toEqual(OLD_HEX_BY_ARCHETYPE)
  })

  it('every value is the canonical SEAT_COLORS hex for that archetype', () => {
    for (const [archetype, hex] of Object.entries(OLD_HEX_BY_ARCHETYPE)) {
      expect(SEAT_COLOUR_BY_ARCHETYPE[archetype]).toBe(
        SEAT_COLORS[archetype as keyof typeof SEAT_COLORS],
      )
      expect(SEAT_COLOUR_BY_ARCHETYPE[archetype]).toBe(hex)
    }
  })

  it('Severine (skeptic) remains deliberately excluded from the foliage palette', () => {
    expect('skeptic' in SEAT_COLOUR_BY_ARCHETYPE).toBe(false)
    expect(SEAT_COLOUR_BY_ARCHETYPE.skeptic).toBeUndefined()
    expect(Object.keys(SEAT_COLOUR_BY_ARCHETYPE).sort()).toEqual(
      Object.keys(OLD_HEX_BY_ARCHETYPE).sort(),
    )
    // The exclusion is semantic, not a missing canonical colour:
    // the canonical source DOES carry Severine's colour.
    expect(SEAT_COLORS.skeptic).toBe('#a29ac1')
    expect(SEAT_NAME_BY_ARCHETYPE.skeptic).toBe('Severine')
  })
})

describe('Bench foliage RGB — derived by parsing the canonical hex, exact equality', () => {
  it('equals the exact pre-change Bench RGB table for every seat', () => {
    expect(SEAT_COLOURS).toEqual(OLD_RGB_BY_NAME)
  })

  it('every triple is the canonical hex for that seat, parsed', () => {
    // Name -> archetype, via the Bench's own name table (inverse).
    const archetypeByName: Record<string, string> = {}
    for (const [archetype, name] of Object.entries(SEAT_NAME_BY_ARCHETYPE)) {
      archetypeByName[name] = archetype
    }
    for (const [name, rgb] of Object.entries(OLD_RGB_BY_NAME)) {
      const archetype = archetypeByName[name]
      expect(archetype, `seat name ${name} maps to an archetype`).toBeTruthy()
      const canonicalHex = SEAT_COLORS[archetype as keyof typeof SEAT_COLORS]
      expect(SEAT_COLOURS[name]).toEqual(hexToRgbTuple(canonicalHex))
      expect(SEAT_COLOURS[name]).toEqual(rgb)
    }
  })

  it('Severine remains deliberately excluded from the foliage palette', () => {
    expect('Severine' in SEAT_COLOURS).toBe(false)
    expect(SEAT_COLOURS.Severine).toBeUndefined()
    expect(Object.keys(SEAT_COLOURS).sort()).toEqual(Object.keys(OLD_RGB_BY_NAME).sort())
  })
})
