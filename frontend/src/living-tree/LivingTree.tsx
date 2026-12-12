/**
 * Living Tree — the home view. A functional family tree: the user at the
 * center of a braided trunk, the 7 strands rooting below, and the 7 council
 * archetypes branching above.
 *
 * Branches are archetypes, not marketplace listings: Mentor, Champion,
 * Guardian, Maverick, Ambassador, Conductor, and the Skeptic. Each branch's
 * thickness is that archetype's training depth. Tapping a branch opens its
 * character panel — strand blend, twigs — with marketplace
 * rental info one section deeper. Commerce lives in the panel, never on the
 * tree itself.
 *
 * Ported from the vanilla-JS/SVG prototype (treev3): golden-ratio layout
 * (each level shrinks length/width/spread by φ), leaf-count-weighted angular
 * sectors, a force-relaxation pass pulling toward φ anchors, an N-strand
 * braided trunk with analytically computed over-under weave, tap-to-bloom
 * nesting with +N buds, and solid-background label pills in a top SVG layer
 * so branch lines never cross text.
 *
 * Honest seed state: the 7 archetypes at 0 depth, no twigs, no rentals, no
 * dollar amounts. Training begins via "Upload source materials".
 *
 * Rendering robustness: node positions live in React state (not a mutated
 * ref), and the initial state is the fully laid-out tree — so the SVG has
 * content on the very first paint, with no dependency on the animation loop
 * to populate it. Critical SVG sizing is inline so the graphic cannot
 * collapse even if the <style> block is ever stripped.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { BRAID_ORDER, STRANDS, designStrandKeyForTaxonomy, resolveStrandLogo, strandColor, type DesignStrandKey, type StrandKey } from './strands'
import {
  STOCK_ARCHETYPE_FALLBACK,
  dominantStrandKey,
  fetchArchetypeStatus,
  fetchKeystoneAttention,
  fetchTreePanels,
  invitationIndicatorLabel,
  treePanelMeta,
  treePanelThreads,
  type ArchetypeStatus,
  type KeystoneAttention,
  type KeystoneAttentionReason,
  type TreePanelThread,
} from './archetypes'
import { INVITATIONS_CHANGED_EVENT } from '../chat/InvitationList'
import { warmAllSeatWorlds } from '../warmAllSeats'
import { DraftStoreProvider } from '../chat/draftStore'
import StrandPanel from '../chat/StrandPanel'
import { isRevealed, resolveSeatFace, resolveSeatLogo, resolveSeatPanel, type SeatFaceSource } from './seatFaces'
import { TREE_DEFAULT_COLOR, TREE_DEFAULT_RGB, USER_WEAVE_COLOR, voiceColor } from '../council/colors'
import { NodeSheet } from '../tree/NodeSheet'
import { YouEchoPanel } from './YouEchoPanel'
import { MeetingView } from './MeetingView'
import { LivingSkyScene, type SkyBadge, type SkyTapTarget } from './LivingSkyScene'
import { useSkyPrefs, type SkyPrefs } from './skyPrefs'

/* ------------------------------------------------------------------ */
/* Tree-as-organism: node sheets (phase 1)                             */
/* ------------------------------------------------------------------ */

/**
 * A tree node that can open a sheet: the central you, or a council seat
 * branch. Strand roots keep their inline narrative panels (for now).
 */
export type TreeNodeRef =
  | { kind: 'you' }
  | {
      kind: 'seat'
      /** Engine seat key, e.g. 'guardian' — passed as the Today `mode`. */
      seatKey: string
      /** Fellowship display name, e.g. 'The Bear'. */
      fellowshipName: string
      /** Archetype display name, e.g. 'Guardian'. */
      archetypeName: string
      avatarUrl?: string | null
    }

/** The one grammar every base node speaks. Later phases extend the menus. */
export type NodeMenuItemId =
  | 'today'
  | 'talk'
  | 'review'
  | 'upload'
  | 'mint'
  | 'projects'
  | 'settings'
  | 'content'

/** App-shell destinations a sheet entry can navigate to. Destinations live
    with the seat (or the you-node) that owns them — there is no global
    menu anymore (Joshua, 2026-10-22: distribute the menu into the seats). */
export type SheetNavView =
  | 'vision_map'
  | 'vision_execution'
  | 'provenance'
  | 'perspectives'
  | 'agent_intake'
  | 'signal_review'
  | 'steward_review'
  | 'workspace'
  | 'campaign_board'
  | 'bench'
  | 'jynx_scroll'
  | 'aria_atelier'
  | 'living_palace'
  | 'rumi_garden'
  | 'lucian_workshop'
  | 'isp_docgen'

/**
 * Cross-component ask: jump the open seat sheet to that seat's review
 * (dispatched by the seat's Upload content after an intake completes).
 * Follows the codebase's window-CustomEvent pattern (cf. the vision
 * execution focus/insert-text event).
 */
export const OPEN_SEAT_REVIEW_EVENT = 'zenaf:open-seat-review'

/**
 * Cross-component ask: open the YOU sheet (the you-node's directory —
 * the account home where Log in / out lives). Dispatched by the app
 * header's profile picture (through App, which first routes to the
 * tree), so the picture reaches the same YOU sheet the trunk photo
 * opens. Same window-CustomEvent pattern as the review event above.
 */
export const OPEN_YOU_SHEET_EVENT = 'zenaf:open-you-sheet'

/**
 * Phase-1 composition seam: the app shell provides the mounted view for a
 * (node, menu item) pair. Return null and the sheet shows an honest
 * "still growing" state — later phases fill those in without touching the
 * tree.
 */
export type NodeSheetContentProvider = (
  node: TreeNodeRef,
  item: NodeMenuItemId,
  opts?: {
    /** Capability C visible-UX slice: invitation navigation target,
        set only by the header-menu invitation shortcut. Absent =
        today's behavior. */
    conversationOverride?: { conversationId: string; seat: string }
    /** Navigation correction C1: bumped by the header-menu shortcut
        so the App remounts TreeTalkSheet under a new key — the
        override alone is mount-only and cannot move an already-open
        conversation. */
    navNonce?: number
    /** Reports TreeTalkSheet's open conversation id (chat mode only;
        null otherwise) so the header menu can hide the invitation
        shortcut when its target IS the open conversation. */
    onChatIdChange?: (id: string | null) => void
    /** Opens the seat's first-meeting overlay (MeetingView) — the
        chat list's route for a meeting conversation (founder,
        2026-11-12: meetings join the chat list, then the compact
        head's door button goes). The Tree owns the overlay state;
        sheet content only asks. */
    onOpenMeeting?: (seat: string) => void
    /** Home composition (founder, 2026-11-29): the talk mount that
        stands inline below the tree on the home view's resting
        state — the you-node talk surface with home resolution
        (resume the most recent talk; a fresh thread on empty), so
        signing in lands in a conversation with no tap. Set only by
        the Tree's own resting-state mount; sheet mounts never set
        it and keep today's behavior exactly. */
    homeInline?: boolean
  },
) => ReactNode | null

/** Engine seat key -> fellowship display name (mirrors TodayView's map). */
const FELLOWSHIP_NAMES: Record<string, string> = {
  mentor: 'The Gardener',
  champion: 'The Firebrand',
  guardian: 'The Bear',
  ambassador: 'The Crane',
  conductor: 'The Weaver',
  skeptic: 'The Raven',
  maverick: 'The Fox',
}

/** The adopted personal names (naming slate, founder 2026-11-10 — see
    ~/workspace/your_files/zenaf-naming-implementation-design-brief-2026-11-10.md).
    Shown in the compact head's tag ONLY once the seat is opened/met;
    until then the tag shows the role name. This is the one surface
    where a personal name appears before the visitor names the seat —
    the Conductor ruling (role until the visitor names it) is
    superseded here only; renaming a seat later is untouched. */
const SEAT_PERSONAL_NAMES: Record<string, string> = {
  mentor: 'Rumi',
  champion: 'Valen',
  guardian: 'Maeve',
  ambassador: 'Lucian',
  conductor: 'Aria',
  skeptic: 'Severine',
  maverick: 'Jynx',
}

/**
 * The compact-head tag: the seat's personal name once opened/met
 * (isRevealed — first meeting complete or the depth milestone), the
 * role name in caps until then. An unopened seat has not revealed its
 * name, so there is no "???" — the role name is what shows. The
 * personal name renders in normal case (a name); the role name in
 * caps (a label).
 */
export function seatHeadTag(arch: SeatFaceSource): string {
  return isRevealed(arch)
    ? (SEAT_PERSONAL_NAMES[arch.id] ?? arch.id.toUpperCase())
    : arch.id.toUpperCase()
}

/** Spoken form of a seat's attention marker, by reason. The intro line is
    Joshua's narrative: on a fresh tree only the Weaver carries the marker —
    "the Weaver wants to talk about something." The "meet" reason really
    means "a later keystone is pending"; for a seat already met (its face
    revealed — the honest signal the first meeting happened) the title
    must not claim a first meeting is still owed. */
export function markerTitle(
  archetypeId: string,
  reason: KeystoneAttentionReason | null | undefined,
  met = false,
): string {
  const name = FELLOWSHIP_NAMES[archetypeId] ?? 'A seat'
  if (reason === 'intro') return `${name} wants to talk about something.`
  if (reason === 'recognition') return `${name} wants to talk about what it has discovered.`
  if (reason === 'discuss') return `${name} has something to discuss with you.`
  if (reason === 'clarify') return `${name} wants to clarify something with you.`
  if (reason === 'challenge') return `${name} has something to challenge you on.`
  if (reason === 'offer') return `${name} has something to offer you.`
  if (reason === 'obligation') return `${name} has something timely to bring to your attention.`
  if (met) return `${name} has more to discover with you.`
  return `${name} wants to meet you.`
}

export type MeetingDoorState = 'begin' | 'revisit' | null

/** Whether the seat's character head carries a door into the first-meeting
    overlay, and which one. 'intro' is the fresh-tree invitation — the
    "Begin" door. A seat already met (face_revealed — true exactly when
    keystone 1 is Done or the face is depth-unlocked) computes 'revisit',
    but the head renders NO door for it (founder, 2026-11-12: the button
    goes once the first meeting is done): the completed meeting joined
    the chat list instead, and opening it there mounts MeetingView with
    the transcript and "Meet again". An unmet seat with a 'meet' marker
    — the post-entry invitation for a written, released seat — also gets
    the Begin door (all-six release, 2026-10-29); the backend begin
    gates, not the marker, are what refuse an unreleased seat. Seats
    with no marker, or a later-keystone reason while unmet, have no
    door. */
export function meetingDoorState(
  reason: KeystoneAttentionReason | null | undefined,
  met = false,
): MeetingDoorState {
  if (reason === 'intro') return 'begin'
  if (met) return 'revisit'
  if (reason === 'meet') return 'begin'
  return null
}

const PHI = 1.618
const CX = 200
const TRUNK_TOP = 302
const TRUNK_BOTTOM = 438
const YOU_Y = 370

type TreeDatum = {
  id: string
  strand: StrandKey | null
  name: string
  /** Training depth, unbounded ≥ 0. Infinite endeavor — there is no 100%. Honest seed: 0. */
  depth: number | null
  /** ISO timestamp of the last training investment, or null when never tended. */
  lastTended: string | null
  narrative: string
  kids?: TreeDatum[]
  /** Set on archetype branch nodes — drives the character panel, blend bars, and Skeptic styling. */
  archetype?: ArchetypeStatus
}

/** Strand-root panels carry no live per-strand depth (roots are a static
    seed below), so this copy states what each strand learns, never that
    it is currently empty — an emptiness claim would still read true after
    training. The image line keeps its conditional "once you show it" form,
    which is a mechanism statement, not a state claim. */
const NARRATIVES: Record<StrandKey, string> = {
  word: 'Your voice, unborrowed. Feed the Voice your writing — drafts, messages, the sentences you rewrote three times — and it learns how you actually sound.',
  number:
    'Your pattern-reader. The Logic learns how you weigh evidence and tradeoffs from what you show it.',
  image:
    'Your eye. The Eye will learn your visual taste — what you keep, what you cut — once you show it work you love.',
  sound:
    'Your ear. The Ear learns rhythm, cadence, and tone by listening to what you make and what moves you.',
  body: 'Your hands. The Hands will learn how you build — your order of operations, what “done” means to you.',
  people:
    'Your way with people. The Heart learns who you listen to, how you hold a room, what fairness costs you.',
  self: 'Your compass. Compass learns direction and leverage from the calls you have actually made.',
}

/** Roots: the 7 agents, ordered to follow the braid. Honest seed — 0%, no children. */
const DOWN: TreeDatum[] = BRAID_ORDER.map((key) => {
  const s = STRANDS.find((x) => x.key === key)!
  return { id: `agent-${key}`, strand: key, name: s.agentName, depth: 0, lastTended: null, narrative: NARRATIVES[key], kids: [] }
})

/** Branches: the 7 council archetypes, built from live status (or the honest
seed fallback). Branch thickness is the archetype's training depth — its
weight vector applied to your per-strand depths. Twigs become bloomable
children; proposed twigs show as buds awaiting review. */
function buildArchetypeNodes(statuses: ArchetypeStatus[]): TreeDatum[] {
  return statuses.map((a) => {
    const domKey = dominantStrandKey(a)
    const strand = (STRANDS.some((s) => s.key === domKey) ? domKey : null) as StrandKey | null
    const kids: TreeDatum[] = (a.twigs ?? []).map((t) => ({
      id: `twig-${a.id}-${t.twig_id}`,
      strand,
      name: t.display_name,
      depth: 0,
      lastTended: null,
      narrative:
        t.status === 'proposed'
          ? `A proposed ${t.domain_label} specialization of ${a.display_name} — ${t.signal_count} signals clustered here. Review it to let it sprout.`
          : `A ${t.domain_label} specialization of ${a.display_name}, sprouted where your training clustered (${t.signal_count} signals).`,
      kids: [],
    }))
    return {
      id: `arch-${a.id}`,
      strand,
      name: a.display_name,
      depth: a.depth,
      lastTended: null,
      narrative: a.prompt_frame,
      kids,
      archetype: a,
    }
  })
}

const YOU: TreeDatum = {
  id: 'you',
  strand: null,
  name: 'YOU',
  depth: null,
  lastTended: null,
  narrative: 'Every decision you make trains the roots below. Every branch above is a voice on your council.',
  kids: [],
}

/** The one grammar: a seat node's secondary menu (the compact-head
    "Other actions" menu). Talk is NOT listed: tapping the node IS
    talk — the conversation opens directly, no menu interstitial.
    The you-node keeps its Talk entry (YOU_MENU, untouched). */
const SEAT_MENU: Array<{ id: NodeMenuItemId; title: string; desc: string }> = [
  { id: 'today', title: 'Today', desc: 'The day through this seat’s eyes.' },
  { id: 'review', title: 'Review', desc: 'This seat’s moments awaiting your verdict.' },
  { id: 'upload', title: 'Upload', desc: 'Add source material from this seat — sorted by content; what reaches this seat lands in its review.' },
]

/** Seat-owned destinations (the distributed menu, 2026-10-22): a full-screen
    surface belongs to the seat whose slice of the system it is, and its
    sheet carries the door. The Mentor owns the Garden (his world —
    the planted works and the stream) and the execution surface (the
    vision map and its tables); the Firebrand owns the Campaign Board
    (projects as campaigns — routes, terrain, obstacles); the Bear owns
    provenance (where your material came from
    and where it went); the Raven owns signal review (distilled signals
    from imports, awaiting your verdict); the Conductor owns the Workspace
    Organizer (preview-only planning) and the Atelier (the well in the
    rock garden); the Fox owns the Scroll (the shelf of scrolls — the
    whole hierarchy, and what they draw of it); the Crane owns the
    Workshop (the kintsugi bench, 2026-11-30).
    Everything else left the global menu the same way:
    Today lives in every seat's menu above and in YOU's, Review is already
    per-seat, Settings and Content live with YOU, and Connect is gone —
    its intake remains reachable from the you-sheet's upload entry. */
const SEAT_NAV_ITEMS: Record<string, Array<{ id: string; title: string; desc: string; nav: SheetNavView }>> = {
  champion: [
    { id: 'campaign_board', title: 'Campaign Board', desc: 'Your projects as campaigns — routes, terrain, and what stands in the way.', nav: 'campaign_board' },
  ],
  maverick: [
    { id: 'jynx_scroll', title: 'The Scroll', desc: 'Their shelf of scrolls — every initiative, project, and task, and what they draw of them.', nav: 'jynx_scroll' },
  ],
  mentor: [
    { id: 'rumi_garden', title: 'The Garden', desc: 'His garden — the planted works, the stones, and the stream, with Rumi beside it.', nav: 'rumi_garden' },
    { id: 'vision_map', title: 'Vision map', desc: 'The execution surface — initiatives, projects, and their stones.', nav: 'vision_map' },
    { id: 'vision_tables', title: 'Vision (tables)', desc: 'The same work, as tables.', nav: 'vision_execution' },
  ],
  guardian: [
    { id: 'living_palace', title: 'The Living Palace', desc: 'Your whole world as a house — its buildings, floors and rooms, and what each one holds.', nav: 'living_palace' },
    { id: 'provenance', title: 'Provenance', desc: 'Where your material came from — and where it went.', nav: 'provenance' },
  ],
  ambassador: [
    { id: 'lucian_workshop', title: 'The Workshop', desc: 'The kintsugi maker’s bench — a broken bowl, a vessel mended with gold, a vessel whole.', nav: 'lucian_workshop' },
  ],
  skeptic: [
    { id: 'bench', title: 'The Bench', desc: 'Your work as bonsai — grown from the record, examined branch by branch.', nav: 'bench' },
    { id: 'signal_review', title: 'Signal review', desc: 'Distilled signals from your imports, awaiting your verdict.', nav: 'signal_review' },
    { id: 'steward_review', title: 'Steward review', desc: 'Steward proposals from your conversations — inspect or rule on them whenever you like.', nav: 'steward_review' },
  ],
  conductor: [
    { id: 'workspace', title: 'Workspace Organizer', desc: 'Plan and preview a folder tidy-up — the moves stay yours to make.', nav: 'workspace' },
    { id: 'aria_atelier', title: 'The Atelier', desc: 'Cast a stone into the well.', nav: 'aria_atelier' },
  ],
}

/** Seat home surfaces (founder, 2026-11-24; standing direction since
    2026-11-19): a seat with a built interface opens ON that interface
    — tapping the seat lands on its split view (the world, with the
    seat's conversation beside it) as the seat's home surface, not on
    the talk sheet with the interface buried in its "Other actions"
    menu. Seats without an entry here keep the talk-sheet opening.
    The seat's sheet destinations above stay in the head menu for any
    path that still opens the sheet, and the seat's Today/Review/
    Upload remain reachable through the YOU directory's scoped strip.
    Founder ruling (2026-11-24, voice): seats land ON the interface —
    a pending first meeting does NOT preempt the landing. */
export const SEAT_HOME_NAV: Record<string, SheetNavView> = {
  champion: 'campaign_board',
  maverick: 'jynx_scroll',
  conductor: 'aria_atelier',
  skeptic: 'bench',
  guardian: 'living_palace',
  mentor: 'rumi_garden',
  ambassador: 'lucian_workshop',
}

/** Which seat each painted place belongs to (founder ruling,
 *  2026-12-11, the landing scroll's tap map): a place's structure
 *  or plaque opens ITS seat's interface, and its logo opens its
 *  seat's conversation. The pairing is the painting's own, and
 *  SEAT_HOME_NAV's destinations name it back: the strategy board
 *  is the Champion's Campaign Board; the scroll stall is the
 *  Maverick's Scroll; the bonsai bench is the Skeptic's Bench;
 *  the rotunda is the Guardian's Living Palace (security is the
 *  Guardian's domain — see skyGeometry); the bamboo grove is the
 *  Mentor's Garden; the well is the Conductor's Atelier (her
 *  sheet door reads "Cast a stone into the well"); the tea table
 *  is the Ambassador's — the Bridge's place is relationships.
 *  Keys are the place datum ids the scene dispatches; values are
 *  the seat node ids whose datums carry the archetype. */
export const PLACE_SEAT_NODE_ID: Record<string, string> = {
  'agent-number': 'arch-champion',
  'agent-self': 'arch-maverick',
  'agent-body': 'arch-skeptic',
  'agent-word': 'arch-guardian',
  'agent-people': 'arch-mentor',
  'agent-image': 'arch-conductor',
  'agent-sound': 'arch-ambassador',
}

/** Seat-owned sheet items (Maverick only, founder 2026-11-12): Mint —
    the Fox's expressive standalone mint, mounted in the sheet like
    Today/Review/Upload. No other seat gets it. The flow is the
    shared StandaloneMint component (see App's renderTreeSheetContent);
    the mint itself carries no seat attribution — the standalone
    endpoints take no seat (open question, 2026-11-12). */
const SEAT_SHEET_ITEMS: Record<string, Array<{ id: NodeMenuItemId; title: string; desc: string }>> = {
  maverick: [
    { id: 'mint', title: 'Mint', desc: 'Mint a photo, a song, a piece — standalone, no journal entry needed.' },
  ],
}

/**
 * The compact-head "Other actions" menu (M3, navigation correction
 * §2): sheet destinations, seat-owned destinations, and the
 * conditional invitation shortcut — pure function of its inputs so
 * the visibility rules are unit-testable without rendering the tree.
 *
 * Never contains Talk (tapping the node IS talk), Full character
 * (already the display-name disclosure), or the first-meeting door (a direct
 * header button). The shortcut appears ONLY when the seat has a
 * pending invitation AND its most-recent invitation conversation is
 * not the open one — when the target IS the open conversation, the
 * in-chat list already shows it. Its label says "View", never
 * "Accept": viewing never consumes an invitation.
 */
export type SeatHeaderMenuItem =
  | { kind: 'sheet'; id: NodeMenuItemId; title: string; desc: string }
  | { kind: 'nav'; id: string; title: string; desc: string; nav: SheetNavView }
  | { kind: 'shortcut'; title: string; desc: string }

export function buildSeatHeaderMenu(args: {
  seatKey: string
  invitationCount: number
  invitationTarget?: string
  currentChatId: string | null
}): SeatHeaderMenuItem[] {
  const items: SeatHeaderMenuItem[] = SEAT_MENU.map((m) => ({
    kind: 'sheet' as const,
    id: m.id,
    title: m.title,
    desc: m.desc,
  }))
  for (const extra of SEAT_SHEET_ITEMS[args.seatKey] ?? []) {
    items.push({ kind: 'sheet' as const, id: extra.id, title: extra.title, desc: extra.desc })
  }
  for (const nav of SEAT_NAV_ITEMS[args.seatKey] ?? []) {
    items.push({ kind: 'nav', id: nav.id, title: nav.title, desc: nav.desc, nav: nav.nav })
  }
  if (
    args.invitationCount > 0 &&
    args.invitationTarget &&
    args.invitationTarget !== args.currentChatId
  ) {
    items.push({
      kind: 'shortcut',
      title: 'View invitation in another conversation',
      desc: 'Open the most recent conversation this seat was invited into.',
    })
  }
  return items
}

/**
 * The YOU directory (YOU menu Section A, founder-authorized
 * 2026-11-14): the you-sheet's menu is a compact capability
 * directory — a universal section, then seven seat groups in the
 * accepted map's order. Navigation only: every row opens a
 * destination that already exists, by its existing mechanism —
 * with one exception: the Log in / out row is an action row, wired
 * to the app shell's logout (founder bug report, 2026-11-24: as an
 * info row it only expanded its description and never signed out).
 * Doorways link to the canonical surfaces; nothing is re-implemented
 * here, and no planned doorway (Commitments, mirror, takeout,
 * verdicts, disputes, twigs, convened sessions) appears.
 *
 * A group's scoped strip (Today / Review / Upload through that seat)
 * is structural — implied by the group's seatKey, rendered as one
 * chip row — never three full rows. Row copy is lifted verbatim from
 * the constants this builder subsumes (the old you-menu and legacy
 * tree-options rows) and from SEAT_NAV_ITEMS / SEAT_SHEET_ITEMS,
 * which the seat sheets still use; the only new prose is the factual
 * landing clauses ("In Settings", the Provenance tab landings).
 */
export type YouDirectoryRow =
  | { kind: 'sheet'; id: NodeMenuItemId; title: string; desc: string; scopeSeat?: string }
  | { kind: 'nav'; nav: SheetNavView; title: string; desc: string }
  | { kind: 'inline'; id: 'stats' | 'sky'; title: string; desc: string }
  | { kind: 'info'; id: 'snapshot'; title: string; desc: string }
  | { kind: 'action'; id: 'login'; title: string; desc: string }

export type YouSeatGroup = {
  seatKey: string
  /** The group's verb — Cultivate, Act, Protect, Create, Connect, Organize, Examine. */
  verb: string
  /** Distinctive rows only — the scoped strip is structural. */
  rows: YouDirectoryRow[]
}

function directoryNavRow(entry: { title: string; desc: string; nav: SheetNavView }): YouDirectoryRow {
  return { kind: 'nav', nav: entry.nav, title: entry.title, desc: entry.desc }
}

export function buildYouDirectory(args: { isAdmin: boolean }): {
  universal: YouDirectoryRow[]
  groups: YouSeatGroup[]
} {
  const universal: YouDirectoryRow[] = [
    { kind: 'sheet', id: 'today', title: 'Today', desc: "The council's briefing — three cards at a time, no more." },
    { kind: 'sheet', id: 'talk', title: 'Talk', desc: 'Think something through with your whole council.' },
    { kind: 'sheet', id: 'review', title: 'Review', desc: 'Moments awaiting your verdict before anything trains.' },
    {
      kind: 'nav',
      nav: 'agent_intake',
      title: 'Upload source materials',
      desc: 'Connect a ChatGPT or Claude conversation — paste a share link or send one from your browser. Uploading from YOU distributes across the whole council; uploading from a seat’s profile aims it there. Redaction happens at capture — nothing trains until you review and approve it.',
    },
    { kind: 'sheet', id: 'settings', title: 'Settings', desc: 'Account, model connections, consent.' },
    {
      // The ISP Document Generator's own doorway, directly under
      // Settings in the universal section (founder fix, 2026-12-09 —
      // the generator first shipped as a section inside Settings and
      // was not findable there). A nav row: it rides the same shell
      // navigation as every other nav row — App maps it to the same
      // setMainView('isp_docgen') the Settings section's button calls.
      kind: 'nav',
      nav: 'isp_docgen',
      title: 'Document generator',
      desc: 'Upload documents, discuss, and generate ILS / TDS plans.',
    },
    {
      kind: 'info',
      id: 'snapshot',
      title: 'Snapshot era',
      desc: 'Snapshots freeze your profile as a rentable era — automatic each year, plus after big training leaps. Eras begin once training does.',
    },
    {
      kind: 'inline',
      id: 'sky',
      title: 'Living sky',
      desc: "The painting's switches — ensō turns, clock ticks, constellation lines and the wide sky.",
    },
    { kind: 'action', id: 'login', title: 'Log in / out', desc: 'You are signed in on this device.' },
  ]

  const ambassadorRows: YouDirectoryRow[] = [
    {
      kind: 'sheet',
      id: 'talk',
      title: 'Council fan-out',
      desc: 'Opens Talk — check several seats there and one message reaches them all.',
    },
  ]
  if (args.isAdmin) {
    // The same admin rule SettingsView itself applies to the section.
    ambassadorRows.push({
      kind: 'sheet',
      id: 'settings',
      title: 'Invites',
      desc: 'Invite people to your council. In Settings.',
    })
  }

  const groups: YouSeatGroup[] = [
    {
      seatKey: 'mentor',
      verb: 'Cultivate',
      rows: [
        ...SEAT_NAV_ITEMS.mentor.map(directoryNavRow),
        { kind: 'inline', id: 'stats', title: 'Stats', desc: '' },
      ],
    },
    {
      seatKey: 'champion',
      verb: 'Act',
      rows: [
        ...SEAT_NAV_ITEMS.champion.map(directoryNavRow),
        { kind: 'sheet', id: 'projects', title: 'Projects', desc: 'Everything in flight — ideas through tasks.' },
        {
          kind: 'nav',
          nav: 'vision_execution',
          title: 'Signals — the execution read',
          desc: 'The same execution surface as Projects, opened on its signals tab.',
        },
      ],
    },
    {
      seatKey: 'guardian',
      verb: 'Protect',
      rows: [
        ...SEAT_NAV_ITEMS.guardian.map(directoryNavRow),
        {
          kind: 'sheet',
          id: 'settings',
          title: 'Permissions',
          desc: 'Data permissions for the fellowship. In Settings.',
        },
        {
          kind: 'sheet',
          id: 'settings',
          title: 'Council integrity review',
          desc: 'The council synthesis integrity review. In Settings.',
        },
      ],
    },
    {
      seatKey: 'maverick',
      verb: 'Create',
      rows: [
        ...SEAT_SHEET_ITEMS.maverick.map(
          (m): YouDirectoryRow => ({ kind: 'sheet', id: m.id, title: m.title, desc: m.desc, scopeSeat: 'maverick' }),
        ),
        {
          kind: 'nav',
          nav: 'provenance',
          title: 'Expressive mint — Journal',
          desc: 'Opens Provenance — the expressive mint lives in its Journal tab (the third tab; there is no direct tab link).',
        },
      ],
    },
    { seatKey: 'ambassador', verb: 'Connect', rows: ambassadorRows },
    {
      seatKey: 'conductor',
      verb: 'Organize',
      rows: [
        {
          kind: 'sheet',
          id: 'content',
          title: 'Content',
          desc: 'Narrative packages and transcript tools — briefs, scripts, and sorted transcripts.',
        },
        ...SEAT_NAV_ITEMS.conductor.map(directoryNavRow),
        {
          kind: 'nav',
          nav: 'perspectives',
          title: 'Foundation (actors)',
          desc: 'The original actors and core-profile surface. Its pieces are moving to their seats and to you; kept reachable here until the move completes.',
        },
        {
          kind: 'nav',
          nav: 'provenance',
          title: 'Journal',
          desc: 'Opens Provenance — the Journal is its third tab; there is no direct tab link.',
        },
      ],
    },
    {
      seatKey: 'skeptic',
      verb: 'Examine',
      rows: [
        ...SEAT_NAV_ITEMS.skeptic.map(directoryNavRow),
        {
          kind: 'nav',
          nav: 'vision_execution',
          title: 'Signals + Radar',
          desc: 'The execution surface — its signals tab and radar reads.',
        },
      ],
    },
  ]

  return { universal, groups }
}

/* ------------------------------------------------------------------ */
/* Layout math (ported from the prototype)                             */
/* ------------------------------------------------------------------ */

const NSTRAND = BRAID_ORDER.length
const BRAID_W = 54 * Math.pow(NSTRAND / 3, 0.3)
const BRAID_A = 13 * Math.pow(NSTRAND / 3, 0.2)

function braidX(si: number, y: number): number {
  return CX + BRAID_A * Math.sin((2 * Math.PI * (y - TRUNK_TOP)) / BRAID_W + (si * 2 * Math.PI) / NSTRAND)
}

type Placed = {
  datum: TreeDatum
  x: number
  y: number
  px: number
  py: number
  depth: number
  side: 'c' | 'up' | 'dn'
  ang: number
  w: number
  par: string | null
  strand: StrandKey | null
  sidx: number
  kids: TreeDatum[]
}

function leafCount(n: TreeDatum, exp: Record<string, boolean>): number {
  const kids = exp[n.id] && n.kids ? n.kids : []
  if (!kids.length) return 1
  return kids.reduce((s, k) => s + leafCount(k, exp), 0)
}

function layout(exp: Record<string, boolean>, up: TreeDatum[]): Map<string, Placed> {
  const P = new Map<string, Placed>()
  const place = (
    n: TreeDatum,
    px: number,
    py: number,
    ang: number,
    len: number,
    spread: number,
    w: number,
    depth: number,
    side: 'c' | 'up' | 'dn',
    par: string | null,
    strand: StrandKey | null,
  ) => {
    const x = px + len * Math.cos(ang)
    const y = py + len * Math.sin(ang)
    const st = n.strand ?? strand
    const si = st ? BRAID_ORDER.indexOf(st) : -1
    const kids = n.kids ?? []
    P.set(n.id, { datum: n, x, y, px, py, depth, side, ang, w, par, strand: st, sidx: si, kids })
    const open = exp[n.id] && kids.length ? kids : []
    if (open.length) {
      const total = open.reduce((s, k) => s + leafCount(k, exp), 0)
      let acc = ang - spread / 2
      open.forEach((k) => {
        const frac = leafCount(k, exp) / total
        const a = acc + (spread * frac) / 2
        acc += spread * frac
        place(k, x, y, a, len / PHI, Math.max(0.45, spread * frac * 0.94), Math.max(1.1, w / PHI), depth + 1, side, n.id, st)
      })
    }
  }
  P.set(YOU.id, {
    datum: YOU,
    x: CX,
    y: YOU_Y,
    px: CX,
    py: YOU_Y,
    depth: 0,
    side: 'c',
    ang: 0,
    w: 7,
    par: null,
    strand: null,
    sidx: -1,
    kids: [],
  })
  const spreadFor = (n: number) => Math.min(2.9, 1.9 + 0.18 * (n - 3))
  const spU = spreadFor(up.length)
  const spD = spreadFor(DOWN.length)
  up.forEach((n, i) => {
    const a = -Math.PI / 2 - spU / 2 + (spU * i) / Math.max(1, up.length - 1)
    place(n, CX, TRUNK_TOP, a, 130, spU, 5, 1, 'up', 'you', n.strand)
  })
  DOWN.forEach((n, i) => {
    // Roots fan DOWNWARD from the trunk bottom (+π/2 in SVG coords, where +y is down).
    const a = Math.PI / 2 - spD / 2 + (spD * i) / Math.max(1, DOWN.length - 1)
    place(n, CX, TRUNK_BOTTOM, a, 120, spD, 4.6, 1, 'dn', 'you', n.strand)
  })
  return P
}

/** Attention is the water: what you tend grows, what you ignore recedes.
Effective depth decays exponentially toward 0 with a ~90-day half-life, so a
neglected node visibly shrinks. Re-tending regrows from the decayed value —
like muscle memory, it comes back faster than it first grew. */
const ATTENTION_HALF_LIFE_DAYS = 90
function effectiveDepth(depth: number | null, lastTended: string | null): number {
  const d = Math.max(0, depth ?? 0)
  if (d <= 0 || !lastTended) return 0
  const days = (Date.now() - new Date(lastTended).getTime()) / 86400000
  if (days <= 0) return d
  return d * Math.pow(0.5, days / ATTENTION_HALF_LIFE_DAYS)
}

/** Node radius: investment made visible. Growth is asymptotic — the node
approaches its full size but never arrives, because the endeavor is infinite.
Neglect shrinks it. YOU stays fixed. Archetype branches carry a 0..100 depth
score (their weight vector applied to strand depths); strands use the raw
unbounded scale with attention decay. */
function nodeR(p: Placed): number {
  if (p.side === 'c') return 34
  const arch = p.datum.archetype
  if (arch) {
    const d = Math.max(0, Math.min(100, arch.depth)) / 25
    return 12 + 10 * (1 - Math.exp(-d))
  }
  return 12 + 10 * (1 - Math.exp(-effectiveDepth(p.datum.depth, p.datum.lastTended)))
}

function labelWidth(p: Placed): number {
  const fs = p.depth >= 3 ? 6.5 : 7.5
  return p.datum.name.length * fs * 0.56 + 14
}

/** Force-relaxation: push overlapping nodes apart, then pull back toward φ anchors. */
function relax(P: Map<string, Placed>): Map<string, Placed> {
  const ids = [...P.keys()]
  const home = new Map<string, { x: number; y: number }>()
  const need = new Map<string, number>()
  P.forEach((p, id) => {
    home.set(id, { x: p.x, y: p.y })
    need.set(id, id === 'you' ? 70 : nodeR(p) + 20 + labelWidth(p) * 0.58)
  })
  for (let it = 0; it < 140; it++) {
    for (let a = 0; a < ids.length; a++) {
      for (let b = a + 1; b < ids.length; b++) {
        const ia = ids[a]
        const ib = ids[b]
        const pa = P.get(ia)!
        const pb = P.get(ib)!
        const dx = pb.x - pa.x
        const dy = pb.y - pa.y
        const d = Math.sqrt(dx * dx + dy * dy) || 0.01
        const want = (need.get(ia)! + need.get(ib)!) / 2
        if (d < want) {
          const push = (want - d) * 0.28
          const nx = dx / d
          const ny = dy / d
          if (ia !== 'you') {
            pa.x -= nx * push
            pa.y -= ny * push
          }
          if (ib !== 'you') {
            pb.x += nx * push
            pb.y += ny * push
          }
        }
      }
    }
    P.forEach((p, id) => {
      if (id === 'you') return
      const h = home.get(id)!
      p.x += (h.x - p.x) * 0.1
      p.y += (h.y - p.y) * 0.1
    })
  }
  return P
}

function strandCol(p: { side: string; strand: StrandKey | null; datum?: TreeDatum }): string {
  if (p.side === 'c') return TREE_DEFAULT_COLOR
  // A seat node wears its own seat color (the founder's logo-sheet palette);
  // the Skeptic's hollow branch (dashed stroke, dark fill) is drawn at the
  // node itself and is unaffected by the color.
  if (p.datum?.archetype) return voiceColor(p.datum.archetype.id)
  if (!p.strand) return TREE_DEFAULT_COLOR
  return strandColor(p.strand)
}

function pathD(x: number, y: number, px: number, py: number): string {
  const dx = x - px
  const dy = y - py
  const c1x = px + dx * 0.25
  const c1y = py + dy * 0.55
  const c2x = px + dx * 0.75
  const c2y = py + dy * 0.55
  return `M${px},${py} C${c1x},${c1y} ${c2x},${c2y} ${x},${y}`
}

/** Braid segments with analytically computed over-under crossings, parametric in strand count. */
function computeBraid(): Array<{ d: string; color: string; under: boolean }> {
  const N = NSTRAND
  const X = (i: number, y: number) => braidX(i, y)
  const cross: number[][] = Array.from({ length: N }, () => [])
  const NSAMP = 200
  for (let a = 0; a < N; a++) {
    for (let b = a + 1; b < N; b++) {
      let py = 0
      let pd = 0
      let first = true
      for (let s = 0; s <= NSAMP; s++) {
        const y = TRUNK_TOP + ((TRUNK_BOTTOM - TRUNK_TOP) * s) / NSAMP
        const d = X(a, y) - X(b, y)
        if (!first && d !== 0 && pd !== 0 && (d < 0) !== (pd < 0)) {
          const t = Math.abs(pd) / (Math.abs(pd) + Math.abs(d))
          const yc = py + (y - py) * t
          cross[a].push(yc)
          cross[b].push(yc)
        }
        py = y
        pd = d
        first = false
      }
    }
  }
  cross.forEach((c) => c.sort((x, y) => x - y))
  const cols = BRAID_ORDER.map(strandColor)
  const segs: Array<{ d: string; color: string; under: boolean }> = []
  for (let i = 0; i < N; i++) {
    const bounds = [TRUNK_TOP, ...cross[i], TRUNK_BOTTOM]
    for (let j = 0; j < bounds.length - 1; j++) {
      const y1 = bounds[j]
      const y2 = bounds[j + 1]
      let d = ''
      for (let y = y1; y < y2; y += 3) d += `${d ? 'L' : 'M'}${X(i, y).toFixed(1)},${y.toFixed(1)} `
      d += `L${X(i, y2).toFixed(1)},${y2.toFixed(1)}`
      segs.push({ d, color: cols[i], under: (j + i) % 2 !== 0 })
    }
  }
  // unders first so overs paint on top
  return [...segs.filter((s) => s.under), ...segs.filter((s) => !s.under)]
}

function ease(t: number): number {
  return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2
}

type LiveNode = Placed & { op: number }

function findDatum(id: string, up: TreeDatum[]): TreeDatum | null {
  if (id === YOU.id) return YOU
  const walk = (list: TreeDatum[]): TreeDatum | null => {
    for (const n of list) {
      if (n.id === id) return n
      if (n.kids) {
        const f = walk(n.kids)
        if (f) return f
      }
    }
    return null
  }
  return walk(up) ?? walk(DOWN)
}

/** The ??? placeholder: a gray silhouette for a seat whose face is undiscovered.
    This is the UI expression of the same concept the comic-strip renderer
    draws as an amorphous cloud — an undiscovered face, mysterious and
    inviting, never broken-looking. */
function AvatarPlaceholder({ size = 72 }: { size?: number }) {
  return (
    <div
      className="lavatar-ph"
      style={{ width: size, height: size }}
      role="img"
      aria-label="Undiscovered face"
    >
      <svg viewBox="0 0 72 72" width={size} height={size} aria-hidden="true">
        <circle cx="36" cy="36" r="34" fill="rgba(245,240,232,0.06)" />
        <circle cx="36" cy="28" r="11" fill="rgba(245,240,232,0.28)" />
        <path
          d="M14 62c3-12 12-19 22-19s19 7 22 19"
          fill="rgba(245,240,232,0.28)"
        />
      </svg>
      <span className="lavatar-qqq">???</span>
    </div>
  )
}

/** A seat's avatar: the unlocked custom image, or the ??? placeholder. */
function SeatAvatar({
  avatarUrl,
  displayName,
  size = 72,
}: {
  avatarUrl: string | null | undefined
  displayName: string
  size?: number
}) {
  if (avatarUrl) {
    return (
      <img
        className="lavatar-img"
        src={avatarUrl}
        alt={`${displayName} avatar`}
        style={{ width: size, height: size }}
      />
    )
  }
  return <AvatarPlaceholder size={size} />
}

/** Avatar unlock section for an archetype's character panel.
    When the parent lays the body out in columns (panel art present), it
    renders the panel image itself in the left column and passes
    showPanel={false} so the art isn't duplicated here. */
function AvatarSection({
  arch,
  onChanged,
  showPanel = true,
}: {
  arch: ArchetypeStatus
  onChanged: () => void
  showPanel?: boolean
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [urlInput, setUrlInput] = useState('')
  const [showUpload, setShowUpload] = useState(false)

  const putAvatar = async (body: { avatar_url?: string; generate?: boolean }) => {
    setBusy(true)
    setError(null)
    try {
      const res = await fetch(
        `/council/archetypes/${encodeURIComponent(arch.id)}/avatar`,
        {
          method: 'PUT',
          credentials: 'include',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        }
      )
      if (res.status === 501) {
        setError('AI generation is not available yet — paste an image URL instead.')
        return
      }
      if (!res.ok) {
        const j = await res.json().catch(() => null)
        const msg =
          (j && (j.detail?.message || j.detail)) || `Could not set avatar (${res.status}).`
        setError(typeof msg === 'string' ? msg : 'Could not set avatar.')
        return
      }
      setShowUpload(false)
      setUrlInput('')
      onChanged()
    } catch {
      setError('Network error — try again.')
    } finally {
      setBusy(false)
    }
  }

  const face = resolveSeatFace(arch)
  const panelArt = resolveSeatPanel(arch)
  return (
    <div className="lavatar-sect">
      <div className="lsect">Face</div>
      <div className="lavatar-row">
        <SeatAvatar avatarUrl={face} displayName={arch.display_name} />
        {(!face || error) && (
          <div className="lavatar-meta">
            {!face && (
              <p className="lnote">
                Undiscovered — {arch.avatar_signals_to_unlock} more depth to go.
              </p>
            )}
            {error && <p className="lavatar-err">{error}</p>}
          </div>
        )}
      </div>
      {showPanel && panelArt && (
        <img
          className="lavatar-panel"
          src={panelArt}
          alt={`${arch.display_name} — full portrait`}
        />
      )}
      {arch.avatar_unlocked && !showUpload && (
        <div className="lavatar-btns">
          <button
            type="button"
            className="lcta"
            disabled={busy}
            onClick={() => putAvatar({ generate: true })}
          >
            {busy ? 'Working…' : arch.avatar_url ? 'Regenerate' : 'Generate face'}
          </button>
          <button
            type="button"
            className="lcta"
            disabled={busy}
            onClick={() => setShowUpload(true)}
          >
            {arch.avatar_url ? 'Change' : 'Upload image'}
          </button>
        </div>
      )}
      {arch.avatar_unlocked && showUpload && (
        <div className="lavatar-upload">
          <input
            type="url"
            className="lavatar-input"
            placeholder="https://… image URL"
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            aria-label="Avatar image URL"
          />
          <div className="lavatar-btns">
            <button
              type="button"
              className="lcta"
              disabled={busy || !urlInput.trim()}
              onClick={() => putAvatar({ avatar_url: urlInput.trim() })}
            >
              {busy ? 'Saving…' : 'Set face'}
            </button>
            <button
              type="button"
              className="lback"
              onClick={() => {
                setShowUpload(false)
                setUrlInput('')
                setError(null)
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

/** Visual strand-blend bars for an archetype's character panel. */
function StrandBlendBars({ weights }: { weights: Record<string, number> }) {
  const entries = Object.entries(weights ?? {})
    .filter(([, w]) => w >= 0.05)
    .sort(([, a], [, b]) => b - a)
  if (!entries.length) return null
  return (
    <div className="lblend">
      <div className="lsect">Strand blend</div>
      {entries.map(([key, w]) => {
        const s = STRANDS.find((x) => x.key === key)
        if (!s) return null
        const pct = Math.round(w * 100)
        return (
          <div key={key} className="lstat">
            <span className="ldot" style={{ background: s.color }} />
            <span className="lname">{s.agentName}</span>
            <div className="lbar">
              <div className="lfill" style={{ width: `${pct}%`, background: s.color }} />
            </div>
            <span className="lpct">{pct}%</span>
          </div>
        )
      })}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Component                                                           */
/* ------------------------------------------------------------------ */

export function LivingTreeView({
  onNavigate,
  initials,
  renderSheetContent,
  currentUserId,
  userAvatarUrl,
  isAdmin,
  onLogout,
}: {
  /** Navigate the app shell (e.g. onNavigate('agent_intake') to connect a conversation). */
  onNavigate: (view: SheetNavView) => void
  /** Initials rendered on the central profile node; defaults to "YOU". */
  initials?: string
  /** App-shell provider: the mounted view for a (node, menu item) pair. */
  renderSheetContent?: NodeSheetContentProvider
  /** Signed-in user id (null when signed out): keys the draft store
      and purges it on auth change. */
  currentUserId?: string | null
  /** The signed-in user's profile photo — App's currentUser.avatar_data_url,
      the same source the header avatar uses. The you-node wears it instead
      of the "YOU" letters; null/undefined keeps the letters. */
  userAvatarUrl?: string | null
  /** Admin (the owner account): the YOU directory's Invites row renders
      only for admins — the same rule SettingsView applies to the
      Invites section itself. Defaults false (row hidden). */
  isAdmin?: boolean
  /** The app shell's logout (App's handleLogout: POST /auth/logout,
      then the signed-out state). The YOU directory's Log in / out row
      calls it; absent, the row renders but performs nothing — App
      always passes it. */
  onLogout?: () => void | Promise<void>
}) {
  const [sel, setSel] = useState<string | null>(null)
  /** The you-node photo failed to load — fall back to the "YOU" letters
      (mirrors the header avatar's broken-image fallback). */
  const [youImgBroken, setYouImgBroken] = useState(false)
  /** The Living Sky toggles (port plan §8 Increment 3): persisted
   *  preferences shared by the scene (which renders by them) and
   *  the YOU sheet's tree options (which switch them). */
  const [skyPrefs, setSkyPrefs] = useSkyPrefs()
  useEffect(() => {
    setYouImgBroken(false)
  }, [userAvatarUrl])
  /* Warm the whole house from the tree (founder, 2026-11-28 —
   * the seat-wide preload): once the tree stands, every seat
   * world's imagery warms in the background at idle, so a
   * door opened later usually finds its world already warm. */
  useEffect(() => {
    const ric = (
      window as unknown as {
        requestIdleCallback?: (cb: () => void) => number
        cancelIdleCallback?: (id: number) => void
      }
    ).requestIdleCallback
    if (typeof ric === 'function') {
      const id = ric(() => warmAllSeatWorlds())
      return () => {
        const cic = (
          window as unknown as { cancelIdleCallback?: (id: number) => void }
        ).cancelIdleCallback
        cic?.(id)
      }
    }
    const t = setTimeout(() => warmAllSeatWorlds(), 1200)
    return () => clearTimeout(t)
  }, [])
  /** Weaver strand interview open in the bottom panel (rev2): the
      design strand key, or null when no strand conversation is open.
      A strand root tap opens it; a re-tap closes it. */
  const [strandPanelKey, setStrandPanelKey] = useState<DesignStrandKey | null>(null)
  const [exp, setExp] = useState<Record<string, boolean>>({})
  /** Open node sheet (phase 1: the tree is the app; nodes open in place). */
  const [sheetNode, setSheetNode] = useState<TreeNodeRef | null>(null)
  /** Null = the node's menu; otherwise the mounted menu item. */
  const [sheetItem, setSheetItem] = useState<NodeMenuItemId | null>(null)
  /** Capability C visible-UX slice: invitation navigation target, set
      ONLY by the header-menu invitation shortcut. Cleared on sheet
      close and whenever any other menu row is tapped, so a stale
      override can never resurrect. */
  const [talkOverride, setTalkOverride] = useState<{
    conversationId: string
    seat: string
  } | null>(null)
  /** Navigation correction C1: bumping this remounts TreeTalkSheet
      under a new App key, so the shortcut lands from an already-open
      conversation — the override alone is mount-only and cannot move
      an open conversation. */
  const [talkNavNonce, setTalkNavNonce] = useState(0)
  /** Current chat conversation id reported by TreeTalkSheet (chat
      mode only; null otherwise). The shortcut hides when its target
      IS the open conversation. Cleared on sheet close. */
  const [talkChatId, setTalkChatId] = useState<string | null>(null)
  /** Seat whose compact-head "Other actions" menu is open. */
  const [headerMenuSeat, setHeaderMenuSeat] = useState<string | null>(null)
  /** Seat whose full character panel is expanded inside its Talk tab. */
  const [charExpandedSeat, setCharExpandedSeat] = useState<string | null>(null)

  // A seat's Upload content asks to land in that seat's review when an
  // intake completes (OPEN_SEAT_REVIEW_EVENT). Only the sheet that is
  // open on that seat answers; anything else ignores the event.
  useEffect(() => {
    const onOpenSeatReview = (e: Event) => {
      const seatKey = (e as CustomEvent<{ seatKey?: string }>).detail?.seatKey
      if (!seatKey) return
      if (sheetNode?.kind === 'seat' && sheetNode.seatKey === seatKey) {
        setSheetItem('review')
      }
    }
    window.addEventListener(OPEN_SEAT_REVIEW_EVENT, onOpenSeatReview)
    return () => window.removeEventListener(OPEN_SEAT_REVIEW_EVENT, onOpenSeatReview)
  }, [sheetNode])
  /** Legacy tree-options row expanded inline in the you-sheet. */
  const [legacyOpen, setLegacyOpen] = useState<string | null>(null)
  /** YOU directory: the one open seat group (single-open accordion,
      mirroring the legacyOpen one-at-a-time pattern). */
  const [directoryGroup, setDirectoryGroup] = useState<string | null>(null)
  /** YOU directory: the seat a scoped mount is aimed at (a group's
      scoped strip, or the Mint row). While set on the you-sheet, the
      sheet body hands the provider a synthetic seat node so the
      provider's existing seat branches mount — the sheet's chrome
      stays the YOU sheet's. Cleared on sheet close and on menu-back,
      alongside sheetItem. */
  const [sheetScopeSeat, setSheetScopeSeat] = useState<string | null>(null)

  // Archetype branches: live status from the backend, honest seed fallback
  // while loading or when unreachable. The tree renders on first paint;
  // depths animate in when the fetch resolves.
  const [archetypes, setArchetypes] = useState<ArchetypeStatus[]>(STOCK_ARCHETYPE_FALLBACK)
  const refreshArchetypes = () => {
    fetchArchetypeStatus().then((s) => {
      if (s && s.length) setArchetypes(s)
    })
  }
  useEffect(() => {
    let cancelled = false
    fetchArchetypeStatus().then((s) => {
      if (!cancelled && s && s.length) setArchetypes(s)
    })
    return () => {
      cancelled = true
    }
  }, [])

  // Keystone attention markers ("!"): a seat that wants the user carries a
  // small badge over its node — narrative guidance that waits on the tree,
  // never a push. Null/empty (unseeded account, backend unreachable) simply
  // means no markers.
  const [attention, setAttention] = useState<KeystoneAttention | null>(null)
  const refreshAttention = useCallback(() => {
    fetchKeystoneAttention().then((a) => {
      if (a) setAttention(a)
    })
  }, [])
  useEffect(() => {
    let cancelled = false
    fetchKeystoneAttention().then((a) => {
      if (!cancelled && a) setAttention(a)
    })
    return () => {
      cancelled = true
    }
  }, [])
  // Capability C visible-UX slice: when a chat list observes an
  // invitation row disappear (joined, expired, or cleared), refetch
  // attention so the Tree indicator tracks backend truth. Same
  // window-CustomEvent precedent as the review event above; the only
  // effect is a data refresh — never navigation.
  useEffect(() => {
    const onInvitationsChanged = () => refreshAttention()
    window.addEventListener(INVITATIONS_CHANGED_EVENT, onInvitationsChanged)
    return () => window.removeEventListener(INVITATIONS_CHANGED_EVENT, onInvitationsChanged)
  }, [refreshAttention])
  // Phase 5 — live thread state per seat for the character panels.
  // Null (backend unreachable, unseeded account) simply means no
  // section renders; the panel stays identical to its static frame.
  const [treePanels, setTreePanels] = useState<Record<string, TreePanelThread[]> | null>(null)
  useEffect(() => {
    let cancelled = false
    fetchTreePanels().then((p) => {
      if (!cancelled && p) setTreePanels(p)
    })
    return () => {
      cancelled = true
    }
  }, [])
  /** Seat whose keystone meeting overlay is open, if any. */
  const [meetingSeat, setMeetingSeat] = useState<string | null>(null)

  const up = useMemo(() => buildArchetypeNodes(archetypes), [archetypes])

  const braid = useMemo(() => computeBraid(), [])
  // Target positions, recomputed synchronously whenever expansion or the
  // archetype list changes.
  const target = useMemo(() => relax(layout(exp, up)), [exp, up])

  // Displayed nodes live in state and are seeded with the fully laid-out
  // tree, so the SVG renders content on the very first paint. The effect
  // below only animates transitions between layouts.
  const [nodes, setNodes] = useState<LiveNode[]>(() =>
    [...target.values()].map((p) => ({ ...p, op: 1 })),
  )
  const nodesRef = useRef(nodes)
  nodesRef.current = nodes

  useEffect(() => {
    const from = new Map(nodesRef.current.map((n) => [n.datum.id, n]))
    // Skip the animation when nothing moved (e.g. first mount: display
    // already equals target).
    let moved = from.size !== target.size
    if (!moved) {
      for (const [id, p] of target) {
        const f = from.get(id)
        if (!f || Math.abs(f.x - p.x) > 0.01 || Math.abs(f.y - p.y) > 0.01) {
          moved = true
          break
        }
      }
    }
    if (!moved) {
      // Nothing moved — but the target can still carry new DATA under
      // the same positions: when the live archetype status resolves
      // after first paint, a completed first meeting flips face_revealed
      // (and may change names/twigs) on seats whose layout — on a
      // zero-depth account, position-identical to the fallback's —
      // does not move at all. Sync each node's data from the target in
      // place, preserving its displayed position and opacity, or the
      // rendered nodes keep the fallback datum forever (met seats stuck
      // with their letters instead of their logos). The spread mirrors
      // the animation path's own node construction: every field comes
      // from the target except x/y/op, which stay as displayed.
      let dirty = false
      const synced = nodesRef.current.map((n) => {
        const t = target.get(n.datum.id)
        if (!t || (t.datum === n.datum && t.kids === n.kids)) return n
        dirty = true
        return { ...t, x: n.x, y: n.y, op: n.op }
      })
      if (dirty) setNodes(synced)
      return
    }
    const t0 = performance.now()
    const DUR = 480
    let raf = 0
    let cancelled = false
    const frame = (t: number) => {
      if (cancelled) return
      const k = ease(Math.min(1, (t - t0) / DUR))
      const next: LiveNode[] = []
      target.forEach((p, id) => {
        const f = from.get(id)
        next.push({
          ...p,
          x: f ? f.x + (p.x - f.x) * k : p.px,
          y: f ? f.y + (p.y - f.y) * k : p.py,
          op: f ? f.op + (1 - f.op) * k : k,
        })
      })
      setNodes(next)
      if (k < 1) raf = requestAnimationFrame(frame)
    }
    raf = requestAnimationFrame(frame)
    return () => {
      cancelled = true
      cancelAnimationFrame(raf)
    }
  }, [target])

  const openSheet = (node: TreeNodeRef) => {
    setSheetItem(null)
    setLegacyOpen(null)
    setSheetScopeSeat(null)
    setDirectoryGroup(null)
    setSheetNode(node)
  }
  const closeSheet = () => {
    setSheetNode(null)
    setSheetItem(null)
    setLegacyOpen(null)
    setSheetScopeSeat(null)
    setDirectoryGroup(null)
    // An invitation navigation episode ends with the sheet: a stale
    // override must never resurrect on the next open.
    setTalkOverride(null)
    setTalkChatId(null)
    setHeaderMenuSeat(null)
    // Minimum attention refresh: a joined invitation's Tree indicator
    // must not linger until the next mount fetch.
    refreshAttention()
    // A seat's character now lives in its sheet — clear its highlight too.
    setSel((s) => {
      if (!s) return s
      const d = findDatum(s, up)
      return d?.archetype ? null : s
    })
  }

  // The header profile picture asks (through App) for the YOU sheet —
  // the same sheet the trunk photo opens (see onTap's 'you' branch).
  useEffect(() => {
    const onOpenYouSheet = () => {
      setSel(null)
      setStrandPanelKey(null)
      openSheet({ kind: 'you' })
    }
    window.addEventListener(OPEN_YOU_SHEET_EVENT, onOpenYouSheet)
    return () => window.removeEventListener(OPEN_YOU_SHEET_EVENT, onOpenYouSheet)
    // openSheet only calls state setters; safe to register once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  /** YOU directory Log in / out: a logout is in flight (the row
      disables; on success App unmounts the tree into the sign-in
      gate, so the busy flag usually never clears visibly). */
  const [logoutBusy, setLogoutBusy] = useState(false)
  const handleDirectoryLogout = async () => {
    if (!onLogout || logoutBusy) return
    setLogoutBusy(true)
    try {
      await onLogout()
    } finally {
      setLogoutBusy(false)
    }
  }

  /** Opens a seat's first-meeting overlay: the sheet closes and
      MeetingView mounts — the one route into the meeting, shared by
      the compact head's Begin door and the chat list's meeting rows
      (founder, 2026-11-12). */
  const openMeeting = (seat: string) => {
    closeSheet()
    setMeetingSeat(seat)
  }

  /** Opens a seat's conversation directly — no menu interstitial.
   *  Any stale invitation override is cleared so it can never
   *  resurrect. Shared by the seat-logo taps and the place-logo
   *  taps (founder ruling, 2026-12-11: logos open conversations). */
  const openSeatConversation = (
    tappedId: string,
    seatArch: NonNullable<TreeDatum['archetype']>,
  ) => {
    setSel(tappedId)
    setStrandPanelKey(null)
    setTalkOverride(null)
    openSheet({
      kind: 'seat',
      seatKey: seatArch.id,
      fellowshipName: FELLOWSHIP_NAMES[seatArch.id] ?? seatArch.display_name,
      archetypeName: seatArch.display_name,
      avatarUrl: seatArch.avatar_url,
    })
    setSheetItem('talk')
  }

  const onTap = (id: string, target?: SkyTapTarget) => {
    if (id === 'you') {
      setSel(null)
      setStrandPanelKey(null)
      openSheet({ kind: 'you' })
      return
    }
    const live = nodesRef.current.find((n) => n.datum.id === id)
    if (live && live.kids.length) {
      setExp((e) => {
        const next = { ...e }
        if (next[id]) delete next[id]
        else next[id] = true
        return next
      })
    }
    const datum = live?.datum ?? findDatum(id, up)
    const arch = datum?.archetype
    if (arch) {
      // Landing-scroll tap map (founder ruling, 2026-12-11): a
      // seat's LOGO opens its conversation only. The seat's
      // interface — its home surface, the 2026-11-24 landing —
      // is now reached through its painted place: the structure
      // and the plaque (the place branch below). This supersedes
      // the 2026-11-24 seat-tap landing FOR SCENE TAPS; the home
      // surfaces themselves, and every other door to them (the
      // sheet head menu, the YOU directory), are unchanged.
      openSeatConversation(id, arch)
      return
    }
    // The painted places (founder ruling, 2026-12-11): a place's
    // logo opens its seat's conversation; its structure and its
    // lettered plaque open its seat's interface (the home
    // surface). The strand roots panel is no longer reached from
    // the painting — the strand icon row beneath the scene keeps
    // that entry, unchanged. Where the paired seat's datum is
    // absent (a partial tree), the place keeps its legacy strand
    // behaviour below rather than dead-ending the tap.
    if (id.startsWith('agent-')) {
      const seatNodeId = PLACE_SEAT_NODE_ID[id]
      const seatDatum = seatNodeId
        ? (nodesRef.current.find((n) => n.datum.id === seatNodeId)?.datum ??
          findDatum(seatNodeId, up))
        : null
      const seatArch = seatDatum?.archetype
      if (seatArch) {
        if (target === 'structure' || target === 'plaque') {
          const homeNav = SEAT_HOME_NAV[seatArch.id]
          if (homeNav) {
            setSel(id)
            setStrandPanelKey(null)
            setTalkOverride(null)
            onNavigate(homeNav)
            return
          }
        }
        openSeatConversation(id, seatArch)
        return
      }
    }
    // Strand roots (rev2): a root tap opens the Weaver strand
    // conversation in the bottom panel — conversation-first, no
    // upload prerequisite. A re-tap closes it back to the narrative
    // panel. Twig datums share a dominant strand but are not roots
    // (their ids start with 'twig-'), so they keep the inline panel.
    // From the scene this branch now serves only places whose
    // paired seat datum is absent; the strand row beneath the
    // scene reaches the strand panels as before.
    if (id.startsWith('agent-') && datum?.strand) {
      const key = designStrandKeyForTaxonomy(datum.strand)
      setSel(id)
      setStrandPanelKey((cur) => (cur === key ? null : key))
      return
    }
    // Other nodes keep their inline narrative panels.
    setStrandPanelKey(null)
    setSel((s) => (s === id ? null : id))
  }

  const nodeById = useMemo(() => new Map(nodes.map((n) => [n.datum.id, n])), [nodes])

  // Dynamic viewBox fitted to the actual content (nodes + braid + labels),
  // computed from the stable target layout so it doesn't jitter mid-animation.
  // The honest seed state is compact; a fixed tall viewBox left the tree tiny
  // in a sea of empty space.
  const viewBox = useMemo(() => {
    let minX = Infinity
    let minY = Infinity
    let maxX = -Infinity
    let maxY = -Infinity
    target.forEach((p) => {
      const r = p.side === 'c' ? 44 : nodeR(p) + 10
      minX = Math.min(minX, p.x - r - 34)
      maxX = Math.max(maxX, p.x + r + 34)
      minY = Math.min(minY, p.y - r - 18)
      maxY = Math.max(maxY, p.y + r + 18)
    })
    minX = Math.min(minX, CX - BRAID_A - 34)
    maxX = Math.max(maxX, CX + BRAID_A + 34)
    minY = Math.min(minY, TRUNK_TOP - 28)
    maxY = Math.max(maxY, TRUNK_BOTTOM + 28)
    const pad = 14
    const vx = Math.floor(minX - pad)
    const vy = Math.floor(minY - pad)
    const vw = Math.ceil(maxX - minX + pad * 2)
    const vh = Math.ceil(maxY - minY + pad * 2)
    return `${vx} ${vy} ${vw} ${vh}`
  }, [target])

  /** Council-depth stats — shared by the you-sheet's Tree options. */
  const renderStatsBlock = () => (
    <div className="lstats">
      <p className="lnote">
        Council depth — each branch deepens as its strands are trained. No rentals yet — training comes
        first.
      </p>
      {archetypes.map((a) => {
        const col = voiceColor(a.id)
        return (
          <div key={a.id} className="lstat">
            <span className="ldot" style={{ background: col }} />
            <span className="lname">{a.display_name}</span>
            <span className="lpct">{a.depth <= 0 ? 'seed' : `${a.depth}%`}</span>
            <div className="lbar">
              <div className="lfill" style={{ width: `${a.depth}%`, background: col }} />
            </div>
          </div>
        )
      })}
    </div>
  )

  /**
   * The Living Sky toggles (port plan §8 Increment 3, §10 D4): the
   * study's four switches as persisted preferences, placed in the
   * YOU sheet — not on the scene. Each switch applies to the painting
   * at once and is remembered on this device. Placement: their own
   * top-level "Living sky" row in the sheet's universal section
   * (founder fix, 2026-12-09 — they first landed inside the mentor
   * group's Stats expansion, where the founder could not find them).
   */
  const renderSkyOptionsBlock = () => {
    const rows: Array<{ key: keyof SkyPrefs; label: string; desc: string }> = [
      {
        key: 'turns',
        label: 'Ensō turns',
        desc: 'The sun and moon rings turn with the minute.',
      },
      {
        key: 'ticks',
        label: 'Clock ticks',
        desc: "Hour stations along the sun's and moon's paths.",
      },
      {
        key: 'lines',
        label: 'Constellation lines',
        desc: 'The figures joining the stars, after dark.',
      },
      {
        key: 'wide',
        label: 'Wide sky',
        desc: "Squeeze the sky so the moon's whole arc fits the frame.",
      },
    ]
    return (
      <div className="lskyopts">
        <p className="lnote">
          Living sky — the painting's own switches, remembered on this device.
        </p>
        {rows.map((r) => (
          <label key={r.key} className="lskyopt">
            <input
              type="checkbox"
              checked={skyPrefs[r.key]}
              onChange={(e) => setSkyPrefs({ [r.key]: e.target.checked })}
            />
            <span className="lskyopt-t">{r.label}</span>
            <span className="lskyopt-d">{r.desc}</span>
          </label>
        ))}
      </div>
    )
  }

  /**
   * The seat's identity row — Other actions, the emblem circle, and
   * the name/tag pair. Since the header cleanup (founder, 2026-11-12)
   * it renders in the sheet's chrome header (NodeSheet headerContent),
   * where the fellowship title ("The Firebrand") used to sit: the seat
   * is identified by its emblem and name, not by a title line. The tag
   * is the seat's name (founder 2026-11-12): the personal name once
   * opened/met, the role name until then (seatHeadTag). The emblem,
   * the display name, and the tag all open the full character sheet
   * (same disclosure) — no separate "Full character" link. The circle
   * shows the seat's LOGO (its emblem, like the tree node), not its
   * portrait face — the face lives in the character body's Face
   * section; an unrevealed seat keeps the ??? placeholder.
   */
  const renderSeatIdentityRow = (arch: ArchetypeStatus) => {
    const tag = seatHeadTag(arch)
    const col = voiceColor(arch.id)
    const expanded = charExpandedSeat === arch.id
    return (
      <div className="lavatar-head">
        <button
          type="button"
          aria-label="Other actions"
          aria-expanded={headerMenuSeat === arch.id}
          onClick={() => setHeaderMenuSeat(headerMenuSeat === arch.id ? null : arch.id)}
          style={{
            minWidth: 44,
            minHeight: 44,
            padding: '0 12px',
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            background: 'rgba(245,240,232,.06)',
            border: `1px solid rgba(${TREE_DEFAULT_RGB},.25)`,
            borderRadius: 12,
            color: '#f5f0e8',
            fontSize: 20,
            lineHeight: 1,
            cursor: 'pointer',
            flex: 'none',
          }}
        >
          ···
        </button>
        <button
          type="button"
          className="lavatar-btn"
          aria-label={`${arch.display_name} emblem`}
          aria-expanded={expanded}
          onClick={() => setCharExpandedSeat(expanded ? null : arch.id)}
        >
          <SeatAvatar avatarUrl={resolveSeatLogo(arch)} displayName={arch.display_name} size={44} />
        </button>
        <div>
          <button
            type="button"
            className="lname-btn"
            aria-expanded={expanded}
            onClick={() => setCharExpandedSeat(expanded ? null : arch.id)}
          >
            {arch.display_name}
          </button>
          <button
            type="button"
            className="ltag"
            aria-expanded={expanded}
            onClick={() => setCharExpandedSeat(expanded ? null : arch.id)}
            style={{
              color: col,
              background: 'transparent',
              border: 'none',
              padding: 0,
              cursor: 'pointer',
              font: 'inherit',
              textAlign: 'left',
            }}
          >
            {tag}
          </button>
        </div>
      </div>
    )
  }

  /**
   * Talk + Character, one tab: the seat's character card is the head of
   * the conversation. The identity row lives in the sheet header (see
   * renderSeatIdentityRow); this body head keeps the Other-actions
   * menu (when open), the seat's quote, the meeting door, and the
   * disclosed character body. Compact by default so the composer stays
   * within a short scroll; the full panel expands inline via disclosure.
   */
  const renderCompactSeatHead = (arch: ArchetypeStatus) => {
    const expanded = charExpandedSeat === arch.id
    const door = meetingDoorState(attention?.markers[arch.id]?.reason, arch.face_revealed === true)
    return (
      <div>
        {headerMenuSeat === arch.id && renderSeatHeaderMenu(arch)}
        <p>“{arch.prompt_frame}”</p>
        {/* Only a genuine first meeting gets a door here. A met seat
            ('revisit') renders none — its completed meeting lives in
            the chat list now (founder, 2026-11-12). */}
        {door === 'begin' && (
          <button
            type="button"
            className="lcta"
            style={{ margin: '10px 0' }}
            onClick={() => openMeeting(arch.id)}
          >
            Begin the first meeting →
          </button>
        )}
        {expanded && renderSeatCharacterBody(arch)}

      </div>
    )
  }

  /** The compact-head "Other actions" menu (M3). Destinations behave
      exactly as today's menu rows: sheet items mount via the App
      provider, seat-owned destinations navigate the app shell. The
      invitation shortcut (C1) sets the override AND bumps the
      navigation nonce so TreeTalkSheet remounts onto the target even
      from an already-open conversation; the outgoing draft is already
      preserved by write-through under its own key, and navigating
      clears nothing. */
  const renderSeatHeaderMenu = (arch: ArchetypeStatus) => {
    const marker = attention?.markers[arch.id]
    const inviteCount = marker?.invitation_count ?? 0
    const inviteTarget =
      inviteCount > 0 ? marker?.invitation_conversation_ids?.[0] : undefined
    const items = buildSeatHeaderMenu({
      seatKey: arch.id,
      invitationCount: inviteCount,
      invitationTarget: inviteTarget,
      currentChatId: talkChatId,
    })
    return (
      <div>
        {items.map((m) => {
          if (m.kind === 'sheet') {
            return (
              <button
                key={m.id}
                type="button"
                className="lrow"
                onClick={() => {
                  // Any non-invitation row ends an invitation
                  // navigation episode: a stale override must never
                  // resurrect.
                  setTalkOverride(null)
                  setHeaderMenuSeat(null)
                  setSheetItem(m.id)
                }}
              >
                <span>
                  <span className="lrow-t">{m.title}</span>
                  <span className="lrow-d">{m.desc}</span>
                </span>
                <span className="lchev">›</span>
              </button>
            )
          }
          if (m.kind === 'nav') {
            return (
              <button
                key={m.id}
                type="button"
                className="lrow"
                onClick={() => {
                  setHeaderMenuSeat(null)
                  closeSheet()
                  onNavigate(m.nav)
                }}
              >
                <span>
                  <span className="lrow-t">{m.title}</span>
                  <span className="lrow-d">{m.desc}</span>
                </span>
                <span className="lchev">›</span>
              </button>
            )
          }
          return (
            <button
              key="shortcut"
              type="button"
              className="lrow"
              onClick={() => {
                if (!inviteTarget) return
                setTalkOverride({ conversationId: inviteTarget, seat: arch.id })
                setTalkNavNonce((n) => n + 1)
                setHeaderMenuSeat(null)
              }}
            >
              <span>
                <span className="lrow-t">{m.title}</span>
                <span className="lrow-d">{m.desc}</span>
              </span>
              <span className="lchev">›</span>
            </button>
          )
        })}
      </div>
    )
  }

  /** The full character panel body — face unlock, strand blend, twigs,
      marketplace. Shown via the display-name disclosure in the compact
      head. When the seat's panel art is revealed it becomes a left-justified
      column and every profile section flows in a column to its right
      (Joshua, 2026-10-23); without art the body is the single column
      it has always been — no empty gutter. */
  const renderSeatCharacterBody = (arch: ArchetypeStatus) => {
    const isSeed = arch.depth <= 0
    const panelArt = resolveSeatPanel(arch)
    const main = (
      <>
        <AvatarSection arch={arch} onChanged={refreshArchetypes} showPanel={!panelArt} />
        <StrandBlendBars weights={arch.strand_weights} />
        {(arch.twigs ?? []).length > 0 && (
          <div className="ltwigs">
            <div className="lsect">Specializations</div>
            {(arch.twigs ?? []).map((t) => (
              <div key={t.twig_id} className="ltwig">
                <span className="lname">{t.display_name}</span>
                <span className="ldomain">
                  {t.domain_label}
                  {t.status === 'proposed' ? ' · proposed' : ''}
                </span>
              </div>
            ))}
          </div>
        )}
        <div className="lmarket">
          <div className="lsect">Marketplace</div>
          <div className="lstat">
            <span className="lname">Viability</span>
            <div className="lbar">
              <div className="lfill" style={{ width: `${arch.depth}%`, background: voiceColor(arch.id) }} />
            </div>
            <span className="lpct">{arch.depth}%</span>
          </div>
        </div>
        <YouEchoPanel archetypeId={arch.id} />
        {(() => {
          // Phase 5 — recent stories, true from state: the seat's live
          // threads (active, cast) with latest confirmed change. State
          // strings only, no generated prose. No threads (or no panel
          // data) renders nothing here, so the panel is identical to
          // its static frame.
          const panelThreads = treePanelThreads(treePanels, arch.id)
          if (panelThreads.length === 0) return null
          return (
            <div className="lthreads">
              <div className="lsect">Recent stories</div>
              {panelThreads.map((t) => (
                <div key={t.id} className="ltwig">
                  <span className="lname">{t.title || 'Untitled thread'}</span>
                  <span className="ldomain">{treePanelMeta(t)}</span>
                </div>
              ))}
            </div>
          )
        })()}
        {isSeed && (
          <button
            type="button"
            className="lcta"
            onClick={() => {
              // Seat-aimed upload (founder 2026-11-12): the sheet's own
              // upload item mounts AgentIntakeView with this seat's
              // fellowship name, so the copy and the review jump aim at
              // this seat. The generic intake (onNavigate('agent_intake'),
              // no seatName) is not used from a seat's profile.
              setSheetItem('upload')
            }}
          >
            Upload source materials to begin training ›
          </button>
        )}
      </>
    )
    if (!panelArt) {
      return <div>{main}</div>
    }
    return (
      <div className="lchar-cols">
        <div className="lchar-art">
          <img
            className="lavatar-panel"
            src={panelArt}
            alt={`${arch.display_name} — full portrait`}
          />
        </div>
        <div className="lchar-main">{main}</div>
      </div>
    )
  }

  /** Inline narrative panel under the tree — strand roots only, now that the
      you-node and the seats open sheets. */
  const renderPanel = () => {
    const d = sel ? findDatum(sel, up) : null
    // No selection — or a seat selected, which opens its sheet: the panel
    // is empty. (The old "Tap the trunk…" hint bar was removed 2026-11-12;
    // the panel box itself is hidden by showPanel below.)
    if (!d || d.archetype) {
      return null
    }
    const live = nodeById.get(sel!)
    const col = live ? strandCol(live) : TREE_DEFAULT_COLOR
    const raw = Math.max(0, d.depth ?? 0)
    const eff = effectiveDepth(d.depth, d.lastTended)
    const fallow = raw > 0.3 && eff < raw * 0.4
    const tag =
      d.id === 'you' ? 'THE SOURCE' : raw <= 0 ? 'SEED' : fallow ? 'FALLOW' : 'DEEPENING'
    return (
      <div>
        <h3>{d.name}</h3>
        <div className="ltag" style={{ color: col }}>
          {tag}
        </div>
        <p>“{d.narrative}”</p>
        {fallow && (
          <p className="lsub">You used to tend this — it is waiting, not gone. Pick it back up and it returns faster than it first grew.</p>
        )}
        {d.id !== 'you' && d.strand && d.id.startsWith('agent-') ? (
          <button
            type="button"
            className="lcta"
            onClick={() => setStrandPanelKey(designStrandKeyForTaxonomy(d.strand!))}
          >
            Talk with Weaver about {d.name} ›
          </button>
        ) : d.id !== 'you' ? (
          <button
            type="button"
            className="lcta"
            onClick={() => onNavigate('agent_intake')}
          >
            Upload source materials to begin training ›
          </button>
        ) : null}
      </div>
    )
  }

  /** The panel box shows only when there is panel content: the open
      strand interview, or a selected strand's narrative. With nothing
      selected — or a seat selected, which opens its sheet — the box is
      gone entirely (the old hint bar was removed 2026-11-12). */
  const panelDatum = sel ? findDatum(sel, up) : null
  const showPanel = !!strandPanelKey || (!!panelDatum && !panelDatum.archetype)

  /* ---------------- node sheet: menus + mounted views ---------------- */

  /** One directory row (YOU directory): sheet rows mount in-sheet
      (scoped when the row carries a scopeSeat), nav rows navigate the
      shell, inline/info rows expand in place — the old tree-options
      behavior, kept for Stats, the Living sky switches and the
      Snapshot era row — and the one
      action row (Log in / out) performs the shell's logout. */
  const renderDirectoryRow = (row: YouDirectoryRow) => {
    if (row.kind === 'action') {
      return (
        <button
          key={`action-${row.id}`}
          type="button"
          className="lrow"
          disabled={logoutBusy}
          onClick={() => {
            void handleDirectoryLogout()
          }}
        >
          <span>
            <span className="lrow-t">{row.title}</span>
            <span className="lrow-d">{logoutBusy ? 'Signing out…' : row.desc}</span>
          </span>
          <span className="lchev">›</span>
        </button>
      )
    }
    if (row.kind === 'sheet') {
      return (
        <button
          key={`sheet-${row.id}-${row.title}`}
          type="button"
          className="lrow"
          onClick={() => {
            // Any non-invitation row ends an invitation navigation
            // episode: a stale override must never resurrect.
            setTalkOverride(null)
            setSheetScopeSeat(row.scopeSeat ?? null)
            setSheetItem(row.id)
          }}
        >
          <span>
            <span className="lrow-t">{row.title}</span>
            <span className="lrow-d">{row.desc}</span>
          </span>
          <span className="lchev">›</span>
        </button>
      )
    }
    if (row.kind === 'nav') {
      return (
        <button
          key={`nav-${row.nav}-${row.title}`}
          type="button"
          className="lrow"
          onClick={() => {
            closeSheet()
            onNavigate(row.nav)
          }}
        >
          <span>
            <span className="lrow-t">{row.title}</span>
            <span className="lrow-d">{row.desc}</span>
          </span>
          <span className="lchev">›</span>
        </button>
      )
    }
    const open = legacyOpen === row.id
    return (
      <div key={`expand-${row.id}`}>
        <button
          type="button"
          className="lrow"
          aria-expanded={open}
          onClick={() => setLegacyOpen(open ? null : row.id)}
        >
          {row.kind === 'inline' && row.id === 'sky' ? (
            <span>
              <span className="lrow-t">{row.title}</span>
              <span className="lrow-d">{row.desc}</span>
            </span>
          ) : (
            <span>{row.title}</span>
          )}
          <span className="lchev">{open ? '‹' : '›'}</span>
        </button>
        {open && row.kind === 'inline' && row.id === 'stats' && renderStatsBlock()}
        {open && row.kind === 'inline' && row.id === 'sky' && renderSkyOptionsBlock()}
        {open && row.kind === 'info' && row.desc && <p className="lsub">{row.desc}</p>}
      </div>
    )
  }

  /** The YOU directory: the universal section, then the seven seat
      groups as a single-open accordion. Each expanded group opens
      with its scoped strip — one compact chip row mounting that
      seat's Today / Review / Upload inside this sheet — above the
      group's distinctive rows. Group headers carry the seat's logo
      (or the resolver's unrevealed placeholder) and its head tag,
      the same reveal discipline as the seat sheets. */
  const renderYouDirectory = () => {
    const directory = buildYouDirectory({ isAdmin: !!isAdmin })
    return (
      <div>
        {directory.universal.map(renderDirectoryRow)}
        {directory.groups.map((group) => {
          const arch = archetypes.find((a) => a.id === group.seatKey)
          const open = directoryGroup === group.seatKey
          return (
            <div key={group.seatKey} className="ldir-group">
              <button
                type="button"
                className="ldir-head"
                aria-expanded={open}
                onClick={() => setDirectoryGroup(open ? null : group.seatKey)}
              >
                {arch && (
                  <SeatAvatar
                    avatarUrl={resolveSeatLogo(arch)}
                    displayName={arch.display_name}
                    size={30}
                  />
                )}
                <span className="ldir-head-t">
                  <span className="lrow-t">
                    {group.verb} — {arch?.display_name ?? group.seatKey}
                  </span>
                  {arch && <span className="lrow-d">{seatHeadTag(arch)}</span>}
                </span>
                <span className="lchev">{open ? '‹' : '›'}</span>
              </button>
              {open && (
                <div className="ldir-body">
                  <div className="ldir-strip">
                    <span className="ldir-strip-l">
                      Through {arch?.display_name ?? group.seatKey}:
                    </span>
                    {(
                      [
                        ['today', 'Today'],
                        ['review', 'Review'],
                        ['upload', 'Upload'],
                      ] as Array<[NodeMenuItemId, string]>
                    ).map(([chipId, chipLabel]) => (
                      <button
                        key={chipId}
                        type="button"
                        className="ldir-chip"
                        onClick={() => {
                          setTalkOverride(null)
                          setSheetScopeSeat(group.seatKey)
                          setSheetItem(chipId)
                        }}
                      >
                        {chipLabel}
                      </button>
                    ))}
                  </div>
                  {group.rows.map(renderDirectoryRow)}
                </div>
              )}
            </div>
          )
        })}
      </div>
    )
  }

  /** The node's menu — the one grammar. Tapping a row mounts its view. */
  const renderNodeMenu = (node: TreeNodeRef) => {
    // The you-node's menu is the YOU directory (Section A).
    if (node.kind === 'you') return renderYouDirectory()
    // Navigation correction: seat nodes open their conversation
    // directly, so the seat menu is unreachable in practice; the
    // seat's secondary menu now lives in the compact head (M3). The
    // old seat-menu invitation row is deleted (its shortcut lives in
    // the head menu).
    const items = SEAT_MENU
    const extraItems = SEAT_SHEET_ITEMS[node.seatKey] ?? []
    const navItems = SEAT_NAV_ITEMS[node.seatKey] ?? []
    return (
      <div>
        {items.map((m) => (
          <button
            key={m.id}
            type="button"
            className="lrow"
            onClick={() => {
              // Any non-invitation row ends an invitation navigation
              // episode: a stale override must never resurrect.
              setTalkOverride(null)
              setSheetItem(m.id)
            }}
          >
            <span>
              <span className="lrow-t">{m.title}</span>
              <span className="lrow-d">{m.desc}</span>
            </span>
            <span className="lchev">›</span>
          </button>
        ))}
        {extraItems.map((m) => (
          <button
            key={m.id}
            type="button"
            className="lrow"
            onClick={() => {
              // Any non-invitation row ends an invitation navigation
              // episode: a stale override must never resurrect.
              setTalkOverride(null)
              setSheetItem(m.id)
            }}
          >
            <span>
              <span className="lrow-t">{m.title}</span>
              <span className="lrow-d">{m.desc}</span>
            </span>
            <span className="lchev">›</span>
          </button>
        ))}
        {navItems.map((m) => (
          <button
            key={m.id}
            type="button"
            className="lrow"
            onClick={() => {
              closeSheet()
              onNavigate(m.nav)
            }}
          >
            <span>
              <span className="lrow-t">{m.title}</span>
              <span className="lrow-d">{m.desc}</span>
            </span>
            <span className="lchev">›</span>
          </button>
        ))}
      </div>
    )
  }

  /** Honest empty state: no fake content, no demo data — later phases fill in. */
  const renderStillGrowing = (node: TreeNodeRef, item: NodeMenuItemId) => {
    const copy: Partial<Record<NodeMenuItemId, string>> = {}
    return (
      <div className="lgrow">
        <p className="lgrow-t">Still growing.</p>
        <p>{copy[item] ?? 'This corner of the tree is still growing.'}</p>
      </div>
    )
  }

  const renderSheetBody = () => {
    if (!sheetNode) return null
    if (!sheetItem) return renderNodeMenu(sheetNode)
    if (sheetItem === 'talk' && sheetNode.kind === 'seat') {
      // Merged Talk + Character: the seat's character card heads the conversation.
      const arch = archetypes.find((a) => a.id === sheetNode.seatKey)
      if (!arch) return renderStillGrowing(sheetNode, sheetItem)
      const chat = renderSheetContent?.(sheetNode, 'talk', {
        ...(talkOverride ? { conversationOverride: talkOverride } : {}),
        navNonce: talkNavNonce,
        onChatIdChange: setTalkChatId,
        onOpenMeeting: openMeeting,
      })
      return (
        <div>
          {renderCompactSeatHead(arch)}
          {chat ? <div className="lsheet-view">{chat}</div> : renderStillGrowing(sheetNode, 'talk')}
        </div>
      )
    }
    // YOU directory hand-off: on the you-sheet, a scoped mount (a
    // group's scoped strip, the Mint row) hands the provider a
    // synthetic seat node built from the same archetypes record the
    // real seat nodes are built from, so the provider's existing seat
    // branches mount (Today mode, scoped Review, aimed Upload, the
    // maverick Mint guard) with zero provider changes. The sheet's
    // chrome stays the YOU sheet's; the mounted views carry the
    // seat's identity themselves, as they do in seat sheets.
    let effectiveNode = sheetNode
    if (sheetNode.kind === 'you' && sheetScopeSeat) {
      const arch = archetypes.find((a) => a.id === sheetScopeSeat)
      if (arch) {
        effectiveNode = {
          kind: 'seat',
          seatKey: arch.id,
          fellowshipName: FELLOWSHIP_NAMES[arch.id] ?? arch.display_name,
          archetypeName: arch.display_name,
          avatarUrl: arch.avatar_url,
        }
      }
    }
    const content = renderSheetContent?.(effectiveNode, sheetItem, {
      onOpenMeeting: openMeeting,
    })
    if (content) return <div className="lsheet-view">{content}</div>
    return renderStillGrowing(sheetNode, sheetItem)
  }

  const sheetTitle = !sheetNode
    ? ''
    : sheetNode.kind === 'you'
      ? (initials ?? 'You')
      : sheetNode.fellowshipName
  const sheetSubtitle = !sheetNode || sheetNode.kind === 'you'
    ? 'The source'
    : sheetNode.archetypeName

  /**
   * Seat-talk sheet header actions (founder, 2026-11-12): Viability
   * sits at the top right, near the close control. The full character
   * has no separate link: the seat's display name in the identity row
   * IS the opener (same disclosure). Only for seat talk sheets; every
   * other sheet keeps the plain header. Viability keeps its label and
   * value; the "training comes first" caption that sat under the
   * value on seed seats was removed by the founder (2026-11-12,
   * header cleanup) — what Viability measures is unchanged.
   */
  const sheetArch =
    sheetNode?.kind === 'seat' && sheetItem === 'talk'
      ? (archetypes.find((a) => a.id === sheetNode.seatKey) ?? null)
      : null
  const sheetHeaderActions = sheetArch ? (
    <div className="lhead-viab">
      <span className="lhead-viab-l">Viability</span>
      <span className="lhead-viab-v">{sheetArch.depth}%</span>
    </div>
  ) : null

  // Living Sky (Increment 1, founder ruling 2026-11-16): the painted
  // scene is the tree's visual renderer — LivingSkyScene below — and
  // this view stays the controller. The badges the scene carries are
  // computed here, from the same live data and the same helpers the
  // computational nodes used: the attention "!" (markerTitle) and
  // invitation presence (invitationIndicatorLabel, driven ONLY by
  // invitation_count > 0 — absent fields mean "unknown", count 0
  // means authoritatively none; both render no indicator).
  const skyBadges: Record<string, SkyBadge> = {}
  for (const a of archetypes) {
    const m = attention?.markers[a.id]
    const showMarker = !!m?.attention
    const inviteLabel = invitationIndicatorLabel(
      FELLOWSHIP_NAMES[a.id] ?? a.display_name,
      m,
    )
    if (showMarker || inviteLabel) {
      skyBadges[a.id] = {
        attentionTitle: showMarker
          ? markerTitle(a.id, m!.reason, a.face_revealed === true)
          : undefined,
        inviteLabel,
        inviteCount: m?.invitation_count ?? 0,
      }
    }
  }

  // Seat marks for the scene's overlay (2026-12-11 live-expression
  // fix): the same resolveSeatLogo the sheets use, keyed by
  // archetype id — a met seat's logo, null for an unmet seat (the
  // scene then keeps the seat's initials in its disc). Without
  // this the arc rendered nothing at all: the overlay carried only
  // hit circles for the seats, on the retired assumption that the
  // paint held their emblems — the founder's painting holds none.
  const skySeatLogos: Record<string, string | null> = {}
  for (const a of archetypes) {
    skySeatLogos[a.id] = resolveSeatLogo(a)
  }

  // Home composition (founder, 2026-11-29): the conversation stands
  // below the tree — signing in lands in a conversation, no tap, no
  // sheet. The mount is the you-node talk surface with home
  // resolution, gated to the home view's RESTING state: no sheet
  // open, no meeting overlay, no strand panel. Gating is what keeps
  // the two mounts from ever fighting over one conversation — the
  // sheet's talk and this mount never coexist; while a sheet is
  // open the sheet owns talk, and when it closes this mount
  // re-resolves fresh (the draft store above survives the swap, so
  // an unsent draft is never lost to the transition).
  const homeResting = !sheetNode && !meetingSeat && !strandPanelKey
  const homeTalk = homeResting
    ? renderSheetContent?.({ kind: 'you' }, 'talk', {
        homeInline: true,
        onOpenMeeting: openMeeting,
      })
    : null

  return (
    <div
      className="ltree"
      style={{ boxSizing: 'border-box', width: '100%', maxWidth: 430, margin: '0 auto' }}
    >
      <style>{`
.ltree{box-sizing:border-box;width:100%;max-width:430px;margin:0 auto;background:#0b0a09;border:1px solid rgba(${TREE_DEFAULT_RGB},.25);border-radius:20px;padding:18px 12px 14px;color:#f5f0e8;font-family:system-ui,-apple-system,sans-serif;user-select:none;-webkit-user-select:none;-webkit-tap-highlight-color:transparent;overflow-x:clip}
.ltree *{box-sizing:border-box}

.lsvg{display:block;width:100%;height:auto}
.lnode{cursor:pointer}
.lnode circle.face{fill:#141210;stroke-width:1.8}
.lnode text{fill:#f5f0e8;text-anchor:middle;pointer-events:none}
.lnode .nm{font-size:9px;font-weight:700}
.lnode .bud{fill:#0b0a09;stroke-width:1.2}
.lnode .budt{font-size:8px;font-weight:800}
.lnarr{margin:10px 4px 0;background:rgba(245,240,232,.05);border:1px solid rgba(${TREE_DEFAULT_RGB},.3);border-radius:14px;padding:12px 14px;min-height:120px}
.lnarr h3{margin:0 0 3px;font-size:13.5px}
.lnarr .ltag{font-size:10.5px;font-weight:700;letter-spacing:.08em;margin-bottom:5px}
.lnarr p{margin:0;font-size:12px;line-height:1.6;color:rgba(245,240,232,.82);font-style:italic;overflow-wrap:break-word}
.lnarr .lnote{font-style:normal;color:rgba(245,240,232,.6);font-size:11.5px;margin-bottom:8px}
.lrow{display:flex;align-items:center;justify-content:space-between;width:100%;background:rgba(245,240,232,.05);border:1px solid rgba(${TREE_DEFAULT_RGB},.25);border-radius:10px;color:#f5f0e8;font-size:13px;font-weight:600;padding:10px 12px;min-height:44px;margin:0 0 6px;cursor:pointer;font-family:inherit;text-align:left}
.lrow:active{background:rgba(${TREE_DEFAULT_RGB},.15)}
.lrow .lchev{color:${TREE_DEFAULT_COLOR};font-weight:400}
.lback{background:none;border:none;color:${TREE_DEFAULT_COLOR};font-size:12px;font-weight:700;padding:2px 0 8px;min-height:44px;cursor:pointer;font-family:inherit}
.lcta{display:inline-flex;align-items:center;gap:6px;margin-top:10px;background:rgba(${TREE_DEFAULT_RGB},.12);border:1px solid rgba(${TREE_DEFAULT_RGB},.5);border-radius:10px;color:#f5f0e8;font-size:12.5px;font-weight:700;padding:10px 14px;min-height:44px;cursor:pointer;font-family:inherit}
.lcta:active{background:rgba(${TREE_DEFAULT_RGB},.25)}
.lsub{margin-top:10px;font-size:12px;color:rgba(245,240,232,.55);font-style:italic}
.lstats{margin-top:2px}
.lstat{display:flex;align-items:center;gap:8px;margin:7px 0;font-style:normal}
.lstat .ldot{width:9px;height:9px;border-radius:50%;flex:none}
.lstat .lname{font-size:12px;font-weight:600;color:#f5f0e8;min-width:86px}
.lstat .lpct{font-size:11px;color:rgba(245,240,232,.55);min-width:30px;text-align:right}
.lstat .lbar{flex:1;height:6px;border-radius:3px;background:rgba(245,240,232,.1);overflow:hidden}
.lstat .lfill{height:100%;border-radius:3px}
.lskyopts{margin-top:12px}
.lskyopt{display:flex;align-items:center;gap:9px;margin:9px 0;cursor:pointer;font-style:normal}
.lskyopt input{width:17px;height:17px;flex:none;accent-color:#c9a86a;cursor:pointer}
.lskyopt .lskyopt-t{font-size:12.5px;font-weight:600;color:#f5f0e8;flex:none}
.lskyopt .lskyopt-d{font-size:11.5px;color:rgba(245,240,232,.55)}
.lsect{margin:12px 0 4px;font-size:10.5px;font-weight:700;letter-spacing:.1em;color:rgba(${TREE_DEFAULT_RGB},.85);text-transform:uppercase}
.lblend{margin-top:2px}
.ltwigs{margin-top:2px}
.ltwig{display:flex;align-items:center;justify-content:space-between;background:rgba(245,240,232,.05);border:1px solid rgba(${TREE_DEFAULT_RGB},.2);border-radius:8px;padding:8px 10px;margin:5px 0;min-height:44px}
.ltwig .lname{font-size:12.5px;font-weight:600;color:#f5f0e8}
.ltwig .ldomain{font-size:11px;color:rgba(245,240,232,.55);font-style:italic}
.lmarket{margin-top:4px;border-top:1px solid rgba(${TREE_DEFAULT_RGB},.2);padding-top:2px}
.lavatar-sect{margin-top:2px}
.lavatar-row{display:flex;gap:12px;align-items:center;margin:6px 0}
.lavatar-ph{position:relative;flex:none;border-radius:50%;overflow:hidden}
.lavatar-qqq{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:800;letter-spacing:.08em;color:rgba(245,240,232,.75)}
.lavatar-img{flex:none;border-radius:50%;object-fit:cover;border:2px solid rgba(${TREE_DEFAULT_RGB},.5)}
.lchar-cols{display:flex;gap:12px;align-items:flex-start}
.lchar-art{flex:0 0 38%;min-width:0;padding-top:12px}
.lchar-main{flex:1 1 auto;min-width:0}
.lavatar-panel{display:block;width:100%;height:auto;max-width:100%;object-fit:contain;border-radius:12px;border:1px solid rgba(${TREE_DEFAULT_RGB},.25);margin:0}
.lavatar-meta{flex:1;min-width:0}
.lavatar-meta .lnote{margin:0}
.lavatar-btns{display:flex;gap:8px;flex-wrap:wrap;margin-top:4px}
.lavatar-btns .lcta{margin-top:6px}
.lavatar-upload{margin-top:8px}
.lavatar-input{width:100%;background:#0b0b0f;border:1px solid rgba(242,240,234,.2);border-radius:10px;padding:10px 14px;color:#f5f0e8;font-size:13px;font-family:inherit;min-height:44px;box-sizing:border-box}
.lavatar-input:focus{border-color:#e8c476;outline:none}
.lavatar-err{font-style:normal;color:#e89a9a;font-size:11.5px;margin:6px 0 0}
.lnarr{max-height:340px;overflow-y:auto}
.lrow-t{display:block;font-size:13.5px;font-weight:700;color:#f5f0e8}
.lrow-d{display:block;font-size:11.5px;font-weight:400;color:rgba(245,240,232,.55);margin-top:2px;line-height:1.45}
.llegacy{margin-top:6px}
.ldir-group{margin:0 0 6px}
.ldir-head{display:flex;align-items:center;gap:10px;width:100%;background:rgba(245,240,232,.05);border:1px solid rgba(${TREE_DEFAULT_RGB},.25);border-radius:10px;color:#f5f0e8;padding:8px 12px;min-height:44px;margin:0;cursor:pointer;font-family:inherit;text-align:left}
.ldir-head-t{flex:1;min-width:0}
.ldir-body{margin:6px 0 2px}
.ldir-strip{display:flex;align-items:center;flex-wrap:wrap;gap:6px;margin:0 0 8px}
.ldir-strip-l{font-size:10.5px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:rgba(${TREE_DEFAULT_RGB},.85)}
.ldir-chip{background:rgba(245,240,232,.08);border:1px solid rgba(${TREE_DEFAULT_RGB},.35);border-radius:999px;color:#f5f0e8;font-size:11.5px;font-weight:600;padding:5px 11px;min-height:30px;cursor:pointer;font-family:inherit}
.lgrow{padding:18px 6px;text-align:center}
.lgrow .lgrow-t{font-size:15px;font-weight:700;font-style:normal;color:#f5f0e8;margin-bottom:8px}
.lgrow p{font-style:normal;color:rgba(245,240,232,.6);font-size:13px;line-height:1.65;max-width:300px;margin-left:auto;margin-right:auto}
.lsheet-view{min-height:200px}
.lsheet-view .lsub{font-style:normal}
.lavatar-head{display:flex;gap:12px;align-items:center;margin-bottom:2px}
.lavatar-btn{background:none;border:0;padding:0;margin:0;cursor:pointer;flex:none;border-radius:50%;display:inline-flex;line-height:0}
.lname-btn{background:none;border:0;padding:0;margin:0;color:#f5f0e8;font-family:inherit;font-size:18px;font-weight:700;line-height:1.2;cursor:pointer;text-align:left;display:block}
.lname-btn:active{color:${TREE_DEFAULT_COLOR}}
.lhead-fullchar{flex:none;min-height:44px;padding:0 10px;background:rgba(${TREE_DEFAULT_RGB},.12);border:1px solid rgba(${TREE_DEFAULT_RGB},.5);border-radius:10px;color:#f5f0e8;font-size:12px;font-weight:700;cursor:pointer;font-family:inherit;white-space:nowrap}
.lhead-fullchar:active{background:rgba(${TREE_DEFAULT_RGB},.25)}
.lhead-viab{flex:none;text-align:right;line-height:1.3;min-width:52px}
.lhead-viab-l{display:block;font-size:9px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:rgba(245,240,232,.55)}
.lhead-viab-v{display:block;font-size:13px;font-weight:700;color:#f5f0e8}
.lavatar-head h3{margin:0}
.nsh-panel{user-select:text;-webkit-user-select:text}
.ltree-scene{width:min(100%,max(300px,36dvh));margin:0 auto}
.lhome-talk{margin-top:12px;border-top:1px solid rgba(${TREE_DEFAULT_RGB},.25);padding-top:12px}
      `}</style>
      {/* Living Sky (Increment 1): the painted scene replaces the
          computational SVG as the tree's renderer. The layout/braid
          machinery above stays in place — it still feeds the panels
          (nodeById) and is retired only in Increment 4, after a fresh
          no-other-consumer check.
          Home composition (2026-11-29): the scene is sized as the
          upper portion — its wrapper narrows the column so the
          painting's height lands near three-fifths of the viewport
          and the conversation below stands discoverable in the same
          scroll. The scaling is proportional (the scene's own
          aspect-ratio does the rest): the accepted geometry, every
          medallion, and every hit target scale together, nothing is
          cropped. The 300px floor keeps hit diameters at the 44px
          tap minimum (hit diameter is 15% of scene width). */}
      <div className="ltree-scene">
        <LivingSkyScene
          badges={skyBadges}
          seatLogos={skySeatLogos}
          userAvatarUrl={userAvatarUrl}
          youImgBroken={youImgBroken}
          onYouImgError={() => setYouImgBroken(true)}
          onTap={onTap}
          prefs={skyPrefs}
        />
      </div>
      {/* The draft store provider wraps the narrative panel AND the
          sheet (not the sheet body): NodeSheet renders nothing when
          closed, so a provider inside it would die on every close and
          lose every draft. Placed here it survives close/reopen,
          sheet-item switches, and seat switches — and it covers the
          strand panel's CouncilChat too (T12: the strand composer
          drafts in the same store as the sheet composer, keyed by its
          own conversation). It covers ONLY the Tree subtree, so
          workspace/console mounts never see it. */}
      <DraftStoreProvider userId={currentUserId ?? null}>
      {showPanel && (
        <div className="lnarr">
          {strandPanelKey ? (
            <StrandPanel
              strandKey={strandPanelKey}
              onClose={() => {
                setStrandPanelKey(null)
                setSel(null)
              }}
            />
          ) : (
            renderPanel()
          )}
        </div>
      )}
      {/* The home conversation (founder, 2026-11-29): mounted inline
          below the tree at the resting state, inside the same draft
          store the sheet's talk uses — one store, one draft per
          (conversation, seat), whichever mount is on screen. */}
      {homeTalk ? <div className="lhome-talk">{homeTalk}</div> : null}
      <NodeSheet
        open={!!sheetNode}
        onClose={closeSheet}
        // Seat sheets have no menu to return to (direct navigation):
        // the back control is gone and X closes to the Tree. The
        // you-node keeps its menu-back.
        onBack={
          sheetNode?.kind === 'you' && sheetItem
            ? () => {
                setSheetItem(null)
                setSheetScopeSeat(null)
              }
            : null
        }
        backLabel="Back to menu"
        title={sheetTitle}
        subtitle={sheetSubtitle}
        headerActions={sheetHeaderActions}
        headerContent={sheetArch ? renderSeatIdentityRow(sheetArch) : undefined}
      >
        {renderSheetBody()}
      </NodeSheet>
      </DraftStoreProvider>
      {meetingSeat && (
        <MeetingView
          archetypeId={meetingSeat}
          onClose={() => {
            setMeetingSeat(null)
            refreshAttention()
            refreshArchetypes()
          }}
        />
      )}
    </div>
  )
}
