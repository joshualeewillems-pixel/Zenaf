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
 *   the world). It was regenerated from the shipped painting's
 *   own alpha contour — the mask ended where the painting's
 *   ridge ends, so the wash and the celestial group paint true
 *   sky only. EXTENDED the same day (founder directive — cut
 *   more of the cream behind the tree): the painting's matte now
 *   also opens the cream scroll-parchment behind and between
 *   the branches and trunk, and the path is regenerated from
 *   the painting's FULL transparency (world-scroll.webp alpha
 *   < 128 on the 400×660 scene grid, chained as boundary-edge
 *   loops — the ridge sky loop plus every behind-tree pocket,
 *   Douglas-Peucker ε=0.7 for the sky loop, 0.9 for pockets;
 *   raster agreement with the asset's alpha 99.6%). The mask is
 *   now exactly the painting's transparency: the wash (re-scoped
 *   to the top band) still pools at the ridge under it. SCROLL2
 *   FIX (2026-12-11): the celestial group no longer rides inside
 *   this mask above the painting — it sits below the painting,
 *   unmasked, and the painting's own alpha occludes the sun,
 *   moon and stars (the mask above the paint admitted the disc
 *   in front of the foliage through the pockets). The path's two
 *   remaining jobs: scoping the wash to the sky, and — inverted,
 *   as lsky-world-mask — scoping the over-painting grade pass
 *   to the painting's opaque region. SCROLL3 (2026-12-11, the
 *   zoom-crash fix): the world grade pass no longer uses the
 *   inverted vector mask — it runs as HTML divs under a raster
 *   mask derived from the same alpha (world-grade-mask.webp,
 *   frame coordinates; LivingSkyScene.tsx) — so this path's one
 *   remaining job is scoping the wash. The path itself is
 *   REGENERATED from the painting's alpha after the painted
 *   static leaves were cut from the asset (the founder wanted
 *   the animated leaves back and the painted ones gone): same
 *   derivation as above — alpha < 128 on the 400×660 scene
 *   grid, boundary-edge loops, loops enclosing fewer than 8
 *   grid cells dropped (the matte's parchment specks), ε=0.7
 *   for the sky loop, 0.9 for pockets; 30 loops, 636 points,
 *   raster agreement 99.46%.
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

/** The painting's transparency as boundary loops (evenodd fill):
 *  the ridge sky plus the behind-tree pockets, 400×660 units. */
export const SKY_PATH_D: string = (skyPathJson as { d: string }).d
