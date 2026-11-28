/**
 * Temporal standing — the client adapter for the ONE authoritative
 * fold (Remediation S2).
 *
 * Standing is folded on the server from the owner's full decision
 * stream (local_ai/vision_execution/temporal_standing.py) and served
 * by GET /vision-execution/temporal/standing. This module is the only
 * place that wire payload becomes the in-memory shape the board and
 * the Gantt consume. The client no longer folds decision rows itself:
 * the old mirror fold re-derived standing from
 * a capped (500), project-filtered decisions fetch, so allocation
 * records never reached it, older spans silently vanished, created_at
 * tie-order could resurrect superseded records, and its foldSeq was a
 * row count rather than the server's rowid stamp. Equivalence between
 * the two folds was proven over committed fixture streams before the
 * mirror was retired (see fixtures/generate_temporal_fold_fixtures.py
 * and temporalStandingAdapter.test.ts); consumers now read the
 * server's fold_seq from the payload, via this adapter.
 *
 * Every span record carries five orthogonal properties — origin,
 * standing, conditionality, confidence (derived server-side from the
 * effort representation), temporal role. None implies another.
 * Canonical project start_date/end_date are never written by any of
 * this.
 */

export type TemporalOrigin = 'visitor-recorded' | 'evidence-recovered' | 'derived' | 'proposed'

export type TemporalStanding =
  | 'historical observation'
  | 'evidence-recovered envelope'
  | 'provisional'
  | 'derived forecast'
  | 'visitor target'
  | 'established commitment'

export type TemporalRole = 'window' | 'deadline' | 'milestone' | 'hold'

export type EffortRepresentation =
  | { kind: 'exact'; hours: number }
  | { kind: 'interval'; low_hours: number; high_hours: number }
  | { kind: 'lower-bound'; hours: number }
  | { kind: 'upper-bound'; hours: number }
  | { kind: 'unknown' }

export interface TemporalAssumption {
  id: string
  type: string
  statement: string
}

export type TemporalConditionality =
  | { kind: 'unconditional' }
  | { kind: 'conditional'; assumption_set_id: string; assumptions: TemporalAssumption[] }

export interface TemporalSpanRecord {
  /** The recording decision's id — the span's name in the record. */
  id: string
  project_id: string
  /** ISO date/datetime, or null. A window with a null end is open-ended. */
  start: string | null
  end: string | null
  origin: TemporalOrigin
  standing: TemporalStanding
  role: TemporalRole
  conditionality: TemporalConditionality
  effort: EffortRepresentation
  /** Derived server-side from the effort representation — never free text. */
  confidence_label: string
  basis: string[]
  method: string
  supersedes: string | null
  note: string
  recorded_at: string | null
}

export interface TemporalAllocationRecord {
  id: string
  person_id: string
  /** Monday of the allocation's ISO week (YYYY-MM-DD). */
  week_start: string
  hours: number
  project_id: string | null
  recorded_at: string | null
}

/** One person's current-week capacity picture, computed server-side:
 *  reserved = established allocation hours in the current week's
 *  bucket; free may go negative — the deficit is carried explicitly,
 *  never clamped away. */
export interface TemporalPersonStanding {
  capacity_hours: number | null
  reserved_hours_current_week: number
  free_hours_current_week: number | null
  deficit_hours_current_week: number
}

/** The wire shape of GET /vision-execution/temporal/standing — the
 *  server fold, plus the persons picture. */
export interface TemporalStandingResponse {
  fold_seq: number
  folded_decisions?: number
  allocation_series_version: number
  projects: Record<
    string,
    {
      spans: TemporalSpanRecord[]
      spans_by_role: Partial<Record<TemporalRole, TemporalSpanRecord[]>>
    }
  >
  allocations: Record<
    string,
    { weeks: Record<string, { established_hours: number; entries: TemporalAllocationRecord[] }> }
  >
  persons: Record<string, TemporalPersonStanding>
}

export interface ProjectStanding {
  spans: TemporalSpanRecord[]
  byRole: Partial<Record<TemporalRole, TemporalSpanRecord[]>>
}

/** The in-memory shape components consume — the same shape the retired
 *  client fold produced, now sourced from the server fold. */
export interface TemporalStandingView {
  /** The SERVER fold's stamp (rowid of the latest decision folded) —
   *  consumers naming a stamp name this one. */
  foldSeq: number
  allocationSeriesVersion: number
  byProject: Map<string, ProjectStanding>
  /** person_id → week_start → established hours + entries. */
  allocations: Map<string, Map<string, { established_hours: number; entries: TemporalAllocationRecord[] }>>
  persons: Map<string, TemporalPersonStanding>
}

export function emptyTemporalStanding(): TemporalStandingView {
  return {
    foldSeq: 0,
    allocationSeriesVersion: 0,
    byProject: new Map(),
    allocations: new Map(),
    persons: new Map(),
  }
}

/**
 * Adapt one /temporal/standing payload into the consumer view. The
 * server fold is authoritative and has already validated every record
 * (fail-closed parsing, assumption-set hashes, Monday normalization);
 * the adapter only reshapes — it does not re-validate, re-fold, or
 * invent. A missing or malformed payload degrades to the empty view,
 * exactly as a failed standing read degrades surfaces to record-only
 * resolution.
 */
export function adaptTemporalStanding(payload: unknown): TemporalStandingView {
  const view = emptyTemporalStanding()
  if (!payload || typeof payload !== 'object') return view
  const p = payload as Partial<TemporalStandingResponse>
  view.foldSeq = typeof p.fold_seq === 'number' ? p.fold_seq : 0
  view.allocationSeriesVersion =
    typeof p.allocation_series_version === 'number' ? p.allocation_series_version : view.foldSeq
  for (const [projectId, project] of Object.entries(p.projects ?? {})) {
    const spans = Array.isArray(project?.spans) ? project.spans : []
    const byRole: Partial<Record<TemporalRole, TemporalSpanRecord[]>> = {}
    const rawByRole = project?.spans_by_role
    if (rawByRole && typeof rawByRole === 'object') {
      for (const [role, list] of Object.entries(rawByRole)) {
        if (Array.isArray(list)) byRole[role as TemporalRole] = list
      }
    }
    if (Object.keys(byRole).length === 0) {
      for (const span of spans) {
        const list = byRole[span.role] ?? []
        list.push(span)
        byRole[span.role] = list
      }
    }
    view.byProject.set(projectId, { spans, byRole })
  }
  for (const [personId, person] of Object.entries(p.allocations ?? {})) {
    const weeks = new Map<string, { established_hours: number; entries: TemporalAllocationRecord[] }>()
    for (const [week, bucket] of Object.entries(person?.weeks ?? {})) {
      weeks.set(week, {
        established_hours: typeof bucket?.established_hours === 'number' ? bucket.established_hours : 0,
        entries: Array.isArray(bucket?.entries) ? bucket.entries : [],
      })
    }
    view.allocations.set(personId, weeks)
  }
  for (const [personId, person] of Object.entries(p.persons ?? {})) {
    if (person && typeof person === 'object') view.persons.set(personId, person)
  }
  return view
}

/* ------------------------------------------------------------------ */
/* Unified span resolution                                            */
/* ------------------------------------------------------------------ */

/**
 * Standing precedence for projecting ONE window onto a surface: an
 * established commitment outranks a recovered envelope, which
 * outranks a forecast, a target, and finally a provisional
 * hypothesis. The fold keeps them all; this picks the working
 * window a surface draws, and the record it picked stays inspectable
 * (id + standing ride along on the resolved span).
 */
export const WINDOW_PRECEDENCE: TemporalStanding[] = [
  'established commitment',
  'historical observation',
  'evidence-recovered envelope',
  'derived forecast',
  'visitor target',
  'provisional',
]

export function pickWindowSpan(spans: TemporalSpanRecord[] | undefined): TemporalSpanRecord | null {
  if (!spans || spans.length === 0) return null
  const windows = spans.filter((s) => s.role === 'window')
  if (windows.length === 0) return null
  return [...windows].sort((a, b) =>
    WINDOW_PRECEDENCE.indexOf(a.standing) - WINDOW_PRECEDENCE.indexOf(b.standing) ||
    (b.recorded_at ?? '').localeCompare(a.recorded_at ?? '') ||
    b.id.localeCompare(a.id),
  )[0]
}
