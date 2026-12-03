/**
 * Cairn mode — dense-garden stacking for the Vision map.
 *
 * Project subtrees (branch + its task flowers + outcome fruit)
 * collapse into a single **cairn** node: a small vertical stack of
 * symbolic stones with a count badge. Nothing is dropped — stones
 * are stacked, not hidden. Any project group with at least two linked
 * members forms a cairn, whatever the garden's size (founder ruling,
 * 2026-11-13 — the earlier total-graph-size gate is gone; small
 * gardens pile too).
 *
 * Urgency ordering reuses the map's existing severity scale
 * (`effectiveConditionSeverity`, 0–3, the same signal that paints stone
 * cracks): the most urgent stone sits on top of each cairn.
 *
 * All functions here are pure (no React) so they can be driven directly
 * in a jsdom/node harness.
 */
import type { Edge, Node, XYPosition } from '@xyflow/react'
import type { ConditionSeverity, MapNodePayload } from './ontology'
import { effectiveConditionSeverity } from './resolveConditionSeverity'
import {
  towerLayoutForMembers,
  type CairnMemberInput,
  type CairnStrandWeights,
  type PortedStone,
} from './cairnTower'
import type { StrandKey } from '../council/colors'

/**
 * Legacy threshold constants, retained for call-site compatibility.
 * They no longer gate anything: since the founder's 2026-11-13 ruling
 * every project group with ≥2 linked members forms a cairn regardless
 * of garden size. Callers still pass one to say "cairn mode on" (and
 * omit it to say "off"); the value itself is not consulted.
 */
export const CAIRN_NARROW_THRESHOLD = 40
export const CAIRN_WIDE_THRESHOLD = 80
/**
 * Hold ladder, tier 1 (founder gesture revision, 2026-11-13): a still
 * hold of this long on a node ARMS DRAG for it — moving from there drags
 * the stone. This is also the mouse hold dwell: a mouse hold commits its
 * toggle action on release, as it always has.
 */
export const CAIRN_LONG_PRESS_MS = 450
/**
 * Hold ladder, tier 2: keep holding the same still press to here (from
 * press start) and the cairn/stack toggles — fan out, stack back, or
 * (un)stack the initiative. Once it fires, the press is spent.
 */
export const CAIRN_HOLD_TOGGLE_MS = 1100
/** Two taps on the same node within this window read as a double-tap. */
export const MAP_DOUBLE_TAP_MS = 350

const CONDITION_ACTIVITY_WEIGHT: Record<ConditionSeverity, number> = {
  0: 1,
  1: 0.65,
  2: 0.4,
  3: 0.28,
}

/**
 * Per-stone activity score (growth, water, condition, pulse) — the
 * cairn ordering signal. Moved here verbatim from the retired
 * `nesting.ts` (Visual Convergence dormant-machinery removal,
 * 2026-12-02): this module was its only live consumer.
 */
export function activityScore(d: MapNodePayload): number {
  const g =
    d.growth === 'fruiting'
      ? 1
      : d.growth === 'growing'
        ? 0.78
        : d.growth === 'germinating'
          ? 0.56
          : d.growth === 'decaying'
            ? 0.35
            : d.growth === 'dormant'
              ? 0.28
              : 0.18
  const w = d.water_level === 'high' ? 0.9 : d.water_level === 'medium' ? 0.6 : 0.3
  const c = CONDITION_ACTIVITY_WEIGHT[effectiveConditionSeverity(d)]
  const pulse = d.fertilizer_pulse ? 0.12 : 0
  return g * 0.5 + w * 0.28 + c * 0.22 + pulse
}

export type CairnEntry = {
  cairnId: string
  projectId: string
  projectTitle: string
  /** The collapsed cairn node (re-added on collapse). */
  cairnNode: Node<MapNodePayload>
  /** tree → cairn edge (re-added on collapse). */
  treeCairnEdge: Edge | null
  /** Member stones, most urgent first, at their original layout positions. */
  memberNodes: Node<MapNodePayload>[]
  /** Internal edges + the original tree → branch edge (restored on expand). */
  memberEdges: Edge[]
  /** Branch position at build time — fan-out is relative to this. */
  branchPosition: { x: number; y: number }
}

export type CairnIndex = Record<string, CairnEntry>

export type CairnModeResult = {
  nodes: Node<MapNodePayload>[]
  edges: Edge[]
  /** Individual stone count before stacking (for the honest notice). */
  totalStones: number
  cairnCount: number
  cairned: boolean
  cairnIndex: CairnIndex
}

function projectIdOf(node: Node<MapNodePayload>): string | null {
  const d = node.data as MapNodePayload
  if (d.kind === 'branch') return d.ref.veType === 'project' ? d.ref.id : null
  if (d.kind === 'flower') {
    const pid = d.ref.projectId
    return typeof pid === 'string' && pid ? pid : null
  }
  if (d.kind === 'fruit') return d.parentRef?.veType === 'project' ? d.parentRef.id : null
  return null
}

function urgencyRank(node: Node<MapNodePayload>): number {
  const d = node.data as MapNodePayload
  return effectiveConditionSeverity(d) * 100 + (d.fertilizer_pulse ? 50 : 0)
}

function compareUrgencyDesc(a: Node<MapNodePayload>, b: Node<MapNodePayload>): number {
  const r = urgencyRank(b) - urgencyRank(a)
  if (r !== 0) return r
  return a.id < b.id ? -1 : a.id > b.id ? 1 : 0
}

export type CairnPreviewStone = {
  growth: MapNodePayload['growth']
  kind: MapNodePayload['kind']
  severity: number
  pulse: boolean
}

/**
 * The cairn's real members, in the payload shape the ported tower
 * layout consumes (cairnTower.ts). Placement is historical: `id` is
 * the member node's own id (its permanent identity), `createdAt` its
 * entity arrival time threaded from the projection
 * (`entity_created_at`), `activity` April's score (vitality — current,
 * never an ordering input for placement). The member whose node id is
 * `parentNodeId` — the project's own branch stone — is flagged as the
 * pile's parent, so the layout seats it at the base (founder ruling,
 * 2026-11-13: the parent nests with the rest of its project).
 */
export function cairnMembersOf(
  memberNodes: Node<MapNodePayload>[],
  parentNodeId?: string,
): CairnMemberInput[] {
  return memberNodes.map((m) => {
    const d = m.data as MapNodePayload
    const created = (d as { entity_created_at?: unknown }).entity_created_at
    return {
      id: m.id,
      kind: d.kind,
      activity: activityScore(d),
      createdAt: typeof created === 'string' && created ? created : null,
      growth: d.growth,
      weights: strandWeightsOf(d),
      ...(parentNodeId && m.id === parentNodeId ? { parent: true } : {}),
    }
  })
}

/**
 * The member's strand weight vector off its node payload
 * (`entity_strand_weights`, threaded from the projection), shape-checked
 * at this boundary: a plain object whose values are finite numbers.
 * Anything else — absent, null, malformed — is unweighed (null), never
 * a zero vector: unknown is honest.
 */
const STRAND_KEYS: ReadonlySet<string> = new Set([
  'word',
  'number',
  'image',
  'sound',
  'body',
  'people',
  'self',
])

function strandWeightsOf(d: MapNodePayload): CairnStrandWeights | null {
  const raw = (d as { entity_strand_weights?: unknown }).entity_strand_weights
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const out: CairnStrandWeights = {}
  for (const [k, v] of Object.entries(raw as Record<string, unknown>)) {
    if (STRAND_KEYS.has(k) && typeof v === 'number' && Number.isFinite(v)) {
      out[k as StrandKey] = v
    }
  }
  return Object.keys(out).length ? out : null
}

/**
 * Collapse project subtrees into cairns. Every project group with at
 * least two linked members forms a cairn, whatever the total garden
 * size (founder ruling, 2026-11-13 — the graph-size gate is gone).
 * Trees, seeds and landmarks always stay individual. The `threshold`
 * parameter is retained for call-site compatibility only — callers
 * pass one to request cairn mode; its value no longer gates grouping.
 */
export function applyCairnMode(
  nodes: Node<MapNodePayload>[],
  edges: Edge[],
  threshold: number,
): CairnModeResult {
  void threshold
  const totalStones = nodes.length

  const branches = new Map<string, Node<MapNodePayload>>()
  const membersByProject = new Map<string, Node<MapNodePayload>[]>()
  const singles: Node<MapNodePayload>[] = []
  for (const n of nodes) {
    const kind = (n.data as MapNodePayload).kind
    const pid = projectIdOf(n)
    if ((kind === 'branch' || kind === 'flower' || kind === 'fruit') && pid) {
      if (kind === 'branch') branches.set(pid, n)
      const list = membersByProject.get(pid) ?? []
      list.push(n)
      membersByProject.set(pid, list)
    } else {
      singles.push(n)
    }
  }

  const edgeByTarget = new Map<string, Edge[]>()
  for (const e of edges) {
    const list = edgeByTarget.get(e.target) ?? []
    list.push(e)
    edgeByTarget.set(e.target, list)
  }

  const cairnedMemberIds = new Set<string>()
  const cairnNodes: Node<MapNodePayload>[] = []
  const cairnIndex: CairnIndex = {}
  const treeCairnEdges: Edge[] = []

  for (const [pid, branch] of branches) {
    const rest = (membersByProject.get(pid) ?? []).filter((m) => m.id !== branch.id)
    const all = [branch, ...rest]
    // A lone stone is not a cairn — leave it individual.
    if (all.length < 2) {
      singles.push(...all)
      continue
    }
    const ranked = [...all].sort(compareUrgencyDesc)
    const bd = branch.data as MapNodePayload
    const topSeverity = effectiveConditionSeverity(ranked[0]!.data as MapNodePayload)
    const cairnId = `cairn-${pid}`
    const preview: CairnPreviewStone[] = ranked.slice(0, 4).map((m) => {
      const d = m.data as MapNodePayload
      return {
        growth: d.growth,
        kind: d.kind,
        severity: effectiveConditionSeverity(d),
        pulse: !!d.fertilizer_pulse,
      }
    })
    const cairnNode: Node<MapNodePayload> = {
      ...branch,
      id: cairnId,
      type: 'cairn',
      position: { ...branch.position },
      data: {
        ...bd,
        kind: 'cairn',
        label: bd.label || 'Project',
        subtitle: `${all.length} stones`,
        condition_severity: topSeverity,
        summaryLines: [
          `${all.length} stones stacked — double-tap or hold longer to fan them out.`,
          ...bd.summaryLines.slice(0, 2),
        ],
        fertilizer_pulse: ranked.some((m) => !!((m.data as MapNodePayload).fertilizer_pulse)),
        cairnProjectId: pid,
        cairnCount: all.length,
        cairnPreview: preview,
        cairnMembers: cairnMembersOf(all, branch.id),
      },
    }

    const memberIdSet = new Set(all.map((m) => m.id))
    for (const m of all) cairnedMemberIds.add(m.id)
    const memberEdges: Edge[] = []
    for (const e of edges) {
      if (memberIdSet.has(e.source) && memberIdSet.has(e.target)) memberEdges.push(e)
    }
    // The tree → branch structural edge belongs to the cairn; it becomes tree → cairn.
    const treeEdge = (edgeByTarget.get(branch.id) ?? []).find((e) => !memberIdSet.has(e.source)) ?? null
    if (treeEdge) memberEdges.push(treeEdge)
    const treeCairnEdge: Edge | null = treeEdge
      ? { ...treeEdge, id: `e-${treeEdge.source}-${cairnId}`, target: cairnId }
      : null
    if (treeCairnEdge) treeCairnEdges.push(treeCairnEdge)

    cairnNodes.push(cairnNode)
    cairnIndex[cairnId] = {
      cairnId,
      projectId: pid,
      projectTitle: bd.label || 'Project',
      cairnNode,
      treeCairnEdge,
      memberNodes: ranked,
      memberEdges,
      branchPosition: { ...branch.position },
    }
  }

  // Members whose project had no branch (shouldn't happen) stay individual.
  for (const [pid, list] of membersByProject) {
    if (!branches.has(pid)) singles.push(...list)
  }

  const keptEdges = edges.filter((e) => !cairnedMemberIds.has(e.source) && !cairnedMemberIds.has(e.target))
  return {
    nodes: [...singles, ...cairnNodes],
    edges: [...keptEdges, ...treeCairnEdges],
    totalStones,
    cairnCount: cairnNodes.length,
    cairned: cairnNodes.length > 0,
    cairnIndex,
  }
}

/**
 * Expand a cairn: members fan out around the anchor (the cairn's current
 * position), keeping their relative layout offsets. Members are tagged
 * `expandedFromCairn` so the view can tell a fanned member from a free
 * stone: a longer hold on a member stacks the cairn back, a double-tap
 * on a member opens that stone's data (the stone sheet also offers
 * "Stack back into cairn"), and drag positions are tracked per-cairn
 * while the fan is open.
 *
 * Fanned members keep their painted form (founder ruling, 2026-11-13):
 * each member node carries its `fannedStone` — the very PortedStone the
 * pile's own tower layout assigned it (same pure layout, same inputs:
 * member-id-keyed, so the sprite a member wears fanned out is the
 * sprite it wears in the pile) — and the node renderer paints that
 * sprite over the member's label block instead of restoring the old
 * symbolic stone. Members past the layout's render cap have no stone
 * in the pile; they carry no `fannedStone` and keep the symbolic form.
 */
export function expandCairn(
  nodes: Node<MapNodePayload>[],
  edges: Edge[],
  entry: CairnEntry,
  anchor: { x: number; y: number },
): { nodes: Node<MapNodePayload>[]; edges: Edge[] } {
  const dx = anchor.x - entry.branchPosition.x
  const dy = anchor.y - entry.branchPosition.y
  /* The pile's own member list, exactly as the cairn node renders it —
     so the layout computed here is the pile's layout, not a re-derivation
     that could drift on member ordering. Entries built before member
     threading fall back to deriving members from the member nodes. */
  const stored = (entry.cairnNode.data as { cairnMembers?: unknown }).cairnMembers
  const branchId = entry.memberNodes.find((m) => (m.data as MapNodePayload).kind === 'branch')?.id
  const members =
    Array.isArray(stored) && stored.length
      ? (stored as CairnMemberInput[])
      : cairnMembersOf(entry.memberNodes, branchId)
  const layout = towerLayoutForMembers(entry.cairnId, members)
  const stoneByMemberId = new Map<string, PortedStone>()
  for (const s of layout.stones) {
    if (s.role === 'column' && s.memberId) stoneByMemberId.set(s.memberId, s)
  }
  const nextNodes = nodes.filter((n) => n.id !== entry.cairnId)
  for (const m of entry.memberNodes) {
    const fannedStone = stoneByMemberId.get(m.id)
    nextNodes.push({
      ...m,
      position: { x: m.position.x + dx, y: m.position.y + dy },
      data: {
        ...(m.data as object),
        expandedFromCairn: entry.cairnId,
        ...(fannedStone ? { fannedStone } : {}),
      } as MapNodePayload,
    })
  }
  const nextEdges = edges.filter((e) => e.source !== entry.cairnId && e.target !== entry.cairnId)
  nextEdges.push(...entry.memberEdges)
  return { nodes: nextNodes, edges: nextEdges }
}

/**
 * The painted form of a stone standing alone (founder acceptance
 * round 2, 2026-11-14): unstacked, a tree fell back to the legacy
 * SymbolicStone oval — the only unpainted object left in a painted
 * garden — because `fannedStone` is threaded only onto fanned cairn
 * members, and a tree is never one. This synthesis gives a lone stone
 * its painted form from the pile machinery itself: a one-member tower
 * (cairnMembersOf → towerLayoutForMembers), the member's own column
 * stone. Pure.
 *
 * Who paints:
 * - A tree ALWAYS paints. Its tint is the neutral wash (initiatives
 *   carry no weights — form changes, colour doesn't). The layout seed
 *   is the tree's own node id, the same seed its garden stack uses, so
 *   the stone it wears alone is drawn from the same hand as in the
 *   pile.
 * - A branch/flower paints when it HAS effective strand weights
 *   (stated, or conversation colour) — the pile seed (`cairn-<project
 *   id>`) keeps its sprite and tint jitter keyed exactly as in its
 *   project's pile. With no weights it returns null and the caller
 *   keeps today's symbolic oval + hash wash, unchanged.
 * - Every other kind (seed, landmark, fruit, cairn) returns null:
 *   person/asset landmarks keep their ovals by design, and fruit is
 *   not a weighable entity.
 */
export function paintedSingleStoneFor(node: Node<MapNodePayload>): PortedStone | null {
  const d = node.data as MapNodePayload
  if (d.kind !== 'tree' && d.kind !== 'branch' && d.kind !== 'flower') return null
  if (d.kind !== 'tree' && !strandWeightsOf(d)) return null
  const pid = projectIdOf(node)
  const seed = d.kind === 'tree' ? node.id : pid ? `cairn-${pid}` : node.id
  const members = cairnMembersOf([node], d.kind === 'flower' ? undefined : node.id)
  const layout = towerLayoutForMembers(seed, members)
  return layout.stones.find((s) => s.role === 'column' && s.memberId === node.id) ?? null
}

/**
 * Collapse expanded members back into their cairn, placed at the anchor
 * (the branch stone's current position, so the cairn follows a drag).
 */
export function collapseCairn(
  nodes: Node<MapNodePayload>[],
  edges: Edge[],
  entry: CairnEntry,
  anchor: { x: number; y: number },
): { nodes: Node<MapNodePayload>[]; edges: Edge[] } {
  const memberIds = new Set(entry.memberNodes.map((m) => m.id))
  const memberEdgeIds = new Set(entry.memberEdges.map((e) => e.id))
  return {
    nodes: [
      ...nodes.filter((n) => !memberIds.has(n.id)),
      { ...entry.cairnNode, position: { ...anchor } },
    ],
    edges: [
      ...edges.filter((e) => !memberEdgeIds.has(e.id)),
      ...(entry.treeCairnEdge ? [entry.treeCairnEdge] : []),
    ],
  }
}

type ExpandedTag = { expandedFromCairn?: string }
function expandedTagOf(n: Node<MapNodePayload>): ExpandedTag {
  return (n.data ?? {}) as ExpandedTag
}

/**
 * Collapse anchor for one cairn: the branch stone's current position, so the
 * cairn reappears where its branch sits now (following drags). Null when the
 * branch member isn't on screen — the caller keeps the last stored anchor.
 * This is the single-collapse restore path; collapse-all reuses it per cairn.
 */
export function branchAnchorForCairn(
  nodes: Node<MapNodePayload>[],
  cairnId: string,
): { x: number; y: number } | null {
  const branch = nodes.find(
    (n) => expandedTagOf(n).expandedFromCairn === cairnId && n.data.kind === 'branch',
  )
  return branch ? { ...branch.position } : null
}

export type StoneLongPressTarget =
  | { action: 'collapseCairn'; cairnId: string }
  | { action: 'toggleGardenStack'; treeId: string }
  | { action: 'none' }

/**
 * What the LONGER hold — tier 2 of the hold ladder — on a stone toggles
 * (founder gesture revision, 2026-11-13). The ladder's first tier only
 * arms drag; it toggles nothing. Keep holding the same still press: a
 * member of an already-fanned cairn stacks its cairn back (the sheet's
 * "Stack back into cairn" is the same action, explicitly); an initiative
 * (tree) stone toggles that initiative's garden stack — its children as
 * the pile on its stone vs the full subtree. A plain stone toggles
 * nothing: opening it is the double-tap's job, and a tap still selects.
 */
export function longPressTargetFor(
  kind: MapNodePayload['kind'],
  expandedFromCairn: string | null,
  nodeId: string,
): StoneLongPressTarget {
  if (expandedFromCairn) return { action: 'collapseCairn', cairnId: expandedFromCairn }
  if (kind === 'tree') return { action: 'toggleGardenStack', treeId: nodeId }
  return { action: 'none' }
}

export type DoubleTapTarget =
  | { action: 'fanOutCairn'; cairnId: string }
  | { action: 'unstackGardenStack'; treeId: string }
  | { action: 'openStoneData'; nodeId: string }
  | { action: 'none' }

/**
 * What a double-tap on a node opens (founder gesture revision,
 * 2026-11-13 — the double-tap took over "open" from the retired
 * double-tap zoom): a cairn fans out; a garden stack (the pile node
 * standing on its initiative's stone) unstacks; any other stone opens
 * its data sheet — the same selection a tap produces. Containers and
 * unknown node types have no double-tap action: their tap behavior
 * stands alone.
 */
export function doubleTapTargetFor(
  nodeId: string,
  nodeType: string | undefined,
  data: unknown,
): DoubleTapTarget {
  if (nodeType === 'cairn') {
    return isGardenStackData(data)
      ? { action: 'unstackGardenStack', treeId: nodeId }
      : { action: 'fanOutCairn', cairnId: nodeId }
  }
  if (nodeType === 'entityMap') return { action: 'openStoneData', nodeId }
  return { action: 'none' }
}

/**
 * A stacked initiative is ONE object (Joshua, 2026-10-22): the pile sits
 * ON its parent stone — the merged node carries the tree's own id,
 * position, and edges, flagged `gardenStack` in its data — never a second
 * node floating beside the parent. This predicate is how renderers and
 * the toggle handler recognize that merged object.
 */
export function isGardenStackData(data: unknown): boolean {
  return (
    !!data &&
    typeof data === 'object' &&
    (data as { gardenStack?: unknown }).gardenStack === true
  )
}

/**
 * An initiative's descendant cairn ids: BFS over OUTGOING edges from the
 * tree, collecting cairn nodes only — traversal stops at non-cairn nodes
 * (landmarks, lone stones, seeds stay visible as reference points).
 * Pure.
 */
export function subtreeCairnIds(
  treeId: string,
  nodes: Node<MapNodePayload>[],
  edges: Edge[],
): string[] {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const outgoing = new Map<string, Edge[]>()
  for (const e of edges) {
    const list = outgoing.get(e.source)
    if (list) list.push(e)
    else outgoing.set(e.source, [e])
  }
  const seen = new Set<string>([treeId])
  const found: string[] = []
  const queue: string[] = [treeId]
  while (queue.length > 0) {
    const cur = queue.shift()!
    for (const e of outgoing.get(cur) ?? []) {
      const nid = e.target
      if (seen.has(nid)) continue
      seen.add(nid)
      const n = byId.get(nid)
      if (!n) continue
      if ((n.data as MapNodePayload).kind === 'cairn') {
        found.push(nid)
        // Cairns are leaves in the base graph (members live in the cairn
        // index) — do not traverse beyond them.
      }
      // Non-cairn nodes: stop here, neither collected nor traversed.
    }
  }
  return found
}

/** Node kinds that are CHILDREN of an initiative on the map: a project
 *  branch and the tasks (flowers) / outcomes (fruit) beneath it, plus
 *  the cairns those subtrees pile into. Seeds (the initiative's origin),
 *  landmarks (reference points) and other trees are NOT children — they
 *  stay visible beside a stacked initiative. */
const STACK_CHILD_KINDS: ReadonlySet<string> = new Set(['branch', 'flower', 'fruit', 'cairn'])

/**
 * An initiative's descendant CHILD node ids (parents + loose rule,
 * founder 2026-11-24/25): BFS over outgoing edges from the tree,
 * collecting branch/flower/fruit/cairn nodes and traversing through
 * branches (a project's tasks/outcomes sit one level below it).
 * Unlike `subtreeCairnIds`, this also collects LONE children — a
 * project with no tasks never piles into a cairn, so a cairns-only
 * sweep left it standing flat beside its parent's stack in the
 * default (nested) view. Traversal stops at non-child kinds: seeds,
 * landmarks and trees are neither collected nor traversed. Pure.
 */
export function subtreeChildNodeIds(
  treeId: string,
  nodes: Node<MapNodePayload>[],
  edges: Edge[],
): string[] {
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const outgoing = new Map<string, Edge[]>()
  for (const e of edges) {
    const list = outgoing.get(e.source)
    if (list) list.push(e)
    else outgoing.set(e.source, [e])
  }
  const seen = new Set<string>([treeId])
  const found: string[] = []
  const queue: string[] = [treeId]
  while (queue.length > 0) {
    const cur = queue.shift()!
    for (const e of outgoing.get(cur) ?? []) {
      const nid = e.target
      if (seen.has(nid)) continue
      seen.add(nid)
      const n = byId.get(nid)
      if (!n) continue
      const kind = (n.data as MapNodePayload).kind
      if (!STACK_CHILD_KINDS.has(kind)) continue
      found.push(nid)
      // Cairns are leaves in the base graph (their members live in the
      // cairn index); branches carry their flowers/fruit one level down.
      if (kind === 'branch') queue.push(nid)
    }
  }
  return found
}

function cairnStoneCount(n: Node<MapNodePayload>): number {
  const c = (n.data as { cairnCount?: unknown }).cairnCount
  return typeof c === 'number' && Number.isFinite(c) ? c : 0
}

/**
 * Build one initiative's garden-stack node: the pile sits ON the parent
 * stone as a single object — the returned node carries the tree's own id
 * and position (its edges follow automatically), flagged `gardenStack`.
 * Pure — the hidden cairns' positions stay in state untouched, so
 * unstacking restores them exactly where they were. The node's `ref`
 * points at its own initiative, so tapping it opens that initiative's
 * briefing sheet (`stone:initiative:{id}`), and its preview carries the
 * subtree's most urgent stones (most urgent on top, like project cairns).
 *
 * The tree itself is a MEMBER of the stack's pile (founder ruling,
 * 2026-11-13: the main stone nests with the rest of its project) — the
 * first member, flagged parent, so the layout seats it at the base.
 * The subtree cairns' own branch members keep their membership but not
 * their parent flag: in the stack, only the tree is parent. The stone
 * count includes the tree's own stone.
 */
export function buildGardenStackNode(
  tree: Node<MapNodePayload>,
  subtreeCairns: Node<MapNodePayload>[],
  /** Lone child stones that never piled into a cairn (e.g. a project
   *  with no tasks yet). They nest into the stack as themselves —
   *  counted, previewed and membered like cairn members — so the
   *  default view shows parents + loose only (founder, 2026-11-24). */
  extraChildNodes: Node<MapNodePayload>[] = [],
): Node<MapNodePayload> {
  const treeData = tree.data as MapNodePayload
  const previews: CairnPreviewStone[] = []
  for (const x of extraChildNodes) {
    const d = x.data as MapNodePayload
    previews.push({
      growth: d.growth,
      kind: d.kind,
      severity: effectiveConditionSeverity(d),
      pulse: !!d.fertilizer_pulse,
    })
  }
  for (const c of subtreeCairns) {
    const cp = (c.data as { cairnPreview?: unknown }).cairnPreview
    if (Array.isArray(cp)) {
      for (const p of cp) {
        const s = p as Partial<CairnPreviewStone>
        previews.push({
          growth: (s.growth ?? 'dormant') as CairnPreviewStone['growth'],
          kind: (s.kind ?? 'branch') as CairnPreviewStone['kind'],
          severity: typeof s.severity === 'number' ? s.severity : 0,
          pulse: !!s.pulse,
        })
      }
    }
  }
  previews.sort((a, b) => b.severity - a.severity)
  // +1: the tree's own stone is a member of the pile now, and is counted.
  // Lone children count one stone each — themselves.
  const totalStones =
    subtreeCairns.reduce((t, c) => t + cairnStoneCount(c), 0) + extraChildNodes.length + 1
  /* The stack's pile is built from the tree itself plus the subtree
     cairns' real members where the cairn-mode pass provided them.
     Aggregates that predate member threading (fixtures, sample graphs)
     fall back to synthetic members keyed by the cairn id — order within
     the aggregate is then preview order, disclosed in the port PR. */
  const treeCreated = (treeData as { entity_created_at?: unknown }).entity_created_at
  const stackMembers: CairnMemberInput[] = [
    {
      id: tree.id,
      kind: 'tree',
      activity: activityScore(treeData),
      createdAt: typeof treeCreated === 'string' && treeCreated ? treeCreated : null,
      growth: treeData.growth,
      weights: strandWeightsOf(treeData),
      parent: true,
    },
  ]
  for (const c of subtreeCairns) {
    const cm = (c.data as { cairnMembers?: unknown }).cairnMembers
    if (Array.isArray(cm) && cm.length) {
      for (const m of cm as CairnMemberInput[]) {
        // A branch is the parent of its own project's pile, never of
        // the stack — strip the flag so the tree is the stack's only
        // parent.
        const { parent: _parentFlag, ...rest } = m
        stackMembers.push(rest)
      }
    } else {
      const count = cairnStoneCount(c)
      const cp = (c.data as { cairnPreview?: unknown }).cairnPreview
      const cpArr = Array.isArray(cp) ? (cp as CairnPreviewStone[]) : []
      for (let i = 0; i < count; i++) {
        stackMembers.push({
          id: `${c.id}:stack:${i}`,
          kind: cpArr[i]?.kind ?? 'branch',
          activity: 0.5,
          createdAt: null,
          growth: cpArr[i]?.growth ?? 'dormant',
        })
      }
    }
  }
  for (const m of cairnMembersOf(extraChildNodes)) {
    // A lone branch is the parent of its own (empty) project pile,
    // never of the stack — same parent-flag strip as cairn members.
    const { parent: _loneParentFlag, ...rest } = m
    stackMembers.push(rest)
  }
  let maxSeverity: ConditionSeverity = 0
  let anyPulse = false
  for (const c of [...subtreeCairns, ...extraChildNodes]) {
    const s = effectiveConditionSeverity(c.data as MapNodePayload)
    if (s > maxSeverity) maxSeverity = s
    if ((c.data as MapNodePayload).fertilizer_pulse) anyPulse = true
  }
  return {
    id: tree.id,
    type: 'cairn',
    position: { ...tree.position },
    data: {
      ...treeData,
      kind: 'cairn',
      gardenStack: true,
      label: treeData.label?.trim() || 'Stacked initiative',
      subtitle: `${totalStones} stones`,
      condition_severity: maxSeverity,
      summaryLines: [
        `${totalStones} stones stacked — double-tap or hold longer to unstack.`,
        ...((treeData.summaryLines ?? []).slice(0, 2)),
      ],
      fertilizer_pulse: anyPulse,
      cairnProjectId: null,
      cairnCount: totalStones,
      cairnPreview: previews.slice(0, 4),
      cairnMembers: stackMembers,
      ref: treeData.ref,
    },
  }
}

/**
 * The stacked set the map opens with (founder ruling, 2026-11-13):
 * every initiative starts stacked — its garden sits as the pile on its
 * own stone, the tree nested at the pile's base — and the long-hold
 * toggle unstacks/restacks per initiative from there. Pure: the view
 * seeds its stacked state from this on load.
 */
export function defaultStackedTreeIds(nodes: Node<MapNodePayload>[]): Set<string> {
  const ids = new Set<string>()
  for (const n of nodes) {
    if ((n.data as MapNodePayload).kind === 'tree') ids.add(n.id)
  }
  return ids
}

/**
 * Per-initiative stack transform. For each stacked tree: its descendant
 * child stones — its cairns AND any lone children that never piled
 * (a taskless project and its kin) — are hidden, not moved, and the tree
 * node itself is replaced by its garden-stack node: the pile sitting on
 * the parent stone as one object, keeping the tree's id, position, and
 * edges. Seeds, landmarks and other trees are not children and stay
 * visible. Unstacked initiatives pass through untouched. Trees with no
 * descendant children at all are a no-op (no empty pile).
 *
 * Pure — the view memoizes this, so hidden cairns' positions and the
 * expanded-cairn set survive the round trip untouched.
 */
export function applyGardenStack(
  nodes: Node<MapNodePayload>[],
  edges: Edge[],
  stackedTreeIds: ReadonlySet<string>,
): {
  nodes: Node<MapNodePayload>[]
  edges: Edge[]
  hiddenCairnIds: Set<string>
  /** Child stones hidden by the stacks that were never cairns (lone
   *  projects and their kin) — the parents + loose default's other half. */
  hiddenChildNodeIds: Set<string>
} {
  const hiddenCairnIds = new Set<string>()
  const hiddenChildNodeIds = new Set<string>()
  if (stackedTreeIds.size === 0) return { nodes, edges, hiddenCairnIds, hiddenChildNodeIds }
  const byId = new Map(nodes.map((n) => [n.id, n]))
  // Work on a shrinking set so a cairn is never claimed by two trees.
  let liveNodes = [...nodes]
  let liveEdges = [...edges]
  const stacks: Node<MapNodePayload>[] = []
  for (const treeId of stackedTreeIds) {
    const tree = byId.get(treeId)
    if (!tree || (tree.data as MapNodePayload).kind !== 'tree') continue
    const childIds = subtreeChildNodeIds(treeId, liveNodes, liveEdges)
    if (childIds.length === 0) continue
    const cairnIdSet = new Set(subtreeCairnIds(treeId, liveNodes, liveEdges))
    const cairnNodes: Node<MapNodePayload>[] = []
    const extraChildNodes: Node<MapNodePayload>[] = []
    for (const id of childIds) {
      const n = liveNodes.find((nn) => nn.id === id)
      if (!n) continue
      if (cairnIdSet.has(id)) cairnNodes.push(n)
      else extraChildNodes.push(n)
    }
    const hidden = new Set(childIds)
    for (const n of cairnNodes) hiddenCairnIds.add(n.id)
    for (const n of extraChildNodes) hiddenChildNodeIds.add(n.id)
    liveNodes = liveNodes.filter((n) => !hidden.has(n.id))
    liveEdges = liveEdges.filter((e) => !hidden.has(e.source) && !hidden.has(e.target))
    // The parent stone is replaced by its stack — one object, not two.
    // Its edges reference the tree id, which the stack node keeps, so
    // they stay attached without rewriting.
    liveNodes = liveNodes.filter((n) => n.id !== treeId)
    stacks.push(buildGardenStackNode(tree, cairnNodes, extraChildNodes))
  }
  return { nodes: [...liveNodes, ...stacks], edges: liveEdges, hiddenCairnIds, hiddenChildNodeIds }
}

/**
 * Apply session drag positions after layout computation. Expanded cairn
 * members keep their fan-out positions unless the user dragged them this
 * session — then the dragged spot wins. Persisted/session position
 * overrides are deliberately NOT applied to expanded members: they would
 * yank stones to stale full-garden spots. Everything else takes the
 * override when present.
 *
 * Pure: the view calls this on the display graph before handing nodes to
 * React Flow, so a dragged member survives graph rebuilds instead of
 * snapping back to its fan-out position.
 */
export function applyDragPositions<T extends Node>(
  nodes: T[],
  expandedMemberIds: ReadonlySet<string>,
  memberDragPositions: Record<string, XYPosition>,
  positionOverrides: Record<string, XYPosition>,
): T[] {
  return nodes.map((n) => {
    const drag = expandedMemberIds.has(n.id) ? memberDragPositions[n.id] : positionOverrides[n.id]
    return drag ? { ...n, position: { ...drag } } : n
  })
}

/**
 * Drop session drag overrides for the given member ids — used when their
 * cairn collapses, so the next fan-out starts from the clean radial layout
 * instead of stale dragged spots. Returns the input unchanged when there
 * is nothing to drop.
 */
export function dropDragPositions(
  prev: Record<string, XYPosition>,
  memberIds: Iterable<string>,
): Record<string, XYPosition> {
  let changed = false
  const next: Record<string, XYPosition> = { ...prev }
  for (const id of memberIds) {
    if (id in next) {
      delete next[id]
      changed = true
    }
  }
  return changed ? next : prev
}
