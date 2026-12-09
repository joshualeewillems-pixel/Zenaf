/**
 * skyPrefs.test.ts — the Living Sky toggles as persisted
 * preferences (port plan §8 Increment 3). The defaults are the
 * study's own switch positions; storage is defensive — a preference
 * must never break the home view.
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import {
  SKY_PREFS_DEFAULTS,
  SKY_PREFS_STORAGE_KEY,
  loadSkyPrefs,
  saveSkyPrefs,
} from './skyPrefs'

class MemoryStorage {
  private m = new Map<string, string>()
  getItem(k: string) {
    return this.m.get(k) ?? null
  }
  setItem(k: string, v: string) {
    this.m.set(k, String(v))
  }
  removeItem(k: string) {
    this.m.delete(k)
  }
}

beforeEach(() => {
  ;(globalThis as Record<string, unknown>).localStorage = new MemoryStorage()
})
afterEach(() => {
  delete (globalThis as Record<string, unknown>).localStorage
})

describe('sky prefs', () => {
  it("defaults are the study's switch positions: turns/ticks on, lines/wide off", () => {
    expect(SKY_PREFS_DEFAULTS).toEqual({
      turns: true,
      ticks: true,
      lines: false,
      wide: false,
    })
    expect(loadSkyPrefs()).toEqual(SKY_PREFS_DEFAULTS)
  })

  it('a saved set round-trips through storage', () => {
    const prefs = { turns: false, ticks: true, lines: true, wide: true }
    saveSkyPrefs(prefs)
    expect(loadSkyPrefs()).toEqual(prefs)
  })

  it('a partial stored object merges over the defaults', () => {
    localStorage.setItem(SKY_PREFS_STORAGE_KEY, JSON.stringify({ lines: true }))
    expect(loadSkyPrefs()).toEqual({ ...SKY_PREFS_DEFAULTS, lines: true })
  })

  it('malformed or non-boolean stored values fall back to the defaults', () => {
    localStorage.setItem(SKY_PREFS_STORAGE_KEY, '{not json')
    expect(loadSkyPrefs()).toEqual(SKY_PREFS_DEFAULTS)
    localStorage.setItem(
      SKY_PREFS_STORAGE_KEY,
      JSON.stringify({ turns: 'yes', wide: 1 }),
    )
    expect(loadSkyPrefs()).toEqual(SKY_PREFS_DEFAULTS)
  })

  it('missing storage reads as the defaults and saving never throws', () => {
    delete (globalThis as Record<string, unknown>).localStorage
    expect(loadSkyPrefs()).toEqual(SKY_PREFS_DEFAULTS)
    expect(() => saveSkyPrefs(SKY_PREFS_DEFAULTS)).not.toThrow()
  })
})
