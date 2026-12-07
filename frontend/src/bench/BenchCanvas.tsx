/**
 * The Bench scenes on canvas.
 *
 * Scene 2, the Bench itself: the grown tree painted by paint.ts
 * (the canonical machinery's geometry and painters), with the
 * prototype's tap geometry over it — a target at each branch's tip
 * and at its 75% point, at each twig's tip and 75% point, one at
 * each wire coil (branch or twig), one on the footing triangle,
 * one on the pencil stroke. The canvas is the interface;
 * the buttons are invisible, named, and keyboard-reachable.
 *
 * The bench is a STILL room (founder correction, 2026-11-30): the
 * shared scenery (scenery.ts) — the wide background, the long
 * bamboo fence, the one gravel ground and Severine's table under
 * the tree — is painted fixed, at pan 0, for every tree whatever
 * its register. One tree, work happens here; the world does not
 * slide around behind it. The fence-walk lives on the Shelf.
 *
 * Scene 1, the Shelf (ShelfScene below): shelf boards along the
 * same fence, the record's trees standing on the boards as
 * objects in the room — and there the fence dynamic lives:
 * dragging sideways walks the shelf line, fence at full rate,
 * background at parallax.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  footingTriangle,
  paintBambooScene,
  paintScene,
  pencilStrokeLine,
  SCENE_H,
  SCENE_W,
  type BambooSceneModel,
  type SceneModel,
} from './paint'
import {
  clampPan,
  drawScenery,
  drawShelfBoard,
  drawShelfRoom,
  loadScenery,
  shelfLayout,
  SHELF_BOARD_H,
  SHELF_BOARD_TOPS,
  SHELF_RISE,
  SHELF_SPACING,
  SHELF_TREE_SCALE,
  type BenchSceneryImages,
} from './scenery'
import type { GrownBamboo, Pt } from './growth'
import type { BenchRegister, RootKind, ShelfItem } from './benchLogic'

export interface TapTargets {
  branches: Array<{ id: string; name: string; tip: Pt; p75: Pt; coil: Pt | null }>
  twigs: Array<{ id: string; name: string; tip: Pt; p75: Pt; coil: Pt | null }>
  footing: { x: number; y: number; w: number; h: number } | null
  pencilMid: Pt | null
}

function pointAlong(pts: readonly Pt[], f: number): Pt {
  const i = Math.min(pts.length - 1, Math.max(0, Math.trunc(f * (pts.length - 1))))
  return pts[i]
}

export function buildTapTargets(
  model: SceneModel,
  branchNames: ReadonlyMap<string, string>,
): TapTargets {
  const branches: TapTargets['branches'] = []
  for (const b of model.branches) {
    const primary = model.grown.primaries.get(b.id)
    if (!primary || primary.length < 2) continue
    branches.push({
      id: b.id,
      name: branchNames.get(b.id) ?? b.id,
      tip: primary[primary.length - 1],
      p75: pointAlong(primary, 0.75),
      coil: b.wireSeatColour ? pointAlong(primary, 0.35) : null,
    })
  }
  const twigs: TapTargets['twigs'] = []
  for (const t of model.twigs) {
    const path = model.grown.recordTwigs.find((r) => r.handle === t.id)?.pts
    if (!path || path.length < 2) continue
    twigs.push({
      id: t.id,
      name: branchNames.get(t.id) ?? t.id,
      tip: path[path.length - 1],
      p75: pointAlong(path, 0.75),
      coil: t.wireSeatColour ? pointAlong(path, 0.35) : null,
    })
  }
  const ft = footingTriangle(model.footing)
  return {
    branches,
    twigs,
    footing: ft?.box ?? null,
    pencilMid: model.pencil
      ? pencilStrokeLine(model.pencil.pts)[Math.floor(pencilStrokeLine(model.pencil.pts).length / 2)] ?? null
      : null,
  }
}

const pct = (v: number, total: number) => `${(v / total) * 100}%`

export default function BenchCanvas({
  model,
  branchNames,
  selectedId,
  onSelectBranch,
  onSelectTwig,
  onTapWire,
  onTapFooting,
  onTapPencil,
}: {
  model: SceneModel
  branchNames: ReadonlyMap<string, string>
  selectedId: string | null
  onSelectBranch: (id: string) => void
  onSelectTwig: (id: string) => void
  onTapWire: (id: string) => void
  onTapFooting: () => void
  onTapPencil: () => void
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const targets = useMemo(() => buildTapTargets(model, branchNames), [model, branchNames])

  /* The shared scenery (founder construction, 2026-11-29): loaded
   * once; until the paintings arrive the scene paints its plain
   * ground, exactly as before. The bench's framing is FIXED — the
   * scenery is painted at pan 0 and never moves (founder
   * correction, 2026-11-30: the fence-walk belongs to the Shelf).
   * The room serves every tree, sumi included: paintScene stands
   * the tree on the table in either register. */
  const [scenery, setScenery] = useState<BenchSceneryImages | null>(null)

  useEffect(() => {
    let live = true
    loadScenery()
      .then((images) => {
        if (live) setScenery(images)
      })
      .catch(() => {
        // the plain ground remains; a later mount retries
      })
    return () => {
      live = false
    }
  }, [])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return // jsdom / no-2d: the tap targets still carry the surface
    ctx.setTransform(2, 0, 0, 2, 0, 0)
    const underlay = scenery
      ? (c: CanvasRenderingContext2D) => drawScenery(c, scenery, 0, SCENE_W, SCENE_H)
      : null
    paintScene(ctx, { ...model, underlay })
  }, [model, scenery])

  const selectedTip =
    targets.branches.find((b) => b.id === selectedId)?.tip ??
    targets.twigs.find((t) => t.id === selectedId)?.tip ??
    null

  return (
    <div className="relative w-full" style={{ aspectRatio: `${SCENE_W}/${SCENE_H}` }}>
      <canvas
        ref={canvasRef}
        width={SCENE_W * 2}
        height={SCENE_H * 2}
        className="absolute inset-0 w-full h-full block rounded-lg"
        role="img"
        aria-label="The tree on Severine's bench"
      />
      {selectedTip && (
        <div
          aria-hidden="true"
          className="absolute rounded-full pointer-events-none"
          style={{
            left: pct(selectedTip[0], SCENE_W),
            top: pct(selectedTip[1], SCENE_H),
            width: '9%',
            aspectRatio: '1/1',
            transform: 'translate(-50%,-50%)',
            border: '2.5px solid #7c4a21',
            boxShadow: '0 0 0 2px rgba(255,250,240,.65)',
          }}
        />
      )}
      {targets.footing && (
        <button
          type="button"
          aria-label="Footing — open the notebook"
          data-tap="footing"
          onClick={onTapFooting}
          className="absolute bg-transparent border-0 cursor-pointer"
          style={{
            left: pct(targets.footing.x, SCENE_W),
            top: pct(targets.footing.y, SCENE_H),
            width: pct(targets.footing.w, SCENE_W),
            height: pct(targets.footing.h, SCENE_H),
          }}
        />
      )}
      {targets.branches.map((b) => (
        <span key={b.id}>
          {[b.tip, b.p75].map((p, i) => (
            <button
              key={i}
              type="button"
              aria-label={b.name}
              data-tap="branch"
              data-branch={b.id}
              onClick={() => onSelectBranch(b.id)}
              className="absolute bg-transparent border-0 rounded-full cursor-pointer"
              style={{
                left: pct(p[0], SCENE_W),
                top: pct(p[1], SCENE_H),
                width: '11%',
                aspectRatio: '1/1',
                transform: 'translate(-50%,-50%)',
              }}
            />
          ))}
          {b.coil && model.showExploratory && (
            <button
              type="button"
              aria-label={`Proposal on ${b.name}`}
              data-tap="wire"
              data-branch={b.id}
              onClick={() => onTapWire(b.id)}
              className="absolute bg-transparent border-0 rounded-full cursor-pointer"
              style={{
                left: pct(b.coil[0], SCENE_W),
                top: pct(b.coil[1], SCENE_H),
                width: '11%',
                aspectRatio: '1/1',
                transform: 'translate(-50%,-50%)',
              }}
            />
          )}
        </span>
      ))}
      {targets.twigs.map((t) => (
        <span key={t.id}>
          {[t.tip, t.p75].map((p, i) => (
            <button
              key={i}
              type="button"
              aria-label={t.name}
              data-tap="twig"
              data-twig={t.id}
              onClick={() => onSelectTwig(t.id)}
              className="absolute bg-transparent border-0 rounded-full cursor-pointer"
              style={{
                left: pct(p[0], SCENE_W),
                top: pct(p[1], SCENE_H),
                width: '9%',
                aspectRatio: '1/1',
                transform: 'translate(-50%,-50%)',
              }}
            />
          ))}
          {t.coil && model.showExploratory && (
            <button
              type="button"
              aria-label={`Proposal on ${t.name}`}
              data-tap="wire"
              data-twig={t.id}
              onClick={() => onTapWire(t.id)}
              className="absolute bg-transparent border-0 rounded-full cursor-pointer"
              style={{
                left: pct(t.coil[0], SCENE_W),
                top: pct(t.coil[1], SCENE_H),
                width: '9%',
                aspectRatio: '1/1',
                transform: 'translate(-50%,-50%)',
              }}
            />
          )}
        </span>
      ))}
      {targets.pencilMid && model.showExploratory && model.pencil && (
        <button
          type="button"
          aria-label="Being considered in this conversation"
          data-tap="pencil"
          onClick={onTapPencil}
          className="absolute bg-transparent border-0 rounded-full cursor-pointer"
          style={{
            left: pct(targets.pencilMid[0], SCENE_W),
            top: pct(targets.pencilMid[1], SCENE_H),
            width: '11%',
            aspectRatio: '1/1',
            transform: 'translate(-50%,-50%)',
          }}
        />
      )}
    </div>
  )
}

/** The bamboo on the Bench: a task root grown as bamboo (growth.ts's
 *  growBamboo, painted by paint.ts's paintBambooScene) in the same
 *  still room as BenchCanvas — scenery loaded once, painted at pan 0
 *  as the underlay, the same ×2 transform. No tap targets: selection
 *  for a task root happens in the list below the scene. */
export function BambooCanvas({
  bamboo,
  register,
}: {
  bamboo: GrownBamboo
  register: BenchRegister
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const [scenery, setScenery] = useState<BenchSceneryImages | null>(null)

  useEffect(() => {
    let live = true
    loadScenery()
      .then((images) => {
        if (live) setScenery(images)
      })
      .catch(() => {
        // the plain ground remains; a later mount retries
      })
    return () => {
      live = false
    }
  }, [])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return // jsdom / no-2d: the wrapper still carries the surface
    ctx.setTransform(2, 0, 0, 2, 0, 0)
    const underlay = scenery
      ? (c: CanvasRenderingContext2D) => drawScenery(c, scenery, 0, SCENE_W, SCENE_H)
      : null
    paintBambooScene(ctx, { bamboo, register, underlay })
  }, [bamboo, register, scenery])

  return (
    <div
      data-testid="bench-bamboo"
      className="relative w-full"
      style={{ aspectRatio: `${SCENE_W}/${SCENE_H}` }}
    >
      <canvas
        ref={canvasRef}
        width={SCENE_W * 2}
        height={SCENE_H * 2}
        className="absolute inset-0 w-full h-full block rounded-lg"
        role="img"
        aria-label="The bamboo on Severine's bench"
      />
    </div>
  )
}

/** One shelf entry's paint model: a tree (SceneModel) or, for a
 *  task, its bamboo (BambooSceneModel). */
export type ShelfSceneTree =
  | { item: ShelfItem; model: SceneModel; bamboo?: never }
  | { item: ShelfItem; bamboo: BambooSceneModel; model?: never }

/** The Shelf (scene 1): one canvas, the shared room — wide
 *  background, long fence, gravel ground — with two shelf boards
 *  mounted on the fence, and the record's trees STANDING on the
 *  boards as objects in the room: pot base on the board's top
 *  edge, contact shadow under the pot, no card, no picture frame.
 *  Each tree's name is set once, on the ground beneath its pot.
 *
 *  The fence dynamic lives here (founder construction, 2026-11-29;
 *  screen corrected 2026-11-30): dragging sideways walks the
 *  shelf line — boards, trees and names travel with the fence at
 *  full rate, the background drifts at the parallax fraction.
 *  A tap (a press that does not become a drag) on a tree brings
 *  it to the bench, exactly as before. */
export function ShelfScene({
  trees,
  onOpen,
}: {
  trees: ShelfSceneTree[]
  onOpen: (kind: RootKind, id: string) => void
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const [scenery, setScenery] = useState<BenchSceneryImages | null>(null)
  const [pan, setPan] = useState(0)
  const dragRef = useRef<{ pointerId: number; startX: number; startPan: number; moved: boolean } | null>(null)
  const suppressClickRef = useRef(false)

  const layout = useMemo(() => shelfLayout(trees.length, SCENE_W), [trees.length])

  useEffect(() => {
    let live = true
    loadScenery()
      .then((images) => {
        if (live) setScenery(images)
      })
      .catch(() => {
        // boards and trees still paint; a later mount retries
      })
    return () => {
      live = false
    }
  }, [])

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return // jsdom / no-2d: the tap targets still carry the surface
    ctx.setTransform(2, 0, 0, 2, 0, 0)
    ctx.clearRect(0, 0, SCENE_W, SCENE_H)
    if (scenery) drawShelfRoom(ctx, scenery, pan, SCENE_W, SCENE_H)
    const boardX0 = -pan - 40
    const boardX1 = layout.panMax + SCENE_W - pan + 40
    // The lower board and its trees first: an upper board drawn
    // after them stands in front, as a board on the fence does.
    for (const board of [1, 0] as const) {
      drawShelfBoard(ctx, boardX0, boardX1, SHELF_BOARD_TOPS[board])
      for (const p of layout.placements) {
        if (p.board !== board) continue
        const entry = trees[p.index]
        ctx.save()
        // Stand the tree on its board: pot base (grown y 584,
        // centre x 400) onto the board's top edge at its place
        // along the walked line, at shelf scale.
        ctx.translate(p.worldX - pan, p.boardTopY)
        ctx.scale(SHELF_TREE_SCALE, SHELF_TREE_SCALE)
        ctx.translate(-400, -584)
        if (entry.bamboo) {
          paintBambooScene(ctx, { ...entry.bamboo, bare: true })
        } else {
          paintScene(ctx, { ...entry.model, bare: true })
        }
        ctx.restore()
      }
    }
  }, [trees, scenery, pan, layout])

  const onPointerDown = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    suppressClickRef.current = false
    dragRef.current = { pointerId: e.pointerId, startX: e.clientX, startPan: pan, moved: false }
  }, [pan])

  const onPointerMove = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      const drag = dragRef.current
      if (!drag || e.pointerId !== drag.pointerId) return
      const rect = canvasRef.current?.getBoundingClientRect()
      if (!rect || rect.width === 0) return
      const dxScene = ((e.clientX - drag.startX) / rect.width) * SCENE_W
      if (Math.abs(dxScene) > 4) drag.moved = true
      if (drag.moved) setPan(clampPan(drag.startPan - dxScene, layout.panMax))
    },
    [layout.panMax],
  )

  const onPointerEnd = useCallback((e: React.PointerEvent<HTMLDivElement>) => {
    if (dragRef.current?.pointerId !== e.pointerId) return
    // A press that became a walk must not also open the tree it
    // ends on: swallow the click that follows this pointer-up.
    if (dragRef.current.moved) suppressClickRef.current = true
    dragRef.current = null
  }, [])

  return (
    <div
      className="relative w-full cursor-grab active:cursor-grabbing"
      style={{ aspectRatio: `${SCENE_W}/${SCENE_H}`, touchAction: 'pan-y' }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerEnd}
      onPointerCancel={onPointerEnd}
      onPointerLeave={onPointerEnd}
    >
      <canvas
        ref={canvasRef}
        width={SCENE_W * 2}
        height={SCENE_H * 2}
        className="absolute inset-0 w-full h-full block"
        role="img"
        aria-label="The Shelf — trees standing on boards along the fence; drag sideways to walk the shelf line"
      />
      {layout.placements.map((p) => {
        const { item } = trees[p.index]
        const topY = p.boardTopY - SHELF_RISE * SHELF_TREE_SCALE - 8
        const bottomY = p.boardTopY + SHELF_BOARD_H + 104
        // The name sits on the ground beneath the pot: just under
        // the board this tree stands on (offset within the button).
        const labelTop = `${(((p.boardTopY + SHELF_BOARD_H + 5 - topY) / (bottomY - topY)) * 100).toFixed(2)}%`
        return (
          <button
            key={item.id}
            type="button"
            data-shelf-item={item.id}
            data-register={item.register}
            aria-label={`Bring ${item.title} to the bench`}
            onClick={() => {
              if (suppressClickRef.current) return
              onOpen(item.kind, item.id)
            }}
            className="absolute bg-transparent border-0 p-0 cursor-pointer"
            style={{
              left: pct(p.worldX - pan - SHELF_SPACING / 2, SCENE_W),
              width: pct(SHELF_SPACING, SCENE_W),
              top: pct(topY, SCENE_H),
              height: pct(bottomY - topY, SCENE_H),
            }}
          >
            <span
              aria-hidden="true"
              className="absolute inset-x-0 pointer-events-none text-center px-1"
              style={{ top: labelTop }}
            >
              <span
                className="block text-[0.86rem] leading-tight text-[#26241f] line-clamp-2"
                style={{ fontFamily: 'Georgia, "Iowan Old Style", "Times New Roman", serif' }}
              >
                {item.title}
              </span>
              <span className="block text-[0.66rem] tracking-[0.14em] uppercase text-[#6f6350] pt-[3px]">
                {item.kindLabel}
              </span>
            </span>
          </button>
        )
      })}
    </div>
  )
}
