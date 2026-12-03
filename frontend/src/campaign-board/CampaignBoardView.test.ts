// @vitest-environment jsdom
/**
 * Campaign Board view — jsdom render verification.
 *
 * The board mounts against a stubbed Vision Execution API (the same
 * routes the product uses) and must render the overview from the
 * data under the standing display rule — parents and loose only:
 * initiative grounds stand closed (name + project count) and loose
 * camps stand open; a project's route, the scale key, and the
 * obstacle count derived from the blocked task appear once its
 * ground is opened. Clicking the route must open the focus board
 * with its two speculative plans, the declared mountain (largest
 * recorded effort), and the waypoint for the step. CouncilChat is
 * stubbed — the chat seam itself is covered by its own suite; here
 * only the board's rendering is under test.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { readFileSync } from 'node:fs'

/** The latest props the board handed CouncilChat — the staging pins
 *  read the conversation context and the staging chip from here. */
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
      // The stub renders the chat seam's staging chip to
      // CouncilChat's contract (the real component is pinned by
      // its own suite): the staged thing's name inside the chat,
      // with its dismissal, while it stands staged.
      return ReactMod.createElement(
        'div',
        { 'data-testid': 'valen-chat' },
        props.stagedLabel
          ? ReactMod.createElement(
              'span',
              { 'data-testid': 'staged-chip' },
              props.stagedLabel,
              props.onStagedClear
                ? ReactMod.createElement(
                    'button',
                    {
                      type: 'button',
                      'data-testid': 'staged-chip-clear',
                      onClick: props.onStagedClear,
                    },
                    'Set it down',
                  )
                : null,
            )
          : null,
      )
    },
  }
})

/** Every fetch the board makes, in order — the write pins read it. */
const fetchLog: { url: string; method: string }[] = []

import CampaignBoardView from './CampaignBoardView'
/** The board door, controllable per test: warm by default;
 *  the door test holds it shut and releases it by hand. */
const boardPreloadControl = vi.hoisted(() => ({
  ready: true,
  promise: Promise.resolve() as Promise<void>,
}))
vi.mock('./boardPreload', () => ({
  BOARD_ASSET_URLS: [] as string[],
  boardPreloader: {
    urls: [] as string[],
    preload: () => boardPreloadControl.promise,
    ready: () => boardPreloadControl.ready,
  },
}))


;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

function isoDaysFromNow(days: number): string {
  const d = new Date(Date.now() + days * 86_400_000)
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

const PROJECT = {
  id: 'p1',
  initiative_id: 'i1',
  title: 'Spring collection launch',
  brief: '',
  status: 'Active',
  owner_id: null,
  supporting_owner_ids: [],
  priority: '',
  start_date: isoDaysFromNow(-10),
  end_date: isoDaysFromNow(20),
  estimated_weekly_hours: null,
  next_step_ai: '',
  notes: '',
  created_at: '2026-05-01T00:00:00',
  updated_at: '2026-05-01T00:00:00',
}

const TASKS = [
  {
    id: 't1', project_id: 'p1', parent_task_id: null, title: 'Confirm the print run',
    description: '', assignee_id: null, status: 'Todo', priority: '',
    estimated_hours: 28, due_date: isoDaysFromNow(15), dependency_ids: [],
    completion_criteria: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
  },
  {
    id: 't2', project_id: 'p1', parent_task_id: null, title: 'Book the photographer',
    description: '', assignee_id: null, status: 'Blocked', priority: '',
    estimated_hours: 4, due_date: isoDaysFromNow(5), dependency_ids: [],
    completion_criteria: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
  },
]

function stubFetch(overrides: Record<string, unknown> = {}) {
  const data: Record<string, unknown> = {
    '/vision-execution/ideas': [],
    '/vision-execution/initiatives': [{ id: 'i1', title: 'Spring line' }],
    '/vision-execution/projects': [PROJECT],
    '/vision-execution/tasks': TASKS,
    '/vision-execution/persons': [],
    '/vision-execution/assets': [],
    '/vision-execution/signals?status_not=resolved,dismissed': [],
    '/vision-execution/capacity-profiles': [],
    '/vision-execution/decisions?entity_type=project&limit=500': [],
    '/vision-execution/temporal/standing': {
      fold_seq: 0,
      allocation_series_version: 0,
      projects: {},
      allocations: {},
      persons: {},
    },
    ...overrides,
  }
  return vi.fn(async (url: string, options?: { method?: string; body?: string }) => {
    const method = options?.method ?? 'GET'
    fetchLog.push({ url, method })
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

const PERSON = {
  id: 'per1', name: 'Pat Printer', role: '', relationship_type: '', contact_info: '',
  strengths: '', needs: '', wants: '', availability: '', notes: '',
  created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
}

const SIGNAL = {
  id: 's1', kind: 'blocker', title: 'Venue closed for repairs',
  detail: 'The hall is shut until the roof is fixed.', source: 'meeting extraction',
  source_excerpt: 'venue is closed for repairs', confidence: null,
  linked_initiative_id: null, linked_project_id: 'p1', linked_task_id: null,
  status: 'new', created_at: `${isoDaysFromNow(2)}T09:00:00`,
}

describe('CampaignBoardView', () => {
  let container: HTMLDivElement
  let root: Root

  beforeEach(() => {
    boardPreloadControl.ready = true
    boardPreloadControl.promise = Promise.resolve()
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

  /** Tap an initiative's ground open. */
  async function openGround(id: string) {
    const rect = container.querySelector(`[data-initiative-ground="${id}"]`)
    expect(rect, `ground ${id}`).toBeTruthy()
    await act(async () => {
      rect!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
  }

  /** The first lane tap target (route rows — not a ground). */
  function routeHit(): Element {
    const hit = [...container.querySelectorAll('svg rect')].find(
      (r) => r.getAttribute('fill-opacity') === '0' && !r.hasAttribute('data-initiative-ground'),
    )
    expect(hit).toBeTruthy()
    return hit!
  }

  /** Un-nest, then map (founder, 2026-11-29): a spanned lane's
   *  first tap expands it; the second opens its focus board.
   *  This helper performs both taps and lands on the focus
   *  board, as the suite's focus assertions expect. */
  /** The innermost <g> carrying a text. Since the focus scene
   *  stands under the viewport group (founder, 2026-11-29 —
   *  the pan/zoom transform), an outer group's text contains
   *  every label on the map; the node itself is the match with
   *  the least text around the sought words. */
  function innermostGroupWith(text: string): Element | undefined {
    return [...container.querySelectorAll('g')]
      .filter((g) => g.textContent?.includes(text))
      .sort((a, b) => (a.textContent?.length ?? 0) - (b.textContent?.length ?? 0))[0]
  }

  async function clickRoute() {
    await act(async () => {
      routeHit().dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    await act(async () => {
      routeHit().dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
  }

  it('renders the overview from VE data, then the focus board on click', async () => {
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()

    // Parents + loose only: the initiative's ground stands closed
    // — its name and count, but NOT its project.
    expect(container.textContent).toContain('SPRING LINE')
    expect(container.textContent).toContain('1 project')
    expect(container.textContent).not.toContain('Spring collection launch')
    expect(container.textContent).toContain('= 1 day')
    expect(container.querySelector('[data-testid="valen-chat"]')).not.toBeNull()

    // Open the ground: the project, its window, the obstacle count.
    await openGround('i1')
    expect(container.textContent).toContain('Spring collection launch')
    expect(container.textContent).toContain('◆ ×1')

    // Click the project's route row → focus board.
    await clickRoute()

    expect(container.textContent).toContain('Plan A · by date')
    expect(container.textContent).toContain('Plan B · dependencies first')
    expect(container.textContent).toContain('Confirm the print run')
    // 28 recorded hours = 3.5 workdays massed in one step → The Mountain.
    expect(container.textContent).toContain('The Mountain · 3.5d')
    expect(container.textContent).toContain('Confirmed blockage')
    expect(container.textContent).toContain('← All projects')
  })

  it('the key is the tally’s legend, and a route spells its span in whole units', async () => {
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()

    // The legend (founder, 2026-11-27): * is a month, • is a
    // week, . is a day — the glyphs the routes are spelled in.
    const keyGlyphs = [...container.querySelectorAll('[data-testid="key-glyph"]')].map((g) => g.textContent)
    expect(keyGlyphs).toEqual(['*', '•', '.'])
    expect(container.textContent).toContain('= 1 month')
    expect(container.textContent).toContain('= 1 week')
    expect(container.textContent).toContain('= 1 day')
    // The stage never shrinks below the whole painting: at the
    // board's width the art stands ~600 tall — even with every
    // ground closed. (2026-11-29: the key moved into the
    // painting's own legend square, so the stage is the
    // painting alone; the strip below it is gone. Later that
    // evening the crown — banner and key — moved again, into
    // its own shallow overlay pinned above the frame (an HTML
    // overlay since 2026-11-30; it was an svg in between); the
    // stage measured here is the scene svg, the one carrying
    // the painting.)
    const svg = [...container.querySelectorAll('svg')].find((s) =>
      s.querySelector('[data-testid="overview-art-base"]'),
    )!
    expect(Number(svg.getAttribute('viewBox')!.split(' ')[3])).toBeGreaterThanOrEqual(599)

    // The Spring project's span is 30 days — its route spells
    // exactly one month glyph, on a road 30 day-widths long
    // (the scale is the day pitch, 8.1: the fit cap 326/30
    // does not bind).
    await openGround('i1')
    const glyphs = [...container.querySelectorAll('[data-testid="route-glyph"]')].map((g) => g.textContent)
    expect(glyphs).toEqual(['*'])
    const line = container.querySelector('[data-testid="route-line"]')!
    expect(Number(line.getAttribute('x2')) - Number(line.getAttribute('x1'))).toBeCloseTo(30 * 8.1, 5)
  })

  it('draws the linked blocker signal + overcapacity; declarations render from the record, never from surface forms', async () => {
    const decisions = [
      {
        id: 'dec-hold-1', entity_type: 'project', entity_id: 'p1',
        decision_type: 'hold_placed',
        final_values_snapshot: { at: isoDaysFromNow(5) },
        created_at: '2026-05-02T00:00:00Z',
      },
      {
        id: 'dec-river-1', entity_type: 'project', entity_id: 'p1',
        decision_type: 'river_declaration',
        final_values_snapshot: { start: isoDaysFromNow(-2), end: isoDaysFromNow(3) },
        created_at: '2026-05-01T00:00:00Z',
      },
    ]
    vi.stubGlobal(
      'fetch',
      stubFetch({
        '/vision-execution/projects': [{ ...PROJECT, owner_id: 'per1', estimated_weekly_hours: 14 }],
        '/vision-execution/persons': [PERSON],
        '/vision-execution/capacity-profiles': [
          { person_id: 'per1', weekly_capacity_hours: 10, created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00' },
        ],
        '/vision-execution/signals?status_not=resolved,dismissed': [SIGNAL],
        '/vision-execution/decisions?entity_type=project&limit=500': decisions,
      }),
    )
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()

    // Overview → open the ground → focus via the route row's hit rect.
    await openGround('i1')
    await clickRoute()

    // The signal stands on the map as reported material, never confirmed.
    expect(container.textContent).toContain('Reported blocker')
    expect(container.textContent).toContain('Venue closed for repair')
    expect(container.textContent).not.toContain('Confirmed blockage — Venue')

    // The capacity picture is drawn: Pat is committed 14h against 10h — over.
    expect(container.textContent).toContain('Pat · 14/10h')
    expect(container.textContent).toContain('over')

    // The recorded declarations stand on the board from load: the
    // River band and the Hold, folded from the decision records.
    expect(container.textContent).toContain('The River')
    expect(container.textContent).toContain('Hold')

    // The scene stands on the campaign map, populated with its
    // artifacts (founder, 2026-11-28): the painting is the
    // ground, and the kit stands in it — the camp at the start,
    // the banner at the finish, the waystation for the Hold.
    expect(container.querySelector('[data-testid="focus-map-art"]')).not.toBeNull()
    const focusSprites = [...container.querySelectorAll('[data-sprite]')].map((i) =>
      i.getAttribute('data-sprite'),
    )
    expect(focusSprites).toContain('camp')
    expect(focusSprites).toContain('finish-banner')
    expect(focusSprites).toContain('hold-waystation')

    // Tapping the signal stages it tentatively — and summons NO
    // card: no standing prose, no detail text, no declare form.
    // Explanation is Valen's, in the chat.
    const marker = innermostGroupWith('Venue closed for repair')
    expect(marker).toBeTruthy()
    await act(async () => {
      marker!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    expect(container.textContent).not.toContain('standing: reported')
    expect(container.textContent).not.toContain('The hall is shut until the roof is fixed.')
    expect(container.textContent).not.toContain('Declare a River')
    // The tap wrote nothing.
    expect(fetchLog.filter((f) => f.method !== 'GET')).toHaveLength(0)
    // The staged signal SHOWS in the chat, under its recorded title.
    expect(chatProps.current?.stagedLabel).toBe('Venue closed for repairs')
    expect(
      container.querySelector('[data-testid="staged-chip"]')!.textContent,
    ).toContain('Venue closed for repairs')

    // Tapping the River stages it under the board's own name for it.
    const river = [...container.querySelectorAll('g')].find(
      (g) => g.textContent?.trim() === 'The River',
    )
    expect(river).toBeTruthy()
    await act(async () => {
      river!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    expect(chatProps.current?.stagedLabel).toBe('The River')

    // Tapping the Hold stages it as a Hold and its day.
    const hold = [...container.querySelectorAll('g')].find((g) =>
      (g.textContent ?? '').startsWith('Hold'),
    )
    expect(hold).toBeTruthy()
    await act(async () => {
      hold!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    expect(chatProps.current?.stagedLabel).toMatch(/^Hold · /)
    expect(fetchLog.filter((f) => f.method !== 'GET')).toHaveLength(0)

    // No declaration forms or header declaration controls exist.
    for (const banned of ['＋ River', '＋ Hold', 'Set window', 'Withdraw declaration', 'Remove hold', 'Set date']) {
      expect(container.textContent).not.toContain(banned)
    }
    expect(
      [...container.querySelectorAll('button')].some((b) => b.textContent?.includes('River')),
    ).toBe(false)
  })

  it('a waypoint drag reschedules and stages nothing; a tap stages tentatively and writes nothing', async () => {
    // jsdom has no pointer capture; the board's handlers call it.
    ;(Element.prototype as unknown as { setPointerCapture: () => void }).setPointerCapture = () => {}
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()
    await openGround('i1')
    await clickRoute()

    const waypoint = () => innermostGroupWith('Confirm the print run')
    expect(waypoint()).toBeTruthy()
    const pointer = (type: string, clientX: number) =>
      new MouseEvent(type, { bubbles: true, clientX })

    // DRAG: press, move well past the threshold, release. The due
    // date PATCH fires; the conversation context still names the
    // PROJECT — nothing was staged, no card summoned. Each event
    // dispatches in its own act so drag state settles between them.
    const g1 = waypoint()!
    await act(async () => { g1.dispatchEvent(pointer('pointerdown', 100)) })
    await act(async () => { g1.dispatchEvent(pointer('pointermove', 320)) })
    await act(async () => { g1.dispatchEvent(pointer('pointerup', 320)) })
    await flush()
    const patches = fetchLog.filter((f) => f.method === 'PATCH')
    expect(patches).toHaveLength(1)
    expect(patches[0].url).toContain('/vision-execution/tasks/t1')
    expect(chatProps.current?.context).toMatchObject({ entity_type: 'project', entity_id: 'p1' })
    // A drag stages nothing: no chip stands in the chat either.
    expect(chatProps.current?.stagedLabel).toBeNull()
    expect(container.querySelector('[data-testid="staged-chip"]')).toBeNull()

    // TAP: press and release without moving. The waypoint stages —
    // the context now names the TASK — and the fetch log gains no
    // write of any kind.
    fetchLog.length = 0
    const g2 = waypoint()!
    await act(async () => { g2.dispatchEvent(pointer('pointerdown', 100)) })
    await act(async () => { g2.dispatchEvent(pointer('pointerup', 100)) })
    await flush()
    expect(chatProps.current?.context).toMatchObject({ entity_type: 'task', entity_id: 't1' })
    expect(fetchLog.filter((f) => f.method !== 'GET')).toHaveLength(0)
    // The staging SHOWS in the chat: the chip stands inside the
    // chat pane carrying the record's own title.
    expect(chatProps.current?.stagedLabel).toBe('Confirm the print run')
    const chip = container.querySelector('[data-testid="valen-chat"] [data-testid="staged-chip"]')
    expect(chip).not.toBeNull()
    expect(chip!.textContent).toContain('Confirm the print run')

    // Setting it down FROM THE CHAT clears the staging exactly as
    // clearing it in the view does: context back to the project,
    // chip gone, still no writes.
    const clear = container.querySelector('[data-testid="staged-chip-clear"]')
    expect(clear).not.toBeNull()
    await act(async () => { (clear as HTMLElement).click() })
    await flush()
    expect(chatProps.current?.context).toMatchObject({ entity_type: 'project', entity_id: 'p1' })
    expect(chatProps.current?.stagedLabel).toBeNull()
    expect(container.querySelector('[data-testid="staged-chip"]')).toBeNull()
    expect(fetchLog.filter((f) => f.method !== 'GET')).toHaveLength(0)
  })

  it('an interrupted drag (pointercancel) commits nothing and leaves no phantom drag behind', async () => {
    ;(Element.prototype as unknown as { setPointerCapture: () => void }).setPointerCapture = () => {}
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()
    await openGround('i1')
    await clickRoute()

    const waypoint = () => innermostGroupWith('Confirm the print run')
    const pointer = (type: string, clientX: number) =>
      new MouseEvent(type, { bubbles: true, clientX })

    // Press, move well past the drag threshold, then the browser
    // takes the pointer (pointercancel): no PATCH, nothing staged.
    fetchLog.length = 0
    const g1 = waypoint()!
    await act(async () => { g1.dispatchEvent(pointer('pointerdown', 100)) })
    await act(async () => { g1.dispatchEvent(pointer('pointermove', 320)) })
    await act(async () => { g1.dispatchEvent(pointer('pointercancel', 320)) })
    await flush()
    expect(fetchLog.filter((f) => f.method === 'PATCH')).toHaveLength(0)
    expect(chatProps.current?.stagedLabel).toBeNull()

    // No phantom drag: a plain tap afterwards still stages the
    // waypoint exactly as a tap should.
    const g2 = waypoint()!
    await act(async () => { g2.dispatchEvent(pointer('pointerdown', 100)) })
    await act(async () => { g2.dispatchEvent(pointer('pointerup', 100)) })
    await flush()
    expect(chatProps.current?.context).toMatchObject({ entity_type: 'task', entity_id: 't1' })
    expect(fetchLog.filter((f) => f.method !== 'GET')).toHaveLength(0)
  })

  it('board sources carry no session-local declaration state, no popup forms, no project-date write', () => {
    // (jsdom env: import.meta.url is not a file URL here, so the
    // sources are read relative to the frontend root vitest runs in.)
    const view = readFileSync('src/campaign-board/CampaignBoardView.tsx', 'utf8')
    const logic = readFileSync('src/campaign-board/boardLogic.ts', 'utf8')
    const api = readFileSync('src/campaign-board/boardApi.ts', 'utf8')
    for (const banned of [
      'FocusPopup',
      'createRiverFromSignal',
      'createRiverWindow',
      'createHold',
      'setRiverWindow',
      'withdrawRiver',
      'moveHold',
      'removeHold',
      'useState<RiverDeclaration',
      'useState<HoldDeclaration',
      'patchProjectDates',
      'session-local',
    ]) {
      expect(view + logic + api, banned).not.toContain(banned)
    }
  })

  it('renders ONE shared map with projects nested under their initiatives, undated projects unspanned', async () => {
    // Shaped like the founder's real board: several initiatives with
    // nested projects, one unanchored project, most projects undated,
    // one dated.
    const base = {
      brief: '', owner_id: null, supporting_owner_ids: [], priority: '',
      start_date: null, end_date: null, estimated_weekly_hours: null,
      next_step_ai: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
    }
    const tbase = {
      parent_task_id: null, description: '', assignee_id: null, priority: '',
      estimated_hours: null, due_date: null, dependency_ids: [],
      completion_criteria: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
    }
    const projects = [
      { ...base, id: 'pb', initiative_id: 'i1', title: 'Meet the Bear', status: 'Ready' },
      { ...base, id: 'pc', initiative_id: 'i1', title: 'Meet the Crane', status: 'Ready' },
      { ...base, id: 'pd', initiative_id: 'i2', title: 'Ship the thing', status: 'Active', start_date: isoDaysFromNow(-5), end_date: isoDaysFromNow(7) },
      { ...base, id: 'pu', initiative_id: null, title: 'Fix the gate latch', status: 'Draft' },
    ]
    const tasks = [
      { ...tbase, id: 'b1', project_id: 'pb', title: 'Bear step one', status: 'Blocked' },
      { ...tbase, id: 'b2', project_id: 'pb', title: 'Bear step two', status: 'Blocked' },
      { ...tbase, id: 'b3', project_id: 'pb', title: 'Bear step three', status: 'Todo' },
      { ...tbase, id: 'b4', project_id: 'pb', title: 'Bear step done', status: 'Done' },
      { ...tbase, id: 'c1', project_id: 'pc', title: 'Crane step', status: 'Todo' },
      { ...tbase, id: 'd1', project_id: 'pd', title: 'Ship step', status: 'Todo', due_date: isoDaysFromNow(3) },
    ]
    vi.stubGlobal(
      'fetch',
      stubFetch({
        '/vision-execution/initiatives': [
          { id: 'i1', title: 'Council fellowship' },
          { id: 'i2', title: 'Zenaf core' },
        ],
        '/vision-execution/projects': projects,
        '/vision-execution/tasks': tasks,
      }),
    )
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()

    // ONE map surface — not a stack of per-project rows. (The
    // crown overlay is HTML since 2026-11-30 and carries no
    // map: exactly one svg holds the painting, and every
    // lane stands in it.)
    const mapSvgs = [...container.querySelectorAll('svg')].filter((s) =>
      s.querySelector('[data-testid="overview-art-base"]'),
    )
    expect(mapSvgs).toHaveLength(1)
    let text = container.textContent ?? ''

    // Parents + loose only by default: both initiatives lettered
    // on their grounds with their counts; the loose project's camp
    // stands; NO initiative-owned project is on the map yet.
    const idx0 = (s: string) => text.indexOf(s)
    expect(idx0('ZENAF CORE')).toBeGreaterThanOrEqual(0)
    expect(idx0('COUNCIL FELLOWSHIP')).toBeGreaterThanOrEqual(0)
    expect(idx0('ZENAF CORE')).toBeLessThan(idx0('COUNCIL FELLOWSHIP'))
    expect(idx0('COUNCIL FELLOWSHIP')).toBeLessThan(idx0('Fix the gate latch'))
    expect(text).toContain('1 project')
    expect(text).toContain('2 projects')
    expect(text).not.toContain('Ship the thing')
    expect(text).not.toContain('Meet the Bear')
    expect(text).not.toContain('Meet the Crane')
    // No routes are drawn while the grounds are closed.
    expect(container.querySelectorAll('[data-testid="route-line"]')).toHaveLength(0)
    // Initiative timelines (founder, 2026-11-28): only the
    // core has dated work, so only its header carries a
    // sentence — the 12-day envelope spelled •..... under its
    // name. The fellowship's projects carry no dates, so its
    // header has none.
    const initLines = [...container.querySelectorAll('[data-testid="initiative-line"]')]
    expect(initLines).toHaveLength(1)
    expect([...initLines[0].querySelectorAll('text')].map((t) => t.textContent)).toEqual([
      '•', '.', '.', '.', '.', '.',
    ])
    // Nothing stands above the castle: the first ground begins
    // below the painting's crown.
    const firstGround = container.querySelector('[data-initiative-ground="i2"]')!
    expect(Number(firstGround.getAttribute('y'))).toBeGreaterThanOrEqual(186)

    // Open the Zenaf core ground: its dated project stands as
    // a route whose span is spelled as a tally (founder,
    // 2026-11-27): 12 days is one week and five days —
    // •..... — on a road 12 day-widths long at the board's
    // scale (the day pitch 8.1; the fit cap does not bind).
    await openGround('i2')
    text = container.textContent ?? ''
    const idx = (s: string) => text.indexOf(s)
    expect(idx('ZENAF CORE')).toBeLessThan(idx('Ship the thing'))
    expect(idx('Ship the thing')).toBeLessThan(idx('COUNCIL FELLOWSHIP'))
    expect(text).not.toContain('Meet the Bear')
    const routeLines = [...container.querySelectorAll('[data-testid="route-line"]')]
    expect(routeLines).toHaveLength(1)
    const routeLen = () =>
      Number(routeLines[0].getAttribute('x2')) - Number(routeLines[0].getAttribute('x1'))
    expect(routeLen()).toBeCloseTo(12 * 8.1, 5)
    const glyphs = [...container.querySelectorAll('[data-testid="route-glyph"]')].map((g) => g.textContent)
    expect(glyphs).toEqual(['•', '.', '.', '.', '.', '.'])

    // Open the fellowship's ground instead (one ground open at a
    // time): the Ready pair stands at their camps, undated and
    // unspanned — no route line at all — and the core's project
    // is hidden again.
    await openGround('i1')
    text = container.textContent ?? ''
    expect(idx('COUNCIL FELLOWSHIP')).toBeLessThan(idx('Meet the Bear'))
    expect(idx('Meet the Bear')).toBeLessThan(idx('Meet the Crane'))
    expect(idx('Meet the Crane')).toBeLessThan(idx('Fix the gate latch'))
    expect(text).not.toContain('Ship the thing')
    expect(container.querySelectorAll('[data-testid="route-line"]')).toHaveLength(0)

    // The undated fact is never printed on the surface.
    expect(text).not.toContain('No dates recorded')
    expect(text).not.toContain('no dates recorded')

    // Obstacle ticks still counted on the map; scale key present.
    expect(text).toContain('◆ ×2')
    expect(text).toContain('= 1 day')

    // The camp popup carries the undated fact. Camps are the r=15
    // invisible circles, in lane order: Bear, Crane, latch.
    const camps = [...container.querySelectorAll('circle')].filter(
      (c) => c.getAttribute('fill-opacity') === '0' && c.getAttribute('r') === '15',
    )
    expect(camps).toHaveLength(3)
    await act(async () => {
      camps[0].dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    expect(container.textContent).toContain('No dates recorded')
    expect(container.textContent).toContain('Ready · 3 open · 1 done')

    // The popup's Focus row opens the focus board.
    const focusRow = [...container.querySelectorAll('g')].find((g) => g.textContent === 'Focus →')
    expect(focusRow).toBeTruthy()
    await act(async () => {
      focusRow!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    expect(container.textContent).toContain('← All projects')
    expect(container.textContent).toContain('Meet the Bear')
  })

  it('an undated project wears a red !; tapping it stages Valen’s provisional-timeframe ask in the chat', async () => {
    const base = {
      brief: '', owner_id: null, supporting_owner_ids: [], priority: '',
      start_date: null, end_date: null, estimated_weekly_hours: null,
      next_step_ai: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
    }
    const projects = [
      { ...base, id: 'pb', initiative_id: 'i1', title: 'Meet the Bear', status: 'Ready' },
      { ...base, id: 'pc', initiative_id: 'i1', title: 'Meet the Crane', status: 'Ready' },
      { ...base, id: 'pd', initiative_id: 'i2', title: 'Ship the thing', status: 'Active', start_date: isoDaysFromNow(-5), end_date: isoDaysFromNow(7) },
      { ...base, id: 'pu', initiative_id: null, title: 'Fix the gate latch', status: 'Draft' },
    ]
    vi.stubGlobal(
      'fetch',
      stubFetch({
        '/vision-execution/initiatives': [
          { id: 'i1', title: 'Council fellowship' },
          { id: 'i2', title: 'Zenaf core' },
        ],
        '/vision-execution/projects': projects,
        '/vision-execution/tasks': [],
      }),
    )
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()

    const bangs = () => [...container.querySelectorAll('[data-testid="no-timeframe-bang"]')]
    // Only the loose undated project's lane stands while the
    // grounds are closed: one bang.
    expect(bangs()).toHaveLength(1)

    // Open the fellowship ground: both undated projects join —
    // three bangs. The dated project (ground still closed)
    // wears none.
    const ground = container.querySelector('[data-initiative-ground="i1"]')!
    await act(async () => {
      ground.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    expect(bangs()).toHaveLength(3)
    const bangText = bangs()[0].querySelector('text')!
    expect(bangText.textContent).toBe('!')
    expect(bangText.getAttribute('fill')).toBe('#b3261e')

    // Tap the Bear's bang: the board stays on the overview, and
    // the project stages in the chat — its name on the chip,
    // the conversation grounded on the project under the
    // provisional-timeframe intent.
    await act(async () => {
      bangs()[0].dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    expect(container.textContent).not.toContain('← All projects')
    expect(chatProps.current?.stagedLabel).toBe('Meet the Bear — no timeframe yet')
    expect(chatProps.current?.context).toMatchObject({
      sheet_type: 'campaign_board',
      entity_type: 'project',
      entity_id: 'pb',
      intent: 'provisional_timeframe',
    })
  })

  it('a project lane is a painted scene: stronghold and camp at its start, its terrain and obstacles along the route, the banner at its finish', async () => {
    const base = {
      brief: '', owner_id: null, supporting_owner_ids: [], priority: '',
      start_date: null, end_date: null, estimated_weekly_hours: null,
      next_step_ai: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
    }
    const tbase = {
      parent_task_id: null, description: '', assignee_id: null, priority: '',
      estimated_hours: null, due_date: null, dependency_ids: [],
      completion_criteria: '', notes: '', created_at: '2026-05-01T00:00:00', updated_at: '2026-05-01T00:00:00',
    }
    const projects = [
      { ...base, id: 'px', initiative_id: 'i1', title: 'Storm the pass', status: 'Active', start_date: isoDaysFromNow(-5), end_date: isoDaysFromNow(7) },
      { ...base, id: 'py', initiative_id: 'i1', title: 'Untimed errand', status: 'Ready' },
    ]
    const tasks = [
      // 24 recorded hours = 3 workdays in one step: The Mountain.
      { ...tbase, id: 'x1', project_id: 'px', title: 'The big push', status: 'Todo', estimated_hours: 24 },
      // A parent with three children: The Grove.
      { ...tbase, id: 'x2', project_id: 'px', title: 'Branch work', status: 'Todo' },
      { ...tbase, id: 'x3', project_id: 'px', title: 'Branch one', status: 'Todo', parent_task_id: 'x2', due_date: isoDaysFromNow(1) },
      { ...tbase, id: 'x4', project_id: 'px', title: 'Branch two', status: 'Todo', parent_task_id: 'x2', due_date: isoDaysFromNow(3) },
      { ...tbase, id: 'x5', project_id: 'px', title: 'Branch three', status: 'Todo', parent_task_id: 'x2', due_date: isoDaysFromNow(6) },
      // A blocked step: an obstacle on the route.
      { ...tbase, id: 'x6', project_id: 'px', title: 'Stuck step', status: 'Blocked' },
    ]
    vi.stubGlobal(
      'fetch',
      stubFetch({
        '/vision-execution/initiatives': [{ id: 'i1', title: 'Council fellowship' }],
        '/vision-execution/projects': projects,
        '/vision-execution/tasks': tasks,
      }),
    )
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()

    const ground = container.querySelector('[data-initiative-ground="i1"]')!
    await act(async () => {
      ground.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()

    // Un-nest the dated lane (founder, 2026-11-29): folded, it
    // carries its sentence — stronghold, camp, route, banner;
    // the full painted scene (crags, terrain, layers) stands
    // only once the lane is expanded by its first tap.
    await act(async () => {
      routeHit().dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()

    const sprites = [...container.querySelectorAll('[data-testid="lane-sprite"]')].map((s) =>
      s.getAttribute('data-sprite'),
    )
    // Both projects stand as strongholds with their camps; only
    // the dated one's route is painted — its obstacle crag and
    // the finish banners (the initiative envelope's, the
    // route's, and its grove layer's).
    expect(sprites.filter((s) => s === 'stronghold')).toHaveLength(2)
    expect(sprites.filter((s) => s === 'camp')).toHaveLength(2)
    expect(sprites.filter((s) => s === 'finish-banner')).toHaveLength(3)
    expect(sprites).toContain('obstacle-crag')
    expect(container.querySelectorAll('[data-testid="route-line"]')).toHaveLength(1)
    // The mountain and the grove read in the sentence itself
    // (founder, 2026-11-27): glyphs in line on the road, not
    // sprites above it.
    const glyphs = [...container.querySelectorAll('[data-testid="terrain-glyph"]')].map((g) =>
      g.getAttribute('data-glyph'),
    )
    expect(glyphs).toContain('mountain')
    expect(glyphs).toContain('grove')
    // The grove grows a layer under the route — the parent
    // step's children as their own sentence, carrying the
    // parent's real name.
    const layers = [...container.querySelectorAll('[data-testid="route-layer"]')]
    expect(layers).toHaveLength(1)
    expect(layers[0].getAttribute('data-layer-kind')).toBe('grove')
    expect(layers[0].textContent).toContain('Branch work')
  })

  it('standing spans read at a glance (S2): bracketed envelope, dashed forecast, dotted hypothesis, dotted envelope tail', async () => {
    const base = {
      brief: '', owner_id: null, supporting_owner_ids: [], priority: '',
      start_date: null, end_date: null, estimated_weekly_hours: null,
      next_step_ai: '', notes: '', created_at: '2026-10-01T00:00:00', updated_at: '2026-10-01T00:00:00',
    }
    const projects = [
      { ...base, id: 'pe', initiative_id: 'i1', title: 'Recovered work', status: 'Active' },
      { ...base, id: 'pf', initiative_id: 'i1', title: 'Forecast work', status: 'Active' },
      { ...base, id: 'ph', initiative_id: 'i1', title: 'Hypothesis work', status: 'Active' },
      { ...base, id: 'pu', initiative_id: null, title: 'Undated work', status: 'Draft' },
    ]
    // Standing arrives as the SERVER fold's payload (Remediation S2):
    // span records in folded shape, grouped by project — the board no
    // longer folds decision rows itself.
    const spanRecord = (
      id: string,
      projectId: string,
      over: Record<string, unknown>,
    ) => ({
      id,
      project_id: projectId,
      start: null,
      end: null,
      origin: 'proposed',
      standing: 'provisional',
      role: 'window',
      conditionality: { kind: 'unconditional' },
      effort: { kind: 'unknown' },
      confidence_label: 'unknown',
      basis: [],
      method: '',
      supersedes: null,
      note: '',
      recorded_at: '2026-11-28T00:00:00',
      ...over,
    })
    const envelope = spanRecord('span-pe', 'pe', {
      start: '2026-10-20', end: '2026-12-01',
      origin: 'evidence-recovered', standing: 'evidence-recovered envelope',
      basis: ['recorded task due dates'], method: 'evidence recovery',
    })
    const forecast = spanRecord('span-pf', 'pf', {
      start: '2026-11-05', end: '2026-12-10',
      origin: 'derived', standing: 'derived forecast',
      effort: { kind: 'exact', hours: 25 },
      confidence_label: 'exact',
      conditionality: {
        kind: 'conditional',
        // sha256 of the sorted assumption ids, as the server fold stamps it.
        assumption_set_id: '90d3cc90b763617cd86a6478bf5ffc91bae045571d213cecd27ec11f8cb88e5b',
        assumptions: [
          { id: 'pf-allocation-holds', type: 'allocation', statement: 'the recorded allocation holds' },
        ],
      },
      basis: ['recorded estimated hours'], method: 'sizing',
    })
    const hypothesis = spanRecord('span-ph', 'ph', {
      start: '2026-12-10', end: '2027-02-07',
      basis: ['nominal sizing'], method: 'derivation',
    })
    const standingPayload = {
      fold_seq: 3,
      allocation_series_version: 3,
      projects: {
        pe: { spans: [envelope], spans_by_role: { window: [envelope] } },
        pf: { spans: [forecast], spans_by_role: { window: [forecast] } },
        ph: { spans: [hypothesis], spans_by_role: { window: [hypothesis] } },
      },
      allocations: {},
      persons: {},
    }
    vi.stubGlobal(
      'fetch',
      stubFetch({
        '/vision-execution/initiatives': [{ id: 'i1', title: 'Standing grounds' }],
        '/vision-execution/projects': projects,
        '/vision-execution/tasks': [],
        '/vision-execution/temporal/standing': standingPayload,
      }),
    )
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await flush()
    await flush()

    // The initiative envelope (Oct 20 – Feb 7) rests on recorded and
    // derived spans until Dec 10, then on the hypothesis alone:
    // a solid segment, then a dotted tail.
    const initLine = container.querySelector('[data-testid="initiative-line"]')!
    expect(initLine).toBeTruthy()
    expect(initLine.querySelector('[data-testid="initiative-line-firm"]')).toBeTruthy()
    expect(initLine.querySelector('[data-testid="initiative-line-provisional"]')).toBeTruthy()

    await openGround('i1')
    const routeLines = [...container.querySelectorAll('[data-testid="route-line"]')]
    expect(routeLines).toHaveLength(3)
    const dashOf = (el: Element) => el.getAttribute('stroke-dasharray')
    // The envelope: solid, bracketed as a measured extent.
    const envelopeLine = routeLines.find((l) => dashOf(l) == null)!
    expect(envelopeLine).toBeTruthy()
    // The forecast: dashed. The hypothesis: dotted and faded, drawn
    // at its recorded 59-day window — never a solid line, never
    // shrunk to the nominal flag.
    const forecastLine = routeLines.find((l) => dashOf(l) === '7 4')!
    expect(forecastLine).toBeTruthy()
    const hypothesisLine = routeLines.find((l) => dashOf(l) === '0.5 5')!
    expect(hypothesisLine).toBeTruthy()
    expect(hypothesisLine.getAttribute('opacity')).toBe('0.55')
    const hypLen =
      Number(hypothesisLine.getAttribute('x2')) - Number(hypothesisLine.getAttribute('x1'))
    expect(hypLen).toBeGreaterThan(100)
    // Exactly one bracket pair — the envelope lane's.
    expect(container.querySelectorAll('[data-testid="span-bracket"]')).toHaveLength(1)
    // The captions name the standings.
    const text = container.textContent ?? ''
    expect(text).toContain('evidence-recovered envelope')
    expect(text).toContain('derived forecast · conditional')
    expect(text).toContain('provisional hypothesis — recorded, not established')
    // The hypothesis project wears NO red ! — a timeframe IS
    // recorded for it. The one bang belongs to the truly undated
    // loose project.
    expect(container.querySelectorAll('[data-testid="no-timeframe-bang"]')).toHaveLength(1)

    // Into the envelope project's focus board: the timeline strip
    // carries the same grammar — bracketed, and lettered with the
    // standing's name. (Lanes sort by title on the board, so the
    // lane is found by its name, not by position. The lane is
    // spanned, so it takes both taps — un-nest, then map.)
    const lane = [...container.querySelectorAll('g')].find(
      (g) => g.querySelector('text')?.textContent === 'Recovered work',
    )!
    const laneHit = lane.querySelector('rect[fill-opacity="0"]')!
    await act(async () => {
      laneHit.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    await act(async () => {
      laneHit.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    expect(container.textContent).toContain('← All projects')
    expect(container.textContent).toContain('Recovered work')
    const stripLabel = container.querySelector('[data-testid="span-standing-label"]')
    expect(stripLabel?.textContent).toBe('evidence-recovered envelope')
    expect(container.querySelector('[data-testid="span-bracket"]')).toBeTruthy()
  })

  it('subject carriage: a followed subject opens its ground with the task staged', async () => {
    let consumed = 0
    await act(async () => {
      root.render(
        React.createElement(CampaignBoardView, {
          arriveSubject: { entityType: 'task', entityId: 't1' },
          onArriveSubjectConsumed: () => {
            consumed += 1
          },
        }),
      )
    })
    await flush()
    await flush()
    // The ground (t1's project) stands open and the task itself is
    // staged in Valen's conversation — the arrival did what opening
    // the ground and tapping the waypoint does.
    expect(container.textContent).toContain('← All projects')
    expect(chatProps.current?.context).toMatchObject({ entity_type: 'task', entity_id: 't1' })
    expect(chatProps.current?.stagedLabel).toBe('Confirm the print run')
    expect(consumed).toBe(1)
  })
})

describe('CampaignBoardView — the door', () => {
  let container: HTMLDivElement
  let root: Root

  beforeEach(() => {
    boardPreloadControl.ready = true
    boardPreloadControl.promise = Promise.resolve()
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

  it('Valen’s logo pulses at the door until the board’s imagery is warm; then the map paints', async () => {
    let release!: () => void
    boardPreloadControl.ready = false
    boardPreloadControl.promise = new Promise<void>((r) => {
      release = r
    })
    await act(async () => {
      root.render(React.createElement(CampaignBoardView))
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0))
    })
    expect(container.querySelector('[data-testid="board-preload-gate"]')).not.toBeNull()
    expect(container.textContent).not.toContain('SPRING LINE')
    await act(async () => {
      release()
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0))
    })
    expect(container.querySelector('[data-testid="board-preload-gate"]')).toBeNull()
    expect(container.textContent).toContain('SPRING LINE')
  })
})
