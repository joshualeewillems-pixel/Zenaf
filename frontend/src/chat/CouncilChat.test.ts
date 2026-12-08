// @vitest-environment jsdom
/**
 * Durable Tree Talk Slice A — CouncilChat hydration tests (T8 + T10).
 *
 * T8: fetch is called with the conversation id; messages render from the
 * mocked GET /conversation response; send is disabled until hydration
 * settles; a failed fetch renders the error state (never an empty
 * thread); remounting with the same id re-hydrates identically.
 * T10: switching conversations while A's hydration is pending must
 * never let A's late response overwrite B, and a send must never
 * target the stale id.
 *
 * No JSX (vitest includes *.test.ts only): createElement throughout.
 * Interactive harness follows MeetingView.test.ts (createRoot + act).
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import CouncilChat from './CouncilChat'
import { INVITATIONS_CHANGED_EVENT } from './InvitationList'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

type Row = {
  id: string
  role: 'user' | 'voice'
  body: string
  archetype_id?: string | null
  context?: Record<string, unknown>
}

// Firebrand lightning round (S1): the item-state payload the round
// card hydrates from, and the round_item the turn response carries
// for a champion turn.
const ROUND_PROPOSAL = {
  id: 'p1',
  conversation_id: 'talk-2',
  source_message_id: 'm-src',
  block_index: 0,
  proposal_index: 0,
  seat: 'champion',
  title: 'Call the clinic',
  parent_task_id: null,
  timeframe_commitment: 'tentative',
  due_date: null,
  notes: 'Ask',
  state: 'pending',
  created_task_id: null,
  evidence_quote: 'Prose for Call the clinic here.',
  original_title: 'Call the clinic',
  original_parent_task_id: null,
  original_timeframe_commitment: 'tentative',
  original_due_date: null,
  original_notes: 'Ask',
  grounding_flag: 'words_matched',
}

const u = (id: string, body: string): Row => ({ id, role: 'user', body })
const v = (id: string, body: string, seat = 'mentor'): Row => ({
  id,
  role: 'voice',
  body,
  archetype_id: seat,
})

type Deferred = {
  promise: Promise<unknown>
  resolve: (value: unknown) => void
  reject: (err: unknown) => void
}

function deferred(): Deferred {
  let resolve!: (value: unknown) => void
  let reject!: (err: unknown) => void
  const promise = new Promise<unknown>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

function ok(payload: unknown) {
  return { ok: true, status: 200, json: async () => payload } as Response
}

function fail(status: number) {
  return { ok: false, status, json: async () => ({}) } as Response
}

let container: HTMLDivElement
let root: Root
let calls: Array<{ url: string; init?: RequestInit }>
let hydrations: Record<string, Deferred>
let turnBodies: Array<Record<string, unknown>>
let invitationPayload: unknown[]
let invitationFetches: number

function installFetch() {
  calls = []
  hydrations = {}
  turnBodies = []
  invitationPayload = []
  invitationFetches = 0
  const fetchMock = vi.fn((url: string, init?: RequestInit) => {
    calls.push({ url, init })
    if (url.includes('/council/archetypes/status')) {
      return Promise.resolve(ok({ archetypes: [] }))
    }
    if (url.includes('/conversation/invitations')) {
      invitationFetches += 1
      return Promise.resolve(
        ok({ conversation_id: A, invitations: invitationPayload }),
      )
    }
    if (url.includes('/conversation/round/item-state')) {
      return Promise.resolve(
        ok({ proposal: ROUND_PROPOSAL, parked: false, reserved: null }),
      )
    }
    if (url.includes('/conversation/turn')) {
      const body = JSON.parse(String(init?.body ?? '{}')) as Record<string, unknown>
      turnBodies.push(body)
      return Promise.resolve(
        ok({
          reply: 'turn reply',
          conversation_id: body.conversation_id,
          message_id: 'm-reply',
          archetype_id: body.archetype_id,
          display_name: 'Mentor',
          voice_color: '#888888',
          mode_used: 'trained',
          has_training: false,
          // Firebrand lightning round (S1): a champion turn presents
          // an item; other seats never carry one.
          round_item:
            body.archetype_id === 'champion'
              ? { kind: 'task_proposal', proposal_id: 'p1', proposal: ROUND_PROPOSAL }
              : null,
        }),
      )
    }
    if (url.includes('/feedback?')) {
      // Read-back feedback prefill: one saved record for conversation
      // A (response m2), none for any other conversation.
      const cid = new URL(url, 'http://x').searchParams.get('conversation_id') ?? ''
      return Promise.resolve(
        ok({
          records:
            cid === A
              ? [
                  {
                    id: 'fb1',
                    response_ref: 'm2',
                    conversation_id: A,
                    seat: 'mentor',
                    slider: 6,
                    checks: ['Helpful'],
                    note: 'Landed well.',
                  },
                ]
              : [],
        }),
      )
    }
    if (url.includes('/conversation?')) {
      const id = new URL(url, 'http://x').searchParams.get('conversation_id') ?? ''
      const d = deferred()
      hydrations[id] = d
      return d.promise as Promise<Response>
    }
    return Promise.resolve(ok({}))
    })
  vi.stubGlobal('fetch', fetchMock)
}

async function flush(times = 6) {
  for (let i = 0; i < times; i++) {
    await act(async () => {})
  }
}

function renderChat(props: Record<string, unknown>) {
  act(() => {
    root.render(React.createElement(CouncilChat, props as never))
  })
}

function sendButton(): HTMLButtonElement {
  const btn = Array.from(container.querySelectorAll('button')).find(
    (b) => b.textContent === 'Send',
  )
  if (!btn) throw new Error('Send button not found')
  return btn as HTMLButtonElement
}

function setInputValue(input: HTMLTextAreaElement, value: string) {
  const setter = Object.getOwnPropertyDescriptor(
    window.HTMLTextAreaElement.prototype,
    'value',
  )?.set
  setter?.call(input, value)
  input.dispatchEvent(new window.Event('input', { bubbles: true }))
}

function typeText(text: string) {
  const input = container.querySelector('textarea')
  if (!input) throw new Error('composer input not found')
  act(() => setInputValue(input, text))
}

async function click(el: Element) {
  await act(async () => {
    ;(el as HTMLElement).click()
  })
  await flush()
}

beforeEach(() => {
  installFetch()
  ;(window.Element.prototype as unknown as { scrollIntoView: () => void }).scrollIntoView =
    () => {}
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.unstubAllGlobals()
})

const A = 'talk-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
const B = 'talk-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'

describe('T8 hydration', () => {
  it('hydrates from the server id with limit=200 and enables send after success', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    expect(calls.some((c) => c.url.includes(`/conversation?conversation_id=${A}`))).toBe(true)
    expect(calls.some((c) => c.url.includes('limit=200'))).toBe(true)
    hydrations[A].resolve(ok({
      conversation_id: A,
      messages: [u('m1', 'hello A'), v('m2', 'reply A')],
      total: 2,
    }))
    await flush()
    expect(container.textContent).toContain('hello A')
    expect(container.textContent).toContain('reply A')
    typeText('follow up')
    expect(sendButton().disabled).toBe(false)
  })

  it('keeps send disabled while hydrating', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    typeText('too early')
    expect(sendButton().disabled).toBe(true)
    hydrations[A].resolve(ok({ conversation_id: A, messages: [], total: 0 }))
    await flush()
    expect(sendButton().disabled).toBe(false)
  })

  it('renders an error banner (not an empty thread) on failure, and send stays disabled until a successful retry', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    hydrations[A].reject(new Error('network down'))
    await flush()
    expect(container.textContent).toContain("Couldn't load this conversation")
    typeText('still cannot send')
    expect(sendButton().disabled).toBe(true)
    // Acknowledgement alone must not enable send: only a retry success does.
    const retry = Array.from(container.querySelectorAll('button')).find(
      (b) => b.textContent === 'Retry',
    )
    if (!retry) throw new Error('Retry button not found')
    await click(retry)
    // The retry fetch is pending: still disabled, still error-free loading state.
    expect(sendButton().disabled).toBe(true)
    hydrations[A].resolve(ok({
      conversation_id: A,
      messages: [u('m1', 'recovered thread')],
      total: 1,
    }))
    await flush()
    expect(container.textContent).not.toContain("Couldn't load this conversation")
    expect(container.textContent).toContain('recovered thread')
    expect(sendButton().disabled).toBe(false)
  })

  it('loads saved feedback once per conversation and prefills the widget minimized', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    expect(
      calls.filter((c) => c.url.includes('/feedback?')).map((c) => c.url),
    ).toEqual([expect.stringContaining(`/feedback?conversation_id=${A}`)])
    hydrations[A].resolve(ok({
      conversation_id: A,
      messages: [u('m1', 'hello A'), v('m2', 'reply A')],
      total: 2,
    }))
    await flush()
    expect(container.textContent).toContain('reply A')
    // The m2 widget mounts minimized with the saved face — the reply
    // itself is untouched.
    expect(container.textContent).toContain('😊')
    expect(container.textContent).toContain('Saved, tap to change')
    expect(calls.filter((c) => c.url.includes('/feedback?'))).toHaveLength(1)
  })

  it('re-hydrates identically on remount with the same id', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    hydrations[A].resolve(ok({
      conversation_id: A,
      messages: [u('m1', 'same thread')],
      total: 1,
    }))
    await flush()
    expect(container.textContent).toContain('same thread')
    act(() => root.unmount())
    container.remove()
    container = document.createElement('div')
    document.body.appendChild(container)
    root = createRoot(container)
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    hydrations[A].resolve(ok({
      conversation_id: A,
      messages: [u('m1', 'same thread')],
      total: 1,
    }))
    await flush()
    expect(container.textContent).toContain('same thread')
    expect(calls.filter((c) => c.url.includes(`/conversation?conversation_id=${A}`))).toHaveLength(2)
  })
})

describe('T10 conversation switching', () => {
  it('a late response for A never overwrites B, and a send targets B', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    // Switch to B while A's hydration is still pending.
    renderChat({ environment: 'sheet', conversationId: B, initialArchetypeId: 'mentor' })
    await flush()
    expect(calls.some((c) => c.url.includes(`/conversation?conversation_id=${B}`))).toBe(true)
    // A's late response arrives: it must be ignored entirely.
    hydrations[A].resolve(ok({
      conversation_id: A,
      messages: [u('m1', 'A secret thread')],
      total: 1,
    }))
    await flush()
    expect(container.textContent).not.toContain('A secret thread')
    // B hydrates normally.
    hydrations[B].resolve(ok({
      conversation_id: B,
      messages: [u('m9', 'B thread')],
      total: 1,
    }))
    await flush()
    expect(container.textContent).toContain('B thread')
    expect(container.textContent).not.toContain('A secret thread')
    // A send now targets B, never the stale A id.
    typeText('hello B')
    await click(sendButton())
    expect(turnBodies).toHaveLength(1)
    expect(turnBodies[0].conversation_id).toBe(B)
    expect(container.textContent).toContain('turn reply')
  })
})

describe('Firebrand lightning round (S1)', () => {
  it('hydration maps the round marker to a card, refetched by id', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'champion' })
    await flush()
    hydrations[A].resolve(
      ok({
        conversation_id: A,
        messages: [
          u('m1', 'lightning round'),
          {
            id: 'm2',
            role: 'voice',
            body: 'First up: call the clinic.',
            archetype_id: 'champion',
            context: { round_kind: 'firebrand', round_proposal_id: 'p1' },
          },
        ],
        total: 2,
      }),
    )
    await flush()
    expect(container.textContent).toContain('Lightning round')
    expect(container.textContent).toContain('Call the clinic')
    expect(container.textContent).toContain('Tentative timeframe')
    expect(calls.some((c) => c.url.includes('/round/item-state'))).toBe(true)
  })

  it('a champion turn carrying round_item renders the card live', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'champion' })
    await flush()
    hydrations[A].resolve(ok({ conversation_id: A, messages: [], total: 0 }))
    await flush()
    typeText('lightning round')
    await click(sendButton())
    expect(container.textContent).toContain('turn reply')
    expect(container.textContent).toContain('Lightning round')
    expect(container.textContent).toContain('Call the clinic')
    const approve = Array.from(container.querySelectorAll('button')).find(
      (b) => (b.textContent ?? '').trim() === 'Approve',
    )
    expect(approve).toBeDefined()
  })

  it('a non-champion turn carries no round card', async () => {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    hydrations[A].resolve(ok({ conversation_id: A, messages: [], total: 0 }))
    await flush()
    typeText('hello')
    await click(sendButton())
    expect(container.textContent).toContain('turn reply')
    expect(container.textContent).not.toContain('Lightning round')
  })
})

describe('choose multiple (checkbox fan-out)', () => {
  const SEATS = ['mentor', 'champion', 'guardian', 'maverick', 'ambassador', 'conductor', 'skeptic']

  function chooseMultipleButton(): HTMLButtonElement {
    const btn = Array.from(container.querySelectorAll('button')).find(
      (b) => b.textContent?.includes('choose multiple'),
    )
    if (!btn) throw new Error('choose multiple button not found')
    return btn as HTMLButtonElement
  }

  function multiChip(seat: string): HTMLButtonElement {
    const group = container.querySelector('[aria-label="Choose which seats answer"]')
    if (!group) throw new Error('checkbox chip group not found')
    const btn = Array.from(group.querySelectorAll('button')).find(
      (b) => b.textContent?.includes(seat),
    )
    if (!btn) throw new Error(`checkbox chip for ${seat} not found`)
    return btn as HTMLButtonElement
  }

  async function renderHydrated() {
    renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    hydrations[A].resolve(ok({ conversation_id: A, messages: [], total: 0 }))
    await flush()
  }

  it('entering checks every seat: the send fans out to all seven', async () => {
    await renderHydrated()
    await click(chooseMultipleButton())
    expect(container.textContent).toContain('only the checked seats answer here')
    typeText('hello council')
    await click(sendButton())
    expect(turnBodies).toHaveLength(7)
    expect(turnBodies.map((b) => b.archetype_id).sort()).toEqual([...SEATS].sort())
  })

  it('unchecking narrows the fan-out to exactly the checked seats', async () => {
    await renderHydrated()
    await click(chooseMultipleButton())
    await click(multiChip('champion'))
    await click(multiChip('mentor'))
    expect(multiChip('champion').textContent).toContain('☐')
    expect(multiChip('guardian').textContent).toContain('☑')
    typeText('hello subset')
    await click(sendButton())
    expect(turnBodies).toHaveLength(5)
    const sent = turnBodies.map((b) => b.archetype_id)
    expect(sent).not.toContain('champion')
    expect(sent).not.toContain('mentor')
    expect(sent).toContain('guardian')
  })

  it('nothing checked disables send and says so', async () => {
    await renderHydrated()
    await click(chooseMultipleButton())
    for (const s of SEATS) await click(multiChip(s))
    expect(container.textContent).toContain('Choose at least one seat above')
    typeText('hello nobody')
    expect(sendButton().disabled).toBe(true)
    expect(turnBodies).toHaveLength(0)
  })

  it('tapping again exits checkbox mode and restores the single-seat send', async () => {
    await renderHydrated()
    await click(chooseMultipleButton())
    await click(chooseMultipleButton())
    expect(container.querySelector('[aria-label="Choose which seats answer"]')).toBeNull()
    typeText('hello mentor')
    await click(sendButton())
    expect(turnBodies).toHaveLength(1)
    expect(turnBodies[0].archetype_id).toBe('mentor')
  })
})

describe('staged chip — tentative staging made visible in the chat', () => {
  const thread = () => container.querySelector('[aria-live="polite"]')!
  const chip = () => container.querySelector('[data-testid="staged-chip"]')

  async function renderStaged(stagedLabel: string | null, onStagedClear?: () => void) {
    renderChat({
      environment: 'workspace',
      conversationId: A,
      initialArchetypeId: 'guardian',
      stagedLabel,
      onStagedClear,
    })
    await flush()
  }

  async function hydrateTwo() {
    hydrations[A].resolve(
      ok({
        conversation_id: A,
        messages: [u('m1', 'hello A'), v('m2', 'reply A')],
        total: 2,
      }),
    )
    await flush()
  }

  it('renders iff stagedLabel is non-null, directly above the composer, outside the thread', async () => {
    await renderStaged(null, () => {})
    await hydrateTwo()
    expect(chip()).toBeNull()

    await renderStaged('the gathering table', () => {})
    const el = chip()
    expect(el).not.toBeNull()
    expect(el!.textContent).toContain('the gathering table')
    // In the chat pane, but never a message in the thread.
    expect(thread().contains(el)).toBe(false)
    // Directly above the composer: the chip is the composer block's
    // immediate previous sibling.
    const composerBlock = container.querySelector('textarea')!.parentElement!.parentElement!
    expect(el!.nextElementSibling).toBe(composerBlock)
  })

  it('the dismissal invokes onStagedClear exactly once per tap; without a handler none is offered', async () => {
    const onStagedClear = vi.fn()
    await renderStaged('the scales', onStagedClear)
    await hydrateTwo()
    const clear = container.querySelector('[data-testid="staged-chip-clear"]')
    expect(clear).not.toBeNull()
    await click(clear!)
    expect(onStagedClear).toHaveBeenCalledTimes(1)
    await click(clear!)
    expect(onStagedClear).toHaveBeenCalledTimes(2)

    await renderStaged('the scales', undefined)
    expect(chip()).not.toBeNull()
    expect(container.querySelector('[data-testid="staged-chip-clear"]')).toBeNull()
  })

  it('render, replace, and clear write nothing — no network, no ledger messages', async () => {
    const onStagedClear = vi.fn()
    await renderStaged('the gathering table', onStagedClear)
    await hydrateTwo()
    const callsAfterHydrate = calls.length
    const threadChildren = thread().childElementCount
    const threadText = thread().textContent

    await renderStaged('the scales', onStagedClear)
    expect(chip()!.textContent).toContain('the scales')
    expect(calls.length).toBe(callsAfterHydrate)
    expect(thread().childElementCount).toBe(threadChildren)
    expect(thread().textContent).toBe(threadText)

    await click(container.querySelector('[data-testid="staged-chip-clear"]')!)
    expect(onStagedClear).toHaveBeenCalledTimes(1)
    expect(calls.length).toBe(callsAfterHydrate)
    expect(turnBodies).toHaveLength(0)
    expect(thread().childElementCount).toBe(threadChildren)
    expect(thread().textContent).toBe(threadText)
  })

  it('the chip stands across a send while the staging stands', async () => {
    await renderStaged('the scales', () => {})
    await hydrateTwo()
    typeText('what do the scales say?')
    await click(sendButton())
    expect(turnBodies).toHaveLength(1)
    expect(chip()).not.toBeNull()
    expect(chip()!.textContent).toContain('the scales')
  })
})

describe('invitations in chat (Capability C)', () => {
  const invitation = (id: string, seat: string, reason: string) => ({
    id,
    conversation_id: A,
    seat,
    reason,
    status: 'pending',
    created_at: '2026-11-20T00:00:00.000Z',
    expires_at: '2026-11-27T00:00:00.000Z',
    evidence: {},
  })

  const rowButton = () => container.querySelector('button[aria-expanded]')
  const thread = () => container.querySelector('[aria-live="polite"]')!
  const talkButton = () =>
    Array.from(container.querySelectorAll('button')).find(
      (b) => (b.textContent ?? '').trim() === 'Talk to guardian',
    )

  async function renderWithInvitations(environment: 'sheet' | 'workspace' = 'sheet') {
    renderChat({ environment, conversationId: A, initialArchetypeId: 'mentor' })
    await flush()
    hydrations[A].resolve(ok({ conversation_id: A, messages: [], total: 0 }))
    await flush()
  }

  it('(a) renders the list inside the chat pane, above the thread', async () => {
    invitationPayload = [invitation('inv-1', 'guardian', 'a quiet reason')]
    await renderWithInvitations()
    expect(
      calls.some((c) => c.url.includes(`/conversation/invitations?conversation_id=${A}`)),
    ).toBe(true)
    const row = rowButton()
    expect(row).not.toBeNull()
    expect(row!.textContent).toContain('a quiet reason')
    // Inside this chat's pane, outside the thread, and before the
    // thread in document order.
    const pane = container.querySelector(`[data-conversation="${A}"]`)!
    expect(pane.contains(row)).toBe(true)
    expect(thread().contains(row)).toBe(false)
    expect(
      row!.compareDocumentPosition(thread()) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('(d) zero rows render no invitation rows', async () => {
    invitationPayload = []
    await renderWithInvitations('workspace')
    expect(calls.some((c) => c.url.includes('/conversation/invitations'))).toBe(true)
    expect(rowButton()).toBeNull()
    expect(talkButton()).toBeUndefined()
    // Workspace (seat-world) mounts are quiet when empty: no
    // empty-state line stands in the pane (hideWhenEmpty), so a chat
    // with no invitations carries no invitation furniture at all.
    // The sheet mount keeps its standing empty state (pinned in
    // TreeTalkSheet's suite).
    expect(container.textContent).not.toContain('No pending invitations')
  })

  it('(b)+(e) selecting a row makes the invited seat the addressee; selection alone sends and consumes nothing', async () => {
    invitationPayload = [invitation('inv-1', 'guardian', 'a quiet reason')]
    await renderWithInvitations()
    await click(rowButton()!)
    const talk = talkButton()
    expect(talk).toBeDefined()
    await click(talk!)
    // Selection alone: no turn posted, no mutation call of any kind,
    // and the row stands unconsumed.
    expect(turnBodies).toHaveLength(0)
    expect(calls.some((c) => c.init?.method === 'POST')).toBe(false)
    expect(container.textContent).toContain('a quiet reason')
    // The next sent turn addresses the invited seat.
    typeText('hello guardian')
    await click(sendButton())
    expect(turnBodies).toHaveLength(1)
    expect(turnBodies[0].archetype_id).toBe('guardian')
  })

  it('(b) selection collapses a choose-multiple selection to just the invited seat', async () => {
    invitationPayload = [invitation('inv-1', 'guardian', 'a quiet reason')]
    await renderWithInvitations()
    const cm = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('choose multiple'),
    )!
    await click(cm)
    expect(
      container.querySelector('[aria-label="Choose which seats answer"]'),
    ).not.toBeNull()
    await click(rowButton()!)
    await click(talkButton()!)
    // Checkbox mode is gone; the send addresses the one seat.
    expect(container.querySelector('[aria-label="Choose which seats answer"]')).toBeNull()
    typeText('just you')
    await click(sendButton())
    expect(turnBodies).toHaveLength(1)
    expect(turnBodies[0].archetype_id).toBe('guardian')
  })

  it('(c) a completed turn refetches the list; a vanished row dispatches the invitations-changed event', async () => {
    invitationPayload = [invitation('inv-1', 'guardian', 'a quiet reason')]
    const changed = vi.fn()
    window.addEventListener(INVITATIONS_CHANGED_EVENT, changed)
    try {
      await renderWithInvitations()
      expect(invitationFetches).toBe(1)
      expect(container.textContent).toContain('a quiet reason')
      // The join lands server-side: the next refetch returns no row.
      invitationPayload = []
      typeText('hello mentor')
      await click(sendButton())
      expect(turnBodies).toHaveLength(1)
      expect(invitationFetches).toBe(2)
      expect(container.textContent).not.toContain('a quiet reason')
      expect(changed).toHaveBeenCalled()
    } finally {
      window.removeEventListener(INVITATIONS_CHANGED_EVENT, changed)
    }
  })

  it('no conversationId mounts no list and fetches no invitations', async () => {
    renderChat({ environment: 'workspace' })
    await flush()
    expect(calls.some((c) => c.url.includes('/conversation/invitations'))).toBe(false)
    expect(rowButton()).toBeNull()
  })
})

describe('Talk privacy posture transmission (material restrictions seam)', () => {
  it('the store-path turn body carries privacy_mode from the stored preference', async () => {
    localStorage.setItem('zenaf_privacy_mode', 'local_only')
    try {
      renderChat({ environment: 'sheet', conversationId: A, initialArchetypeId: 'mentor' })
      await flush()
      hydrations[A].resolve(ok({ conversation_id: A, messages: [], total: 0 }))
      await flush()
      typeText('a private thought')
      await click(sendButton())
      expect(turnBodies).toHaveLength(1)
      const ctx = turnBodies[0].context as Record<string, unknown> | undefined
      expect(ctx?.privacy_mode).toBe('local_only')
    } finally {
      localStorage.removeItem('zenaf_privacy_mode')
    }
  })

  it('defaults to normal posture and preserves a supplied context without mutating it', async () => {
    const supplied = { entity_type: 'initiative', entity_id: 'init-1' }
    renderChat({
      environment: 'sheet',
      conversationId: A,
      initialArchetypeId: 'mentor',
      context: supplied,
    })
    await flush()
    hydrations[A].resolve(ok({ conversation_id: A, messages: [], total: 0 }))
    await flush()
    typeText('ordinary thought')
    await click(sendButton())
    expect(turnBodies).toHaveLength(1)
    const ctx = turnBodies[0].context as Record<string, unknown>
    expect(ctx.privacy_mode).toBe('normal')
    expect(ctx.entity_id).toBe('init-1')
    expect(supplied).toEqual({ entity_type: 'initiative', entity_id: 'init-1' })
  })
})
