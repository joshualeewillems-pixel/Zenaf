/**
 * Rumi's Garden — the Mentor's seat home.
 *
 * Tapping Rumi lands here (founder, 2026-11-30): his world on
 * the left, his conversation on the right, in the shared
 * SplitShell — the standing seat pattern (SEAT_HOME_NAV →
 * mentor). The world is the founder's own unified painting
 * (the v8 plate, recolored to the Zenaf register at his ask):
 * one painting carrying the pavilion, the paved path, the
 * bridge, the raked stone field and the tilled soil, with the
 * Living Sky behind its deckled edge and live water in its
 * channel. On it stands the visitor's REAL Vision Execution
 * record (founder ruling, 2026-11-30 — the garden shows
 * everything): every initiative a large tree, every project a
 * small bush, every task a bamboo stalk on the soil, its
 * height the conversation-data held against it; and on the
 * raked field the stone court — single stones and cairns
 * stacked where the Map collapses a project group. The read
 * is the Vision Map's own pipeline (gardenApi); if it fails,
 * the ground stands empty — a signed-in garden never renders
 * invented plantings.
 *
 * This surface writes NOTHING — the chat-is-the-work law
 * (founder, 2026-11-25): the garden is the metaphor, the
 * conversation is where anything about it is decided or
 * recorded. What a tap does is stage, never settle (tentative
 * population, founder ruling 2026-11-25): a planting, a court
 * stone, or the stream itself stages in Rumi's chat — its
 * real name and status on the staging chip, its focus riding
 * the turn context's factual entity fields — and setting it
 * down (a second tap, or the chip's own discard) removes it
 * silently.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import CouncilChat from '../chat/CouncilChat'
import type { CarriedSubject } from '../chat/stagedSubject'
import SeatGate from '../components/SeatGate'
import SplitShell from '../components/SplitShell'
import { useImagePreloadGate } from '../imagePreload'
import { SEAT_COLORS } from '../council/colors'
import mentorLogo from '../assets/seats/mentor-logo.png'
import GardenScene from './GardenScene'
import { fetchGardenData, type GardenData } from './gardenApi'
import { gardenPreloader } from './gardenPreload'
import {
  GARDEN_CONVERSATION_ID,
  focusLabel,
  gardenChatContext,
  type GardenFocus,
} from './gardenLogic'

export default function GardenView({
  arriveSubject,
  onArriveSubjectConsumed,
}: {
  /** Subject carriage (Consolidation Rulings 2026-12-02, ruling
   *  9): a guest followed out of the Palace hands its subject
   *  through the door; the Garden stages that same planting on
   *  arrival, exactly as a tap on it would. Consumed once. */
  arriveSubject?: CarriedSubject | null
  onArriveSubjectConsumed?: () => void
} = {}) {
  const assetsReady = useImagePreloadGate(gardenPreloader)
  const [staged, setStaged] = useState<GardenFocus | null>(null)
  const [data, setData] = useState<GardenData | null>(null)

  /* The live read: the visitor's real record, fail-soft to an
   * empty ground (gardenApi) — never fixtures. */
  useEffect(() => {
    let live = true
    void fetchGardenData().then((d) => {
      if (live) setData(d)
    })
    return () => {
      live = false
    }
  }, [])

  const layout = useMemo(() => data?.layout ?? null, [data])

  /* Arrival: once the ground is laid out, stage the carried
   * planting if it stands on this ground, and hand the carriage
   * back either way — a subject this ground does not hold simply
   * does not stage, and the landing is the plain garden. */
  const arrivalHandledRef = useRef<CarriedSubject | null>(null)
  useEffect(() => {
    if (!arriveSubject || !layout) return
    if (arrivalHandledRef.current === arriveSubject) return
    arrivalHandledRef.current = arriveSubject
    const veType = arriveSubject.entityType
    if (veType === 'initiative' || veType === 'project' || veType === 'task') {
      const stands = layout.plantings.some((p) => p.veType === veType && p.id === arriveSubject.entityId)
      if (stands) setStaged({ kind: 'planting', veType, id: arriveSubject.entityId })
    }
    onArriveSubjectConsumed?.()
  }, [arriveSubject, layout, onArriveSubjectConsumed])

  if (!assetsReady) {
    return (
      <div className="flex-1 p-6">
        <SeatGate
          logo={mentorLogo}
          color={SEAT_COLORS.mentor}
          label="Preparing the Garden…"
          testId="garden-preload-gate"
        />
      </div>
    )
  }

  const world = (
    <section aria-label="Rumi's Garden" className="relative min-h-full bg-stone-950/60 min-[1024px]:h-full">
      <GardenScene staged={staged} onStage={setStaged} layout={layout} />
    </section>
  )

  const conversation = (
    <div className="p-3">
      <div className="rounded-2xl border border-stone-700/60 bg-stone-900/70 p-2">
        <CouncilChat
          environment="workspace"
          initialArchetypeId="mentor"
          conversationId={GARDEN_CONVERSATION_ID}
          context={gardenChatContext(staged)}
          stagedLabel={staged ? focusLabel(layout, staged) : null}
          onStagedClear={() => setStaged(null)}
        />
      </div>
    </div>
  )

  return <SplitShell left={world} right={conversation} storageKey="rumi-garden" />
}
