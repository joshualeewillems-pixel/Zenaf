// @vitest-environment jsdom
/**
 * LivingSkyScene — the painted scene as the Living Tree's renderer
 * (port plan §5, §8 Increment 1). The contract under test is the hit
 * overlay: 15 transparent tap groups — the seats and YOU at the
 * painted medallion centres, the seven places on the bottom line
 * above the scroll roller (founder ruling 2026-12-10) wearing
 * their strand logos — each carrying the production datum id
 * `onTap` has always received; the attention/invitation badges
 * living inside the seat groups with their established classes and
 * aria labels; and the user's photo over the painted YOU disc when
 * one is set.
 *
 * No JSX (vitest includes *.test.ts only): createElement throughout.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { LivingSkyScene, type SkyBadge } from './LivingSkyScene'
import { HIT_NODES, PLAQUE_LABELS, STRUCTURE_REGIONS } from './skyGeometry'
import { SKY_PATH_D } from './skyData'
import { APTOS_LAT, APTOS_LON, projectWide, stateAt, wideX } from './astro'
import { SKY_PREFS_DEFAULTS, type SkyPrefs } from './skyPrefs'
import type { SkyWeatherState } from './skyWeather'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const YOU_PHOTO = 'https://example.com/you.jpg'

let container: HTMLDivElement
let root: Root
let taps: string[]
let tapTargets: string[]

function renderScene(opts?: {
  badges?: Record<string, SkyBadge>
  seatLogos?: Record<string, string | null>
  userAvatarUrl?: string
  prefs?: SkyPrefs
  weather?: SkyWeatherState
  /** Pin the scene's clock (only Date is faked; rAF stays real). */
  fakeNow?: Date
}) {
  taps = []
  tapTargets = []
  if (opts?.fakeNow) {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(opts.fakeNow)
  }
  act(() => {
    root.render(
      React.createElement(LivingSkyScene, {
        badges: opts?.badges ?? {},
        seatLogos: opts?.seatLogos,
        userAvatarUrl: opts?.userAvatarUrl,
        youImgBroken: false,
        onYouImgError: () => {},
        onTap: (id: string, target: string) => {
          taps.push(id)
          tapTargets.push(target)
        },
        prefs: opts?.prefs,
        weather: opts?.weather,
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
    // Every group is a real tap target at its tabled hit radius:
    // 30 units for the seats and YOU, 18.8 for the bottom-line
    // places (0.625×, founder ruling 2026-12-10).
    groups.forEach((g, i) => {
      expect(g.querySelector('circle')?.getAttribute('r')).toBe(
        String(HIT_NODES[i].hitR),
      )
    })
  })

  it('a tap dispatches the datum id the view has always received', () => {
    renderScene()
    clickGroup('arch-mentor')
    clickGroup('you')
    clickGroup('agent-image')
    clickGroup('arch-skeptic')
    expect(taps).toEqual(['arch-mentor', 'you', 'agent-image', 'arch-skeptic'])
    // Every medallion dispatches with the 'logo' target class
    // (founder ruling, 2026-12-11: logos open conversations).
    expect(tapTargets).toEqual(['logo', 'logo', 'logo', 'logo'])
  })

  it('hit groups carry accessible names', () => {
    renderScene()
    expect(hitGroup('arch-mentor').getAttribute('aria-label')).toBe('Mentor')
    expect(hitGroup('you').getAttribute('aria-label')).toBe('You')
    // The places carry the founder's quality words, not names
    // (ruling 2026-12-10; rotunda's "security" is his override of
    // the record's "architecture").
    expect(hitGroup('agent-image').getAttribute('aria-label')).toBe('coordinating')
    expect(hitGroup('agent-word').getAttribute('aria-label')).toBe('security')
    expect(hitGroup('agent-number').getAttribute('aria-label')).toBe('strategy')
    expect(hitGroup('agent-body').getAttribute('aria-label')).toBe('discernment')
    expect(hitGroup('agent-people').getAttribute('aria-label')).toBe('growth')
    expect(hitGroup('agent-sound').getAttribute('aria-label')).toBe('relationships')
    expect(hitGroup('agent-self').getAttribute('aria-label')).toBe('creativity')
  })

  it('the place logos render on the bottom line; unpassed seats keep initials', () => {
    renderScene()
    const img = hitGroup('agent-body').querySelector('image')
    expect(img?.getAttribute('href')).toContain('hands-logo')
    // No seat logos passed in: every seat keeps its initials in
    // its disc (2026-12-11 live-expression fix — the painting
    // carries no emblems, so the overlay carries the marks).
    expect(hitGroup('arch-mentor').querySelector('image')).toBeNull()
    expect(hitGroup('arch-mentor').querySelector('text')?.textContent).toBe(
      'Me',
    )
    // The line's ends: Bonsai left, Scrolls right, both at y 604 —
    // just above the painting's bottom scroll roller.
    expect(hitGroup('agent-body').getAttribute('transform')).toBe(
      'translate(28.6,604)',
    )
    expect(hitGroup('agent-self').getAttribute('transform')).toBe(
      'translate(371.4,604)',
    )
  })

  it('a passed seat logo renders in its disc; unmet seats keep initials', () => {
    renderScene({ seatLogos: { mentor: 'https://example.com/mentor-logo.png' } })
    const mentor = hitGroup('arch-mentor')
    expect(mentor.querySelector('image')?.getAttribute('href')).toBe(
      'https://example.com/mentor-logo.png',
    )
    expect(mentor.querySelector('text')).toBeNull()
    const champion = hitGroup('arch-champion')
    expect(champion.querySelector('image')).toBeNull()
    expect(champion.querySelector('text')?.textContent).toBe('Ch')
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

  it('the photo wears the golden ring the seat emblems carry (founder directive, 2026-12-11)', () => {
    renderScene({ userAvatarUrl: YOU_PHOTO })
    const you = hitGroup('you')
    const circles = Array.from(you.querySelectorAll('circle'))
    // The gold band: 2.0 wide centred on r = discR − 1.0 (the
    // emblems' ≈0.07R band at the rim, measured on the seat art).
    const band = circles.find((c) => c.getAttribute('stroke') === '#c9a227')
    expect(band).not.toBeUndefined()
    expect(band!.getAttribute('stroke-width')).toBe('2')
    expect(band!.getAttribute('r')).toBe('27.8')
    // The finished edge is the seats' own: r = discR, 1.2,
    // rgba(11,10,9,0.55) — the same circle the seat logos get.
    const edge = circles.find(
      (c) => c.getAttribute('stroke') === 'rgba(11,10,9,0.55)',
    )
    expect(edge).not.toBeUndefined()
    expect(edge!.getAttribute('stroke-width')).toBe('1.2')
    expect(edge!.getAttribute('r')).toBe('28.8')
  })

  it('no photo, no ring — the ring belongs to the avatar', () => {
    renderScene()
    const circles = Array.from(hitGroup('you').querySelectorAll('circle'))
    expect(
      circles.some((c) => c.getAttribute('stroke') === '#c9a227'),
    ).toBe(false)
  })
})

describe('the painted scene itself', () => {
  it('world painting, glow stack and the XII numeral are present', () => {
    renderScene()
    const sky = container.querySelector('svg.lsky-sky')
    expect(sky).not.toBeNull()
    const hrefs = Array.from(sky!.querySelectorAll('image')).map(
      (el) => el.getAttribute('href') ?? '',
    )
    expect(hrefs.some((h) => h.includes('world-scroll'))).toBe(true)
    expect(hrefs.some((h) => h.includes('enso-sun'))).toBe(true)
    expect(hrefs.some((h) => h.includes('moon-face'))).toBe(true)
    const paint = container.querySelector('.lsky-paint')
    expect(paint).not.toBeNull()
    expect(paint!.querySelectorAll('img')).toHaveLength(2)
    expect(sky!.textContent).toContain('XII')
  })

  it('the sky mask is the painting transparency: ridge sky plus behind-tree pockets', () => {
    // The mask path is derived from world-scroll.webp's own alpha
    // (2026-12-11): first the ridge contour (live-expression fix —
    // the retired study-plate trace reached y=242 and let the
    // dawn wash veil the canopy), then extended the same day by
    // the founder's directive to cut the cream behind the tree:
    // the path now carries the ridge sky loop AND the pocket
    // loops behind the branches and trunk. Pins: the sky still
    // starts at the frame top (min y = 0); the pockets reach into
    // the trunk zone (max y in the 300–400 band) but never into
    // the ground world below it; and the path is several loops,
    // not one band. (The earlier pin — every y ≤ 135 — was the
    // ridge-only mask; the directive itself supersedes it.)
    const nums = SKY_PATH_D.match(/-?\d+(?:\.\d+)?/g)!.map(Number)
    const ys = nums.filter((_, i) => i % 2 === 1)
    expect(Math.min(...ys)).toBe(0)
    expect(Math.max(...ys)).toBeGreaterThanOrEqual(300)
    expect(Math.max(...ys)).toBeLessThanOrEqual(400)
    expect((SKY_PATH_D.match(/M/g) ?? []).length).toBeGreaterThanOrEqual(5)
    // The wash raster is re-scoped to the sky band (height 150),
    // so its horizon blaze pools at the ridge under the mask.
    renderScene()
    const wash = container.querySelector('svg.lsky-sky image[href*="wash-dawn"]')
    expect(wash?.getAttribute('height')).toBe('150')
    expect(wash?.getAttribute('width')).toBe('400')
    // The wash must STRETCH to its box (founder find, 2026-12-11):
    // the asset's aspect (1200×750) ≠ the box's (400×150), so the
    // SVG default ("xMidYMid meet") letterboxed it to a 240-wide
    // centred rectangle and the dusk sky showed as a rectangle
    // flanked by bare parchment. Pin the attribute so the
    // letterbox can never silently return.
    expect(wash?.getAttribute('preserveAspectRatio')).toBe('none')
  })

  it('the top scroll roller spans the scene top (2026-12-11)', () => {
    renderScene()
    const sky = container.querySelector('svg.lsky-sky')
    const roller = sky!.querySelector('image[href*="scroll-top-roller"]')
    expect(roller).not.toBeNull()
    expect(roller!.getAttribute('x')).toBe('0')
    expect(roller!.getAttribute('y')).toBe('0')
    expect(roller!.getAttribute('width')).toBe('400')
    // The band (32.31 units) clears the XII station and the
    // canopy top — it is a frame edge, not a sky element.
    expect(Number(roller!.getAttribute('height'))).toBeLessThan(40)
  })

  it('the falling-leaves layer is restored (founder directive, 2026-12-11)', () => {
    // The scroll-completion build removed the layer; the
    // founder's verdict was the opposite of its intent (the
    // animated leaves went, the painting's static ones stayed),
    // so scroll3 restores the layer exactly — seven leaves, and
    // the green leaf's lane at x=24 (the #662 correction that
    // moved it off the bonsai plaque).
    renderScene()
    const leaves = container.querySelector('.lsky-leaves')
    expect(leaves).not.toBeNull()
    expect(container.querySelectorAll('.lsky-leaf-fall')).toHaveLength(7)
    expect(leaves!.firstElementChild?.getAttribute('transform')).toBe(
      'translate(24 0)',
    )
  })

  it('the water rides on per-channel canvases above the sky svg (Aria’s water, 2026-12-11)', () => {
    // Scroll3: one small canvas per channel — the two falls and
    // the Well's spout + pool — instead of one full-frame canvas.
    renderScene()
    expect(container.querySelectorAll('canvas.lsky-falls')).toHaveLength(2)
    expect(container.querySelectorAll('canvas.lsky-well')).toHaveLength(2)
    for (const c of container.querySelectorAll('canvas.lsky-water')) {
      expect(c.getAttribute('style')).toContain('left:')
    }
  })

  it('the celestial group rides BELOW the painting, unmasked (scroll2 fix)', () => {
    // The sun painted over the tree because the celestial group
    // sat above the painting inside the sky mask, whose pockets
    // admitted the disc in front of the foliage. Now the bodies
    // sit behind the painting and its own alpha occludes them.
    renderScene()
    const sky = container.querySelector('svg.lsky-sky')!
    const world = sky.querySelector('image[href*="world-scroll"]')!
    const sun = sky.querySelector('image[href*="enso-sun"]')!
    const moon = sky.querySelector('image[href*="moon-face"]')!
    const before = (a: Element, b: Element) =>
      Boolean(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
    expect(before(sun, world)).toBe(true)
    expect(before(moon, world)).toBe(true)
    // Neither the world image nor the celestial group is masked:
    // occlusion comes from the painting's alpha alone.
    expect(world.closest('[mask]')).toBeNull()
    expect(sun.closest('[mask]')).toBeNull()
    // The grades paint twice — backdrop rects (below the
    // bodies, inside the svg) and the world pass above the
    // painting. Since scroll3 the world pass is HTML divs under
    // the raster world-grade-mask (the painting's alpha as a
    // CSS mask-image): the 30-loop vector world mask is gone —
    // it repainted the full frame on every pinch-zoom frame.
    const rects = Array.from(sky.querySelectorAll('rect'))
    const gradeDivs = Array.from(
      container.querySelectorAll('.lsky-grades .lsky-grade'),
    ) as unknown as HTMLElement[]
    expect(gradeDivs).toHaveLength(5)
    const fills: Array<[string, string]> = [
      ['#2b3c66', 'rgb(43, 60, 102)'],
      ['#26365e', 'rgb(38, 54, 94)'],
      ['#3c4652', 'rgb(60, 70, 82)'],
      ['#becbc4', 'rgb(190, 203, 196)'],
    ]
    for (const [fill, rgb] of fills) {
      const rect = rects.filter((r) => r.getAttribute('fill') === fill)
      expect(rect).toHaveLength(1)
      expect(rect[0].closest('[mask]')).toBeNull()
      expect(before(rect[0], sun)).toBe(true)
      const div = gradeDivs.find((d) => d.style.backgroundColor === rgb)
      expect(div).toBeDefined()
      expect(div!.style.maskImage).toContain('world-grade-mask')
      expect(before(world, div!)).toBe(true)
    }
    expect(sky.querySelector('#lsky-world-mask')).toBeNull()
    expect(
      container.querySelector('[mask="url(#lsky-world-mask)"]'),
    ).toBeNull()
    // The wash stays with the sky: below the painting, still
    // scoped by the sky mask (ridge pooling, PR #662).
    const wash = sky.querySelector('image[href*="wash-dawn"]')!
    expect(before(wash, world)).toBe(true)
    expect(wash.closest('[mask]')?.getAttribute('mask')).toBe(
      'url(#lsky-sky-mask)',
    )
  })
})

describe('the lettered plaques (2026-12-11)', () => {
  const PLAQUES: Array<[string, string]> = [
    ['agent-body', 'discernment'],
    ['agent-word', 'security'],
    ['agent-self', 'creativity'],
    ['agent-number', 'strategy'],
    ['agent-people', 'growth'],
    ['agent-image', 'coordinating'],
    ['agent-sound', 'relationships'],
  ]

  function plaqueGroup(id: string): Element {
    const g = container.querySelector(`g.lplaque[data-plaque-for="${id}"]`)
    if (!g) throw new Error(`plaque group "${id}" not found`)
    return g
  }

  it('letters all seven plaques with the founder’s words — and adds no lnode groups', () => {
    renderScene()
    const groups = Array.from(container.querySelectorAll('g.lplaque'))
    expect(groups).toHaveLength(7)
    // The bottom line's fifteen groups are untouched.
    expect(container.querySelectorAll('g.lnode')).toHaveLength(15)
    for (const [id, word] of PLAQUES) {
      const g = plaqueGroup(id)
      expect(g.getAttribute('aria-label')).toBe(word)
      expect(g.querySelector('text')?.textContent).toBe(word)
    }
  })

  it('each plaque sits at its measured painting position, word fitted to the plaque', () => {
    renderScene()
    // Rotunda, re-measured 2026-12-11 (scroll2 fix): the word is
    // centred on the cartouche's INNER panel (flood fill on the
    // placed painting: 391–544 × 957–1010 px → centre
    // (198.7, 368.2) scene, panel 65.0 × 22.5 units).
    const rotunda = plaqueGroup('agent-word')
    expect(rotunda.getAttribute('transform')).toBe('translate(198.7,368.2)')
    const text = rotunda.querySelector('text')!
    // The word is fitted inside the INNER panel via textLength:
    // 88% of the panel's 65.0 units, never the panel's full width.
    expect(Number(text.getAttribute('textLength'))).toBeCloseTo(57.2, 1)
    expect(Number(text.getAttribute('textLength'))).toBeLessThan(65)
  })

  it('every plaque word is centred in its inner cartouche (scroll2 fix)', () => {
    renderScene()
    // The measured inner panels (PLAQUE_LABELS): each group's
    // transform is the panel centre and the fitted word length
    // stays inside the panel width with margin on both sides.
    for (const p of PLAQUE_LABELS) {
      const g = plaqueGroup(p.nodeId)
      expect(g.getAttribute('transform')).toBe(
        `translate(${p.x},${p.y})`,
      )
      const text = g.querySelector('text')!
      expect(Number(text.getAttribute('textLength'))).toBeLessThan(p.iw)
      expect(Number(text.getAttribute('textLength'))).toBeCloseTo(
        0.88 * p.iw,
        0,
      )
      // The lettering fits the panel's height too.
      expect(p.fontSize).toBeLessThan(p.ih)
    }
  })

  it('tapping a plaque dispatches the same datum id as its bottom-line logo', () => {
    renderScene()
    act(() => {
      plaqueGroup('agent-word').dispatchEvent(
        new window.MouseEvent('click', { bubbles: true }),
      )
    })
    act(() => {
      plaqueGroup('agent-sound').dispatchEvent(
        new window.MouseEvent('click', { bubbles: true }),
      )
    })
    expect(taps).toEqual(['agent-word', 'agent-sound'])
    // …but with the 'plaque' target class (founder ruling,
    // 2026-12-11: plaques open the place's interface; only the
    // logos open conversations).
    expect(tapTargets).toEqual(['plaque', 'plaque'])
  })

  it('a tap on each plaque’s own hit rect dispatches its place — all seven (scroll2 fix)', () => {
    renderScene()
    // The rect is the real tap target on device: it must claim
    // the tap itself (pointer-events: all, its own click
    // dispatch), the group must carry the same data-node-id as
    // the bottom-line group, and tapping it must fire exactly
    // the place's id — the same destination as its logo.
    for (const p of PLAQUE_LABELS) {
      const g = plaqueGroup(p.nodeId)
      expect(g.getAttribute('data-node-id')).toBe(p.nodeId)
      const rect = g.querySelector('rect.lplaque-hit')!
      expect((rect as unknown as HTMLElement).style.pointerEvents).toBe('all')
      act(() => {
        rect.dispatchEvent(new window.MouseEvent('click', { bubbles: true }))
      })
    }
    expect(taps).toEqual(PLAQUE_LABELS.map((p) => p.nodeId))
    expect(tapTargets).toEqual(PLAQUE_LABELS.map(() => 'plaque'))
  })
})

describe('the painted structures (founder ruling, 2026-12-11)', () => {
  function structureGroup(id: string): Element {
    const g = container.querySelector(`g.lstructure[data-structure-for="${id}"]`)
    if (!g) throw new Error(`structure group "${id}" not found`)
    return g
  }

  it('all seven structures are tap targets, rendered under the logos and plaques', () => {
    renderScene()
    const groups = Array.from(container.querySelectorAll('g.lstructure'))
    expect(groups).toHaveLength(7)
    expect(groups.map((g) => g.getAttribute('data-structure-for'))).toEqual(
      STRUCTURE_REGIONS.map((r) => r.nodeId),
    )
    // Render order is hit priority: structures first, then the
    // node discs, then the plaques (the #664 rule — a logo or
    // plaque overlapping a structure keeps its own tap).
    const hitSvg = container.querySelector('svg.lsky-hit')!
    const order = Array.from(hitSvg.querySelectorAll('g.lstructure, g.lnode, g.lplaque'))
    const firstNode = order.findIndex((g) => g.classList.contains('lnode'))
    const firstPlaque = order.findIndex((g) => g.classList.contains('lplaque'))
    const lastStructure = order.reduce(
      (acc, g, i) => (g.classList.contains('lstructure') ? i : acc),
      -1,
    )
    expect(lastStructure).toBeGreaterThanOrEqual(0)
    expect(lastStructure).toBeLessThan(firstNode)
    expect(firstNode).toBeLessThan(firstPlaque)
    // Each rect claims its tap the way the plaques' rects do.
    for (const g of groups) {
      const rect = g.querySelector('rect.lstructure-hit')!
      expect((rect as unknown as HTMLElement).style.pointerEvents).toBe('all')
    }
  })

  it('a structure tap dispatches its place id with the structure target class', () => {
    renderScene()
    for (const r of STRUCTURE_REGIONS) {
      const rect = structureGroup(r.nodeId).querySelector('rect.lstructure-hit')!
      act(() => {
        rect.dispatchEvent(new window.MouseEvent('click', { bubbles: true }))
      })
    }
    expect(taps).toEqual(STRUCTURE_REGIONS.map((r) => r.nodeId))
    expect(tapTargets).toEqual(STRUCTURE_REGIONS.map(() => 'structure'))
  })

  it('structure bounds stay clear of the seat discs above and the bottom line below', () => {
    // The seats' lowest hit edge: skeptic (y 268.5 + hitR 30).
    const seatFloor = Math.max(
      ...HIT_NODES.filter((n) => n.archetypeId).map((n) => n.y + n.hitR),
    )
    // The bottom line's highest hit edge: 604 − 18.8.
    const lineTop = 604 - 18.8
    for (const r of STRUCTURE_REGIONS) {
      expect(r.y).toBeGreaterThanOrEqual(seatFloor)
      expect(r.y + r.h).toBeLessThanOrEqual(lineTop + 7) // the well/tea bases meet the line's stones; logos still win by render order
    }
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

describe('live weather (Increment 2)', () => {
  /* Night: 2026-11-10 00:00 — the moon is up and nightF is 1, so
   * the moon dimmer table reads directly off the moon group and
   * cloud shadows are fully faded. (In the suite's TZ=UTC frame
   * the Aptos day straddles UTC midnight, so stateAt's arc law
   * keeps every hour of this date on the night curve — the
   * nightF-following test below derives its expectations from
   * stateAt itself, as the Increment 3 tests do.) */
  const NIGHT = new Date(2026, 10, 10, 0, 0, 0)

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
  function clouds(): HTMLElement[] {
    return Array.from(container.querySelectorAll('.lsky-cloud')) as unknown as HTMLElement[]
  }
  function shadows(): HTMLElement[] {
    return Array.from(container.querySelectorAll('.lsky-shadow')) as unknown as HTMLElement[]
  }
  function skyRects(): SVGRectElement[] {
    return Array.from(
      container.querySelectorAll('svg.lsky-sky rect'),
    ) as unknown as SVGRectElement[]
  }
  function gradeRect(fill: string): SVGRectElement {
    const r = skyRects().find((el) => el.getAttribute('fill') === fill)
    if (!r) throw new Error(`grade rect ${fill} not found`)
    return r
  }

  it('paints the study layer stack: 6 clouds, 6 shadows, fog, one precip canvas', () => {
    renderScene({ weather: 'Cloud' })
    expect(clouds()).toHaveLength(6)
    expect(shadows()).toHaveLength(6)
    expect(container.querySelector('.lsky-fog')).not.toBeNull()
    expect(container.querySelectorAll('canvas.lsky-precip')).toHaveLength(1)
    // The weather layers sit between the sky and the hit overlay:
    // shadows + clouds below the paint stack, fog + canvas above it.
    const order = Array.from(container.querySelector('.lsky')!.children)
    const idx = (sel: string) => order.findIndex((el) => el.matches(sel))
    expect(idx('.lsky-shadows')).toBeGreaterThan(idx('svg.lsky-sky'))
    expect(idx('.lsky-clouds')).toBeGreaterThan(idx('.lsky-shadows'))
    expect(idx('.lsky-paint')).toBeGreaterThan(idx('.lsky-clouds'))
    expect(idx('.lsky-fog')).toBeGreaterThan(idx('.lsky-paint'))
    expect(idx('canvas.lsky-precip')).toBeGreaterThan(idx('.lsky-fog'))
    expect(idx('svg.lsky-hit')).toBeGreaterThan(idx('canvas.lsky-precip'))
  })

  it('Clear (the default) shows no weather at all', () => {
    renderScene({ fakeNow: NIGHT })
    for (const c of clouds()) expect(c.style.opacity).toBe('0')
    for (const s of shadows()) expect(parseFloat(s.style.opacity)).toBe(0)
    expect(
      (container.querySelector('.lsky-fog') as unknown as HTMLElement).style.opacity,
    ).toBe('0')
    expect(gradeRect('#3c4652').getAttribute('opacity')).toBe('0')
    expect(gradeRect('#becbc4').getAttribute('opacity')).toBe('0')
    // The moon rides at the Clear row of the dimmer table: full.
    expect(moonGroup().getAttribute('opacity')).toBe('1.00')
  })

  it('Cloud: paper clouds at 0.88; shadows and brightness follow nightF', () => {
    const DAWN = new Date(2026, 10, 10, 4, 0, 0)
    renderScene({ fakeNow: DAWN, weather: 'Cloud' })
    const st = stateAt(240, new Date(2026, 10, 10), APTOS_LAT, APTOS_LON)
    expect(st.grades.nightF).toBeGreaterThan(0)
    expect(st.grades.nightF).toBeLessThan(1)
    const nightDim = 1 - 0.5 * st.grades.nightF
    for (const c of clouds()) {
      expect(c.style.opacity).toBe('0.88')
      expect(c.style.filter).toBe(
        `blur(9px) brightness(${nightDim.toFixed(2)})`,
      )
    }
    for (const s of shadows())
      expect(parseFloat(s.style.opacity)).toBeCloseTo(
        0.95 * (1 - st.grades.nightF),
        2,
      )
    expect(gradeRect('#3c4652').getAttribute('opacity')).toBe('0')
  })

  it('cloud shadows fade out at night (nightF), as the study fades them', () => {
    renderScene({ fakeNow: NIGHT, weather: 'Cloud' })
    for (const s of shadows()) expect(parseFloat(s.style.opacity)).toBe(0)
    for (const c of clouds()) expect(c.style.opacity).toBe('0.88')
  })

  it('Fog: the fog layer at 0.95 and the moon dimmed to its Fog row', () => {
    renderScene({ fakeNow: NIGHT, weather: 'Fog' })
    expect(
      (container.querySelector('.lsky-fog') as unknown as HTMLElement).style.opacity,
    ).toBe('0.95')
    expect(moonGroup().getAttribute('opacity')).toBe('0.30')
    for (const c of clouds()) expect(c.style.opacity).toBe('0')
  })

  it('Rain: the rain grade at 0.16 and the moon at its Rain row', () => {
    renderScene({ fakeNow: NIGHT, weather: 'Rain' })
    expect(gradeRect('#3c4652').getAttribute('opacity')).toBe('0.16')
    expect(gradeRect('#becbc4').getAttribute('opacity')).toBe('0')
    expect(moonGroup().getAttribute('opacity')).toBe('0.25')
  })

  it('Storm: the darker rain grade, dimmer clouds, the moon at its Storm row', () => {
    renderScene({ fakeNow: NIGHT, weather: 'Storm' })
    expect(gradeRect('#3c4652').getAttribute('opacity')).toBe('0.34')
    for (const c of clouds()) {
      expect(c.style.opacity).toBe('0.6')
      expect(c.style.filter).toBe('blur(9px) brightness(0.40)')
    }
    expect(moonGroup().getAttribute('opacity')).toBe('0.18')
    // Both lightning rects exist and rest at 0 between bolts.
    const bolts = skyRects().filter(
      (el) => el.getAttribute('fill') === '#f3cb94',
    )
    expect(bolts).toHaveLength(2)
    for (const b of bolts) expect(b.getAttribute('opacity')).toBe('0')
  })

  it('Snow: the pale grade, the ground band, and the moon at its Snow row', () => {
    renderScene({ fakeNow: NIGHT, weather: 'Snow' })
    expect(gradeRect('#becbc4').getAttribute('opacity')).toBe('0.18')
    const band = skyRects().find(
      (el) => el.getAttribute('fill') === 'url(#lsky-snow-band)',
    )
    expect(band).toBeDefined()
    expect(band!.getAttribute('opacity')).toBe('0.5')
    expect(moonGroup().getAttribute('opacity')).toBe('0.35')
    expect(gradeRect('#3c4652').getAttribute('opacity')).toBe('0')
  })

  it('mounting a precip state under jsdom (no canvas context) never throws', () => {
    expect(() => renderScene({ weather: 'Rain' })).not.toThrow()
    expect(() => renderScene({ weather: 'Snow' })).not.toThrow()
    expect(container.querySelector('canvas.lsky-precip')).not.toBeNull()
  })
})
