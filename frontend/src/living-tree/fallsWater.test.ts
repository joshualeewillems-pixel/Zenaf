// @vitest-environment jsdom
/**
 * fallsWater — Aria's water over the landing painting's two
 * waterfalls and in its Well (founder directives, 2026-12-11).
 * The contract under test: the channels are the measured
 * rects; the composite's flip turns the field's native
 * up-frame drift DOWN the falls (the Garden's recorded law,
 * founder correction 2026-11-30); and where a 2d canvas is
 * unavailable (jsdom) the water reports unavailable and never
 * throws — the painted water stands. Since scroll3 the
 * composite runs per channel (createSceneWater, one shared
 * field), not on one full-frame canvas.
 */
import { describe, it, expect } from 'vitest'
import {
  FALL_CHANNELS,
  WELL_POOL_CHANNEL,
  WELL_SPOUT_CHANNEL,
  createSceneWater,
  fallsFlipTransform,
  orientDirection,
} from './fallsWater'

describe('the falls channels', () => {
  it('are the two measured waterfall rects, in scene units', () => {
    // Re-measured 2026-12-11 (scroll2 fix) on the white water
    // itself: left falls beside the red maples (source box
    // (74, 416)–(168, 588)); the falls under the bridge
    // (source box (622, 874)–(788, 970)).
    expect(FALL_CHANNELS).toEqual([
      { x: 31.5, y: 127.0, w: 40.0, h: 73.1 },
      { x: 264.4, y: 321.5, w: 70.6, h: 40.8 },
    ])
  })

  it('the Well channels are the measured pool and spout rects', () => {
    // Measured 2026-12-11 (scroll3) on the placed painting:
    // the pool's violet surface inside the stone rim (source
    // box (344, 1365)–(543, 1409)); the spout's falling
    // stream (source box (420, 1298)–(490, 1404)).
    expect(WELL_POOL_CHANNEL).toEqual({ x: 146.2, y: 530.4, w: 84.6, h: 18.7 })
    expect(WELL_SPOUT_CHANNEL).toEqual({ x: 178.5, y: 501.9, w: 29.8, h: 45.1 })
  })
})

describe('the downstream flip', () => {
  const rect = FALL_CHANNELS[0]
  const m = fallsFlipTransform(rect)
  const apply = (x: number, y: number): [number, number] => [
    m[0] * x + m[2] * y + m[4],
    m[1] * x + m[3] * y + m[5],
  ]

  it('mirrors a point about the channel’s own horizontal centreline', () => {
    const expectPoint = (p: [number, number], x: number, y: number) => {
      expect(p[0]).toBeCloseTo(x, 9)
      expect(p[1]).toBeCloseTo(y, 9)
    }
    expectPoint(apply(50, rect.y), 50, rect.y + rect.h)
    expectPoint(apply(50, rect.y + rect.h), 50, rect.y)
    expectPoint(apply(50, rect.y + rect.h / 2), 50, rect.y + rect.h / 2)
    // Its own inverse: flipping twice is the identity.
    expectPoint(apply(...apply(61, 150)), 61, 150)
  })

  it('turns the field’s native up-frame drift into a descent', () => {
    // The field's phases advance against its wave vectors, so
    // painted raw its drift climbs (0, −1); under the flip the
    // same drift runs down-frame — the water falls.
    expect(orientDirection(m, 0, -1)).toEqual([0, 1])
  })
})

describe('fail-soft', () => {
  it('reports unavailable and never throws where a 2d canvas cannot draw', () => {
    const canvas = document.createElement('canvas')
    const water = createSceneWater([
      { canvas, mask: null, channel: FALL_CHANNELS[0], flip: true },
    ])
    expect(water.available).toBe(false)
    expect(() => {
      water.start()
      water.stop()
    }).not.toThrow()
  })

  it('reports unavailable for an empty channel set', () => {
    expect(createSceneWater([]).available).toBe(false)
  })
})
