/**
 * Living Sky — static sky data (port of the study's injected data).
 *
 * Copied verbatim from `rendering-test-assets/world-sky/`:
 * - `sky-data/stars.json` — d3-celestial bright-star catalogue,
 *   mag ≤ 3.5, 288 stars as [raDeg, decDeg, mag] (BSD-3-Clause,
 *   © Olaf Frohn; underlying data: Yale Bright Star Catalogue).
 * - `sky-data/lines.json` — constellation figures as chains of
 *   [raDeg, decDeg] points (same source).
 * - `sky-data/sky-path.json` — the sky region as a VECTOR path.
 *   Settled law from the founder's on-device find: no raster image
 *   ever sits inside a mask or clipPath (WKWebView painted a "?"
 *   glyph inside the sun when a mask held a PNG). DERIVATION
 *   (2026-12-11, live-expression fix): the path is no longer the
 *   study plate's traced silhouette (that boundary reached y=242,
 *   deep into the painting's canopy, and let the dawn wash veil
 *   the world). It is regenerated from the shipped painting's own
 *   alpha contour (world-scroll.webp: first alpha≥128 row per
 *   column, median-smoothed, lifted 1.2 units, Douglas-Peucker
 *   ε=0.7, in the painting's placed scene coordinates) — the mask
 *   now ends where the painting's ridge ends, so the wash and the
 *   celestial group paint true sky only.
 *
 * The sun's clock track is NOT stored data: it is sampled from
 * `sunArcPos` in astro.ts, the same function the study page samples
 * (the study's sun-track.json is a cache of those samples).
 */
import starsJson from './sky-data/stars.json'
import linesJson from './sky-data/lines.json'
import skyPathJson from './sky-data/sky-path.json'

/** [raDeg, decDeg, magnitude] per star. */
export type StarDatum = readonly [number, number, number]

export const STARS: StarDatum[] = starsJson as unknown as StarDatum[]

/** Constellation figures: chains of [raDeg, decDeg] points. */
export const LINES: ReadonlyArray<ReadonlyArray<readonly [number, number]>> =
  linesJson as unknown as ReadonlyArray<ReadonlyArray<readonly [number, number]>>

/** Mountain silhouette path (evenodd fill), 400×660 scene units. */
export const SKY_PATH_D: string = (skyPathJson as { d: string }).d
