/**
 * Bamboo wiring — the product derivation of a BambooSpec from the
 * Vision Execution record (benchLogic.buildBambooSpec /
 * buildTaskBamboo): children from parent_task_id tiers recursively,
 * discussionSeats verbatim from the foliage map, cycle safety, and
 * the loose-task register mirrored from buildLooseTaskTree.
 */
import { describe, it, expect } from 'vitest'
import type { Task } from '../vision-execution/types'
import { bambooStalkHeightScale } from './growth'
import {
  buildBambooSpec,
  buildLooseTaskTree,
  buildTaskBamboo,
  NO_FOLIAGE,
  type BenchEntities,
  type FoliageByTask,
} from './benchLogic'

function task(partial: Partial<Task> & { id: string }): Task {
  return {
    project_id: null,
    parent_task_id: null,
    title: partial.id,
    description: '',
    assignee_id: null,
    status: 'Todo',
    priority: '',
    estimated_hours: null,
    due_date: null,
    dependency_ids: [],
    completion_criteria: '',
    notes: '',
    created_at: '2026-05-01T00:00:00',
    updated_at: '2026-05-01T00:00:00',
    seat_ref: '',
    origin_seat: null,
    origin_conversation_id: null,
    origin_message_id: null,
    responsible_seat: null,
    ...partial,
  }
}

const ROOT = task({ id: 'root' })
const CHILD_A = task({ id: 'child-a', parent_task_id: 'root' })
const CHILD_B = task({ id: 'child-b', parent_task_id: 'root' })
const GRANDCHILD = task({ id: 'grandchild', parent_task_id: 'child-a' })

const ENTITIES: BenchEntities = {
  ideas: [],
  initiatives: [],
  projects: [],
  tasks: [ROOT, CHILD_A, CHILD_B, GRANDCHILD],
}

const FOLIAGE: FoliageByTask = new Map<string, readonly string[]>([
  ['root', ['mentor', 'guardian', 'ambassador']],
  ['child-a', ['champion']],
  ['grandchild', ['skeptic', 'mentor']],
])

describe('buildBambooSpec — the fixture-documented product derivation', () => {
  it('recurses over a 3-tier family via parent_task_id', () => {
    const spec = buildBambooSpec(ROOT, ENTITIES, FOLIAGE)
    expect(spec.handle).toBe('root')
    expect(spec.children?.map((c) => c.handle)).toEqual(['child-a', 'child-b'])
    const a = spec.children![0]
    expect(a.children?.map((c) => c.handle)).toEqual(['grandchild'])
    expect(a.children![0].children).toEqual([])
    expect(spec.children![1].children).toEqual([])
  })

  it('carries discussionSeats verbatim from the foliage map, per task', () => {
    const spec = buildBambooSpec(ROOT, ENTITIES, FOLIAGE)
    expect(spec.discussionSeats).toEqual(['mentor', 'guardian', 'ambassador'])
    expect(spec.children![0].discussionSeats).toEqual(['champion'])
    // verbatim — even the skeptic id passes through the spec;
    // growth.ts's §7 exclusion is what keeps her from foliating
    expect(spec.children![0].children![0].discussionSeats).toEqual(['skeptic', 'mentor'])
  })

  it('absent foliage is an empty seat list, not an invention', () => {
    const spec = buildBambooSpec(ROOT, ENTITIES, NO_FOLIAGE)
    expect(spec.discussionSeats).toEqual([])
    expect(spec.children![0].discussionSeats).toEqual([])
  })

  it('a record cycle does not hang or repeat a culm', () => {
    const x = task({ id: 'x', parent_task_id: 'y' })
    const y = task({ id: 'y', parent_task_id: 'x' })
    const cyclic: BenchEntities = { ideas: [], initiatives: [], projects: [], tasks: [x, y] }
    const spec = buildBambooSpec(x, cyclic, NO_FOLIAGE)
    expect(spec.handle).toBe('x')
    expect(spec.children?.map((c) => c.handle)).toEqual(['y'])
    expect(spec.children![0].children).toEqual([])
    const self = task({ id: 'self', parent_task_id: 'self' })
    const selfEntities: BenchEntities = {
      ideas: [],
      initiatives: [],
      projects: [],
      tasks: [self],
    }
    expect(buildBambooSpec(self, selfEntities, NO_FOLIAGE).children).toEqual([])
  })
})

describe('buildTaskBamboo', () => {
  it('register mirrors the loose-task tree register exactly', () => {
    const loose = buildLooseTaskTree(ROOT, FOLIAGE)
    const { register, registerRule } = buildTaskBamboo(ROOT, ENTITIES, FOLIAGE)
    expect(register).toBe(loose.register)
    expect(registerRule).toBe(loose.registerRule)
  })

  it('grows one culm per task in the family', () => {
    const { bamboo } = buildTaskBamboo(ROOT, ENTITIES, FOLIAGE)
    expect(bamboo.handle).toBe('root')
    expect(bamboo.culms.map((c) => c.handle)).toEqual([
      'root',
      'child-a',
      'grandchild',
      'child-b',
    ])
    expect(bamboo.culms).toHaveLength(ENTITIES.tasks.length)
  })

  it("the primary culm's height follows bambooStalkHeightScale of the endpoint seat count", () => {
    const { bamboo } = buildTaskBamboo(ROOT, ENTITIES, FOLIAGE)
    const primary = bamboo.culms[0]
    // root's endpoint list names 3 foliating seats
    expect(primary.heightScale).toBeCloseTo(bambooStalkHeightScale(3), 12)
    const bare = buildTaskBamboo(ROOT, ENTITIES, NO_FOLIAGE).bamboo.culms[0]
    expect(bare.heightScale).toBeCloseTo(bambooStalkHeightScale(0), 12)
  })
})
