// @vitest-environment jsdom
/**
 * Lucian's Workshop — jsdom render verification.
 *
 * The suite asserts: the door opens on the one painting with
 * exactly the three tappable pieces standing on it (the shards,
 * the gold dish, and the brushes are painted but NOT tappable);
 * Lucian's conversation stands beside the world on the shared
 * split, keyed to the workshop thread and the ambassador; and
 * tentative population — a tap STAGES its piece in the chat
 * (the chip names it, workshop_focus rides the chat context),
 * a second tap on the same piece sets it down, a tap on another
 * piece replaces it, and the chip's dismissal clears it. The
 * view itself performs no fetch and no write: staging is
 * presentation state until a turn is sent. CouncilChat is
 * stubbed — the chat seam is covered by its own suite.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'

const chatStub = vi.hoisted(() => ({
  latest: null as null | {
    conversationId?: string | null
    context?: Record<string, unknown>
    initialArchetypeId?: string | null
    stagedLabel?: string | null
    onStagedClear?: () => void
  },
}))

vi.mock('../chat/CouncilChat', async () => {
  const ReactMod = await import('react')
  return {
    default: (props: {
      conversationId?: string | null
      context?: Record<string, unknown>
      initialArchetypeId?: string | null
      stagedLabel?: string | null
      onStagedClear?: () => void
    }) => {
      chatStub.latest = props
      // The stub renders the chat seam's staging chip to
      // CouncilChat's contract (the real component is pinned by
      // its own suite): the staged thing's name inside the chat,
      // with its dismissal, while it stands staged.
      return ReactMod.createElement(
        'div',
        { 'data-testid': 'lucian-chat' },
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

/** The workshop door: warm by default in this suite. */
vi.mock('./workshopPreload', () => ({
  WORKSHOP_ASSET_URLS: [] as string[],
  workshopPreloader: {
    urls: [] as string[],
    preload: () => Promise.resolve(),
    ready: () => true,
  },
}))

import LucianWorkshopView from './LucianWorkshopView'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT =
  true

let container: HTMLDivElement
let root: Root

beforeEach(() => {
  chatStub.latest = null
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
})

function render() {
  act(() => {
    root.render(React.createElement(LucianWorkshopView))
  })
}

function renderArrival(subject: { entityType: string; entityId: string }) {
  let consumed = 0
  // Cast through ComponentType: the plain createElement call hits
  // the same TS2769 overload artifact the other arrival suites
  // carry in the tsc baseline; this suite adds no new error line.
  const View = LucianWorkshopView as React.ComponentType<{
    arriveSubject: { entityType: string; entityId: string }
    onArriveSubjectConsumed: () => void
  }>
  act(() => {
    root.render(
      React.createElement(View, {
        arriveSubject: subject,
        onArriveSubjectConsumed: () => {
          consumed += 1
        },
      }),
    )
  })
  return () => consumed
}

function pieceButton(focus: string): HTMLButtonElement {
  const el = container.querySelector<HTMLButtonElement>(`button[data-focus="${focus}"]`)
  if (!el) throw new Error(`no hotspot for ${focus}`)
  return el
}

function click(el: HTMLElement) {
  act(() => {
    el.dispatchEvent(new MouseEvent('click', { bubbles: true }))
  })
}

describe("Lucian's Workshop", () => {
  it('opens on the one painting, with Lucian’s conversation beside it', () => {
    render()
    const img = container.querySelector('img')
    expect(img).not.toBeNull()
    expect(img?.getAttribute('alt')).toContain('broken bowl')
    expect(chatStub.latest?.initialArchetypeId).toBe('ambassador')
    expect(chatStub.latest?.conversationId).toBe('lucian:workshop')
    expect(chatStub.latest?.context).toEqual({ sheet_type: 'lucian_workshop' })
    expect(chatStub.latest?.stagedLabel).toBeNull()
  })

  it('stands exactly the three tappable pieces on the bench', () => {
    render()
    const buttons = container.querySelectorAll('button[data-focus]')
    expect(Array.from(buttons).map((b) => b.getAttribute('data-focus'))).toEqual([
      'broken_bowl',
      'seamed_vessel',
      'whole_vessel',
    ])
    // The tools are painted, not tappable: no hotspot names them.
    expect(container.querySelector('button[data-focus="gold_dish"]')).toBeNull()
    expect(container.querySelector('button[data-focus="brushes"]')).toBeNull()
    expect(container.querySelector('button[data-focus="loose_shards"]')).toBeNull()
  })

  it('a tap stages the piece in the chat — chip and context, nothing written', () => {
    render()
    click(pieceButton('broken_bowl'))
    expect(chatStub.latest?.stagedLabel).toBe('the broken bowl')
    expect(chatStub.latest?.context).toEqual({
      sheet_type: 'lucian_workshop',
      workshop_focus: 'broken_bowl',
    })
    expect(container.querySelector('[data-testid="staged-chip"]')?.textContent).toContain(
      'the broken bowl',
    )
    expect(pieceButton('broken_bowl').getAttribute('aria-pressed')).toBe('true')
  })

  it('a second tap on the staged piece sets it down', () => {
    render()
    click(pieceButton('seamed_vessel'))
    expect(chatStub.latest?.stagedLabel).toBe('the vessel with the gold seam')
    click(pieceButton('seamed_vessel'))
    expect(chatStub.latest?.stagedLabel).toBeNull()
    expect(chatStub.latest?.context).toEqual({ sheet_type: 'lucian_workshop' })
  })

  it('a tap on another piece replaces the staging', () => {
    render()
    click(pieceButton('broken_bowl'))
    click(pieceButton('whole_vessel'))
    expect(chatStub.latest?.stagedLabel).toBe('the unbroken vessel')
    expect(chatStub.latest?.context).toEqual({
      sheet_type: 'lucian_workshop',
      workshop_focus: 'whole_vessel',
    })
    expect(pieceButton('broken_bowl').getAttribute('aria-pressed')).toBe('false')
  })

  it('subject carriage: a followed subject arrives staged in Lucian’s conversation', () => {
    const consumed = renderArrival({ entityType: 'task', entityId: 't-9' })
    expect(chatStub.latest?.context).toEqual({
      sheet_type: 'lucian_workshop',
      entity_type: 'task',
      entity_id: 't-9',
    })
    expect(chatStub.latest?.stagedLabel).toBe('the task you brought with you')
    expect(container.querySelector('[data-testid="staged-chip"]')?.textContent).toContain(
      'the task you brought with you',
    )
    expect(consumed()).toBe(1)
  })

  it('subject carriage: tapping a piece replaces the arrived subject on the bench', () => {
    renderArrival({ entityType: 'task', entityId: 't-9' })
    click(pieceButton('broken_bowl'))
    expect(chatStub.latest?.stagedLabel).toBe('the broken bowl')
    expect(chatStub.latest?.context).toEqual({
      sheet_type: 'lucian_workshop',
      workshop_focus: 'broken_bowl',
    })
  })

  it('subject carriage: the chip’s dismissal sets the arrived subject down', () => {
    renderArrival({ entityType: 'project', entityId: 'p-2' })
    expect(chatStub.latest?.stagedLabel).toBe('the project you brought with you')
    const clear = container.querySelector<HTMLButtonElement>(
      '[data-testid="staged-chip-clear"]',
    )
    expect(clear).not.toBeNull()
    click(clear as HTMLButtonElement)
    expect(chatStub.latest?.stagedLabel).toBeNull()
    expect(chatStub.latest?.context).toEqual({ sheet_type: 'lucian_workshop' })
  })

  it('the chip’s dismissal clears the staging', () => {
    render()
    click(pieceButton('whole_vessel'))
    const clear = container.querySelector<HTMLButtonElement>(
      '[data-testid="staged-chip-clear"]',
    )
    expect(clear).not.toBeNull()
    click(clear as HTMLButtonElement)
    expect(chatStub.latest?.stagedLabel).toBeNull()
    expect(chatStub.latest?.context).toEqual({ sheet_type: 'lucian_workshop' })
  })
})
