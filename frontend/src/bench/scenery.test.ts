/**
 * The shared scenery — structural verification of the founder's
 * construction (2026-11-29) as integrated into the live Bench:
 *
 * - stage scale: Severine's table spans ~92% of the frame width,
 *   centred, its slab surface on the line the tree's pot stands on;
 * - the fence tiles cover the frame at every pan, seamlessly, and
 *   the background's parallax drift never exposes an edge;
 * - the apron is the scene's one ground, full width at the foot;
 * - drawScenery paints back-to-front: background, fence, apron,
 *   table (the pot is paint.ts's, over the table);
 * - the grown tree itself: on a representative record its canopy
 *   to pot-base extent is at least half the frame height (the
 *   other half of the stage-scale law — the tree is the subject).
 *
 * The table's feet landing past the frame's bottom edge is asserted
 * as the documented conflict (see scenery.ts): at 92% width with
 * the slab on the pot's line, the wide low painting cannot also
 * show its feet inside the fixed 800×676 scene.
 */
import { describe, it, expect } from 'vitest'
import { SCENE_H, SCENE_W } from './paint'
import {
  clampPan,
  drawScenery,
  PAN_MAX,
  PARALLAX,
  POT_BASE_Y,
  sceneryLayout,
  TABLE_WIDTH_FRACTION,
  type BenchSceneryImages,
} from './scenery'
import { buildInitiativeTree, type BenchEntities, type BenchProposal, type BenchTreeModel } from './benchLogic'
import type { Initiative, Project, Task } from '../vision-execution/types'

describe('sceneryLayout — stage scale', () => {
  it("Severine's table spans ~92% of the frame width, centred", () => {
    const layout = sceneryLayout(0, SCENE_W, SCENE_H)
    const contentW = (1346 - 187) * layout.tableScale
    expect(contentW / SCENE_W).toBeCloseTo(TABLE_WIDTH_FRACTION, 3)
    const contentLeft = layout.table.x + 187 * layout.tableScale
    const contentRight = layout.table.x + 1346 * layout.tableScale
    expect(contentLeft).toBeCloseTo((SCENE_W - contentW) / 2, 6)
    expect(contentRight).toBeCloseTo(SCENE_W - (SCENE_W - contentW) / 2, 6)
    expect(contentLeft).toBeGreaterThan(0)
    expect(contentRight).toBeLessThan(SCENE_W)
  })

  it("the slab's top edge sits on the pot's line", () => {
    const layout = sceneryLayout(0, SCENE_W, SCENE_H)
    expect(layout.tableSlabTopY).toBeLessThan(POT_BASE_Y)
    expect(POT_BASE_Y - layout.tableSlabTopY).toBeLessThan(20)
  })

  it('documents the feet conflict: at stage scale the feet fall past the frame', () => {
    const layout = sceneryLayout(0, SCENE_W, SCENE_H)
    expect(layout.tableFeetY).toBeGreaterThan(SCENE_H)
  })
})

describe('sceneryLayout — walking the fence line', () => {
  it('clamps the pan to the walked stretch', () => {
    expect(clampPan(-50)).toBe(0)
    expect(clampPan(PAN_MAX + 50)).toBe(PAN_MAX)
    expect(clampPan(120)).toBe(120)
  })

  it.each([0, 137, PAN_MAX])('the fence tiles cover the frame at pan %i, contiguously', (pan) => {
    const { fenceTiles } = sceneryLayout(pan, SCENE_W, SCENE_H)
    expect(fenceTiles.length).toBeGreaterThanOrEqual(2)
    expect(fenceTiles[0].x).toBeLessThanOrEqual(0)
    const last = fenceTiles[fenceTiles.length - 1]
    expect(last.x + last.w).toBeGreaterThanOrEqual(SCENE_W)
    for (let i = 1; i < fenceTiles.length; i++) {
      expect(fenceTiles[i].x).toBeCloseTo(fenceTiles[i - 1].x + fenceTiles[i - 1].w, 6)
      expect(fenceTiles[i].y).toBe(fenceTiles[0].y)
      expect(fenceTiles[i].h).toBe(fenceTiles[0].h)
    }
  })

  it('the background drifts at the parallax fraction and never exposes an edge', () => {
    for (const pan of [0, 137, PAN_MAX]) {
      const { bg } = sceneryLayout(pan, SCENE_W, SCENE_H)
      expect(bg.x).toBeCloseTo(-pan * PARALLAX, 6)
      expect(bg.x).toBeLessThanOrEqual(0)
      expect(bg.x + bg.w).toBeGreaterThanOrEqual(SCENE_W)
      expect(bg.y).toBe(0)
      expect(bg.h).toBe(SCENE_H)
    }
  })

  it('the apron is one ground: full width, foot on the frame bottom', () => {
    const { apron } = sceneryLayout(200, SCENE_W, SCENE_H)
    expect(apron.x).toBe(0)
    expect(apron.w).toBe(SCENE_W)
    expect(apron.y + apron.h).toBe(SCENE_H)
  })
})

describe('drawScenery — back-to-front order', () => {
  it('paints background, fence tiles, apron, table — in that order', () => {
    const draws: Array<{ img: string; x: number; y: number; w: number; h: number }> = []
    const ctx = {
      drawImage(img: { __name: string }, x: number, y: number, w: number, h: number) {
        draws.push({ img: img.__name, x, y, w, h })
      },
    }
    const named = (name: string) => ({ __name: name }) as unknown as HTMLImageElement
    const images: BenchSceneryImages = {
      bg: named('bg'),
      fence: named('fence'),
      apron: named('apron'),
      table: named('table'),
    }
    drawScenery(ctx as unknown as CanvasRenderingContext2D, images, 137, SCENE_W, SCENE_H)
    const kinds = draws.map((d) => d.img)
    expect(kinds[0]).toBe('bg')
    expect(kinds[kinds.length - 2]).toBe('apron')
    expect(kinds[kinds.length - 1]).toBe('table')
    expect(kinds.filter((k) => k === 'fence').length).toBeGreaterThanOrEqual(2)
    expect(kinds.indexOf('apron')).toBeGreaterThan(kinds.lastIndexOf('fence'))
    const layout = sceneryLayout(137, SCENE_W, SCENE_H)
    const tableDraw = draws[draws.length - 1]
    expect(tableDraw.x).toBeCloseTo(layout.table.x, 6)
    expect(tableDraw.y).toBeCloseTo(layout.table.y, 6)
    expect(tableDraw.w).toBeCloseTo(layout.table.w, 6)
  })
})

describe('the stage-scale law — the tree is the subject', () => {
  function task(partial: Partial<Task> & { id: string }): Task {
    return {
      project_id: 'B1', parent_task_id: null, title: partial.id, description: '',
      assignee_id: null, status: 'Todo', priority: '', estimated_hours: null,
      due_date: null, dependency_ids: [], completion_criteria: '', notes: '',
      created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
      seat_ref: '', origin_seat: null, origin_conversation_id: null,
      origin_message_id: null, responsible_seat: null, ...partial,
    }
  }

  function representativeTree(): BenchTreeModel {
    const ini: Initiative = {
      id: 'ini-b', source_idea_id: null, title: 'Workshop season', brief: '',
      status: 'Active', owner_id: null, evaluation_priority: null, estimated_cost_ai: '',
      estimated_timeframe_ai: '', philosophical_alignment_ai: '', next_step_ai: '',
      required_assets: [], dependencies: '', risks: '', recommendation: '',
      kill_criteria: '', notes: '', created_at: '2026-05-01T00:00:00',
      updated_at: '2026-05-01T00:00:00',
    }
    const base: Project = {
      id: 'B1', initiative_id: 'ini-b', title: 'Winter client season', brief: '',
      status: 'Active', owner_id: null, supporting_owner_ids: [], priority: '',
      start_date: null, end_date: null, estimated_weekly_hours: null, next_step_ai: '',
      notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
    }
    const b2: Project = { ...base, id: 'B2', title: 'Workshop refit' }
    const entities: BenchEntities = {
      ideas: [],
      initiatives: [ini],
      projects: [base, b2],
      tasks: [
        task({ id: 'B1-T1', title: 'Confirm Saturday bookings', status: 'In Progress' }),
        task({ id: 'B1-T2', title: 'Order timber' }),
        task({ id: 'B2-T1', project_id: 'B2', title: 'Strip the old benches' }),
        task({ id: 'B2-T2', project_id: 'B2', title: 'Rewire the bench sockets', status: 'Parked' }),
      ],
    }
    return buildInitiativeTree(ini, entities, new Map<string, BenchProposal[]>())
  }

  it('a representative grown tree spans at least half the frame height, canopy to pot base', () => {
    const tree = representativeTree()
    let minY = Number.POSITIVE_INFINITY
    for (const w of tree.grown.wood) for (const [, y] of w.pts) minY = Math.min(minY, y)
    for (const t of tree.grown.recordTwigs) for (const [, y] of t.pts) minY = Math.min(minY, y)
    for (const pads of tree.grown.padsByHandle.values()) {
      for (const p of pads) minY = Math.min(minY, p.c[1] - p.ry)
    }
    for (const p of tree.grown.bridges) minY = Math.min(minY, p.c[1] - p.ry)
    const fraction = (POT_BASE_Y - minY) / SCENE_H
    expect(fraction).toBeGreaterThanOrEqual(0.5)
  })
})
