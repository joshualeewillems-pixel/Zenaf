/**
 * The Garden scene — one painting, layered only where the
 * system has something of its own to add (the standing rule
 * from the founder's v7/v8 compositions: scenery is ONE
 * painting; layers are for system artifacts only).
 *
 * The painting COVERS its viewport (founder correction,
 * 2026-11-30): it bleeds off all four edges of a phone screen
 * rather than sitting inside the frame like a picture on a
 * wall. The whole stack — sky, water, plate, works, stones,
 * the stream's hit-path — lives in plate space inside one
 * layer, and the layer is placed by the single cover transform
 * (gardenLogic.gardenCoverTransform), so every placement stays
 * registered to the painting at any viewport aspect.
 *
 * Back to front:
 *  1. The Living Sky — the living-sky plate, full-bleed across
 *     the whole viewport as the scene's backdrop, with the
 *     sky's own sun and moon standing over it (GardenSky: the
 *     Tree's astronomy and geometry, not a second celestial
 *     system; founder correction, 2026-11-30). Any pixel
 *     the painting doesn't cover is sky, never a solid fill;
 *     the sky also shows through the painting's own
 *     transparent surround, around its deckled edge — the
 *     surround is transparent by the plate's design so the
 *     sky stands there. (In the shipped build this layer was
 *     painted over by the stream's unconverted mask — see
 *     gardenStream.ts — and a flat teal void stood in its
 *     place; founder correction, 2026-11-30.)
 *  2. Aria's water — the Resonance Atelier's field engine —
 *     masked strictly to the channel mask: in at the top
 *     entry, under the bridge, out the bottom mouth, nowhere
 *     else (gardenStream.ts).
 *  3. The founder's v8 plate — pavilion, paved path, bridge,
 *     raked field and soil all painted in, in the Zenaf
 *     register.
 *  4. The system artifacts: the visitor's REAL Vision
 *     Execution record, laid out by gardenLogic from the live
 *     read — trees, bushes and bamboo stalks on the soil (the
 *     vegetation grammar), the stone court with its cairns on
 *     the raked field. The painting itself carries no data.
 *
 * A tap on a planting, a court stone, or the stream stages it
 * in Rumi's conversation tentatively (the view owns the
 * staging state); a second tap on the staged thing sets it
 * down. Nothing here writes anything. No labels, no cards, no
 * prose on the scene.
 */
import { useEffect, useRef, useState } from 'react'
import skyPlate from '../assets/living-sky/plate.webp'
import gardenPlate from './assets/garden-plate.webp'
import channelMaskUrl from './assets/channel-mask.png'
import plantBamboo from './assets/plant-bamboo.webp'
import plantBush from './assets/plant-bush.webp'
import plantTree from './assets/plant-tree.webp'
import { CairnStoneSprite } from '../vision-map/CairnStoneSprite'
import { createGardenStream } from './gardenStream'
import './garden.css'
import GardenSky from './GardenSky'
import {
  PLATE_H,
  PLATE_W,
  STREAM_CENTERLINE,
  STREAM_LABEL,
  gardenCoverTransform,
  sameFocus,
  type GardenFocus,
  type GardenForm,
  type GardenLayout,
} from './gardenLogic'

export { PLATE_H, PLATE_W }

const PLANT_URLS: Record<GardenForm, string> = {
  tree: plantTree,
  bush: plantBush,
  bamboo: plantBamboo,
}

/** The stone sprites were painted cool grey; a warm wash brings
 *  them into the plate's family (its bank stones are warm
 *  beige) without repainting them. */
const STONE_WARMTH = 'sepia(0.32) saturate(0.85) brightness(1.04)'

const streamPathD =
  'M ' + STREAM_CENTERLINE.map(([x, y]) => `${(x * PLATE_W).toFixed(1)} ${(y * PLATE_H).toFixed(1)}`).join(' L ')

function initialViewport(): { w: number; h: number } {
  if (typeof window !== 'undefined' && window.innerWidth > 0 && window.innerHeight > 0) {
    return { w: window.innerWidth, h: window.innerHeight }
  }
  return { w: PLATE_W, h: PLATE_H }
}

export default function GardenScene({
  staged,
  onStage,
  layout,
}: {
  staged: GardenFocus | null
  onStage: (focus: GardenFocus | null) => void
  /** The live layout over the visitor's real record; null
   *  while the read is in flight — the ground stands empty
   *  rather than dressed in anything invented. */
  layout: GardenLayout | null
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const viewportRef = useRef<HTMLDivElement | null>(null)
  const [viewport, setViewport] = useState(initialViewport)

  /* Measure the viewport the painting must cover; the cover
   * transform follows it at any aspect. */
  useEffect(() => {
    const el = viewportRef.current
    if (!el) return
    const measure = () => {
      const r = el.getBoundingClientRect()
      if (r.width > 0 && r.height > 0) {
        setViewport((prev) =>
          Math.abs(prev.w - r.width) < 0.5 && Math.abs(prev.h - r.height) < 0.5
            ? prev
            : { w: r.width, h: r.height },
        )
      }
    }
    measure()
    if (typeof ResizeObserver === 'function') {
      const ro = new ResizeObserver(measure)
      ro.observe(el)
      return () => ro.disconnect()
    }
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    let water: ReturnType<typeof createGardenStream> | null = null
    let disposed = false
    const mask = new Image()
    mask.onload = () => {
      if (disposed) return
      water = createGardenStream(canvas, mask)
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

  const cover = gardenCoverTransform(viewport.w, viewport.h)

  return (
    <div
      ref={viewportRef}
      data-testid="garden-scene"
      className="relative h-[92dvh] w-full select-none overflow-hidden min-[1024px]:h-full"
    >
      {/* The Living Sky, full-bleed behind everything: the
          backdrop of the world, at the viewport's own scale. */}
      <img
        src={skyPlate}
        alt=""
        aria-hidden="true"
        draggable={false}
        data-testid="garden-sky"
        className="absolute inset-0 h-full w-full object-cover"
      />
      {/* The sky's celestial bodies — the Living Sky's own sun
          and moon, from its own astronomy (GardenSky) — standing
          over the backdrop plate and behind the garden painting,
          so the painting's pavilion and banks occlude them
          exactly where the painted ground stands. */}
      <GardenSky width={viewport.w} height={viewport.h} />
      <div
        className="absolute"
        style={{
          width: cover.layerW,
          height: cover.layerH,
          left: cover.offsetX,
          top: cover.offsetY,
        }}
      >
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

        {/* The stone court: the Map's stone grammar on the
            sand — a single stone for an initiative and for a
            project standing alone, a stacked cairn where the
            Map collapses a project group. One tap target per
            item; a cairn stages its project whole, and every
            member stands individually on the soil besides. */}
        {[...(layout?.court ?? [])]
          .sort((a, b) => a.groundY - b.groundY)
          .map((item) => {
            const focus: GardenFocus = { kind: 'court', veType: item.veType, id: item.id }
            const isStaged = sameFocus(staged, focus)
            return (
              <button
                key={item.key}
                type="button"
                data-testid={`garden-court-${item.veType}-${item.id}`}
                aria-label={
                  item.kind === 'cairn'
                    ? `${item.name} — a cairn of ${item.memberCount} stones`
                    : item.name
                }
                aria-pressed={isStaged}
                onClick={() => toggle(focus)}
                className="absolute -translate-x-1/2 cursor-pointer border-0 bg-transparent p-0"
                style={{
                  left: `${item.cx * 100}%`,
                  top: `${(item.groundY - item.height) * 100}%`,
                  width: `${item.width * 100}%`,
                  height: `${item.height * 100}%`,
                }}
              >
                {item.pile.map((stone, i) => (
                  /* The shared cairn sprite stack (the Map's own
                     component and paintings), in the stone's frame
                     box from the shared wide layout. The warm wash
                     rides the wrapper: it brings the cool-grey
                     paintings into the plate's family, as it did
                     the Garden's former private copies. */
                  <div
                    key={stone.memberId ?? i}
                    data-testid="garden-pile-stone"
                    className="absolute"
                    style={{
                      width: `${(stone.w / item.width) * 100}%`,
                      height: `${(stone.h / item.height) * 100}%`,
                      left: `${((stone.left - (item.cx - item.width / 2)) / item.width) * 100}%`,
                      bottom: `${((item.groundY - (stone.top + stone.h)) / item.height) * 100}%`,
                      transform: `rotate(${stone.rotation}deg)`,
                      transformOrigin: `${stone.originX * 100}% ${stone.originY * 100}%`,
                      filter: isStaged
                        ? `${STONE_WARMTH} drop-shadow(0 0 10px rgba(146,182,146,0.95))`
                        : STONE_WARMTH,
                    }}
                  >
                    <CairnStoneSprite src={stone.spriteUrl} tint={stone.tint} />
                  </div>
                ))}
              </button>
            )
          })}

        {/* The plantings: the whole hierarchy in vegetation
            grammar — a large tree per initiative, a small bush
            per project, a bamboo stalk per task, its height the
            task's held conversation-data. Bottom-anchored on
            their ground lines, painted back-to-front. */}
        {[...(layout?.plantings ?? [])]
          .sort((a, b) => a.groundY - b.groundY)
          .map((p) => {
            const focus: GardenFocus = { kind: 'planting', veType: p.veType, id: p.id }
            const isStaged = sameFocus(staged, focus)
            return (
              <button
                key={p.key}
                type="button"
                data-testid={`garden-planting-${p.veType}-${p.id}`}
                aria-label={p.name}
                aria-pressed={isStaged}
                onClick={() => toggle(focus)}
                className="absolute -translate-x-1/2 cursor-pointer border-0 bg-transparent p-0"
                style={{
                  left: `${p.cx * 100}%`,
                  top: `${(p.groundY - p.height) * 100}%`,
                  width: `${p.width * 100}%`,
                  height: `${p.height * 100}%`,
                  filter: isStaged
                    ? 'drop-shadow(0 0 10px rgba(146,182,146,0.95)) drop-shadow(0 0 3px rgba(146,182,146,0.9))'
                    : undefined,
                }}
              >
                {p.snapshotUrl && p.snapshotAspect ? (
                  /* The record's own grown form, captured by the
                     Bench's snapshot treatment (gardenSnapshots.ts):
                     contain-fit against the planting's box, standing
                     on its ground line. */
                  <img
                    src={p.snapshotUrl}
                    alt=""
                    draggable={false}
                    className="absolute bottom-0 left-1/2 -translate-x-1/2"
                    style={(() => {
                      const boxAspect = (p.width * PLATE_W) / (p.height * PLATE_H)
                      return p.snapshotAspect >= boxAspect
                        ? { width: '100%', height: `${(boxAspect / p.snapshotAspect) * 100}%` }
                        : { height: '100%', width: `${(p.snapshotAspect / boxAspect) * 100}%` }
                    })()}
                  />
                ) : (
                  <img
                    src={PLANT_URLS[p.form]}
                    alt=""
                    draggable={false}
                    className="block h-full w-full"
                  />
                )}
              </button>
            )
          })}
      </div>
    </div>
  )
}
