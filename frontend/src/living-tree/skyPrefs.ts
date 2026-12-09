/**
 * skyPrefs.ts — the Living Sky study toggles as production
 * preferences (port plan §8 Increment 3, §10 D4).
 *
 * The study page carried four toggles; Increment 1 shipped the
 * scene with their defaults baked in (Ensō turns ON, Clock ticks
 * ON, Constellation lines OFF, Wide sky OFF) and no UI. Here they
 * become real preferences: persisted in localStorage, read by the
 * scene at mount, written by the toggle row in the YOU sheet's
 * tree options (beside the council-depth stats block, per D4).
 *
 * Also housed here: the reduced-motion hook Increment 3 uses to
 * still the scene's two continuous animations (the glow pulse and
 * the ensō creep) for visitors who ask their OS for less motion.
 */
import { useCallback, useEffect, useState } from 'react'

export interface SkyPrefs {
  /** The ensō rings turn (−6°/min sun, +6°/min moon). Study default ON. */
  turns: boolean
  /** The sun/moon clock tracks, stations and the XII. Study default ON. */
  ticks: boolean
  /** Constellation figures over the night star field. Study default OFF. */
  lines: boolean
  /** The Wide sky fisheye azimuth projection. Study default OFF. */
  wide: boolean
}

export const SKY_PREFS_DEFAULTS: SkyPrefs = {
  turns: true,
  ticks: true,
  lines: false,
  wide: false,
}

export const SKY_PREFS_STORAGE_KEY = 'zenaf-living-sky-prefs'

/** Read the persisted prefs, merged over the study defaults. Any
 *  storage failure or malformed value falls back to the defaults —
 *  a preference must never break the home view. */
export function loadSkyPrefs(): SkyPrefs {
  try {
    if (typeof localStorage === 'undefined') return { ...SKY_PREFS_DEFAULTS }
    const raw = localStorage.getItem(SKY_PREFS_STORAGE_KEY)
    if (!raw) return { ...SKY_PREFS_DEFAULTS }
    const parsed = JSON.parse(raw) as Partial<Record<keyof SkyPrefs, unknown>>
    const out = { ...SKY_PREFS_DEFAULTS }
    for (const k of Object.keys(SKY_PREFS_DEFAULTS) as Array<keyof SkyPrefs>) {
      if (typeof parsed[k] === 'boolean') out[k] = parsed[k] as boolean
    }
    return out
  } catch {
    return { ...SKY_PREFS_DEFAULTS }
  }
}

export function saveSkyPrefs(prefs: SkyPrefs): void {
  try {
    if (typeof localStorage === 'undefined') return
    localStorage.setItem(SKY_PREFS_STORAGE_KEY, JSON.stringify(prefs))
  } catch {
    /* storage full/blocked — the in-memory prefs still apply */
  }
}

/** The prefs as React state: initialised from storage, every patch
 *  persisted. One hook, owned by LivingTreeView, shared by the
 *  scene (rendering) and the YOU sheet's toggle row (writing). */
export function useSkyPrefs(): [SkyPrefs, (patch: Partial<SkyPrefs>) => void] {
  const [prefs, setPrefs] = useState<SkyPrefs>(() => loadSkyPrefs())
  const patch = useCallback((p: Partial<SkyPrefs>) => {
    setPrefs((prev) => {
      const next = { ...prev, ...p }
      saveSkyPrefs(next)
      return next
    })
  }, [])
  return [prefs, patch]
}

const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)'

/** Live `prefers-reduced-motion` state. False wherever matchMedia
 *  is unavailable (jsdom, older engines) — the scene then animates
 *  as it always has. */
export function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState<boolean>(() => {
    try {
      return (
        typeof window !== 'undefined' &&
        typeof window.matchMedia === 'function' &&
        window.matchMedia(REDUCED_MOTION_QUERY).matches
      )
    } catch {
      return false
    }
  })
  useEffect(() => {
    let mql: MediaQueryList | null = null
    try {
      if (typeof window === 'undefined' || typeof window.matchMedia !== 'function')
        return
      mql = window.matchMedia(REDUCED_MOTION_QUERY)
    } catch {
      return
    }
    const onChange = (e: MediaQueryListEvent) => setReduced(e.matches)
    setReduced(mql.matches)
    mql.addEventListener('change', onChange)
    return () => mql?.removeEventListener('change', onChange)
  }, [])
  return reduced
}
