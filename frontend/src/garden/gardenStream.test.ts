// @vitest-environment node
/**
 * Garden stream — the flow-direction gate (founder correction,
 * 2026-11-30).
 *
 * The founder's eye on the live build: the water drifted
 * up-and-to-the-left — upstream. The field's native drift does
 * climb (its phases advance against the wave vectors); the
 * Garden's compositor paints the field under a vertical flip
 * so the motion the visitor sees runs downstream: along the
 * recorded centreline from the bridge (top) to the bottom
 * mouth. These tests pin that direction arithmetically against
 * the centreline itself — the raw drift points upstream of it,
 * the oriented drift points downstream — and pin the flip's
 * geometry (a point's mirror about the frame's horizontal
 * midline; the flip is its own inverse). Aria's engine is not
 * touched by any of this: the orientation is the composite's.
 */
import { describe, it, expect } from 'vitest'
import { fieldOrientationTransform, orientDirection } from './gardenStream'
import { PLATE_H, PLATE_W, STREAM_CENTERLINE } from './gardenLogic'

/** The field's apparent drift as painted raw, per the founder's
 *  report and the engine's phase law: up-frame, leaning left. */
const NATIVE_DRIFT: [number, number] = [-Math.SQRT1_2, -Math.SQRT1_2]

/** The channel's downstream direction: the centreline's net
 *  course, first point (under the bridge) to last (the bottom
 *  mouth), in plate px. */
const DOWNSTREAM: [number, number] = (() => {
  const [x0, y0] = STREAM_CENTERLINE[0]
  const [x1, y1] = STREAM_CENTERLINE[STREAM_CENTERLINE.length - 1]
  const dx = (x1 - x0) * PLATE_W
  const dy = (y1 - y0) * PLATE_H
  const len = Math.hypot(dx, dy)
  return [dx / len, dy / len]
})()

const dot = (a: [number, number], b: [number, number]) => a[0] * b[0] + a[1] * b[1]

describe('the stream flow direction', () => {
  it('the centreline itself runs downstream: down-frame, leaning left', () => {
    expect(DOWNSTREAM[1]).toBeGreaterThan(0.9)
    expect(DOWNSTREAM[0]).toBeLessThan(0)
  })

  it('the field’s native drift points upstream of the channel', () => {
    expect(dot(NATIVE_DRIFT, DOWNSTREAM)).toBeLessThan(0)
  })

  it('the compositor’s orientation turns the drift downstream', () => {
    const m = fieldOrientationTransform(PLATE_W, PLATE_H)
    const oriented = orientDirection(m, NATIVE_DRIFT[0], NATIVE_DRIFT[1])
    expect(dot(oriented, DOWNSTREAM)).toBeGreaterThan(0)
    // Down-frame, and the leftward lean survives the flip — the
    // centreline's own lean.
    expect(oriented[1]).toBeGreaterThan(0)
    expect(oriented[0]).toBeLessThan(0)
  })

  it('the flip mirrors a point about the frame’s horizontal midline', () => {
    const m = fieldOrientationTransform(PLATE_W, PLATE_H)
    const apply = (x: number, y: number): [number, number] => [
      m[0] * x + m[2] * y + m[4],
      m[1] * x + m[3] * y + m[5],
    ]
    expect(apply(100, 0)).toEqual([100, PLATE_H])
    expect(apply(100, PLATE_H)).toEqual([100, 0])
    expect(apply(37, 418)).toEqual([37, PLATE_H - 418])
    // Its own inverse: flipping twice is the identity.
    const twice = apply(...apply(123, 456))
    expect(twice).toEqual([123, 456])
  })
})
