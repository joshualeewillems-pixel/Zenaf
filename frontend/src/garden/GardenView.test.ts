// @vitest-environment jsdom
/**
 * Garden view — jsdom render verification.
 *
 * The suite asserts the surface's structure and its one
 * behaviour: the painting stands layered (sky, water canvas,
 * plate), the visitor's REAL record stands on it as tap
 * targets — a tree per initiative, a bush per project, a
 * bamboo stalk per task on the soil; single stones and stacked
 * cairns on the sand — Rumi's conversation sits beside it, and
 * a tap stages the tapped thing tentatively in that
 * conversation (the staging chip's real name + status, the
 * turn context's factual focus) while a second tap sets it
 * down. The data read (gardenApi) is stubbed with a known
 * hierarchy run through the real projection and layout;
 * CouncilChat is stubbed (the chat seam is covered by its own
 * suite) and the water engine is fail-soft under jsdom (no 2d
 * rasteriser), so the canvas stands empty here; the
 * containment law itself is in gardenStream's mask composite.
 * The old Scene 1 fixture names are asserted ABSENT.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'

const chatProps: Array<Record<string, unknown>> = []

vi.mock('../chat/CouncilChat', async () => {
  const ReactMod = await import('react')
  return {
    default: (props: Record<string, unknown>) => {
      chatProps.push(props)
      return ReactMod.createElement('div', {
        'data-testid': 'rumi-chat',
        'data-conversation-id': props.conversationId ?? '',
        'data-staged-label': props.stagedLabel ?? '',
      })
    },
  }
})

const hoisted = vi.hoisted(() => ({ data: null as unknown }))

vi.mock('./gardenApi', () => ({
  fetchGardenData: () => Promise.resolve(hoisted.data),
}))

import GardenView from './GardenView'
import skyPlateUrl from '../assets/living-sky/plate.webp'
import { APTOS_LAT, APTOS_LON, stateAt } from '../living-tree/astro'
import { SKY_PLATE_RECT } from '../living-tree/skyGeometry'
import { buildLiveVisionMapGraph } from '../vision-map/liveProjection'
import { CAIRN_NARROW_THRESHOLD } from '../vision-map/cairn'
import type { VisionMapEntityBundle } from '../vision-map/blockersFromVe'
import type { Idea, Initiative, Project, Task } from '../vision-execution/types'
import { buildGardenLayout } from './gardenLogic'

/** The garden door: warm by default in this suite. */
vi.mock('./gardenPreload', () => ({
  GARDEN_ASSET_URLS: [] as string[],
  gardenPreloader: {
    urls: [] as string[],
    preload: () => Promise.resolve(),
    ready: () => true,
  },
}))

const NOW = new Date().toISOString()

const idea = (id: string, title: string): Idea =>
  ({
    id, title, summary: '', description: '', status: 'Held', tags: [], created_by: 'test',
    created_at: NOW, updated_at: NOW,
  }) as Idea

const ini = (id: string, title: string, status = 'Active'): Initiative =>
  ({
    id, source_idea_id: null, title, brief: '', status, owner_id: null,
    evaluation_priority: null, estimated_cost_ai: '', estimated_timeframe_ai: '',
    philosophical_alignment_ai: '', next_step_ai: '', required_assets: [], dependencies: '',
    risks: '', recommendation: '', kill_criteria: '', notes: '', created_at: NOW, updated_at: NOW,
  }) as Initiative

const proj = (id: string, initiative_id: string | null, title: string, status = 'Active'): Project =>
  ({
    id, initiative_id, title, brief: '', status, owner_id: null, supporting_owner_ids: [],
    required_assets: [], priority: '2', start_date: null, end_date: null,
    estimated_weekly_hours: null, next_step_ai: '', notes: '', created_at: NOW, updated_at: NOW,
  }) as Project

const task = (id: string, project_id: string | null, title: string, status = 'Todo'): Task =>
  ({
    id, project_id, parent_task_id: null, title, description: '', assignee_id: null, status,
    priority: '2', estimated_hours: null, due_date: null, dependency_ids: [],
    completion_criteria: '', notes: '', created_at: NOW, updated_at: NOW,
  }) as Task

/** The known hierarchy: 2 initiatives, 3 projects, 6 tasks.
 *  p-big gathers 3 tasks (a cairn); p-lone stands alone. t-2
 *  carries held steward readings from two seats — its stalk
 *  must stand taller than untouched t-1's. */
function stubData(): unknown {
  const bundle: VisionMapEntityBundle = {
    ideas: [idea('idea-1', 'A held idea')],
    initiatives: [ini('ini-a', 'Alpha initiative'), ini('ini-b', 'Beta initiative', 'Paused')],
    projects: [
      proj('p-big', 'ini-a', 'Big project'),
      proj('p-lone', 'ini-a', 'Lone project'),
      proj('p-solo', 'ini-b', 'Solo project'),
    ],
    tasks: [
      task('t-1', 'p-big', 'First task'),
      task('t-2', 'p-big', 'Second task', 'In Progress'),
      task('t-3', 'p-big', 'Third task'),
      task('t-4', 'p-solo', 'Only task'),
      task('t-5', 'p-lone', 'Lone task'),
      task('t-6', 'p-lone', 'Other lone task'),
    ],
  }
  const graph = buildLiveVisionMapGraph(bundle, [], undefined, {
    cairnThreshold: CAIRN_NARROW_THRESHOLD,
  })
  const foliage = new Map<string, string[]>([['t-2', ['mentor', 'guardian']]])
  return { bundle, graph, foliage, layout: buildGardenLayout(bundle, graph, foliage) }
}

function emptyData(): unknown {
  const bundle: VisionMapEntityBundle = { ideas: [], initiatives: [], projects: [], tasks: [] }
  const graph = buildLiveVisionMapGraph(bundle, [], undefined, {
    cairnThreshold: CAIRN_NARROW_THRESHOLD,
  })
  const foliage = new Map<string, string[]>()
  return { bundle, graph, foliage, layout: buildGardenLayout(bundle, graph, foliage) }
}

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let container: HTMLDivElement
let root: Root

async function flush() {
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0))
  })
}

function lastChat(): Record<string, unknown> {
  return chatProps[chatProps.length - 1]
}

function tap(el: Element) {
  act(() => {
    // The stream's tap target is an SVG group, which carries no
    // click() in jsdom — dispatch the event it listens for.
    if (typeof (el as HTMLElement).click === 'function') (el as HTMLElement).click()
    else el.dispatchEvent(new window.MouseEvent('click', { bubbles: true }))
  })
}

async function render() {
  await act(async () => {
    root.render(React.createElement(GardenView))
  })
  await flush()
}

beforeEach(async () => {
  chatProps.length = 0
  hoisted.data = stubData()
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await render()
})

afterEach(async () => {
  await act(async () => {
    root.unmount()
  })
  container.remove()
})

describe("Rumi's Garden", () => {
  it('stands the painting layered: sky behind, water canvas, plate, the live record', () => {
    const scene = container.querySelector('[data-testid="garden-scene"]')
    expect(scene).not.toBeNull()
    expect(scene!.querySelector('[data-testid="garden-water"]')).not.toBeNull()
    expect(scene!.querySelector('[data-testid="garden-stream"]')).not.toBeNull()
    // A tree per initiative, a bush per project, a stalk per task.
    expect(scene!.querySelectorAll('[data-testid^="garden-planting-initiative-"]').length).toBe(2)
    expect(scene!.querySelectorAll('[data-testid^="garden-planting-project-"]').length).toBe(3)
    expect(scene!.querySelectorAll('[data-testid^="garden-planting-task-"]').length).toBe(6)
    // The court: two initiative stones, p-big's cairn, p-solo's
    // cairn (project + 1 task), p-lone's cairn (project + 2).
    expect(scene!.querySelectorAll('[data-testid^="garden-court-"]').length).toBe(5)
  })

  it('stands the Living Sky full-bleed as the backdrop — the real sky file', () => {
    const sky = container.querySelector('[data-testid="garden-sky"]')
    expect(sky).not.toBeNull()
    expect(sky!.getAttribute('src')).toBe(skyPlateUrl)
    const scene = container.querySelector('[data-testid="garden-scene"]')!
    expect(scene.firstElementChild).toBe(sky)
  })

  it('stands the sky’s sun and moon over the backdrop, from the Tree’s own astronomy', () => {
    const scene = container.querySelector('[data-testid="garden-scene"]')!
    const bodies = scene.querySelector('[data-testid="garden-sky-bodies"]')
    expect(bodies).not.toBeNull()
    expect(scene.children[1]).toBe(bodies)
    const svg = bodies!.querySelector('[data-testid="garden-sky-svg"]')!
    expect(svg.getAttribute('viewBox')).toBe(
      `${SKY_PLATE_RECT.x} ${SKY_PLATE_RECT.y} ${SKY_PLATE_RECT.w} ${SKY_PLATE_RECT.h}`,
    )
    const sun = bodies!.querySelector('[data-testid="garden-sky-sun"]')
    const moon = bodies!.querySelector('[data-testid="garden-sky-moon"]')
    expect(sun).not.toBeNull()
    expect(moon).not.toBeNull()
    const now = new Date()
    const minutes = now.getHours() * 60 + now.getMinutes() + now.getSeconds() / 60
    const st = stateAt(minutes, now, APTOS_LAT, APTOS_LON)
    const parseTranslate = (el: Element) => {
      const t = el.getAttribute('transform') ?? ''
      const m = /translate\((-?[\d.]+) (-?[\d.]+)\)/.exec(t)
      return m ? [parseFloat(m[1]), parseFloat(m[2])] : null
    }
    if (st.sun.up && st.sun.pos) {
      expect(sun!.getAttribute('opacity')).toBe('1')
      const [x, y] = parseTranslate(sun!)!
      expect(Math.abs(x - st.sun.pos.x)).toBeLessThan(2)
      expect(Math.abs(y - st.sun.pos.y)).toBeLessThan(2)
    } else {
      expect(sun!.getAttribute('opacity')).toBe('0')
    }
    if (st.moon.up) {
      expect(moon!.getAttribute('opacity')).toBe('1')
      const [x, y] = parseTranslate(moon!)!
      expect(Math.abs(x - st.moon.x)).toBeLessThan(2)
      expect(Math.abs(y - st.moon.y)).toBeLessThan(2)
    } else {
      expect(moon!.getAttribute('opacity')).toBe('0')
    }
  })

  it("sits Rumi's conversation beside the garden, unstaged at first", () => {
    const chat = container.querySelector('[data-testid="rumi-chat"]')
    expect(chat).not.toBeNull()
    expect(chat!.getAttribute('data-conversation-id')).toBe('rumi-garden:garden')
    expect(lastChat().initialArchetypeId).toBe('mentor')
    expect(lastChat().context).toEqual({ sheet_type: 'rumi_garden' })
    expect(lastChat().stagedLabel).toBeNull()
  })

  it('a tap on a bush stages its REAL project — name and status in the carriage', () => {
    tap(container.querySelector('[data-testid="garden-planting-project-p-big"]')!)
    const chat = container.querySelector('[data-testid="rumi-chat"]')
    expect(chat!.getAttribute('data-staged-label')).toBe('Big project · Active')
    expect(lastChat().context).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'project',
      entity_id: 'p-big',
    })
    const btn = container.querySelector('[data-testid="garden-planting-project-p-big"]')!
    expect(btn.getAttribute('aria-pressed')).toBe('true')
  })

  it('a tap on a stalk stages the task under its real id', () => {
    tap(container.querySelector('[data-testid="garden-planting-task-t-2"]')!)
    expect(lastChat().stagedLabel).toBe('Second task · In Progress')
    expect(lastChat().context).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'task',
      entity_id: 't-2',
    })
  })

  it('a second tap on the staged planting sets it down again', () => {
    const btn = container.querySelector('[data-testid="garden-planting-project-p-big"]')!
    tap(btn)
    tap(btn)
    expect(lastChat().stagedLabel).toBeNull()
    expect(lastChat().context).toEqual({ sheet_type: 'rumi_garden' })
  })

  it('the chip’s own discard clears the staging', () => {
    tap(container.querySelector('[data-testid="garden-court-initiative-ini-a"]')!)
    expect(lastChat().stagedLabel).toBe('Alpha initiative · Active')
    act(() => {
      ;(lastChat().onStagedClear as () => void)()
    })
    expect(lastChat().stagedLabel).toBeNull()
    expect(lastChat().context).toEqual({ sheet_type: 'rumi_garden' })
  })

  it('a cairn stacks where the Map collapses — and stages its project whole', () => {
    const cairn = container.querySelector('[data-testid="garden-court-project-p-big"]')!
    expect(cairn).not.toBeNull()
    expect(cairn.getAttribute('aria-label')).toContain('a cairn of 4 stones')
    // The pile is rendered stones, stacked: one shared-sprite
    // image per stone, at more than one height.
    const imgs = cairn.querySelectorAll('img')
    expect(imgs.length).toBe(4)
    const stoneEls = cairn.querySelectorAll('[data-testid="garden-pile-stone"]')
    expect(stoneEls.length).toBe(4)
    const bottoms = new Set(Array.from(stoneEls).map((i) => (i as HTMLElement).style.bottom))
    expect(bottoms.size).toBeGreaterThan(1)
    tap(cairn)
    expect(lastChat().stagedLabel).toBe('Big project · Active')
    expect(lastChat().context).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'project',
      entity_id: 'p-big',
    })
    // Every member of the cairn still stands individually on
    // the soil — nothing exists only inside the pile.
    for (const id of ['t-1', 't-2', 't-3']) {
      expect(container.querySelector(`[data-testid="garden-planting-task-${id}"]`)).not.toBeNull()
    }
  })

  it('a stalk with held readings stands taller than an untouched one', () => {
    const h = (id: string) =>
      parseFloat(
        (container.querySelector(`[data-testid="garden-planting-task-${id}"]`) as HTMLElement).style
          .height,
      )
    expect(h('t-2')).toBeGreaterThan(h('t-1'))
    expect(h('t-1')).toBeGreaterThan(0)
  })

  it('a tap on the stream stages the stream itself', () => {
    tap(container.querySelector('[data-testid="garden-stream"]')!)
    expect(lastChat().stagedLabel).toBe('The stream')
    expect(lastChat().context).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'garden_feature',
      entity_id: 'stream',
    })
  })

  it('staging a court stone replaces a staged planting — one thing stands staged at a time', () => {
    tap(container.querySelector('[data-testid="garden-planting-task-t-1"]')!)
    tap(container.querySelector('[data-testid="garden-court-initiative-ini-b"]')!)
    expect(lastChat().stagedLabel).toBe('Beta initiative · Paused')
    expect(lastChat().context).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'initiative',
      entity_id: 'ini-b',
    })
  })

  it('the fixture cannot appear: no Scene 1 names, no fixture testids, anywhere', () => {
    const text = container.textContent ?? ''
    const labels = Array.from(container.querySelectorAll('[aria-label]'))
      .map((el) => el.getAttribute('aria-label'))
      .join(' ')
    for (const name of ['Winter client season', 'Spring market stall', 'The small stone']) {
      expect(text).not.toContain(name)
      expect(labels).not.toContain(name)
    }
    expect(container.querySelectorAll('[data-testid^="garden-work-"]').length).toBe(0)
    expect(container.querySelectorAll('[data-testid^="garden-stone-"]').length).toBe(0)
  })

  it('an empty record stands an empty ground — the painting, the water, nothing planted', async () => {
    hoisted.data = emptyData()
    await act(async () => {
      root.unmount()
    })
    root = createRoot(container)
    await render()
    const scene = container.querySelector('[data-testid="garden-scene"]')!
    expect(scene.querySelectorAll('[data-testid^="garden-planting-"]').length).toBe(0)
    expect(scene.querySelectorAll('[data-testid^="garden-court-"]').length).toBe(0)
    expect(scene.querySelector('[data-testid="garden-water"]')).not.toBeNull()
  })

  it('subject carriage: a followed subject arrives staged on the ground', async () => {
    let consumed = 0
    await act(async () => {
      root.render(
        React.createElement(GardenView, {
          arriveSubject: { entityType: 'task', entityId: 't-2' },
          onArriveSubjectConsumed: () => {
            consumed += 1
          },
        }),
      )
    })
    await flush()
    const last = chatProps[chatProps.length - 1]
    expect(last.context).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'task',
      entity_id: 't-2',
    })
    expect(last.stagedLabel).toBeTruthy()
    expect(consumed).toBe(1)
  })

  it('subject carriage: a subject this ground does not hold stages nothing, and is still handed back', async () => {
    let consumed = 0
    await act(async () => {
      root.render(
        React.createElement(GardenView, {
          arriveSubject: { entityType: 'task', entityId: 't-absent' },
          onArriveSubjectConsumed: () => {
            consumed += 1
          },
        }),
      )
    })
    await flush()
    const last = chatProps[chatProps.length - 1]
    expect(last.context).toEqual({ sheet_type: 'rumi_garden' })
    expect(last.stagedLabel).toBeNull()
    expect(consumed).toBe(1)
  })
})
