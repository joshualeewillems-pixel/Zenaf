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
import { growTree, seatTint, TINTS, type BenchElement, type GrownTree, type Pad, type Pt } from './growth'
import { SEAT_COLORS, hexToRgbTuple } from '../council/colors'
import {
  BENCH_FRONT_FOLIAGE_OPACITY,
  BENCH_SCENE_PLANT_SCALE_X,
  benchSceneFit,
  BUSH_FAUX_OPACITY,
  paintScene,
  POT_BOUNDS,
  SCENE_FIT_MARGIN,
  SCENE_H,
  SCENE_W,
  TREE_FOLIAGE_DENSITY,
  type SceneModel,
} from './paint'
import fixture from './__fixtures__/growth-fixture.json'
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
  fillAlphas: number[] = []
  strokes: string[] = []
  rects: string[] = []
  scales: number[] = []
  clears = 0
  fillStyle: string | CanvasGradient | CanvasPattern = ''
  strokeStyle: string | CanvasGradient | CanvasPattern = ''
  lineWidth = 1
  lineCap: CanvasLineCap = 'butt'
  globalAlpha = 1
  save() {}
  restore() {}
  translate() {}
  scale(x: number) {
    this.scales.push(x)
  }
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
    this.fillAlphas.push(this.globalAlpha)
    this.rects.push(String(this.fillStyle))
  }
  fill() {
    this.fills.push(String(this.fillStyle))
    this.fillAlphas.push(this.globalAlpha)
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

describe('paintScene — Bench scene front foliage at 15% (founder ruling, 2026-12-03)', () => {
  // "On this shot (on the bench) we want any foliage in front
  // of the branches to be at 25% opacity, so we can see the
  // branches behind it" — and the same day's calibration
  // (16:07) took it lighter: "we can't exactly see our
  // branches to work with them... make them a 15% opacity."
  // The back layer — the depth pads behind the wood — stays
  // at full opacity, and bare compositions (the whole-form
  // sheet, the Shelf) are not the Bench scene: their front
  // foliage keeps full opacity too. The branch portrait's
  // exemption is pinned in foliageDepth.test.ts.
  const element: BenchElement = {
    handle: 'A',
    register: 'ink',
    side: 1,
    tGrow: 0.5,
    elev: 24,
    lenOld: 90,
    sprite: 1,
  }
  const padAt = (x: number, y: number): Pad => ({
    c: [x, y],
    handle: 'A',
    rx: 34,
    ry: 27,
    n: 5,
  })
  // one branch, one front bunch on it, one depth block behind
  const grown: GrownTree = {
    primaries: new Map(),
    wood: [
      {
        pts: [
          [320, 420],
          [330, 320],
          [310, 220],
        ],
        wRoot: 3,
        wTip: 0.7,
        gen: 0,
        handle: 'A',
        register: 'ink',
      },
    ],
    twigs: [],
    recordTwigs: [],
    anchors: new Map(),
    padsByHandle: new Map([['A', [padAt(300, 200)]]]),
    canopyPads: [],
    bridges: [],
    depthPads: [padAt(320, 330)],
    depthPadsVertical: [padAt(320, 330)],
    trunkPath: [
      [400, 600],
      [400, 300],
    ],
  }
  const model = (extra: Partial<SceneModel>): SceneModel => ({
    grown,
    register: 'wood',
    elementsByHandle: new Map([['A', element]]),
    discussion: new Map(),
    branches: [{ id: 'A', jin: false, widthScale: 1, wireSeatColour: null }],
    twigs: [],
    footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
    showExploratory: false,
    selectedId: null,
    pencil: null,
    ...extra,
  })
  // a blossom petal fill, in the pad's first neutral tint family
  const PETAL = `rgba(${TINTS[1][0][0]},${TINTS[1][0][1]},${TINTS[1][0][2]},0.92)`
  const BARK_BASE_FILL = 'rgba(115,94,76,1)'
  /** Blossom-petal fills split by the wood: the depth layer
   *  paints before the first bark fill, the front layer after
   *  all of it — with the globalAlpha each was issued under. */
  const blossomAlphas = (ctx: RecordingContext) => {
    const firstBark = ctx.fills.findIndex((f) => f === BARK_BASE_FILL)
    const before: number[] = []
    const after: number[] = []
    ctx.fills.forEach((f, i) => {
      if (f !== PETAL) return
      ;(i < firstBark ? before : after).push(ctx.fillAlphas[i])
    })
    return { before, after }
  }

  it('the constant is the founder’s calibrated 15%', () => {
    expect(BENCH_FRONT_FOLIAGE_OPACITY).toBe(0.15)
  })

  it('front pads emit 0.15 alpha; the back layer stays at full opacity', () => {
    const ctx = new RecordingContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, model({}))
    const { before, after } = blossomAlphas(ctx)
    // the depth block's blossom: full opacity, behind the wood
    expect(before.length).toBeGreaterThan(0)
    expect(before.every((a) => a === 1)).toBe(true)
    // the front bunch's blossom: 15%, the branches read through
    expect(after.length).toBeGreaterThan(0)
    expect(after.every((a) => a === BENCH_FRONT_FOLIAGE_OPACITY)).toBe(true)
  })

  it('a bare composition (the sheet / the Shelf) keeps full-opacity front foliage', () => {
    const ctx = new RecordingContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, model({ bare: true }))
    const { before, after } = blossomAlphas(ctx)
    expect(before.length).toBeGreaterThan(0)
    expect(after.length).toBeGreaterThan(0)
    expect([...before, ...after].every((a) => a === 1)).toBe(true)
  })
})

/** A recording context whose save/restore faithfully restores
 *  globalAlpha, as a real canvas does. The shared
 *  RecordingContext's no-op restore leaks a set alpha into
 *  every later fill of the same paint — harmless to the
 *  suites above (their back layer paints first, at full
 *  opacity), but the layering assertions below split
 *  blossom fills by the wood across passes of different
 *  alphas, so they need the faithful stack. */
class FaithfulContext extends RecordingContext {
  private alphaStack: number[] = []
  override save() {
    this.alphaStack.push(this.globalAlpha)
  }
  override restore() {
    this.globalAlpha = this.alphaStack.pop() ?? 1
  }
}

describe('paintScene — the bush’s fork split (founder, 2026-12-03 22:12)', () => {
  // The 22:12 direction converged the branches' thickness
  // ("make them all pretty close to the same thickness"):
  // the widths of the laterals, risers and diagonals are
  // growth-side pins (trunkForm.test.ts); the MAINS' share
  // is here — paintScene splits the bush's trunk stroke at
  // the fork and paints stock, left main and right main as
  // THREE strokes (a tree paints its trunk as one), the
  // stock keeping its form below the fork and both mains
  // taking the converged width above it. Each wood stroke
  // issues exactly one bark-base fill, so the split is
  // countable in the recording.
  //
  // The same direction's DISPERSED VEIL — a geometry-dealt
  // grid of pads standing behind the branches at 15% —
  // was pinned in this describe until the founder's
  // correction (2026-12-04 11:42): the transparent foliage
  // must ALL be tied to system data and ALL paint in front
  // of the branches, the same as the tree. The veil was
  // removed under that correction — and restored the
  // same day at 14:00 under the founder's own name for
  // it, the FAUX foliage, re-scoped to the middle as his
  // named exception: growth.ts deals it as fauxPads,
  // BUSH_FAUX_OPACITY carries its treatment, and its
  // paint is pinned in the faux describe below. The
  // corrected record-foliage layering is pinned in the
  // front-foliage describe below.
  const BARK_BASE_FILL = 'rgba(115,94,76,1)'

  it('a bush’s trunk paints as three strokes split at the fork — a tree’s as one', () => {
    const b1 = (
      fixture as unknown as {
        trees: Record<
          string,
          {
            elements: Array<{
              handle: string
              register: BenchElement['register']
              side: 1 | -1
              t_grow: number
              elev: number
              len_old: number
              sprite: number
            }>
            crosses: Array<[string, string]>
          }
        >
      }
    ).trees.B1
    const elements: BenchElement[] = b1.elements.map((e) => ({
      handle: e.handle,
      register: e.register,
      side: e.side,
      tGrow: e.t_grow,
      elev: e.elev,
      lenOld: e.len_old,
      sprite: e.sprite,
    }))
    const crosses: Array<readonly [string, string]> = b1.crosses.map(
      (c) => [c[0], c[1]] as const,
    )
    const modelFor = (g: GrownTree): SceneModel => ({
      grown: g,
      register: 'wood',
      elementsByHandle: new Map(elements.map((e) => [e.handle, e])),
      discussion: new Map(),
      branches: elements.map((e) => ({
        id: e.handle,
        jin: false,
        widthScale: 1,
        wireSeatColour: null,
      })),
      twigs: [],
      footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
      showExploratory: false,
      selectedId: null,
      pencil: null,
      bare: true,
    })
    const barkFills = (g: GrownTree): number => {
      const ctx = new RecordingContext()
      paintScene(ctx as unknown as CanvasRenderingContext2D, modelFor(g))
      return ctx.fills.filter((f) => f === BARK_BASE_FILL).length
    }
    const bush = growTree(elements, crosses, [], {
      habit: 'bench',
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    // one bark-base fill per wood entry, plus the trunk:
    // stock + left main + right main, split at the fork
    expect(barkFills(bush)).toBe(bush.wood.length + 3)
    const tree = growTree(elements, crosses, [], {
      habit: 'bench',
      trunk: { form: 'tree', nestedCount: elements.length },
    })
    expect(barkFills(tree)).toBe(tree.wood.length + 1)
  })
})

describe('paintScene — the bush’s foliage stands in front of its wood, as the tree’s does (founder correction, 2026-12-04 11:42)', () => {
  // ".... the transparent foliage should all be tied to
  // system data and should all be in front of the branches,
  // not behind it the same as the tree so please explain to
  // me why you have delivered to me a picture of all of the
  // foliage behind the branches." The correction supersedes
  // the behind-the-wood bush layering of 2026-12-03 23:03,
  // whose pins stood in this describe: a bush's foliage —
  // anchor bunches, bridges, tip clusters, all of it the
  // record's own — paints in the FRONT pass, after the
  // wood, with the tree's treatment: full strength on the
  // sheet, the Bench scene's ruled 15% in the room, so the
  // branches read THROUGH it. Behind the wood stand only
  // the trunk depth blocks, as they do for the tree. The
  // fixture pair below is one form differing only by the
  // trunk's right arm — the bush marker — so the pins state
  // the rule exactly: the bush's blossom, split by the
  // wood, is the tree's, in both compositions.

  const element: BenchElement = {
    handle: 'A',
    register: 'ink',
    side: 1,
    tGrow: 0.5,
    elev: 24,
    lenOld: 90,
    sprite: 1,
  }
  const padAt = (x: number, y: number): Pad => ({
    c: [x, y],
    handle: 'A',
    rx: 34,
    ry: 27,
    n: 5,
  })
  // one branch, one bunch on it, one depth block behind —
  // and, for the bush, the Y trunk: stem + left main as the
  // path, the right main as the arm, forked at [400, 450]
  const grownWith = (trunkArm: Pt[] | undefined): GrownTree => ({
    primaries: new Map(),
    wood: [
      {
        pts: [
          [320, 420],
          [330, 320],
          [310, 220],
        ],
        wRoot: 3,
        wTip: 0.7,
        gen: 0,
        handle: 'A',
        register: 'ink',
      },
    ],
    twigs: [],
    recordTwigs: [],
    anchors: new Map(),
    padsByHandle: new Map([['A', [padAt(300, 200)]]]),
    canopyPads: [],
    bridges: [],
    depthPads: [padAt(320, 330)],
    depthPadsVertical: [padAt(320, 330)],
    trunkPath: [
      [400, 600],
      [400, 450],
      [310, 432],
    ],
    trunkArm,
  })
  const bushArm: Pt[] = [
    [400, 450],
    [490, 432],
  ]
  const model = (grown: GrownTree, extra: Partial<SceneModel>): SceneModel => ({
    grown,
    register: 'wood',
    elementsByHandle: new Map([['A', element]]),
    discussion: new Map(),
    branches: [{ id: 'A', jin: false, widthScale: 1, wireSeatColour: null }],
    twigs: [],
    footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
    showExploratory: false,
    selectedId: null,
    pencil: null,
    ...extra,
  })
  const PETAL = `rgba(${TINTS[1][0][0]},${TINTS[1][0][1]},${TINTS[1][0][2]},0.92)`
  const BARK_BASE_FILL = 'rgba(115,94,76,1)'
  const blossomAlphas = (ctx: RecordingContext) => {
    const firstBark = ctx.fills.findIndex((f) => f === BARK_BASE_FILL)
    const before: number[] = []
    const after: number[] = []
    ctx.fills.forEach((f, i) => {
      if (f !== PETAL) return
      ;(i < firstBark ? before : after).push(ctx.fillAlphas[i])
    })
    return { before, after }
  }

  it('on the sheet (bare) a bush’s foliage stands in front of its wood at full strength — only the depth block behind', () => {
    const bushCtx = new FaithfulContext()
    paintScene(bushCtx as unknown as CanvasRenderingContext2D, model(grownWith(bushArm), { bare: true }))
    const bush = blossomAlphas(bushCtx)
    const treeCtx = new FaithfulContext()
    paintScene(treeCtx as unknown as CanvasRenderingContext2D, model(grownWith(undefined), { bare: true }))
    const tree = blossomAlphas(treeCtx)
    // the depth block alone behind the wood, at full strength
    expect(bush.before.length).toBeGreaterThan(0)
    expect(bush.before.every((a) => a === 1)).toBe(true)
    // the bunch in front of the wood, at full strength
    expect(bush.after.length).toBeGreaterThan(0)
    expect(bush.after.every((a) => a === 1)).toBe(true)
    // and the split is the tree's own, exactly
    expect(bush).toEqual(tree)
  })

  it('in the Bench scene a bush’s branches read through the ruled 15% front canopy — the same split as the tree', () => {
    const bushCtx = new FaithfulContext()
    paintScene(bushCtx as unknown as CanvasRenderingContext2D, model(grownWith(bushArm), {}))
    const bush = blossomAlphas(bushCtx)
    const treeCtx = new FaithfulContext()
    paintScene(treeCtx as unknown as CanvasRenderingContext2D, model(grownWith(undefined), {}))
    const tree = blossomAlphas(treeCtx)
    expect(bush.before.length).toBeGreaterThan(0)
    expect(bush.before.every((a) => a === 1)).toBe(true)
    expect(bush.after.length).toBeGreaterThan(0)
    expect(bush.after.every((a) => a === BENCH_FRONT_FOLIAGE_OPACITY)).toBe(true)
    expect(bush).toEqual(tree)
  })
})

describe('paintScene — the snapshot: the captured form at full strength (founder, 2026-12-04)', () => {
  // "Can I also see it without the transparency? For the
  // snapshot." The snapshot is the form as the Garden would
  // receive it: its foliage in FRONT of its wood at FULL
  // strength — the tree's sheet treatment — because the
  // Bench room's 15% front treatment is a depth cue of the
  // room and does not travel with the captured form. (The
  // first snapshot build, earlier the same day, stood the
  // foliage behind the wood with the dispersed veil solid;
  // the founder's correction of 2026-12-04 11:42 superseded
  // both — ALL the transparent foliage is tied to system
  // data and ALL of it paints in front, the same as the
  // tree, and the veil was removed. His clarification of
  // 14:00 then restored the filler itself as the FAUX
  // layer, his named exception, assigned to the middle —
  // so the captured form once again carries the fill at
  // full strength, behind the wood and the record's front
  // foliage, closing the middle's gaps: the faux describe
  // below pins its paint.) The plant composition
  // — the fit and the 40% horizontal narrowing — applies
  // in bare compositions too, so the portable snapshot
  // carries the form exactly as it stands on the Bench,
  // pot unscaled as ever.

  const element: BenchElement = {
    handle: 'A',
    register: 'ink',
    side: 1,
    tGrow: 0.5,
    elev: 24,
    lenOld: 90,
    sprite: 1,
  }
  const padAt = (x: number, y: number): Pad => ({
    c: [x, y],
    handle: 'A',
    rx: 34,
    ry: 27,
    n: 5,
  })
  const grownWith = (trunkArm: Pt[] | undefined): GrownTree => ({
    primaries: new Map(),
    wood: [
      {
        pts: [
          [320, 420],
          [330, 320],
          [310, 220],
        ],
        wRoot: 3,
        wTip: 0.7,
        gen: 0,
        handle: 'A',
        register: 'ink',
      },
    ],
    twigs: [],
    recordTwigs: [],
    anchors: new Map(),
    padsByHandle: new Map([['A', [padAt(300, 200)]]]),
    canopyPads: [],
    bridges: [],
    depthPads: [padAt(320, 330)],
    depthPadsVertical: [padAt(320, 330)],
    trunkPath: [
      [400, 600],
      [400, 450],
      [310, 432],
    ],
    trunkArm,
  })
  const bushArm: Pt[] = [
    [400, 450],
    [490, 432],
  ]
  const model = (grown: GrownTree, extra: Partial<SceneModel>): SceneModel => ({
    grown,
    register: 'wood',
    elementsByHandle: new Map([['A', element]]),
    discussion: new Map(),
    branches: [{ id: 'A', jin: false, widthScale: 1, wireSeatColour: null }],
    twigs: [],
    footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
    showExploratory: false,
    selectedId: null,
    pencil: null,
    ...extra,
  })
  const PETAL = `rgba(${TINTS[1][0][0]},${TINTS[1][0][1]},${TINTS[1][0][2]},0.92)`
  const BARK_BASE_FILL = 'rgba(115,94,76,1)'
  const blossomAlphas = (ctx: RecordingContext) => {
    const firstBark = ctx.fills.findIndex((f) => f === BARK_BASE_FILL)
    const before: number[] = []
    const after: number[] = []
    ctx.fills.forEach((f, i) => {
      if (f !== PETAL) return
      ;(i < firstBark ? before : after).push(ctx.fillAlphas[i])
    })
    return { before, after }
  }

  it('in the scene, a snapshot paints the front foliage at full strength, in front of the wood — bush and tree alike', () => {
    for (const arm of [bushArm, undefined]) {
      const ctx = new FaithfulContext()
      paintScene(ctx as unknown as CanvasRenderingContext2D, model(grownWith(arm), { snapshot: true }))
      const { before, after } = blossomAlphas(ctx)
      // the depth block behind the wood keeps its full strength
      expect(before.length).toBeGreaterThan(0)
      expect(before.every((a) => a === 1)).toBe(true)
      // and the front foliage stands in front at FULL
      // strength — no 15% travels with the captured form
      expect(after.length).toBeGreaterThan(0)
      expect(after.every((a) => a === 1)).toBe(true)
    }
  })

  it('the control: the same scene without the flag keeps the front foliage at the ruled 15%', () => {
    const ctx = new FaithfulContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, model(grownWith(bushArm), {}))
    const { before, after } = blossomAlphas(ctx)
    // behind the wood, only the depth block, at full strength
    expect(before.length).toBeGreaterThan(0)
    expect(before.every((a) => a === 1)).toBe(true)
    expect(after.length).toBeGreaterThan(0)
    expect(after.every((a) => a === BENCH_FRONT_FOLIAGE_OPACITY)).toBe(true)
  })

  it('bare, a snapshot still carries the Bench plant composition — the narrowing included — and its front foliage at full strength', () => {
    const grown = grownWith(bushArm)
    const ctx = new FaithfulContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, model(grown, { bare: true, snapshot: true }))
    const fit = benchSceneFit(grown)
    expect(ctx.scales).toEqual([fit.scale * BENCH_SCENE_PLANT_SCALE_X])
    const { before, after } = blossomAlphas(ctx)
    expect(before.length).toBeGreaterThan(0)
    expect(before.every((a) => a === 1)).toBe(true)
    expect(after.length).toBeGreaterThan(0)
    expect(after.every((a) => a === 1)).toBe(true)
    // and bare without the flag takes no transform at all
    const plain = new FaithfulContext()
    paintScene(plain as unknown as CanvasRenderingContext2D, model(grown, { bare: true }))
    expect(plain.scales).toEqual([])
  })
})

describe('paintScene — the bush’s FAUX layer: the founder’s filler, behind everything (founder, 2026-12-04 14:00)', () => {
  // "Yes, but I explicitly mentioned the faux foliage...
  // fill in the gaps with the faux foliage." The layer is
  // the founder's named exception to the 11:42 provenance
  // rule: procedural fill, dealt by growth.ts over the
  // central canopy, standing in its own set (fauxPads,
  // every pad marked faux). Its paint, pinned here: FIRST,
  // behind everything — the depth blocks, the wood and
  // the record's front foliage all paint over it — at the
  // filler's own treatment: BUSH_FAUX_OPACITY (15%) in
  // ordinary compositions, bare or roomed, and FULL
  // strength under the snapshot flag alone, where the
  // captured form's fill stands solid. The fixture is the
  // layering describe's hand form — one branch, one bunch
  // on it, one depth block behind — plus one faux pad in
  // the middle of it.
  const element: BenchElement = {
    handle: 'A',
    register: 'ink',
    side: 1,
    tGrow: 0.5,
    elev: 24,
    lenOld: 90,
    sprite: 1,
  }
  const padAt = (x: number, y: number): Pad => ({
    c: [x, y],
    handle: 'A',
    rx: 34,
    ry: 27,
    n: 5,
  })
  const grown: GrownTree = {
    primaries: new Map(),
    wood: [
      {
        pts: [
          [320, 420],
          [330, 320],
          [310, 220],
        ],
        wRoot: 3,
        wTip: 0.7,
        gen: 0,
        handle: 'A',
        register: 'ink',
      },
    ],
    twigs: [],
    recordTwigs: [],
    anchors: new Map(),
    padsByHandle: new Map([['A', [padAt(300, 200)]]]),
    canopyPads: [],
    bridges: [],
    depthPads: [padAt(320, 330)],
    depthPadsVertical: [padAt(320, 330)],
    fauxPads: [{ ...padAt(400, 380), faux: true }],
    trunkPath: [
      [400, 600],
      [400, 450],
      [310, 432],
    ],
    trunkArm: [
      [400, 450],
      [490, 432],
    ],
  }
  const model = (extra: Partial<SceneModel>): SceneModel => ({
    grown,
    register: 'wood',
    elementsByHandle: new Map([['A', element]]),
    discussion: new Map(),
    branches: [{ id: 'A', jin: false, widthScale: 1, wireSeatColour: null }],
    twigs: [],
    footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
    showExploratory: false,
    selectedId: null,
    pencil: null,
    ...extra,
  })
  const PETAL = `rgba(${TINTS[1][0][0]},${TINTS[1][0][1]},${TINTS[1][0][2]},0.92)`
  const BARK_BASE_FILL = 'rgba(115,94,76,1)'
  const blossomAlphas = (ctx: RecordingContext) => {
    const firstBark = ctx.fills.findIndex((f) => f === BARK_BASE_FILL)
    const before: number[] = []
    const after: number[] = []
    ctx.fills.forEach((f, i) => {
      if (f !== PETAL) return
      ;(i < firstBark ? before : after).push(ctx.fillAlphas[i])
    })
    return { before, after }
  }

  it('the constant is the founder’s named 15%', () => {
    expect(BUSH_FAUX_OPACITY).toBe(0.15)
  })

  it('on the sheet (bare) the fill stands behind everything at 15% — the depth block and the bunch at full strength', () => {
    const ctx = new FaithfulContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, model({ bare: true }))
    const { before, after } = blossomAlphas(ctx)
    // behind the wood: the faux fill first (15%), then the
    // depth block at full strength — the order is the pin
    expect(before.length).toBeGreaterThan(0)
    expect(before[0]).toBe(BUSH_FAUX_OPACITY)
    expect(before).toContain(1)
    expect(before.lastIndexOf(BUSH_FAUX_OPACITY)).toBeLessThan(before.indexOf(1))
    // the record's bunch in front, at full strength
    expect(after.length).toBeGreaterThan(0)
    expect(after.every((a) => a === 1)).toBe(true)
  })

  it('in the Bench scene the fill stays 15% behind, and the front canopy reads at the ruled 15% over it', () => {
    const ctx = new FaithfulContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, model({}))
    const { before, after } = blossomAlphas(ctx)
    expect(before.length).toBeGreaterThan(0)
    expect(before[0]).toBe(BUSH_FAUX_OPACITY)
    expect(before).toContain(1)
    expect(after.length).toBeGreaterThan(0)
    expect(after.every((a) => a === BENCH_FRONT_FOLIAGE_OPACITY)).toBe(true)
  })

  it('under the snapshot flag the fill stands solid — full strength behind the wood, the front foliage full in front', () => {
    const ctx = new FaithfulContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, model({ snapshot: true }))
    const { before, after } = blossomAlphas(ctx)
    expect(before.length).toBeGreaterThan(0)
    expect(before.every((a) => a === 1)).toBe(true)
    expect(after.length).toBeGreaterThan(0)
    expect(after.every((a) => a === 1)).toBe(true)
  })
})

describe('paintScene — the whole form fits the Bench frame (founder, 2026-12-03)', () => {
  // "Keep it contained in the frame whatever that takes —
  // shrink a curve a little or limit the top foliage." The
  // Bench scene takes the shrink: one uniform scale about the
  // trunk's base, computed from the form's full bounding box
  // (wood + foliage) against the frame at SCENE_FIT_MARGIN.
  // The pins below hold the painted result: for the B1 record
  // and a tall record, every painted point of the form —
  // foliage included — lands inside the frame bounds.
  const b1 = (
    fixture as unknown as {
      trees: Record<
        string,
        {
          elements: Array<{
            handle: string
            register: BenchElement['register']
            side: 1 | -1
            t_grow: number
            elev: number
            len_old: number
            sprite: number
          }>
          crosses: Array<[string, string]>
        }
      >
    }
  ).trees.B1
  const elements: BenchElement[] = b1.elements.map((e) => ({
    handle: e.handle,
    register: e.register,
    side: e.side,
    tGrow: e.t_grow,
    elev: e.elev,
    lenOld: e.len_old,
    sprite: e.sprite,
  }))
  const crosses: Array<readonly [string, string]> = b1.crosses.map(
    (c) => [c[0], c[1]] as const,
  )
  const growB1Tree = (nestedCount: number): GrownTree =>
    growTree(elements, crosses, [], {
      trunk: { form: 'tree', nestedCount },
    })
  /** The form's painted bounding box under a fit: every wood
   *  point and every foliage pad's extremes, mapped through
   *  base + (p − base) × scale. */
  const paintedBox = (grown: GrownTree) => {
    const { scale, base } = benchSceneFit(grown)
    let minX = Infinity
    let minY = Infinity
    let maxX = -Infinity
    let maxY = -Infinity
    const eat = (x: number, y: number) => {
      const mx = base[0] + (x - base[0]) * scale
      const my = base[1] + (y - base[1]) * scale
      minX = Math.min(minX, mx)
      minY = Math.min(minY, my)
      maxX = Math.max(maxX, mx)
      maxY = Math.max(maxY, my)
    }
    for (const w of grown.wood) for (const p of w.pts) eat(p[0], p[1])
    for (const p of grown.trunkPath) eat(p[0], p[1])
    if (grown.trunkArm) for (const p of grown.trunkArm) eat(p[0], p[1])
    for (const t of grown.twigs) {
      eat(t.p0[0], t.p0[1])
      eat(t.p1[0], t.p1[1])
    }
    const pads: Pad[] = [
      ...[...grown.padsByHandle.values()].flat(),
      ...grown.canopyPads,
      ...grown.bridges,
      ...grown.depthPadsVertical,
    ]
    for (const p of pads) {
      eat(p.c[0] - p.rx, p.c[1] - p.ry)
      eat(p.c[0] + p.rx, p.c[1] + p.ry)
    }
    return { scale, base, minX, minY, maxX, maxY }
  }
  const expectContained = (grown: GrownTree) => {
    const box = paintedBox(grown)
    expect(box.minX).toBeGreaterThanOrEqual(SCENE_FIT_MARGIN - 1e-9)
    expect(box.minY).toBeGreaterThanOrEqual(SCENE_FIT_MARGIN - 1e-9)
    expect(box.maxX).toBeLessThanOrEqual(SCENE_W - SCENE_FIT_MARGIN + 1e-9)
    expect(box.maxY).toBeLessThanOrEqual(SCENE_H - SCENE_FIT_MARGIN + 1e-9)
    return box
  }

  it('the B1 tree — whose dealt crown stands above the frame as grown — fits with a slight shrink', () => {
    const grown = growB1Tree(elements.length)
    // as grown, the crown's top is off the frame entirely
    const rawTop = Math.min(
      ...[...grown.padsByHandle.values()].flat().map((p) => p.c[1] - p.ry),
      ...grown.canopyPads.map((p) => p.c[1] - p.ry),
    )
    expect(rawTop).toBeLessThan(0)
    const box = expectContained(grown)
    // "shrink a curve a little": a slight shrink, never a
    // collapse — and never an enlargement
    expect(box.scale).toBeLessThan(1)
    expect(box.scale).toBeGreaterThan(0.8)
    // the scale is about the trunk's base, the point the pot
    // and footing share
    expect(box.base).toEqual(grown.trunkPath[0])
  })

  it('a tall record fits too — the shrink deepens, the frame still holds', () => {
    const tall = growB1Tree(12)
    const box = expectContained(tall)
    expect(box.scale).toBeLessThan(benchSceneFit(growB1Tree(elements.length)).scale)
  })

  it('the B1 bush already fits — it is not enlarged', () => {
    const bush = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    const box = expectContained(bush)
    expect(box.scale).toBe(1)
  })

  it('paintScene applies the composed scene transform: fit × the plant width, for tree and bush alike', () => {
    // Re-pinned 2026-12-04 (founder: the plant stands 40%
    // narrower on the Bench — BENCH_SCENE_PLANT_SCALE_X,
    // the describe below): the scene's one plant transform
    // now always applies, carrying the fit vertically and
    // fit × SCALE_X horizontally (the recording context
    // keeps scale()'s x argument). Where this pin once read
    // "the bush under none" — a fitting form painted
    // untransformed — the bush now paints under the width
    // alone, its fit being 1.
    const modelFor = (grown: GrownTree): SceneModel => ({
      grown,
      register: 'wood',
      elementsByHandle: new Map(elements.map((e) => [e.handle, e])),
      discussion: new Map(),
      branches: elements.map((e) => ({
        id: e.handle,
        jin: false,
        widthScale: 1,
        wireSeatColour: null,
      })),
      twigs: [],
      footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
      showExploratory: false,
      selectedId: null,
      pencil: null,
    })
    const tree = growB1Tree(elements.length)
    const ctxTree = new RecordingContext()
    paintScene(ctxTree as unknown as CanvasRenderingContext2D, modelFor(tree))
    expect(ctxTree.scales).toEqual([
      benchSceneFit(tree).scale * BENCH_SCENE_PLANT_SCALE_X,
    ])
    const bush = growTree(elements, crosses, [], {
      habit: 'wide',
      trunk: { form: 'bush', nestedCount: elements.length },
    })
    const ctxBush = new RecordingContext()
    paintScene(ctxBush as unknown as CanvasRenderingContext2D, modelFor(bush))
    expect(ctxBush.scales).toEqual([BENCH_SCENE_PLANT_SCALE_X])
  })

  it('a bare composition takes no fit transform — its caller fits its own frame', () => {
    const tree = growB1Tree(elements.length)
    const ctx = new RecordingContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, {
      grown: tree,
      register: 'wood',
      elementsByHandle: new Map(elements.map((e) => [e.handle, e])),
      discussion: new Map(),
      branches: elements.map((e) => ({
        id: e.handle,
        jin: false,
        widthScale: 1,
        wireSeatColour: null,
      })),
      twigs: [],
      footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
      showExploratory: false,
      selectedId: null,
      pencil: null,
      bare: true,
    })
    expect(ctx.scales).toEqual([])
  })
})

describe('paintScene — the plant stands 40% narrower on the Bench (founder, 2026-12-04)', () => {
  // "Shrink everything by 40%" — "Not the pot just the
  // plant" — "just horizontally." The Bench scene paints
  // the grown plant under (fit × BENCH_SCENE_PLANT_SCALE_X,
  // fit): its painted width is 0.6 × its fit-only width, its
  // painted height is the fit's own, the narrowing is about
  // the trunk's centreline so the base never leaves the pot,
  // and the pot — painted before the plant transform, at
  // POT_BOUNDS — takes no scale at all. Both forms alike.
  // Bare compositions and the portrait keep the grown width
  // (the bare pin in the fit describe above stands).
  const b1 = (
    fixture as unknown as {
      trees: Record<
        string,
        {
          elements: Array<{
            handle: string
            register: BenchElement['register']
            side: 1 | -1
            t_grow: number
            elev: number
            len_old: number
            sprite: number
          }>
          crosses: Array<[string, string]>
        }
      >
    }
  ).trees.B1
  const elements: BenchElement[] = b1.elements.map((e) => ({
    handle: e.handle,
    register: e.register,
    side: e.side,
    tGrow: e.t_grow,
    elev: e.elev,
    lenOld: e.len_old,
    sprite: e.sprite,
  }))
  const crosses: Array<readonly [string, string]> = b1.crosses.map(
    (c) => [c[0], c[1]] as const,
  )
  const forms: Array<[string, GrownTree]> = [
    [
      'tree',
      growTree(elements, crosses, [], {
        trunk: { form: 'tree', nestedCount: elements.length },
      }),
    ],
    [
      'bush',
      growTree(elements, crosses, [], {
        habit: 'wide',
        trunk: { form: 'bush', nestedCount: elements.length },
      }),
    ],
  ]
  /** A form's bounding box under a mapping of its points —
   *  every wood point, the trunk and arm, the twigs, and
   *  every foliage pad's extremes. */
  const boxUnder = (
    grown: GrownTree,
    map: (x: number, y: number) => [number, number],
  ) => {
    let minX = Infinity
    let minY = Infinity
    let maxX = -Infinity
    let maxY = -Infinity
    const eat = (x: number, y: number) => {
      const [mx, my] = map(x, y)
      minX = Math.min(minX, mx)
      minY = Math.min(minY, my)
      maxX = Math.max(maxX, mx)
      maxY = Math.max(maxY, my)
    }
    for (const w of grown.wood) for (const p of w.pts) eat(p[0], p[1])
    for (const p of grown.trunkPath) eat(p[0], p[1])
    if (grown.trunkArm) for (const p of grown.trunkArm) eat(p[0], p[1])
    for (const t of grown.twigs) {
      eat(t.p0[0], t.p0[1])
      eat(t.p1[0], t.p1[1])
    }
    const pads: Pad[] = [
      ...[...grown.padsByHandle.values()].flat(),
      ...grown.canopyPads,
      ...grown.bridges,
      ...grown.depthPadsVertical,
    ]
    for (const p of pads) {
      eat(p.c[0] - p.rx, p.c[1] - p.ry)
      eat(p.c[0] + p.rx, p.c[1] + p.ry)
    }
    return { minX, minY, maxX, maxY, w: maxX - minX, h: maxY - minY }
  }

  it('the width factor is the founder’s 0.6', () => {
    expect(BENCH_SCENE_PLANT_SCALE_X).toBe(0.6)
  })

  it.each(forms)(
    'the %s: scene width = 0.6 × its fit-only width, height unchanged, centred on the trunk',
    (_name, grown) => {
      const { scale, base } = benchSceneFit(grown)
      const fitOnly = boxUnder(grown, (x, y) => [
        base[0] + (x - base[0]) * scale,
        base[1] + (y - base[1]) * scale,
      ])
      const scene = boxUnder(grown, (x, y) => [
        base[0] + (x - base[0]) * scale * BENCH_SCENE_PLANT_SCALE_X,
        base[1] + (y - base[1]) * scale,
      ])
      expect(scene.w).toBeCloseTo(fitOnly.w * BENCH_SCENE_PLANT_SCALE_X, 9)
      expect(scene.h).toBeCloseTo(fitOnly.h, 9)
      // about the centreline: each side's reach from the
      // trunk base narrows by the same factor — the base
      // itself, and so the trunk's footing in the pot, does
      // not shift sideways
      expect(scene.minX - base[0]).toBeCloseTo(
        (fitOnly.minX - base[0]) * BENCH_SCENE_PLANT_SCALE_X,
        9,
      )
      expect(scene.maxX - base[0]).toBeCloseTo(
        (fitOnly.maxX - base[0]) * BENCH_SCENE_PLANT_SCALE_X,
        9,
      )
      // and the narrowed plant still sits inside the frame
      expect(scene.minX).toBeGreaterThanOrEqual(SCENE_FIT_MARGIN - 1e-9)
      expect(scene.minY).toBeGreaterThanOrEqual(SCENE_FIT_MARGIN - 1e-9)
      expect(scene.maxX).toBeLessThanOrEqual(SCENE_W - SCENE_FIT_MARGIN + 1e-9)
      expect(scene.maxY).toBeLessThanOrEqual(SCENE_H - SCENE_FIT_MARGIN + 1e-9)
    },
  )

  it('the pot keeps its bounds — it is painted outside the plant transform', () => {
    // drawPot paints the pot at POT_BOUNDS before the plant
    // transform is composed (paintScene's order), and the
    // scene's only scale call is the plant's own (the fit
    // describe's pin). The bounds themselves stand:
    expect(POT_BOUNDS.rimLeft).toBe(356)
    expect(POT_BOUNDS.rimRight).toBe(444)
    expect(POT_BOUNDS.rimY).toBe(540)
    expect(POT_BOUNDS.bottomY).toBe(584)
    expect(POT_BOUNDS.soilY).toBe(552)
  })
})

describe('paintScene — the dealt tree’s foliage paints thinner (founder rebalance, 2026-12-03 15:31)', () => {
  // "Lean it more towards coverage also; the foliage is now
  // too dense": alongside the mass factor's cut (×1.5 →
  // ×1.25 in growth.ts), a coverage-dealt tree's pads paint
  // at TREE_FOLIAGE_DENSITY of the neutral blossom-mark
  // count. The scope is the dealing's own — the painter keys
  // on GrownTree.coverageDealt — so an undealt grow of the
  // same form paints at full density.
  const element: BenchElement = {
    handle: 'A',
    register: 'ink',
    side: 1,
    tGrow: 0.5,
    elev: 24,
    lenOld: 90,
    sprite: 1,
  }
  const padAt = (x: number, y: number): Pad => ({
    c: [x, y],
    handle: 'A',
    rx: 34,
    ry: 27,
    n: 5,
  })
  const mkGrown = (dealt: boolean, withPads: boolean): GrownTree => ({
    primaries: new Map(),
    wood: [
      {
        pts: [
          [320, 420],
          [330, 320],
          [310, 220],
        ],
        wRoot: 3,
        wTip: 0.7,
        gen: 0,
        handle: 'A',
        register: 'ink',
      },
    ],
    twigs: [],
    recordTwigs: [],
    anchors: new Map(),
    padsByHandle: new Map(withPads ? [['A', [padAt(300, 200)]]] : []),
    canopyPads: [],
    bridges: [],
    depthPads: withPads ? [padAt(320, 330)] : [],
    depthPadsVertical: withPads ? [padAt(320, 330)] : [],
    trunkPath: [
      [400, 600],
      [400, 300],
    ],
    coverageDealt: dealt,
  })
  const model = (grown: GrownTree): SceneModel => ({
    grown,
    register: 'wood',
    elementsByHandle: new Map([['A', element]]),
    discussion: new Map(),
    branches: [{ id: 'A', jin: false, widthScale: 1, wireSeatColour: null }],
    twigs: [],
    footing: { kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' },
    showExploratory: false,
    selectedId: null,
    pencil: null,
  })
  const fillCount = (grown: GrownTree): number => {
    const ctx = new RecordingContext()
    paintScene(ctx as unknown as CanvasRenderingContext2D, model(grown))
    return ctx.fills.length
  }

  it('the constant is the founder’s ~70%', () => {
    expect(TREE_FOLIAGE_DENSITY).toBe(0.7)
  })

  it('a dealt tree’s foliage fills fall to ~70% of the same form undealt; the wood is untouched', () => {
    const base = fillCount(mkGrown(false, false))
    const undealt = fillCount(mkGrown(false, true)) - base
    const dealt = fillCount(mkGrown(true, true)) - base
    expect(undealt).toBeGreaterThan(0)
    expect(dealt).toBeLessThan(undealt)
    // measured on this form: 517 → 385 fills, ratio ≈0.745 —
    // above the bare 0.7 because the pad painters' minimum
    // stamp counts (their max(16, …) / max(6, …) floors) do
    // not thin
    const ratio = dealt / undealt
    expect(ratio).toBeGreaterThanOrEqual(0.65)
    expect(ratio).toBeLessThanOrEqual(0.85)
  })
})
