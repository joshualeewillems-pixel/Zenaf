/**
 * Lucian's Workshop — the staging logic (Kintsugi pass,
 * 2026-11-30).
 *
 * The workshop plate is ONE painting: a workbench holding a
 * broken bowl, a vessel mended with gold seams, and an unbroken
 * vessel, with shards, brushes, and a dish of gold at the side.
 * Three pieces on it are tappable — objects, never stages of a
 * repair (the consultation's discipline: focus ids name things,
 * not processes). The shards, the gold, and the brushes are
 * painted but deliberately NOT tappable in this first build: the
 * shards overlap the broken bowl as a starting point, and the
 * tools are the easiest objects to mistake for actions.
 *
 * A tap stages the piece in Lucian's conversation tentatively
 * (tentative population, founder ruling 2026-11-25): the staged
 * piece's plain name stands as a chip above the composer, and its
 * focus id rides the next sent turn's context — where the server
 * validates it against the same closed set
 * (local_ai/conversation/workshop_room.py) and scrubs anything
 * else. Staging writes nothing, sends nothing, and settles
 * nothing; tapping another piece replaces it, and setting it
 * down (the chip's dismissal) discards it silently.
 */

import {
  stagedSubjectContext,
  type CarriedSubject,
} from '../chat/stagedSubject'

export type WorkshopFocus = 'broken_bowl' | 'seamed_vessel' | 'whole_vessel'

export interface WorkshopPiece {
  focus: WorkshopFocus
  /** The piece's plain name — what the staging chip shows. */
  label: string
  /** Hotspot centre and radii, as fractions of the plate. */
  cx: number
  cy: number
  rx: number
  ry: number
}

/** The closed focus set — pinned to the server's
 *  (workshop_room._FOCUS_PHRASES) by both suites. */
export const WORKSHOP_PIECES: WorkshopPiece[] = [
  {
    focus: 'broken_bowl',
    label: 'the broken bowl',
    cx: 0.235,
    cy: 0.665,
    rx: 0.155,
    ry: 0.115,
  },
  {
    focus: 'seamed_vessel',
    label: 'the vessel with the gold seam',
    cx: 0.5,
    cy: 0.595,
    rx: 0.105,
    ry: 0.115,
  },
  {
    focus: 'whole_vessel',
    label: 'the unbroken vessel',
    cx: 0.79,
    cy: 0.565,
    rx: 0.095,
    ry: 0.165,
  },
]

const FOCUS_SET: ReadonlySet<string> = new Set(WORKSHOP_PIECES.map((p) => p.focus))

export function isWorkshopFocus(value: unknown): value is WorkshopFocus {
  return typeof value === 'string' && FOCUS_SET.has(value)
}

export function pieceForFocus(focus: WorkshopFocus): WorkshopPiece {
  return WORKSHOP_PIECES.find((p) => p.focus === focus) as WorkshopPiece
}

/** The turn context the workshop chat carries: the sheet names
 *  the surface; the staged piece rides only while it stands
 *  staged. A subject the visitor carried in through the door
 *  (subject carriage, founder ruling 2026-12-02) rides the same
 *  construction as an entity — the shared seam every other seat
 *  world stages through — alongside or instead of a piece: the
 *  view keeps the two stagings exclusive (the last thing placed
 *  on the bench is the thing that stands), so a sent turn never
 *  names both. The server resolves the entity owner-scoped
 *  through subject_context.py, which admits this sheet. */
export function workshopChatContext(
  staged: WorkshopFocus | null,
  arrived?: CarriedSubject | null,
): Record<string, unknown> {
  return stagedSubjectContext('lucian_workshop', {
    entityType: arrived?.entityType ?? null,
    entityId: arrived?.entityId ?? null,
    focusKey: 'workshop_focus',
    focusValue: staged,
  })
}

/** The carried subject's chip name. The workshop holds no record
 *  of its own and reads no store, so it cannot name the subject's
 *  title the way the record-holding worlds do — the chip names
 *  what the visitor did, in plain words: the kind of thing they
 *  brought with them to the bench. The record's own name reaches
 *  Lucian server-side, through the subject block. */
export function arrivedSubjectLabel(arrived: CarriedSubject): string {
  return `the ${arrived.entityType} you brought with you`
}
