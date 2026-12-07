// @vitest-environment jsdom
/**
 * StewardReviewView — jsdom render verification against a stubbed
 * steward review API (the same routes the product uses): pending
 * items render, Accept posts to the verdict path and refreshes the
 * queue, and a 401 shows the sign-in message.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'

import StewardReviewView from './StewardReviewView'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

const ITEM = {
  item_id: 'reading:r1',
  item_kind: 'reading',
  thread_id: 't1',
  surface: 'queue_card',
  status: 'proposed',
  title: 'A possible progression',
  payload: { lens_id: 'hero-journey' },
}

const NOTE_ITEM = {
  item_id: 'note:hld-1',
  item_kind: 'note',
  thread_id: 't1',
  surface: 'queue_card',
  status: 'held',
  title: 'Encounter — champion — convo-1',
  payload: {
    kind: 'recognition',
    statement: 'The visitor is circling a decision',
    evidence_quote: 'I keep circling back to the orchard decision.',
    author: 'champion',
    conversation_id: 'convo-1',
  },
}

const calls: Array<{ method: string; url: string; body?: string }> = []
let queue: unknown[] = [ITEM]
let status = 200
let precisionPayload: unknown = { overall: { precision: null, decided: 0 } }

function stubFetch() {
  return vi.fn(async (input: unknown, init?: { method?: string; body?: string }) => {
    const url = String(input)
    const method = init?.method ?? 'GET'
    calls.push({ method, url, body: init?.body })
    const json = (body: unknown, code = 200) =>
      new Response(JSON.stringify(body), { status: code, headers: { 'Content-Type': 'application/json' } })
    if (status === 401) return json({ detail: 'unauthorized' }, 401)
    if (method === 'POST' && url.includes('/steward/review/reading/r1/accept')) {
      queue = []
      return json({ ...ITEM, status: 'accepted' })
    }
    if (url.includes('/steward/review')) {
      return json({ items: queue, precision: precisionPayload })
    }
    return json({})
  })
}

let root: Root | null = null
let container: HTMLDivElement | null = null

async function renderView() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root!.render(React.createElement(StewardReviewView))
  })
  await act(async () => {
    await new Promise((r) => setTimeout(r, 20))
  })
}

async function click(el: HTMLElement) {
  await act(async () => {
    el.dispatchEvent(new MouseEvent('click', { bubbles: true }))
  })
  await act(async () => {
    await new Promise((r) => setTimeout(r, 20))
  })
}

beforeEach(() => {
  calls.length = 0
  queue = [ITEM]
  status = 200
  precisionPayload = { overall: { precision: null, decided: 0 } }
  vi.stubGlobal('fetch', stubFetch())
})

afterEach(() => {
  if (root) act(() => root!.unmount())
  root = null
  container?.remove()
  container = null
  vi.unstubAllGlobals()
})

describe('StewardReviewView', () => {
  it('renders pending items with title, kind, status and payload summary', async () => {
    await renderView()
    const text = container!.textContent ?? ''
    expect(text).toContain('Steward review')
    expect(text).toContain('A possible progression')
    expect(text).toContain('Reading')
    expect(text).toContain('proposed')
    expect(text).toContain('lens id: hero-journey')
    expect(calls.some((c) => c.method === 'GET' && c.url.endsWith('/steward/review'))).toBe(true)
  })

  it('frames review as optional inspection, never an obligation, and shows no precision score', async () => {
    precisionPayload = { overall: { precision: 0.75, decided: 4 } }
    await renderView()
    const text = container!.textContent ?? ''
    expect(text).toContain('Proposals the Steward has drawn from your conversations')
    expect(text).toContain('You never have to review these')
    expect(text).toContain('unconfirmed proposals stay provisional')
    expect(text).not.toContain('awaiting your verdict')
    expect(text).not.toContain('Proposal precision')
  })

  it('Accept posts to the verdict path with an empty JSON body and refreshes', async () => {
    await renderView()
    const buttons = [...container!.querySelectorAll('button')]
    const accept = buttons.find((b) => (b.textContent ?? '').trim() === 'Accept')
    expect(accept).toBeDefined()
    await click(accept as HTMLButtonElement)
    const post = calls.find((c) => c.method === 'POST')
    expect(post?.url.endsWith('/steward/review/reading/r1/accept')).toBe(true)
    expect(post?.body).toBe('{}')
    // refreshed: the accepted item is gone and the empty state shows
    expect(container!.textContent ?? '').toContain('No pending steward proposals.')
    const gets = calls.filter((c) => c.method === 'GET' && c.url.endsWith('/steward/review'))
    expect(gets.length).toBeGreaterThanOrEqual(2)
  })

  it('renders a note with interpretation and verbatim quote as separate lines', async () => {
    queue = [NOTE_ITEM]
    await renderView()
    const text = container!.textContent ?? ''
    expect(text).toContain('Note')
    expect(text).toContain('held')
    expect(text).toContain("Seat's interpretation: The visitor is circling a decision")
    expect(text).toContain('Visitor\'s words, verbatim: "I keep circling back to the orchard decision."')
    // The card states the verdict boundary: the note itself only.
    expect(text).toContain('decides the note itself only')
  })

  it('a 401 shows the sign-in message', async () => {
    status = 401
    await renderView()
    expect(container!.textContent ?? '').toContain('Please sign in.')
  })
})
