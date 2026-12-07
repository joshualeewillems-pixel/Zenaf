/**
 * The Garden's data path: the visitor's real Vision Execution
 * record, read through the same pipeline the Bench, Palace,
 * Scroll and Map use — `fetchVisionMapEntities` +
 * `buildLiveVisionMapGraph` in cairn mode (the mode the founder
 * ruled for every surface, 2026-11-24) — plus the stalk volumes:
 * for each task, the seats whose steward readings touch it,
 * read through the Bench's foliage endpoint
 * (`GET /vision-execution/bench-foliage/by-parent/...`), which
 * distils the narrative store's per-record evidence linkage
 * (thread_evidence rows naming the record — `entity_ref =
 * "task:<id>"`, `ve_entity` evidence) out of the visitor's
 * conversations. One call per initiative covers every task
 * beneath it; projects outside any initiative get their own
 * call. There is no per-task conversation COUNT anywhere in the
 * record — the foliage's seat set is the honest volume the
 * system holds (see gardenLogic's stalk law).
 *
 * Fail-soft throughout, per the surfaces' rule: if the VE read
 * fails, the garden is an empty ground — never the old demo
 * fixtures; if a foliage read fails (or its steward gate is
 * closed), the affected stalks simply stand at minimum height.
 */
import { fetchBenchFoliage } from '../bench/benchApi'
import { buildLiveVisionMapGraph } from '../vision-map/liveProjection'
import { fetchVisionMapEntities } from '../vision-map/veMapApi'
import { CAIRN_NARROW_THRESHOLD } from '../vision-map/cairn'
import type { CairnModeResult } from '../vision-map/cairn'
import type { VisionMapEntityBundle } from '../vision-map/blockersFromVe'
import { buildGardenLayout, type GardenLayout } from './gardenLogic'
import { attachGardenSnapshots } from './gardenSnapshots'

export interface GardenData {
  bundle: VisionMapEntityBundle
  graph: CairnModeResult
  /** Task id → the seats whose steward readings touch it. */
  foliage: Map<string, string[]>
  layout: GardenLayout
}

export async function fetchGardenData(): Promise<GardenData | null> {
  let bundle: VisionMapEntityBundle
  try {
    bundle = await fetchVisionMapEntities()
  } catch {
    return null
  }
  const graph = buildLiveVisionMapGraph(bundle, [], undefined, {
    cairnThreshold: CAIRN_NARROW_THRESHOLD,
  })

  const foliage = new Map<string, string[]>()
  const merge = (m: Map<string, string[]>): void => {
    m.forEach((seats, taskId) => foliage.set(taskId, seats))
  }
  const calls: Array<Promise<void>> = []
  for (const ini of bundle.initiatives) {
    calls.push(
      fetchBenchFoliage('initiative', ini.id).then(merge).catch(() => undefined),
    )
  }
  const initiativeIds = new Set(bundle.initiatives.map((i) => i.id))
  for (const p of bundle.projects) {
    if (!p.initiative_id || !initiativeIds.has(p.initiative_id)) {
      calls.push(
        fetchBenchFoliage('project', p.id).then(merge).catch(() => undefined),
      )
    }
  }
  await Promise.all(calls)

  const layout = buildGardenLayout(bundle, graph, foliage)
  // The grown forms, captured by the Bench's snapshot treatment
  // and attached to the plantings (gardenSnapshots.ts). Any
  // failure leaves the layout exactly as built — every planting
  // falls back to its shipped sprite.
  try {
    attachGardenSnapshots(bundle, foliage, layout)
  } catch {
    // Snapshots are an enrichment, never a dependency.
  }
  return { bundle, graph, foliage, layout }
}
