/**
 * Staged-subject construction — the ONE shared builder for the
 * tap→staged-subject seam (Visual Convergence consolidation,
 * finding S3 of the 2026-12-02 investigation).
 *
 * Every seat world stages a tapped object tentatively the same
 * way: a chip in the chat (carried by CouncilChat's stagedLabel)
 * and a `context` object on the next sent turn. Before this
 * module, each world hand-rolled that context object — three in
 * private logic builders (Atelier, Workshop, Garden) and four
 * inline in their views (Campaign Board, Living Palace, Bench,
 * Jynx Scroll). The construction is now one function,
 * parameterised by the world's sheet_type and its per-seat
 * staged data; the per-world builders that remain are thin
 * adapters mapping their own focus types onto this spec, and
 * hold no construction logic of their own.
 *
 * The staged subject is exactly one of:
 *  - nothing staged — the context is the sheet alone;
 *  - an entity — `entity_type` + `entity_id`, the record the
 *    tap staged (including synthetic entities a world stages,
 *    e.g. the Garden's stream as entity_type 'garden_feature');
 *  - a surface focus — a closed-set focus value under the
 *    world's own focus key (`workshop_focus`, `palace_focus`),
 *    which may ride ALONGSIDE an entity (the Palace's room and
 *    floor layers carry both; its `guest:<seat>` foci are focus
 *    values of exactly this shape);
 *  - extra turn fields a world attaches to an entity context
 *    (the Campaign Board's provisional-timeframe intent).
 *
 * Behaviour is pinned seat-by-seat in stagedSubject.test.ts:
 * every context this helper produces for a representative staged
 * subject is deep-equal to the object the hand-rolled builder it
 * replaced produced.
 */

/**
 * A subject carried across a world boundary — the entity a
 * cross-environment follow hands through the door (Visual Program
 * Consolidation Rulings, 2026-12-02, ruling 9: subject carriage is
 * repaired first). The source world names the entity it was
 * showing; the destination stages/selects that same entity in its
 * own idiom on arrival, through this module's construction. No
 * store, no new navigation: the carriage is a prop handed down at
 * mount and consumed once by the destination.
 */
export interface CarriedSubject {
  entityType: string
  entityId: string
}

export interface StagedSubject {
  /** The staged record's type, carried as `entity_type`. */
  entityType?: string | null
  /** The staged record's id, carried as `entity_id`. */
  entityId?: string | null
  /** The world's focus field name (e.g. 'palace_focus'). */
  focusKey?: string
  /** The staged focus value (e.g. 'scales', 'guest:weaver'). */
  focusValue?: string | null
  /** Additional turn fields, merged after entity and focus. */
  extra?: Record<string, unknown>
}

/**
 * Build the chat-turn context for a staged subject on the world
 * named by `sheetType`. With no staged subject (null/omitted, or
 * a spec carrying nothing), the context is the sheet alone.
 */
export function stagedSubjectContext(
  sheetType: string,
  staged?: StagedSubject | null,
): Record<string, unknown> {
  const context: Record<string, unknown> = { sheet_type: sheetType }
  if (!staged) return context
  if (staged.entityType != null) context.entity_type = staged.entityType
  if (staged.entityId != null) context.entity_id = staged.entityId
  if (staged.focusKey && staged.focusValue != null) {
    context[staged.focusKey] = staged.focusValue
  }
  if (staged.extra) Object.assign(context, staged.extra)
  return context
}
