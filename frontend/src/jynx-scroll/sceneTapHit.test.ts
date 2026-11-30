// @vitest-environment jsdom
/**
 * Scene tap hit-resolution — the browser's-eye view of the room.
 *
 * The view suite (JynxScrollView.test.ts) dispatches clicks
 * directly onto hit elements, which proves the handlers work but
 * says nothing about whether a real tap LANDS on them: a browser
 * delivers a tap to the topmost hit-testable element at the
 * point, in paint order, clipped by the wall's clip. This suite
 * resolves taps the way the browser does — shape containment in
 * frame coordinates over the rendered DOM, last painter wins,
 * the fabric clip applied — and then dispatches the press to the
 * element the browser would have chosen.
 *
 * The shelf is the founder's own shape (2026-11-30): one
 * initiative holding 12 projects and 30 tasks — its sheet load
 * reads "…and 39 more within". The pinned invariant: every
 * scroll standing in the room or on the desk can be tapped where
 * it is actually visible, and the tap opens THAT scroll.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { EXCLUSION, SCROLL_CONTOUR, WALL } from './sceneLogic'

vi.mock('../chat/CouncilChat', async () => {
  const ReactMod = await import('react')
  return {
    default: (props: { stagedLabel?: string | null; onStagedClear?: () => void }) =>
      ReactMod.createElement(
        'div',
        { 'data-testid': 'jynx-chat' },
        props.stagedLabel
          ? ReactMod.createElement('span', { 'data-testid': 'staged-chip' }, props.stagedLabel)
          : null,
      ),
  }
})
vi.mock('./scrollApi', async (importOriginal) => {
  const orig = await importOriginal<typeof import('./scrollApi')>()
  return { ...orig, fetchScrollDrawings: async () => [] }
})
vi.mock('./scrollPreload', () => ({
  SCROLL_ASSET_URLS: [] as string[],
  scrollPreloader: {
    urls: [] as string[],
    preload: () => Promise.resolve(),
    ready: () => true,
  },
}))

import JynxScrollView from './JynxScrollView'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const base = {
  brief: '', owner_id: null, supporting_owner_ids: [], priority: '',
  start_date: null, end_date: null, estimated_weekly_hours: null,
  next_step_ai: '', notes: '', created_at: '2026-02-01T00:00:00', updated_at: '2026-02-01T00:00:00',
}
const tbase = {
  parent_task_id: null, description: '', assignee_id: null, priority: '',
  estimated_hours: null, due_date: null, dependency_ids: [],
  completion_criteria: '', notes: '', created_at: '2026-03-01T00:00:00', updated_at: '2026-03-01T00:00:00',
}

/** The founder's record: the Zenaf initiative, 12 projects,
 *  30 tasks within (some nested as subtasks). */
function stubFetch() {
  const projects = Array.from({ length: 12 }, (_, i) => ({
    ...base,
    id: `p${i}`,
    initiative_id: 'zenaf',
    title: `Project ${i}`,
    status: 'Active',
    created_at: `2026-02-${String(i + 1).padStart(2, '0')}T00:00:00`,
  }))
  const perProject = [4, 4, 3, 3, 3, 3, 2, 2, 2, 2, 1, 1]
  const tasks: Record<string, unknown>[] = []
  perProject.forEach((n, pi) => {
    for (let k = 0; k < n; k++) {
      tasks.push({
        ...tbase,
        id: `t${pi}-${k}`,
        project_id: `p${pi}`,
        title: `Task ${pi}.${k}`,
        status: 'Todo',
        // one subtask, nested inside its project's first task
        parent_task_id: k === 1 && pi === 0 ? 't0-0' : null,
        created_at: `2026-03-${String(tasks.length + 1).padStart(2, '0')}T00:00:00`,
      })
    }
  })
  const data: Record<string, unknown> = {
    '/vision-execution/ideas': [],
    '/vision-execution/initiatives': [
      { id: 'zenaf', title: 'Zenaf — outsourced executive function', status: 'Active', source_idea_id: null, created_at: '2026-01-01T00:00:00', updated_at: '2026-01-01T00:00:00' },
    ],
    '/vision-execution/projects': projects,
    '/vision-execution/tasks': tasks,
    '/vision-execution/persons': [],
    '/vision-execution/assets': [],
  }
  return vi.fn(async (url: string) => ({
    ok: true,
    status: 200,
    json: async () => data[url] ?? [],
    text: async () => '',
  }))
}

/* ------------------------------------------------------------------ */
/* Browser hit resolution over the rendered SVG                        */
/* ------------------------------------------------------------------ */

type Mat = [number, number, number, number, number, number] // a b c d e f
const IDENT: Mat = [1, 0, 0, 1, 0, 0]
function mul(m: Mat, n: Mat): Mat {
  return [
    m[0] * n[0] + m[2] * n[1],
    m[1] * n[0] + m[3] * n[1],
    m[0] * n[2] + m[2] * n[3],
    m[1] * n[2] + m[3] * n[3],
    m[0] * n[4] + m[2] * n[5] + m[4],
    m[1] * n[4] + m[3] * n[5] + m[5],
  ]
}
function parseTransform(t: string | null): Mat {
  let m = IDENT
  if (!t) return m
  const re = /(translate|scale)\(([^)]*)\)/g
  let g: RegExpExecArray | null
  while ((g = re.exec(t))) {
    const nums = g[2].split(/[\s,]+/).filter(Boolean).map(Number)
    const step: Mat =
      g[1] === 'translate'
        ? [1, 0, 0, 1, nums[0] ?? 0, nums[1] ?? 0]
        : [nums[0] ?? 1, 0, 0, nums[1] ?? nums[0] ?? 1, 0, 0]
    m = mul(m, step)
  }
  return m
}
function apply(m: Mat, x: number, y: number): [number, number] {
  return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]]
}
/** The element's local→frame matrix: its own transform composed
 *  with every ancestor's, up to (and excluding) the svg root. */
function frameMatrix(el: Element): Mat {
  const chain: Mat[] = []
  let cur: Element | null = el
  while (cur && cur.tagName.toLowerCase() !== 'svg') {
    chain.push(parseTransform(cur.getAttribute('transform')))
    cur = cur.parentElement
  }
  return chain.reduce((acc, m) => mul(m, acc), IDENT)
}
function inPoly(x: number, y: number, poly: [number, number][]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i]
    const [xj, yj] = poly[j]
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}
function shapeOf(el: Element): [number, number][] | null {
  const m = frameMatrix(el)
  const tag = el.tagName.toLowerCase()
  if (tag === 'rect') {
    const x = Number(el.getAttribute('x') ?? 0)
    const y = Number(el.getAttribute('y') ?? 0)
    const w = Number(el.getAttribute('width') ?? 0)
    const h = Number(el.getAttribute('height') ?? 0)
    return [
      apply(m, x, y),
      apply(m, x + w, y),
      apply(m, x + w, y + h),
      apply(m, x, y + h),
    ]
  }
  if (tag === 'polygon') {
    const pts = (el.getAttribute('points') ?? '')
      .trim()
      .split(/[\s,]+/)
      .filter(Boolean)
      .map(Number)
    const out: [number, number][] = []
    for (let i = 0; i + 1 < pts.length; i += 2) out.push(apply(m, pts[i], pts[i + 1]))
    return out
  }
  return null
}
function inFabricClip(x: number, y: number): boolean {
  const inWall = x >= WALL.x0 && x <= WALL.x1 && y >= WALL.y0 && y <= WALL.y1
  const inExcl = x >= EXCLUSION.x0 && x <= EXCLUSION.x1 && y >= EXCLUSION.y0 && y <= EXCLUSION.y1
  return inWall && !inExcl
}
function isClipped(el: Element): boolean {
  let cur: Element | null = el
  while (cur) {
    if ((cur.getAttribute('clip-path') ?? '').includes('jynx-fabric-clip')) return true
    cur = cur.parentElement
  }
  return false
}

interface Hit {
  el: Element
  key: string
  shape: [number, number][]
  clipped: boolean
}
/** Every scroll hit target in the scene, in paint order. */
function collectHits(root: ParentNode): Hit[] {
  const out: Hit[] = []
  root.querySelectorAll('[data-scroll]').forEach((g) => {
    const key = g.getAttribute('data-scroll')!
    g.querySelectorAll('rect, polygon').forEach((el) => {
      if (el.getAttribute('fill-opacity') !== '0') return
      const shape = shapeOf(el)
      if (shape) out.push({ el, key, shape, clipped: isClipped(el) })
    })
  })
  return out
}
/** What a browser tap at (x, y) would hit: the last-painted hit
 *  target whose shape holds the point (clip applied). */
function browserHit(root: ParentNode, x: number, y: number): Hit | null {
  let found: Hit | null = null
  for (const h of collectHits(root)) {
    if (h.clipped && !inFabricClip(x, y)) continue
    if (inPoly(x, y, h.shape)) found = h
  }
  return found
}

/** A scroll group's placement, read off the rendered DOM. */
function placementOf(g: Element): { cx: number; cy: number; w: number; side: 'left' | 'right' } {
  const m = parseTransform(g.getAttribute('transform'))
  const img = g.querySelector('image')!
  const w = Number(img.getAttribute('width'))
  const href = img.getAttribute('href') ?? ''
  return { cx: m[4], cy: m[5], w, side: href.includes('right') ? 'right' : 'left' }
}
/** The painted silhouette of an end-on scroll, in frame coords. */
function silhouette(g: Element): [number, number][] {
  const { cx, cy, w, side } = placementOf(g)
  const flip = side === 'right' ? -1 : 1
  return SCROLL_CONTOUR.map(([dx, dy]) => [cx + flip * dx * w, cy + dy * w] as [number, number])
}
/** Points where this scroll is what the visitor SEES: inside its
 *  own silhouette, inside the wall clip, and not covered by the
 *  silhouette of any scroll painted after it. */
function visiblePoints(root: ParentNode, g: Element, step = 6): [number, number][] {
  const groups = [...root.querySelectorAll('[data-scroll]')]
  const idx = groups.indexOf(g)
  const later = groups.slice(idx + 1).map(silhouette)
  const poly = silhouette(g)
  const xs = poly.map((p) => p[0])
  const ys = poly.map((p) => p[1])
  const pts: [number, number][] = []
  for (let x = Math.min(...xs); x <= Math.max(...xs); x += step) {
    for (let y = Math.min(...ys); y <= Math.max(...ys); y += step) {
      if (!inPoly(x, y, poly)) continue
      if (!inFabricClip(x, y)) continue
      if (later.some((s) => inPoly(x, y, s))) continue
      pts.push([x, y])
    }
  }
  return pts
}

/* ------------------------------------------------------------------ */

describe('Scene tap hit-resolution (browser semantics)', () => {
  let container: HTMLDivElement
  let root: Root

  beforeEach(() => {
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
  async function render() {
    await act(async () => {
      root.render(React.createElement(JynxScrollView))
    })
    await flush()
    await flush()
  }
  async function tapAt(x: number, y: number): Promise<Hit | null> {
    const hit = browserHit(container, x, y)
    if (!hit) return null
    await act(async () => {
      hit.el.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }))
      hit.el.dispatchEvent(new MouseEvent('pointerup', { bubbles: true }))
      hit.el.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    return hit
  }
  async function longPressAt(x: number, y: number): Promise<Hit | null> {
    const hit = browserHit(container, x, y)
    if (!hit) return null
    await act(async () => {
      hit.el.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }))
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 600))
    })
    await act(async () => {
      hit.el.dispatchEvent(new MouseEvent('pointerup', { bubbles: true }))
      hit.el.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    return hit
  }
  function scrollGroup(key: string): Element {
    const g = container.querySelector(`[data-scroll="${key}"]`)
    expect(g, `${key} standing`).not.toBeNull()
    return g!
  }

  it('the founder’s shelf renders: the initiative’s cubby holds its cluster, “…and 39 more within”', async () => {
    await render()
    const cubby = container.querySelector('[data-cubby="initiative:zenaf"]')
    expect(cubby).not.toBeNull()
    expect(cubby!.querySelectorAll('[data-scroll]')).toHaveLength(4) // head + 3 shown
    await tapAt(...((): [number, number] => {
      const { cx, cy } = placementOf(scrollGroup('initiative:zenaf'))
      return [cx, cy]
    })())
    expect(container.querySelector('[data-testid="sheet-load"]')!.textContent).toContain(
      '…and 39 more within',
    )
  })

  it('CONTROL — a tap on the head scroll’s face loads it on the sheet', async () => {
    await render()
    const { cx, cy } = placementOf(scrollGroup('initiative:zenaf'))
    const hit = await tapAt(cx, cy)
    expect(hit?.key).toBe('initiative:zenaf')
    expect(container.querySelector('[data-open-scroll="initiative:zenaf"]')).not.toBeNull()
  })

  it('a tap where a cluster child is VISIBLE opens the child, not the head standing in front of it', async () => {
    await render()
    // The first tucked child stands wholly behind the head (the
    // commission's tuck); the second and third peek out at the
    // right and below — those visible parts are the tap surface
    // this test exercises (project:p1, the right-hand child).
    const child = scrollGroup('project:p1')
    const pts = visiblePoints(container, child)
    expect(pts.length, 'the child peeks out from behind the head somewhere').toBeGreaterThan(0)
    const [x, y] = pts[Math.floor(pts.length / 2)]
    const hit = await tapAt(x, y)
    expect(hit?.key, 'the browser delivers the tap to the child it landed on').toBe('project:p1')
    expect(container.querySelector('[data-open-scroll="project:p1"]')).not.toBeNull()
  })

  it('every scroll standing in the room that is visible anywhere has a visible point that resolves to itself', async () => {
    await render()
    const groups = [...container.querySelectorAll('[data-scroll]')]
    expect(groups.length).toBeGreaterThan(3)
    for (const g of groups) {
      const key = g.getAttribute('data-scroll')!
      const pts = visiblePoints(container, g)
      if (pts.length === 0) continue // wholly tucked behind its head — reached through the parent, by design
      const own = pts.filter(([x, y]) => browserHit(container, x, y)?.key === key)
      expect(
        own.length,
        `${key}: ${pts.length} visible points, ${own.length} resolve to itself`,
      ).toBeGreaterThan(0)
    }
  })

  it('a long-press on the initiative opens the worktable; the trailing click does not also load the sheet', async () => {
    await render()
    const { cx, cy } = placementOf(scrollGroup('initiative:zenaf'))
    await longPressAt(cx, cy)
    expect(container.querySelector('[data-testid="worktable"]')).not.toBeNull()
    expect(container.querySelector('[data-sheet]')).toBeNull()
  })

  it('on the worktable, a tap on a pile scroll where it is visible loads THAT scroll on the hanging sheet', async () => {
    await render()
    const { cx, cy } = placementOf(scrollGroup('initiative:zenaf'))
    await longPressAt(cx, cy)
    expect(container.querySelector('[data-testid="worktable"]')).not.toBeNull()
    // every pile scroll: some visible point must resolve to itself
    const piles = [...container.querySelectorAll('[data-scroll]')]
    expect(piles.length).toBe(12)
    for (const g of piles) {
      const key = g.getAttribute('data-scroll')!
      const m = parseTransform(g.getAttribute('transform'))
      const [gx, gy] = [m[4], m[5]]
      // the painted tube's core: its image rect inset from the
      // transparent corners (measured from the asset's alpha)
      let resolved = false
      for (let x = gx - 65; x <= gx + 65 && !resolved; x += 5) {
        for (let y = gy - 52; y <= gy - 4 && !resolved; y += 4) {
          if (browserHit(container, x, y)?.key === key) resolved = true
        }
      }
      expect(resolved, `${key} has a tappable visible point on the desk`).toBe(true)
    }
    // and a real tap on the top pile scroll loads it
    const top = piles.find((g) => g.getAttribute('data-scroll') === 'project:p5')!
    const m = parseTransform(top.getAttribute('transform'))
    const hit = await tapAt(m[4], m[5] - 45)
    expect(hit?.key).toBe('project:p5')
    await flush()
    expect(container.querySelector('[data-testid="sheet-load"]')!.textContent).toContain('Project 5')
  })
})
