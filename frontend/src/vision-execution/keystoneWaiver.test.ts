/**
 * Keystone waiver identification (gate W1, logic level).
 *
 * The frontend mirror of the backend's `is_keystone_one_task` must
 * offer the "I already know" control for exactly the keystone-1 task
 * of each seat — the first task in the seat's dependency chain inside
 * the "Meet your council" initiative — and for nothing else. The
 * backend re-checks at write time; these tests pin that the control
 * is not offered where the backend would record nothing, and is
 * offered (with the seat's own name) where it would.
 */
import { describe, it, expect } from 'vitest'
import { keystoneWaiverForTask, waiverOfferedForStatus } from './keystoneWaiver'
import type { Initiative, Project, Task } from './types'

function mkInitiative(partial: Partial<Initiative>): Initiative {
  return {
    id: 'init-1',
    source_idea_id: null,
    title: 'Meet your council',
    brief: '',
    status: 'Active',
    owner_id: null,
    evaluation_priority: null,
    estimated_cost_ai: '',
    estimated_timeframe_ai: '',
    philosophical_alignment_ai: '',
    next_step_ai: '',
    required_assets: [],
    dependencies: '',
    risks: '',
    recommendation: '',
    kill_criteria: '',
    notes: '',
    seed_key: 'meet-your-council',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...partial,
  }
}

function mkProject(partial: Partial<Project>): Project {
  return {
    id: 'proj-1',
    initiative_id: 'init-1',
    title: 'Project',
    brief: '',
    status: 'Ready',
    owner_id: null,
    supporting_owner_ids: [],
    priority: '',
    start_date: null,
    end_date: null,
    estimated_weekly_hours: null,
    next_step_ai: '',
    notes: '',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...partial,
  }
}

function mkTask(partial: Partial<Task>): Task {
  return {
    id: 'task-1',
    project_id: 'proj-1',
    parent_task_id: null,
    title: 'First meeting',
    description: '',
    assignee_id: null,
    status: 'Todo',
    priority: '',
    estimated_hours: null,
    due_date: null,
    dependency_ids: [],
    seat_ref: '',
    completion_criteria: '',
    notes: '',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    ...partial,
  }
}

/** One seat's 4-task chain inside its own keystone project. */
function seatChain(seatRef: string, projectId: string) {
  const k1 = mkTask({ id: `${seatRef}-k1`, project_id: projectId, seat_ref: seatRef, title: 'First meeting' })
  const k2 = mkTask({ id: `${seatRef}-k2`, project_id: projectId, seat_ref: seatRef, title: 'Strengths', dependency_ids: [k1.id] })
  const k3 = mkTask({ id: `${seatRef}-k3`, project_id: projectId, seat_ref: seatRef, title: 'Limits', dependency_ids: [k2.id] })
  const k4 = mkTask({ id: `${seatRef}-k4`, project_id: projectId, seat_ref: seatRef, title: 'Echo', dependency_ids: [k3.id] })
  return { k1, k2, k3, k4, all: [k1, k2, k3, k4] }
}

const initiative = mkInitiative({})
const guardianProject = mkProject({ id: 'proj-guardian', title: 'Meet the Guardian' })
const conductorProject = mkProject({ id: 'proj-conductor', title: 'Meet the Conductor' })
const maverickProject = mkProject({ id: 'proj-maverick', title: 'Meet the Maverick' })
const projects = [guardianProject, conductorProject, maverickProject]

describe('keystoneWaiverForTask', () => {
  it('offers the waiver on the entry seat (guardian) K1, with her name', () => {
    const chain = seatChain('guardian', guardianProject.id)
    const w = keystoneWaiverForTask(chain.k1, [initiative], projects, chain.all)
    expect(w).not.toBeNull()
    expect(w?.seatRef).toBe('guardian')
    expect(w?.seatName).toBe('Maeve')
    expect(w?.label).toBe('I already know Maeve')
  })

  it('offers the waiver on a later seat (conductor) K1, with her name', () => {
    const chain = seatChain('conductor', conductorProject.id)
    const w = keystoneWaiverForTask(chain.k1, [initiative], projects, chain.all)
    expect(w?.seatName).toBe('Aria')
    expect(w?.label).toBe('I already know Aria')
  })

  it('offers Jynx (maverick) a name-only label — no pronoun anywhere', () => {
    const chain = seatChain('maverick', maverickProject.id)
    const w = keystoneWaiverForTask(chain.k1, [initiative], projects, chain.all)
    expect(w?.label).toBe('I already know Jynx')
    expect(w?.label).not.toMatch(/\b(her|him|she|he|his|hers)\b/i)
  })

  it('does not offer the waiver on K2/K3/K4 of the same seat', () => {
    const chain = seatChain('guardian', guardianProject.id)
    for (const t of [chain.k2, chain.k3, chain.k4]) {
      expect(keystoneWaiverForTask(t, [initiative], projects, chain.all)).toBeNull()
    }
  })

  it('does not offer the waiver on an ordinary task (no seat_ref)', () => {
    const plain = mkTask({ id: 'plain-1', seat_ref: '' })
    expect(keystoneWaiverForTask(plain, [initiative], projects, [plain])).toBeNull()
  })

  it('does not offer the waiver on a seat task outside the keystone initiative', () => {
    const otherInitiative = mkInitiative({ id: 'init-2', title: 'Something else', seed_key: '' })
    const otherProject = mkProject({ id: 'proj-other', initiative_id: 'init-2' })
    const chain = seatChain('guardian', otherProject.id)
    const w = keystoneWaiverForTask(
      chain.k1,
      [initiative, otherInitiative],
      [...projects, otherProject],
      chain.all,
    )
    expect(w).toBeNull()
  })

  it('does not offer the waiver when no keystone initiative exists', () => {
    const chain = seatChain('guardian', guardianProject.id)
    expect(keystoneWaiverForTask(chain.k1, [], projects, chain.all)).toBeNull()
  })

  it('chain position, not list order, decides: K1 wins even when listed last', () => {
    const chain = seatChain('guardian', guardianProject.id)
    const reversed = [...chain.all].reverse()
    const w = keystoneWaiverForTask(chain.k1, [initiative], projects, reversed)
    expect(w?.seatRef).toBe('guardian')
    expect(keystoneWaiverForTask(chain.k2, [initiative], projects, reversed)).toBeNull()
  })
})

describe('waiverOfferedForStatus', () => {
  it('is offered while the meeting is still to happen', () => {
    expect(waiverOfferedForStatus('Todo')).toBe(true)
    expect(waiverOfferedForStatus('In Progress')).toBe(true)
    expect(waiverOfferedForStatus('Blocked')).toBe(true)
  })

  it('is never offered on a completed or dropped task', () => {
    expect(waiverOfferedForStatus('Done')).toBe(false)
    expect(waiverOfferedForStatus('done')).toBe(false)
    expect(waiverOfferedForStatus('Dropped')).toBe(false)
  })
})
