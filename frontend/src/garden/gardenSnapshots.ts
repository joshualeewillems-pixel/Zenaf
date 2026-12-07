/**
 * Garden snapshots — the grown forms, captured.
 *
 * The Garden's plantings ship as three stock sprites (tree,
 * bush, bamboo) that stand for every record alike. The Bench
 * already grows each record's OWN form — an initiative's tree,
 * a project's branch-portrait bush, a task's bamboo — from the
 * same Vision Execution record, and its paint layer carries a
 * dedicated snapshot treatment (bare + snapshot: the form
 * alone, its foliage in front of its wood at full strength,
 * exactly as the form's sheet paints it). This module is the
 * integration of that machinery into the Garden: after the
 * layout is built, each planting's form is painted once onto
 * an offscreen canvas at the Bench scene's own size, cropped
 * to its painted content, and attached to the planting as a
 * data URL. GardenScene renders the snapshot where one exists;
 * where one does not — no canvas 2d in this environment, a
 * paint failure, an empty canvas — the planting simply keeps
 * its shipped sprite. Fail-soft throughout: a snapshot is an
 * enrichment, never a dependency, and no failure here may
 * reach the layout, the geometry, or the scene.
 *
 * The bamboo register is 'wood', deliberately: bamboo's green
 * is its own morphology colour (the accepted form); the sumi
 * register is Severine's Bench-room treatment for unattached
 * roots — a host mechanism, and host mechanisms do not travel
 * with a snapshot.
 */
import {
  NO_FOLIAGE,
  buildBambooSpec,
  buildBranchPortrait,
  buildInitiativeTree,
  buildProjectPortrait,
  type BenchEntities,
  type BenchProposal,
  type FoliageByTask,
} from '../bench/benchLogic'
import { PARAMS, growBamboo } from '../bench/growth'
import {
  SCENE_H,
  SCENE_W,
  paintBambooScene,
  paintBranchPortrait,
  paintScene,
  type SceneModel,
} from '../bench/paint'
import type { VisionMapEntityBundle } from '../vision-map/blockersFromVe'
import type { GardenLayout } from './gardenLogic'

/** One planting's captured grown form. */
export interface GardenSnapshot {
  url: string
  /** Width / height of the cropped image. */
  aspect: number
}

/**
 * Canvas source, injectable so a node-canvas harness can drive
 * the same code the browser runs. The default factory uses
 * `document.createElement('canvas')`; where there is no
 * document (or no 2d context) snapshots simply do not happen.
 */
export type CanvasFactory = (w: number, h: number) => HTMLCanvasElement | null

const defaultFactory: CanvasFactory = (w, h) => {
  if (typeof document === 'undefined') return null
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  return canvas
}

const NO_PROPOSALS: ReadonlyMap<string, BenchProposal[]> = new Map()

/** §9 width (BenchView.widthScaleFor): a branch's painted width
 *  multiplier from its record weight and geometry register. */
function widthScaleFor(rec: {
  weight: number
  geometryRegister: 'ink' | 'wire' | 'pencil'
}): number {
  const target = 1.1 + ((rec.weight - 1) / 9) * 9.4
  return target / PARAMS.woodW[rec.geometryRegister]
}

/** Padding kept around the painted content, in px. */
const CROP_PAD = 4
/** Alpha above this counts as painted content. */
const ALPHA_FLOOR = 8

/**
 * The bounding box of painted content in RGBA pixel data,
 * padded by CROP_PAD and clamped to the canvas — or null when
 * nothing was painted. Pure: synthetic alpha data pins it in
 * gardenSnapshots.test.ts. `stride` steps the scan (the
 * painters lay down strokes several px wide, so a stride-2
 * scan cannot step over content).
 */
export function contentBounds(
  data: Uint8ClampedArray,
  w: number,
  h: number,
  stride = 2,
): { x: number; y: number; w: number; h: number } | null {
  let minX = Infinity
  let minY = Infinity
  let maxX = -Infinity
  let maxY = -Infinity
  for (let y = 0; y < h; y += stride) {
    for (let x = 0; x < w; x += stride) {
      if (data[(y * w + x) * 4 + 3] > ALPHA_FLOOR) {
        if (x < minX) minX = x
        if (x > maxX) maxX = x
        if (y < minY) minY = y
        if (y > maxY) maxY = y
      }
    }
  }
  if (maxX === -Infinity) return null
  const x0 = Math.max(0, minX - CROP_PAD)
  const y0 = Math.max(0, minY - CROP_PAD)
  const x1 = Math.min(w, maxX + CROP_PAD + 1)
  const y1 = Math.min(h, maxY + CROP_PAD + 1)
  return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 }
}

/** Paint one form on a fresh canvas and crop it to content. */
function capture(
  makeCanvas: CanvasFactory,
  paint: (ctx: CanvasRenderingContext2D) => boolean,
): GardenSnapshot | null {
  const canvas = makeCanvas(SCENE_W, SCENE_H)
  if (!canvas) return null
  canvas.width = SCENE_W
  canvas.height = SCENE_H
  const ctx = canvas.getContext('2d')
  if (!ctx) return null
  if (!paint(ctx)) return null
  const image = ctx.getImageData(0, 0, SCENE_W, SCENE_H)
  const bounds = contentBounds(image.data, SCENE_W, SCENE_H)
  if (!bounds) return null
  const crop = makeCanvas(bounds.w, bounds.h)
  if (!crop) return null
  crop.width = bounds.w
  crop.height = bounds.h
  const cropCtx = crop.getContext('2d')
  if (!cropCtx) return null
  cropCtx.drawImage(canvas, bounds.x, bounds.y, bounds.w, bounds.h, 0, 0, bounds.w, bounds.h)
  return { url: crop.toDataURL('image/png'), aspect: bounds.w / bounds.h }
}

/**
 * Grow and capture every planting's form from the record, keyed
 * by planting key (`${veType}:${id}`). Fail-soft at two levels:
 * no canvas or no 2d context at all → an empty map (every
 * planting falls back to its sprite); any single item's failure
 * skips that item only.
 */
export function buildGardenSnapshots(
  bundle: VisionMapEntityBundle,
  foliage: FoliageByTask,
  makeCanvas: CanvasFactory = defaultFactory,
): Map<string, GardenSnapshot> {
  const snapshots = new Map<string, GardenSnapshot>()
  // Probe once: if this environment cannot paint at all, no
  // item is attempted.
  const probe = makeCanvas(SCENE_W, SCENE_H)
  if (!probe || !probe.getContext('2d')) return snapshots

  const benchEntities: BenchEntities = {
    ideas: bundle.ideas,
    initiatives: bundle.initiatives,
    projects: bundle.projects,
    tasks: bundle.tasks,
  }
  const initiativeById = new Map(bundle.initiatives.map((i) => [i.id, i]))

  for (const ini of bundle.initiatives) {
    try {
      const snap = capture(makeCanvas, (ctx) => {
        const model = buildInitiativeTree(ini, benchEntities, NO_PROPOSALS, NO_FOLIAGE)
        const scene: SceneModel = {
          grown: model.grown,
          register: model.register,
          elementsByHandle: model.elementsByHandle,
          discussion: model.discussion,
          branches: model.branches.map((b) => ({
            id: b.id,
            jin: b.jin,
            widthScale: widthScaleFor(b),
            wireSeatColour: null,
          })),
          twigs: model.twigs.map((t) => ({
            id: t.id,
            jin: t.jin,
            widthScale: widthScaleFor(t),
            wireSeatColour: null,
          })),
          footing: model.footing,
          showExploratory: false,
          selectedId: null,
          pencil: null,
          bare: true,
          snapshot: true,
        }
        paintScene(ctx, scene)
        return true
      })
      if (snap) snapshots.set(`initiative:${ini.id}`, snap)
    } catch {
      // This tree only: its planting keeps the sprite.
    }
  }

  for (const project of bundle.projects) {
    try {
      const snap = capture(makeCanvas, (ctx) => {
        const parent = project.initiative_id
          ? initiativeById.get(project.initiative_id)
          : undefined
        const portrait = parent
          ? buildBranchPortrait(parent, project, benchEntities)
          : buildProjectPortrait(project, benchEntities)
        return (
          paintBranchPortrait(
            ctx,
            portrait.grown,
            portrait.handle,
            portrait.elementsByHandle,
            { x: 0, y: 0, w: SCENE_W, h: SCENE_H },
            'front',
          ) !== null
        )
      })
      if (snap) snapshots.set(`project:${project.id}`, snap)
    } catch {
      // This bush only: its planting keeps the sprite.
    }
  }

  for (const task of bundle.tasks) {
    try {
      const snap = capture(makeCanvas, (ctx) => {
        const spec = buildBambooSpec(task, benchEntities, foliage)
        const bamboo = growBamboo(spec)
        paintBambooScene(ctx, { bamboo, register: 'wood', bare: true, snapshot: true })
        return true
      })
      if (snap) snapshots.set(`task:${task.id}`, snap)
    } catch {
      // This stalk only: its planting keeps the sprite.
    }
  }

  return snapshots
}

/**
 * Attach the captured snapshots to a built layout's plantings.
 * Hits gain snapshotUrl/snapshotAspect; misses stay unset (the
 * shipped sprite stands). Nothing else on a planting is touched
 * — geometry, form and volume are the layout's own.
 */
export function attachGardenSnapshots(
  bundle: VisionMapEntityBundle,
  foliage: FoliageByTask,
  layout: GardenLayout,
  makeCanvas: CanvasFactory = defaultFactory,
): void {
  const snapshots = buildGardenSnapshots(bundle, foliage, makeCanvas)
  for (const planting of layout.plantings) {
    const snap = snapshots.get(planting.key)
    if (snap) {
      planting.snapshotUrl = snap.url
      planting.snapshotAspect = snap.aspect
    }
  }
}
