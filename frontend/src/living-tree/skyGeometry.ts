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
