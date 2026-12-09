// @vitest-environment jsdom
/**
 * LivingSkyScene — the painted scene as the Living Tree's renderer
 * (port plan §5, §8 Increment 1). The contract under test is the hit
 * overlay: 15 transparent tap groups at the painted medallion
 * centres, each carrying the production datum id `onTap` has always
 * received; the attention/invitation badges living inside the seat
 * groups with their established classes and aria labels; and the
 * user's photo over the painted YOU disc when one is set.
 *
 * No JSX (vitest includes *.test.ts only): createElement throughout.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { LivingSkyScene, type SkyBadge } from './LivingSkyScene'
import { HIT_NODES } from './skyGeometry'
import { APTOS_LAT, APTOS_LON, projectWide, stateAt, wideX } from './astro'
import { SKY_PREFS_DEFAULTS, type SkyPrefs } from './skyPrefs'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const YOU_PHOTO = 'https://example.com/you.jpg'

let container: HTMLDivElement
let root: Root
let taps: string[]

function renderScene(opts?: {
  badges?: Record<string, SkyBadge>
  userAvatarUrl?: string
  prefs?: SkyPrefs
  /** Pin the scene's clock (only Date is faked; rAF stays real). */
  fakeNow?: Date
}) {
  taps = []
  if (opts?.fakeNow) {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(opts.fakeNow)
  }
  act(() => {
    root.render(
      React.createElement(LivingSkyScene, {
        badges: opts?.badges ?? {},
        userAvatarUrl: opts?.userAvatarUrl,
        youImgBroken: false,
        onYouImgError: () => {},
        onTap: (id: string) => {
          taps.push(id)
        },
        prefs: opts?.prefs,
      }),
    )
  })
}

function hitGroup(id: string): Element {
  const g = container.querySelector(`g.lnode[data-node-id="${id}"]`)
  if (!g) throw new Error(`hit group "${id}" not found`)
  return g
}

function clickGroup(id: string) {
  act(() => {
    hitGroup(id).dispatchEvent(new window.MouseEvent('click', { bubbles: true }))
  })
}

beforeEach(() => {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.useRealTimers()
})

describe('the hit overlay', () => {
  it('carries exactly the 15 painted medallions, by production datum id', () => {
    renderScene()
    const groups = Array.from(container.querySelectorAll('g.lnode'))
    expect(groups).toHaveLength(15)
    expect(groups.map((g) => g.getAttribute('data-node-id'))).toEqual(
      HIT_NODES.map((n) => n.id),
    )
    expect(HIT_NODES.map((n) => n.id)).toEqual([
      'arch-mentor',
      'arch-champion',
      'arch-guardian',
      'arch-maverick',
      'arch-ambassador',
      'arch-conductor',
      'arch-skeptic',
      'you',
      'agent-number',
      'agent-body',
      'agent-word',
      'agent-image',
      'agent-people',
      'agent-sound',
      'agent-self',
    ])
    // Every group is a real tap target: a 30-unit hit circle.
    for (const g of groups) {
      expect(g.querySelector('circle')?.getAttribute('r')).toBe('30')
    }
  })

  it('a tap dispatches the datum id the view has always received', () => {
    renderScene()
    clickGroup('arch-mentor')
    clickGroup('you')
    clickGroup('agent-image')
    clickGroup('arch-skeptic')
    expect(taps).toEqual(['arch-mentor', 'you', 'agent-image', 'arch-skeptic'])
  })

  it('hit groups carry accessible names', () => {
    renderScene()
    expect(hitGroup('arch-mentor').getAttribute('aria-label')).toBe('Mentor')
    expect(hitGroup('you').getAttribute('aria-label')).toBe('You')
    expect(hitGroup('agent-image').getAttribute('aria-label')).toBe('Eye')
  })
})

describe('badges inside the hit groups', () => {
  it('attention and invitation badges render with their classes and labels', () => {
    renderScene({
      badges: {
        mentor: {
          attentionTitle: 'The Gardener wants to meet you.',
          inviteLabel: 'The Gardener has 2 invitations to discuss',
          inviteCount: 2,
        },
      },
    })
    const g = hitGroup('arch-mentor')
    const attn = g.querySelector('g.attn')
    expect(attn).not.toBeNull()
    expect(attn!.getAttribute('aria-label')).toBe('The Gardener wants to meet you.')
    expect(g.querySelector('circle.attndot')).not.toBeNull()
    expect(g.querySelector('text.attnt')?.textContent).toBe('!')
    const inv = g.querySelector('g.inv')
    expect(inv).not.toBeNull()
    expect(inv!.getAttribute('aria-label')).toBe(
      'The Gardener has 2 invitations to discuss',
    )
    expect(g.querySelector('circle.invdot')).not.toBeNull()
    expect(g.querySelector('text.invt')?.textContent).toBe('2')
    // A seat with no badge state carries neither badge.
    const bare = hitGroup('arch-champion')
    expect(bare.querySelector('g.attn')).toBeNull()
    expect(bare.querySelector('g.inv')).toBeNull()
  })

  it('invitation counts cap at 9+', () => {
    renderScene({
      badges: {
        guardian: { inviteLabel: 'The Bear has 12 invitations to discuss', inviteCount: 12 },
      },
    })
    expect(hitGroup('arch-guardian').querySelector('text.invt')?.textContent).toBe('9+')
  })
})

describe('the YOU photo overlay', () => {
  it('the photo renders over the painted YOU disc when set', () => {
    renderScene({ userAvatarUrl: YOU_PHOTO })
    const img = hitGroup('you').querySelector('image')
    expect(img?.getAttribute('href')).toBe(YOU_PHOTO)
  })

  it('no photo, no overlay image — the painted YOU shows', () => {
    renderScene()
    expect(hitGroup('you').querySelector('image')).toBeNull()
  })
})

describe('the painted scene itself', () => {
  it('plate, paint stack and the XII numeral are present', () => {
    renderScene()
    const sky = container.querySelector('svg.lsky-sky')
    expect(sky).not.toBeNull()
    const hrefs = Array.from(sky!.querySelectorAll('image')).map(
      (el) => el.getAttribute('href') ?? '',
    )
    expect(hrefs.some((h) => h.includes('plate'))).toBe(true)
    expect(hrefs.some((h) => h.includes('enso-sun'))).toBe(true)
    expect(hrefs.some((h) => h.includes('moon-face'))).toBe(true)
    const paint = container.querySelector('.lsky-paint')
    expect(paint).not.toBeNull()
    expect(paint!.querySelectorAll('img')).toHaveLength(5)
    expect(sky!.textContent).toContain('XII')
  })
})

describe('the study toggles (Increment 3)', () => {
  /* A probed night instant: 2026-11-10 00:00 (the scene pairs the
   * viewer's clock with Aptos longitude; stateAt there has starF 1,
   * 84 figure chains and the moon up — verified against astro). */
  const NIGHT = new Date(2026, 10, 10, 0, 0, 0)
  const nightState = () => stateAt(0, new Date(2026, 10, 10), APTOS_LAT, APTOS_LON)

  function linesPath(): SVGPathElement {
    const p = container.querySelector('path.lsky-lines')
    if (!p) throw new Error('lines path not found')
    return p as unknown as SVGPathElement
  }

  function moonGroup(): Element {
    const glow = container.querySelector('circle[r="42"]')
    if (!glow) throw new Error('moon glow not found')
    let el: Element | null = glow.parentElement
    while (el && !(el.getAttribute('transform') ?? '').startsWith('translate(')) {
      el = el.parentElement
    }
    if (!el) throw new Error('moon group not found')
    return el
  }

  function translateX(el: Element): number {
    const m = /translate\((-?[\d.]+)/.exec(el.getAttribute('transform') ?? '')
    if (!m) throw new Error('no translate on element')
    return parseFloat(m[1])
  }

  it('constellation lines stay empty at the study default (toggle off)', () => {
    renderScene({ fakeNow: NIGHT })
    expect(linesPath().getAttribute('d')).toBe('')
  })

  it('constellation lines draw the figures once night has fallen', () => {
    renderScene({
      fakeNow: NIGHT,
      prefs: { ...SKY_PREFS_DEFAULTS, lines: true },
    })
    const d = linesPath().getAttribute('d') ?? ''
    expect(d.startsWith('M')).toBe(true)
    expect(d).toContain('L')
    expect(linesPath().getAttribute('opacity')).toBe('1')
    // The first point is the first projected figure point, verbatim.
    const st = nightState()
    const first = st.lines[0][0]
    expect(d.startsWith(`M${first[0].toFixed(1)} ${first[1].toFixed(1)}`)).toBe(true)
  })

  it('clock ticks hide when the ticks toggle is off', () => {
    renderScene({ prefs: { ...SKY_PREFS_DEFAULTS, ticks: false } })
    const ticks = container.querySelector('.lsky-ticks') as unknown as SVGGElement
    expect(ticks).not.toBeNull()
    expect(ticks.style.display).toBe('none')
  })

  it('clock ticks show at the study default', () => {
    renderScene()
    const ticks = container.querySelector('.lsky-ticks') as unknown as SVGGElement
    expect(ticks.style.display).not.toBe('none')
  })

  it('the ensō rings rest at zero when the turns toggle is off', () => {
    renderScene({ prefs: { ...SKY_PREFS_DEFAULTS, turns: false } })
    const sky = container.querySelector('svg.lsky-sky')!
    const sun = Array.from(sky.querySelectorAll('image')).find((el) =>
      (el.getAttribute('href') ?? '').includes('enso-sun'),
    )
    expect(sun?.getAttribute('transform')).toBe('rotate(0)')
  })

  it('wide sky places the moon and the figures through the wide mapping', () => {
    renderScene({
      fakeNow: NIGHT,
      prefs: { ...SKY_PREFS_DEFAULTS, lines: true, wide: true },
    })
    const st = nightState()
    expect(st.moon.up).toBe(true)
    const expectedMoonX = projectWide(st.moon.az, st.moon.alt).x
    expect(translateX(moonGroup())).toBeCloseTo(expectedMoonX, 0)
    // …and it is NOT the true-projection x.
    expect(Math.abs(translateX(moonGroup()) - st.moon.x)).toBeGreaterThan(1)
    const d = linesPath().getAttribute('d') ?? ''
    const first = st.lines[0][0]
    expect(d.startsWith(`M${wideX(first[0]).toFixed(1)} ${first[1].toFixed(1)}`)).toBe(
      true,
    )
  })

  it('without wide sky the moon keeps her true-projection place (control)', () => {
    renderScene({ fakeNow: NIGHT })
    const st = nightState()
    expect(translateX(moonGroup())).toBeCloseTo(st.moon.x, 0)
  })

  it('reduced motion stills the ensō creep and holds the glow pulse', () => {
    const original = window.matchMedia
    window.matchMedia = ((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    })) as typeof window.matchMedia
    try {
      renderScene()
      const sky = container.querySelector('svg.lsky-sky')!
      const sun = Array.from(sky.querySelectorAll('image')).find((el) =>
        (el.getAttribute('href') ?? '').includes('enso-sun'),
      )
      expect(sun?.getAttribute('transform')).toBe('rotate(0)')
      const paint = container.querySelector('.lsky-paint')!
      const glow = Array.from(paint.querySelectorAll('img')).find((el) =>
        (el.getAttribute('src') ?? '').includes('glow-white'),
      )
      expect(glow).toBeDefined()
      expect(glow!.style.opacity).toBe('0.55')
    } finally {
      window.matchMedia = original
    }
  })
})
