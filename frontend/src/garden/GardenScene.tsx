/**
 * The Garden scene — one painting, layered only where the
 * system has something of its own to add (the standing rule
 * from the founder's v7/v8 compositions: scenery is ONE
 * painting; layers are for system artifacts only).
 *
 * Back to front:
 *  1. The Living Sky plate — it shows through the painting's
 *     transparent surround, so the garden sits on the sky
 *     around its deckled edge.
 *  2. The animated water, masked strictly to the channel
 *     mask — in at the top entry, under the bridge, out the
 *     bottom mouth, nowhere else (gardenWater.ts).
 *  3. The founder's v8 plate — pavilion, paved path, bridge,
 *     raked field and soil all painted in, in the Zenaf
 *     register.
 *  4. The system artifacts: the six planted fixture works in
 *     the furrows and the five stones on the raked field.
 *
 * A tap on a work, a stone, or the stream stages it in Rumi's
 * conversation tentatively (the view owns the staging state);
 * a second tap on the staged thing sets it down. Nothing here
 * writes anything. No labels, no cards, no prose on the scene.
 */
import { useEffect, useRef } from 'react'
import skyPlate from '../assets/living-sky/plate.webp'
import gardenPlate from './assets/garden-plate.webp'
import channelMaskUrl from './assets/channel-mask.png'
import tokenGrowing from './assets/token-growing.png'
import tokenPotted from './assets/token-potted.png'
import tokenResting from './assets/token-resting.png'
import tokenSettled from './assets/token-settled.png'
import tokenSprout from './assets/token-sprout.png'
import stoneAngular from './assets/stone-angular.png'
import stoneChunk from './assets/stone-chunk.png'
import stoneMedium from './assets/stone-medium.png'
import stoneRound from './assets/stone-round.png'
import stoneSmall from './assets/stone-small.png'
import { createGardenWater } from './gardenWater'
import {
  GARDEN_STONES,
  GARDEN_WORKS,
  STREAM_CENTERLINE,
  STREAM_LABEL,
  sameFocus,
  type GardenFocus,
  type GardenTokenKind,
} from './gardenLogic'

export const PLATE_W = 941
export const PLATE_H = 1672

const TOKEN_URLS: Record<GardenTokenKind, string> = {
  sprout: tokenSprout,
  growing: tokenGrowing,
  settled: tokenSettled,
  resting: tokenResting,
  potted: tokenPotted,
}

const STONE_URLS: Record<string, string> = {
  round: stoneRound,
  angular: stoneAngular,
  chunk: stoneChunk,
  medium: stoneMedium,
  small: stoneSmall,
}

/** The stone sprites were painted cool grey; a warm wash brings
 *  them into the plate's family (its bank stones are warm
 *  beige) without repainting them. */
const STONE_WARMTH = 'sepia(0.32) saturate(0.85) brightness(1.04)'

const streamPathD =
  'M ' + STREAM_CENTERLINE.map(([x, y]) => `${(x * PLATE_W).toFixed(1)} ${(y * PLATE_H).toFixed(1)}`).join(' L ')

export default function GardenScene({
  staged,
  onStage,
}: {
  staged: GardenFocus | null
  onStage: (focus: GardenFocus | null) => void
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    let water: ReturnType<typeof createGardenWater> | null = null
    let disposed = false
    const mask = new Image()
    mask.onload = () => {
      if (disposed) return
      water = createGardenWater(canvas, mask)
      water.start()
    }
    mask.src = channelMaskUrl
    return () => {
      disposed = true
      water?.stop()
    }
  }, [])

  const toggle = (focus: GardenFocus) => {
    onStage(sameFocus(staged, focus) ? null : focus)
  }

  return (
    <div
      data-testid="garden-scene"
      className="relative mx-auto w-full select-none"
      style={{ maxWidth: 520, aspectRatio: `${PLATE_W} / ${PLATE_H}` }}
    >
      <img
        src={skyPlate}
        alt=""
        aria-hidden="true"
        draggable={false}
        className="absolute inset-0 h-full w-full object-cover"
      />
      <canvas
        ref={canvasRef}
        data-testid="garden-water"
        aria-hidden="true"
        className="absolute inset-0 h-full w-full"
      />
      <img
        src={gardenPlate}
        alt="Rumi's garden — a painted garden with a pavilion, a stream under a bridge, tilled soil and a raked stone field"
        draggable={false}
        className="absolute inset-0 h-full w-full"
      />

      {/* The stream's own tap target: a wide invisible stroke
          following the channel's centreline. */}
      <svg
        viewBox={`0 0 ${PLATE_W} ${PLATE_H}`}
        className="absolute inset-0 h-full w-full"
        aria-hidden="false"
      >
        <g
          role="button"
          tabIndex={0}
          aria-label={STREAM_LABEL}
          aria-pressed={staged?.kind === 'stream'}
          data-testid="garden-stream"
          style={{ cursor: 'pointer', outline: 'none' }}
          onClick={() => toggle({ kind: 'stream' })}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault()
              toggle({ kind: 'stream' })
            }
          }}
        >
          <path
            d={streamPathD}
            fill="none"
            stroke="rgba(0,0,0,0)"
            strokeWidth={64}
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ pointerEvents: 'stroke' }}
          />
        </g>
      </svg>

      {GARDEN_WORKS.map((work) => {
        const isStaged = staged?.kind === 'work' && staged.id === work.id
        return (
          <button
            key={work.id}
            type="button"
            data-testid={`garden-work-${work.id}`}
            aria-label={work.name}
            aria-pressed={isStaged}
            onClick={() => toggle({ kind: 'work', id: work.id })}
            className="absolute -translate-x-1/2 -translate-y-1/2 cursor-pointer border-0 bg-transparent p-0"
            style={{
              left: `${work.x * 100}%`,
              top: `${work.y * 100}%`,
              width: `${work.width * 100}%`,
              filter: isStaged
                ? 'drop-shadow(0 0 10px rgba(146,182,146,0.95)) drop-shadow(0 0 3px rgba(146,182,146,0.9))'
                : undefined,
            }}
          >
            <img src={TOKEN_URLS[work.token]} alt="" draggable={false} className="block w-full" />
          </button>
        )
      })}

      {GARDEN_STONES.map((stone) => {
        const isStaged = staged?.kind === 'stone' && staged.id === stone.id
        return (
          <button
            key={stone.id}
            type="button"
            data-testid={`garden-stone-${stone.id}`}
            aria-label={stone.label}
            aria-pressed={isStaged}
            onClick={() => toggle({ kind: 'stone', id: stone.id })}
            className="absolute -translate-x-1/2 -translate-y-1/2 cursor-pointer border-0 bg-transparent p-0"
            style={{
              left: `${stone.x * 100}%`,
              top: `${stone.y * 100}%`,
              width: `${stone.width * 100}%`,
              filter: isStaged
                ? `${STONE_WARMTH} drop-shadow(0 0 10px rgba(146,182,146,0.95))`
                : STONE_WARMTH,
            }}
          >
            <img src={STONE_URLS[stone.sprite]} alt="" draggable={false} className="block w-full" />
          </button>
        )
      })}
    </div>
  )
}
