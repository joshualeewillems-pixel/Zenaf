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
 *   other half of the stage-scale law — the tree is the subject),
 *   measured on the wood geometry AND on the sumi geometry (the
 *   register of the tree the founder actually tapped);
 * - the Shelf (founder correction, 2026-11-30): boards along the
 *   fence line, trees standing on them in shelf order along the
 *   walk, the walk's length sized by the record — the fence
 *   dynamic's one home. The Bench itself is a still room and
 *   paints this layout at pan 0 only.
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
  drawShelfRoom,
  PARALLAX,
  POT_BASE_Y,
  sceneryLayout,
  shelfLayout,
  SHELF_BOARD_TOPS,
  SHELF_RISE,
  SHELF_SPACING,
  SHELF_TREE_SCALE,
  TABLE_WIDTH_FRACTION,
  type BenchSceneryImages,
} from './scenery'
import {
  buildInitiativeTree,
  buildLooseTaskTree,
  type BenchEntities,
  type BenchProposal,
  type BenchTreeModel,
} from './benchLogic'
import type { Initiative, Project, Task } from '../vision-execution/types'

/** A representative walked stretch for the shared room layout. */
const WALK = 420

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

describe('sceneryLayout — walking the fence line (the Shelf)', () => {
  it('clamps the pan to the walked stretch', () => {
    expect(clampPan(-50, WALK)).toBe(0)
    expect(clampPan(WALK + 50, WALK)).toBe(WALK)
    expect(clampPan(120, WALK)).toBe(120)
  })

  it.each([0, 137, WALK])('the fence tiles cover the frame at pan %i, contiguously', (pan) => {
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
    for (const pan of [0, 137, WALK]) {
      const { bg } = sceneryLayout(pan, SCENE_W, SCENE_H)
      expect(bg.x).toBeCloseTo(-pan * PARALLAX, 6)
      expect(bg.x).toBeLessThanOrEqual(0)
      expect(bg.x + bg.w).toBeGreaterThanOrEqual(SCENE_W)
      expect(bg.y).toBe(0)
      expect(bg.h).toBe(SCENE_H)
    }
  })

  it('on a long walk the background pins at its right edge instead of exposing the frame', () => {
    const { bg } = sceneryLayout(6000, SCENE_W, SCENE_H)
    expect(bg.x + bg.w).toBeCloseTo(SCENE_W, 6)
    expect(bg.x).toBeLessThan(0)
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

  function canopyFraction(tree: BenchTreeModel): number {
    let minY = Number.POSITIVE_INFINITY
    for (const w of tree.grown.wood) for (const [, y] of w.pts) minY = Math.min(minY, y)
    for (const t of tree.grown.recordTwigs) for (const [, y] of t.pts) minY = Math.min(minY, y)
    for (const pads of tree.grown.padsByHandle.values()) {
      for (const p of pads) minY = Math.min(minY, p.c[1] - p.ry)
    }
    for (const p of tree.grown.bridges) minY = Math.min(minY, p.c[1] - p.ry)
    return (POT_BASE_Y - minY) / SCENE_H
  }

  it('a representative grown tree spans at least half the frame height, canopy to pot base', () => {
    expect(canopyFraction(representativeTree())).toBeGreaterThanOrEqual(0.5)
  })

  it('the same law, measured on the SUMI geometry — the register of the tree the founder tapped', () => {
    // A loose task: Steward terrain, no Vision Execution structure
    // attached — the sumi register. Its grown geometry is what
    // actually renders on the bench for such a tree.
    const tree = buildLooseTaskTree(
      task({ id: 'LT1', project_id: null, title: 'Make dentist appointment for next Tuesday' }),
    )
    expect(tree.register).toBe('sumi')
    expect(canopyFraction(tree)).toBeGreaterThanOrEqual(0.5)
  })
})

describe('shelfLayout — boards along the fence line', () => {
  it('an empty shelf has no placements and no walk', () => {
    const layout = shelfLayout(0, SCENE_W)
    expect(layout.placements).toEqual([])
    expect(layout.panMax).toBe(0)
  })

  it('a few trees fit one screen: no walk needed', () => {
    const layout = shelfLayout(3, SCENE_W)
    expect(layout.placements).toHaveLength(3)
    expect(layout.panMax).toBe(0)
    for (const p of layout.placements) {
      expect(p.worldX - SHELF_SPACING / 2).toBeGreaterThanOrEqual(0)
      expect(p.worldX + SHELF_SPACING / 2).toBeLessThanOrEqual(SCENE_W)
    }
  })

  it('trees alternate boards, and reading the line left to right reads the shelf in order', () => {
    const layout = shelfLayout(9, SCENE_W)
    expect(layout.placements.map((p) => p.board)).toEqual([0, 1, 0, 1, 0, 1, 0, 1, 0])
    const byX = [...layout.placements].sort((a, b) => a.worldX - b.worldX)
    expect(byX.map((p) => p.index)).toEqual([0, 1, 2, 3, 4, 5, 6, 7, 8])
    // neighbours on the same board stand one spacing apart
    for (const board of [0, 1] as const) {
      const xs = layout.placements.filter((p) => p.board === board).map((p) => p.worldX)
      for (let i = 1; i < xs.length; i++) expect(xs[i] - xs[i - 1]).toBeCloseTo(SHELF_SPACING, 6)
    }
    // the lower board is offset by half a spacing
    const firstUpper = layout.placements.find((p) => p.board === 0)!
    const firstLower = layout.placements.find((p) => p.board === 1)!
    expect(firstLower.worldX - firstUpper.worldX).toBeCloseTo(SHELF_SPACING / 2, 6)
  })

  it('every tree stands on its board: pot base on the board top, canopy clear of the board above', () => {
    const layout = shelfLayout(9, SCENE_W)
    for (const p of layout.placements) {
      expect(p.boardTopY).toBe(SHELF_BOARD_TOPS[p.board])
      // the canopy rises above the board it stands on, inside the frame
      expect(p.boardTopY - SHELF_RISE * SHELF_TREE_SCALE).toBeGreaterThan(0)
    }
    // a lower tree's canopy stays below the upper board's underside
    const lowerCanopyTop = SHELF_BOARD_TOPS[1] - SHELF_RISE * SHELF_TREE_SCALE
    expect(lowerCanopyTop).toBeGreaterThan(SHELF_BOARD_TOPS[0] + 15)
    // both boards stand on the fence band the room paints (y 64–464)
    for (const top of SHELF_BOARD_TOPS) {
      expect(top).toBeGreaterThan(64)
      expect(top).toBeLessThanOrEqual(464)
    }
  })

  it('the walk is sized by the record: the last tree reaches the frame with its margin', () => {
    const layout = shelfLayout(9, SCENE_W)
    expect(layout.panMax).toBeGreaterThan(0)
    const last = layout.placements[layout.placements.length - 1]
    const screenX = last.worldX - layout.panMax
    expect(screenX).toBeGreaterThan(0)
    expect(screenX + SHELF_SPACING / 2).toBeLessThanOrEqual(SCENE_W)
  })
})

describe('drawShelfRoom — the room without the table', () => {
  it('paints background, fence tiles, apron — and NO table', () => {
    const draws: string[] = []
    const ctx = {
      drawImage(img: { __name: string }) {
        draws.push(img.__name)
      },
    }
    const named = (name: string) => ({ __name: name }) as unknown as HTMLImageElement
    const images: BenchSceneryImages = {
      bg: named('bg'),
      fence: named('fence'),
      apron: named('apron'),
      table: named('table'),
    }
    drawShelfRoom(ctx as unknown as CanvasRenderingContext2D, images, 137, SCENE_W, SCENE_H)
    expect(draws[0]).toBe('bg')
    expect(draws[draws.length - 1]).toBe('apron')
    expect(draws.filter((k) => k === 'fence').length).toBeGreaterThanOrEqual(2)
    expect(draws).not.toContain('table')
  })
})
