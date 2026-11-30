/**
 * Keystone waiver ("I already know") — frontend identification logic.
 *
 * The waiver is the visitor's own declaration that they have already
 * met a seat, recorded by the backend at the trusted task-update
 * boundary: a keystone-1 task flipped to Done with `waiver: true` on
 * the PATCH records a `keystone_waived` activity event before the
 * completion event (PR #520). This module only decides whether the
 * control is OFFERED for a task; the backend re-checks keystone-1
 * status at write time and remains the authority — a marker on any
 * other task records nothing.
 *
 * The identification mirrors the backend's
 * `keystone_seeding.is_keystone_one_task` exactly:
 *  1. the task carries a canonical seat_ref;
 *  2. its project belongs to the "Meet your council" initiative
 *     (seed_key "meet-your-council");
 *  3. among that initiative's tasks for the same seat, it is first in
 *     the dependency chain (chain depth 0, the backend's _chain_order).
 */
import { SEAT_NAME_BY_ARCHETYPE } from '../bench/benchLogic'
import type { Initiative, Project, Task } from './types'

export const KEYSTONE_INITIATIVE_SEED_KEY = 'meet-your-council'

export interface KeystoneWaiver {
  seatRef: string
  seatName: string
  /** Visitor-natural control label, e.g. "I already know Maeve".
   *  Name-only for every seat — no pronouns, so Jynx (they/them)
   *  needs no special case and no seat can be misgendered. */
  label: string
}

/** Chain depth within one seat's task set, mirroring the backend's
 *  `_chain_order` depth walk (first in-set dependency, cycle-safe). */
function chainDepth(task: Task, byId: Map<string, Task>): number {
  let depth = 0
  const seen = new Set<string>()
  let cur = task
  for (;;) {
    const deps = (cur.dependency_ids ?? []).filter((x) => byId.has(x))
    if (deps.length === 0 || seen.has(deps[0])) return depth
    seen.add(deps[0])
    depth += 1
    cur = byId.get(deps[0]) as Task
  }
}

/**
 * The waiver offered for `task`, or null when the task is not a
 * keystone-1 task. Status is deliberately NOT judged here — the
 * caller applies its own current status (the detail panel's form
 * status can differ from the loaded row while editing).
 */
export function keystoneWaiverForTask(
  task: Task,
  initiatives: Initiative[],
  projects: Project[],
  tasks: Task[],
): KeystoneWaiver | null {
  const seatRef = task.seat_ref ?? ''
  const seatName = SEAT_NAME_BY_ARCHETYPE[seatRef]
  if (!seatRef || !seatName) return null
  const initiative = initiatives.find(
    (i) => (i.seed_key ?? '') === KEYSTONE_INITIATIVE_SEED_KEY,
  )
  if (!initiative) return null
  const projectIds = new Set(
    projects.filter((p) => p.initiative_id === initiative.id).map((p) => p.id),
  )
  if (!task.project_id || !projectIds.has(task.project_id)) return null
  const pool = tasks.some((t) => t.id === task.id) ? tasks : [...tasks, task]
  const mine = pool.filter(
    (t) =>
      t.project_id != null &&
      projectIds.has(t.project_id) &&
      (t.seat_ref ?? '') === seatRef,
  )
  if (mine.length === 0) return null
  const byId = new Map(mine.map((t) => [t.id, t]))
  const ordered = mine
    .map((t, idx) => ({ t, idx, depth: chainDepth(t, byId) }))
    .sort((a, b) => a.depth - b.depth || a.idx - b.idx)
  if (ordered[0].t.id !== task.id) return null
  return { seatRef, seatName, label: `I already know ${seatName}` }
}

/** The control is offered only while the task is still to be met:
 *  never on a completed task, never on a dropped one. */
export function waiverOfferedForStatus(status: string): boolean {
  const s = status.trim().toLowerCase()
  return s !== 'done' && s !== 'dropped'
}
