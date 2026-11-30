// @vitest-environment jsdom
/**
 * Garden view — jsdom render verification.
 *
 * The suite asserts the surface's structure and its one
 * behaviour: the painting stands layered (sky, water canvas,
 * plate), the six fixture works and five stones stand on it as
 * tap targets, Rumi's conversation sits beside it, and a tap
 * stages the tapped thing tentatively in that conversation —
 * the staging chip's label and the turn context's factual
 * focus — while a second tap sets it down. CouncilChat is
 * stubbed (the chat seam is covered by its own suite) and the
 * water engine is fail-soft under jsdom (no 2d rasteriser), so
 * the canvas stands empty here; the containment law itself is
 * in gardenStream's mask composite, not in this render.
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

import GardenView from './GardenView'
import skyPlateUrl from '../assets/living-sky/plate.webp'
/** The garden door: warm by default in this suite. */
vi.mock('./gardenPreload', () => ({
  GARDEN_ASSET_URLS: [] as string[],
  gardenPreloader: {
    urls: [] as string[],
    preload: () => Promise.resolve(),
    ready: () => true,
  },
}))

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

beforeEach(async () => {
  chatProps.length = 0
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root.render(React.createElement(GardenView))
  })
  await flush()
})

afterEach(async () => {
  await act(async () => {
    root.unmount()
  })
  container.remove()
})

describe("Rumi's Garden", () => {
  it('stands the painting layered: sky behind, water canvas, plate, artifacts', () => {
    const scene = container.querySelector('[data-testid="garden-scene"]')
    expect(scene).not.toBeNull()
    const imgs = Array.from(scene!.querySelectorAll('img'))
    // sky, plate, six work tokens, five stones
    expect(imgs.length).toBe(13)
    expect(scene!.querySelector('[data-testid="garden-water"]')).not.toBeNull()
    expect(scene!.querySelectorAll('[data-testid^="garden-work-"]').length).toBe(6)
    expect(scene!.querySelectorAll('[data-testid^="garden-stone-"]').length).toBe(5)
    expect(scene!.querySelector('[data-testid="garden-stream"]')).not.toBeNull()
  })

  it('stands the Living Sky full-bleed as the backdrop — the real sky file', () => {
    const sky = container.querySelector('[data-testid="garden-sky"]')
    expect(sky).not.toBeNull()
    expect(sky!.getAttribute('src')).toBe(skyPlateUrl)
    // The sky is the scene's backdrop, not a layer inside the
    // cover-scaled plate stack: it is the viewport's own first
    // child, behind the plate layer that carries the painting.
    const scene = container.querySelector('[data-testid="garden-scene"]')!
    expect(scene.firstElementChild).toBe(sky)
  })

  it("sits Rumi's conversation beside the garden, unstaged at first", () => {
    const chat = container.querySelector('[data-testid="rumi-chat"]')
    expect(chat).not.toBeNull()
    expect(chat!.getAttribute('data-conversation-id')).toBe('rumi-garden:garden')
    expect(lastChat().initialArchetypeId).toBe('mentor')
    expect(lastChat().context).toEqual({ sheet_type: 'rumi_garden' })
    expect(lastChat().stagedLabel).toBeNull()
  })

  it('a tap on a planted work stages it tentatively in the conversation', () => {
    tap(container.querySelector('[data-testid="garden-work-B1"]')!)
    const chat = container.querySelector('[data-testid="rumi-chat"]')
    expect(chat!.getAttribute('data-staged-label')).toBe('Winter client season')
    expect(lastChat().context).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'garden_work',
      entity_id: 'B1',
    })
    const btn = container.querySelector('[data-testid="garden-work-B1"]')!
    expect(btn.getAttribute('aria-pressed')).toBe('true')
  })

  it('a second tap on the staged work sets it down again', () => {
    const btn = container.querySelector('[data-testid="garden-work-B1"]')!
    tap(btn)
    tap(btn)
    expect(lastChat().stagedLabel).toBeNull()
    expect(lastChat().context).toEqual({ sheet_type: 'rumi_garden' })
  })

  it('the chip’s own discard clears the staging', () => {
    tap(container.querySelector('[data-testid="garden-stone-stone-round"]')!)
    expect(lastChat().stagedLabel).toBe('The round stone')
    act(() => {
      ;(lastChat().onStagedClear as () => void)()
    })
    expect(lastChat().stagedLabel).toBeNull()
    expect(lastChat().context).toEqual({ sheet_type: 'rumi_garden' })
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

  it('staging a stone replaces a staged work — one thing stands staged at a time', () => {
    tap(container.querySelector('[data-testid="garden-work-X1"]')!)
    tap(container.querySelector('[data-testid="garden-stone-stone-medium"]')!)
    expect(lastChat().stagedLabel).toBe('The broad stone')
    expect(lastChat().context).toEqual({
      sheet_type: 'rumi_garden',
      entity_type: 'garden_stone',
      entity_id: 'stone-medium',
    })
  })
})
