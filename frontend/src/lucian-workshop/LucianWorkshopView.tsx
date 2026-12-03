/**
 * Lucian's Workshop — the kintsugi maker's bench (Kintsugi pass,
 * 2026-11-30).
 *
 * Lucian's seat home: tapping his tree node lands here
 * (LivingTree's SEAT_HOME_NAV → ambassador), on the standing
 * split — his world on the left, his conversation on the right,
 * each pane scrolling on its own. The reframing amendment
 * (founder direction, 2026-11-29: "Lucian will be our kintsugi
 * maker rather than using the metaphor of a tea ceremony")
 * retires the tea pavilion's metaphor layer; what stands here is
 * the workshop that replaces it.
 *
 * The world is ONE painting (founder's standing lesson, learned
 * across the 2026-11-29 composite failures: scenery is one
 * painting that shares light, palette, and hand — layers are for
 * system artifacts only). GPT painted it whole in the Zenaf
 * watercolor register: a workbench in window light, shelves of
 * quiet vessels behind, and on the bench a broken bowl with its
 * pieces resting apart, a vessel mended with gold seams on its
 * stand, and an unbroken vessel — broken and whole things resting
 * in the same light. Nothing is composited, nothing is redrawn.
 *
 * The plate is a metaphor surface only. It holds no data, reads
 * no store, and keeps no record of the pieces. Three pieces are
 * tappable — the bowl, the seamed vessel, the whole vessel — and
 * a tap does exactly what a tap does in every seat world
 * (tentative population, founder ruling 2026-11-25): it stages
 * the piece in Lucian's conversation, as a quiet chip naming it
 * and as the turn context's workshop_focus, which the server
 * validates against the same closed set before it joins a sent
 * turn's snapshot. A tap writes nothing, settles nothing, and is
 * NOT consent to mend — the piece is an optional subject placed
 * on the bench between them, and setting it down discards it
 * silently. The shards, the gold dish, and the brushes are
 * painted but not tappable in this first build: the tools are
 * the easiest objects to mistake for actions.
 *
 * What Lucian can do here is what his conversation already does —
 * the workshop advertises nothing beyond it (the amendment's gold
 * rule rides in his turn context, server-side: the gold is the
 * visitor's own words and choices, and he mends with them, never
 * for them).
 *
 * Subject carriage (founder ruling, 2026-12-02, calling the
 * question PR #563 flagged): the workshop CAN receive what the
 * visitor brings. A subject carried through the door is staged in
 * Lucian's conversation through the same shared seam the other
 * seat worlds use — the existing chip above the composer and
 * entity_type/entity_id on the next turn's context, which the
 * server resolves owner-scoped into his attention. The pieces
 * remain pure metaphor and the plate holds no record; what
 * arrives is the visitor's own subject, placed on the bench
 * between them exactly as a tapped piece is — tentatively, and
 * setting it down (or tapping a piece) discards it silently.
 */
import { useEffect, useRef, useState } from 'react'
import CouncilChat from '../chat/CouncilChat'
import type { CarriedSubject } from '../chat/stagedSubject'
import SeatGate from '../components/SeatGate'
import SplitShell from '../components/SplitShell'
import { useImagePreloadGate } from '../imagePreload'
import { SEAT_COLORS } from '../council/colors'
import {
  WORKSHOP_PIECES,
  arrivedSubjectLabel,
  pieceForFocus,
  workshopChatContext,
  type WorkshopFocus,
} from './workshopLogic'
import { workshopPreloader } from './workshopPreload'
import ambassadorLogo from '../assets/seats/ambassador-logo.png'
import workshopPlate from './assets/workshop-plate.webp'

const LUCIAN = SEAT_COLORS.ambassador
const CONVERSATION_ID = 'lucian:workshop'

export default function LucianWorkshopView({
  arriveSubject,
  onArriveSubjectConsumed,
}: {
  /** Subject carriage (Consolidation Rulings 2026-12-02, ruling
   *  9; Workshop reception ruled 2026-12-02): a guest followed out
   *  of the Palace hands its subject through the door; the
   *  Workshop stages that same entity in Lucian's conversation on
   *  arrival, exactly as the other seat worlds stage theirs.
   *  Consumed once. */
  arriveSubject?: CarriedSubject | null
  onArriveSubjectConsumed?: () => void
} = {}) {
  const [staged, setStaged] = useState<WorkshopFocus | null>(null)
  /** The carried subject standing staged, once it has arrived.
   *  The bench holds one staged thing at a time: tapping a piece
   *  replaces the arrival, and the arrival replaces any piece. */
  const [arrived, setArrived] = useState<CarriedSubject | null>(null)

  /* Arrival: the workshop stands over no local record to check
   * the subject against, so it stages on arrival itself — the
   * server is the resolving authority (owner-scoped, exactly as
   * elsewhere; an unresolved subject simply yields no subject
   * block in Lucian's turn, never a wrong one). Hand the carriage
   * back either way, exactly once. */
  const arrivalHandledRef = useRef<CarriedSubject | null>(null)
  useEffect(() => {
    if (!arriveSubject) return
    if (arrivalHandledRef.current === arriveSubject) return
    arrivalHandledRef.current = arriveSubject
    setArrived(arriveSubject)
    setStaged(null)
    onArriveSubjectConsumed?.()
  }, [arriveSubject, onArriveSubjectConsumed])
  /** The door (founder, 2026-11-28): the world's imagery warms
   *  behind Lucian's pulsing logo before the bench paints, so the
   *  scene never arrives piece by piece. The ceiling is a mercy —
   *  a stalled asset opens the door anyway rather than trapping
   *  the visitor outside. Once warm, re-entry never waits. */
  const assetsReady = useImagePreloadGate(workshopPreloader)

  if (!assetsReady) {
    return (
      <div className="flex-1 p-6">
        <SeatGate
          logo={ambassadorLogo}
          color={LUCIAN}
          label="Preparing the Workshop…"
          testId="workshop-preload-gate"
        />
      </div>
    )
  }

  const world = (
    <div className="p-3">
      <h2 className="sr-only">Lucian&rsquo;s workshop</h2>
      <div className="relative overflow-hidden rounded-2xl border border-stone-700/60">
        <img
          src={workshopPlate}
          alt="Lucian's workbench: a broken bowl with its pieces resting apart, a vessel mended with gold seams, and an unbroken vessel, in window light"
          className="block h-auto w-full select-none"
          draggable={false}
        />
        {WORKSHOP_PIECES.map((piece) => {
          const isStaged = staged === piece.focus
          return (
            <button
              key={piece.focus}
              type="button"
              aria-label={piece.label}
              aria-pressed={isStaged}
              data-focus={piece.focus}
              onClick={() => {
                setArrived(null)
                setStaged(isStaged ? null : piece.focus)
              }}
              className="absolute -translate-x-1/2 -translate-y-1/2 cursor-pointer rounded-[50%] outline-none transition-shadow focus-visible:ring-2 focus-visible:ring-offset-0"
              style={{
                left: `${piece.cx * 100}%`,
                top: `${piece.cy * 100}%`,
                width: `${piece.rx * 200}%`,
                height: `${piece.ry * 200}%`,
                boxShadow: isStaged
                  ? `0 0 0 2px ${LUCIAN}, inset 0 0 0 2px ${LUCIAN}55, 0 0 24px ${LUCIAN}44`
                  : undefined,
                ['--tw-ring-color' as string]: LUCIAN,
              }}
            />
          )
        })}
      </div>
    </div>
  )

  const conversation = (
    <div className="p-3 space-y-3">
      <div className="rounded-2xl border border-stone-700/60 bg-stone-900/70 p-2">
        <CouncilChat
          key={CONVERSATION_ID}
          environment="workspace"
          initialArchetypeId="ambassador"
          conversationId={CONVERSATION_ID}
          context={workshopChatContext(staged, arrived)}
          stagedLabel={
            arrived
              ? arrivedSubjectLabel(arrived)
              : staged
                ? pieceForFocus(staged).label
                : null
          }
          onStagedClear={() => {
            setStaged(null)
            setArrived(null)
          }}
        />
      </div>
    </div>
  )

  return <SplitShell left={world} right={conversation} storageKey="lucian-workshop" />
}
