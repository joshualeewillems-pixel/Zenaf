/**
 * Warming the whole house (founder, 2026-11-28 — the
 * seat-wide preload): while the visitor stands at the
 * Living Tree, every seat world's imagery warms in the
 * background, one world at a time so the connection is
 * never flooded. By the time a door is opened its world is
 * usually already warm and the door never shows; the
 * door's gate (components/SeatGate) remains the guarantee
 * for a visitor who arrives faster than the warming.
 *
 * Severine's Bench needs no warming: it paints everything
 * with code and owns no raster imagery. Rumi's Garden and
 * Lucian's Workshop (both 2026-11-30) warm with the rest.
 */
import { palacePreloader } from './living-palace/palacePreload'
import { boardPreloader } from './campaign-board/boardPreload'
import { atelierPreloader } from './aria-atelier/atelierPreload'
import { scrollPreloader } from './jynx-scroll/scrollPreload'
import { gardenPreloader } from './garden/gardenPreload'
import { workshopPreloader } from './lucian-workshop/workshopPreload'

let started = false

/** Begin the background warming. Idempotent per session. */
export function warmAllSeatWorlds(): void {
  if (started) return
  started = true
  void (async () => {
    await palacePreloader.preload().catch(() => undefined)
    await boardPreloader.preload().catch(() => undefined)
    await atelierPreloader.preload().catch(() => undefined)
    await scrollPreloader.preload().catch(() => undefined)
    await gardenPreloader.preload().catch(() => undefined)
    await workshopPreloader.preload().catch(() => undefined)
  })()
}
