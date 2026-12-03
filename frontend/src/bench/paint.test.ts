/**
 * Painting verification — structural, against a recording 2D context.
 *
 * jsdom has no canvas rasteriser, so this suite records every fill
 * the painters issue and checks the foliage rule at the level that
 * matters: blossom tint fills in a discussing seat's colour appear
 * ONLY for the branch whose record carries discussion evidence, and
 * no foliage fills at all appear for an undiscussed tree. (Geometry
 * itself is proven in growth.test.ts; on-device painting is the
 * founder's acceptance.)
 */
import { describe, it, expect } from 'vitest'
import type { Initiative, Project, Task } from '../vision-execution/types'
import { seatTint, TINTS } from './growth'
import { SEAT_COLORS, hexToRgbTuple } from '../council/colors'
import { paintScene, type SceneModel } from './paint'
import {
  buildInitiativeTree,
  buildLooseTaskTree,
  buildProjectTree,
  type BenchEntities,
  type BenchProposal,
  type BenchTreeModel,
} from './benchLogic'

class RecordingContext {
  fills: string[] = []
  strokes: string[] = []
  rects: string[] = []
  clears = 0
  fillStyle: string | CanvasGradient | CanvasPattern = ''
  strokeStyle: string | CanvasGradient | CanvasPattern = ''
  lineWidth = 1
  lineCap: CanvasLineCap = 'butt'
  globalAlpha = 1
  save() {}
  restore() {}
  beginPath() {}
  moveTo() {}
  lineTo() {}
  closePath() {}
  clip() {}
  clearRect() {
    this.clears += 1
  }
  fillRect() {
    this.fills.push(String(this.fillStyle))
    this.rects.push(String(this.fillStyle))
  }
  fill() {
    this.fills.push(String(this.fillStyle))
  }
  stroke() {
    this.strokes.push(String(this.strokeStyle))
  }
  ellipse() {}
  arc() {}
  setTransform() {}
}

function task(partial: Partial<Task> & { id: string }): Task {
  return {
    project_id: 'p1', parent_task_id: null, title: partial.id, description: '',
    assignee_id: null, status: 'Todo', priority: '', estimated_hours: null,
    due_date: null, dependency_ids: [], completion_criteria: '', notes: '',
    created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
    seat_ref: '', origin_seat: null, origin_conversation_id: null,
    origin_message_id: null, responsible_seat: null, ...partial,
  }
}

const PROJECT: Project = {
  id: 'p1', initiative_id: null, title: 'Winter client season', brief: '',
  status: 'Active', owner_id: null, supporting_owner_ids: [], priority: '',
  start_date: null, end_date: null, estimated_weekly_hours: null,
  next_step_ai: '', notes: '', created_at: '2026-05-01T00:00:00',
  updated_at: '2026-05-01T00:00:00',
}

function sceneForTree(tree: BenchTreeModel): SceneModel {
  return {
    grown: tree.grown,
    register: tree.register,
    elementsByHandle: tree.elementsByHandle,
    discussion: tree.discussion,
    branches: tree.branches.map((b) => ({ id: b.id, jin: b.jin, widthScale: 1, wireSeatColour: null })),
    twigs: tree.twigs.map((t) => ({ id: t.id, jin: t.jin, widthScale: 1, wireSeatColour: null })),
    footing: tree.footing,
    showExploratory: true,
    selectedId: null,
    pencil: null,
  }
}

function sceneFor(tasks: Task[]): SceneModel {
  const entities: BenchEntities = { ideas: [], initiatives: [], projects: [PROJECT], tasks }
  const tree = buildProjectTree(PROJECT, entities, new Map<string, BenchProposal[]>())
  return sceneForTree(tree)
}

describe('paintScene — foliage is neutral pink, from the structure (Rulings 3+6)', () => {
  const discussed = task({
    id: 't-discussed', title: 'Order timber',
    origin_seat: 'guardian', origin_conversation_id: 'talk-123', origin_message_id: 'm-9',
  })
  const plain = task({ id: 't-plain', title: 'Confirm bookings' })
  const other = task({ id: 't-other', title: 'Invoice the job', status: 'In Progress' })

  const neutralPrefixes = Object.values(TINTS).flatMap(([petal, centre]) => [
    `rgba(${petal[0]},${petal[1]},${petal[2]},`,
    `rgba(${centre[0]},${centre[1]},${centre[2]},`,
  ])
  const seatPrefixes = [
    ...['Rumi', 'Valen', 'Maeve', 'Jynx', 'Lucian', 'Aria'].map((seat) => {
      const [petal, centre] = seatTint(TINTS[1][0], TINTS[1][1], seat)
      return [`rgba(${petal[0]},${petal[1]},${petal[2]},`, `rgba(${centre[0]},${centre[1]},${centre[2]},`]
    }).flat(),
    ...Object.values(SEAT_COLORS).map((hex) => {
      const [r, g, b] = hexToRgbTuple(hex)
      return `rgba(${r},${g},${b},`
    }),
  ]
  const neutralFills = (ctx: RecordingContext) =>
    ctx.fills.filter((f) => neutralPrefixes.some((p) => f.startsWith(p)))
  const seatFills = (ctx: RecordingContext) =>
    ctx.fills.filter((f) => seatPrefixes.some((p) => f.startsWith(p)))

  it('paints neutral pink blossom fills on a discussed tree — and no seat-tinted fill anywhere', () => {
    const ctx = new RecordingContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, sceneFor([discussed, plain, other]))
    expect(neutralFills(ctx).length).toBeGreaterThan(0)
    expect(seatFills(ctx)).toEqual([])
  })

  it('paints foliage from the structure alone when NO twig carries discussion evidence (canopy path)', () => {
    const ctx = new RecordingContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, sceneFor([plain, other]))
    expect(neutralFills(ctx).length).toBeGreaterThan(0)
    expect(seatFills(ctx)).toEqual([])
    expect(ctx.fills.length).toBeGreaterThan(10)
  })

  it('Gate 0: on an initiative tree, foliage paints neutral — attention changes nothing about it', () => {
    const ini: Initiative = {
      id: 'ini-b', source_idea_id: null, title: 'Workshop season', brief: '',
      status: 'Active', owner_id: null, evaluation_priority: null, estimated_cost_ai: '',
      estimated_timeframe_ai: '', philosophical_alignment_ai: '', next_step_ai: '',
      required_assets: [], dependencies: '', risks: '', recommendation: '',
      kill_criteria: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
    }
    const b1: Project = { ...PROJECT, id: 'B1', initiative_id: 'ini-b', title: 'Winter client season' }
    const b2: Project = { ...PROJECT, id: 'B2', initiative_id: 'ini-b', title: 'Workshop refit' }
    const entities: BenchEntities = {
      ideas: [],
      initiatives: [ini],
      projects: [b1, b2],
      tasks: [
        task({ id: 'B1-T1', project_id: 'B1', title: 'Confirm Saturday bookings', status: 'In Progress' }),
        task({
          id: 'B1-T2', project_id: 'B1', title: 'Order timber',
          origin_seat: 'guardian', origin_conversation_id: 'talk-b1', origin_message_id: 'm-1',
        }),
        task({ id: 'B2-T1', project_id: 'B2', title: 'Strip the old benches' }),
        task({
          id: 'B2-T2', project_id: 'B2', title: 'Rewire the bench sockets', status: 'Parked',
          origin_seat: 'guardian', origin_conversation_id: 'talk-b2', origin_message_id: 'm-2',
        }),
      ],
    }
    const tree = buildInitiativeTree(ini, entities, new Map<string, BenchProposal[]>())
    const ctx = new RecordingContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, sceneForTree(tree))
    expect(neutralFills(ctx).length).toBeGreaterThan(0)
    expect(seatFills(ctx)).toEqual([])
  })
})

describe('paintScene — the room serves every register (founder correction, 2026-11-30)', () => {
  const PAPER_FILL = 'rgba(243,236,220,1)'
  const SUMI_FILL = 'rgba(247,241,222,1)'
  const woodTasks = [
    task({ id: 't-a', title: 'Confirm bookings' }),
    task({ id: 't-b', title: 'Invoice the job', status: 'In Progress' }),
  ]

  function sumiTree(): BenchTreeModel {
    return buildLooseTaskTree(task({ id: 't-loose', project_id: null, title: 'Normalize the UI mapping' }))
  }

  it('a SUMI tree with an underlay paints the room, not the paper card', () => {
    let underlayPainted = false
    const ctx = new RecordingContext()
    const model: SceneModel = {
      ...sceneForTree(sumiTree()),
      underlay: () => {
        underlayPainted = true
      },
    }
    expect(model.register).toBe('sumi')
    paintScene(ctx as unknown as CanvasRenderingContext2D, model)
    expect(underlayPainted).toBe(true)
    // no opaque ground fill anywhere — the tree stands in the room
    expect(ctx.rects).not.toContain(SUMI_FILL)
    expect(ctx.rects).not.toContain(PAPER_FILL)
    // the ink pot still paints, over the table
    expect(ctx.fills).toContain('rgba(26,24,22,0.95)')
  })

  it('a WOOD tree with an underlay likewise paints no paper fill', () => {
    let underlayPainted = false
    const ctx = new RecordingContext()
    const model: SceneModel = {
      ...sceneFor(woodTasks),
      underlay: () => {
        underlayPainted = true
      },
    }
    expect(model.register).toBe('wood')
    paintScene(ctx as unknown as CanvasRenderingContext2D, model)
    expect(underlayPainted).toBe(true)
    expect(ctx.rects).not.toContain(PAPER_FILL)
    // the terracotta pot still paints, over the table
    expect(ctx.fills).toContain('rgba(162,103,74,1)')
  })

  it('without an underlay the scene paints its plain ground, exactly as before', () => {
    const ctx = new RecordingContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, sceneForTree(sumiTree()))
    expect(ctx.rects).toContain(SUMI_FILL)
  })
})

describe('paintScene — bare composition (the Shelf)', () => {
  it('paints only the tree: no ground fill, no clear, no underlay — the caller composes the room', () => {
    let underlayPainted = false
    const ctx = new RecordingContext()
    const model: SceneModel = {
      ...sceneFor([
        task({ id: 't-a', title: 'Confirm bookings' }),
        task({ id: 't-b', title: 'Invoice the job', status: 'In Progress' }),
      ]),
      bare: true,
      underlay: () => {
        underlayPainted = true
      },
    }
    paintScene(ctx as unknown as CanvasRenderingContext2D, model)
    expect(underlayPainted).toBe(false)
    expect(ctx.clears).toBe(0)
    expect(ctx.rects).not.toContain('rgba(243,236,220,1)')
    // the tree itself paints: wood, trunk, and its pot
    expect(ctx.fills.length).toBeGreaterThan(10)
    expect(ctx.fills).toContain('rgba(162,103,74,1)')
  })

  it('a bare SUMI tree paints its ink and its pot, and no ground', () => {
    const ctx = new RecordingContext()
    const model: SceneModel = {
      ...sceneForTree(
        buildLooseTaskTree(task({ id: 't-loose', project_id: null, title: 'Normalize the UI mapping' })),
      ),
      bare: true,
    }
    paintScene(ctx as unknown as CanvasRenderingContext2D, model)
    expect(ctx.clears).toBe(0)
    expect(ctx.rects).not.toContain('rgba(247,241,222,1)')
    expect(ctx.fills).toContain('rgba(26,24,22,0.95)')
  })
})
