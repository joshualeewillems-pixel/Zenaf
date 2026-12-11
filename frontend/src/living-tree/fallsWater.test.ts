// @vitest-environment jsdom
/**
 * fallsWater — Aria's water over the landing painting's two
 * waterfalls (founder directive, 2026-12-11). The contract under
 * test: the channels are the measured falls rects; the composite's
 * flip turns the field's native up-frame drift DOWN the falls
 * (the Garden's recorded law, founder correction 2026-11-30);
 * and where a 2d canvas is unavailable (jsdom) the water reports
 * unavailable and never throws — the painted falls stand.
 */
import { describe, it, expect } from 'vitest'
import {
  FALL_CHANNELS,
  createFallsWater,
  fallsFlipTransform,
  orientDirection,
} from './fallsWater'

describe('the falls channels', () => {
  it('are the two measured waterfall rects, in scene units', () => {
    // Left falls beside the red maples (source crop box
    // (100, 428)–(175, 556)); the falls under the bridge
    // (source crop box (648, 892)–(758, 975)).
    expect(FALL_CHANNELS).toEqual([
      { x: 42.5, y: 132.1, w: 31.9, h: 54.4 },
      { x: 275.4, y: 329.3, w: 46.8, h: 35.3 },
    ])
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
    const water = createFallsWater(canvas, [])
    expect(water.available).toBe(false)
    expect(() => {
      water.start()
      water.stop()
    }).not.toThrow()
  })
})
