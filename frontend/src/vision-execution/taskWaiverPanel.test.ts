// @vitest-environment jsdom
/**
 * Keystone waiver affordance in the real TaskDetailPanel (gates W1/W2).
 *
 * W1: the "I already know <seat>" control renders on an incomplete
 * keystone-1 task — and nowhere else: not on a later keystone of the
 * same seat, not on an ordinary task, not on a completed K1.
 * W2: activating it issues exactly one task PATCH in the backend's
 * contract shape — { status: 'Done', waiver: true } — the marker
 * `TaskUpdate.waiver` consumes (see tests/test_keystone_waiver_route.py
 * for the same body driven through the real route). A plain Done
 * click on the same task carries NO marker.
 *
 * On-device painting is not asserted here; that remains the founder's
 * eye-check.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { TaskDetailPanel } from './VisionExecutionView'
import type { Initiative, Project, Task } from './types'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

function mkInitiative(partial: Partial<Initiative>): Initiative {
  return {
    id: 'init-1', source_idea_id: null, title: 'Meet your council', brief: '',
    status: 'Active', owner_id: null, evaluation_priority: null,
    estimated_cost_ai: '', estimated_timeframe_ai: '', philosophical_alignment_ai: '',
    next_step_ai: '', required_assets: [], dependencies: '', risks: '',
    recommendation: '', kill_criteria: '', notes: '', seed_key: 'meet-your-council',
    created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
    ...partial,
  }
}

function mkProject(partial: Partial<Project>): Project {
  return {
    id: 'proj-1', initiative_id: 'init-1', title: 'Project', brief: '',
    status: 'Ready', owner_id: null, supporting_owner_ids: [], priority: '',
    start_date: null, end_date: null, estimated_weekly_hours: null,
    next_step_ai: '', notes: '',
    created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
    ...partial,
  }
}

function mkTask(partial: Partial<Task>): Task {
  return {
    id: 'task-1', project_id: 'proj-1', parent_task_id: null, title: 'First meeting',
    description: '', assignee_id: null, status: 'Todo', priority: '',
    estimated_hours: null, due_date: null, dependency_ids: [], seat_ref: '',
    completion_criteria: '', notes: '',
    created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-01T00:00:00Z',
    ...partial,
  }
}

const initiative = mkInitiative({})
const guardianProject = mkProject({ id: 'proj-guardian' })
const conductorProject = mkProject({ id: 'proj-conductor' })

const guardianK1 = mkTask({ id: 'guardian-k1', project_id: guardianProject.id, seat_ref: 'guardian' })
const guardianK2 = mkTask({
  id: 'guardian-k2', project_id: guardianProject.id, seat_ref: 'guardian',
  title: 'Strengths', dependency_ids: [guardianK1.id],
})
const conductorK1 = mkTask({ id: 'conductor-k1', project_id: conductorProject.id, seat_ref: 'conductor' })
const ordinary = mkTask({ id: 'plain-1', project_id: guardianProject.id, seat_ref: '', title: 'Book the venue' })
const allTasks = [guardianK1, guardianK2, conductorK1, ordinary]
const allProjects = [guardianProject, conductorProject]

let container: HTMLDivElement
let root: Root
let patchCalls: Array<{ path: string; body: Record<string, unknown> }>

async function renderPanel(task: Task) {
  patchCalls = []
  const apiGet = vi.fn(async (_path: string) => task)
  const apiPatch = vi.fn(async (path: string, body: unknown) => {
    patchCalls.push({ path, body: body as Record<string, unknown> })
    return { ...task, status: (body as { status?: string }).status ?? task.status }
  })
  const apiPost = vi.fn(async () => ({}))
  const apiDelete = vi.fn(async () => undefined)
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root.render(
      React.createElement(TaskDetailPanel, {
        taskId: task.id,
        initiatives: [initiative],
        projects: allProjects,
        tasks: allTasks,
        persons: [],
        onClose: () => {},
        onSaved: () => {},
        apiGet,
        apiPatch,
        apiPost,
        apiDelete,
      }),
    )
  })
  // Flush the panel's task-load effect.
  await act(async () => {})
  await act(async () => {})
}

function buttonByText(text: string): HTMLButtonElement | undefined {
  return [...container.querySelectorAll('button')].find(
    (b) => b.textContent?.trim() === text,
  ) as HTMLButtonElement | undefined
}

async function click(btn: HTMLButtonElement) {
  await act(async () => {
    btn.dispatchEvent(new MouseEvent('click', { bubbles: true }))
  })
  await act(async () => {})
  await act(async () => {})
}

beforeEach(() => {
  // Panel children (deferred prompts, invite chips) fetch on mount;
  // answer everything with an empty JSON list.
  vi.stubGlobal('fetch', vi.fn(async () => ({
    ok: true,
    status: 200,
    json: async () => [],
    text: async () => '[]',
  })))
})

afterEach(async () => {
  if (root) await act(async () => { root.unmount() })
  container?.remove()
  vi.unstubAllGlobals()
})

describe('TaskDetailPanel keystone waiver', () => {
  it('W1: renders "I already know Maeve" on the entry seat\'s incomplete K1', async () => {
    await renderPanel(guardianK1)
    expect(buttonByText('I already know Maeve')).toBeDefined()
  })

  it('W1: renders "I already know Aria" on a later seat\'s incomplete K1', async () => {
    await renderPanel(conductorK1)
    expect(buttonByText('I already know Aria')).toBeDefined()
  })

  it('W1: does not render on K2 of the same seat', async () => {
    await renderPanel(guardianK2)
    expect(buttonByText('I already know Maeve')).toBeUndefined()
  })

  it('W1: does not render on an ordinary task', async () => {
    await renderPanel(ordinary)
    expect([...container.querySelectorAll('button')].some((b) => b.textContent?.includes('I already know'))).toBe(false)
  })

  it('W1: does not render on a completed K1', async () => {
    await renderPanel({ ...guardianK1, status: 'Done' })
    expect(buttonByText('I already know Maeve')).toBeUndefined()
  })

  it('W2: waiving PATCHes { status: "Done", waiver: true } once, then shows the ordinary completed state', async () => {
    await renderPanel(guardianK1)
    const btn = buttonByText('I already know Maeve')
    expect(btn).toBeDefined()
    await click(btn as HTMLButtonElement)
    expect(patchCalls).toEqual([
      { path: '/tasks/guardian-k1', body: { status: 'Done', waiver: true } },
    ])
    // Normal data flow afterwards: waiver gone, completion reads as Reopen.
    expect(buttonByText('I already know Maeve')).toBeUndefined()
    expect(buttonByText('Reopen')).toBeDefined()
  })

  it('W2: a plain Done click on the same K1 carries NO waiver marker', async () => {
    await renderPanel(guardianK1)
    const done = buttonByText('Done')
    expect(done).toBeDefined()
    await click(done as HTMLButtonElement)
    expect(patchCalls).toHaveLength(1)
    expect(patchCalls[0].path).toBe('/tasks/guardian-k1')
    expect(patchCalls[0].body).toEqual({ status: 'Done' })
    expect('waiver' in patchCalls[0].body).toBe(false)
  })
})
