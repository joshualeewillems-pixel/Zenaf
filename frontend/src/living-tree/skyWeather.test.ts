/**
 * skyWeather.test.ts — live weather wiring (port plan §7.2, §8
 * Increment 2). The contract under test: the full WMO mapping
 * table, the 15-minute cache, and the fail-soft ladder — every
 * failure mode resolves to the last good state or Clear, never a
 * rejection. All fetches are fixture payloads; no live network.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  SKY_WEATHER_CACHE_KEY,
  SKY_WEATHER_TTL_MS,
  fetchSkyWeather,
  isFreshSkyWeather,
  loadCachedSkyWeather,
  saveCachedSkyWeather,
  skyWeatherUrl,
  weatherFromCode,
  type FetchLike,
} from './skyWeather'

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
  vi.restoreAllMocks()
})

/** A fetch stub answering one Open-Meteo-shaped fixture payload. */
function fixtureFetch(payload: unknown): FetchLike {
  return async () => ({ ok: true, json: async () => payload })
}
function omPayload(code: number) {
  return {
    latitude: 37.0,
    longitude: -121.9,
    current: { time: '2026-12-09T00:00', weather_code: code, cloud_cover: 12 },
  }
}

describe('WMO weather_code mapping (port plan §7.2)', () => {
  it('maps the full Open-Meteo code table onto the six study states', () => {
    const table: Array<[number, string]> = [
      [0, 'Clear'],
      [1, 'Clear'],
      [2, 'Cloud'],
      [3, 'Cloud'],
      [45, 'Fog'],
      [48, 'Fog'],
      [51, 'Rain'],
      [53, 'Rain'],
      [55, 'Rain'],
      [56, 'Rain'],
      [57, 'Rain'],
      [61, 'Rain'],
      [63, 'Rain'],
      [65, 'Rain'],
      [66, 'Rain'],
      [67, 'Rain'],
      [71, 'Snow'],
      [73, 'Snow'],
      [75, 'Snow'],
      [77, 'Snow'],
      [80, 'Rain'],
      [81, 'Rain'],
      [82, 'Rain'],
      [85, 'Snow'],
      [86, 'Snow'],
      [95, 'Storm'],
      [96, 'Storm'],
      [99, 'Storm'],
    ]
    for (const [code, state] of table) {
      expect(weatherFromCode(code), `code ${code}`).toBe(state)
    }
  })

  it('unknown, out-of-table and non-numeric codes fail soft to Clear', () => {
    for (const bad of [4, 44, 49, 68, 70, 83, 84, 87, 94, 100, -1, NaN]) {
      expect(weatherFromCode(bad), `code ${bad}`).toBe('Clear')
    }
    expect(weatherFromCode(undefined)).toBe('Clear')
    expect(weatherFromCode(null)).toBe('Clear')
    expect(weatherFromCode('61')).toBe('Clear')
  })
})

describe('the Open-Meteo request', () => {
  it('is the plan §7.2 URL: no key, current code + cloud cover, one day', () => {
    expect(skyWeatherUrl(37.0, -121.9)).toBe(
      'https://api.open-meteo.com/v1/forecast?latitude=37&longitude=-121.9' +
        '&current=weather_code,cloud_cover&forecast_days=1',
    )
  })
})

describe('cache', () => {
  it('round-trips a fetched state through storage', () => {
    saveCachedSkyWeather({ state: 'Rain', at: 1_000_000 })
    expect(loadCachedSkyWeather()).toEqual({ state: 'Rain', at: 1_000_000 })
    expect(localStorage.getItem(SKY_WEATHER_CACHE_KEY)).toContain('Rain')
  })

  it('is fresh inside the 15-minute TTL and stale outside it', () => {
    const at = 1_000_000
    const entry = { state: 'Snow' as const, at }
    expect(isFreshSkyWeather(entry, at)).toBe(true)
    expect(isFreshSkyWeather(entry, at + SKY_WEATHER_TTL_MS)).toBe(true)
    expect(isFreshSkyWeather(entry, at + SKY_WEATHER_TTL_MS + 1)).toBe(false)
    expect(isFreshSkyWeather(entry, at - 1)).toBe(false)
    expect(isFreshSkyWeather(null, at)).toBe(false)
  })

  it('malformed stored values read as no cache', () => {
    localStorage.setItem(SKY_WEATHER_CACHE_KEY, '{not json')
    expect(loadCachedSkyWeather()).toBeNull()
    localStorage.setItem(
      SKY_WEATHER_CACHE_KEY,
      JSON.stringify({ state: 'Hail', at: 5 }),
    )
    expect(loadCachedSkyWeather()).toBeNull()
    localStorage.setItem(
      SKY_WEATHER_CACHE_KEY,
      JSON.stringify({ state: 'Rain', at: 'soon' }),
    )
    expect(loadCachedSkyWeather()).toBeNull()
  })

  it('missing storage reads as no cache and saving never throws', () => {
    delete (globalThis as Record<string, unknown>).localStorage
    expect(loadCachedSkyWeather()).toBeNull()
    expect(() =>
      saveCachedSkyWeather({ state: 'Clear', at: 0 }),
    ).not.toThrow()
  })
})

describe('fetchSkyWeather — fixture payloads, fail-soft', () => {
  it('maps a good payload to its state', async () => {
    await expect(
      fetchSkyWeather({ fetchImpl: fixtureFetch(omPayload(61)) }),
    ).resolves.toBe('Rain')
    await expect(
      fetchSkyWeather({ fetchImpl: fixtureFetch(omPayload(95)) }),
    ).resolves.toBe('Storm')
    await expect(
      fetchSkyWeather({ fetchImpl: fixtureFetch(omPayload(0)) }),
    ).resolves.toBe('Clear')
  })

  it('asks the §7.2 URL for the D1 default location', async () => {
    const seen: string[] = []
    const spy: FetchLike = async (url) => {
      seen.push(url)
      return { ok: true, json: async () => omPayload(3) }
    }
    await fetchSkyWeather({ fetchImpl: spy })
    expect(seen).toEqual([skyWeatherUrl(37.0, -121.9)])
  })

  it('a network failure resolves null — the caller keeps its last state', async () => {
    const down: FetchLike = async () => {
      throw new Error('network down')
    }
    await expect(fetchSkyWeather({ fetchImpl: down })).resolves.toBeNull()
  })

  it('an HTTP error resolves null', async () => {
    const err: FetchLike = async () => ({
      ok: false,
      json: async () => ({}),
    })
    await expect(fetchSkyWeather({ fetchImpl: err })).resolves.toBeNull()
  })

  it('malformed payloads resolve null', async () => {
    await expect(
      fetchSkyWeather({ fetchImpl: fixtureFetch(null) }),
    ).resolves.toBeNull()
    await expect(
      fetchSkyWeather({ fetchImpl: fixtureFetch({}) }),
    ).resolves.toBeNull()
    await expect(
      fetchSkyWeather({ fetchImpl: fixtureFetch({ current: {} }) }),
    ).resolves.toBeNull()
    await expect(
      fetchSkyWeather({
        fetchImpl: fixtureFetch({ current: { weather_code: 'rain' } }),
      }),
    ).resolves.toBeNull()
    const badJson: FetchLike = async () => ({
      ok: true,
      json: async () => {
        throw new Error('not json')
      },
    })
    await expect(fetchSkyWeather({ fetchImpl: badJson })).resolves.toBeNull()
  })

  it('a hung request is cut by the timeout and resolves null', async () => {
    vi.useFakeTimers()
    try {
      const hung: FetchLike = (_url, init) =>
        new Promise((_resolve, reject) => {
          init?.signal?.addEventListener('abort', () =>
            reject(new Error('aborted')),
          )
        })
      const pending = fetchSkyWeather({ fetchImpl: hung, timeoutMs: 1000 })
      await vi.advanceTimersByTimeAsync(1001)
      await expect(pending).resolves.toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('with no fetch available at all it resolves null', async () => {
    const g = globalThis as Record<string, unknown>
    const real = g.fetch
    delete g.fetch
    try {
      await expect(fetchSkyWeather()).resolves.toBeNull()
    } finally {
      g.fetch = real
    }
  })
})
