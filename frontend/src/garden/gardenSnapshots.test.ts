/**
 * Garden snapshots — the fail-soft contract and the pure crop.
 *
 * jsdom has no 2d rasteriser, so the live paint path cannot run
 * here: what these tests pin is exactly what must hold in that
 * (and any degraded) environment — the alpha-crop helper over
 * synthetic data, an empty snapshot map when no 2d context
 * exists, and attachGardenSnapshots leaving every planting's
 * geometry untouched, so the Garden falls back to its shipped
 * sprites whole.
 */
import { describe, it, expect } from 'vitest'
import {
  attachGardenSnapshots,
  buildGardenSnapshots,
  contentBounds,
  type CanvasFactory,
} from './gardenSnapshots'
import { buildGardenLayout } from './gardenLogic'
import { buildLiveVisionMapGraph } from '../vision-map/liveProjection'
import { CAIRN_NARROW_THRESHOLD } from '../vision-map/cairn'
import type { VisionMapEntityBundle } from '../vision-map/blockersFromVe'
import type { Initiative, Project, Task } from '../vision-execution/types'

const NOW = new Date().toISOString()

function stubBundle(): VisionMapEntityBundle {
  const ini = {
    id: 'ini-a', source_idea_id: null, title: 'Alpha initiative', brief: '', status: 'Active',
    owner_id: null, evaluation_priority: null, estimated_cost_ai: '', estimated_timeframe_ai: '',
    philosophical_alignment_ai: '', next_step_ai: '', required_assets: [], dependencies: '',
    risks: '', recommendation: '', kill_criteria: '', notes: '', created_at: NOW, updated_at: NOW,
  } as Initiative
  const proj = {
    id: 'p-big', initiative_id: 'ini-a', title: 'Big project', brief: '', status: 'Active',
    owner_id: null, supporting_owner_ids: [], required_assets: [], priority: '2',
    start_date: null, end_date: null, estimated_weekly_hours: null, next_step_ai: '',
    notes: '', created_at: NOW, updated_at: NOW,
  } as Project
  const task = {
    id: 't-1', project_id: 'p-big', parent_task_id: null, title: 'First task', description: '',
    assignee_id: null, status: 'Todo', priority: '2', estimated_hours: null, due_date: null,
    dependency_ids: [], completion_criteria: '', notes: '', created_at: NOW, updated_at: NOW,
  } as Task
  return { ideas: [], initiatives: [ini], projects: [proj], tasks: [task] }
}

/** A canvas factory whose contexts never materialise — the
 *  jsdom situation, made explicit. */
const nullContextFactory: CanvasFactory = () =>
  ({
    width: 0,
    height: 0,
    getContext: () => null,
    toDataURL: () => '',
  }) as unknown as HTMLCanvasElement

function alphaData(w: number, h: number, marks: Array<[number, number, number]>): Uint8ClampedArray {
  const data = new Uint8ClampedArray(w * h * 4)
  for (const [x, y, a] of marks) data[(y * w + x) * 4 + 3] = a
  return data
}

describe('contentBounds — the alpha crop', () => {
  it('bounds the painted content, padded by 4px', () => {
    const data = alphaData(40, 30, [
      [10, 10, 255],
      [20, 14, 255],
    ])
    expect(contentBounds(data, 40, 30)).toEqual({ x: 6, y: 6, w: 19, h: 13 })
  })

  it('clamps the padding at the canvas edges', () => {
    const data = alphaData(40, 30, [
      [0, 0, 255],
      [38, 28, 255],
    ])
    expect(contentBounds(data, 40, 30)).toEqual({ x: 0, y: 0, w: 40, h: 30 })
  })

  it('returns null when nothing was painted', () => {
    expect(contentBounds(alphaData(40, 30, []), 40, 30)).toBeNull()
  })

  it('treats alpha at the floor as empty and above it as content', () => {
    expect(contentBounds(alphaData(10, 10, [[4, 4, 8]]), 10, 10)).toBeNull()
    expect(contentBounds(alphaData(10, 10, [[4, 4, 9]]), 10, 10)).toEqual({
      x: 0,
      y: 0,
      w: 9,
      h: 9,
    })
  })
})

describe('buildGardenSnapshots — fail-soft', () => {
  it('returns an empty map when the factory yields no canvas', () => {
    expect(buildGardenSnapshots(stubBundle(), new Map(), () => null).size).toBe(0)
  })

  it('returns an empty map when no 2d context exists', () => {
    expect(buildGardenSnapshots(stubBundle(), new Map(), nullContextFactory).size).toBe(0)
  })
})

describe('attachGardenSnapshots — the layout is untouched', () => {
  it('never mutates planting geometry on a small fixture bundle', () => {
    const bundle = stubBundle()
    const graph = buildLiveVisionMapGraph(bundle, [], undefined, {
      cairnThreshold: CAIRN_NARROW_THRESHOLD,
    })
    const layout = buildGardenLayout(bundle, graph, new Map())
    const before = layout.plantings.map((p) => ({
      key: p.key,
      cx: p.cx,
      groundY: p.groundY,
      width: p.width,
      height: p.height,
      form: p.form,
      volume: p.volume,
    }))
    attachGardenSnapshots(bundle, new Map(), layout, nullContextFactory)
    expect(
      layout.plantings.map((p) => ({
        key: p.key,
        cx: p.cx,
        groundY: p.groundY,
        width: p.width,
        height: p.height,
        form: p.form,
        volume: p.volume,
      })),
    ).toEqual(before)
    for (const p of layout.plantings) {
      expect(p.snapshotUrl).toBeUndefined()
      expect(p.snapshotAspect).toBeUndefined()
    }
  })
})
