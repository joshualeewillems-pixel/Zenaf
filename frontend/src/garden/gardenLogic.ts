/**
 * Rumi's Garden — the live layout logic (pure, no React).
 *
 * The Garden stands the visitor's REAL Vision Execution record
 * on the founder's v8 plate — every initiative, project and
 * task, nothing selected, nothing dropped (founder ruling,
 * 2026-11-30: "that's the whole point of the garden is to show
 * everything"). The read is the Vision Map's own pipeline —
 * `fetchVisionMapEntities` + `buildLiveVisionMapGraph` in cairn
 * mode, the same projection the Bench, Palace, Scroll and Map
 * render — and this module turns that projection into two
 * grounds on the one painting:
 *
 *  · THE SOIL (the tilled right bank and the upper-centre
 *    patch) carries the hierarchy in vegetation grammar
 *    (founder ruling, 2026-11-30): an initiative is a LARGE
 *    TREE, a project a SMALL BUSH, a task a BAMBOO STALK — the
 *    upright cane, not a shoot. A stalk's height encodes how
 *    much the visitor has interacted with the task: the volume
 *    measure is the number of seats whose steward readings
 *    touch the task, read through the Bench's foliage endpoint
 *    — the narrative store's evidence linkage (thread_evidence
 *    rows naming the record, `entity_ref = "task:<id>"` /
 *    `ve_entity` evidence) distilled from the visitor's
 *    conversations. More held readings → a taller cane; an
 *    untouched task stands short. The mapping is bounded,
 *    deterministic and monotonic (stalkHeightScale).
 *
 *  · THE SAND (the raked left field) is the stone court of the
 *    accepted object model (B1 reconciliation §3.1): the same
 *    projection in the Map's stone grammar — a single stone
 *    for an initiative and for a project standing alone, and a
 *    CAIRN — a visible stack of stones, the project at its
 *    base — for every project group the Map collapses (≥2
 *    linked members). A cairn is tended whole: tapping it
 *    stages its project; every member remains individually
 *    tappable on the soil as bush and stalks, so no entity
 *    exists only inside a pile.
 *
 * Ideas stand on neither ground: the object model gives them
 * no garden form (they are the Map's seeds), and persons /
 * assets are excluded as stones by the Increment 1 rulings.
 * Tasks whose project is absent from the record stand as loose
 * stalks in the last soil cluster; on the court they are absent,
 * exactly as the Map drops them.
 *
 * What a tap does is stage, never settle (tentative population,
 * founder ruling 2026-11-25): the staged thing rides Rumi's
 * conversation through the turn context's factual focus line
 * (sheet_type + entity_type + entity_id — the existing
 * LiveContext fields, the Campaign Board's own pattern), and the
 * chat's staging chip shows its name and status. Project and
 * task focuses ground Rumi through the existing subject
 * carriage (Increment-1 prep §1(b)); an initiative focus rides
 * the same fields as context, as the Board's does.
 *
 * Placements are normalized to the v8 plate (941×1672). The
 * grounds are fitted to the painting (pixel-read against the
 * plate: soil right of the channel and in the upper-centre
 * patch, sand left of it, nothing on the paved path, the
 * channel, the bridge or the pavilion) and to the phone-visible
 * window of the cover transform — at 390×844 the cover shows
 * plate x ∈ [0, ~0.82], so the soil's right edge is held at
 * 0.80 and everything stands where the founder's phone can see
 * it. Layout is a deterministic flow: hierarchy order (an
 * initiative's tree, then each project's bush and its stalks —
 * clusters stay together), packed into ground rows, shrinking
 * uniformly only if a record too large for the ground demands
 * it (auto-fit), so everything always stands.
 */
import { stagedSubjectContext } from '../chat/stagedSubject'
import { cairnMembersOf, type CairnModeResult } from '../vision-map/cairn'
import {
  towerLayoutForMembers,
  type CairnMemberInput,
  type PortedTowerLayout,
} from '../vision-map/cairnTower'
import { PROJECTION_UNSCOPED_INITIATIVE_ID } from '../vision-map/mapCouncilActions'
import type { VisionMapEntityBundle } from '../vision-map/blockersFromVe'

export type GardenVeType = 'initiative' | 'project' | 'task'
export type GardenForm = 'tree' | 'bush' | 'bamboo'

export interface GardenPlanting {
  key: string
  veType: GardenVeType
  id: string
  name: string
  status: string
  form: GardenForm
  /** Bamboo only: seats whose steward readings touch the task. */
  volume: number
  /** Centre, normalized to the plate. */
  cx: number
  /** The ground line the planting stands on, normalized. */
  groundY: number
  /** Width as a fraction of the plate's width. */
  width: number
  /** Height as a fraction of the plate's height. */
  height: number
  /** The grown form's captured image, painted by the Bench's
   *  snapshot treatment (gardenSnapshots.ts) and attached after
   *  layout; absent → the shipped sprite stands. */
  snapshotUrl?: string
  /** The captured image's width / height. */
  snapshotAspect?: number
}

export interface GardenPileStone {
  /** The member this stone is (null only for a stone the engine
   *  did not assign — the wide profile assigns every stone). */
  memberId: string | null
  /** The shared cairn sprite key (vision-map/cairnSprites). */
  sprite: string
  /** The shared sprite's image URL — the Garden paints the Map's
   *  own stone paintings, never its former private copies. */
  spriteUrl: string
  /** The member's own strand-blend tint (the shared engine's). */
  tint: string
  /** Frame-box left edge, plate x-fraction. */
  left: number
  /** Frame-box top edge, plate y-fraction. */
  top: number
  /** Frame-box width, plate x-fraction. */
  w: number
  /** Frame-box height, plate y-fraction. */
  h: number
  /** Stone rotation, degrees. */
  rotation: number
  /** Transform origin inside the frame box, as fractions. */
  originX: number
  originY: number
  /** The stone body's base line, normalized plate y. The pile's
   *  lowest base is the court item's ground line, exactly. */
  baseY: number
}

export interface GardenCourtItem {
  key: string
  kind: 'stone' | 'cairn'
  veType: 'initiative' | 'project'
  id: string
  name: string
  status: string
  /** Cairns: the Map's member count (project + linked members). */
  memberCount: number
  cx: number
  groundY: number
  width: number
  height: number
  pile: GardenPileStone[]
}

export interface GardenLayout {
  plantings: GardenPlanting[]
  court: GardenCourtItem[]
}

/** The shipped plant sprites' pixel sizes — the layout's height
 *  arithmetic stands on these; gardenAssets.test.ts pins the
 *  files to them. (Tree: the library's cherry; bush: hydrangea;
 *  bamboo: the dense cane clump — garden-elements sets, cleaned
 *  and graded into the plate's register.) */
export const PLANT_SPRITE_PX = {
  tree: { w: 428, h: 332 },
  bush: { w: 180, h: 197 },
  bamboo: { w: 312, h: 354 },
} as const

/** Base widths, as fractions of the plate's width: the tree
 *  stands roughly twice the bush; the stalk is a cane clump
 *  whose HEIGHT carries its volume (stalkHeightScale). */
export const FORM_WIDTH = { tree: 0.105, bush: 0.052, bamboo: 0.038 } as const
export const STONE_WIDTH = 0.062
export const CAIRN_WIDTH = 0.072

/** Height in plate-y fraction of a sprite of the given
 *  plate-width fraction: the plate's own aspect converts. */
function spriteHeightY(width: number, px: { w: number; h: number }): number {
  return width * (PLATE_W / PLATE_H) * (px.h / px.w)
}

/* ------------------------------------------------------------------ */
/* The stalk-height law (founder refinement, 2026-11-30)               */
/* ------------------------------------------------------------------ */

/** An untouched task's stalk stands at this scale — short. */
export const STALK_MIN_SCALE = 0.62
/** The tallest a stalk stands, reached at STALK_FULL_VOLUME. */
export const STALK_MAX_SCALE = 1.75
/** Held readings at which a stalk reaches full height. */
export const STALK_FULL_VOLUME = 4

/**
 * Volume → stalk scale. Bounded [STALK_MIN_SCALE,
 * STALK_MAX_SCALE], deterministic, monotonic non-decreasing —
 * more held conversation-data never renders a shorter cane —
 * and clamped: volume past the full mark changes nothing.
 */
export function stalkHeightScale(volume: number): number {
  const v = Math.max(0, Math.floor(Number.isFinite(volume) ? volume : 0))
  const step = (STALK_MAX_SCALE - STALK_MIN_SCALE) / STALK_FULL_VOLUME
  return STALK_MIN_SCALE + step * Math.min(v, STALK_FULL_VOLUME)
}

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

/** The channel's centre x at a given plate y (linear between
 *  the mask's band centroids, clamped at the ends). The grounds
 *  divide along it: sand to its left, soil to its right. */
export function channelXAt(y: number): number {
  const pts = STREAM_CENTERLINE
  if (y <= pts[0][1]) return pts[0][0]
  for (let i = 1; i < pts.length; i++) {
    if (y <= pts[i][1]) {
      const [x0, y0] = pts[i - 1]
      const [x1, y1] = pts[i]
      return x0 + ((x1 - x0) * (y - y0)) / (y1 - y0)
    }
  }
  return pts[pts.length - 1][0]
}

/* ------------------------------------------------------------------ */
/* The grounds                                                         */
/* ------------------------------------------------------------------ */

/** Clearance kept from the channel's centreline on both banks —
 *  the channel and its painted stone banks stay empty. */
const CHANNEL_MARGIN = 0.065
/** The soil's right edge: the cover transform's phone-visible
 *  window ends near plate x = 0.82 at 390×844. */
const SOIL_RIGHT = 0.8
const GROUND_BOTTOM = 0.982

interface GroundSpec {
  y0: number
  y1: number
  intervalsAt: (y: number) => Array<[number, number]>
}

function soilIntervalsAt(y: number): Array<[number, number]> {
  const out: Array<[number, number]> = []
  const cx = channelXAt(y)
  // The upper-centre tilled patch, left of the channel's top
  // reach, below the pavilion, right of the paved path.
  if (y >= 0.205 && y <= 0.315) out.push([0.42, cx - CHANNEL_MARGIN])
  // The right bank, the garden's main soil.
  if (y >= 0.235 && y <= GROUND_BOTTOM) {
    let x0 = cx + CHANNEL_MARGIN
    // The bridge's east end stands over the bank here.
    if (y >= 0.415 && y <= 0.575) x0 = Math.max(x0, 0.745)
    out.push([x0, SOIL_RIGHT])
  }
  return out.filter(([a, b]) => b - a > 0.02)
}

function sandIntervalsAt(y: number): Array<[number, number]> {
  if (y < 0.34 || y > GROUND_BOTTOM) return []
  const cx = channelXAt(y)
  // High on the field the paved path hugs the left; lower, the
  // raked field runs to the plate's deckled edge.
  const x0 = y < 0.46 ? 0.21 : 0.035
  let x1 = cx - CHANNEL_MARGIN
  // The bridge's west end stands over the field here.
  if (y >= 0.415 && y <= 0.575) x1 = Math.min(x1, 0.255)
  return x1 - x0 > 0.02 ? [[x0, x1]] : []
}

const SOIL_GROUND: GroundSpec = { y0: 0.2, y1: GROUND_BOTTOM, intervalsAt: soilIntervalsAt }
const SAND_GROUND: GroundSpec = { y0: 0.335, y1: GROUND_BOTTOM, intervalsAt: sandIntervalsAt }

/* ------------------------------------------------------------------ */
/* The flow: deterministic packing into ground rows                    */
/* ------------------------------------------------------------------ */

const ROW_GAP = 0.007
const ITEM_GAP = 0.008
const ROW_SLIDE = 0.012

interface FlowSpec {
  width: number
  height: number
}

interface Placed<T> {
  item: T
  cx: number
  groundY: number
  width: number
  height: number
}

/**
 * Flow items into a ground's rows in emission order: left to
 * right across the row's intervals, wrapping to the next row
 * when an item does not fit, bottom-aligned on the row's ground
 * line. Clusters stay together because emission is hierarchical
 * and the flow never reorders. Pure and deterministic.
 */
function flowGround<T extends FlowSpec>(
  items: T[],
  ground: GroundSpec,
  scale: number,
): { placed: Array<Placed<T>>; bottom: number } {
  const placed: Array<Placed<T>> = []
  let rowY = ground.y0
  let rowHeight = 0
  let rowBuffer: Array<{ item: T; cx: number; width: number; height: number }> = []
  let intervals = ground.intervalsAt(rowY)
  let cursors = intervals.map(([x0]) => x0)

  const closeRow = () => {
    for (const p of rowBuffer) {
      placed.push({ item: p.item, cx: p.cx, groundY: rowY + rowHeight, width: p.width, height: p.height })
    }
    rowBuffer = []
  }

  for (const item of items) {
    const w = item.width * scale
    const h = item.height * scale
    let guard = 0
    for (;;) {
      guard++
      let slot = -1
      for (let i = 0; i < intervals.length; i++) {
        if (cursors[i] + w <= intervals[i][1] + 1e-9) {
          slot = i
          break
        }
      }
      if (slot >= 0) {
        const cx = cursors[slot] + w / 2
        cursors[slot] += w + ITEM_GAP
        rowHeight = Math.max(rowHeight, h)
        rowBuffer.push({ item, cx, width: w, height: h })
        break
      }
      // No interval in this row takes the item: close the row
      // and move down — by the row's height when it holds
      // anything, by a slide when the row itself is a sliver
      // the item can never use (the bridge bands).
      closeRow()
      rowY += rowHeight > 0 ? rowHeight + ROW_GAP : ROW_SLIDE
      rowHeight = 0
      intervals = ground.intervalsAt(rowY)
      cursors = intervals.map(([x0]) => x0)
      if (guard > 400 || rowY > ground.y1 + 0.25) {
        // Overflow guard (a record far beyond any present
        // census): stand the item at the widest interval's
        // start rather than loop forever or drop it.
        const widest = intervals.reduce((a, b) => (b[1] - b[0] > a[1] - a[0] ? b : a), intervals[0] ?? [0.05, 0.95])
        rowBuffer.push({ item, cx: widest[0] + w / 2, width: w, height: h })
        rowHeight = Math.max(rowHeight, h)
        break
      }
    }
  }
  closeRow()
  return { placed, bottom: rowY + rowHeight }
}

/** Flow with auto-fit: shrink uniformly until the ground holds
 *  everything, so a large record still stands entire. */
function fitGround<T extends FlowSpec>(
  items: T[],
  ground: GroundSpec,
): { placed: Array<Placed<T>>; scale: number } {
  let scale = 1
  for (let i = 0; i < 8; i++) {
    const r = flowGround(items, ground, scale)
    if (r.bottom <= ground.y1 || scale <= 0.45) return { placed: r.placed, scale }
    scale *= 0.85
  }
  const r = flowGround(items, ground, scale)
  return { placed: r.placed, scale }
}

/* ------------------------------------------------------------------ */
/* Cairn piles — the shared cairn process, wide profile               */
/* ------------------------------------------------------------------ */

/** Stones rendered in a pile — the shared engine's own render
 *  cap; the cairn's count (its label, its staging) always
 *  carries the true member count. */
export const CAIRN_RENDER_CAP = 12

/** One stone of a pile in unit space (the pile's width = 1, the
 *  ground line = 0, heights in width-units): the shared layout's
 *  frame box and body base, ready to be scaled onto the plate. */
export interface GardenPileUnitStone {
  memberId: string | null
  sprite: string
  spriteUrl: string
  tint: string
  /** Frame-box left edge, offset from the pile's centre. */
  dx: number
  /** Frame-box width. */
  w: number
  /** Frame-box height, in width-units. */
  h: number
  /** The frame box's bottom edge, height above the ground line. */
  frameBase: number
  /** The stone body's base line, height above the ground line. */
  base: number
  rotation: number
  originX: number
  originY: number
}

/**
 * A cairn's pile in unit space, from the SHARED cairn process in
 * its wide profile (Consolidation Ruling 2, 2026-12-02: one
 * seating and contact process, wider assembly parameters for the
 * Garden). This adapter is the Garden's only pile path — it holds
 * no geometry of its own: members are seated by
 * `towerLayoutForMembers(cairnId, members, { profile: 'wide' })`
 * (contact search over the shared sprites' measured alpha,
 * parentage then arrival, exactly the member stones — no slab, no
 * seeded decoration), and the result is re-expressed in the
 * Garden's unit space, anchored so the pile's lowest body base
 * is the ground line. The Garden's former private pile layout
 * (a divergent count-only reimplementation over byte-divergent
 * sprite copies) is retired by the same ruling.
 */
export function pileLayoutUnits(
  members: CairnMemberInput[],
  cairnId: string,
): { stones: GardenPileUnitStone[]; heightUnits: number; layout: PortedTowerLayout } {
  const layout = towerLayoutForMembers(cairnId, members, { profile: 'wide' })
  const W = Math.max(layout.width, 1e-9)
  const lowestBodyBase = Math.max(...layout.stones.map((s) => s.bodyCy + s.bodyHeight / 2), 0)
  const highestTop = Math.min(...layout.stones.map((s) => s.top), 0)
  const stones: GardenPileUnitStone[] = layout.stones.map((s) => ({
    memberId: s.memberId,
    sprite: s.sprite,
    spriteUrl: s.spriteUrl,
    tint: s.tint,
    dx: s.left / W - 0.5,
    w: s.width / W,
    h: s.height / W,
    frameBase: (lowestBodyBase - (s.top + s.height)) / W,
    base: (lowestBodyBase - (s.bodyCy + s.bodyHeight / 2)) / W,
    rotation: s.rotation,
    originX: s.width > 0 ? s.originX / s.width : 0.5,
    originY: s.height > 0 ? s.originY / s.height : 0.5,
  }))
  return { stones, heightUnits: (lowestBodyBase - highestTop) / W, layout }
}

/* ------------------------------------------------------------------ */
/* The layout builder                                                  */
/* ------------------------------------------------------------------ */

const byTitle = (a: { title?: string | null }, b: { title?: string | null }): number =>
  (a.title || '').localeCompare(b.title || '')

interface PlantingSpec extends FlowSpec {
  veType: GardenVeType
  id: string
  name: string
  status: string
  form: GardenForm
  volume: number
}

interface CourtSpec extends FlowSpec {
  kind: 'stone' | 'cairn'
  veType: 'initiative' | 'project'
  id: string
  name: string
  status: string
  memberCount: number
  /** The pile, laid out by the shared cairn process (wide
   *  profile) at spec time — the flow needs the item's true
   *  height, and the layout is a pure function of the members. */
  units: ReturnType<typeof pileLayoutUnits>
}

/**
 * Build the garden's layout from the live read: the entity
 * bundle (hierarchy, names, statuses), the cairn-mode graph
 * (the court's collapse), and the foliage map (task id → the
 * seats whose steward readings touch it — the stalk volumes).
 * Pure: the same record always grows the same garden.
 */
export function buildGardenLayout(
  bundle: VisionMapEntityBundle,
  graph: CairnModeResult,
  foliage: ReadonlyMap<string, readonly string[]>,
): GardenLayout {
  const initiatives = [...bundle.initiatives].sort(byTitle)
  const initiativeIds = new Set(initiatives.map((i) => i.id))
  const projectById = new Map(bundle.projects.map((p) => [p.id, p]))
  const projectsByInit = new Map<string, typeof bundle.projects>()
  for (const p of bundle.projects) {
    const k = p.initiative_id && initiativeIds.has(p.initiative_id) ? p.initiative_id : ''
    const list = projectsByInit.get(k) ?? []
    list.push(p)
    projectsByInit.set(k, list)
  }
  for (const list of projectsByInit.values()) list.sort(byTitle)

  const tasksByProject = new Map<string, typeof bundle.tasks>()
  const orphanTasks: typeof bundle.tasks = []
  const taskById = new Map(bundle.tasks.map((t) => [t.id, t]))
  for (const t of bundle.tasks) {
    let pid = t.project_id && projectById.has(t.project_id) ? t.project_id : null
    if (!pid && t.parent_task_id) {
      const parent = taskById.get(t.parent_task_id)
      if (parent && parent.project_id && projectById.has(parent.project_id)) pid = parent.project_id
    }
    if (pid) {
      const list = tasksByProject.get(pid) ?? []
      list.push(t)
      tasksByProject.set(pid, list)
    } else {
      orphanTasks.push(t)
    }
  }
  for (const list of tasksByProject.values()) list.sort(byTitle)
  orphanTasks.sort(byTitle)

  /* ---- the soil: the whole hierarchy in vegetation grammar -- */
  const specs: PlantingSpec[] = []
  const stalk = (t: (typeof bundle.tasks)[number]): PlantingSpec => {
    const volume = foliage.get(t.id)?.length ?? 0
    const s = stalkHeightScale(volume)
    const width = FORM_WIDTH.bamboo * s
    return {
      veType: 'task',
      id: t.id,
      name: t.title || 'Untitled task',
      status: t.status || '',
      form: 'bamboo',
      volume,
      width,
      height: spriteHeightY(width, PLANT_SPRITE_PX.bamboo),
    }
  }
  const bushAndStalksOf = (p: (typeof bundle.projects)[number]): void => {
    specs.push({
      veType: 'project',
      id: p.id,
      name: p.title || 'Untitled project',
      status: p.status || '',
      form: 'bush',
      volume: 0,
      width: FORM_WIDTH.bush,
      height: spriteHeightY(FORM_WIDTH.bush, PLANT_SPRITE_PX.bush),
    })
    for (const t of tasksByProject.get(p.id) ?? []) specs.push(stalk(t))
  }
  for (const ini of initiatives) {
    specs.push({
      veType: 'initiative',
      id: ini.id,
      name: ini.title || 'Untitled initiative',
      status: ini.status || '',
      form: 'tree',
      volume: 0,
      width: FORM_WIDTH.tree,
      height: spriteHeightY(FORM_WIDTH.tree, PLANT_SPRITE_PX.tree),
    })
    for (const p of projectsByInit.get(ini.id) ?? []) bushAndStalksOf(p)
  }
  for (const p of projectsByInit.get('') ?? []) bushAndStalksOf(p)
  for (const t of orphanTasks) specs.push(stalk(t))

  const soil = fitGround(specs, SOIL_GROUND)
  const plantings: GardenPlanting[] = soil.placed.map((p) => ({
    key: `${p.item.veType}:${p.item.id}`,
    veType: p.item.veType,
    id: p.item.id,
    name: p.item.name,
    status: p.item.status,
    form: p.item.form,
    volume: p.item.volume,
    cx: p.cx,
    groundY: p.groundY,
    width: p.width,
    height: p.height,
  }))

  /* ---- the sand: the stone court, the Map's collapse -------- */
  const initiativeById = new Map(initiatives.map((i) => [i.id, i]))
  const courtSpecs: CourtSpec[] = []
  for (const node of graph.nodes) {
    const d = node.data
    if (d.kind === 'tree' && d.ref.veType === 'initiative' && d.ref.id !== PROJECTION_UNSCOPED_INITIATIVE_ID) {
      const ini = initiativeById.get(d.ref.id)
      if (!ini) continue
      /* A lone stone, from the same shared process: a one-member
         wide assembly — the member's own stone, seated on the
         ground. (The Map paints lone stones from the same
         machinery; the Garden's hash-picked private sprite is
         retired with the pile.) */
      const units = pileLayoutUnits(cairnMembersOf([node], node.id), node.id)
      courtSpecs.push({
        kind: 'stone',
        veType: 'initiative',
        id: ini.id,
        name: ini.title || 'Untitled initiative',
        status: ini.status || '',
        memberCount: 1,
        width: STONE_WIDTH,
        height: STONE_WIDTH * (PLATE_W / PLATE_H) * units.heightUnits,
        units,
      })
    } else if (d.kind === 'cairn') {
      const pid = (d as { cairnProjectId?: unknown }).cairnProjectId
      if (typeof pid !== 'string') continue
      const proj = projectById.get(pid)
      if (!proj) continue
      const entry = graph.cairnIndex[node.id]
      const memberCount =
        entry?.memberNodes.length ??
        (typeof (d as { cairnCount?: unknown }).cairnCount === 'number'
          ? ((d as { cairnCount?: number }).cairnCount as number)
          : 1)
      /* The cairn's REAL members, exactly as the Map's cairn node
         carries them (threaded by the cairn-mode pass); the
         cairn index's member nodes are the fallback derivation,
         through the Map's own member builder. */
      const threaded = (d as { cairnMembers?: unknown }).cairnMembers
      const members: CairnMemberInput[] =
        Array.isArray(threaded) && threaded.length
          ? (threaded as CairnMemberInput[])
          : entry
            ? cairnMembersOf(
                entry.memberNodes,
                entry.memberNodes.find((m) => (m.data as { kind?: string }).kind === 'branch')?.id,
              )
            : []
      const units = pileLayoutUnits(members, node.id)
      courtSpecs.push({
        kind: 'cairn',
        veType: 'project',
        id: proj.id,
        name: proj.title || 'Untitled project',
        status: proj.status || '',
        memberCount,
        width: CAIRN_WIDTH,
        height: CAIRN_WIDTH * (PLATE_W / PLATE_H) * units.heightUnits,
        units,
      })
    } else if (d.kind === 'branch' && d.ref.veType === 'project') {
      const proj = projectById.get(d.ref.id)
      if (!proj) continue
      const units = pileLayoutUnits(cairnMembersOf([node], node.id), node.id)
      courtSpecs.push({
        kind: 'stone',
        veType: 'project',
        id: proj.id,
        name: proj.title || 'Untitled project',
        status: proj.status || '',
        memberCount: 1,
        width: STONE_WIDTH,
        height: STONE_WIDTH * (PLATE_W / PLATE_H) * units.heightUnits,
        units,
      })
    }
    // seeds (ideas), fruit (synthesised outcomes) and landmarks
    // (persons/assets) stand on neither ground — see the header.
  }
  const sand = fitGround(courtSpecs, SAND_GROUND)
  const court: GardenCourtItem[] = sand.placed.map((p) => {
    const yPerUnit = p.width * (PLATE_W / PLATE_H)
    const pile: GardenPileStone[] = p.item.units.stones.map((s) => ({
      memberId: s.memberId,
      sprite: s.sprite,
      spriteUrl: s.spriteUrl,
      tint: s.tint,
      left: p.cx + s.dx * p.width,
      top: p.groundY - (s.frameBase + s.h) * yPerUnit,
      w: s.w * p.width,
      h: s.h * yPerUnit,
      rotation: s.rotation,
      originX: s.originX,
      originY: s.originY,
      baseY: p.groundY - s.base * yPerUnit,
    }))
    return {
      key: `${p.item.veType}:${p.item.id}`,
      kind: p.item.kind,
      veType: p.item.veType,
      id: p.item.id,
      name: p.item.name,
      status: p.item.status,
      memberCount: p.item.memberCount,
      cx: p.cx,
      groundY: p.groundY,
      width: p.width,
      height: p.height,
      pile,
    }
  })

  return { plantings, court }
}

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
 * layer placed in plate space — water, plantings, stones, the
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

/* ------------------------------------------------------------------ */
/* Focus and the conversation carriage                                 */
/* ------------------------------------------------------------------ */

export type GardenFocus =
  | { kind: 'planting'; veType: GardenVeType; id: string }
  | { kind: 'court'; veType: 'initiative' | 'project'; id: string }
  | { kind: 'stream' }

/** The staged thing's name for the chat chip: the record's own
 *  name and status — a stone's label doctrine (name + status),
 *  spoken for plantings and court alike. */
export function focusLabel(layout: GardenLayout | null, focus: GardenFocus): string {
  if (focus.kind === 'stream') return STREAM_LABEL
  const items: Array<{ veType: string; id: string; name: string; status: string }> =
    focus.kind === 'planting' ? (layout?.plantings ?? []) : (layout?.court ?? [])
  const found = items.find((i) => i.veType === focus.veType && i.id === focus.id)
  if (!found) return focus.id
  return found.status ? `${found.name} · ${found.status}` : found.name
}

export function sameFocus(a: GardenFocus | null, b: GardenFocus | null): boolean {
  if (a === null || b === null) return a === b
  if (a.kind !== b.kind) return false
  if (a.kind === 'stream') return true
  return a.id === (b as { id: string }).id && a.veType === (b as { veType: string }).veType
}

/**
 * The turn context Rumi's conversation carries from the Garden:
 * the sheet, and — while a thing stands staged — the factual
 * focus through the existing LiveContext entity fields, with
 * the entity's real VE type and id, so a focused project or
 * task grounds Rumi through the existing subject carriage
 * (Increment-1 prep §1(b)) exactly as a Campaign Board focus
 * does.
 */
export function gardenChatContext(focus: GardenFocus | null): Record<string, unknown> {
  if (!focus) return stagedSubjectContext('rumi_garden')
  if (focus.kind === 'stream') {
    return stagedSubjectContext('rumi_garden', {
      entityType: 'garden_feature',
      entityId: 'stream',
    })
  }
  return stagedSubjectContext('rumi_garden', {
    entityType: focus.veType,
    entityId: focus.id,
  })
}

export const GARDEN_CONVERSATION_ID = 'rumi-garden:garden'
