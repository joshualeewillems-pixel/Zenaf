// @vitest-environment jsdom
/**
 * Campaign Board — the 2026-11-29 package gates (founder
 * directions from his annotated screenshots of the live board):
 *
 *  1. The key stands in the painting's legend square, top
 *     right, with the system's real definitions; the bottom
 *     strip is gone. The square is fixed — its contents scroll
 *     internally.
 *  2. The painting's crown (banner, mountains, castle, key)
 *     renders at full strength; the wash begins at the
 *     painting's horizon (OV_CASTLE_CLEAR).
 *  3. The banner reads "Valen's Campaign Board" with the
 *     champion's lion in place of the painted △.
 *  4. Taps un-nest, then open maps — for a project lane AND
 *     for an initiative; the ground's fold-shut action is
 *     re-homed on its header's close control.
 *  5. Initiatives carry imagery: a stronghold-and-camp
 *     vignette at the header, and their massed terrain on
 *     their envelope line; a dateless initiative keeps the
 *     dignified minimum.
 *  6. The detail maps pan and pinch on two fingers, clamped;
 *     a double-tap resets; a waypoint drag under zoom commits
 *     through the inverse transform.
 *  7. The crown correction (founder, 2026-11-29, later
 *     evening, from his phone recording): the banner and the
 *     key stand in a frame-pinned crown overlay — static
 *     while the scene scrolls — with NO pasted rectangles:
 *     the key's box has no fill and no border, the banner has
 *     no patch, and the painting's own words are erased from
 *     the artwork itself (tone-matched; the asset bytes are
 *     checked elsewhere, the structure here).
 *  8. The crown's medium + the sky (founder, 2026-11-30,
 *     from his phone: "the key is still buried" — and "we
 *     should also have the sky above for this background"):
 *     the crown overlay is HTML now, not an SVG with a
 *     <foreignObject> key — its boxes are fractions of the
 *     frame, inside at phone width by construction — and
 *     the Living Sky's sun, moon and stars stand in the
 *     painting's sky band, clipped to its skyline.
 *
 * Painting itself — the artwork and sprites on a real screen —
 * is NOT established here: jsdom does not paint. What this
 * suite proves is composition (which elements, at what
 * strength, in which square) and that every referenced asset
 * file exists and carries valid image bytes. On-device
 * painting is the founder's phone check after deploy.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { readFileSync } from 'node:fs'
import { dateAtFraction, projectSpan, toLocalDateTimeString } from './boardLogic'

const chatProps = vi.hoisted(() => ({
  current: null as null | {
    context?: Record<string, unknown>
    stagedLabel?: string | null
    onStagedClear?: () => void
  },
}))

vi.mock('../chat/CouncilChat', async () => {
  const ReactMod = await import('react')
  return {
    default: (props: {
      context?: Record<string, unknown>
      stagedLabel?: string | null
      onStagedClear?: () => void
    }) => {
      chatProps.current = props
      return ReactMod.createElement(
        'div',
        { 'data-testid': 'valen-chat' },
        props.stagedLabel
          ? ReactMod.createElement('span', { 'data-testid': 'staged-chip' }, props.stagedLabel)
          : null,
      )
    },
  }
})

const fetchLog: { url: string; method: string; body?: string }[] = []

import CampaignBoardView from './CampaignBoardView'

vi.mock('./boardPreload', () => ({
  BOARD_ASSET_URLS: [] as string[],
  boardPreloader: {
    urls: [] as string[],
    preload: () => Promise.resolve(),
    ready: () => true,
  },
}))

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

function isoDaysFromNow(days: number): string {
  const d = new Date(Date.now() + days * 86_400_000)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

const BASE_PROJECT = {
  brief: '', owner_id: null, supporting_owner_ids: [], priority: '',
  start_date: null, end_date: null, estimated_weekly_hours: null,
  next_step_ai: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
}
const BASE_TASK = {
  parent_task_id: null, description: '', assignee_id: null, priority: '',
  estimated_hours: null, due_date: null, dependency_ids: [],
  completion_criteria: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
}

/** The package fixture: a dated initiative carrying a mountain
 *  and a grove (so its line and its lane both have imagery and
 *  layers), an undated sibling under it, and a second
 *  initiative with no dated work at all. */
const PROJECTS = [
  {
    ...BASE_PROJECT, id: 'p1', initiative_id: 'i1', title: 'Alpha build', status: 'Active',
    start_date: isoDaysFromNow(-5), end_date: isoDaysFromNow(25),
  },
  { ...BASE_PROJECT, id: 'p2', initiative_id: 'i1', title: 'Beta undated', status: 'Ready' },
  { ...BASE_PROJECT, id: 'p4', initiative_id: 'i2', title: 'Delta quiet', status: 'Ready' },
]
const TASKS = [
  // 24 recorded hours = 3 workdays in one step: The Mountain.
  { ...BASE_TASK, id: 'x1', project_id: 'p1', title: 'The big push', status: 'Todo', estimated_hours: 24, due_date: isoDaysFromNow(10) },
  // A parent with three children: The Grove (and its layer).
  { ...BASE_TASK, id: 'x2', project_id: 'p1', title: 'Branch work', status: 'Todo' },
  { ...BASE_TASK, id: 'x3', project_id: 'p1', title: 'Branch one', status: 'Todo', parent_task_id: 'x2', due_date: isoDaysFromNow(1) },
  { ...BASE_TASK, id: 'x4', project_id: 'p1', title: 'Branch two', status: 'Todo', parent_task_id: 'x2', due_date: isoDaysFromNow(3) },
  { ...BASE_TASK, id: 'x5', project_id: 'p1', title: 'Branch three', status: 'Todo', parent_task_id: 'x2', due_date: isoDaysFromNow(6) },
  // A blocked step: an obstacle on Alpha's route.
  { ...BASE_TASK, id: 'x6', project_id: 'p1', title: 'Stuck step', status: 'Blocked' },
  { ...BASE_TASK, id: 'b1', project_id: 'p2', title: 'Beta blocked step', status: 'Blocked' },
]

function stubFetch(overrides: Record<string, unknown> = {}) {
  const data: Record<string, unknown> = {
    '/vision-execution/ideas': [],
    '/vision-execution/initiatives': [
      { id: 'i1', title: 'Spring line' },
      { id: 'i2', title: 'Quiet ground' },
    ],
    '/vision-execution/projects': PROJECTS,
    '/vision-execution/tasks': TASKS,
    '/vision-execution/persons': [],
    '/vision-execution/assets': [],
    '/vision-execution/signals?status_not=resolved,dismissed': [],
    '/vision-execution/capacity-profiles': [],
    '/vision-execution/decisions?entity_type=project&limit=500': [],
    '/vision-execution/temporal/standing': {
      fold_seq: 0, allocation_series_version: 0, projects: {}, allocations: {}, persons: {},
    },
    ...overrides,
  }
  return vi.fn(async (url: string, options?: { method?: string; body?: string }) => {
    const method = options?.method ?? 'GET'
    fetchLog.push({ url, method, body: options?.body })
    if (method === 'PATCH') {
      const body = JSON.parse(options?.body ?? '{}') as { due_date?: string }
      const task = TASKS.find((t) => url.endsWith(`/${t.id}`))
      return {
        ok: true,
        status: 200,
        json: async () => ({ ...task, due_date: body.due_date }),
        text: async () => '',
      }
    }
    return {
      ok: true,
      status: 200,
      json: async () => data[url] ?? [],
      text: async () => '',
    }
  })
}

describe('CampaignBoardView — the 2026-11-29 package', () => {
  let container: HTMLDivElement
  let root: Root

  beforeEach(() => {
    fetchLog.length = 0
    chatProps.current = null
    vi.stubGlobal('fetch', stubFetch())
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
  })

  afterEach(() => {
    act(() => root.unmount())
    container.remove()
    vi.unstubAllGlobals()
  })

  async function flush() {
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0))
    })
  }

  async function renderBoard() {
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()
  }

  async function click(el: Element) {
    await act(async () => {
      el.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
  }

  async function openGround(id: string) {
    const rect = container.querySelector(`[data-initiative-ground="${id}"]`)
    expect(rect, `ground ${id}`).toBeTruthy()
    await click(rect!)
  }

  /** A project's lane group, found by its title. */
  function laneOf(title: string): Element {
    const lane = [...container.querySelectorAll('[data-testid="project-lane"]')].find((g) =>
      g.querySelector('text')?.textContent === title,
    )
    expect(lane, `lane ${title}`).toBeTruthy()
    return lane!
  }

  async function clickLane(title: string) {
    const hit = laneOf(title).querySelector('rect[fill-opacity="0"]')
    expect(hit).toBeTruthy()
    await click(hit!)
  }

  /** Into p1's focus board: open its ground, un-nest, open. */
  async function openFocus() {
    await openGround('i1')
    await clickLane('Alpha build')
    await clickLane('Alpha build')
    const svg = [...container.querySelectorAll('svg')].find(
      (s) => s.getAttribute('viewBox') === '0 0 800 500',
    )
    expect(svg).toBeTruthy()
    ;(svg as SVGSVGElement).getBoundingClientRect = () =>
      ({
        left: 0, top: 0, width: 800, height: 500, right: 800, bottom: 500, x: 0, y: 0,
        toJSON: () => {},
      }) as DOMRect
    return svg as SVGSVGElement
  }

  const pointer = (type: string, id: number, clientX: number, clientY: number) => {
    const ev = new MouseEvent(type, { bubbles: true, clientX, clientY })
    Object.defineProperty(ev, 'pointerId', { value: id })
    return ev
  }

  /* ---------------- Direction 1: the key ---------------- */

  it('the key stands in the painting’s legend square with the real definitions; the bottom strip is gone', async () => {
    await renderBoard()

    const key = container.querySelector('[data-testid="board-key"]') as HTMLElement
    expect(key).toBeTruthy()
    // The square is the painted scroll's footprint — contained,
    // no larger (founder's refinement): x 354, y 18, 116×108 of
    // the board, expressed since 2026-11-30 as fractions of the
    // crown band (the crown is HTML now — see Direction 7):
    // left 354/480, top 18/150, width 116/480, height 108/150.
    expect(key!.style.left).toBe('73.75%')
    expect(key!.style.top).toBe('12%')
    expect(key!.style.width).toBe('24.1667%')
    expect(key!.style.height).toBe('72%')
    // The geometry at the founder's phone width (390×844; the
    // frame is the viewport less the pane's 12px each side):
    // the key's box lands at 281.9–370.4px — fully inside,
    // with its right edge 470/480 of the frame, never at it.
    const frameW = 390 - 24
    const keyLeftPx = 12 + (parseFloat(key!.style.left) / 100) * frameW
    const keyRightPx = keyLeftPx + (parseFloat(key!.style.width) / 100) * frameW
    expect(keyLeftPx).toBeCloseTo(281.9, 1)
    expect(keyRightPx).toBeCloseTo(370.4, 1)
    expect(keyRightPx).toBeLessThanOrEqual(390)
    // And at any pan: the crown is frame-pinned HTML, so the
    // box rides the frame exactly — left + width is a constant
    // 470/480 < 1 of the frame wherever the frame is panned to.
    expect(parseFloat(key!.style.left) + parseFloat(key!.style.width)).toBeCloseTo((470 / 480) * 100, 3)
    // Its contents scroll INTERNALLY: the box itself never grows.
    const scroller = container.querySelector('[data-testid="board-key-scroll"]') as HTMLElement
    expect(scroller).toBeTruthy()
    expect(scroller.style.overflowY).toBe('auto')

    const text = key!.textContent ?? ''
    // The tally, the board's own units.
    expect(text).toContain('= 1 month')
    expect(text).toContain('= 1 week')
    expect(text).toContain('= 1 day')
    // Line standing — the S2 grammar, every drawn treatment.
    expect(text).toContain('rests on recorded spans')
    expect(text).toContain('recovered from evidence')
    expect(text).toContain('a derived forecast')
    expect(text).toContain('a visitor target')
    expect(text).toContain('a provisional hypothesis alone')
    // The marks, with declareTerrain's own thresholds.
    expect(text).toContain('a dependency joint')
    expect(text).toContain('N obstacles on the project')
    expect(text).toContain('the Mountain — one step of 2.5+ effort-days')
    expect(text).toContain('the Hill — one step of 1–2.5 effort-days')
    expect(text).toContain('Open Ground — one step under 1 effort-day')
    expect(text).toContain('the Grove — a step with 3+ subtasks')
    expect(text).toContain('the Copse — a step with exactly 2 subtasks')
    expect(text).toContain('a project’s seat')
    expect(text).toContain('the camp — a project’s start')
    expect(text).toContain('a recorded finish')
    expect(text).toContain('the finish is not yet dated')
    expect(text).toContain('an obstacle on the route')
    expect(text).toContain('no timeframe recorded')
    // The sprite marks are the board's own sprite files.
    const keySprites = [...key!.querySelectorAll('[data-testid="key-sprite"]')].map((s) =>
      s.getAttribute('data-sprite'),
    )
    expect(keySprites).toEqual(
      expect.arrayContaining(['hill', 'open', 'copse', 'stronghold', 'camp', 'finish-banner', 'obstacle-crag']),
    )
    // The bottom strip is gone — moved, not duplicated.
    expect(container.querySelector('[data-testid="scale-key"]')).toBeNull()
  })

  /* ---------------- Direction 2: the crown ---------------- */

  it('the crown renders at full strength over the washed base, feathering out at the painting’s horizon', async () => {
    await renderBoard()
    const base = container.querySelector('[data-testid="overview-art-base"]')
    const crown = container.querySelector('[data-testid="overview-art-crown"]')
    expect(base).toBeTruthy()
    expect(crown).toBeTruthy()
    // The working country keeps its accepted wash…
    expect(base!.getAttribute('opacity')).toBe('0.5')
    // …and the crown drawing stands unwashed, masked to the band.
    expect(crown!.getAttribute('opacity')).toBe('1')
    expect(crown!.getAttribute('mask')).toBe('url(#ov-art-crown-mask)')
    // The mask's feather: full strength until a breath above
    // the horizon (186 of ~599.8 board units), gone at it.
    const stops = [...container.querySelectorAll('#ov-art-crown-fade stop')].map((s) =>
      Number(s.getAttribute('offset')),
    )
    expect(stops).toHaveLength(4)
    expect(stops[0]).toBe(0)
    expect(stops[1]).toBeCloseTo((186 - 30) / 599.79, 2)
    expect(stops[2]).toBeCloseTo(186 / 599.79, 2)
    expect(stops[3]).toBe(1)
    // The focus map keeps its accepted wash — untouched.
    await openFocus()
    expect(container.querySelector('[data-testid="focus-map-art"]')!.getAttribute('opacity')).toBe('0.5')
  })

  /* ---------------- Direction 3: the banner ---------------- */

  it('the banner reads Valen’s Campaign Board, with the champion’s lion where the △ stood', async () => {
    await renderBoard()
    const banner = container.querySelector('[data-testid="board-banner"]')
    expect(banner).toBeTruthy()
    expect(banner!.textContent).toContain('Valen’s Campaign Board')
    const lion = banner!.querySelector('img')
    expect(lion).toBeTruthy()
    expect(lion!.getAttribute('src')).toContain('champion-logo')
    // The lion stands in the painted △'s seat (centre x 251 of
    // 480, top 23 of the 150 band) and the name on the ribbon's
    // line (centre x 228, baseline y 66) — fractions of the
    // frame now, the seats unchanged.
    expect((lion as HTMLElement).style.left).toBe('52.2917%')
    expect((lion as HTMLElement).style.top).toBe('15.3333%')
    const title = banner!.querySelector('span') as HTMLElement
    expect(title.style.left).toBe('47.5%')
    expect(title.style.top).toBe('44%')
    // At phone width the title's box is centred on the ribbon:
    // its anchor sits at 12 + 0.475 × 366 = 185.85px of 390.
    expect(12 + (parseFloat(title.style.left) / 100) * (390 - 24)).toBeCloseTo(185.85, 2)
    // The page's own heading agrees with the banner.
    expect(container.querySelector('h1')!.textContent).toBe('Valen’s Campaign Board')
  })

  /* ------------- Direction 7: the crown correction ------------- */

  it('the crown stands in a frame-pinned overlay, not on the scene — and nothing wears a rectangle', async () => {
    await renderBoard()

    // The crown band: sticky at the frame's top, zero-height,
    // carrying a shallow overlay in the board's own units.
    const crown = container.querySelector('[data-testid="board-crown"]') as HTMLElement
    expect(crown).toBeTruthy()
    expect(crown.style.position).toBe('sticky')
    expect(crown.style.top).toBe('0px')

    // The overlay is HTML (founder correction, 2026-11-30 —
    // "the key is still buried"): #535's crown was an SVG and
    // its key a <foreignObject>, and on the founder's phone
    // the key's HTML rode off the frame's right edge while
    // the painting and banner stood true. No SVG stands in
    // the crown any more, and no foreignObject anywhere on
    // the board: the crown's placement is plain HTML against
    // the frame itself.
    const overlay = crown.querySelector('[data-testid="board-crown-overlay"]') as HTMLElement
    expect(overlay).toBeTruthy()
    expect(overlay.style.aspectRatio).toBe('480 / 150')
    expect(crown.querySelector('svg')).toBeNull()
    expect(container.querySelectorAll('foreignObject')).toHaveLength(0)

    // Banner and key both live in the overlay…
    const banner = container.querySelector('[data-testid="board-banner"]')
    const key = container.querySelector('[data-testid="board-key"]') as HTMLElement
    expect(crown.contains(banner)).toBe(true)
    expect(crown.contains(key)).toBe(true)

    // …and the scene svg carries neither: it scrolls beneath
    // the crown without them.
    const sceneSvg = [...container.querySelectorAll('svg')].find((s) =>
      s.querySelector('[data-testid="overview-art-base"]'),
    )
    expect(sceneSvg).toBeTruthy()
    expect(sceneSvg!.querySelector('[data-testid="board-banner"]')).toBeNull()
    expect(sceneSvg!.querySelector('[data-testid="board-key"]')).toBeNull()

    // No pasted rectangles: the banner has no patch rect, and
    // the key's own box has neither fill nor border — the
    // lettering stands on the (erased) painting itself.
    expect(banner!.querySelector('rect')).toBeNull()
    expect(key.style.background).toBe('')
    expect(key.style.backgroundColor).toBe('')
    expect(key.style.border).toBe('')
    expect(key.style.borderWidth).toBe('')
  })

  /* ------------- Direction 8: the sky (2026-11-30) ------------- */

  it('the sky stands above the board — sun, moon and stars in the painting’s band, clipped to its skyline', async () => {
    await renderBoard()

    // The celestial layer lives in the SCENE (background —
    // it scrolls with the painting), never in the crown.
    const sceneSvg = [...container.querySelectorAll('svg')].find((s) =>
      s.querySelector('[data-testid="overview-art-base"]'),
    )
    const skyLayer = container.querySelector('[data-testid="board-sky"]')
    expect(skyLayer).toBeTruthy()
    expect(sceneSvg!.contains(skyLayer)).toBe(true)
    expect(container.querySelector('[data-testid="board-crown"]')!.contains(skyLayer)).toBe(false)

    // It is masked to the sky band: the group wears the
    // skyline clip, whose path is a closed band across the
    // painting's top (480 wide, ridge line under y≈140).
    expect(skyLayer!.getAttribute('clip-path')).toBe('url(#board-sky-clip)')
    const clipPath = container.querySelector('#board-sky-clip path')
    expect(clipPath).toBeTruthy()
    const d = clipPath!.getAttribute('d')!
    expect(d.startsWith('M0 0 H480')).toBe(true)
    expect(d.endsWith('Z')).toBe(true)

    // Whatever bodies the shared astronomy says are up right
    // now stand in the layer, at the projected places — the
    // same state boardSkyAt computes from stateAt (the anti-
    // fork pin lives in boardSky.test.ts; here the drawing
    // itself is pinned: a body's centre is its translate,
    // compared with a tolerance for the seconds between the
    // board's render and this recompute — the bodies crawl
    // far slower than the tolerance).
    const { boardSkyAt } = await import('./boardSky')
    const expected = boardSkyAt(new Date())
    const sunEl = container.querySelector('[data-testid="board-sky-sun"]')
    const moonEl = container.querySelector('[data-testid="board-sky-moon"]')
    const expSun = expected.bodies.find((b) => b.kind === 'sun')
    const expMoon = expected.bodies.find((b) => b.kind === 'moon')
    expect(Boolean(sunEl)).toBe(Boolean(expSun))
    expect(Boolean(moonEl)).toBe(Boolean(expMoon))
    const centreOf = (el: Element) => {
      const m = /translate\(([-\d.]+) ([-\d.]+)\)/.exec(el.getAttribute('transform') ?? '')
      expect(m, 'body translate').toBeTruthy()
      return { x: Number(m![1]), y: Number(m![2]) }
    }
    if (expSun) {
      const c = centreOf(sunEl!)
      expect(Math.abs(c.x - expSun.x)).toBeLessThan(2)
      expect(Math.abs(c.y - expSun.y)).toBeLessThan(2)
    }
    if (expMoon) {
      const c = centreOf(moonEl!)
      expect(Math.abs(c.x - expMoon.x)).toBeLessThan(2)
      expect(Math.abs(c.y - expMoon.y)).toBeLessThan(2)
      // The moon's terminator clip is drawn from her phase.
      const moonClip = container.querySelector('#board-sky-moon-clip path')
      expect(moonClip).toBeTruthy()
      expect(moonClip!.getAttribute('d')).toBeTruthy()
    }
    // Stars: the layer's circles are the astronomy's stars —
    // present exactly when the night gate is open, and every
    // one inside the band.
    const starEls = [...container.querySelectorAll('[data-testid="board-sky-star"]')]
    expect(starEls.length > 0).toBe(expected.stars.length > 0)
    for (const s of starEls) {
      expect(Number(s.getAttribute('cx'))).toBeGreaterThanOrEqual(0)
      expect(Number(s.getAttribute('cx'))).toBeLessThanOrEqual(480)
      expect(Number(s.getAttribute('cy'))).toBeGreaterThanOrEqual(0)
      expect(Number(s.getAttribute('cy'))).toBeLessThanOrEqual(104)
    }
  })

  /* ---------------- Direction 4: un-nest, then map ---------------- */

  it('a project lane un-nests on the first tap and opens its map on the second', async () => {
    await renderBoard()
    await openGround('i1')

    // Folded: the sentence stands (route, caption), the scenery
    // and the layers do not.
    expect(laneOf('Alpha build').getAttribute('data-expanded')).toBe('false')
    expect(container.querySelectorAll('[data-testid="route-layer"]')).toHaveLength(0)
    expect(container.querySelectorAll('[data-testid="route-line"]')).toHaveLength(1)

    // First tap: un-nested — the grove's layer stands — and the
    // board is still the overview.
    await clickLane('Alpha build')
    expect(laneOf('Alpha build').getAttribute('data-expanded')).toBe('true')
    expect(container.querySelectorAll('[data-testid="route-layer"]')).toHaveLength(1)
    expect(container.textContent).not.toContain('Plan A · by date')

    // Second tap: the project's map.
    await clickLane('Alpha build')
    expect(container.textContent).toContain('Plan A · by date')
    expect(container.textContent).toContain('← All projects')
  })

  it('an initiative un-nests on the first tap and opens its own map on the second; its close control folds it', async () => {
    await renderBoard()

    // First tap: un-nested — its projects stand.
    await openGround('i1')
    expect(container.textContent).toContain('Alpha build')
    expect(container.querySelector('[data-testid="initiative-map"]')).toBeNull()

    // The close control — the fold-shut action, re-homed —
    // folds the ground without opening any map.
    const close = container.querySelector('[data-testid="ground-close"]')
    expect(close).toBeTruthy()
    await click(close!)
    expect(container.textContent).not.toContain('Alpha build')
    expect(container.querySelector('[data-testid="initiative-map"]')).toBeNull()

    // Open again, then tap the OPEN ground: the initiative's map.
    await openGround('i1')
    const ground = container.querySelector('[data-initiative-ground="i1"]')!
    await click(ground)
    const map = container.querySelector('[data-testid="initiative-map"]')
    expect(map).toBeTruthy()
    expect(map!.textContent).toContain('Spring line')
    expect(map!.textContent).toContain('Plan A · by date')
    expect(map!.textContent).toContain('Plan B · dependencies first')
    // Both projects stand as waypoints on both routes; the
    // undated one at its camp.
    const waypoints = [...container.querySelectorAll('[data-testid="initiative-waypoint"]')]
    expect(waypoints).toHaveLength(4)
    const beta = waypoints.find((w) => w.getAttribute('data-project-id') === 'p2')!
    expect(beta.querySelector('[data-sprite="camp"]')).toBeTruthy()

    // A waypoint tap stages the project tentatively — context
    // and chip name it, and nothing writes.
    const alpha = waypoints.find((w) => w.getAttribute('data-project-id') === 'p1')!
    await click(alpha)
    expect(chatProps.current?.stagedLabel).toBe('Alpha build')
    expect(chatProps.current?.context).toMatchObject({ entity_type: 'project', entity_id: 'p1' })
    expect(fetchLog.filter((f) => f.method !== 'GET')).toHaveLength(0)
    expect(container.querySelector('[data-testid="initiative-map"]')).toBeTruthy()

    // A second tap on the same waypoint opens its focus board.
    const alphaAgain = [...container.querySelectorAll('[data-testid="initiative-waypoint"]')].find(
      (w) => w.getAttribute('data-project-id') === 'p1',
    )!
    await click(alphaAgain)
    expect(container.querySelector('[data-testid="initiative-map"]')).toBeNull()
    expect(container.textContent).toContain('← All projects')
    expect(chatProps.current?.context).toMatchObject({ entity_type: 'project', entity_id: 'p1' })
  })

  it('the initiative map’s back button returns to the overview', async () => {
    await renderBoard()
    await openGround('i2')
    const ground = container.querySelector('[data-initiative-ground="i2"]')!
    await click(ground)
    expect(container.querySelector('[data-testid="initiative-map"]')).toBeTruthy()
    const back = [...container.querySelectorAll('button')].find((b) =>
      b.textContent?.includes('← All projects'),
    )!
    await click(back)
    expect(container.querySelector('[data-testid="initiative-map"]')).toBeNull()
    expect(container.textContent).toContain('QUIET GROUND')
  })

  /* ---------------- Direction 5: initiative imagery ---------------- */

  it('initiatives carry imagery: a stronghold-and-camp vignette, and their massed terrain on the line', async () => {
    await renderBoard()
    const vignettes = [...container.querySelectorAll('[data-testid="initiative-vignette"]')]
    expect(vignettes).toHaveLength(2)
    for (const v of vignettes) {
      const sprites = [...v.querySelectorAll('[data-testid="initiative-vignette-sprite"]')].map((s) =>
        s.getAttribute('data-sprite'),
      )
      expect(sprites).toEqual(['stronghold', 'camp'])
    }
    // Spring line's projects declare a mountain (the massed
    // effort) and a grove (the cluster): both stand at the head
    // of its envelope line.
    const terrain = container.querySelector('[data-testid="initiative-terrain"]')
    expect(terrain).toBeTruthy()
    const kinds = [...terrain!.querySelectorAll('[data-testid="initiative-terrain-sprite"]')].map(
      (s) => s.getAttribute('data-sprite'),
    )
    expect(kinds).toEqual(['mountain', 'grove'])
    // Quiet ground has no dated projects: no line, no terrain —
    // the vignette alone, nothing invented.
    const quietHeader = [...container.querySelectorAll('[data-initiative-ground="i2"]')]
    expect(quietHeader).toHaveLength(1)
    expect(container.querySelectorAll('[data-testid="initiative-line"]')).toHaveLength(1)
  })

  /* ---------------- Direction 6: map gestures ---------------- */

  it('two fingers pinch and pan the focus map, clamped; a double-tap resets; one finger does nothing', async () => {
    ;(Element.prototype as unknown as { setPointerCapture: () => void }).setPointerCapture = () => {}
    await renderBoard()
    const svg = await openFocus()
    const viewport = () => container.querySelector('[data-testid="focus-viewport"]')!
    expect(viewport().getAttribute('transform')).toBeNull()

    const fire = async (type: string, id: number, x: number, y: number, target: Element = svg) => {
      await act(async () => {
        target.dispatchEvent(pointer(type, id, x, y))
      })
      await flush()
    }

    // One finger dragging the background: not a map gesture.
    await fire('pointerdown', 1, 200, 250)
    await fire('pointermove', 1, 320, 250)
    await fire('pointerup', 1, 320, 250)
    expect(viewport().getAttribute('transform')).toBeNull()

    // Pinch: two fingers spread symmetrically, the spread
    // doubling around (400, 250) — the scene doubles about
    // that point (centre unmoved, so no pan rides along).
    await fire('pointerdown', 1, 300, 250)
    await fire('pointerdown', 2, 500, 250)
    await fire('pointermove', 1, 200, 250)
    await fire('pointermove', 2, 600, 250)
    expect(viewport().getAttribute('transform')).toBe('translate(-400 -250) scale(2)')
    await fire('pointerup', 1, 200, 250)
    await fire('pointerup', 2, 600, 250)

    // Two-finger drag: both fingers move +60 in x — the scene
    // pans by exactly that, scale held.
    await fire('pointerdown', 1, 300, 250)
    await fire('pointerdown', 2, 500, 250)
    await fire('pointermove', 1, 360, 250)
    await fire('pointermove', 2, 560, 250)
    expect(viewport().getAttribute('transform')).toBe('translate(-340 -250) scale(2)')
    await fire('pointerup', 1, 360, 250)
    await fire('pointerup', 2, 560, 250)

    // A wild pinch-out is clamped at the maximum scale.
    await fire('pointerdown', 1, 390, 250)
    await fire('pointerdown', 2, 410, 250)
    await fire('pointermove', 2, 790, 250)
    const clamped = viewport().getAttribute('transform') ?? ''
    expect(clamped).toContain('scale(4)')
    await fire('pointerup', 1, 390, 250)
    await fire('pointerup', 2, 790, 250)

    // Double-tap (double-click) resets to the whole map.
    await act(async () => {
      svg.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))
    })
    await flush()
    expect(viewport().getAttribute('transform')).toBeNull()
  })

  it('a waypoint drag under zoom commits the date the inverse transform names', async () => {
    ;(Element.prototype as unknown as { setPointerCapture: () => void }).setPointerCapture = () => {}
    // Alpha's own span comes from its tasks' due dates.
    const dragTasks = [
      { ...BASE_TASK, id: 'tA', project_id: 'p1', title: 'Alpha step', due_date: isoDaysFromNow(10) },
      { ...BASE_TASK, id: 'tB', project_id: 'p1', title: 'Bravo step', due_date: isoDaysFromNow(12) },
      { ...BASE_TASK, id: 'tC', project_id: 'p1', title: 'Charlie step', due_date: isoDaysFromNow(14) },
      { ...BASE_TASK, id: 'tD', project_id: 'p1', title: 'Delta step', due_date: isoDaysFromNow(16) },
    ]
    vi.stubGlobal(
      'fetch',
      stubFetch({
        '/vision-execution/projects': [
          { ...BASE_PROJECT, id: 'p1', initiative_id: 'i1', title: 'Drag project', status: 'Active' },
        ],
        '/vision-execution/tasks': dragTasks,
      }),
    )
    await renderBoard()
    await openGround('i1')
    await clickLane('Drag project')
    await clickLane('Drag project')
    const svg = [...container.querySelectorAll('svg')].find(
      (s) => s.getAttribute('viewBox') === '0 0 800 500',
    )! as SVGSVGElement
    svg.getBoundingClientRect = () =>
      ({
        left: 0, top: 0, width: 800, height: 500, right: 800, bottom: 500, x: 0, y: 0,
        toJSON: () => {},
      }) as DOMRect

    const fire = async (type: string, id: number, x: number, y: number, target: Element = svg) => {
      await act(async () => {
        target.dispatchEvent(pointer(type, id, x, y))
      })
      await flush()
    }
    // Pinch to scale 2 about (400, 250): translate(-400, -250).
    await fire('pointerdown', 1, 300, 250)
    await fire('pointerdown', 2, 500, 250)
    await fire('pointermove', 1, 200, 250)
    await fire('pointermove', 2, 600, 250)
    await fire('pointerup', 1, 200, 250)
    await fire('pointerup', 2, 600, 250)
    expect(container.querySelector('[data-testid="focus-viewport"]')!.getAttribute('transform')).toBe(
      'translate(-400 -250) scale(2)',
    )

    // Alpha stands at scene x 64 (fraction 0) — on screen at
    // 64·2 − 400 = −272. Drag it +134.4 screen units: through
    // the inverse transform that is +67.2 scene units, fraction
    // 0.1 — and the commit must name exactly that date.
    const project = { ...BASE_PROJECT, id: 'p1', initiative_id: 'i1', title: 'Drag project', status: 'Active' }
    const span = projectSpan(project as never, dragTasks as never, Date.now())!
    const alpha = [...container.querySelectorAll('g')]
      .filter((g) => g.textContent?.startsWith('Alpha step'))
      .sort((a, b) => (a.textContent?.length ?? 0) - (b.textContent?.length ?? 0))[0]
    expect(alpha).toBeTruthy()
    await fire('pointerdown', 7, -272, 148, alpha)
    await fire('pointermove', 7, -137.6, 148, alpha)
    await fire('pointerup', 7, -137.6, 148, alpha)
    await flush()
    const patches = fetchLog.filter((f) => f.method === 'PATCH')
    expect(patches).toHaveLength(1)
    expect(patches[0].url).toContain('/vision-execution/tasks/tA')
    expect(JSON.parse(patches[0].body ?? '{}')).toEqual({
      due_date: toLocalDateTimeString(dateAtFraction(span, 0.1)),
    })
  })

  /* ---------------- The assets themselves ---------------- */

  it('every image the board draws names a real, decodable asset file', async () => {
    await renderBoard()
    await openGround('i1')
    // The board's image references, by basename: the painting,
    // the banner's lion, the key's and lanes' sprites.
    const hrefs = [...container.querySelectorAll('image, img')]
      .map((el) => el.getAttribute('href') ?? el.getAttribute('src') ?? '')
      .filter(Boolean)
    const basenames = new Set(hrefs.map((h) => h.split('/').pop()!))
    expect(basenames.size).toBeGreaterThan(5)
    const SIGNATURES: Record<string, (b: Uint8Array) => boolean> = {
      'campaign-map.jpg': (b) => b[0] === 0xff && b[1] === 0xd8,
      'champion-logo.png': (b) => b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47,
    }
    const ascii = (b: Uint8Array) => String.fromCharCode(...b)
    for (const name of basenames) {
      const candidates = [
        `src/campaign-board/assets/${name}`,
        `src/campaign-board/assets/sprites/${name}`,
        `src/assets/seats/${name}`,
        // The sky's faces (2026-11-30) keep their Living Sky home.
        `src/assets/living-sky/${name}`,
      ]
      const found = candidates.find((c) => {
        try {
          readFileSync(c)
          return true
        } catch {
          return false
        }
      })
      expect(found, `asset ${name} exists on disk`).toBeTruthy()
      const bytes = readFileSync(found!) as unknown as Uint8Array
      if (name.endsWith('.webp')) {
        expect(ascii(bytes.subarray(0, 4)), `${name} is RIFF`).toBe('RIFF')
        expect(ascii(bytes.subarray(8, 12)), `${name} is WEBP`).toBe('WEBP')
      } else if (SIGNATURES[name]) {
        expect(SIGNATURES[name](bytes), `${name} carries its format's signature`).toBe(true)
      }
    }
  })
})
