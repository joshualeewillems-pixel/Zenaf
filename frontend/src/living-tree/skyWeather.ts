/**
 * skyWeather.ts — live weather for the Living Sky (port plan §7.2,
 * §8 Increment 2, §10 D1/D5).
 *
 * The study's weather was a hand toggle; production wiring is one
 * client-side fetch to Open-Meteo — no API key, no backend, no
 * account — for the plan's D1 default location (Aptos 37.0, −121.9;
 * the viewer's local clock already governs the sun and moon). The
 * WMO `weather_code` maps onto the study's six states; the scene
 * already carries every visual for them.
 *
 * Fail-soft is the whole design: the last good state is cached in
 * localStorage for 15 minutes and served while fresh; a fetch runs
 * on mount and every 15 minutes after; ANY failure — network error,
 * timeout, malformed payload, unknown code — leaves the freshest
 * good state in place, and when nothing fresh exists the sky is
 * Clear. The sky must never break because a weather call failed.
 *
 * Thunder is NOT ported (D5): the Storm state is visual lightning
 * only, exactly as the plan decided.
 */
import { useEffect, useState } from 'react'
import { APTOS_LAT, APTOS_LON } from './astro'

/** The study's six weather states (gen-page.py's WEATHER buttons). */
export type SkyWeatherState =
  | 'Clear'
  | 'Cloud'
  | 'Fog'
  | 'Rain'
  | 'Storm'
  | 'Snow'

export const SKY_WEATHER_STATES: readonly SkyWeatherState[] = [
  'Clear',
  'Cloud',
  'Fog',
  'Rain',
  'Storm',
  'Snow',
]

export const SKY_WEATHER_CACHE_KEY = 'zenaf-living-sky-weather'

/** One fetch on mount + every 15 min; a cached state is served
 *  only while younger than this (port plan §7.2). */
export const SKY_WEATHER_TTL_MS = 15 * 60 * 1000

/** A weather call that has not answered in 8 s is a failed call —
 *  the sky keeps its last good state rather than waiting on it. */
export const SKY_WEATHER_TIMEOUT_MS = 8000

/**
 * WMO weather_code → the study's six states (port plan §7.2):
 * 0–1 Clear; 2–3 Cloud; 45/48 Fog; 51–67, 80–82 Rain;
 * 71–77, 85/86 Snow; 95–99 Storm. Anything outside the table
 * (unknown or future codes, non-numbers) fails soft to Clear.
 */
export function weatherFromCode(code: unknown): SkyWeatherState {
  if (typeof code !== 'number' || !Number.isFinite(code)) return 'Clear'
  if (code <= 1) return 'Clear'
  if (code <= 3) return 'Cloud'
  if (code === 45 || code === 48) return 'Fog'
  if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) return 'Rain'
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return 'Snow'
  if (code >= 95 && code <= 99) return 'Storm'
  return 'Clear'
}

/** The Open-Meteo request (plan §7.2, verbatim shape): current
 *  weather_code + cloud_cover, one forecast day, no key. */
export function skyWeatherUrl(lat: number, lon: number): string {
  return (
    'https://api.open-meteo.com/v1/forecast' +
    `?latitude=${lat}&longitude=${lon}` +
    '&current=weather_code,cloud_cover&forecast_days=1'
  )
}

export interface CachedSkyWeather {
  state: SkyWeatherState
  /** Epoch ms at which the state was fetched. */
  at: number
}

function isSkyWeatherState(v: unknown): v is SkyWeatherState {
  return (
    typeof v === 'string' &&
    (SKY_WEATHER_STATES as readonly string[]).includes(v)
  )
}

/** Read the cached state, fresh or stale — freshness is the
 *  caller's judgement (`isFreshSkyWeather`). Malformed or missing
 *  storage reads as no cache. */
export function loadCachedSkyWeather(): CachedSkyWeather | null {
  try {
    if (typeof localStorage === 'undefined') return null
    const raw = localStorage.getItem(SKY_WEATHER_CACHE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as { state?: unknown; at?: unknown }
    if (!isSkyWeatherState(parsed.state)) return null
    if (typeof parsed.at !== 'number' || !Number.isFinite(parsed.at)) return null
    return { state: parsed.state, at: parsed.at }
  } catch {
    return null
  }
}

export function saveCachedSkyWeather(entry: CachedSkyWeather): void {
  try {
    if (typeof localStorage === 'undefined') return
    localStorage.setItem(SKY_WEATHER_CACHE_KEY, JSON.stringify(entry))
  } catch {
    /* storage full/blocked — the in-memory state still applies */
  }
}

/** A cached state is servable for the TTL after it was fetched —
 *  and never before it was fetched (a skewed clock must not mint
 *  freshness). */
export function isFreshSkyWeather(
  entry: CachedSkyWeather | null,
  nowMs: number,
): entry is CachedSkyWeather {
  return entry !== null && nowMs >= entry.at && nowMs - entry.at <= SKY_WEATHER_TTL_MS
}

export type FetchLike = (
  url: string,
  init?: { signal?: AbortSignal },
) => Promise<{ ok?: boolean; json: () => Promise<unknown> }>

/**
 * One weather fetch, fully fail-soft: resolves the mapped state on
 * a good answer, or null on ANY failure (network, timeout, HTTP
 * error, malformed payload). Never rejects. `fetchImpl` and `now`
 * are injectable so tests drive it with fixture payloads — no live
 * network in tests.
 */
export async function fetchSkyWeather(opts?: {
  fetchImpl?: FetchLike
  lat?: number
  lon?: number
  timeoutMs?: number
}): Promise<SkyWeatherState | null> {
  const fetchImpl =
    opts?.fetchImpl ??
    (typeof fetch === 'function' ? (fetch as unknown as FetchLike) : null)
  if (!fetchImpl) return null
  const lat = opts?.lat ?? APTOS_LAT
  const lon = opts?.lon ?? APTOS_LON
  const timeoutMs = opts?.timeoutMs ?? SKY_WEATHER_TIMEOUT_MS
  let timer: ReturnType<typeof setTimeout> | null = null
  try {
    const ctl =
      typeof AbortController === 'function' ? new AbortController() : null
    if (ctl) {
      timer = setTimeout(() => ctl.abort(), timeoutMs)
    }
    const res = await fetchImpl(skyWeatherUrl(lat, lon), {
      signal: ctl?.signal,
    })
    if (res && res.ok === false) return null
    const data = (await res.json()) as {
      current?: { weather_code?: unknown }
    } | null
    const code = data?.current?.weather_code
    if (typeof code !== 'number') return null
    return weatherFromCode(code)
  } catch {
    return null
  } finally {
    if (timer !== null) clearTimeout(timer)
  }
}

/**
 * The scene's weather input: the freshest good state, refreshed on
 * mount and every TTL. Initialised from a fresh cache entry (so a
 * revisit paints the weather at once), else Clear; a failed refresh
 * keeps the last good state while it is still fresh and falls back
 * to Clear once it goes stale — the fail-soft ladder of §7.2.
 */
export function useSkyWeather(): SkyWeatherState {
  const [entry, setEntry] = useState<CachedSkyWeather | null>(() => {
    const cached = loadCachedSkyWeather()
    return isFreshSkyWeather(cached, Date.now()) ? cached : null
  })
  /* A clock tick whose only job is to re-run the freshness check
   * below as time passes, so a state whose refresh keeps failing
   * ages out to Clear instead of lingering past its TTL. */
  const [, setNowTick] = useState(0)

  useEffect(() => {
    /* Under test the hook stays inert: the scene's weather is
     * prop-driven there, and no test makes a live network call. */
    if (import.meta.env.MODE === 'test') return
    let alive = true
    const refresh = async () => {
      const state = await fetchSkyWeather()
      if (!alive) return
      if (state !== null) {
        const next = { state, at: Date.now() }
        saveCachedSkyWeather(next)
        setEntry(next)
      }
      setNowTick((t) => t + 1)
    }
    void refresh()
    const id = setInterval(() => {
      void refresh()
    }, SKY_WEATHER_TTL_MS)
    return () => {
      alive = false
      clearInterval(id)
    }
  }, [])

  return isFreshSkyWeather(entry, Date.now()) ? entry.state : 'Clear'
}
