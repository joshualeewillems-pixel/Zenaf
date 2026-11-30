// @vitest-environment jsdom
/**
 * The scene's press discipline — no selection from a press.
 *
 * The worktable is a long-press away, and on iOS a held finger
 * is also the text-selection gesture: unsuppressed, the press
 * dropped the system selection handles over the whole page and
 * the visitor selected the room instead of opening the table
 * (founder, on-device, 2026-11-30). These tests pin:
 *  (i)   the suppression contract in scrollScene.css — the
 *        scene class and its whole subtree carry user-select
 *        and touch-callout suppression (the cairn test's
 *        source-pinning pattern, vision-map),
 *  (ii)  the rendered scene — wall AND worktable — standing
 *        inside the suppressed container, press targets
 *        included,
 *  (iii) the conversation beside the scene standing OUTSIDE
 *        it: chat text keeps ordinary selection,
 *  (iv)  the long-press itself unchanged: a held press on the
 *        head scroll still opens the worktable (the #544
 *        gesture discipline, exercised end to end).
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

vi.mock('../chat/CouncilChat', async () => {
  const ReactMod = await import('react')
  return {
    default: () => ReactMod.createElement('div', { 'data-testid': 'jynx-chat' }),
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

/** The founder's shelf shape (as sceneTapHit): the Zenaf
 *  initiative, 12 projects, 30 tasks within. */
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

/* ---------- (i) the suppression contract ---------- */

describe('scrollScene.css suppression contract', () => {
  const css = readFileSync(
    join(dirname(fileURLToPath(import.meta.url)), 'scrollScene.css'),
    'utf8',
  )

  it('the scene class suppresses selection and the touch callout', () => {
    const start = css.indexOf('.jynx-scroll-scene')
    expect(start).toBeGreaterThanOrEqual(0)
    const block = css.slice(css.indexOf('{', start), css.indexOf('}', start))
    expect(block).toContain('-webkit-user-select: none')
    expect(block).toContain('user-select: none')
    expect(block).toContain('-webkit-touch-callout: none')
  })

  it('the suppression covers the whole scene subtree, press targets included', () => {
    expect(css).toContain('.jynx-scroll-scene *')
  })

  it('the suppression is scoped — no global or body-level ban rides along', () => {
    expect(css).not.toMatch(/(^|\n)\s*(body|html|\*)\s*[,{]/)
  })
})

/* ---------- (ii)–(iv) the rendered scene ---------- */

describe('the rendered scene stands inside the suppression', () => {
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

  it('the wall scene and its press targets are inside the suppressed container', async () => {
    await render()
    const scene = container.querySelector('.jynx-scroll-scene')
    expect(scene).not.toBeNull()
    expect(container.querySelectorAll('.jynx-scroll-scene')).toHaveLength(1)
    // the wall itself
    expect(scene!.querySelector('section[aria-label^="Jynx — the Scroll"]')).not.toBeNull()
    // a press target: the head scroll's silhouette polygon
    const target = scene!.querySelector(
      '[data-cubby="initiative:zenaf"] [data-scroll="initiative:zenaf"] polygon',
    )
    expect(target).not.toBeNull()
  })

  it('the conversation stands outside the suppression — its text stays selectable', async () => {
    await render()
    const chat = container.querySelector('[data-testid="jynx-chat"]')
    expect(chat).not.toBeNull()
    expect(chat!.closest('.jynx-scroll-scene')).toBeNull()
  })

  it('a long-press still opens the worktable — and the table is suppressed too', async () => {
    await render()
    const target = container.querySelector(
      '[data-cubby="initiative:zenaf"] [data-scroll="initiative:zenaf"] polygon',
    )
    expect(target).not.toBeNull()
    await act(async () => {
      target!.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }))
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 600))
    })
    await act(async () => {
      target!.dispatchEvent(new MouseEvent('pointerup', { bubbles: true }))
      target!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await flush()
    const table = container.querySelector('[data-testid="worktable"]')
    expect(table).not.toBeNull()
    expect(table!.closest('.jynx-scroll-scene')).not.toBeNull()
    // a desk pile's press target stands inside the suppression too
    expect(table!.querySelector('[data-scroll] polygon')).not.toBeNull()
    expect(
      table!.querySelector('[data-scroll] polygon')!.closest('.jynx-scroll-scene'),
    ).not.toBeNull()
  })
})
