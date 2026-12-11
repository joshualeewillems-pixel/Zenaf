// @vitest-environment node
/**
 * Garden assets — the files themselves, pinned.
 *
 * A naturalWidth check is NOT possible in this repo's jsdom
 * (without the node `canvas` package jsdom cannot decode
 * images at all — the Atelier's stageAssets suite records the
 * same limit). So the load-bearing facts are pinned at the
 * file level: each shipped asset is a real, decodable-format
 * painting of the recorded dimensions and byte size, the
 * preload warms the same sky file the scene renders, and the
 * channel mask's encoding is the luminance form the stream
 * composite converts (gardenStream.maskAlphaFromLuminance).
 * Full pixel decode of these exact files was verified in PIL
 * when this suite was written (2026-11-30): the sky plate is
 * the accepted Living Sky world plate — a painted landscape,
 * no flat fill — and the garden plate's surround is genuinely
 * transparent. On-device painting remains the founder's check.
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import skyPlateUrl from '../assets/living-sky/plate.webp'
import plantBambooUrl from './assets/plant-bamboo.webp'
import plantBushUrl from './assets/plant-bush.webp'
import plantTreeUrl from './assets/plant-tree.webp'
import { GARDEN_ASSET_URLS } from './gardenPreload'
import { maskAlphaFromLuminance } from './gardenStream'
import { PLANT_SPRITE_PX, PLATE_H, PLATE_W } from './gardenLogic'

/* The project's tsc carries no Node globals for test files
 * (the Atelier's stageAssets suite records the same limit):
 * read bytes as a latin1 string through a cast — at runtime
 * each character is one byte. */
const readFileBytes = readFileSync as unknown as (url: URL, encoding: 'latin1') => string

function bytes(rel: string): string {
  return readFileBytes(new URL(rel, import.meta.url), 'latin1')
}
const byteAt = (b: string, i: number) => b.charCodeAt(i)
const u16le = (b: string, i: number) => byteAt(b, i) | (byteAt(b, i + 1) << 8)
const u24le = (b: string, i: number) => u16le(b, i) | (byteAt(b, i + 2) << 16)
const u32be = (b: string, i: number) =>
  ((byteAt(b, i) << 24) | (byteAt(b, i + 1) << 16) | (byteAt(b, i + 2) << 8) | byteAt(b, i + 3)) >>> 0

/** WebP canvas dimensions from the RIFF header (VP8 / VP8L / VP8X). */
function webpSize(b: string): { w: number; h: number; alpha: boolean } {
  expect(b.slice(0, 4)).toBe('RIFF')
  expect(b.slice(8, 12)).toBe('WEBP')
  const chunk = b.slice(12, 16)
  if (chunk === 'VP8X') {
    return { w: u24le(b, 24) + 1, h: u24le(b, 27) + 1, alpha: (byteAt(b, 20) & 0x10) !== 0 }
  }
  if (chunk === 'VP8L') {
    const b0 = byteAt(b, 21)
    const b1 = byteAt(b, 22)
    const b2 = byteAt(b, 23)
    const b3 = byteAt(b, 24)
    return {
      w: (((b1 & 0x3f) << 8) | b0) + 1,
      h: (((b3 & 0x0f) << 10) | (b2 << 2) | ((b1 & 0xc0) >> 6)) + 1,
      alpha: true,
    }
  }
  expect(chunk).toBe('VP8 ')
  return { w: u16le(b, 26) & 0x3fff, h: u16le(b, 28) & 0x3fff, alpha: false }
}

describe('the Living Sky plate the Garden stands against', () => {
  it('is the accepted living-sky world plate: a real painting, 1024×1536', () => {
    const b = bytes('../assets/living-sky/plate.webp')
    // The provenance record's own byte count (living-sky/PROVENANCE.md;
    // the Fable build's plate, 2026-12-10 — ground with the places'
    // contact shadows painted in; the places themselves ride as
    // their own cropped layers in the living-tree scene).
    expect(b.length).toBe(56_322)
    const size = webpSize(b)
    expect(size.w).toBe(1024)
    expect(size.h).toBe(1536)
  })

  it('is warmed by the preload and rendered by the scene — the same file', () => {
    expect(GARDEN_ASSET_URLS[0]).toBe(skyPlateUrl)
  })
})

describe('the garden plate and its channel mask', () => {
  it('the v8 plate is 941×1672 with a real alpha channel (its surround is transparent)', () => {
    const b = bytes('./assets/garden-plate.webp')
    expect(b.length).toBe(640_642)
    const size = webpSize(b)
    expect(size.w).toBe(PLATE_W)
    expect(size.h).toBe(PLATE_H)
    expect(size.alpha).toBe(true)
  })

  it('the channel mask is a 941×1672 grayscale PNG — luminance-encoded, no alpha', () => {
    const b = bytes('./assets/channel-mask.png')
    expect(b.length).toBe(8_095)
    // PNG signature, then the IHDR: dimensions + colour type 0
    // (grayscale). This pin is the mask's encoding contract:
    // the stream MUST convert luminance to alpha before its
    // destination-in composite, or the water covers the sky.
    expect([...b.slice(0, 8)].map((c) => c.charCodeAt(0))).toEqual([137, 80, 78, 71, 13, 10, 26, 10])
    expect(u32be(b, 16)).toBe(PLATE_W)
    expect(u32be(b, 20)).toBe(PLATE_H)
    expect(byteAt(b, 25)).toBe(0)
  })
})

describe('the plant sprites — the live vegetation grammar', () => {
  it('each form’s file decodes to the dimensions gardenLogic lays out by, with real alpha', () => {
    const cases: Array<[string, string, { w: number; h: number }]> = [
      ['./assets/plant-tree.webp', plantTreeUrl, PLANT_SPRITE_PX.tree],
      ['./assets/plant-bush.webp', plantBushUrl, PLANT_SPRITE_PX.bush],
      ['./assets/plant-bamboo.webp', plantBambooUrl, PLANT_SPRITE_PX.bamboo],
    ]
    for (const [rel, , px] of cases) {
      const b = bytes(rel)
      expect(b.length).toBeGreaterThan(1_000)
      const size = webpSize(b)
      expect(size.w).toBe(px.w)
      expect(size.h).toBe(px.h)
      // Cut-out sprites: the surround is transparent, so the
      // painting shows around the planting.
      expect(size.alpha).toBe(true)
    }
  })

  it('the preload warms the same plant files the scene renders', () => {
    expect(GARDEN_ASSET_URLS).toContain(plantTreeUrl)
    expect(GARDEN_ASSET_URLS).toContain(plantBushUrl)
    expect(GARDEN_ASSET_URLS).toContain(plantBambooUrl)
  })
})

describe('the mask conversion the stream composite relies on', () => {
  it('turns luminance into alpha: black vanishes, white keeps, grey halves', () => {
    const data = new Uint8ClampedArray([
      0, 0, 0, 255, // black bank → no water
      255, 255, 255, 255, // white channel → full water
      128, 128, 128, 255, // grey edge → half
      255, 255, 255, 128, // existing alpha multiplies
    ])
    maskAlphaFromLuminance(data)
    expect(data[3]).toBe(0)
    expect(data[7]).toBe(255)
    expect(data[11]).toBe(128)
    expect(data[15]).toBe(128)
    // Colour is whitened so only alpha carries the mask.
    expect([data[0], data[1], data[2]]).toEqual([255, 255, 255])
  })
})
