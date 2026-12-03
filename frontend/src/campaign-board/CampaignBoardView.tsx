/**
 * Valen's Campaign Board — the production surface.
 *
 * A projection of the user's real Vision Execution work: the overview
 * is one shared map — every project nested under its initiative's
 * ground, dated projects running dotted routes whose length is their
 * recorded time span (the key stands in the painting's own legend
 * square, top right), undated projects standing
 * unspanned at their camp; taps un-nest, then open maps — a lane's
 * first tap expands its scene, its second opens the focus
 * board — declared terrain, two speculative routes over the project's
 * recorded tasks, movable waypoints whose position IS the task's due
 * date, and obstacles classified from the record. The focus board also
 * draws the project's reported circumstances (its linked open signals,
 * standing: reported — never upgraded to confirmed) and the capacity
 * load of the people on the work (the Radar's overcapacity rule).
 * Rivers and Holds are the user's own terrain declarations — made
 * in conversation with Valen and recorded as VE decisions; the
 * board reads them from that record on load and never writes them.
 * A tap stages an object tentatively in the conversation; a drag
 * never stages anything. The one surface write is a dragged
 * waypoint's due date, through the existing VE PATCH endpoint;
 * routes themselves are provisional arrangements, stored nowhere.
 *
 * Talk is the existing council conversation, locked onto no one but
 * opened with Valen (champion), carrying the focused project/task as
 * live context on every turn — the same seam the Vision Map's stone
 * sheet uses. No separate chat engine.
 *
 * Governing design: zenaf-valen-campaign-board-brief-2026-11-17.md.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import CouncilChat from '../chat/CouncilChat'
import { stagedSubjectContext, type CarriedSubject } from '../chat/stagedSubject'
import SplitShell from '../components/SplitShell'
import SeatGate from '../components/SeatGate'
import { useImagePreloadGate } from '../imagePreload'
import { SEAT_COLORS } from '../council/colors'
import championLogo from '../assets/seats/champion-logo.png'
import championMedallion from './assets/champion-logo-medallion.png'
import ensoSunUrl from '../assets/living-sky/enso-sun.webp'
import ensoMoonUrl from '../assets/living-sky/enso-moon.webp'
import moonFaceUrl from '../assets/living-sky/moon-face.webp'
import { ensoAngleDeg, moonDarkOpacity, moonPathD, moonRingAngleDeg } from '../living-tree/astro'
import { boardPreloader } from './boardPreload'
import { boardSkyAt, type BoardSkyState } from './boardSky'
import type { Project, Task } from '../vision-execution/types'
import type { TemporalSpanRecord } from '../vision-execution/temporalStandingAdapter'
import { fetchBoardEntities, patchTaskDueDate, type BoardEntities } from './boardApi'
import campaignMapArt from './assets/campaign-map.jpg'
import spriteCamp from './assets/sprites/camp.webp'
import spriteCrag from './assets/sprites/obstacle-crag.webp'
import spriteCopse from './assets/sprites/the-copse.webp'
import spriteFinishBanner from './assets/sprites/finish-banner.webp'
import spriteHoldWaystation from './assets/sprites/hold-waystation.webp'
import spriteGrove from './assets/sprites/the-grove.webp'
import spriteHill from './assets/sprites/the-hill.webp'
import spriteMountain from './assets/sprites/the-mountain.webp'
import spriteOpenGround from './assets/sprites/open-ground.webp'
import spriteStronghold from './assets/sprites/stronghold.webp'
import {
  buildOverview,
  buildRoutes,
  dateAtFraction,
  declareTerrain,
  deriveCapacityPicture,
  deriveDeclarations,
  deriveInitiativeTerrain,
  deriveObstacles,
  deriveSignalMarkers,
  estimateLabelWidth,
  fractionForDate,
  fullDate,
  groupOverviewByInitiative,
  layoutBoardLabels,
  panViewport,
  projectSpan,
  riverBand,
  shortDate,
  signalsForProject,
  spanStandingStyle,
  stripWaypointLabels,
  toLocalDateTimeString,
  zoomViewport,
  type BoardLabelItem,
  type BoardLabelPlacement,
  type BoardObstacle,
  type BoardWaypoint,
  type HoldDeclaration,
  type MapViewport,
  type OverviewGroup,
  type OverviewProject,
  type PersonCapacity,
  type RiverDeclaration,
  type SignalMarker,
  type TerrainFeature,
  type TerrainKind,
} from './boardLogic'

const MAP_W = 800
const FOCUS_H = 500
const X0 = 64
const X1 = 736
const MID_Y = 252
const ROUTE_A_Y = 148
const ROUTE_B_Y = 356

const INK = '#2b2118'
const PARCHMENT = '#f1e8d0'
const EMBER = '#a63d2a'
const PROJECT_COLORS = ['#54683f', '#a63d2a', '#33655f', '#175e54', '#a8741a', '#7a4a8c', '#8c5a2e']

type Selection =
  | { kind: 'waypoint'; taskId: string }
  | { kind: 'obstacle'; obstacleId: string }
  | { kind: 'terrain'; feature: TerrainFeature }
  | { kind: 'signal'; signalId: string }
  | { kind: 'river'; riverId: string }
  | { kind: 'hold'; holdId: string }
  | { kind: 'capacity'; personId: string }
  | { kind: 'finish' }
  | { kind: 'start' }
  | null

function xForFraction(f: number): number {
  return X0 + f * (X1 - X0)
}

function fractionForX(x: number): number {
  return Math.min(0.98, Math.max(0.02, (x - X0) / (X1 - X0)))
}

function waypointY(bandY: number, index: number): number {
  return bandY + ((index % 3) - 1) * 12
}

/** Smooth path through points (quadratic midpoints). */
function smoothPath(pts: { x: number; y: number }[]): string {
  if (pts.length < 2) return ''
  let d = `M ${pts[0].x} ${pts[0].y}`
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i].x + pts[i + 1].x) / 2
    const my = (pts[i].y + pts[i + 1].y) / 2
    d += ` Q ${pts[i].x} ${pts[i].y} ${mx} ${my}`
  }
  const last = pts[pts.length - 1]
  d += ` L ${last.x} ${last.y}`
  return d
}

function routePoints(
  waypoints: BoardWaypoint[],
  bandY: number,
  dragOverride: { taskId: string; fraction: number } | null,
): { x: number; y: number }[] {
  const pts = [{ x: X0, y: MID_Y }]
  waypoints.forEach((w) => {
    const f = dragOverride && dragOverride.taskId === w.task.id ? dragOverride.fraction : w.fraction
    pts.push({ x: xForFraction(f), y: waypointY(bandY, w.slot) })
  })
  pts.push({ x: X1, y: MID_Y })
  return pts
}

const IDENTITY_VIEWPORT: MapViewport = { scale: 1, x: 0, y: 0 }

/** Two-finger map gestures for the detail maps (founder,
 *  2026-11-29): two fingers down together pan the scene by
 *  their centre's movement and scale it by their spread,
 *  around the point the gesture began under — clamped by the
 *  boardLogic viewport math so the map can never be lost
 *  off-screen. A single pointer is never a map gesture: taps
 *  and waypoint drags keep their exact behaviour. When
 *  `canStart` refuses (a waypoint drag is live), the second
 *  finger is simply not a gesture — the drag in progress is
 *  never yanked into a pinch. The handlers spread onto the
 *  map's <svg>; positions are read in the svg's own frame
 *  units, so they agree with the scene's coordinates at any
 *  display size. */
function useMapGestures(opts: {
  viewportRef: React.MutableRefObject<MapViewport>
  setViewport: (v: MapViewport) => void
  canStart?: () => boolean
  onActiveChange?: (active: boolean) => void
}) {
  const pointersRef = useRef(new Map<number, { x: number; y: number }>())
  const gestureRef = useRef<{ vp: MapViewport; cx: number; cy: number; dist: number } | null>(null)
  const { viewportRef, setViewport, canStart, onActiveChange } = opts

  const pointInFrame = (e: React.PointerEvent): { x: number; y: number } => {
    const rect = (e.currentTarget as Element).getBoundingClientRect()
    return {
      x: ((e.clientX - rect.left) / rect.width) * MAP_W,
      y: ((e.clientY - rect.top) / rect.height) * FOCUS_H,
    }
  }

  const onPointerDown = (e: React.PointerEvent) => {
    pointersRef.current.set(e.pointerId, pointInFrame(e))
    if (pointersRef.current.size !== 2) return
    if (canStart && !canStart()) return
    const [a, b] = [...pointersRef.current.values()]
    gestureRef.current = {
      vp: viewportRef.current,
      cx: (a.x + b.x) / 2,
      cy: (a.y + b.y) / 2,
      dist: Math.max(1, Math.hypot(a.x - b.x, a.y - b.y)),
    }
    onActiveChange?.(true)
  }

  const onPointerMove = (e: React.PointerEvent) => {
    if (!pointersRef.current.has(e.pointerId)) return
    pointersRef.current.set(e.pointerId, pointInFrame(e))
    const g = gestureRef.current
    if (!g || pointersRef.current.size < 2) return
    const [a, b] = [...pointersRef.current.values()]
    const cx = (a.x + b.x) / 2
    const cy = (a.y + b.y) / 2
    const dist = Math.max(1, Math.hypot(a.x - b.x, a.y - b.y))
    const zoomed = zoomViewport(g.vp, { x: g.cx, y: g.cy }, dist / g.dist, MAP_W, FOCUS_H)
    setViewport(panViewport(zoomed, cx - g.cx, cy - g.cy, MAP_W, FOCUS_H))
  }

  const endPointer = (e: React.PointerEvent) => {
    pointersRef.current.delete(e.pointerId)
    if (pointersRef.current.size < 2 && gestureRef.current) {
      gestureRef.current = null
      onActiveChange?.(false)
    }
  }

  return {
    onPointerDown,
    onPointerMove,
    onPointerUp: endPointer,
    onPointerCancel: endPointer,
  }
}

/** Viewport state with its ref twin: gesture handlers and the
 *  drag's coordinate mapping read the ref (always current,
 *  never a stale render), the scene renders from the state. */
function useMapViewport() {
  const [viewport, setViewportState] = useState<MapViewport>(IDENTITY_VIEWPORT)
  const viewportRef = useRef<MapViewport>(IDENTITY_VIEWPORT)
  const setViewport = useCallback((v: MapViewport) => {
    viewportRef.current = v
    setViewportState(v)
  }, [])
  const resetViewport = useCallback(() => setViewport(IDENTITY_VIEWPORT), [setViewport])
  return { viewport, viewportRef, setViewport, resetViewport }
}

export default function CampaignBoardView({
  arriveSubject,
  onArriveSubjectConsumed,
}: {
  /** Subject carriage (Consolidation Rulings 2026-12-02, ruling
   *  9): a guest followed out of the Palace hands its subject
   *  through the door; the Board opens that task's project ground
   *  with the task itself staged as its waypoint, exactly as
   *  opening the ground and tapping the waypoint would.
   *  Consumed once. */
  arriveSubject?: CarriedSubject | null
  onArriveSubjectConsumed?: () => void
} = {}) {
  /* The door (founder, 2026-11-28): the board's map and
   * sprites warm behind Valen's pulsing logo before the
   * first lane paints. */
  const assetsReady = useImagePreloadGate(boardPreloader)
  const [entities, setEntities] = useState<BoardEntities | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [focusId, setFocusId] = useState<string | null>(null)
  /* An initiative's own map (founder, 2026-11-29 — the second
   * click on an initiative): the envelope scene with its
   * projects as waypoints. A waypoint tap stages the project
   * tentatively in the chat; a second tap on it opens the
   * project's focus board. Staging only — nothing here writes. */
  const [initiativeMapId, setInitiativeMapId] = useState<string | null>(null)
  const [mapStagedProjectId, setMapStagedProjectId] = useState<string | null>(null)
  const [selection, setSelection] = useState<Selection>(null)
  /* A no-timeframe project's red !, tapped on the overview:
   * the project stages in Valen's chat under a provisional-
   * timeframe ask (founder, 2026-11-27) until the chip is
   * set down or another lane takes the stage. */
  const [provisionalAskId, setProvisionalAskId] = useState<string | null>(null)
  const [drag, setDrag] = useState<{ taskId: string; fraction: number; moved: boolean } | null>(null)
  const [writeError, setWriteError] = useState<string | null>(null)
  const svgRef = useRef<SVGSVGElement | null>(null)
  const dragStart = useRef<{ x: number; taskId: string } | null>(null)
  /* The focus map's viewport (two-finger pan / pinch, founder
   * 2026-11-29). While a map gesture is live, waypoint presses
   * are not drags — the flag is how the waypoint seam knows. */
  const { viewport: focusViewport, viewportRef: focusViewportRef, setViewport: setFocusViewport, resetViewport: resetFocusViewport } = useMapViewport()
  const mapGestureActiveRef = useRef(false)

  const load = useCallback(async () => {
    try {
      setEntities(await fetchBoardEntities())
      setLoadError(null)
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : 'Could not load your work.')
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  /* Arrival (subject carriage, ruling 9): once the record is in,
   * open the carried task's ground and stage the task on it. A
   * task whose project the board does not hold — or a failed
   * load — leaves the plain overview standing; the carriage is
   * handed back either way. */
  const arrivalHandledRef = useRef<CarriedSubject | null>(null)
  useEffect(() => {
    if (!arriveSubject) return
    if (arrivalHandledRef.current === arriveSubject) return
    if (!entities && !loadError) return
    arrivalHandledRef.current = arriveSubject
    if (entities && arriveSubject.entityType === 'task') {
      const task = entities.tasks.find((t) => t.id === arriveSubject.entityId)
      if (task?.project_id && entities.projects.some((p) => p.id === task.project_id)) {
        setFocusId(task.project_id)
        setSelection({ kind: 'waypoint', taskId: task.id })
      }
    }
    onArriveSubjectConsumed?.()
  }, [arriveSubject, entities, loadError, onArriveSubjectConsumed])

  const nowMs = useMemo(() => Date.now(), [entities])
  // Temporal standing (S1 records; the fold is server-side since
  // Remediation S2) arrives with the entities from /temporal/standing:
  // span records the owner holds for each project, consumed by
  // projectSpan ahead of every record derivation.
  const standingByProject = useMemo(() => {
    const map = new Map<string, TemporalSpanRecord[]>()
    if (!entities) return map
    for (const [projectId, standing] of entities.temporalStanding.byProject) {
      map.set(projectId, standing.spans)
    }
    return map
  }, [entities])
  const overview = useMemo(
    () => (entities ? buildOverview(entities.projects, entities.tasks, nowMs, standingByProject) : []),
    [entities, nowMs, standingByProject],
  )
  // River/Hold declarations are read from the record: folded from
  // the owner's decision rows on load (Board interaction pass,
  // 2026-11-25). The board never holds declaration state of its own.
  const declarations = useMemo(
    () => (entities ? deriveDeclarations(entities.decisions) : { rivers: [], holds: [] }),
    [entities],
  )

  const focus = useMemo(() => {
    if (!entities || !focusId) return null
    const project = entities.projects.find((p) => p.id === focusId)
    if (!project) return null
    const projectTasks = entities.tasks.filter((t) => t.project_id === project.id)
    const span = projectSpan(project, projectTasks, nowMs, standingByProject.get(project.id))
    const projectSignals = signalsForProject(entities.signals, project, projectTasks)
    return {
      project,
      projectTasks,
      span,
      obstacles: deriveObstacles(project, projectTasks, entities.tasks, span, nowMs),
      terrain: declareTerrain(projectTasks),
      routes: buildRoutes(projectTasks, span),
      initiative: entities.initiatives.find((i) => i.id === project.initiative_id) ?? null,
      signalMarkers: deriveSignalMarkers(projectSignals, projectTasks, span),
      capacity: deriveCapacityPicture(
        project,
        entities.projects,
        entities.persons,
        entities.capacityProfiles,
        projectTasks,
      ),
      rivers: declarations.rivers.filter((r) => r.projectId === project.id),
      holds: declarations.holds.filter((h) => h.projectId === project.id),
    }
  }, [entities, focusId, nowMs, declarations, standingByProject])

  const applyTaskNow = useCallback((updated: Task) => {
    setEntities((prev) =>
      prev ? { ...prev, tasks: prev.tasks.map((t) => (t.id === updated.id ? updated : t)) } : prev,
    )
  }, [])

  /* Drag freeze (founder's glitching-nodes recording,
   * 2026-11-28): a commit from an earlier drag can land while
   * the visitor is already dragging the next node — applying
   * it mid-gesture re-lays the whole board under their finger
   * and every node jumps. While a drag is live, landed updates
   * queue; they apply the moment the gesture ends. */
  const dragLiveRef = useRef(false)
  const queuedTaskRef = useRef<Task | null>(null)
  const applyTask = useCallback(
    (updated: Task) => {
      if (dragLiveRef.current) {
        queuedTaskRef.current = updated
        return
      }
      applyTaskNow(updated)
    },
    [applyTaskNow],
  )
  const flushQueuedTask = useCallback(() => {
    const queued = queuedTaskRef.current
    queuedTaskRef.current = null
    if (queued) applyTaskNow(queued)
  }, [applyTaskNow])

  const commitDueDate = useCallback(
    async (taskId: string, localDateTime: string) => {
      setWriteError(null)
      try {
        applyTask(await patchTaskDueDate(taskId, localDateTime))
      } catch (e) {
        setWriteError(e instanceof Error ? e.message : 'That date could not be saved.')
      }
    },
    [applyTask],
  )

  /* ------------------------------ drag ------------------------------ */

  const svgX = useCallback((clientX: number): number => {
    const svg = svgRef.current
    if (!svg) return 0
    const rect = svg.getBoundingClientRect()
    // Through the viewport's inverse: a pointer position in
    // frame units names the scene point under it, at any zoom.
    const raw = ((clientX - rect.left) / rect.width) * MAP_W
    const vp = focusViewportRef.current
    return (raw - vp.x) / vp.scale
  }, [focusViewportRef])

  const onWaypointPointerDown = (e: React.PointerEvent, w: BoardWaypoint) => {
    if (w.done) return
    // A map gesture owns the surface while it runs: a press
    // landing mid-pinch is part of the gesture, never a drag.
    if (mapGestureActiveRef.current) return
    ;(e.currentTarget as Element).setPointerCapture(e.pointerId)
    dragStart.current = { x: e.clientX, taskId: w.task.id }
    dragLiveRef.current = true
    setDrag({ taskId: w.task.id, fraction: w.fraction, moved: false })
  }

  const onWaypointPointerMove = (e: React.PointerEvent, w: BoardWaypoint) => {
    if (!drag || drag.taskId !== w.task.id) return
    const fraction = fractionForX(svgX(e.clientX))
    const moved =
      drag.moved || (dragStart.current ? Math.abs(e.clientX - dragStart.current.x) > 4 : true)
    // Bail out on a no-change move: a fresh state object on
    // every pointermove re-renders the whole board at pointer
    // rate for nothing.
    if (fraction === drag.fraction && moved === drag.moved) return
    setDrag({ taskId: w.task.id, fraction, moved })
  }

  const onWaypointPointerUp = (e: React.PointerEvent, w: BoardWaypoint) => {
    if (!drag || drag.taskId !== w.task.id) return
    const wasDrag = drag.moved
    const fraction = drag.fraction
    setDrag(null)
    dragStart.current = null
    dragLiveRef.current = false
    flushQueuedTask()
    if (!focus) return
    if (wasDrag) {
      // A drag is a surface-native reschedule gesture and nothing
      // more: it commits the due date and stages NOTHING — no card,
      // no chat change (S1 of the Board interaction pass).
      void commitDueDate(w.task.id, toLocalDateTimeString(dateAtFraction(focus.span, fraction)))
      return
    }
    // A tap stages the waypoint tentatively in the conversation:
    // pure client state, no write; it enters the record only when
    // the visitor sends a turn while it is staged.
    setSelection({ kind: 'waypoint', taskId: w.task.id })
  }

  /* An interrupted gesture (the browser takes the pointer —
   * a scroll, a notification, a capture loss) ends the drag
   * WITHOUT committing and without staging: the gesture never
   * completed, so the record stays exactly as it was. Without
   * this, the drag state outlived the gesture and the next
   * touch inherited a phantom drag. */
  const onWaypointPointerCancel = (w: BoardWaypoint) => {
    if (!drag || drag.taskId !== w.task.id) return
    setDrag(null)
    dragStart.current = null
    dragLiveRef.current = false
    flushQueuedTask()
  }

  /* ------------------------- map gestures -------------------------- */

  /* The focus map's two-finger gestures. A pinch never starts
   * while a waypoint drag is live (canStart reads the drag
   * freeze flag), and while a gesture runs the waypoint seam
   * stands down (mapGestureActiveRef, read on pointer-down). */
  const focusGestures = useMapGestures({
    viewportRef: focusViewportRef,
    setViewport: setFocusViewport,
    canStart: () => !dragLiveRef.current,
    onActiveChange: (active) => {
      mapGestureActiveRef.current = active
    },
  })

  /* Every map opens whole: entering a project resets the
   * viewport, so a zoom left behind on one project never
   * greets the next project's map already cropped. */
  useEffect(() => {
    resetFocusViewport()
  }, [focusId, resetFocusViewport])

  /* The initiative map reads the same grouping the overview
   * draws — one derivation, two surfaces. */
  const initiativeGroups = useMemo(
    () => (entities ? groupOverviewByInitiative(overview, entities.initiatives) : []),
    [entities, overview],
  )
  const initiativeMapGroup = initiativeMapId
    ? (initiativeGroups.find((g) => g.initiative?.id === initiativeMapId) ?? null)
    : null

  /* --------------------------- chat wiring --------------------------- */

  const selectedTaskId =
    selection?.kind === 'waypoint'
      ? selection.taskId
      : selection?.kind === 'obstacle'
        ? (focus?.obstacles.find((o) => o.id === selection.obstacleId)?.taskId ?? null)
        : selection?.kind === 'terrain'
          ? selection.feature.taskId
          : selection?.kind === 'signal'
            ? // A signal selection grounds the conversation on the record
              // the signal points at (its linked task), through the same
              // entity seam — the circumstance's own wording rides the
              // map popup; the seam carries recorded entities only.
              (focus?.signalMarkers.find((m) => m.signal.id === selection.signalId)?.taskId ?? null)
            : null

  const conversationId = focus
    ? `campaign-board:project:${focus.project.id}`
    : initiativeMapGroup
      ? `campaign-board:initiative:${initiativeMapGroup.initiative!.id}`
      : 'campaign-board:overview'
  const chatContext: Record<string, unknown> = focus
    ? stagedSubjectContext('campaign_board', {
        entityType: selectedTaskId ? 'task' : 'project',
        entityId: selectedTaskId ?? focus.project.id,
      })
    : initiativeMapGroup
      ? mapStagedProjectId
        ? stagedSubjectContext('campaign_board', {
            entityType: 'project',
            entityId: mapStagedProjectId,
          })
        : stagedSubjectContext('campaign_board', {
            entityType: 'initiative',
            entityId: initiativeMapGroup.initiative!.id,
          })
      : provisionalAskId
      ? stagedSubjectContext('campaign_board', {
          entityType: 'project',
          entityId: provisionalAskId,
          extra: { intent: 'provisional_timeframe' },
        })
      : stagedSubjectContext('campaign_board')

  /* The staged selection's plain name, carried by the chat's
   * staging chip while the selection stands: the record's own
   * title where the selection is a record, and the board's own
   * names for the rest — the River, a Hold and its day, the Start
   * and Finish, the keeper of a load. */
  const stagedLabel = ((): string | null => {
    if (!focus && initiativeMapGroup && mapStagedProjectId) {
      const staged = initiativeMapGroup.projects.find((o) => o.project.id === mapStagedProjectId)
      return staged ? staged.project.title : null
    }
    if (!focus && provisionalAskId) {
      const asked = overview.find((o) => o.project.id === provisionalAskId)
      return asked ? `${asked.project.title} — no timeframe yet` : null
    }
    if (!selection || !focus) return null
    switch (selection.kind) {
      case 'waypoint':
        return focus.projectTasks.find((t) => t.id === selection.taskId)?.title ?? null
      case 'obstacle':
        return focus.obstacles.find((o) => o.id === selection.obstacleId)?.label ?? null
      case 'terrain':
        return selection.feature.sourceLabel
      case 'signal':
        return focus.signalMarkers.find((m) => m.signal.id === selection.signalId)?.signal.title ?? null
      case 'river':
        return 'The River'
      case 'hold': {
        const hold = focus.holds.find((h) => h.id === selection.holdId)
        return hold ? `Hold · ${shortDate(new Date(hold.atMs))}` : null
      }
      case 'capacity':
        return focus.capacity.find((c) => c.personId === selection.personId)?.name ?? null
      case 'start':
        return `Start · ${shortDate(new Date(focus.span.startMs))}`
      case 'finish':
        return `Finish · ${shortDate(new Date(focus.span.endMs))}`
    }
  })()

  /* ------------------------------ render ----------------------------- */

  if (loadError) {
    return (
      <div className="flex-1 p-6">
        <p className="text-sm text-red-300">{loadError}</p>
        <button
          type="button"
          onClick={() => void load()}
          className="mt-3 min-h-[44px] px-4 rounded-full bg-amber-600 text-amber-50 text-sm font-semibold"
        >
          Try again
        </button>
      </div>
    )
  }
  if (!entities) {
    return (
      <div className="flex-1 p-6">
        <p className="text-sm text-stone-400">Setting out the board…</p>
      </div>
    )
  }
  if (!assetsReady) {
    return (
      <div className="flex-1 p-6">
        <SeatGate
          logo={championLogo}
          color={SEAT_COLORS.champion}
          label="Preparing the board…"
          testId="board-preload-gate"
        />
      </div>
    )
  }

  return (
    <SplitShell
      storageKey="campaign-board"
      left={
        <div className="p-3 lg:p-5 space-y-3">
          {focus ? (
            <FocusBoard
              focus={focus}
              selection={selection}
              setSelection={setSelection}
              drag={drag}
              svgRef={svgRef}
              viewport={focusViewport}
              gestures={focusGestures}
              onResetViewport={resetFocusViewport}
              onBack={() => {
                setFocusId(null)
                setSelection(null)
              }}
              onWaypointPointerDown={onWaypointPointerDown}
              onWaypointPointerMove={onWaypointPointerMove}
              onWaypointPointerUp={onWaypointPointerUp}
              onWaypointPointerCancel={onWaypointPointerCancel}
              writeError={writeError}
            />
          ) : initiativeMapGroup ? (
            <InitiativeMap
              group={initiativeMapGroup}
              stagedProjectId={mapStagedProjectId}
              onStageProject={setMapStagedProjectId}
              onOpenProject={(id) => {
                setFocusId(id)
                setSelection(null)
                setInitiativeMapId(null)
                setMapStagedProjectId(null)
                setProvisionalAskId(null)
              }}
              onBack={() => {
                setInitiativeMapId(null)
                setMapStagedProjectId(null)
              }}
            />
          ) : (
            <OverviewBoard
              overview={overview}
              initiatives={entities.initiatives}
              onFocus={(id) => { setFocusId(id); setSelection(null); setProvisionalAskId(null) }}
              onOpenInitiativeMap={(id) => {
                setInitiativeMapId(id)
                setMapStagedProjectId(null)
                setProvisionalAskId(null)
              }}
              onProvisionalAsk={(id) => setProvisionalAskId(id)}
            />
          )}
        </div>
      }
      right={
        <div className="p-3">
          <div className="rounded-2xl border border-stone-700/60 bg-stone-900/70 p-2">
            <CouncilChat
              key={conversationId}
              environment="workspace"
              initialArchetypeId="champion"
              conversationId={conversationId}
              context={chatContext}
              stagedLabel={stagedLabel}
              onStagedClear={() => { setSelection(null); setProvisionalAskId(null); setMapStagedProjectId(null) }}
            />
          </div>
        </div>
      }
    />
  )
}

/* ================================================================== */
/* Overview — ONE shared map, projects nested under their initiatives  */
/* ================================================================== */

/**
 * The overview is a single map, not a list — and it follows the
 * standing display rule (founder, 2026-11-24: parents and loose
 * items only). Each initiative stands as a ground (its name
 * lettered on it, a camp marker at its head, its project count
 * beside the name) with its project lanes HIDDEN until the ground
 * is tapped open; the unanchored ground's camps — the loose
 * projects — always stand. Inside an open ground, dated projects
 * run dotted routes whose length is their recorded span on the one
 * shared scale (the key stands in the painting's own legend
 * square, top right). Undated projects stand
 * UNSPANNED at their camp — camp, obstacle ticks, and the finish flag
 * planted at the camp, no invented line; "no dates recorded" is said
 * in the camp popup, never as surface text. Taps un-nest, then
 * open maps (founder, 2026-11-29): a project's first tap expands
 * its lane to the full painted scene — terrain, crags, layers —
 * and a second tap on the expanded lane opens its focus board;
 * an initiative's first tap un-nests its ground, and a tap on
 * the open ground opens the initiative's own map (its close
 * control, re-homed to the ground's header, folds it shut).
 * Tapping a camp opens its popup.
 */

const OV_W = 480
const OV_CAMP_X = 46
/** A project lane is a small scene, not a symbol row (founder,
 *  2026-11-27): the project's stronghold stands at its start,
 *  its camp at the stronghold's foot, its declared terrain and
 *  obstacles painted along the route, and the finish banner at
 *  the route's end — the sprite kit painted from the campaign
 *  map, one piece per system definition. */
const OV_LANE_H = 132
/** One dependency/grove layer's row under a route. */
const OV_LAYER_H = 46

/** Painted terrain by kind: sprite, display height, aspect. */
const OV_TERRAIN_SPRITES: Record<string, { src: string; h: number; ar: number }> = {
  mountain: { src: spriteMountain, h: 46, ar: 449 / 310 },
  hill: { src: spriteHill, h: 34, ar: 471 / 232 },
  open: { src: spriteOpenGround, h: 20, ar: 431 / 231 },
  grove: { src: spriteGrove, h: 40, ar: 421 / 354 },
  copse: { src: spriteCopse, h: 34, ar: 446 / 280 },
}

/** One painted piece standing on the map: centred on cx, its
 *  base on `base`. Never interactive — the lane's own targets
 *  carry every tap. */
function OvSprite({
  src,
  cx,
  base,
  h,
  ar,
  name,
  testId = 'lane-sprite',
}: {
  src: string
  cx: number
  base: number
  h: number
  ar: number
  name: string
  /** The census name this piece answers to: lane pieces are
   *  'lane-sprite'; the initiative header's vignette pieces
   *  answer to their own, so a lane census never counts the
   *  header's imagery as a lane's. */
  testId?: string
}) {
  const w = h * ar
  return (
    <image
      data-testid={testId}
      data-sprite={name}
      href={src}
      x={cx - w / 2}
      y={base - h}
      width={w}
      height={h}
      style={{ pointerEvents: 'none' }}
    />
  )
}
const OV_GROUP_HEAD_H = 28
const OV_GROUP_PAD_TOP = 4
const OV_GROUP_PAD_BOT = 10
const OV_GROUP_GAP = 12
/** Nothing stands above the castle (founder, 2026-11-28):
 *  the painting's crown — banner, mountains, the castle on
 *  its rock — stays clear, and the first ground begins below
 *  the castle's hill. The castle's rock ends ~29% down the
 *  painting (≈174 units at the board's width); the grounds
 *  start a breath below it. */
const OV_CASTLE_CLEAR = 186
/** A spanned lane folded: title, stronghold and camp, the route
 *  with its tally, joints and finish, the span's caption — the
 *  sentence without its scenery. The first tap un-nests it to
 *  the full scene (OV_LANE_H plus its layers). */
const OV_LANE_COMPACT_H = 116
/** The banner's seats, measured from the painting itself
 *  (founder correction, 2026-11-29, later evening — no pasted
 *  rectangles): the painted ribbon spans board x ≈105–351,
 *  y ≈32–77; its lettering centred at x 228 with its baseline
 *  at y ≈66; the painted △ stood centred at (251, 36), laurel
 *  branches to either side. The painting's own words are
 *  ERASED from the artwork now — tone-matched out of
 *  campaign-map.jpg, ribbon shading and scroll stains kept —
 *  and the board letters the banner directly on the empty
 *  ribbon, in the crown overlay below: the champion's lion
 *  in the △'s seat, the name on the ribbon's own line. */
const OV_BANNER = { cx: 228, lionCx: 251, lionTop: 23, textY: 66 }
/** The painted legend scroll's footprint — the key square
 *  (founder, 2026-11-29, refined the same evening): the scroll
 *  stands at roughly x 358–466, y 23–124 of the board. The key
 *  lives INSIDE that square and no larger. Its painted words
 *  are erased from the artwork (same correction), so the key
 *  now stands on the scroll's own blank parchment with a
 *  transparent background — no box, no fill; its contents
 *  still scroll internally, fading to nothing at the cut
 *  edge to say so. */
const OV_KEY_BOX = { x: 354, y: 18, w: 116, h: 108 }
/** The crown overlay's band (founder correction, 2026-11-29,
 *  later evening — "Key should be static, the rest scroll"):
 *  the banner and the key no longer ride the scene. They stand
 *  in this shallow overlay at the top of the board's frame,
 *  pinned while the scene scrolls beneath them, at the same
 *  stations they held on the painting. The band is only as
 *  tall as the crown it carries: banner foot ≈92, the key
 *  square's foot at 126. */
const OV_CROWN_H = 150
/** The crown overlay's geometry, as fractions of the band
 *  (founder correction, 2026-11-30 — "the key is still
 *  buried"): the crown is HTML now, not SVG. #535 pinned the
 *  banner and key in a crown SVG whose key was a
 *  <foreignObject>; on the founder's phone the painting and
 *  the banner lettering stood true but the key's HTML rode
 *  ~50px too far right and off the frame — the one element
 *  whose placement depended on an engine laying out HTML
 *  inside a scaled SVG viewport. HTML positioned by these
 *  fractions of the frame itself has no such dependency:
 *  the key's right edge is (354+116)/480 of the frame's
 *  width, inside at any width, at rest and at any pan —
 *  panning moves frame and crown together. Lengths inside
 *  the crown are set in em, and the overlay's unit style
 *  (CROWN_UNIT_CSS) makes 1em exactly one board unit, so
 *  every measured size from the SVG era carries over
 *  number-for-number. */
const crownPct = (n: number, d: number): string => `${Math.round((n / d) * 100 * 10000) / 10000}%`
/** The crown's unit: 1em = 1 board unit = 1/480 of the
 *  overlay's width (a container unit; the px fallback is
 *  the unit at a 366px frame). */
const CROWN_UNIT_CSS =
  '.cb-crown-units{position:absolute;inset:0;font-size:0.7625px;font-size:0.208333cqw}'
/** Fixed cluster width for an unspanned project's ticks + flag: a
 *  camp grouping, never a scaled length. */
/** Where an unspanned lane's obstacle markers cluster: past
 *  the stronghold and its camp, which stand at the lane's
 *  start. */
const OV_UNSPANNED_CLUSTER = 104
/** The tally (founder, 2026-11-27 — his worked example is
 *  the definition: "***•••.. = three months, three weeks and
 *  two days"). A route's span is spelled in whole units, one
 *  glyph per unit, months first, then weeks, then days, each
 *  glyph standing in its unit's slot along the road at one
 *  shared scale — so the route reads as its duration, in
 *  words, and stays proportional. This supersedes the
 *  evening's earlier period counts (3/5/7): one glyph is one
 *  whole unit. A month counts 30 days, the board's nominal
 *  month. The key is the glyphs' legend. */
const OV_TALLY_UNITS = [
  // dy seats each glyph's ink on the road: a star's ink rides
  // high in its em box, a period's sits on the baseline, so
  // centred em boxes would scatter them off the line.
  { id: 'month', days: 30, glyph: '*', size: 15, dy: 3.5, label: '1 month' },
  { id: 'week', days: 7, glyph: '•', size: 13, dy: 1, label: '1 week' },
  { id: 'day', days: 1, glyph: '.', size: 22, dy: -5, label: '1 day' },
] as const
type OvTallyUnit = (typeof OV_TALLY_UNITS)[number]
/** Decompose a span in days into its tally: each unit glyph
 *  with the day its slot starts at. */
function tallyFor(days: number): { unit: OvTallyUnit; startDay: number }[] {
  const out: { unit: OvTallyUnit; startDay: number }[] = []
  let rest = Math.max(1, Math.round(days))
  let cursor = 0
  for (const unit of OV_TALLY_UNITS) {
    const n = Math.floor(rest / unit.days)
    for (let i = 0; i < n; i++) {
      out.push({ unit, startDay: cursor })
      cursor += unit.days
    }
    rest -= n * unit.days
  }
  return out
}
/** A day's width at the loosest scale; the board's scale
 *  adapts down so the longest route fits the map (see
 *  pxPerDay below). */
const OV_DAY_PITCH = 8.1
/** The founder's painted campaign map (supplied 2026-11-27) —
 *  screen one's ground. Native 1122×1402; drawn at the panel's
 *  width and faded into the parchment before the key strip. */
const OV_ART_W = 1122
const OV_ART_H = 1402

/** The board's key (founder, 2026-11-29): the ACTUAL system
 * definitions, with their marks, standing in the painting's
 * own legend square at the top right — the square the painted
 * scroll occupied, no larger (the founder's refinement, same
 * evening: contained, or it does not ship). The painted
 * legend's generic words are erased from the artwork itself
 * now (founder correction, later that evening), so the key
 * stands on the scroll's blank parchment with NO box of its
 * own — transparent background, no border; a soft parchment
 * halo behind the lettering keeps it legible over the
 * painting's grain. It renders in the crown overlay, pinned
 * to the board's frame while the scene scrolls beneath. The
 * strip at the board's foot that the tally's legend used to
 * occupy is gone — the key moved, it was not duplicated.
 * Every definition here is true of the drawing: the tally
 * units are OV_TALLY_UNITS, the line standings are
 * spanStandingStyle's grammar, the terrain thresholds are
 * declareTerrain's rules, and the marks are the ones the
 * lanes draw. The full set does not fit the square at legible
 * size, so the square scrolls internally: its contents fade
 * to transparent at the cut edge, and a parchment-toned
 * scrollbar says so. */
function BoardKey() {
  /* Every length below is in em = board units (the crown
   * overlay's unit style makes 1em one unit), so the key
   * keeps the exact sizes it was designed with at any frame
   * width. Where an element sets its own font-size, its
   * other em lengths are relative to THAT size and are
   * divided through (the head's letter-spacing, the title's). */
  const row: React.CSSProperties = { display: 'flex', alignItems: 'center', gap: '5em', marginTop: '3.5em' }
  const mark: React.CSSProperties = {
    flex: '0 0 21em',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  }
  const def: React.CSSProperties = { fontSize: '8.6em', lineHeight: 1.25 }
  const head: React.CSSProperties = {
    fontSize: '7em',
    fontWeight: 700,
    letterSpacing: '0.171em',
    color: '#6d5c22',
    marginTop: '1em',
  }
  const lineSample = (borderTop: string): React.CSSProperties => ({
    display: 'block',
    width: '20em',
    borderTop,
  })
  const keySprite = (src: string, name: string, h: number) => (
    <img data-testid="key-sprite" data-sprite={name} src={src} alt="" style={{ height: `${h}em` }} />
  )
  return (
    <div
      data-testid="board-key"
      style={{
        position: 'absolute',
        left: crownPct(OV_KEY_BOX.x, OV_W),
        top: crownPct(OV_KEY_BOX.y, OV_CROWN_H),
        width: crownPct(OV_KEY_BOX.w, OV_W),
        height: crownPct(OV_KEY_BOX.h, OV_CROWN_H),
        boxSizing: 'border-box',
        fontFamily: "Georgia, 'Times New Roman', serif",
        color: INK,
        pointerEvents: 'auto',
        /* No rectangle (founder correction, 2026-11-29):
           the lettering stands on the painting itself; the
           halo is light, not a fill — it only lifts the ink
           off the parchment's grain. */
        textShadow: '0 0 3em rgba(241,232,208,0.9), 0 0 8em rgba(241,232,208,0.55)',
      }}
    >
        <div
          data-testid="board-key-scroll"
          style={{
            height: '100%',
            overflowY: 'auto',
            padding: '5em 6em 13em',
            boxSizing: 'border-box',
            scrollbarWidth: 'thin',
            scrollbarColor: '#b39b57 transparent',
            /* the scroll's hint, without a coloured card edge:
               the contents themselves fade to transparent */
            maskImage: 'linear-gradient(to bottom, black calc(100% - 9em), transparent 100%)',
            WebkitMaskImage: 'linear-gradient(to bottom, black calc(100% - 9em), transparent 100%)',
          }}
        >
          <div style={{ fontSize: '8.5em', fontWeight: 700, letterSpacing: '0.188em', textAlign: 'center' }}>THE KEY</div>
          <div style={head}>THE TALLY</div>
          {OV_TALLY_UNITS.map((u) => (
            <div key={u.id} style={row}>
              <span style={mark}>
                <span data-testid="key-glyph" style={{ fontSize: '12em', fontWeight: 700 }}>
                  {u.glyph}
                </span>
              </span>
              <span style={def}>= {u.label}</span>
            </div>
          ))}
          <div style={head}>LINE STANDING</div>
          <div style={row}>
            <span style={mark}>
              <span style={lineSample('2em solid #54683f')} />
            </span>
            <span style={def}>rests on recorded spans</span>
          </div>
          <div style={row}>
            <span style={mark}>
              <span
                style={{
                  display: 'block',
                  width: '20em',
                  height: '5em',
                  borderTop: '2em solid #54683f',
                  borderLeft: '2em solid #54683f',
                  borderRight: '2em solid #54683f',
                  boxSizing: 'border-box',
                }}
              />
            </span>
            <span style={def}>recovered from evidence</span>
          </div>
          <div style={row}>
            <span style={mark}>
              <span style={lineSample('2em dashed #54683f')} />
            </span>
            <span style={def}>a derived forecast</span>
          </div>
          <div style={row}>
            <span style={mark}>
              <span
                style={{
                  display: 'block',
                  width: '20em',
                  height: '2em',
                  background:
                    'linear-gradient(90deg, #54683f 0 7em, transparent 7em 10em, #54683f 10em 12em, transparent 12em 15em, #54683f 15em 20em)',
                }}
              />
            </span>
            <span style={def}>a visitor target</span>
          </div>
          <div style={row}>
            <span style={{ ...mark, opacity: 0.55 }}>
              <span style={lineSample('2.5em dotted #54683f')} />
            </span>
            <span style={def}>a provisional hypothesis alone</span>
          </div>
          <div style={head}>THE MARKS</div>
          <div style={row}>
            <span style={mark}><span style={{ fontSize: '11em', color: '#b3261e' }}>♦</span></span>
            <span style={def}>a dependency joint — a crossing waited on, a gate waited behind</span>
          </div>
          <div style={row}>
            <span style={mark}><span style={{ fontSize: '9.5em', color: '#8c2e1e' }}>◆ ×N</span></span>
            <span style={def}>N obstacles on the project</span>
          </div>
          <div style={row}>
            <span style={mark}><span style={{ fontSize: '11em' }}>🔺</span></span>
            <span style={def}>the Mountain — one step of 2.5+ effort-days</span>
          </div>
          <div style={row}>
            <span style={mark}>{keySprite(spriteHill, 'hill', 11)}</span>
            <span style={def}>the Hill — one step of 1–2.5 effort-days</span>
          </div>
          <div style={row}>
            <span style={mark}>{keySprite(spriteOpenGround, 'open', 9)}</span>
            <span style={def}>Open Ground — one step under 1 effort-day</span>
          </div>
          <div style={row}>
            <span style={mark}><span style={{ fontSize: '11em' }}>🌳</span></span>
            <span style={def}>the Grove — a step with 3+ subtasks</span>
          </div>
          <div style={row}>
            <span style={mark}>{keySprite(spriteCopse, 'copse', 11)}</span>
            <span style={def}>the Copse — a step with exactly 2 subtasks</span>
          </div>
          <div style={row}>
            <span style={mark}>{keySprite(spriteStronghold, 'stronghold', 13)}</span>
            <span style={def}>a project’s seat — its lane starts here</span>
          </div>
          <div style={row}>
            <span style={mark}>{keySprite(spriteCamp, 'camp', 11)}</span>
            <span style={def}>the camp — a project’s start</span>
          </div>
          <div style={row}>
            <span style={mark}>{keySprite(spriteFinishBanner, 'finish-banner', 12)}</span>
            <span style={def}>a recorded finish</span>
          </div>
          <div style={row}>
            <span style={mark}>
              <span style={{ position: 'relative', display: 'block', width: '12em', height: '10em' }}>
                <span style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: '2em', background: INK }} />
                <span
                  style={{
                    position: 'absolute',
                    left: '2em',
                    top: 0,
                    width: '9em',
                    height: '6em',
                    border: '1.2em solid #a63d2a',
                    borderLeft: 'none',
                    boxSizing: 'border-box',
                  }}
                />
              </span>
            </span>
            <span style={def}>the finish is not yet dated</span>
          </div>
          <div style={row}>
            <span style={mark}>{keySprite(spriteCrag, 'obstacle-crag', 11)}</span>
            <span style={def}>an obstacle on the route</span>
          </div>
          <div style={row}>
            <span style={mark}><span style={{ fontSize: '12em', fontWeight: 800, color: '#b3261e' }}>!</span></span>
            <span style={def}>no timeframe recorded</span>
          </div>
        </div>
    </div>
  )
}

/** The painting's skyline, in board units (founder,
 *  2026-11-30 — the sky above the board): a smooth ridge
 *  line read off campaign-map.jpg itself — the far range
 *  tops out around y 88–116 across the left and centre, the
 *  nearer golden hills at the right reach ~130 — smoothed
 *  and drawn as one curve. The celestial layer is clipped
 *  to the sky above this line, so sun, moon and stars are
 *  cut by the ridge where the painting's land begins and
 *  never spill across the mountains. */
const BOARD_SKY_CLIP_D = 'M0 0 H480 V132 C430 138 372 118 300 108 C220 98 120 88 0 96 Z'
/** Body sizes in the board's band, board units: the ensō
 *  sun's disc and the moon's face, proportioned to the
 *  painting's shallow sky (the Tree's sky is a deep frame;
 *  this band is a strip of the same sky). */
const BOARD_SUN_R = 24
const BOARD_MOON_R = 17

/* The moon's lit-boundary path is drawn through the shared
 * serializer in astro (moonPathD — sampled points from astro's
 * moonLitPoints), so the terminator here is the terminator the
 * Living Sky scene and the Garden draw. */

/** The board's sky (founder, 2026-11-30): the Living Sky's
 *  sun, moon and stars standing in the painting's sky band.
 *  Positions arrive already projected by boardSky (the
 *  shared astronomy, re-projected); this is only the
 *  drawing — the ensō sun with its glow, the moon's face
 *  behind her live terminator with the ensō ring, stars as
 *  points — clipped to the painted skyline and painted
 *  over the artwork, under everything the board draws.
 *  Part of the background: it scrolls with the painting,
 *  never with the crown. */
function BoardSky({ sky }: { sky: BoardSkyState }) {
  const moon = sky.bodies.find((b) => b.kind === 'moon')
  return (
    <g data-testid="board-sky" style={{ pointerEvents: 'none' }} clipPath="url(#board-sky-clip)">
      <defs>
        <clipPath id="board-sky-clip">
          <path d={BOARD_SKY_CLIP_D} />
        </clipPath>
        <radialGradient id="board-sky-sun-glow">
          <stop offset="0%" stopColor="#f4a58c" stopOpacity=".5" />
          <stop offset="55%" stopColor="#ee9a7d" stopOpacity=".16" />
          <stop offset="100%" stopColor="#ee9a7d" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="board-sky-moon-glow">
          <stop offset="0%" stopColor="#dcbfff" stopOpacity=".3" />
          <stop offset="100%" stopColor="#dcbfff" stopOpacity="0" />
        </radialGradient>
        {/* Moon phase clip: the sampled lit-boundary path
            clips the static face asset, so the terminator
            crops the face itself. Vector path only — no
            image inside this clip. */}
        <clipPath id="board-sky-moon-clip">
          <path d={moon ? moonPathD(moon.illum ?? 0, BOARD_MOON_R) : ''} />
        </clipPath>
      </defs>
      {sky.stars.map((s, i) => (
        <circle
          key={i}
          data-testid="board-sky-star"
          cx={s.x}
          cy={s.y}
          r={s.r}
          fill={s.fill}
        />
      ))}
      {sky.bodies.map((b) =>
        b.kind === 'sun' ? (
          <g key="sun" data-testid="board-sky-sun" transform={`translate(${b.x} ${b.y})`}>
            <circle r={BOARD_SUN_R * 2.33} fill="url(#board-sky-sun-glow)" />
            <image
              href={ensoSunUrl}
              x={-BOARD_SUN_R}
              y={-BOARD_SUN_R}
              width={BOARD_SUN_R * 2}
              height={BOARD_SUN_R * 2}
              transform={`rotate(${ensoAngleDeg(b.minutes).toFixed(2)})`}
            />
          </g>
        ) : (
          <g key="moon" data-testid="board-sky-moon" transform={`translate(${b.x} ${b.y})`}>
            <circle r={BOARD_MOON_R * 2.1} fill="url(#board-sky-moon-glow)" />
            <g transform={`rotate(${((b.angDeg ?? 0)).toFixed(1)})`}>
              <path
                d={moonPathD(1, BOARD_MOON_R)}
                fill="#2e1b47"
                opacity={moonDarkOpacity(b.illum ?? 0).toFixed(3)}
              />
              <image
                href={moonFaceUrl}
                x={-BOARD_MOON_R}
                y={-BOARD_MOON_R}
                width={BOARD_MOON_R * 2}
                height={BOARD_MOON_R * 2}
                opacity={0.05}
              />
              <g clipPath="url(#board-sky-moon-clip)">
                <image
                  href={moonFaceUrl}
                  x={-BOARD_MOON_R}
                  y={-BOARD_MOON_R}
                  width={BOARD_MOON_R * 2}
                  height={BOARD_MOON_R * 2}
                />
              </g>
            </g>
            <image
              href={ensoMoonUrl}
              x={-BOARD_MOON_R * 1.53}
              y={-BOARD_MOON_R * 1.53}
              width={BOARD_MOON_R * 3.06}
              height={BOARD_MOON_R * 3.06}
              transform={`rotate(${moonRingAngleDeg(b.minutes).toFixed(2)})`}
            />
          </g>
        ),
      )}
    </g>
  )
}

function OverviewBoard({
  overview,
  initiatives,
  onFocus,
  onOpenInitiativeMap,
  onProvisionalAsk,
}: {
  overview: OverviewProject[]
  initiatives: { id: string; title: string }[]
  onFocus: (projectId: string) => void
  onOpenInitiativeMap: (initiativeId: string) => void
  onProvisionalAsk: (projectId: string) => void
}) {
  const [popupId, setPopupId] = useState<string | null>(null)
  const [openInitiativeId, setOpenInitiativeId] = useState<string | null>(null)
  /* The one un-nested lane (founder, 2026-11-29): a spanned
   * lane stands folded until tapped; the tap expands it to
   * the full scene, and the next tap opens its map. */
  const [expandedProjectId, setExpandedProjectId] = useState<string | null>(null)
  const groups = groupOverviewByInitiative(overview, initiatives)
  // The board's scale: one shared width per day, adapted so
  // the longest route fits the map, capped at the day pitch.
  // Every route's tally is laid at this scale, so lengths
  // stay comparable across the whole board. Initiative
  // envelopes count too — an initiative's timeline is drawn
  // at the same scale and must also fit.
  const maxSpanDays = Math.max(
    1,
    ...overview.filter((o) => o.spanned).map((o) => o.span.days),
    ...groups.map((g) => g.span?.days ?? 0),
  )
  const pxPerDay = Math.min(OV_DAY_PITCH, (OV_W - OV_CAMP_X - 108) / maxSpanDays)

  // Lay out the grounds top to bottom. An initiative's ground is
  // closed by default — header only, no lanes — until tapped
  // open; the unanchored ground (loose projects) always stands
  // open. Lanes keep their board-order colours whether shown or
  // not, so opening a ground never recolours another lane.
  let cursor = OV_CASTLE_CLEAR
  let colorSeq = 0
  const laidOut = groups.map((group, gi) => {
    const headH = group.initiative ? OV_GROUP_HEAD_H + (group.span ? 24 : 0) : 6
    const isOpen = !group.initiative || openInitiativeId === group.initiative.id
    const shown = isOpen ? group.projects : []
    const y = cursor
    // A lane's height is its scene plus one row per layer —
    // the route's dependency and grove sentences stack under
    // it like a Gantt (founder, 2026-11-27).
    let ly = y + headH + OV_GROUP_PAD_TOP
    const lanes = shown.map((o) => {
      // A folded spanned lane is shorter than its scene: the
      // scenery and the layers are what the first tap adds.
      const expanded = o.spanned && expandedProjectId === o.project.id
      const h = o.spanned && !expanded
        ? OV_LANE_COMPACT_H
        : OV_LANE_H + (o.spanned ? o.layers.length : 0) * OV_LAYER_H
      const lane = { o, laneTop: ly, h, expanded, color: PROJECT_COLORS[colorSeq++ % PROJECT_COLORS.length] }
      ly += h
      return lane
    })
    const height = headH + OV_GROUP_PAD_TOP + lanes.reduce((s, l) => s + l.h, 0) + OV_GROUP_PAD_BOT
    cursor += height + OV_GROUP_GAP
    if (!isOpen) colorSeq += group.projects.length
    return { group, gi, y, height, lanes, isOpen }
  })
  // The stage never shrinks below the whole painting
  // (founder, 2026-11-27): the map is the place the board
  // lives on, not a strip behind the topmost grounds — with
  // every ground closed the full painting still stands, and
  // opened grounds span out across it, growing into the
  // parchment below only when their scenes need more room
  // than the painting gives. The stage IS the painting now
  // (founder, 2026-11-29): the key moved up into the
  // painting's own legend square, so the strip the board
  // used to reserve below the painting for it is gone.
  const OV_ART_FULL_H = (OV_W * OV_ART_H) / OV_ART_W
  const height = Math.max(cursor - OV_GROUP_GAP, OV_ART_FULL_H)
  // The painted map fills the panel's width at the top; on a
  // tall board it ends (and fades) well above the board's
  // foot, on a short board it is cropped at the foot.
  const artH = OV_ART_FULL_H
  const popupEntry = popupId
    ? laidOut.flatMap((l) => l.lanes).find((l) => l.o.project.id === popupId)
    : undefined

  /* The sky above the board (founder, 2026-11-30): the
   * Living Sky's astronomy, re-asked once a minute — the
   * bodies crawl at the sky's own pace, so a minute is
   * finer than the eye can catch here. Reduced motion
   * asks once and holds the still frame. */
  const [skyNow, setSkyNow] = useState(() => new Date())
  useEffect(() => {
    if (
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    ) {
      return
    }
    const t = window.setInterval(() => setSkyNow(new Date()), 60_000)
    return () => window.clearInterval(t)
  }, [])
  const sky = useMemo(() => boardSkyAt(skyNow), [skyNow])

  const diamond = (cx: number, cy: number, s: number) =>
    `M ${cx} ${cy - s} L ${cx + s} ${cy} L ${cx} ${cy + s} L ${cx - s} ${cy} Z`

  return (
    <section aria-label="Campaign Board — all projects">
      <h1 className="text-lg font-semibold text-stone-100 px-1 pb-2">Valen’s Campaign Board</h1>
      <div className="relative" data-testid="board-frame">
        {/* The crown stands still (founder correction,
            2026-11-29, later evening — "Key should be static,
            the rest scroll"): banner and key live in this
            overlay, pinned to the top of the board's frame by
            the sticky band while the scene scrolls beneath
            them. The band is zero-height and the overlay
            paints over the scene's crown; at rest the lion
            sits in the painted △'s seat, the name on the
            ribbon's line, and the key in the legend scroll's
            square — the painting beneath both now blank, its
            words tone-matched out of the artwork, so nothing
            here needs a rectangle to stand on. The frame
            itself must stay overflow-visible, or the sticky
            band would pin to the frame instead of the view.
            The overlay is HTML (founder correction,
            2026-11-30): it was an SVG whose key was a
            <foreignObject>, and on the founder's phone the
            key's HTML rode off the frame's right edge while
            everything else stood true. Positions here are
            fractions of the frame (crownPct), sizes are em
            at the overlay's unit (CROWN_UNIT_CSS) — no
            scaled-viewport layout stands between the key
            and the frame's edge any more. */}
        <div data-testid="board-crown" style={{ position: 'sticky', top: 0, zIndex: 20, height: 0 }}>
          <div
            data-testid="board-crown-overlay"
            style={{
              position: 'relative',
              width: '100%',
              aspectRatio: `${OV_W} / ${OV_CROWN_H}`,
              containerType: 'inline-size',
              pointerEvents: 'none',
            }}
          >
            <style>{CROWN_UNIT_CSS}</style>
            <div className="cb-crown-units">
              {/* The banner, lettered on the painting's own
                  ribbon (founder, 2026-11-29; corrected the
                  same evening): the painting's ribbon read
                  "Zenaf — Campaign Board" under a △; the words
                  and the mark are erased from the artwork, and
                  the board letters its own in their seats — the
                  champion's lion where the △ stood, the name in
                  italic serif on the ribbon's line. A whisper of
                  parchment halo behind the lettering lifts it
                  off the ribbon's grain; there is no patch. (The
                  banner repeats the page's h1, so it is hidden
                  from assistive tech; the key beside it is not.)
                  The lion rides as the board's own medallion
                  asset (assets/champion-logo-medallion.png):
                  the canonical seat logo is an opaque RGB
                  square — its corners are baked near-black, so
                  a bare <img> stood on the ribbon as a black
                  box (founder's phone, 2026-11-30). The
                  medallion carries the same artwork with the
                  corners cut to true alpha along the disc's own
                  fitted edge (centre 125.5, r 121.5–124.5 of
                  252), so the mark sits ON the banner as the
                  round medallion it is. */}
              <div data-testid="board-banner" aria-hidden="true" style={{ position: 'absolute', inset: 0 }}>
                <img
                  src={championMedallion}
                  alt=""
                  style={{
                    position: 'absolute',
                    left: crownPct(OV_BANNER.lionCx, OV_W),
                    top: crownPct(OV_BANNER.lionTop, OV_CROWN_H),
                    width: crownPct(26, OV_W),
                    transform: 'translateX(-50%)',
                    pointerEvents: 'none',
                  }}
                />
                <span
                  style={{
                    position: 'absolute',
                    left: crownPct(OV_BANNER.cx, OV_W),
                    top: crownPct(OV_BANNER.textY, OV_CROWN_H),
                    transform: 'translate(-50%, -82%)',
                    fontSize: '17em',
                    fontStyle: 'italic',
                    fontFamily: "Georgia, 'Times New Roman', serif",
                    color: INK,
                    whiteSpace: 'nowrap',
                    pointerEvents: 'none',
                    /* em here is relative to the title's own
                       17-unit size: 0.14em ≈ the 2.4-unit
                       parchment stroke the SVG lettering wore. */
                    textShadow:
                      '0 0 0.14em rgba(241,232,208,0.6), 0 0 0.35em rgba(241,232,208,0.45)',
                  }}
                >
                  Valen’s Campaign Board
                </span>
              </div>
              {/* The key, in the painting's own legend square. */}
              <BoardKey />
            </div>
          </div>
        </div>
        <div className="rounded-2xl overflow-hidden border border-[#9a7b24]/50 shadow-lg">
        <svg
          viewBox={`0 0 ${OV_W} ${height}`}
          className="w-full block"
          role="img"
          aria-label="All projects on one map, nested under their initiatives"
        >
          <rect width={OV_W} height={height} fill={PARCHMENT} />
          {/* Screen one is the founder's painted campaign map
              (2026-11-27): the grounds stand on the painting.
              It fills the panel's width at the top and fades
              into the parchment at its lower edge. The painting
              is washed to half strength over the parchment —
              at full strength its own detail fought the board's
              lettering (founder's verdict on the first pass,
              2026-11-27 evening); washed, it reads as the land
              under the camps. (The painting's own lettering —
              the banner's words, the legend scroll's entries —
              is erased from the artwork itself since the
              founder's correction of 2026-11-29, later evening:
              tone-matched out, shading kept.)
              The crown stands at full strength (founder,
              2026-11-29): a second drawing of the painting,
              unwashed, masked to the top band — banner,
              mountains, the castle on its rock, the key
              square — feathering out across the painting's
              own horizon, where the castle's hill meets the
              working country at OV_CASTLE_CLEAR. Below that
              line the wash holds exactly as before, so the
              grounds' lettering keeps its legibility. */}
          <image
            data-testid="overview-art-base"
            href={campaignMapArt}
            x={0}
            y={0}
            width={OV_W}
            height={artH}
            opacity={0.5}
            preserveAspectRatio="xMidYMin slice"
            style={{ pointerEvents: 'none' }}
          />
          <image
            data-testid="overview-art-crown"
            href={campaignMapArt}
            x={0}
            y={0}
            width={OV_W}
            height={artH}
            opacity={1}
            preserveAspectRatio="xMidYMin slice"
            mask="url(#ov-art-crown-mask)"
            style={{ pointerEvents: 'none' }}
          />
          <rect
            x={0}
            y={Math.max(artH - 90, 0)}
            width={OV_W}
            height={Math.min(90, artH)}
            fill="url(#ov-art-fade)"
            style={{ pointerEvents: 'none' }}
          />
          <defs>
            <linearGradient id="ov-art-fade" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor={PARCHMENT} stopOpacity="0" />
              <stop offset="1" stopColor={PARCHMENT} stopOpacity="1" />
            </linearGradient>
            <linearGradient id="ov-art-crown-fade" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#fff" />
              <stop offset={(OV_CASTLE_CLEAR - 30) / OV_ART_FULL_H} stopColor="#fff" />
              <stop offset={OV_CASTLE_CLEAR / OV_ART_FULL_H} stopColor="#000" />
              <stop offset="1" stopColor="#000" />
            </linearGradient>
            <mask id="ov-art-crown-mask" maskUnits="userSpaceOnUse" x={0} y={0} width={OV_W} height={OV_ART_FULL_H}>
              <rect x={0} y={0} width={OV_W} height={OV_ART_FULL_H} fill="url(#ov-art-crown-fade)" />
            </mask>
          </defs>
          {/* The banner and the key are NOT drawn here any
              more: they stand in the crown overlay above the
              frame (founder correction, 2026-11-29, later
              evening), pinned while this scene scrolls. The
              painting's ribbon and legend scroll stand blank
              beneath them — their painted words erased from
              the artwork itself. */}
          {/* The sky above the board (founder, 2026-11-30):
              the Living Sky's sun, moon and stars in the
              painting's sky band — background, scrolling
              with the painting, under every ground. */}
          <BoardSky sky={sky} />
          {overview.length === 0 && (
            <text x={OV_W / 2} y={height / 2} textAnchor="middle" fontSize="14" fill={INK}>
              No projects yet — the board is empty.
            </text>
          )}
          {laidOut.map(({ group, gi, y, height: groupH, lanes, isOpen }) => (
            <g key={group.initiative?.id ?? 'unanchored'}>
              {/* the initiative's ground — a territory on the
                  map, not a card on top of it (founder,
                  2026-11-27): a whisper of tint to gather its
                  lanes, no border, the painting showing
                  through */}
              <rect
                x={10}
                y={y}
                width={OV_W - 20}
                height={groupH}
                rx={8}
                fill={group.initiative ? (gi % 2 === 0 ? '#e0d0a4' : '#d5dbb0') : '#eae0c6'}
                fillOpacity={0.28}
              />
              {group.initiative && (
                <g style={{ pointerEvents: 'none' }}>
                  {/* The initiative's vignette (founder,
                      2026-11-29): an initiative carries the
                      same imagery as its nested objects — the
                      stronghold its lanes open with, and its
                      camp at the stronghold's foot, at header
                      scale. The bare △ that stood here before
                      is retired. */}
                  <g data-testid="initiative-vignette">
                    <OvSprite testId="initiative-vignette-sprite" src={spriteStronghold} name="stronghold" cx={31} base={y + 26} h={24} ar={446 / 326} />
                    <OvSprite testId="initiative-vignette-sprite" src={spriteCamp} name="camp" cx={57} base={y + 27} h={12} ar={409 / 359} />
                  </g>
                  <text
                    x={70}
                    y={y + 20}
                    fontSize="11.5"
                    fontWeight="700"
                    letterSpacing="1.6"
                    fill="#6d5c22"
                  >
                    {group.initiative.title.toUpperCase()}
                  </text>
                  {/* the ground's count — an aggregate fact about
                      the parent, lettered beside its name; it
                      steps left while the ground stands open,
                      where the close control takes the corner */}
                  <text
                    x={isOpen ? OV_W - 54 : OV_W - 24}
                    y={y + 20}
                    textAnchor="end"
                    fontSize="10.5"
                    fill="#6d5c22"
                  >
                    {group.projects.length} {group.projects.length === 1 ? 'project' : 'projects'}
                  </text>
                  {/* The initiative's own timeline (founder,
                      2026-11-28 — "why don't initiatives have
                      timelines?"): the envelope of its projects'
                      spans, spelled as a sentence at the board's
                      scale under its name. An initiative whose
                      projects carry no dates has none — the
                      header stays one line, nothing invented. */}
                  {group.span &&
                    (() => {
                      // The envelope's standing, drawn (S2): solid
                      // while the line rests on recorded or derived
                      // spans; dotted and faded for the stretch that
                      // rests on provisional hypotheses alone — and
                      // that stretch ends in an unplanted outline
                      // flag, not the painted banner. An envelope
                      // with no firm part is dotted throughout.
                      const totalLen = group.span.days * pxPerDay
                      const firmFrac =
                        group.firmEndMs != null && group.span.endMs > group.span.startMs
                          ? Math.min(
                              1,
                              Math.max(
                                0,
                                (group.firmEndMs - group.span.startMs) /
                                  (group.span.endMs - group.span.startMs),
                              ),
                            )
                          : 0
                      const firmLen = totalLen * firmFrac
                      const firmEnd = firmLen >= totalLen - 0.01
                      return (
                        <g data-testid="initiative-line">
                          {firmLen > 0 && (
                            <line
                              data-testid="initiative-line-firm"
                              x1={OV_CAMP_X}
                              y1={y + 40}
                              x2={OV_CAMP_X + firmLen}
                              y2={y + 40}
                              stroke="#6d5c22"
                              strokeWidth="1.5"
                              strokeLinecap="round"
                            />
                          )}
                          {!firmEnd && (
                            <line
                              data-testid="initiative-line-provisional"
                              x1={OV_CAMP_X + firmLen}
                              y1={y + 40}
                              x2={OV_CAMP_X + totalLen}
                              y2={y + 40}
                              stroke="#6d5c22"
                              strokeWidth="2"
                              strokeLinecap="round"
                              strokeDasharray="0.5 4"
                              opacity="0.55"
                            />
                          )}
                          {tallyFor(group.span.days).map((t, ti) => (
                            <text
                              key={ti}
                              x={OV_CAMP_X + (t.startDay + t.unit.days / 2) * pxPerDay}
                              y={y + 40 + t.unit.dy}
                              textAnchor="middle"
                              dominantBaseline="central"
                              fontSize={t.unit.size - 3}
                              fontWeight="700"
                              fill="#6d5c22"
                              opacity={
                                (t.startDay + t.unit.days / 2) / group.span!.days <= firmFrac
                                  ? 1
                                  : 0.55
                              }
                            >
                              {t.unit.glyph}
                            </text>
                          ))}
                          {firmEnd ? (
                            <OvSprite
                              src={spriteFinishBanner}
                              name="finish-banner"
                              cx={OV_CAMP_X + totalLen}
                              base={y + 43}
                              h={18}
                              ar={422 / 384}
                            />
                          ) : (
                            <g style={{ pointerEvents: 'none' }}>
                              <line
                                x1={OV_CAMP_X + totalLen}
                                y1={y + 40}
                                x2={OV_CAMP_X + totalLen}
                                y2={y + 29}
                                stroke={INK}
                                strokeWidth="1.4"
                              />
                              <path
                                d={`M ${OV_CAMP_X + totalLen} ${y + 29} L ${OV_CAMP_X + totalLen + 9} ${y + 32} L ${OV_CAMP_X + totalLen} ${y + 35} Z`}
                                fill="none"
                                stroke={EMBER}
                                strokeWidth="1.1"
                              />
                            </g>
                          )}
                          {/* The initiative's terrain, massed
                              (founder, 2026-11-29): the dominant
                              declared terrain among its projects
                              stands at the head of its line, with
                              its grove or copse beside it — an
                              aggregate vignette in the same sprite
                              kit the lanes and the focus board
                              draw with, not a position on the
                              line: each feature's true place is
                              its own project's route. Nothing
                              stands here when no project under
                              the initiative declares terrain. */}
                          {(() => {
                            const t = deriveInitiativeTerrain(group.projects)
                            const kinds = [t.massed, t.cluster].filter(
                              (k): k is TerrainKind => k != null,
                            )
                            if (kinds.length === 0) return null
                            const heights: Record<string, number> = {
                              mountain: 17,
                              hill: 14,
                              open: 10,
                              grove: 16,
                              copse: 14,
                            }
                            let cx = OV_CAMP_X + 2
                            return (
                              <g data-testid="initiative-terrain">
                                {kinds.map((kind) => {
                                  const s = OV_TERRAIN_SPRITES[kind]
                                  const h = heights[kind]
                                  const w = h * s.ar
                                  const piece = (
                                    <OvSprite
                                      key={kind}
                                      testId="initiative-terrain-sprite"
                                      src={s.src}
                                      name={kind}
                                      cx={cx + w / 2}
                                      base={y + 39}
                                      h={h}
                                      ar={s.ar}
                                    />
                                  )
                                  cx += w + 7
                                  return piece
                                })}
                              </g>
                            )
                          })()}
                        </g>
                      )
                    })()}
                </g>
              )}
              {group.initiative && (
                /* Un-nest, then map (founder, 2026-11-29): the
                   ground's first tap un-nests it — its projects
                   stand in their lanes. A tap on the OPEN ground
                   (anywhere its lanes and controls do not stand)
                   opens the initiative's own map. Folding the
                   ground shut — the action the ground's tap used
                   to carry — is re-homed, visibly, on the close
                   control in its header; opening another ground
                   still folds this one (one ground open at a
                   time). Lanes render after this rect, so their
                   own tap targets stand above it. */
                <rect
                  x={10}
                  y={y}
                  width={OV_W - 20}
                  height={groupH}
                  fill="#000"
                  fillOpacity={0}
                  style={{ cursor: 'pointer' }}
                  data-initiative-ground={group.initiative.id}
                  aria-label={
                    isOpen
                      ? `Open the map of ${group.initiative.title}`
                      : `Open ${group.initiative.title}`
                  }
                  onClick={() => {
                    if (isOpen) onOpenInitiativeMap(group.initiative!.id)
                    else setOpenInitiativeId(group.initiative!.id)
                  }}
                />
              )}
              {group.initiative && isOpen && (
                /* The ground's close control — the fold-shut
                   action, re-homed on the open ground's header
                   now that the ground's own tap opens its map. */
                <g
                  data-testid="ground-close"
                  role="button"
                  aria-label={`Close ${group.initiative.title}`}
                  style={{ cursor: 'pointer' }}
                  onClick={(e) => {
                    e.stopPropagation()
                    setOpenInitiativeId(null)
                  }}
                >
                  <circle cx={OV_W - 34} cy={y + 14} r={13} fill="#000" fillOpacity={0} />
                  <circle cx={OV_W - 34} cy={y + 14} r={10} fill="#fbf5df" stroke="#9a7b24" style={{ pointerEvents: 'none' }} />
                  <text
                    x={OV_W - 34}
                    y={y + 18}
                    textAnchor="middle"
                    fontSize="11"
                    fill={INK}
                    style={{ pointerEvents: 'none' }}
                  >
                    ✕
                  </text>
                </g>
              )}
              {lanes.map(({ o, laneTop, color, h: laneH, expanded }) => {
                const lineY = laneTop + 74
                const lineLen = o.span.days * pxPerDay
                const endX = OV_CAMP_X + lineLen
                // The span's standing treatment (S2): dash, fade,
                // bracket and label from the one standing grammar.
                const spanStyle = spanStandingStyle(o.span)
                // Where the finish flag stands: at the route's end when
                // spanned (or when a recorded hypothesis gives the
                // route its window); planted at the camp when
                // unspanned.
                const flagX =
                  o.spanned || o.hypothesis
                    ? endX
                    : OV_CAMP_X + OV_UNSPANNED_CLUSTER + o.obstacles.slice(0, 8).length * 13 + 6
                return (
                  <g key={o.project.id} data-testid="project-lane" data-expanded={expanded ? 'true' : 'false'}>
                    <text x={OV_CAMP_X} y={laneTop + 15} fontSize="14" fontWeight="600" fill={INK} style={{ pointerEvents: 'none' }}>
                      {o.project.title}
                    </text>
                    {/* The project's seat and its muster point:
                        the stronghold stands at the lane's start,
                        the camp at its foot, spanned or not. */}
                    <OvSprite src={spriteStronghold} name="stronghold" cx={OV_CAMP_X + 18} base={lineY - 2} h={56} ar={446 / 326} />
                    <OvSprite src={spriteCamp} name="camp" cx={OV_CAMP_X + 74} base={lineY + 34} h={30} ar={409 / 359} />
                    {o.spanned &&
                      expanded &&
                      o.terrain
                        .filter((f) => f.kind === 'open')
                        .map((f) => {
                          const s = OV_TERRAIN_SPRITES[f.kind]
                          return (
                            <OvSprite
                              key={`${f.kind}-${f.taskId}`}
                              src={s.src}
                              name={f.kind}
                              cx={OV_CAMP_X + f.fraction * lineLen}
                              base={lineY + 8}
                              h={s.h}
                              ar={s.ar}
                            />
                          )
                        })}
                    {o.spanned ? (
                      <>
                        <text
                          x={OV_CAMP_X}
                          y={expanded ? laneTop + 122 + o.layers.length * OV_LAYER_H : laneTop + 104}
                          fontSize="10.5"
                          fill="#6b5a43"
                          style={{ pointerEvents: 'none' }}
                        >
                          {o.span.days} days · {shortDate(new Date(o.span.startMs))} – {shortDate(new Date(o.span.endMs))}
                          {spanStyle.label ? ` · ${spanStyle.label}` : ''}
                        </text>
                        {/* Hills and copses stand along the route
                            as painted scenery where their anchor
                            steps stand. (Mountains and groves
                            read in the sentence itself, below.)
                            Scenery is what un-nesting adds: a
                            folded lane carries the sentence only. */}
                        {expanded &&
                          o.terrain
                          .filter((f) => f.kind === 'hill' || f.kind === 'copse')
                          .map((f) => {
                            const s = OV_TERRAIN_SPRITES[f.kind]
                            return (
                              <OvSprite
                                key={`${f.kind}-${f.taskId}`}
                                src={s.src}
                                name={f.kind}
                                cx={OV_CAMP_X + f.fraction * lineLen}
                                base={lineY - 2}
                                h={s.h}
                                ar={s.ar}
                              />
                            )
                          })}
                        {/* Obstacles that are not dependency
                            joints stand on the route as crags —
                            scenery too, behind the un-nesting. */}
                        {expanded &&
                          o.obstacles
                          .filter((ob) => ob.kind !== 'crossing' && ob.kind !== 'gate')
                          .slice(0, 8)
                          .map((ob) => (
                            <OvSprite
                              key={ob.id}
                              src={spriteCrag}
                              name="obstacle-crag"
                              cx={OV_CAMP_X + ob.fraction * lineLen}
                              base={lineY - 2}
                              h={30}
                              ar={419 / 305}
                            />
                          ))}
                        {/* The road, and on it the span
                            spelled as a tally (founder,
                            2026-11-27): one glyph per whole
                            unit — * a month, • a week, . a
                            day — each standing in its unit's
                            slot at the board's shared scale,
                            so the route reads as its duration
                            and stays proportional. The thin
                            road runs under the glyphs; at very
                            fine scales the day dots merge into
                            it, which is the density read. */}
                        <line
                          data-testid="route-line"
                          x1={OV_CAMP_X}
                          y1={lineY}
                          x2={endX}
                          y2={lineY}
                          stroke={color}
                          strokeWidth="2"
                          strokeLinecap="round"
                          strokeDasharray={spanStyle.dasharray}
                          opacity={spanStyle.opacity}
                          style={{ pointerEvents: 'none' }}
                        />
                        {/* A span grounded in recorded evidence is
                            bracketed — end ticks mark a measured
                            extent, recovered from the record. */}
                        {spanStyle.bracketed && (
                          <g
                            data-testid="span-bracket"
                            stroke={color}
                            strokeWidth="2"
                            style={{ pointerEvents: 'none' }}
                          >
                            <line x1={OV_CAMP_X} y1={lineY - 6} x2={OV_CAMP_X} y2={lineY + 6} />
                            <line x1={endX} y1={lineY - 6} x2={endX} y2={lineY + 6} />
                          </g>
                        )}
                        {tallyFor(o.span.days).map((t, ti) => (
                          <text
                            key={ti}
                            data-testid="route-glyph"
                            x={OV_CAMP_X + (t.startDay + t.unit.days / 2) * pxPerDay}
                            y={lineY + t.unit.dy}
                            textAnchor="middle"
                            dominantBaseline="central"
                            fontSize={t.unit.size}
                            fontWeight="700"
                            fill={color}
                            opacity={spanStyle.opacity}
                            style={{ pointerEvents: 'none' }}
                          >
                            {t.unit.glyph}
                          </text>
                        ))}
                        {/* The sentence's events, in line
                            (founder, 2026-11-27): the mountain
                            🔺 and the grove 🌳 stand where
                            they'll be encountered, and every
                            dependency joint — a crossing waited
                            on, a gate others wait behind — is a
                            ♦ on the road. */}
                        {o.terrain
                          .filter((f) => f.kind === 'mountain' || f.kind === 'grove')
                          .map((f) => (
                            <text
                              key={`glyph-${f.taskId}`}
                              data-testid="terrain-glyph"
                              data-glyph={f.kind}
                              x={OV_CAMP_X + f.fraction * lineLen}
                              y={lineY}
                              textAnchor="middle"
                              dominantBaseline="central"
                              fontSize="15"
                              style={{ pointerEvents: 'none' }}
                            >
                              {f.kind === 'mountain' ? '🔺' : '🌳'}
                            </text>
                          ))}
                        {o.obstacles
                          .filter((ob) => ob.kind === 'crossing' || ob.kind === 'gate')
                          .map((ob) => (
                            <text
                              key={`joint-${ob.id}`}
                              data-testid="route-joint"
                              x={OV_CAMP_X + ob.fraction * lineLen}
                              y={lineY}
                              textAnchor="middle"
                              dominantBaseline="central"
                              fontSize="13"
                              fill="#b3261e"
                              style={{ pointerEvents: 'none' }}
                            >
                              ♦
                            </text>
                          ))}
                        {/* The layers: one sentence per
                            dependency and per grove, pinned at
                            its joint or its grove and running
                            right from there at the same scale —
                            a Gantt of sentences (founder,
                            2026-11-27). Each carries its real
                            name, its own tally, its own terrain
                            and joints in line, and its banner
                            at its own finish. The layers are the
                            lane's nested objects: they stand
                            only once the lane is un-nested. */}
                        {expanded && o.layers.map((layer, li) => {
                          const ly = lineY + 42 + li * OV_LAYER_H
                          const pinX = OV_CAMP_X + layer.pinFraction * lineLen
                          const layerLen = layer.spanDays * pxPerDay
                          return (
                            <g key={layer.id} data-testid="route-layer" data-layer-kind={layer.kind}>
                              <line
                                x1={pinX}
                                y1={lineY + 5}
                                x2={pinX}
                                y2={ly - 5}
                                stroke="#9a8a6a"
                                strokeWidth="1"
                                strokeDasharray="2 3"
                                style={{ pointerEvents: 'none' }}
                              />
                              <text
                                x={pinX}
                                y={ly - 15}
                                fontSize="9.5"
                                fill="#6b5a43"
                                textAnchor={pinX > OV_W / 2 ? 'end' : 'start'}
                                style={{ pointerEvents: 'none' }}
                              >
                                {layer.label}
                                {layer.subLabel ? ` · ${layer.subLabel}` : ''}
                              </text>
                              <line
                                x1={pinX}
                                y1={ly}
                                x2={pinX + layerLen}
                                y2={ly}
                                stroke={color}
                                strokeWidth="1.5"
                                strokeLinecap="round"
                                style={{ pointerEvents: 'none' }}
                              />
                              {tallyFor(layer.spanDays).map((t, ti) => (
                                <text
                                  key={ti}
                                  x={pinX + (t.startDay + t.unit.days / 2) * pxPerDay}
                                  y={ly + t.unit.dy}
                                  textAnchor="middle"
                                  dominantBaseline="central"
                                  fontSize={t.unit.size}
                                  fontWeight="700"
                                  fill={color}
                                  style={{ pointerEvents: 'none' }}
                                >
                                  {t.unit.glyph}
                                </text>
                              ))}
                              {layer.terrain
                                .filter((f) => f.kind === 'mountain' || f.kind === 'grove')
                                .map((f) => (
                                  <text
                                    key={`lg-${f.taskId}`}
                                    x={pinX + f.fraction * layerLen}
                                    y={ly}
                                    textAnchor="middle"
                                    dominantBaseline="central"
                                    fontSize="13"
                                    style={{ pointerEvents: 'none' }}
                                  >
                                    {f.kind === 'mountain' ? '🔺' : '🌳'}
                                  </text>
                                ))}
                              {layer.joints.map((jf, ji) => (
                                <text
                                  key={`lj-${ji}`}
                                  x={pinX + jf * layerLen}
                                  y={ly}
                                  textAnchor="middle"
                                  dominantBaseline="central"
                                  fontSize="11"
                                  fill="#b3261e"
                                  style={{ pointerEvents: 'none' }}
                                >
                                  ♦
                                </text>
                              ))}
                              <text
                                x={pinX}
                                y={ly}
                                textAnchor="middle"
                                dominantBaseline="central"
                                fontSize="13"
                                fill="#b3261e"
                                style={{ pointerEvents: 'none' }}
                              >
                                ♦
                              </text>
                              <OvSprite
                                src={spriteFinishBanner}
                                name="finish-banner"
                                cx={pinX + layerLen}
                                base={ly + 3}
                                h={24}
                                ar={422 / 384}
                              />
                            </g>
                          )
                        })}
                      </>
                    ) : o.hypothesis ? (
                      <>
                        {/* A recorded provisional hypothesis (S2):
                            the route IS drawn, at its recorded
                            window — but dotted and faded, with no
                            terrain, obstacles or layers positioned
                            on a scale that is itself only proposed.
                            The finish flag below stays unplanted:
                            nothing here is established. */}
                        <text
                          x={OV_CAMP_X}
                          y={laneTop + 122}
                          fontSize="10.5"
                          fill="#6b5a43"
                          style={{ pointerEvents: 'none' }}
                        >
                          {o.span.days} days · {shortDate(new Date(o.span.startMs))} – {shortDate(new Date(o.span.endMs))} · provisional hypothesis — recorded, not established
                        </text>
                        <line
                          data-testid="route-line"
                          x1={OV_CAMP_X}
                          y1={lineY}
                          x2={endX}
                          y2={lineY}
                          stroke={color}
                          strokeWidth="2"
                          strokeLinecap="round"
                          strokeDasharray={spanStyle.dasharray}
                          opacity={spanStyle.opacity}
                          style={{ pointerEvents: 'none' }}
                        />
                        {tallyFor(o.span.days).map((t, ti) => (
                          <text
                            key={ti}
                            data-testid="route-glyph"
                            x={OV_CAMP_X + (t.startDay + t.unit.days / 2) * pxPerDay}
                            y={lineY + t.unit.dy}
                            textAnchor="middle"
                            dominantBaseline="central"
                            fontSize={t.unit.size}
                            fontWeight="700"
                            fill={color}
                            opacity={spanStyle.opacity}
                            style={{ pointerEvents: 'none' }}
                          >
                            {t.unit.glyph}
                          </text>
                        ))}
                      </>
                    ) : (
                      <>
                        {/* Unspanned: no route is drawn. The obstacle
                            ticks cluster at the camp as markers, not
                            positions on a scale. */}
                        {o.obstacles.slice(0, 8).map((ob, ti) => (
                          <path
                            key={ob.id}
                            d={diamond(OV_CAMP_X + OV_UNSPANNED_CLUSTER + ti * 13, lineY, 5)}
                            fill="#8c2e1e"
                            stroke="#fff"
                            strokeWidth="1"
                            opacity="0.95"
                            style={{ pointerEvents: 'none' }}
                          />
                        ))}
                      </>
                    )}
                    {/* The finish: the painted banner at a recorded
                        end; the small outline flag while the
                        finish is not yet dated. */}
                    {o.spanned ? (
                      <OvSprite src={spriteFinishBanner} name="finish-banner" cx={endX} base={lineY + 6} h={52} ar={422 / 384} />
                    ) : (
                      <g style={{ pointerEvents: 'none' }}>
                        <line x1={flagX} y1={lineY} x2={flagX} y2={lineY - 15} stroke={INK} strokeWidth="1.8" />
                        <path
                          d={`M ${flagX} ${lineY - 15} L ${flagX + 12} ${lineY - 11.5} L ${flagX} ${lineY - 8} Z`}
                          fill="none"
                          stroke={EMBER}
                          strokeWidth="1.2"
                        />
                      </g>
                    )}
                    {o.obstacles.length > 0 && (
                      <text x={(o.spanned ? endX + 36 : flagX + 20)} y={lineY + 4} fontSize="11.5" fill="#8c2e1e" style={{ pointerEvents: 'none' }}>
                        ◆ ×{o.obstacles.length}
                      </text>
                    )}
                    {/* the lane is the route's tap target —
                        un-nest first, then its map (founder,
                        2026-11-29). Unspanned and hypothesis
                        lanes carry no scenery or layers below
                        them — nothing to un-nest — so their tap
                        opens the map at once, as it always has. */}
                    <rect
                      x={14}
                      y={laneTop + 2}
                      width={OV_W - 28}
                      height={laneH - 4}
                      fill="#000"
                      fillOpacity={0}
                      style={{ cursor: 'pointer' }}
                      onClick={() => {
                        if (!o.spanned || expanded) onFocus(o.project.id)
                        else setExpandedProjectId(o.project.id)
                      }}
                    />
                    {/* the camp's own tap target — its popup */}
                    <circle
                      cx={OV_CAMP_X}
                      cy={lineY}
                      r="15"
                      fill="#000"
                      fillOpacity={0}
                      style={{ cursor: 'pointer' }}
                      onClick={(e) => {
                        e.stopPropagation()
                        setPopupId((prev) => (prev === o.project.id ? null : o.project.id))
                      }}
                    />
                    {/* No timeframe recorded: a red ! stands by
                        the camp (founder, 2026-11-27). Tapping it
                        stages the project in Valen's chat, where
                        he asks for a provisional timeframe. It
                        renders last in the lane so its tap target
                        stands above the lane's own. */}
                    {!o.spanned && !o.hypothesis &&
                      (() => {
                        const bangX = flagX + 20 + (o.obstacles.length > 0 ? 36 : 0)
                        return (
                          <g
                            data-testid="no-timeframe-bang"
                            style={{ cursor: 'pointer' }}
                            onClick={(e) => {
                              e.stopPropagation()
                              onProvisionalAsk(o.project.id)
                            }}
                          >
                            <circle cx={bangX + 3} cy={lineY} r="13" fill="#000" fillOpacity={0} />
                            <text
                              x={bangX}
                              y={lineY + 6}
                              fontSize="17"
                              fontWeight="800"
                              fill="#b3261e"
                              style={{ pointerEvents: 'none' }}
                            >
                              !
                            </text>
                          </g>
                        )
                      })()}
                  </g>
                )
              })}
            </g>
          ))}
          {/* No key strip stands at the board's foot any
              more (founder, 2026-11-29): the key moved up into
              the painting's legend square — moved, not
              duplicated. */}
          {/* camp popup — the project's facts, incl. the undated fact
              that is never printed on the surface */}
          {popupEntry && (
            <g>
              <rect
                x={0}
                y={0}
                width={OV_W}
                height={height}
                fill="#000"
                fillOpacity={0}
                onClick={() => setPopupId(null)}
              />
              {(() => {
                const o = popupEntry.o
                const panelW = 252
                const panelH = 98
                const px = Math.min(Math.max(OV_CAMP_X - 6, 8), OV_W - panelW - 8)
                const below = popupEntry.laneTop + popupEntry.h + panelH + 6 <= height
                const py = below
                  ? popupEntry.laneTop + popupEntry.h + 2
                  : Math.max(8, popupEntry.laneTop - panelH - 6)
                return (
                  <g>
                    <rect x={px} y={py} width={panelW} height={panelH} rx={10} fill="#fbf5df" stroke="#9a7b24" />
                    <text x={px + 12} y={py + 20} fontSize="13" fontWeight="700" fill={INK}>
                      {o.project.title}
                    </text>
                    <text x={px + 12} y={py + 38} fontSize="11" fill="#6b5a43">
                      {o.project.status} · {o.openTaskCount} open · {o.doneTaskCount} done
                    </text>
                    <text x={px + 12} y={py + 54} fontSize="11" fill="#6b5a43">
                      {o.spanned
                        ? `${shortDate(new Date(o.span.startMs))} – ${shortDate(new Date(o.span.endMs))} · ${o.span.days} days`
                        : o.hypothesis
                          ? `Provisional hypothesis · ${shortDate(new Date(o.span.startMs))} – ${shortDate(new Date(o.span.endMs))} · ${o.span.days} days — recorded, not established`
                          : 'No dates recorded'}
                    </text>
                    {o.obstacles.length > 0 && (
                      <text x={px + 12} y={py + 70} fontSize="11" fill="#8c2e1e">
                        ◆ ×{o.obstacles.length} — detail in focus
                      </text>
                    )}
                    <g
                      style={{ cursor: 'pointer' }}
                      onClick={() => {
                        setPopupId(null)
                        onFocus(o.project.id)
                      }}
                    >
                      <rect x={px + 12} y={py + panelH - 26} width={88} height={20} rx={10} fill={EMBER} />
                      <text x={px + 56} y={py + panelH - 12} textAnchor="middle" fontSize="11" fontWeight="600" fill="#fff">
                        Focus →
                      </text>
                    </g>
                  </g>
                )
              })()}
            </g>
          )}
        </svg>
        </div>
      </div>
    </section>
  )
}

/* ================================================================== */
/* Initiative map — an initiative's own map (founder, 2026-11-29)      */
/* ================================================================== */

/**
 * The second click on an initiative opens ITS map: the focus
 * board's scene grammar — the founder's painting at the
 * accepted wash, a camp at the start, the finish planted or
 * unplanted by the envelope's firmness, two speculative
 * routes — with the initiative's PROJECTS as the waypoints.
 * A dated project stands at its span's start within the
 * envelope; an undated project stands at its camp, at a rank
 * place on the road, with no date lettered under it (dates
 * are not invented here either). A tap stages the project
 * tentatively in Valen's conversation; a second tap on the
 * same waypoint opens that project's focus board. Two-finger
 * pan and pinch work as on the project's map; a double-tap
 * resets the view.
 */
function InitiativeMap({
  group,
  stagedProjectId,
  onStageProject,
  onOpenProject,
  onBack,
}: {
  group: OverviewGroup
  stagedProjectId: string | null
  onStageProject: (projectId: string | null) => void
  onOpenProject: (projectId: string) => void
  onBack: () => void
}) {
  const { viewport, viewportRef, setViewport, resetViewport } = useMapViewport()
  const gestures = useMapGestures({ viewportRef, setViewport })
  const span = group.span
  const title = group.initiative?.title ?? ''
  const projects = group.projects
  const firmFinish = span != null && group.firmEndMs != null && group.firmEndMs >= span.endMs - 1

  const isDated = (o: OverviewProject) => o.spanned || o.hypothesis
  // Plan A — by date: dated projects in start order; the
  // undated ride after them at their camps, in board order.
  const aOrder = [
    ...projects.filter(isDated).sort((a, b) => a.span.startMs - b.span.startMs),
    ...projects.filter((o) => !isDated(o)),
  ]
  // Plan B — dependencies first: the projects others wait on
  // stand earliest (most waited-on first), then by start.
  const waitedOnCount = new Map<string, number>()
  for (const o of projects) {
    for (const ob of o.obstacles) {
      for (const w of ob.waitsOn ?? []) {
        waitedOnCount.set(w.projectId, (waitedOnCount.get(w.projectId) ?? 0) + 1)
      }
    }
  }
  const bOrder = [...projects].sort(
    (a, b) =>
      (waitedOnCount.get(b.project.id) ?? 0) - (waitedOnCount.get(a.project.id) ?? 0) ||
      (isDated(a) ? a.span.startMs : Number.POSITIVE_INFINITY) -
        (isDated(b) ? b.span.startMs : Number.POSITIVE_INFINITY),
  )
  const fractionOf = (o: OverviewProject, rank: number, count: number): number =>
    isDated(o) && span ? fractionForDate(span, o.span.startMs) : (rank + 1) / (count + 1)
  const slotOf = new Map(projects.map((o, i) => [o.project.id, i]))
  const colorOf = (o: OverviewProject) =>
    PROJECT_COLORS[(slotOf.get(o.project.id) ?? 0) % PROJECT_COLORS.length]

  const routePts = (order: OverviewProject[], bandY: number) => [
    { x: X0, y: MID_Y },
    ...order.map((o, rank) => ({
      x: xForFraction(fractionOf(o, rank, order.length)),
      y: waypointY(bandY, slotOf.get(o.project.id) ?? rank),
    })),
    { x: X1, y: MID_Y },
  ]

  /* Label de-overlap — the focus board's own pass, over the
   * endpoints and both routes' waypoints. */
  const waypointName = (o: OverviewProject): string =>
    o.project.title.length > 26 ? `${o.project.title.slice(0, 25)}…` : o.project.title
  const labelItems: BoardLabelItem[] = [
    {
      id: 'banner:start',
      anchorX: X0,
      top: MID_Y + 28 - 11,
      width: estimateLabelWidth(span ? `Start · ${shortDate(new Date(span.startMs))}` : 'Start', 11),
      height: 14,
    },
    {
      id: 'banner:finish',
      anchorX: X1,
      top: MID_Y + 30 - 11,
      width: estimateLabelWidth(
        span ? `Finish · ${shortDate(new Date(span.endMs))}` : 'Finish · not dated',
        11,
      ),
      height: 14,
    },
  ]
  for (const [bandY, order] of [
    [ROUTE_A_Y, aOrder],
    [ROUTE_B_Y, bOrder],
  ] as const) {
    order.forEach((o, rank) => {
      const slot = slotOf.get(o.project.id) ?? rank
      const tier = slot % 2 === 0 ? 30 : 46
      const sub = isDated(o) ? shortDate(new Date(o.span.startMs)) : ''
      labelItems.push({
        id: `waypoint:${bandY}:${o.project.id}`,
        anchorX: xForFraction(fractionOf(o, rank, order.length)),
        top: waypointY(bandY, slot) + tier - 11,
        width: Math.max(
          estimateLabelWidth(waypointName(o), 11),
          sub ? estimateLabelWidth(sub, 10) : 0,
        ),
        height: sub ? 27 : 14,
      })
    })
  }
  const labelPlacements = new Map<string, BoardLabelPlacement>(
    layoutBoardLabels(labelItems, { minX: 8, maxX: MAP_W - 8, minY: 8, maxY: FOCUS_H - 8 }).map(
      (p) => [p.id, p],
    ),
  )
  const placedLabel = (id: string): BoardLabelPlacement | undefined => labelPlacements.get(id)
  const startLabel = placedLabel('banner:start')
  const finishLabel = placedLabel('banner:finish')

  const renderWaypoint = (o: OverviewProject, bandY: number, rank: number, count: number) => {
    const x = xForFraction(fractionOf(o, rank, count))
    const slot = slotOf.get(o.project.id) ?? rank
    const y = waypointY(bandY, slot)
    const lp = placedLabel(`waypoint:${bandY}:${o.project.id}`)
    const labelX = lp ? lp.x - x : 0
    const titleY = lp ? lp.top + 11 - y : 30
    const subY = lp ? lp.top + 24 - y : 43
    const staged = stagedProjectId === o.project.id
    return (
      <g
        key={`${bandY}-${o.project.id}`}
        data-testid="initiative-waypoint"
        data-project-id={o.project.id}
        transform={`translate(${x},${y})`}
        style={{ cursor: 'pointer' }}
        onClick={() => {
          // First tap stages the project tentatively in the
          // conversation; a second tap on the same waypoint
          // opens its map. Staging only — no write either way.
          if (staged) onOpenProject(o.project.id)
          else onStageProject(o.project.id)
        }}
      >
        <circle r="17" fill="transparent" />
        {staged && <circle r="14" fill="none" stroke={EMBER} strokeWidth="2" />}
        {isDated(o) ? (
          <circle r="9" fill={colorOf(o)} stroke="#f1e8d0" strokeWidth="1.6" />
        ) : (
          <OvSprite src={spriteCamp} name="camp" cx={0} base={11} h={26} ar={409 / 359} />
        )}
        <text x={labelX} y={titleY} textAnchor="middle" fontSize="11" fill={INK} style={{ pointerEvents: 'none' }}>
          {waypointName(o)}
        </text>
        {isDated(o) && (
          <text x={labelX} y={subY} textAnchor="middle" fontSize="10" fill="#6b5a43" style={{ pointerEvents: 'none' }}>
            {shortDate(new Date(o.span.startMs))}
          </text>
        )}
      </g>
    )
  }

  /* The strip's date labels, de-overlapped like the scene's. */
  const stripPlacements = new Map<string, BoardLabelPlacement>(
    layoutBoardLabels(
      projects.filter(isDated).map((o) => ({
        id: `strip:${o.project.id}`,
        anchorX: span ? xForFraction(fractionForDate(span, o.span.startMs)) : X0,
        top: 38,
        width: estimateLabelWidth(shortDate(new Date(o.span.startMs)), 9.5),
        height: 12,
      })),
      { minX: 8, maxX: MAP_W - 8, minY: 34, maxY: 62 },
    ).map((p) => [p.id, p]),
  )

  return (
    <section aria-label={`Campaign Board — ${title}`} data-testid="initiative-map">
      <div className="flex items-center gap-3 px-1 pb-2 flex-wrap">
        <button
          type="button"
          onClick={onBack}
          className="min-h-[40px] px-3 rounded-full border border-stone-600 text-stone-200 text-sm hover:bg-stone-800"
        >
          ← All projects
        </button>
        <h1 className="text-lg font-semibold text-stone-100">{title}</h1>
        <span className="text-xs text-stone-400">
          {projects.length} {projects.length === 1 ? 'project' : 'projects'}
          {span
            ? ` · ${shortDate(new Date(span.startMs))} – ${shortDate(new Date(span.endMs))}${
                group.firmEndMs == null
                  ? ' · on provisional hypotheses alone — recorded, not established'
                  : group.firmEndMs < span.endMs
                    ? ' · partly on provisional hypotheses — recorded, not established'
                    : ''
              }`
            : ' · dates not recorded yet'}
        </span>
      </div>

      <div className="relative rounded-2xl overflow-hidden border border-[#9a7b24]/50 shadow-lg">
        <svg
          viewBox={`0 0 ${MAP_W} ${FOCUS_H}`}
          className="w-full block touch-none"
          role="img"
          aria-label={`Campaign map for the initiative ${title}`}
          {...gestures}
          onDoubleClick={resetViewport}
        >
          <rect width={MAP_W} height={FOCUS_H} fill={PARCHMENT} />
          <g
            data-testid="initiative-viewport"
            transform={
              viewport.scale === 1 && viewport.x === 0 && viewport.y === 0
                ? undefined
                : `translate(${viewport.x} ${viewport.y}) scale(${viewport.scale})`
            }
          >
            {/* The scene stands on the campaign map itself, at
                the same accepted wash as the project's map. */}
            <image
              href={campaignMapArt}
              x={0}
              y={0}
              width={MAP_W}
              height={FOCUS_H}
              preserveAspectRatio="xMidYMid slice"
              opacity={0.5}
              data-testid="initiative-map-art"
              style={{ pointerEvents: 'none' }}
            />
            <path d={smoothPath(routePts(aOrder, ROUTE_A_Y))} fill="none" stroke="#7a3b2e" strokeWidth="2.6" strokeLinecap="round" strokeDasharray="0.5 8" opacity="0.95" />
            <path d={smoothPath(routePts(bOrder, ROUTE_B_Y))} fill="none" stroke="#33655f" strokeWidth="2.6" strokeLinecap="round" strokeDasharray="0.5 8" opacity="0.95" />
            <text x={X0 + 6} y={ROUTE_A_Y - 52} fontSize="11.5" fill="#7a3b2e" fontWeight="600">
              Plan A · by date
            </text>
            <text x={X0 + 6} y={ROUTE_B_Y + 66} fontSize="11.5" fill="#33655f" fontWeight="600">
              Plan B · dependencies first
            </text>

            {/* the envelope's start camp */}
            <g transform={`translate(${X0},${MID_Y})`}>
              <OvSprite src={spriteCamp} name="camp" cx={0} base={12} h={36} ar={409 / 359} />
              <text
                x={startLabel ? startLabel.x - X0 : 0}
                y={startLabel ? startLabel.top + 11 - MID_Y : 28}
                textAnchor="middle"
                fontSize="11"
                fill={INK}
              >
                {span ? `Start · ${shortDate(new Date(span.startMs))}` : 'Start'}
              </text>
            </g>
            {/* the envelope's finish: the planted banner when
                the envelope's end is firm, the outline flag
                while it rests on hypotheses — or when no dates
                are recorded at all */}
            <g transform={`translate(${X1},${MID_Y})`}>
              {firmFinish ? (
                <OvSprite src={spriteFinishBanner} name="finish-banner" cx={0} base={12} h={46} ar={422 / 384} />
              ) : (
                <g style={{ pointerEvents: 'none' }}>
                  <line x1={0} y1={12} x2={0} y2={-14} stroke={INK} strokeWidth="1.8" />
                  <path d="M 0 -14 L 13 -10.5 L 0 -7 Z" fill="none" stroke={EMBER} strokeWidth="1.2" />
                </g>
              )}
              <text
                x={finishLabel ? finishLabel.x - X1 : 0}
                y={finishLabel ? finishLabel.top + 11 - MID_Y : 30}
                textAnchor="middle"
                fontSize="11"
                fill={INK}
              >
                {span ? `Finish · ${shortDate(new Date(span.endMs))}` : 'Finish · not dated'}
              </text>
            </g>

            {aOrder.map((o, rank) => renderWaypoint(o, ROUTE_A_Y, rank, aOrder.length))}
            {bOrder.map((o, rank) => renderWaypoint(o, ROUTE_B_Y, rank, bOrder.length))}

            {/* frame */}
            <g fill="none" stroke="#9a7b24" pointerEvents="none">
              <rect x="9" y="9" width="782" height="482" strokeWidth="2" opacity="0.55" />
              <rect x="15" y="15" width="770" height="470" strokeWidth="0.8" opacity="0.4" />
            </g>
          </g>
        </svg>
      </div>

      {/* timeline strip — the envelope, with each dated
          project's own span standing on it in its colour */}
      <div className="rounded-2xl overflow-hidden border border-[#9a7b24]/50 mt-3">
        <svg viewBox={`0 0 ${MAP_W} 64`} className="w-full block" role="img" aria-label={`Timeline of ${title}`}>
          <rect width={MAP_W} height={64} fill={PARCHMENT} />
          {span ? (
            <>
              <line x1={X0} y1={30} x2={X1} y2={30} stroke={INK} strokeWidth="1.6" />
              <text x={X0} y={16} fontSize="10.5" fill={INK}>
                {shortDate(new Date(span.startMs))}
              </text>
              <text x={X1} y={16} textAnchor="end" fontSize="10.5" fill={INK}>
                {shortDate(new Date(span.endMs))}
              </text>
              {projects.filter(isDated).map((o) => {
                const sx = xForFraction(fractionForDate(span, o.span.startMs))
                const ex = xForFraction(fractionForDate(span, o.span.endMs))
                const lp = stripPlacements.get(`strip:${o.project.id}`)
                return (
                  <g key={o.project.id}>
                    <line x1={sx} y1={30} x2={ex} y2={30} stroke={colorOf(o)} strokeWidth="3" opacity="0.75" />
                    <line x1={sx} y1={24} x2={sx} y2={36} stroke={INK} strokeWidth="1.4" />
                    {lp && (
                      <text x={lp.x} y={lp.top + 10} textAnchor="middle" fontSize="9.5" fill="#6b5a43">
                        {shortDate(new Date(o.span.startMs))}
                      </text>
                    )}
                  </g>
                )
              })}
            </>
          ) : (
            <text x={MAP_W / 2} y={36} textAnchor="middle" fontSize="10.5" fill="#6b5a43">
              No dates recorded under this initiative yet.
            </text>
          )}
        </svg>
      </div>
    </section>
  )
}

/* ================================================================== */
/* Focus                                                               */
/* ================================================================== */

type FocusData = {
  project: Project
  projectTasks: Task[]
  span: ReturnType<typeof projectSpan>
  obstacles: BoardObstacle[]
  terrain: TerrainFeature[]
  routes: ReturnType<typeof buildRoutes>
  initiative: { id: string; title: string } | null
  signalMarkers: SignalMarker[]
  capacity: PersonCapacity[]
  rivers: RiverDeclaration[]
  holds: HoldDeclaration[]
}

const SIGNAL_COLORS: Record<string, string> = {
  blocker: '#8c2e1e',
  risk: '#a8741a',
  opportunity: '#54683f',
  attention: '#46617e',
}

function FocusBoard({
  focus,
  selection,
  setSelection,
  drag,
  svgRef,
  viewport,
  gestures,
  onResetViewport,
  onBack,
  onWaypointPointerDown,
  onWaypointPointerMove,
  onWaypointPointerUp,
  onWaypointPointerCancel,
  writeError,
}: {
  focus: FocusData
  selection: Selection
  setSelection: (s: Selection) => void
  drag: { taskId: string; fraction: number; moved: boolean } | null
  svgRef: React.Ref<SVGSVGElement>
  viewport: MapViewport
  gestures: ReturnType<typeof useMapGestures>
  onResetViewport: () => void
  onBack: () => void
  onWaypointPointerDown: (e: React.PointerEvent, w: BoardWaypoint) => void
  onWaypointPointerMove: (e: React.PointerEvent, w: BoardWaypoint) => void
  onWaypointPointerUp: (e: React.PointerEvent, w: BoardWaypoint) => void
  onWaypointPointerCancel: (w: BoardWaypoint) => void
  writeError: string | null
}) {
  const { project, span, obstacles, terrain, routes, signalMarkers, capacity, rivers, holds } = focus
  // The span's standing treatment (S2) — the same grammar the
  // overview draws with, applied to the timeline strip below.
  const spanStyle = spanStandingStyle(span)
  const dragOverride = drag ? { taskId: drag.taskId, fraction: drag.fraction } : null
  const aPts = routePoints(routes.a.filter((w) => !w.done), ROUTE_A_Y, dragOverride)
  const bPts = routePoints(routes.b, ROUTE_B_Y, dragOverride)
  const allWaypoints: { w: BoardWaypoint; bandY: number }[] = [
    ...routes.a.map((w) => ({ w, bandY: ROUTE_A_Y })),
    ...routes.b.map((w) => ({ w, bandY: ROUTE_B_Y })),
  ]

  /* Label de-overlap (diagnosis 2026-11-25): waypoint pairs, the
   * start/finish banner labels, and obstacle labels are laid out as
   * boxes by layoutBoardLabels — until this pass, placement was a
   * pure function of fraction and index and the lettering collided
   * wherever dates cluster, above all at the finish. The items carry
   * each label's natural anchor (the positions it would have had);
   * the pass returns placements that never overlap and stay on the
   * map. Rendering below reads the placement back as an offset inside
   * each label's own group, so handlers and structure are unchanged.
   * The anchors are committed fractions only (drag-stability fix,
   * 2026-11-25): during a drag the whole layout stands frozen and
   * the dragged waypoint's label rides its dot at the frozen offset. */
  const waypointTitle = (w: BoardWaypoint): string =>
    w.task.title.length > 26 ? `${w.task.title.slice(0, 25)}…` : w.task.title
  const obstacleLabelText = (ob: BoardObstacle): string =>
    ob.kind === 'gate' ? 'Gate Keeper' : ob.kind === 'crossing' ? 'Crossing' : ob.kindLabel
  const obstacleLabelY = (ob: BoardObstacle): number =>
    ob.kind === 'gate' ? 30 : ob.kind === 'crossing' ? 32 : 26
  const labelItems: BoardLabelItem[] = [
    {
      id: 'banner:start',
      anchorX: X0,
      top: MID_Y + 28 - 11,
      width: estimateLabelWidth(`Start · ${shortDate(new Date(span.startMs))}`, 11),
      height: 14,
    },
    {
      id: 'banner:finish',
      anchorX: X1,
      top: MID_Y + 30 - 11,
      width: estimateLabelWidth(`Finish · ${shortDate(new Date(span.endMs))}`, 11),
      height: 14,
    },
    ...obstacles.map((ob) => ({
      id: `obstacle:${ob.id}`,
      anchorX: xForFraction(ob.fraction),
      top: MID_Y + obstacleLabelY(ob) - 11,
      width: estimateLabelWidth(obstacleLabelText(ob), 10.5),
      height: 14,
    })),
    ...allWaypoints.map(({ w, bandY }) => {
      // The label layout is a property of the COMMITTED board: its
      // anchors are the recorded fractions only, never the drag's
      // provisional one. Feeding the live drag fraction in here made
      // the de-overlap pass re-solve every label on every pointer
      // move — neighbours shoved, swapped sides, and cascaded while
      // one node was dragged (founder report 2026-11-25). The
      // dragged node's label instead follows its node rigidly, at
      // the offset this frozen layout gave it (see the waypoint
      // render below); the layout re-solves once, at release, when
      // the commit lands — like every other data change.
      const f = w.fraction
      const tier = w.slot % 2 === 0 ? 30 : 46
      const sub = w.done ? 'done' : shortDate(dateAtFraction(span, f))
      return {
        id: `waypoint:${bandY}:${w.task.id}`,
        anchorX: xForFraction(f),
        top: waypointY(bandY, w.slot) + tier - 11,
        width: Math.max(estimateLabelWidth(waypointTitle(w), 11), estimateLabelWidth(sub, 10)),
        height: 27,
      }
    }),
  ]
  const labelPlacements = new Map<string, BoardLabelPlacement>(
    layoutBoardLabels(labelItems, { minX: 8, maxX: MAP_W - 8, minY: 8, maxY: FOCUS_H - 8 }).map(
      (p) => [p.id, p],
    ),
  )
  const placedLabel = (id: string): BoardLabelPlacement | undefined => labelPlacements.get(id)
  const startLabel = placedLabel('banner:start')
  const finishLabel = placedLabel('banner:finish')
  const terrainAt = (taskId: string): { x: number; y: number } => {
    const onA = routes.a.find((w) => w.task.id === taskId)
    if (onA) return { x: xForFraction(onA.fraction), y: ROUTE_A_Y }
    return { x: X0 + 40, y: ROUTE_A_Y }
  }

  // A tap stages tentatively — selection only, no card, no write.
  // The conversation with Valen is where the staged thing is
  // discussed and where anything about it is decided or recorded.
  const openWaypoint = (taskId: string) => {
    setSelection({ kind: 'waypoint', taskId })
  }

  const openEndpoint = (kind: 'start' | 'finish') => {
    setSelection({ kind })
  }

  return (
    <section aria-label={`Campaign Board — ${project.title}`}>
      <div className="flex items-center gap-3 px-1 pb-2 flex-wrap">
        <button
          type="button"
          onClick={onBack}
          className="min-h-[40px] px-3 rounded-full border border-stone-600 text-stone-200 text-sm hover:bg-stone-800"
        >
          ← All projects
        </button>
        <h1 className="text-lg font-semibold text-stone-100">{project.title}</h1>
        <span className="text-xs text-stone-400">
          {focus.initiative ? `${focus.initiative.title} · ` : ''}
          {shortDate(new Date(span.startMs))} – {shortDate(new Date(span.endMs))}
          {span.source === 'provisional' && !span.spanId ? ' · dates not recorded yet' : ''}
          {span.source === 'provisional' && span.spanId
            ? ' · provisional hypothesis — recorded, not established'
            : ''}
          {span.source === 'standing' && span.standing ? ` · ${span.standing}` : ''}
          {span.source === 'standing' && span.conditional ? ' · conditional' : ''}
        </span>
      </div>
      {writeError && <p className="px-1 pb-2 text-xs text-red-300">{writeError}</p>}

      <div className="relative rounded-2xl overflow-hidden border border-[#9a7b24]/50 shadow-lg">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${MAP_W} ${FOCUS_H}`}
          className="w-full block touch-none"
          role="img"
          aria-label={`Campaign map for ${project.title}`}
          {...gestures}
          onDoubleClick={onResetViewport}
        >
          <rect width={MAP_W} height={FOCUS_H} fill={PARCHMENT} />
          {/* The scene under the visitor's viewport (founder,
              2026-11-29): two-finger pan and pinch move this
              group; a double-tap (or double-click) resets it to
              the whole map. At rest the transform is absent and
              the scene renders exactly as it always has. */}
          <g
            data-testid="focus-viewport"
            transform={
              viewport.scale === 1 && viewport.x === 0 && viewport.y === 0
                ? undefined
                : `translate(${viewport.x} ${viewport.y}) scale(${viewport.scale})`
            }
          >
          {/* The scene stands on the campaign map itself
              (founder, 2026-11-28 — "the scene itself should
              also be populated with our map and its artifacts,
              as we just defined"): the founder's painting drawn
              across the whole frame at the overview's accepted
              wash, its middle country — hills, lowlands, the
              river bend — behind the routes. */}
          <image
            href={campaignMapArt}
            x={0}
            y={0}
            width={MAP_W}
            height={FOCUS_H}
            preserveAspectRatio="xMidYMid slice"
            opacity={0.5}
            data-testid="focus-map-art"
            style={{ pointerEvents: 'none' }}
          />

          {/* terrain — declared from the material, behind the
              routes. The painted artifacts stand here as they
              do on the overview (founder, 2026-11-28): the
              sprite kit, not vector shapes — the label keeps
              its recorded facts (form, effort, tree count). */}
          {terrain.map((f) => {
            const at = terrainAt(f.taskId)
            const spr = OV_TERRAIN_SPRITES[f.kind]
            const sprH = spr ? spr.h + 10 : 0
            return (
              <g
                key={`${f.kind}-${f.taskId}`}
                transform={`translate(${at.x},${at.y})`}
                style={{ cursor: 'pointer' }}
                onClick={() => setSelection({ kind: 'terrain', feature: f })}
              >
                {spr && (
                  <OvSprite src={spr.src} name={f.kind} cx={0} base={16} h={sprH} ar={spr.ar} />
                )}
                {f.kind === 'mountain' || f.kind === 'hill' || f.kind === 'open' ? (
                  <text y={-sprH - 4} textAnchor="middle" fontSize="11" fill="#54683f">
                    {f.form} · {f.effortDays}d
                  </text>
                ) : (
                  <text y="58" textAnchor="middle" fontSize="11" fill="#54683f">
                    {f.form} · {f.treeCount} tasks
                  </text>
                )}
              </g>
            )
          })}

          {/* declared rivers — user-fixed immovable windows crossing the line */}
          {rivers.map((river) => {
            const band = riverBand(span, river)
            const bx0 = xForFraction(band.startFraction)
            const bx1 = xForFraction(band.endFraction)
            const top = ROUTE_A_Y - 62
            const bottom = ROUTE_B_Y + 58
            const staged = selection?.kind === 'river' && selection.riverId === river.id
            return (
              <g
                key={river.id}
                style={{ cursor: 'pointer' }}
                onClick={() => setSelection({ kind: 'river', riverId: river.id })}
              >
                <rect x={bx0} y={top} width={Math.max(10, bx1 - bx0)} height={bottom - top} fill="#7fa8b8" opacity="0.38" />
                {staged && (
                  <rect x={bx0} y={top} width={Math.max(10, bx1 - bx0)} height={bottom - top} fill="none" stroke="#33617a" strokeWidth="2" />
                )}
                {[0.22, 0.5, 0.78].map((t) => {
                  const wx = bx0 + (bx1 - bx0) * t
                  return (
                    <path
                      key={t}
                      d={`M ${wx} ${top} q 5 ${(bottom - top) / 4} 0 ${(bottom - top) / 2} q -5 ${(bottom - top) / 4} 0 ${(bottom - top) / 2}`}
                      fill="none"
                      stroke="#4a7d94"
                      strokeWidth="1.8"
                      opacity="0.8"
                    />
                  )
                })}
                <text x={(bx0 + bx1) / 2} y={top - 8} textAnchor="middle" fontSize="11" fontWeight="600" fill="#33617a">
                  The River
                </text>
              </g>
            )
          })}

          {/* routes — speculative arrangements of the recorded steps */}
          <path d={smoothPath(aPts)} fill="none" stroke="#7a3b2e" strokeWidth="2.6" strokeLinecap="round" strokeDasharray="0.5 8" opacity="0.95" />
          <path d={smoothPath(bPts)} fill="none" stroke="#33655f" strokeWidth="2.6" strokeLinecap="round" strokeDasharray="0.5 8" opacity="0.95" />
          <text x={X0 + 6} y={ROUTE_A_Y - 52} fontSize="11.5" fill="#7a3b2e" fontWeight="600">
            Plan A · by date
          </text>
          <text x={X0 + 6} y={ROUTE_B_Y + 66} fontSize="11.5" fill="#33655f" fontWeight="600">
            Plan B · dependencies first
          </text>

          {/* obstacles on the midline */}
          {obstacles.map((ob) => {
            const x = xForFraction(ob.fraction)
            const isGate = ob.kind === 'gate'
            const isCrossing = ob.kind === 'crossing'
            const lp = placedLabel(`obstacle:${ob.id}`)
            const labelX = lp ? lp.x - x : 0
            const labelY = lp ? lp.top + 11 - MID_Y : obstacleLabelY(ob)
            return (
              <g
                key={ob.id}
                transform={`translate(${x},${MID_Y})`}
                style={{ cursor: 'pointer' }}
                onClick={() => setSelection({ kind: 'obstacle', obstacleId: ob.id })}
              >
                {selection?.kind === 'obstacle' && selection.obstacleId === ob.id && (
                  <circle r="15" fill="none" stroke={EMBER} strokeWidth="2" />
                )}
                {isGate ? (
                  <>
                    <rect x="-16" y="-13" width="5" height="24" fill="#8d8574" stroke="#5f594c" />
                    <rect x="11" y="-13" width="5" height="24" fill="#8d8574" stroke="#5f594c" />
                    <rect x="-19" y="-18" width="38" height="5" rx="2" fill="#75705f" />
                    <text x={labelX} y={labelY} textAnchor="middle" fontSize="10.5" fill="#7a5a12">
                      Gate Keeper
                    </text>
                  </>
                ) : isCrossing ? (
                  <>
                    <path d="M-13 8 L0 -8 L13 8" fill="none" stroke="#33655f" strokeWidth="2.6" />
                    <path d="M-13 15 L0 -1 L13 15" fill="none" stroke="#33655f" strokeWidth="2.6" opacity="0.6" />
                    <text x={labelX} y={labelY} textAnchor="middle" fontSize="10.5" fill="#33655f">
                      Crossing
                    </text>
                  </>
                ) : (
                  <>
                    <OvSprite src={spriteCrag} name="obstacle-crag" cx={0} base={11} h={30} ar={419 / 305} />
                    <text x={labelX} y={labelY} textAnchor="middle" fontSize="10.5" fill={ob.kind === 'overdue' ? '#7a5a12' : '#8c2e1e'}>
                      {ob.kindLabel}
                    </text>
                  </>
                )}
              </g>
            )
          })}

          {/* signals — reported circumstances standing above the line */}
          {signalMarkers.map((m) => {
            const x = xForFraction(m.fraction)
            const color = SIGNAL_COLORS[(m.signal.kind || '').toLowerCase()] ?? '#46617e'
            const title =
              m.signal.title.length > 24 ? `${m.signal.title.slice(0, 23)}…` : m.signal.title
            return (
              <g
                key={m.id}
                transform={`translate(${x},${MID_Y - 44})`}
                style={{ cursor: 'pointer' }}
                onClick={() => setSelection({ kind: 'signal', signalId: m.signal.id })}
              >
                <circle r="15" fill="transparent" />
                {selection?.kind === 'signal' && selection.signalId === m.signal.id && (
                  <circle r="13" fill="none" stroke={EMBER} strokeWidth="2" />
                )}
                <line x1="0" y1="10" x2="0" y2="-8" stroke={color} strokeWidth="2" />
                <path d="M0 -8 L13 -4.5 L0 -1 Z" fill={color} />
                <text y="-14" textAnchor="middle" fontSize="10.5" fontWeight="600" fill={color} style={{ pointerEvents: 'none' }}>
                  {m.kindLabel}
                </text>
                <text y="24" textAnchor="middle" fontSize="10" fill={INK} style={{ pointerEvents: 'none' }}>
                  {title}
                </text>
              </g>
            )
          })}

          {/* capacity — the load the people on this work are carrying */}
          {capacity
            .filter((c) => c.weeklyCapacityHours != null)
            .map((c, i) => {
              const x = X0 + 6 + i * 118
              const label = `${c.committedHours}/${c.weeklyCapacityHours}h`
              return (
                <g
                  key={c.personId}
                  transform={`translate(${x},34)`}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setSelection({ kind: 'capacity', personId: c.personId })}
                >
                  <rect x="-4" y="-13" width="106" height="24" rx="12" fill={c.over ? '#f3d9cf' : '#e7dfc8'} stroke={selection?.kind === 'capacity' && selection.personId === c.personId ? EMBER : c.over ? EMBER : '#9a7b24'} strokeWidth={selection?.kind === 'capacity' && selection.personId === c.personId ? 2.4 : 1.2} />
                  <text x="6" y="4" fontSize="10.5" fontWeight="600" fill={c.over ? '#8c2e1e' : INK} style={{ pointerEvents: 'none' }}>
                    {c.name.split(' ')[0]} · {label}
                    {c.over ? ' · over' : ''}
                  </text>
                </g>
              )
            })}

          {/* start camp + finish banner */}
          <g transform={`translate(${X0},${MID_Y})`} style={{ cursor: 'pointer' }} onClick={() => openEndpoint('start')}>
            {selection?.kind === 'start' && <circle r="16" fill="none" stroke={EMBER} strokeWidth="2" />}
            <OvSprite src={spriteCamp} name="camp" cx={0} base={12} h={36} ar={409 / 359} />
            <text x={startLabel ? startLabel.x - X0 : 0} y={startLabel ? startLabel.top + 11 - MID_Y : 28} textAnchor="middle" fontSize="11" fill={INK}>
              Start · {shortDate(new Date(span.startMs))}
            </text>
          </g>
          <g transform={`translate(${X1},${MID_Y})`} style={{ cursor: 'pointer' }} onClick={() => openEndpoint('finish')}>
            {selection?.kind === 'finish' && <circle r="16" fill="none" stroke={EMBER} strokeWidth="2" />}
            <OvSprite src={spriteFinishBanner} name="finish-banner" cx={0} base={12} h={46} ar={422 / 384} />
            <text x={finishLabel ? finishLabel.x - X1 : 0} y={finishLabel ? finishLabel.top + 11 - MID_Y : 30} textAnchor="middle" fontSize="11" fill={INK}>
              Finish · {shortDate(new Date(span.endMs))}
            </text>
          </g>

          {/* waypoints */}
          {allWaypoints.map(({ w, bandY }) => {
            const f = drag && drag.taskId === w.task.id ? drag.fraction : w.fraction
            const x = xForFraction(f)
            const y = waypointY(bandY, w.slot)
            const labelTier = w.slot % 2 === 0 ? 30 : 46
            const lp = placedLabel(`waypoint:${bandY}:${w.task.id}`)
            // The placement is read against the node's COMMITTED
            // anchor, so the label's offset from its node is
            // constant: at rest x IS the committed anchor and this
            // reads exactly as before; during a drag the label rides
            // the node rigidly at its frozen offset rather than
            // being re-solved against the provisional position.
            const labelX = lp ? lp.x - xForFraction(w.fraction) : 0
            const titleY = lp ? lp.top + 11 - y : labelTier
            const subY = lp ? lp.top + 24 - y : labelTier + 13
            return (
              <g
                key={`${bandY}-${w.task.id}`}
                transform={`translate(${x},${y})`}
                style={{ cursor: w.done ? 'pointer' : 'grab', touchAction: 'none' }}
                onPointerDown={(e) => onWaypointPointerDown(e, w)}
                onPointerMove={(e) => onWaypointPointerMove(e, w)}
                onPointerUp={(e) => onWaypointPointerUp(e, w)}
                onPointerCancel={() => onWaypointPointerCancel(w)}
                onClick={() => {
                  // Non-done waypoints select on pointer-up (drag vs tap is
                  // decided there); done markers never start a drag.
                  if (w.done) openWaypoint(w.task.id)
                }}
              >
                <circle r="17" fill="transparent" />
                {selection?.kind === 'waypoint' && selection.taskId === w.task.id && (
                  <circle r="13.5" fill="none" stroke={EMBER} strokeWidth="2" />
                )}
                {w.done ? (
                  <>
                    <circle r="9" fill="#54683f" stroke="#f1e8d0" strokeWidth="1.6" />
                    <path d="M-4 0 L-1 3 L4 -3" fill="none" stroke="#f1e8d0" strokeWidth="1.8" strokeLinecap="round" />
                  </>
                ) : (
                  <circle r="9" fill={bandY === ROUTE_A_Y ? '#a63d2a' : '#33655f'} stroke="#f1e8d0" strokeWidth="1.6" />
                )}
                <text x={labelX} y={titleY} textAnchor="middle" fontSize="11" fill={INK} style={{ pointerEvents: 'none' }}>
                  {waypointTitle(w)}
                </text>
                <text x={labelX} y={subY} textAnchor="middle" fontSize="10" fill="#6b5a43" style={{ pointerEvents: 'none' }}>
                  {w.done ? 'done' : shortDate(dateAtFraction(span, f))}
                </text>
              </g>
            )
          })}

          {/* holds — review checkpoints recorded in conversation; a tap
              stages one tentatively. Moving or removing a hold is a
              conversational act with Valen, never a surface drag. */}
          {holds.map((h) => {
            const f = fractionForDate(span, h.atMs)
            const x = xForFraction(f)
            const staged = selection?.kind === 'hold' && selection.holdId === h.id
            return (
              <g
                key={h.id}
                transform={`translate(${x},${MID_Y})`}
                style={{ cursor: 'pointer' }}
                onClick={() => setSelection({ kind: 'hold', holdId: h.id })}
              >
                <circle r="17" fill="transparent" />
                {staged && <circle r="15" fill="none" stroke="#a8741a" strokeWidth="2" />}
                <OvSprite src={spriteHoldWaystation} name="hold-waystation" cx={0} base={12} h={38} ar={439 / 281} />
                <text y="30" textAnchor="middle" fontSize="10.5" fontWeight="600" fill="#7a5a12" style={{ pointerEvents: 'none' }}>
                  Hold
                </text>
                <text y="43" textAnchor="middle" fontSize="10" fill="#6b5a43" style={{ pointerEvents: 'none' }}>
                  {shortDate(new Date(h.atMs))}
                </text>
              </g>
            )
          })}

          {/* drag chip — the projected delivery date while stretching a node */}
          {drag && (
            <g transform={`translate(${xForFraction(drag.fraction)},${ROUTE_A_Y - 84})`} pointerEvents="none">
              <rect x="-62" y="-13" width="124" height="24" rx="12" fill="#1c231c" />
              <text y="4" textAnchor="middle" fontSize="11.5" fontWeight="700" fill="#fffaf0">
                {fullDate(dateAtFraction(span, drag.fraction))}
              </text>
            </g>
          )}

          {/* frame */}
          <g fill="none" stroke="#9a7b24" pointerEvents="none">
            <rect x="9" y="9" width="782" height="482" strokeWidth="2" opacity="0.55" />
            <rect x="15" y="15" width="770" height="470" strokeWidth="0.8" opacity="0.4" />
          </g>
          </g>
        </svg>
      </div>

      {/* timeline strip — each step's date between start and finish */}
      <div className="rounded-2xl overflow-hidden border border-[#9a7b24]/50 mt-3">
        <svg viewBox={`0 0 ${MAP_W} 64`} className="w-full block" role="img" aria-label="Timeline of steps between start and finish">
          <rect width={MAP_W} height={64} fill={PARCHMENT} />
          <line
            x1={X0}
            y1={30}
            x2={X1}
            y2={30}
            stroke={INK}
            strokeWidth="1.6"
            strokeDasharray={spanStyle.dasharray}
            opacity={spanStyle.opacity}
          />
          {spanStyle.bracketed && (
            <g data-testid="span-bracket" stroke={INK} strokeWidth="1.6">
              <line x1={X0} y1={24} x2={X0} y2={36} />
              <line x1={X1} y1={24} x2={X1} y2={36} />
            </g>
          )}
          <text x={X0} y={16} fontSize="10.5" fill={INK}>
            {shortDate(new Date(span.startMs))}
          </text>
          <text x={X1} y={16} textAnchor="end" fontSize="10.5" fill={INK}>
            {shortDate(new Date(span.endMs))}
          </text>
          {spanStyle.label && (
            <text
              data-testid="span-standing-label"
              x={MAP_W / 2}
              y={16}
              textAnchor="middle"
              fontSize="10.5"
              fill="#6b5a43"
            >
              {spanStyle.label}
            </text>
          )}
          {stripWaypointLabels(routes.a, span).map((label) => (
            <g key={label.fraction} transform={`translate(${xForFraction(label.fraction)},30)`}>
              <line y1="-6" y2="6" stroke={INK} strokeWidth="1.4" />
              <text y={24} textAnchor="middle" fontSize="9.5" fill="#6b5a43">
                {label.text}
              </text>
            </g>
          ))}
        </svg>
      </div>
    </section>
  )
}
