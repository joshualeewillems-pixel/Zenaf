/**
 * Rumi's Garden — the fixture and staging logic (pure, no React).
 *
 * The Garden's planted works are the Living Garden Scene 1 frozen
 * fixture (garden-scene-1-key.json, seed 20261117): six of its nine
 * formations stand in the v8 plate's tilled soil as painted state
 * tokens, and five stones stand on the raked field. The fixture is
 * a fixture — it invents no store, resolves against no record, and
 * writes nothing. What a tap does here is stage, never settle
 * (tentative population, founder ruling 2026-11-25): the staged
 * thing rides Rumi's conversation through the turn context's
 * factual focus line (sheet_type + entity_type + entity_id — the
 * existing LiveContext fields), and the chat's staging chip shows
 * its name. The subject-carriage seam deliberately does NOT
 * resolve these ids: they are not Vision Execution records, so no
 * record block is composed — Rumi sees what stands staged, and
 * that is all the fixture claims.
 *
 * Placements are normalized to the v8 plate (941×1672) and were
 * fitted against the painting itself (pixel-class probes + a
 * viewed composite): works sit IN the soil furrows (upper-centre
 * and the whole right side), stones on the raked gravel (the whole
 * left), nothing on the paved path, the channel, or the bridge.
 */

export type GardenTokenKind = 'sprout' | 'growing' | 'settled' | 'resting' | 'potted'

export interface GardenWork {
  /** The Scene 1 fixture formation id. */
  id: string
  name: string
  kind: string
  /** The painted state token standing for the work. */
  token: GardenTokenKind
  /** Centre, normalized to the plate. */
  x: number
  y: number
  /** Token width as a fraction of the plate's width. */
  width: number
}

export interface GardenStone {
  id: string
  /** The staged name the chat chip carries. */
  label: string
  sprite: 'round' | 'angular' | 'chunk' | 'medium' | 'small'
  x: number
  y: number
  width: number
}

/**
 * The six planted works — Scene 1 formations whose states the
 * tokens speak: Winter client season grows; the Depot refit
 * programme stands settled with fruit; Rebuild the workshop
 * business grows; Tax paperwork 2026 is a sprout; Workshop refit
 * is still a draft, so it stands in its pot, not yet in the
 * ground; Spring market stall rests (the released work, pale
 * sage — resting, not dead).
 */
export const GARDEN_WORKS: GardenWork[] = [
  { id: 'B1', name: 'Winter client season', kind: 'project', token: 'growing', x: 0.47, y: 0.285, width: 0.105 },
  { id: 'X1', name: 'Depot refit programme', kind: 'project', token: 'settled', x: 0.78, y: 0.3, width: 0.13 },
  { id: 'C1', name: 'Rebuild the workshop business', kind: 'initiative', token: 'growing', x: 0.7, y: 0.42, width: 0.1 },
  { id: 'B3', name: 'Tax paperwork 2026', kind: 'project', token: 'sprout', x: 0.82, y: 0.6, width: 0.095 },
  { id: 'B2', name: 'Workshop refit', kind: 'project', token: 'potted', x: 0.68, y: 0.72, width: 0.1 },
  { id: 'R1', name: 'Spring market stall', kind: 'project', token: 'resting', x: 0.8, y: 0.86, width: 0.11 },
]

/** The five stones on the raked field — placed artifacts, not
 *  painted into the ground (the founder's standing Garden rule). */
export const GARDEN_STONES: GardenStone[] = [
  { id: 'stone-round', label: 'The round stone', sprite: 'round', x: 0.245, y: 0.395, width: 0.085 },
  { id: 'stone-angular', label: 'The angular stone', sprite: 'angular', x: 0.13, y: 0.58, width: 0.075 },
  { id: 'stone-chunk', label: 'The chunk stone', sprite: 'chunk', x: 0.27, y: 0.68, width: 0.09 },
  { id: 'stone-medium', label: 'The broad stone', sprite: 'medium', x: 0.11, y: 0.82, width: 0.1 },
  { id: 'stone-small', label: 'The small stone', sprite: 'small', x: 0.17, y: 0.9, width: 0.08 },
]

/**
 * The stream's centreline, normalized — read off the v8 channel
 * mask (its per-band centroids). The hit path follows it under
 * the bridge and out the bottom mouth.
 */
export const STREAM_CENTERLINE: Array<[number, number]> = [
  [0.7, 0.22],
  [0.689, 0.265],
  [0.696, 0.307],
  [0.607, 0.349],
  [0.554, 0.391],
  [0.562, 0.433],
  [0.507, 0.475],
  [0.531, 0.517],
  [0.583, 0.559],
  [0.573, 0.601],
  [0.5, 0.643],
  [0.433, 0.685],
  [0.427, 0.727],
  [0.485, 0.769],
  [0.538, 0.811],
  [0.567, 0.853],
  [0.55, 0.895],
  [0.507, 0.937],
  [0.51, 0.979],
]

export const STREAM_LABEL = 'The stream'

/* ------------------------------------------------------------------ */
/* The cover transform (founder correction, 2026-11-30)                */
/* ------------------------------------------------------------------ */

/** The v8 plate's own pixel size — every placement in this file
 *  is normalized to it. */
export const PLATE_W = 941
export const PLATE_H = 1672

/**
 * The composition's heart, read off the v8 plate: the pavilion
 * (top) and the bridge (mid-frame). The cover anchor keeps both
 * in frame on a tall phone viewport — the painting bleeds off
 * the screen's edges rather than sitting inside the frame like
 * a picture on a wall, but its heart is never cropped away.
 */
export const PAVILION_REGION = { x0: 0.08, y0: 0.05, x1: 0.56, y1: 0.36 }
export const BRIDGE_REGION = { x0: 0.27, y0: 0.43, x1: 0.73, y1: 0.57 }

/** The cover focal point: the centre of the pavilion∪bridge
 *  union, in normalized plate space. */
export const GARDEN_FOCAL = {
  x: (PAVILION_REGION.x0 + BRIDGE_REGION.x1) / 2,
  y: (PAVILION_REGION.y0 + BRIDGE_REGION.y1) / 2,
}

export interface GardenCoverTransform {
  /** Screen px per plate px (uniform — the painting never distorts). */
  scale: number
  /** Screen px of the plate's top-left corner (≤ 0 on the cropped axis). */
  offsetX: number
  offsetY: number
  /** The plate layer's size in screen px (≥ the viewport on both axes). */
  layerW: number
  layerH: number
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.min(hi, Math.max(lo, v))
}

/**
 * Scale the plate to COVER a viewport of `viewW`×`viewH` screen
 * px: the layer is at least as large as the viewport on both
 * axes (no margins, no visible plate boundary), and on the
 * cropped axis it is positioned so the focal point sits as
 * close to the viewport's centre as the cover allows. Every
 * layer placed in plate space — water, works, stones, the
 * stream hit-path — rides this same transform, so placements
 * stay registered to the painting at any viewport aspect.
 */
export function gardenCoverTransform(viewW: number, viewH: number): GardenCoverTransform {
  const scale = Math.max(viewW / PLATE_W, viewH / PLATE_H)
  const layerW = PLATE_W * scale
  const layerH = PLATE_H * scale
  const offsetX = clamp(viewW / 2 - GARDEN_FOCAL.x * layerW, viewW - layerW, 0)
  const offsetY = clamp(viewH / 2 - GARDEN_FOCAL.y * layerH, viewH - layerH, 0)
  return { scale, offsetX, offsetY, layerW, layerH }
}

/** A normalized plate point → screen px under the cover transform. */
export function platePointToScreen(
  t: GardenCoverTransform,
  nx: number,
  ny: number,
): [number, number] {
  return [t.offsetX + nx * t.layerW, t.offsetY + ny * t.layerH]
}

/* ------------------------------------------------------------------ */
/* The Living Sky backdrop (founder correction, 2026-11-30)            */
/* ------------------------------------------------------------------ */

/** The Living Sky world plate's own pixel size (pinned at the
 *  file level by gardenAssets.test.ts: 1024×1536). */
export const SKY_PLATE_W = 1024
export const SKY_PLATE_H = 1536

export interface SkyBackdropRect {
  /** Screen px of the displayed plate's top-left corner
   *  (≤ 0 on the cropped axis). */
  left: number
  top: number
  /** The displayed plate's size in screen px (≥ the viewport
   *  on both axes). */
  width: number
  height: number
}

/**
 * Where the sky plate actually lands when the scene renders it
 * as a full-bleed `object-cover` backdrop: scaled to cover the
 * viewport, centred on the cropped axis. The celestial layer
 * (GardenSky) is placed over exactly this rect, so the sun and
 * moon stand on the backdrop at the positions the Living Sky's
 * own astronomy gives them relative to the painting — the
 * Garden and the Tree show the same sky at the same moment.
 */
export function skyBackdropRect(viewW: number, viewH: number): SkyBackdropRect {
  const scale = Math.max(viewW / SKY_PLATE_W, viewH / SKY_PLATE_H)
  const width = SKY_PLATE_W * scale
  const height = SKY_PLATE_H * scale
  return { left: (viewW - width) / 2, top: (viewH - height) / 2, width, height }
}

export type GardenFocus =
  | { kind: 'work'; id: string }
  | { kind: 'stone'; id: string }
  | { kind: 'stream' }

export function focusLabel(focus: GardenFocus): string {
  if (focus.kind === 'stream') return STREAM_LABEL
  if (focus.kind === 'work') return GARDEN_WORKS.find((w) => w.id === focus.id)?.name ?? focus.id
  return GARDEN_STONES.find((s) => s.id === focus.id)?.label ?? focus.id
}

export function sameFocus(a: GardenFocus | null, b: GardenFocus | null): boolean {
  if (a === null || b === null) return a === b
  if (a.kind !== b.kind) return false
  if (a.kind === 'stream') return true
  return a.id === (b as { id: string }).id
}

/**
 * The turn context Rumi's conversation carries from the Garden:
 * the sheet, and — while a thing stands staged — the factual
 * focus through the existing LiveContext entity fields. The
 * fixture ids name fixture formations, never records; nothing
 * here asks the record to resolve them.
 */
export function gardenChatContext(focus: GardenFocus | null): Record<string, unknown> {
  const base: Record<string, unknown> = { sheet_type: 'rumi_garden' }
  if (!focus) return base
  if (focus.kind === 'stream') {
    return { ...base, entity_type: 'garden_feature', entity_id: 'stream' }
  }
  if (focus.kind === 'work') {
    return { ...base, entity_type: 'garden_work', entity_id: focus.id }
  }
  return { ...base, entity_type: 'garden_stone', entity_id: focus.id }
}

export const GARDEN_CONVERSATION_ID = 'rumi-garden:garden'
