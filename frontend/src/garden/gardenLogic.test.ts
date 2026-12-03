/**
 * Garden logic — the live layout and staging rules, as pure
 * data.
 *
 * The garden stands the visitor's real Vision Execution
 * record (founder ruling, 2026-11-30: show everything). These
 * tests pin the layout law over a stubbed record run through
 * the same projection the Map renders: a tree per initiative,
 * a bush per project, a bamboo stalk per task on the soil;
 * single stones and stacked cairns on the sand court where the
 * Map collapses; stalk heights pinned to the held-readings
 * volume; the tentative-population carriage carrying real
 * names and ids. The old Scene 1 fixture is gone — its names
 * are asserted ABSENT at the end.
 */
import { describe, it, expect } from 'vitest'
import {
  BRIDGE_REGION,
  CAIRN_RENDER_CAP,
  GARDEN_CONVERSATION_ID,
  PAVILION_REGION,
  PLATE_H,
  PLATE_W,
  STALK_FULL_VOLUME,
  STALK_MAX_SCALE,
  STALK_MIN_SCALE,
  STREAM_CENTERLINE,
  buildGardenLayout,
  channelXAt,
  focusLabel,
  SKY_PLATE_H,
  SKY_PLATE_W,
  gardenChatContext,
  gardenCoverTransform,
  pileLayoutUnits,
  platePointToScreen,
  sameFocus,
  skyBackdropRect,
  stalkHeightScale,
  type GardenLayout,
} from './gardenLogic'
import { buildLiveVisionMapGraph } from '../vision-map/liveProjection'
import { CAIRN_NARROW_THRESHOLD } from '../vision-map/cairn'
import type { VisionMapEntityBundle } from '../vision-map/blockersFromVe'
import type { Idea, Initiative, Project, Task } from '../vision-execution/types'

const NOW = new Date().toISOString()

const idea = (id: string, title: string): Idea =>
  ({
    id, title, summary: '', description: '', status: 'Held', tags: [], created_by: 'test',
    created_at: NOW, updated_at: NOW,
  }) as Idea

const ini = (id: string, title: string, status = 'Active'): Initiative =>
  ({
    id, source_idea_id: null, title, brief: '', status, owner_id: null,
    evaluation_priority: null, estimated_cost_ai: '', estimated_timeframe_ai: '',
    philosophical_alignment_ai: '', next_step_ai: '', required_assets: [], dependencies: '',
    risks: '', recommendation: '', kill_criteria: '', notes: '', created_at: NOW, updated_at: NOW,
  }) as Initiative

const proj = (id: string, initiative_id: string | null, title: string, status = 'Active'): Project =>
  ({
    id, initiative_id, title, brief: '', status, owner_id: null, supporting_owner_ids: [],
    required_assets: [], priority: '2', start_date: null, end_date: null,
    estimated_weekly_hours: null, next_step_ai: '', notes: '', created_at: NOW, updated_at: NOW,
  }) as Project

const task = (
  id: string,
  project_id: string | null,
  title: string,
  status = 'Todo',
  parent_task_id: string | null = null,
): Task =>
  ({
    id, project_id, parent_task_id, title, description: '', assignee_id: null, status,
    priority: '2', estimated_hours: null, due_date: null, dependency_ids: [],
    completion_criteria: '', notes: '', created_at: NOW, updated_at: NOW,
  }) as Task

/**
 * A known hierarchy: 2 initiatives, 4 projects (one unscoped),
 * 8 tasks (one orphan, one parent-linked orphan), 2 ideas.
 * p-big gathers 3 tasks (a cairn on the Map), p-solo exactly 1
 * (the smallest cairn), p-free 2; p-lone stands alone.
 */
function stubBundle(): VisionMapEntityBundle {
  return {
    ideas: [idea('idea-1', 'A held idea'), idea('idea-2', 'Another held idea')],
    initiatives: [ini('ini-a', 'Alpha initiative'), ini('ini-b', 'Beta initiative', 'Paused')],
    projects: [
      proj('p-big', 'ini-a', 'Big project'),
      proj('p-lone', 'ini-a', 'Lone project'),
      proj('p-solo', 'ini-b', 'Solo project'),
      proj('p-free', null, 'Free project'),
    ],
    tasks: [
      task('t-1', 'p-big', 'First task'),
      task('t-2', 'p-big', 'Second task', 'In Progress'),
      task('t-3', 'p-big', 'Third task'),
      task('t-4', 'p-solo', 'Only task'),
      task('t-5', 'p-free', 'Free task one'),
      task('t-6', 'p-free', 'Free task two'),
      task('t-orphan', null, 'Orphan task'),
      task('t-child', null, 'Child task', 'Todo', 't-1'),
    ],
  }
}

function stubLayout(foliage: ReadonlyMap<string, readonly string[]> = new Map()): GardenLayout {
  const bundle = stubBundle()
  const graph = buildLiveVisionMapGraph(bundle, [], undefined, {
    cairnThreshold: CAIRN_NARROW_THRESHOLD,
  })
  return buildGardenLayout(bundle, graph, foliage)
}

describe('the live layout — vegetation grammar on the soil', () => {
  it('stands a tree per initiative, a bush per project, a stalk per task', () => {
    const layout = stubLayout()
    const byForm = (f: string) => layout.plantings.filter((p) => p.form === f)
    expect(byForm('tree').map((p) => p.id).sort()).toEqual(['ini-a', 'ini-b'])
    expect(byForm('bush').map((p) => p.id).sort()).toEqual(['p-big', 'p-free', 'p-lone', 'p-solo'])
    expect(byForm('bamboo')).toHaveLength(8)
    // Every record entity stands exactly once on the soil.
    expect(layout.plantings).toHaveLength(2 + 4 + 8)
    expect(new Set(layout.plantings.map((p) => p.key)).size).toBe(layout.plantings.length)
  })

  it('keeps the hierarchy clustered: a project follows its initiative, its tasks follow it', () => {
    const layout = stubLayout()
    const order = layout.plantings.map((p) => p.id)
    // Alpha's cluster is contiguous: tree, Big bush + stalks, Lone bush.
    const a0 = order.indexOf('ini-a')
    // (Tasks sort by title inside their project — 'Child task'
    // leads Big project's stalks.)
    expect(order.slice(a0, a0 + 6)).toEqual(['ini-a', 'p-big', 't-child', 't-1', 't-2', 't-3'])
    expect(order[a0 + 6]).toBe('p-lone')
    // The orphan task stands in the last, loose cluster.
    expect(order[order.length - 1]).toBe('t-orphan')
  })

  it('stands every planting inside the plate, on its ground, never overlapping its neighbours', () => {
    const layout = stubLayout()
    for (const p of layout.plantings) {
      expect(p.cx - p.width / 2).toBeGreaterThanOrEqual(0)
      expect(p.cx + p.width / 2).toBeLessThanOrEqual(0.81)
      expect(p.groundY - p.height).toBeGreaterThanOrEqual(0.19)
      expect(p.groundY).toBeLessThanOrEqual(0.985)
      // Soil stands right of the channel (or in the upper
      // patch, left of the channel's top reach). Rows are
      // bottom-aligned, so an item's placement was fitted at
      // its row's top line — somewhere between its own top edge
      // and the tallest row-mate's; the invariant is that SOME
      // line in that span fits its width to a soil interval.
      let onSoil = false
      for (let yr = p.groundY - 0.05; yr <= p.groundY - p.height + 1e-9; yr += 0.005) {
        const onRightBank = p.cx - p.width / 2 >= channelXAt(yr) + 0.04
        const inPatch =
          yr >= 0.195 && yr <= 0.325 && p.cx + p.width / 2 <= channelXAt(yr) - 0.04
        if (onRightBank || inPatch) {
          onSoil = true
          break
        }
      }
      expect(onSoil).toBe(true)
    }
    const boxes = layout.plantings.map((p) => ({
      x0: p.cx - p.width / 2,
      x1: p.cx + p.width / 2,
      y0: p.groundY - p.height,
      y1: p.groundY,
    }))
    for (let a = 0; a < boxes.length; a++) {
      for (let b = a + 1; b < boxes.length; b++) {
        const A = boxes[a]
        const B = boxes[b]
        const overlap = A.x0 < B.x1 && B.x0 < A.x1 && A.y0 < B.y1 && B.y0 < A.y1
        expect(overlap).toBe(false)
      }
    }
  })

  it('stands every court item on the sand, left of the channel, never overlapping', () => {
    const layout = stubLayout()
    for (const c of layout.court) {
      expect(c.cx - c.width / 2).toBeGreaterThanOrEqual(0.02)
      // Fitted at its row's top line, like the soil (see above).
      let onSand = false
      for (let yr = c.groundY - 0.055; yr <= c.groundY - c.height + 1e-9; yr += 0.005) {
        if (yr >= 0.33 && c.cx + c.width / 2 <= channelXAt(yr) - 0.04) {
          onSand = true
          break
        }
      }
      expect(onSand).toBe(true)
      expect(c.groundY).toBeGreaterThanOrEqual(0.33)
      expect(c.groundY).toBeLessThanOrEqual(0.985)
    }
    const boxes = layout.court.map((c) => ({
      x0: c.cx - c.width / 2,
      x1: c.cx + c.width / 2,
      y0: c.groundY - c.height,
      y1: c.groundY,
    }))
    for (let a = 0; a < boxes.length; a++) {
      for (let b = a + 1; b < boxes.length; b++) {
        const A = boxes[a]
        const B = boxes[b]
        const overlap = A.x0 < B.x1 && B.x0 < A.x1 && A.y0 < B.y1 && B.y0 < A.y1
        expect(overlap).toBe(false)
      }
    }
  })

  it('an empty record grows an empty garden — no fixture under any failure', () => {
    const empty: VisionMapEntityBundle = { ideas: [], initiatives: [], projects: [], tasks: [] }
    const graph = buildLiveVisionMapGraph(empty, [], undefined, {
      cairnThreshold: CAIRN_NARROW_THRESHOLD,
    })
    const layout = buildGardenLayout(empty, graph, new Map())
    expect(layout.plantings).toEqual([])
    expect(layout.court).toEqual([])
  })
})

describe('the stone court — the Map’s collapse, stacked', () => {
  it('stacks a cairn where the Map collapses, a single stone where it does not', () => {
    const layout = stubLayout()
    const byId = new Map(layout.court.map((c) => [c.id, c]))
    // Initiatives are single stones.
    expect(byId.get('ini-a')?.kind).toBe('stone')
    expect(byId.get('ini-b')?.kind).toBe('stone')
    // A project with gathered members is a cairn: project + tasks.
    expect(byId.get('p-big')?.kind).toBe('cairn')
    expect(byId.get('p-big')?.memberCount).toBe(4)
    expect(byId.get('p-solo')?.kind).toBe('cairn')
    expect(byId.get('p-solo')?.memberCount).toBe(2)
    expect(byId.get('p-free')?.kind).toBe('cairn')
    expect(byId.get('p-free')?.memberCount).toBe(3)
    // A project standing alone is a single stone.
    expect(byId.get('p-lone')?.kind).toBe('stone')
    expect(byId.get('p-lone')?.memberCount).toBe(1)
    // The unscoped pseudo-initiative never stands as a stone.
    expect(layout.court.some((c) => c.id.includes('unscoped'))).toBe(false)
    // Ideas stand on neither ground (the object model gives
    // them no garden form — they are the Map's seeds).
    expect(layout.plantings.some((p) => p.id.startsWith('idea-'))).toBe(false)
    expect(layout.court.some((c) => c.id.startsWith('idea-'))).toBe(false)
  })

  it('a cairn’s pile is a real stack: stones above a base, capped like the Map’s render', () => {
    const layout = stubLayout()
    const cairn = layout.court.find((c) => c.id === 'p-big')!
    expect(cairn.pile.length).toBe(cairn.memberCount)
    // The base stone sits on the item's ground line; every
    // other stone's base is above it.
    const bases = cairn.pile.map((s) => s.baseY)
    expect(Math.max(...bases)).toBeCloseTo(cairn.groundY, 9)
    // Some stone's base stands above the ground line. The shared
    // wide profile nests its upper stones deep into the pocket
    // (that depth is what holds the silhouette to the garden
    // band), so the rise is smaller than the retired private
    // pile's — the band itself is pinned in cairnWideProfile.
    expect(cairn.pile.some((s) => s.baseY < cairn.groundY - 0.002)).toBe(true)
    // A single stone is a pile of one, on the ground.
    const stone = layout.court.find((c) => c.id === 'p-lone')!
    expect(stone.pile).toHaveLength(1)
    expect(stone.pile[0].baseY).toBeCloseTo(stone.groundY, 9)
    // The pile layout caps the rendered stones, not the count.
    const big = pileLayoutUnits(
      Array.from({ length: 40 }, (_, i) => ({
        id: `p-huge-m${i}`,
        kind: 'flower',
        activity: 0.5,
        createdAt: null,
      })),
      'cairn-p-huge',
    )
    expect(big.stones.length).toBe(CAIRN_RENDER_CAP)
  })

  it('every entity inside a cairn is still individually tappable on the soil', () => {
    const layout = stubLayout()
    const soilIds = new Set(layout.plantings.map((p) => p.id))
    for (const id of ['p-big', 't-1', 't-2', 't-3', 'p-solo', 't-4', 'p-free', 't-5', 't-6']) {
      expect(soilIds.has(id)).toBe(true)
    }
  })
})

describe('the stalk-height law (founder refinement, 2026-11-30)', () => {
  it('pins the mapping: untouched is shortest, more held readings strictly taller, clamped at the top', () => {
    expect(stalkHeightScale(0)).toBeCloseTo(STALK_MIN_SCALE, 9)
    expect(stalkHeightScale(1)).toBeGreaterThan(stalkHeightScale(0))
    expect(stalkHeightScale(2)).toBeGreaterThan(stalkHeightScale(1))
    expect(stalkHeightScale(STALK_FULL_VOLUME)).toBeCloseTo(STALK_MAX_SCALE, 9)
    // Clamped: any volume past the full mark renders the same.
    expect(stalkHeightScale(STALK_FULL_VOLUME + 5)).toBeCloseTo(STALK_MAX_SCALE, 9)
    expect(stalkHeightScale(10_000)).toBeCloseTo(STALK_MAX_SCALE, 9)
    // Monotonic across the whole range, and deterministic.
    let prev = -Infinity
    for (let v = 0; v <= 12; v++) {
      expect(stalkHeightScale(v)).toBeGreaterThanOrEqual(prev)
      expect(stalkHeightScale(v)).toBe(stalkHeightScale(v))
      prev = stalkHeightScale(v)
    }
  })

  it('a task with held readings grows a strictly taller stalk than an untouched one', () => {
    const foliage = new Map<string, readonly string[]>([
      ['t-2', ['mentor', 'guardian']],
      ['t-3', ['mentor', 'guardian', 'conductor', 'champion']],
    ])
    const layout = stubLayout(foliage)
    const h = (id: string) => layout.plantings.find((p) => p.id === id)!.height
    expect(h('t-2')).toBeGreaterThan(h('t-1'))
    expect(h('t-3')).toBeGreaterThan(h('t-2'))
    // No foliage read (the fail-soft path) → every stalk at the
    // minimum: the layout still stands entire.
    const bare = stubLayout(new Map())
    const bareHeights = new Set(
      bare.plantings.filter((p) => p.form === 'bamboo').map((p) => p.height),
    )
    expect(bareHeights.size).toBe(1)
  })
})

describe('the stream centreline', () => {
  it('traces the stream from its top entry to the bottom mouth', () => {
    expect(STREAM_CENTERLINE.length).toBeGreaterThan(8)
    let lastY = -1
    for (const [x, y] of STREAM_CENTERLINE) {
      expect(x).toBeGreaterThan(0.2)
      expect(x).toBeLessThan(0.85)
      expect(y).toBeGreaterThan(lastY)
      lastY = y
    }
    expect(STREAM_CENTERLINE[0][1]).toBeLessThan(0.25)
    expect(STREAM_CENTERLINE[STREAM_CENTERLINE.length - 1][1]).toBeGreaterThan(0.95)
  })
})

describe('the cover transform (founder correction, 2026-11-30)', () => {
  /* A tall phone viewport — the founder's own screen size class. */
  const PHONE = { w: 390, h: 844 }

  it('covers every corner of a 390×844 phone viewport — no plate edge shows', () => {
    const t = gardenCoverTransform(PHONE.w, PHONE.h)
    expect(t.layerW).toBeGreaterThanOrEqual(PHONE.w)
    expect(t.layerH).toBeGreaterThanOrEqual(PHONE.h)
    expect(t.layerW / PLATE_W).toBeCloseTo(t.scale, 9)
    expect(t.layerH / PLATE_H).toBeCloseTo(t.scale, 9)
    for (const [sx, sy] of [
      [0, 0],
      [PHONE.w, 0],
      [0, PHONE.h],
      [PHONE.w, PHONE.h],
    ]) {
      const nx = (sx - t.offsetX) / t.layerW
      const ny = (sy - t.offsetY) / t.layerH
      expect(nx).toBeGreaterThanOrEqual(0)
      expect(nx).toBeLessThanOrEqual(1)
      expect(ny).toBeGreaterThanOrEqual(0)
      expect(ny).toBeLessThanOrEqual(1)
    }
    expect(t.offsetX).toBeLessThanOrEqual(0)
    expect(t.offsetY).toBeLessThanOrEqual(0)
  })

  it('keeps the pavilion and the bridge in frame on the tall phone', () => {
    const t = gardenCoverTransform(PHONE.w, PHONE.h)
    for (const region of [PAVILION_REGION, BRIDGE_REGION]) {
      const [x0, y0] = platePointToScreen(t, region.x0, region.y0)
      const [x1, y1] = platePointToScreen(t, region.x1, region.y1)
      expect(x0).toBeGreaterThanOrEqual(0)
      expect(y0).toBeGreaterThanOrEqual(0)
      expect(x1).toBeLessThanOrEqual(PHONE.w)
      expect(y1).toBeLessThanOrEqual(PHONE.h)
    }
  })

  it('lands every planting and court item on screen at 390×844', () => {
    const t = gardenCoverTransform(PHONE.w, PHONE.h)
    const layout = stubLayout()
    for (const item of [...layout.plantings, ...layout.court]) {
      const [sx, sy] = platePointToScreen(t, item.cx, item.groundY)
      expect(sx).toBeGreaterThan(0)
      expect(sx).toBeLessThan(PHONE.w)
      expect(sy).toBeGreaterThan(0)
      expect(sy).toBeLessThan(PHONE.h)
    }
    for (const [nx, ny] of STREAM_CENTERLINE) {
      const [sx, sy] = platePointToScreen(t, nx, ny)
      expect(sx).toBeGreaterThan(0)
      expect(sx).toBeLessThan(PHONE.w)
      expect(sy).toBeGreaterThanOrEqual(0)
      expect(sy).toBeLessThanOrEqual(PHONE.h)
    }
  })

  it('covers wide and short viewports too, anchored on the same heart', () => {
    for (const view of [
      { w: 1440, h: 900 },
      { w: 760, h: 880 },
      { w: 844, h: 390 },
    ]) {
      const t = gardenCoverTransform(view.w, view.h)
      expect(t.layerW).toBeGreaterThanOrEqual(view.w)
      expect(t.layerH).toBeGreaterThanOrEqual(view.h)
      expect(t.offsetX).toBeLessThanOrEqual(0)
      expect(t.offsetY).toBeLessThanOrEqual(0)
      expect(t.offsetX + t.layerW).toBeGreaterThanOrEqual(view.w)
      expect(t.offsetY + t.layerH).toBeGreaterThanOrEqual(view.h)
      const [fx, fy] = platePointToScreen(t, 0.405, 0.31)
      expect(fx).toBeGreaterThanOrEqual(0)
      expect(fx).toBeLessThanOrEqual(view.w)
      expect(fy).toBeGreaterThanOrEqual(0)
      expect(fy).toBeLessThanOrEqual(view.h)
    }
  })
})

describe('tentative population carriage', () => {
  it('an unstaged garden sends only the sheet', () => {
    expect(gardenChatContext(null)).toEqual({ sheet_type: 'rumi_garden' })
  })

  it('a staged planting rides the factual focus fields under its real VE type and id', () => {
    expect(gardenChatContext({ kind: 'planting', veType: 'project', id: 'p-big' })).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'project',
      entity_id: 'p-big',
    })
    expect(gardenChatContext({ kind: 'planting', veType: 'task', id: 't-2' })).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'task',
      entity_id: 't-2',
    })
  })

  it('a staged court item rides the same seam; the stream keeps its feature focus', () => {
    expect(gardenChatContext({ kind: 'court', veType: 'project', id: 'p-big' })).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'project',
      entity_id: 'p-big',
    })
    expect(gardenChatContext({ kind: 'stream' })).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'garden_feature',
      entity_id: 'stream',
    })
  })

  it('names the staged thing for the chat chip with its real name and status', () => {
    const layout = stubLayout()
    expect(focusLabel(layout, { kind: 'planting', veType: 'project', id: 'p-big' })).toBe(
      'Big project · Active',
    )
    expect(focusLabel(layout, { kind: 'planting', veType: 'task', id: 't-2' })).toBe(
      'Second task · In Progress',
    )
    expect(focusLabel(layout, { kind: 'court', veType: 'initiative', id: 'ini-b' })).toBe(
      'Beta initiative · Paused',
    )
    expect(focusLabel(layout, { kind: 'stream' })).toBe('The stream')
  })

  it('compares focuses by kind, type and id (the set-it-down toggle)', () => {
    const a = { kind: 'planting', veType: 'project', id: 'p-big' } as const
    expect(sameFocus(a, { kind: 'planting', veType: 'project', id: 'p-big' })).toBe(true)
    expect(sameFocus(a, { kind: 'court', veType: 'project', id: 'p-big' })).toBe(false)
    expect(sameFocus(a, { kind: 'planting', veType: 'task', id: 'p-big' })).toBe(false)
    expect(sameFocus({ kind: 'stream' }, { kind: 'stream' })).toBe(true)
    expect(sameFocus(null, null)).toBe(true)
    expect(sameFocus({ kind: 'stream' }, null)).toBe(false)
  })

  it('keeps one conversation for the garden', () => {
    expect(GARDEN_CONVERSATION_ID).toBe('rumi-garden:garden')
  })
})

describe('the sky backdrop rect (founder correction, 2026-11-30)', () => {
  it('covers the viewport on both axes, at the plate’s own aspect', () => {
    for (const [w, h] of [
      [390, 844],
      [1440, 900],
      [760, 880],
      [844, 390],
    ]) {
      const r = skyBackdropRect(w, h)
      expect(r.width).toBeGreaterThanOrEqual(w)
      expect(r.height).toBeGreaterThanOrEqual(h)
      expect(Math.min(r.width - w, r.height - h)).toBeCloseTo(0, 6)
      expect(r.width / r.height).toBeCloseTo(SKY_PLATE_W / SKY_PLATE_H, 9)
      expect(r.left).toBeCloseTo((w - r.width) / 2, 6)
      expect(r.top).toBeCloseTo((h - r.height) / 2, 6)
    }
  })

  it('at phone size the plate fits the height and overflows the sides', () => {
    const r = skyBackdropRect(390, 844)
    expect(r.width).toBeCloseTo(562.7, 0)
    expect(r.height).toBeCloseTo(844, 6)
    expect(r.top).toBeCloseTo(0, 6)
    expect(r.left).toBeLessThan(0)
  })
})

describe('the layout at the founder’s census scale', () => {
  // The court's piles are seated by the shared cairn process's
  // contact search (Consolidation Ruling 2) — real search work,
  // ~seconds at census scale, where the retired private pile was
  // a closed-form stack. The timeout carries that cost honestly.
  it('stands the whole record — 4 initiatives, 31 projects, 128 tasks — entire and unoverlapped', { timeout: 120_000 }, () => {
    const bundle: VisionMapEntityBundle = { ideas: [], initiatives: [], projects: [], tasks: [] }
    for (let i = 0; i < 4; i++) bundle.initiatives.push(ini(`ci-${i}`, `Census initiative ${i}`))
    let t = 0
    for (let p = 0; p < 31; p++) {
      const pid = `cp-${p}`
      bundle.projects.push(proj(pid, `ci-${p % 4}`, `Census project ${p}`))
      // Uneven task distribution: some projects bare, some full.
      const n = [0, 1, 3, 7, 12][p % 5]
      for (let k = 0; k < n && t < 128; k++) {
        bundle.tasks.push(task(`ct-${t}`, pid, `Census task ${t}`))
        t++
      }
    }
    while (t < 128) {
      bundle.tasks.push(task(`ct-${t}`, 'cp-4', `Census task ${t}`))
      t++
    }
    const foliage = new Map<string, readonly string[]>()
    bundle.tasks.forEach((tk, i) => {
      if (i % 2 === 0) foliage.set(tk.id, ['mentor', 'guardian', 'conductor'].slice(0, (i % 3) + 1))
    })
    const graph = buildLiveVisionMapGraph(bundle, [], undefined, {
      cairnThreshold: CAIRN_NARROW_THRESHOLD,
    })
    const layout = buildGardenLayout(bundle, graph, foliage)
    expect(layout.plantings.filter((p) => p.form === 'tree')).toHaveLength(4)
    expect(layout.plantings.filter((p) => p.form === 'bush')).toHaveLength(31)
    expect(layout.plantings.filter((p) => p.form === 'bamboo')).toHaveLength(128)
    // Every initiative and every project stands exactly once
    // on the court (stone or cairn).
    expect(layout.court).toHaveLength(4 + 31)
    expect(layout.court.filter((c) => c.kind === 'cairn').length).toBeGreaterThan(0)
    const noOverlap = (items: Array<{ cx: number; width: number; groundY: number; height: number }>) => {
      const boxes = items.map((p) => ({
        x0: p.cx - p.width / 2,
        x1: p.cx + p.width / 2,
        y0: p.groundY - p.height,
        y1: p.groundY,
      }))
      for (let a = 0; a < boxes.length; a++) {
        for (let b = a + 1; b < boxes.length; b++) {
          const A = boxes[a]
          const B = boxes[b]
          if (A.x0 < B.x1 && B.x0 < A.x1 && A.y0 < B.y1 && B.y0 < A.y1) return false
        }
      }
      return true
    }
    expect(noOverlap(layout.plantings)).toBe(true)
    expect(noOverlap(layout.court)).toBe(true)
    for (const item of [...layout.plantings, ...layout.court]) {
      expect(item.groundY).toBeLessThanOrEqual(0.985)
      expect(item.cx + item.width / 2).toBeLessThanOrEqual(0.81)
      expect(item.cx - item.width / 2).toBeGreaterThanOrEqual(0)
    }
    // The biggest cairn carries its true count, render-capped.
    const biggest = layout.court.reduce((a, b) => (b.memberCount > a.memberCount ? b : a))
    expect(biggest.memberCount).toBeGreaterThan(CAIRN_RENDER_CAP)
    expect(biggest.pile.length).toBe(CAIRN_RENDER_CAP)
  })
})

describe('the fixture is gone', () => {
  it('no Scene 1 fixture name can appear anywhere in the live layout', () => {
    const layout = stubLayout()
    const text = JSON.stringify(layout)
    for (const name of ['Winter client season', 'Spring market stall', 'The small stone']) {
      expect(text).not.toContain(name)
    }
  })
})
