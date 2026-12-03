/**
 * Step 2B (ORGANIC) — the Bench growth refinement, verified:
 * golden-ratio dealing, neutral-pink foliage, canopy from
 * structure, the repaired root fan, the stroke along the proposed
 * branch's line, and the wide branch-portrait.
 * (Consolidation Rulings 3, 6, 8 + founder amendments, 2026-12-02.)
 */
import { describe, it, expect } from 'vitest'
import {
  foliageCoverage,
  growTree,
  INV_PHI_SQ,
  neutralTints,
  padStyleFor,
  PARAMS,
  PHI,
  TINTS,
  type BenchElement,
  type BenchTwigSpec,
} from './growth'
import { SEAT_COLORS, hexToRgbTuple } from '../council/colors'
import {
  footingRoots,
  footingTriangle,
  paintBranchPortrait,
  pencilStrokeLine,
  pencilStrokePolygon,
  POT_BOUNDS,
} from './paint'
import { buildBranchPortrait } from './benchLogic'
import type { Initiative, Project, Task } from '../vision-execution/types'

const el = (handle: string, weight: number, side: 1 | -1, tGrow: number): BenchElement => ({
  handle,
  register: 'ink',
  side,
  tGrow,
  elev: 16 + weight * 2.2,
  lenOld: 46 + weight * 15,
  sprite: 1,
})

describe('golden-ratio geometry (Ruling 3)', () => {
  it('the dealt ratio IS the Living Tree PHI mathematics: 1/PHI²', () => {
    expect(PHI).toBeCloseTo(1.618033988749895, 12)
    expect(PARAMS.ratio[0]).toBeCloseTo(INV_PHI_SQ, 12)
    expect(PARAMS.ratio[1]).toBeCloseTo(INV_PHI_SQ, 12)
    expect(INV_PHI_SQ).toBeCloseTo(0.3819660112501051, 12)
  })

  it('growth stays deterministic: the same record grows the identical tree', () => {
    const elements = [el('A', 8, -1, 0.3), el('B', 6, 1, 0.6)]
    const specs: BenchTwigSpec[] = [
      { handle: 'T1', parentHandle: 'A', register: 'ink', station: 0.5, fork: 1, lenOld: 52, sprite: 1 },
    ]
    const a = growTree(elements, [], specs)
    const b = growTree(elements, [], specs)
    expect(JSON.stringify(a.wood.map((w) => w.pts))).toBe(JSON.stringify(b.wood.map((w) => w.pts)))
    expect(JSON.stringify(a.canopyPads)).toBe(JSON.stringify(b.canopyPads))
  })
})

describe('foliage neutrality (Rulings 3+6, pink amendment)', () => {
  it('every neutral tint is in the pink family and none is a seat colour', () => {
    const seatRgbs = Object.values(SEAT_COLORS).map((h) => hexToRgbTuple(h).join(','))
    for (const sprite of [0, 1, 2, 3, 4]) {
      for (const [petal, centre] of neutralTints(sprite)) {
        for (const rgb of [petal, centre]) {
          // pink family: red strongest, blue above green — never grey/cream
          expect(rgb[0]).toBeGreaterThan(rgb[1])
          expect(rgb[2]).toBeGreaterThan(rgb[1])
          expect(seatRgbs).not.toContain(rgb.join(','))
        }
      }
    }
    for (const [petal, centre] of Object.values(TINTS)) {
      expect(petal[0]).toBeGreaterThan(petal[1])
      expect(centre[0]).toBeGreaterThan(centre[1])
    }
  })

  it('padStyleFor never returns a seat tint and never steps density', () => {
    const elements = [el('A', 8, -1, 0.3)]
    const grown = growTree(elements)
    const discussion = new Map([['A', ['Maeve']]])
    for (const pads of grown.padsByHandle.values()) {
      for (const pad of pads) {
        const withAttention = padStyleFor(pad, new Map(elements.map((e) => [e.handle, e])), discussion)
        const without = padStyleFor(pad, new Map(elements.map((e) => [e.handle, e])), new Map())
        expect(withAttention).toEqual(without)
        expect(withAttention!.density).toBe(1.0)
        expect(withAttention!.tints).toEqual(neutralTints(1))
      }
    }
  })
})

describe('canopy follows structure (Ruling 3)', () => {
  it('coverage does not decrease as structure develops: bare → branched → twigged', () => {
    const bare = growTree([el('A', 3, -1, 0.5)])
    const branched = growTree([el('A', 8, -1, 0.25), el('B', 8, 1, 0.5), el('C', 7, -1, 0.75)])
    const twigged = growTree(
      [el('A', 8, -1, 0.25), el('B', 8, 1, 0.5), el('C', 7, -1, 0.75)],
      [],
      [
        { handle: 'T1', parentHandle: 'A', register: 'ink', station: 0.4, fork: 1, lenOld: 60, sprite: 1 },
        { handle: 'T2', parentHandle: 'B', register: 'ink', station: 0.6, fork: -1, lenOld: 60, sprite: 1 },
        { handle: 'T3', parentHandle: 'C', register: 'ink', station: 0.5, fork: 1, lenOld: 60, sprite: 1 },
      ],
    )
    expect(branched.canopyPads.length).toBeGreaterThan(bare.canopyPads.length)
    expect(foliageCoverage(branched)).toBeGreaterThan(foliageCoverage(bare))
    expect(foliageCoverage(twigged)).toBeGreaterThanOrEqual(foliageCoverage(branched))
  })

  it('canopy pads sit ON the developed wood, not only at twig tips', () => {
    const grown = growTree([el('A', 9, -1, 0.3), el('B', 9, 1, 0.65)])
    expect(grown.canopyPads.length).toBeGreaterThan(0)
    const woodPts = grown.wood.filter((w) => w.gen > 0).flatMap((w) => w.pts)
    for (const pad of grown.canopyPads) {
      const d = Math.min(...woodPts.map(([x, y]) => Math.hypot(x - pad.c[0], y - pad.c[1])))
      expect(d).toBeLessThan(30)
    }
  })
})

describe('root fan repair (Ruling 8, ruled form §10.2)', () => {
  const documented = { kind: 'documented' as const, proseChars: 2400, proseScale: 1, rule: '' }
  const reported = { kind: 'reported' as const, proseChars: 200, proseScale: 0.2, rule: '' }

  it('fan geometry is contained by the pot bounds at maximum prose', () => {
    const ft = footingTriangle(documented)!
    for (const [x, y] of ft.tri) {
      expect(x).toBeGreaterThanOrEqual(POT_BOUNDS.bodyTopLeft - 2)
      expect(x).toBeLessThanOrEqual(POT_BOUNDS.bodyTopRight + 2)
      expect(y).toBeLessThanOrEqual(POT_BOUNDS.soilY)
      expect(y).toBeGreaterThan(POT_BOUNDS.rimY - 60)
    }
    expect(ft.baseHalf * 2).toBeLessThanOrEqual(POT_BOUNDS.bodyTopRight - POT_BOUNDS.bodyTopLeft)
    for (const root of footingRoots(documented)) {
      for (const [x] of root) {
        expect(x).toBeGreaterThanOrEqual(POT_BOUNDS.bodyTopLeft - 2)
        expect(x).toBeLessThanOrEqual(POT_BOUNDS.bodyTopRight + 2)
      }
    }
  })

  it('the apex sits on the trunk and the roots rise from the soil line', () => {
    const ft = footingTriangle(documented)!
    const apex = ft.tri[2]
    expect(apex[1]).toBeLessThan(POT_BOUNDS.soilY)
    for (const root of footingRoots(documented)) {
      expect(root[0][1]).toBe(POT_BOUNDS.soilY)
      expect(root[root.length - 1][0]).toBeCloseTo(apex[0], 6)
    }
  })

  it('fan mass tracks prose within its small limit; assumed footing has no fan', () => {
    expect(footingTriangle(reported)!.baseHalf).toBeLessThan(footingTriangle(documented)!.baseHalf)
    expect(footingRoots(reported).length).toBeLessThan(footingRoots(documented).length)
    expect(footingTriangle({ kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' })).toBeNull()
    expect(footingRoots({ kind: 'assumed', proseChars: 0, proseScale: 0, rule: '' })).toEqual([])
  })
})

describe('brush stroke repair (Ruling 8, ruled form §10.1)', () => {
  it('the stroke polygon follows the proposed branch’s dealt line', () => {
    const grown = growTree([el('A', 8, -1, 0.3), el('B', 6, 1, 0.6)])
    const line = grown.primaries.get('A')!
    const polygon = pencilStrokePolygon(line)
    expect(polygon.length).toBeGreaterThan(10)
    const centre = pencilStrokeLine(line)
    // every polygon vertex hugs the branch's own centreline
    for (const [x, y] of polygon) {
      const d = Math.min(...centre.map(([cx, cy]) => Math.hypot(cx - x, cy - y)))
      expect(d).toBeLessThan(6)
    }
    // and the stroke spans the branch: its ends reach the line's ends
    const near = (p: readonly number[]) =>
      Math.min(...polygon.map(([x, y]) => Math.hypot(x - p[0], y - p[1])))
    expect(near(centre[0])).toBeLessThan(8)
    expect(near(centre[centre.length - 1])).toBeLessThan(8)
  })
})

describe('branch portrait — bushes wide (ruled form §10.8)', () => {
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
  const ini: Initiative = {
    id: 'ini-1', source_idea_id: null, title: 'Season', brief: '', status: 'Active',
    owner_id: null, evaluation_priority: null, estimated_cost_ai: '', estimated_timeframe_ai: '',
    philosophical_alignment_ai: '', next_step_ai: '', required_assets: [], dependencies: '',
    risks: '', recommendation: '', kill_criteria: '', notes: '',
    created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
  }
  const proj: Project = {
    id: 'B1', initiative_id: 'ini-1', title: 'Winter season', brief: '', status: 'Active',
    owner_id: null, supporting_owner_ids: [], priority: '', start_date: null, end_date: null,
    estimated_weekly_hours: null, next_step_ai: '', notes: '',
    created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
  }

  it('the wide-grown portrait form is wider than tall, and paints bare (no pot, no wire)', () => {
    const entities = {
      ideas: [],
      initiatives: [ini],
      projects: [proj],
      tasks: [
        task({ id: 'T1', status: 'In Progress' }),
        task({ id: 'T2' }),
        task({ id: 'T3', status: 'Done' }),
      ],
    }
    const portrait = buildBranchPortrait(ini, proj, entities)
    const fills: string[] = []
    const strokes: string[] = []
    const ctx = {
      fills, strokes,
      fillStyle: '', strokeStyle: '', lineWidth: 1, lineCap: 'butt', globalAlpha: 1,
      save() {}, restore() {}, beginPath() {}, moveTo() {}, lineTo() {}, closePath() {},
      clip() {}, clearRect() {}, fillRect() { fills.push(String(this.fillStyle)) },
      fill() { fills.push(String(this.fillStyle)) },
      stroke() { strokes.push(String(this.strokeStyle)) },
      ellipse() {}, arc() {}, setTransform() {}, translate() {}, scale() {},
    }
    const size = paintBranchPortrait(
      ctx as unknown as CanvasRenderingContext2D,
      portrait.grown, portrait.handle, portrait.elementsByHandle,
      { x: 0, y: 0, w: 800, h: 800 },
    )
    expect(size).not.toBeNull()
    expect(size!.width).toBeGreaterThan(size!.height)
    // bare: the terracotta pot colour never paints in a portrait
    expect(fills).not.toContain('rgba(162,103,74,1)')
    expect(fills.length).toBeGreaterThan(5)
  })

  it('wide habit geometry: a single branch grown wide spans wider than the same branch grown on the bench', () => {
    const bench = growTree([el('A', 8, 1, 0.5)])
    const wide = growTree([el('A', 8, 1, 0.5)], [], [], { habit: 'wide' })
    const span = (g: typeof bench) => {
      const pts = g.wood.filter((w) => w.handle === 'A').flatMap((w) => w.pts)
      const xs = pts.map((p) => p[0])
      const ys = pts.map((p) => p[1])
      return { w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys) }
    }
    expect(span(wide).w / span(wide).h).toBeGreaterThan(span(bench).w / span(bench).h)
  })
})
