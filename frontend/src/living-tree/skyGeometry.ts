/**
 * Living Sky — painted-scene geometry: the hit-overlay table.
 *
 * DERIVATION (reproduced by script, not hand-copied — port plan §11):
 * medallion centres are `medallions[]` + `disc` in
 * `rendering-test-assets/derived/r5-render-signify-eyegold.json`
 * (R9c model units, medallion r 30, YOU disc r 34). Layer-frame px =
 * model × 2 (the 800×1320 painted-layer frame); scene units =
 * (placement + S × layerPx) / 2 with `painted-placement.json`
 * (S = 0.846917, tx = 61.233, ty = 202.069). Re-deriving all 15
 * centres reproduces port plan §5's table within ±0.05 scene units.
 * Painted disc radii in scene units: medallions 0.846917 × 60 / 2 =
 * 25.4; YOU 0.846917 × 68 / 2 = 28.8. The hit radius is 30 scene
 * units (≈ 61 px diameter at the card's rendered width — above the
 * 44 px tap minimum).
 *
 * The paintstack CSS transform is the study's own: percentages of
 * the scene box (400×660), origin 0 0.
 *
 * v3 PAINTING (2026-12-10): the layers were repainted from the
 * founder's v3 sprites and the centres below re-measured against
 * the new painting — seat anchors are the tree sprite's hue-cluster
 * centroids (green left = mentor, red = champion, amber = guardian,
 * purple top-centre = maverick, blue = ambassador, lavender right =
 * conductor, wisteria lower-right = skeptic; conductor/skeptic
 * nudged within their clusters until the discs clear), YOU sits on
 * the trunk's stream knot, and the agents stand at the painted
 * places: Logic at the Strategy Board, Hands at the Bonsai trellis
 * plaque, Voice at the Rotunda plaque, Eye at the Well, Heart in
 * the Bamboo Garden, Ear at the Tea table, Compass at the Scrolls
 * stall plaque. Radii are unchanged. The labelled anchor-check
 * composite is recorded in the build report
 * (landing-imagery-v3-report-2026-12-10).
 *
 * AMENDMENT (2026-12-10, founder ruling): the scene's base is now
 * the founder's painting itself with its sky removed along the
 * mountain-ridge contour (see LivingSkyScene), and the seven seat
 * anchors were re-measured onto it under the founder's condition
 * that the seats remain an EQUIDISTANT ARC of the same character as
 * before: a circle of radius 162.6 about (204.8, 307.2), span
 * 148.5°, the discs equally spaced 24.75° (70.2 units of arc)
 * apart, fitted jointly to the painting's seven hue-cluster
 * centroids as placed. Residuals to the centroids run 2.1–23.3
 * units and every disc centre lands on its own cluster's foliage.
 * YOU and all seven place nodes are exactly where they were — the
 * founder has the roots under consideration and no root treatment
 * is made here. The baked glow pair was re-seated onto these
 * anchors (same fields, same profile, re-centred).
 *
 * BOTTOM LINE (2026-12-10, founder ruling 21:18 PT): the root
 * circles are taken out — the seven place nodes no longer sit at
 * their ground positions in the painting. Their logos stand in
 * one line across the bottom of the scene, just above the
 * painting's bottom scroll roller, at 0.625× their root-disc size
 * (disc 25.4 → 15.9, hit 30 → 18.8), evenly spaced on the
 * (i + ½)·400/7 grid, in the painting's own left-to-right place
 * order: Bonsai, Strategy Board, Rotunda, Well, Bamboo Garden,
 * Tea & Kintsugi, Scrolls. The line's centre is y = 604: the
 * roller's highest paint (its end-knob tops, source row ≈1585)
 * sits at scene y ≈ 623.9 and the cylinder's top at ≈ 628.6, so
 * the discs' lower edge (619.9) clears the roller by ~4 units and
 * the line stays inside the frame. The places' labels are the
 * founder's quality words, not names (same ruling): strategy,
 * discernment, security, coordinating, growth, relationships,
 * creativity. Rotunda's "security" is the founder's own word,
 * OVERRIDING the record's "architecture" (the Guardian's domain
 * in jurisdictions.py) — his word stands. Seat circles, their
 * arc, YOU, and the glow pair are untouched by this ruling.
 *
 * PLAQUES LETTERED (2026-12-11, founder directive): the painting's
 * seven places each carry a painted cartouche plaque; the founder
 * ruled the plaques themselves be lettered with the same quality
 * words — an additional, visible, working expression of the
 * places (the bottom line stands). PLAQUE_LABELS below is
 * measured on the placed painting (see its own note).
 */

export const PAINTSTACK_TRANSFORM = 'translate(7.65%, 15.31%) scale(0.8469)'

/**
 * The world plate's rect in sky-scene units (the 400×660 space
 * `astro.stateAt` positions the sun and moon in): the plate
 * image (1024×1536, aspect 2:3) is placed wider than the scene
 * and cropped on the left/right, its full height spanning
 * 783.9 units. LivingSkyScene paints the plate here; any other
 * surface that stands the same sky behind a different frame
 * (Rumi's Garden) maps this rect onto its own backdrop so the
 * celestial bodies keep the positions the astronomy gives
 * them — one geometry, no forked constants.
 */
export const SKY_PLATE_RECT = { x: -61.3, y: 0, w: 522.6, h: 783.9 }

export interface SkyHitNode {
  /** Production datum id — the exact id `onTap` has always received. */
  id: string
  /** Accessible name for the tap group (datum names, as on the old tree). */
  name: string
  /** Archetype id for seat nodes — the badge lookup key. */
  archetypeId?: string
  x: number
  y: number
  /** Painted disc radius (scene units): badge offsets + YOU photo size. */
  discR: number
  /** Tap-target radius (scene units). */
  hitR: number
}

const SEAT_R = 25.4
const YOU_R = 28.8
const HIT_R = 30
/** Bottom-line place logos: 0.625× the root-disc size (founder
 *  ruling 2026-12-10) — disc 25.4 → 15.9, hit 30 → 18.8. */
const PLACE_R = 15.9
const PLACE_HIT_R = 18.8
/** The bottom line's centre height (see the header note). */
const PLACE_LINE_Y = 604

export const HIT_NODES: SkyHitNode[] = [
  { id: 'arch-mentor', name: 'Mentor', archetypeId: 'mentor', x: 49.9, y: 257.6, discR: SEAT_R, hitR: HIT_R },
  { id: 'arch-champion', name: 'Champion', archetypeId: 'champion', x: 84.9, y: 197.3, discR: SEAT_R, hitR: HIT_R },
  { id: 'arch-guardian', name: 'Guardian', archetypeId: 'guardian', x: 141.9, y: 157.2, discR: SEAT_R, hitR: HIT_R },
  { id: 'arch-maverick', name: 'Maverick', archetypeId: 'maverick', x: 210.5, y: 144.7, discR: SEAT_R, hitR: HIT_R },
  { id: 'arch-ambassador', name: 'Ambassador', archetypeId: 'ambassador', x: 278.0, y: 161.9, discR: SEAT_R, hitR: HIT_R },
  { id: 'arch-conductor', name: 'Conductor', archetypeId: 'conductor', x: 332.1, y: 205.9, discR: SEAT_R, hitR: HIT_R },
  { id: 'arch-skeptic', name: 'Skeptic', archetypeId: 'skeptic', x: 362.8, y: 268.5, discR: SEAT_R, hitR: HIT_R },
  { id: 'you', name: 'You', x: 198.1, y: 246.0, discR: YOU_R, hitR: HIT_R },
  { id: 'agent-number', name: 'strategy', x: 85.7, y: PLACE_LINE_Y, discR: PLACE_R, hitR: PLACE_HIT_R },
  { id: 'agent-body', name: 'discernment', x: 28.6, y: PLACE_LINE_Y, discR: PLACE_R, hitR: PLACE_HIT_R },
  { id: 'agent-word', name: 'security', x: 142.9, y: PLACE_LINE_Y, discR: PLACE_R, hitR: PLACE_HIT_R },
  { id: 'agent-image', name: 'coordinating', x: 200, y: PLACE_LINE_Y, discR: PLACE_R, hitR: PLACE_HIT_R },
  { id: 'agent-people', name: 'growth', x: 257.1, y: PLACE_LINE_Y, discR: PLACE_R, hitR: PLACE_HIT_R },
  { id: 'agent-sound', name: 'relationships', x: 314.3, y: PLACE_LINE_Y, discR: PLACE_R, hitR: PLACE_HIT_R },
  { id: 'agent-self', name: 'creativity', x: 371.4, y: PLACE_LINE_Y, discR: PLACE_R, hitR: PLACE_HIT_R },
]

export interface PlaqueLabel {
  /** The place node id — the same id (and destination) the
   *  bottom-line logo dispatches. */
  nodeId: string
  /** The founder's quality word, lettered on the plaque. */
  word: string
  /** INNER cartouche centre, scene units — the word is centred
   *  here, on the pale panel inside the painted outline. */
  x: number
  y: number
  /** Inner panel width/height, scene units. */
  iw: number
  ih: number
  /** Tap-box width/height (the outer cartouche, outline
   *  included), centred on the same centre. */
  w: number
  h: number
  /** Lettering size (0.52 × the inner panel height). */
  fontSize: number
  /** The word's fitted length (88% of the INNER panel width, so
   *  the word keeps margin from the outline on both sides),
   *  applied with SVG textLength. */
  textW: number
  /** Tap-target height (the tap box, at least 26 units). */
  hitH: number
}

/**
 * The seven plaques, RE-MEASURED 2026-12-11 (scroll2 fix): the
 * first build fitted the words to OUTER border boxes that were
 * themselves mis-measured (the board's box sat ~15 units left of
 * its cartouche; the well's and tea's boxes were ~30 px too
 * narrow) — the founder's screenshot showed words overflowing
 * edges and riding over outlines. Each cartouche's INNER panel
 * (the pale field the word must live in) is now measured by
 * flood fill on the placed painting: the connected non-dark
 * region inside the dark outline, verified visually per plaque.
 * Inner panels (source px): bonsai (102–238, 925–973), rotunda
 * (391–544, 957–1010), scrolls (737–874, 947–996), board
 * (105–226, 1166–1216), bamboo (746–898, 1150–1204), well
 * (364–540, 1435–1495), tea (685–860, 1454–1514); converted by
 * the painting's scene mapping (sx = px × 0.42508,
 * sy = py × 0.42508 − 49.88). The tap box adds the outline
 * (≈4.3 units) around the panel.
 */
export const PLAQUE_LABELS: PlaqueLabel[] = [
  { nodeId: 'agent-body', word: 'discernment', x: 72.3, y: 353.5, iw: 57.8, ih: 20.4, w: 62.1, h: 24.7, fontSize: 10.6, textW: 50.9, hitH: 26 },
  { nodeId: 'agent-word', word: 'security', x: 198.7, y: 368.2, iw: 65.0, ih: 22.5, w: 69.3, h: 26.8, fontSize: 11.7, textW: 57.2, hitH: 26.8 },
  { nodeId: 'agent-self', word: 'creativity', x: 342.4, y: 363.1, iw: 58.2, ih: 20.8, w: 62.5, h: 25.1, fontSize: 10.8, textW: 51.2, hitH: 26 },
  { nodeId: 'agent-number', word: 'strategy', x: 70.3, y: 456.4, iw: 51.4, ih: 21.3, w: 55.7, h: 25.6, fontSize: 11.1, textW: 45.2, hitH: 26 },
  { nodeId: 'agent-people', word: 'growth', x: 349.4, y: 450.5, iw: 64.6, ih: 23.0, w: 68.9, h: 27.3, fontSize: 12.0, textW: 56.8, hitH: 27.3 },
  { nodeId: 'agent-image', word: 'coordinating', x: 192.1, y: 572.9, iw: 74.8, ih: 25.5, w: 79.1, h: 29.8, fontSize: 13.3, textW: 65.8, hitH: 29.8 },
  { nodeId: 'agent-sound', word: 'relationships', x: 328.4, y: 580.9, iw: 74.4, ih: 25.5, w: 78.7, h: 29.8, fontSize: 13.3, textW: 65.5, hitH: 29.8 },
]

export interface StructureRegion {
  /** The place node id — the same id its logo and plaque dispatch. */
  nodeId: string
  /** The painted structure's bounds, scene units (top-left + size). */
  x: number
  y: number
  w: number
  h: number
}

/**
 * The painted structures' tap regions (founder ruling, 2026-12-11:
 * on the landing scroll the LOGOS open conversations; the
 * STRUCTURES and their plaques open the places' interfaces).
 * Measured on the placed painting against a 25-unit grid overlay
 * of the rendered scene: the bonsai bench under its wisteria
 * trellis, the rotunda (dome top y≈325 to the steps' base), the
 * scroll stall under its purple canopy, the strategy board under
 * its red canopy, the bamboo grove, the well (spout + basin), the
 * tea table. The regions render FIRST in the hit overlay, so the
 * node discs and the plaques — rendered after — win every overlap
 * (the #664 rule: a logo sitting on its structure keeps its own
 * tap; each plaque claims its own rect). The gaps between
 * structures (sand garden, paths, the bridge) stay inert, as
 * before. Bounds stop above the bottom line (logos' hit circles
 * reach y≈585) and below the seat discs (lowest hit edge y≈299).
 */
export const STRUCTURE_REGIONS: StructureRegion[] = [
  { nodeId: 'agent-body', x: 5, y: 325, w: 120, h: 120 },
  { nodeId: 'agent-word', x: 145, y: 325, w: 115, h: 155 },
  { nodeId: 'agent-self', x: 265, y: 330, w: 133, h: 120 },
  { nodeId: 'agent-number', x: 5, y: 425, w: 130, h: 125 },
  { nodeId: 'agent-people', x: 240, y: 410, w: 125, h: 135 },
  { nodeId: 'agent-image', x: 130, y: 490, w: 135, h: 100 },
  { nodeId: 'agent-sound', x: 262, y: 535, w: 133, h: 57 },
]
