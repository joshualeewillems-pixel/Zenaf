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
 * channel. On it stand the system artifacts: the Living Garden
 * Scene 1 fixture's six planted works in the furrows and five
 * stones on the raked field.
 *
 * This surface writes NOTHING — the chat-is-the-work law
 * (founder, 2026-11-25): the garden is the metaphor, the
 * conversation is where anything about it is decided or
 * recorded. What a tap does is stage, never settle (tentative
 * population, founder ruling 2026-11-25): a work, a stone, or
 * the stream itself stages in Rumi's chat — its name on the
 * staging chip, its focus riding the turn context's factual
 * line — and setting it down (a second tap, or the chip's own
 * discard) removes it silently. The fixture is a fixture: the
 * staged ids name Scene 1 formations, not records, and no
 * store is asked to resolve them.
 */
import { useState } from 'react'
import CouncilChat from '../chat/CouncilChat'
import SeatGate from '../components/SeatGate'
import SplitShell from '../components/SplitShell'
import { useImagePreloadGate } from '../imagePreload'
import { SEAT_COLORS } from '../council/colors'
import mentorLogo from '../assets/seats/mentor-logo.png'
import GardenScene from './GardenScene'
import { gardenPreloader } from './gardenPreload'
import {
  GARDEN_CONVERSATION_ID,
  focusLabel,
  gardenChatContext,
  type GardenFocus,
} from './gardenLogic'

export default function GardenView() {
  const assetsReady = useImagePreloadGate(gardenPreloader)
  const [staged, setStaged] = useState<GardenFocus | null>(null)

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
      <GardenScene staged={staged} onStage={setStaged} />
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
          stagedLabel={staged ? focusLabel(staged) : null}
          onStagedClear={() => setStaged(null)}
        />
      </div>
    </div>
  )

  return <SplitShell left={world} right={conversation} storageKey="rumi-garden" />
}
