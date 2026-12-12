// @vitest-environment jsdom
/**
 * Home composition (founder, 2026-11-29): the conversation stands
 * below the Living Tree — signing in lands in a conversation with
 * no tap, no sheet, no navigation.
 *
 * Two levels:
 * - TreeTalkSheet with `homeInline`: the you-node resolution carried
 *   one step further. The most recent TALK resumes (a meeting is
 *   never resumed as a talk thread), seated with the conversation's
 *   own first spoken seat so the composer stands ready; with no
 *   talk to resume, a fresh thread opens seated with the entry
 *   seat; a failed lookup is the error state, never a fabricated
 *   thread. Without the prop, the same fixture still lands on the
 *   rediscovery list — sheet behavior is unchanged.
 * - LivingTreeView with an App-shaped provider: at the resting
 *   state the real talk mount renders inline below the scene with
 *   its composer present and typeable (a turn can be sent with no
 *   click anywhere), and opening a sheet unmounts it (the two
 *   mounts never coexist over one conversation).
 *
 * No JSX (vitest includes *.test.ts only): createElement throughout.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import TreeTalkSheet from '../chat/TreeTalkSheet'
import { LivingTreeView } from './LivingTree'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

type Talk = {
  conversation_id: string
  kind: string | null
  created_at: string | null
  updated_at: string | null
  message_count: number
  seats: string[]
  last_message_at: string | null
  last_message_preview: string | null
  archived?: boolean
  symbol?: number | null
  color?: string | null
}

const TALK_MENTOR = 'talk-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
const TALK_CHAMPION = 'talk-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'
const MEETING_GUARDIAN = 'meeting-guardian-1'

function talk(id: string, seats: string[], preview: string, count = 2): Talk {
  return {
    conversation_id: id,
    kind: 'skeleton',
    created_at: '2026-11-03T00:00:00.000Z',
    updated_at: '2026-11-03T00:00:00.000Z',
    message_count: count,
    seats,
    last_message_at: '2026-11-03T01:00:00.000Z',
    last_message_preview: preview,
  }
}

function meeting(id: string, seats: string[], preview: string, count = 4): Talk {
  return { ...talk(id, seats, preview, count), kind: 'meeting' }
}

function ok(payload: unknown) {
  return { ok: true, status: 200, json: async () => payload } as Response
}

let container: HTMLDivElement
let root: Root
let calls: string[]
let navigations: string[]
let requests: Array<{ url: string; method: string; body: string | null }>
let listFixture: Talk[]
let listFails: boolean

const KNOWN_IDS = new Set([TALK_MENTOR, TALK_CHAMPION, MEETING_GUARDIAN])

function installFetch() {
  calls = []
  requests = []
  const fetchMock = vi.fn((url: string, init?: { method?: string; body?: string }) => {
    calls.push(url)
    requests.push({
      url,
      method: init?.method ?? 'GET',
      body: typeof init?.body === 'string' ? init.body : null,
    })
    if (url.includes('/council/archetypes/status')) {
      return Promise.resolve(ok({ archetypes: [] }))
    }
    if (url.includes('/vision-execution/keystone-attention')) {
      return Promise.resolve(ok({ seeded: false, markers: {} }))
    }
    if (url.includes('/conversation/list')) {
      if (listFails) return Promise.reject(new Error('list down'))
      // Mirror the server contract: seat filter before the limit,
      // meetings/archived only on opt-in.
      const params = new URL(url, 'http://x').searchParams
      const seat = params.get('seat')
      const includeMeetings = params.get('include_meetings') === 'true'
      const includeArchived = params.get('include_archived') === 'true'
      const conversations = listFixture.filter(
        (t) =>
          (includeMeetings || !t.conversation_id.startsWith('meeting-')) &&
          (includeArchived || !t.archived) &&
          (!seat || t.seats.includes(seat)),
      )
      return Promise.resolve(ok({ conversations }))
    }
    if (url.includes('/conversation/invitations')) {
      return Promise.resolve(ok({ conversation_id: TALK_CHAMPION, invitations: [] }))
    }
    if (url.includes('/conversation/strand/')) {
      // A minimal resolved strand (the plaque-tap test opens the
      // word strand's panel through the real view).
      const key = url.split('/conversation/strand/')[1] ?? 'word'
      return Promise.resolve(
        ok({
          strand_key: key,
          strand_name: 'Voice',
          definition: 'How it is said',
          conversation_id: 'talk-strand-word',
          is_fresh: true,
          orientation: {
            strand_key: key,
            strand_name: 'Voice',
            definition: 'How it is said',
            tagline: '',
            is_fresh: true,
            question: 'What wants saying?',
            invitation: 'Say it here.',
            talk_line: null,
            opening_question: null,
            resume: null,
          },
          boundaries: [],
          sources: [],
        }),
      )
    }
    if (url.includes('/conversation/turn')) {
      const body = JSON.parse(init?.body ?? '{}') as Record<string, unknown>
      return Promise.resolve(
        ok({
          reply: 'home turn reply',
          conversation_id: body.conversation_id,
          message_id: 'm-turn',
          archetype_id: body.archetype_id,
          display_name: 'Firebrand',
          mode_used: 'trained',
          has_training: false,
          round_item: null,
        }),
      )
    }
    if (url.includes('/conversation?')) {
      const id = new URL(url, 'http://x').searchParams.get('conversation_id') ?? ''
      if (!KNOWN_IDS.has(id)) {
        return Promise.resolve(ok({ conversation_id: id, messages: [], total: 0 }))
      }
      return Promise.resolve(
        ok({
          conversation_id: id,
          messages: [
            { id: 'm1', role: 'user', body: `thread ${id.slice(0, 10)}` },
            { id: 'm2', role: 'voice', body: 'thread reply', archetype_id: 'champion' },
          ],
          total: 2,
        }),
      )
    }
    if (url.includes('/feedback')) {
      return Promise.resolve(ok({ records: [] }))
    }
    return Promise.resolve(ok({}))
  })
  vi.stubGlobal('fetch', fetchMock)
}

async function flush(times = 8) {
  for (let i = 0; i < times; i++) {
    await act(async () => {})
  }
}

function renderSheet(props: Record<string, unknown>) {
  act(() => {
    root.render(React.createElement(TreeTalkSheet, props as never))
  })
}

function composer(): HTMLTextAreaElement {
  const el = container.querySelector('textarea')
  if (!el) throw new Error('composer textarea not found')
  return el as HTMLTextAreaElement
}

function hydrationCalls(): string[] {
  return calls.filter((u) => u.includes('/conversation?conversation_id='))
}

function typeText(text: string) {
  const input = composer()
  const setter = Object.getOwnPropertyDescriptor(
    window.HTMLTextAreaElement.prototype,
    'value',
  )?.set
  act(() => {
    setter?.call(input, text)
    input.dispatchEvent(new window.Event('input', { bubbles: true }))
  })
}

beforeEach(() => {
  listFixture = []
  listFails = false
  localStorage.clear()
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

describe('TreeTalkSheet home-inline resolution', () => {
  it('resumes the most recent talk — a newer meeting is never resumed as a talk', async () => {
    listFixture = [
      meeting(MEETING_GUARDIAN, ['guardian'], 'guardian meeting preview'),
      talk(TALK_CHAMPION, ['champion'], 'champion preview'),
      talk(TALK_MENTOR, ['mentor'], 'mentor preview'),
    ]
    renderSheet({ seatKey: null, homeInline: true })
    await flush()
    // The resumed thread is the champion talk, hydrated in place.
    expect(hydrationCalls().some((u) => u.includes(TALK_CHAMPION))).toBe(true)
    expect(container.querySelector(`[data-conversation="${TALK_CHAMPION}"]`)).not.toBeNull()
    expect(container.textContent).toContain('thread talk-bbbb')
    // The meeting was never hydrated as a talk thread.
    expect(hydrationCalls().some((u) => u.includes(MEETING_GUARDIAN))).toBe(false)
    // The composer stands ready with no click: the conversation's
    // own first spoken seat is the addressee.
    expect(composer().getAttribute('aria-label')).toBe('Message champion')
    // The rediscovery list stays reachable (C2: never trapped).
    expect(
      Array.from(container.querySelectorAll('button')).some(
        (b) => (b.textContent ?? '').trim() === '← Conversations',
      ),
    ).toBe(true)
  })

  it('meetings only → a fresh thread seated with the entry seat, not the meeting', async () => {
    listFixture = [meeting(MEETING_GUARDIAN, ['guardian'], 'guardian meeting preview')]
    renderSheet({ seatKey: null, homeInline: true })
    await flush()
    const hyd = hydrationCalls()
    expect(hyd).toHaveLength(1)
    const id = new URL(hyd[0], 'http://x').searchParams.get('conversation_id') ?? ''
    expect(id).toMatch(/^talk-[0-9a-f]{32}$/)
    expect(hydrationCalls().some((u) => u.includes(MEETING_GUARDIAN))).toBe(false)
    // Seated with the entry seat: the composer stands ready.
    expect(composer().getAttribute('aria-label')).toBe('Message guardian')
  })

  it('empty list → a fresh thread, composer present', async () => {
    listFixture = []
    renderSheet({ seatKey: null, homeInline: true })
    await flush()
    const hyd = hydrationCalls()
    expect(hyd).toHaveLength(1)
    const id = new URL(hyd[0], 'http://x').searchParams.get('conversation_id') ?? ''
    expect(id).toMatch(/^talk-[0-9a-f]{32}$/)
    expect(composer()).toBeDefined()
    expect(container.querySelector('[aria-label="New conversation"]')).not.toBeNull()
  })

  it('failed lookup → the error state, never a fabricated thread', async () => {
    listFails = true
    renderSheet({ seatKey: null, homeInline: true })
    await flush()
    expect(container.textContent).toContain("Couldn't load your conversations.")
    expect(hydrationCalls()).toEqual([])
    expect(container.querySelector('textarea')).toBeNull()
  })

  it('without homeInline the same fixture still lands on the rediscovery list', async () => {
    listFixture = [
      talk(TALK_CHAMPION, ['champion'], 'champion preview'),
      talk(TALK_MENTOR, ['mentor'], 'mentor preview'),
    ]
    renderSheet({ seatKey: null })
    await flush()
    expect(container.textContent).toContain('champion preview')
    expect(container.textContent).toContain('Start new')
    // Nothing was opened: no chat hydration at all.
    expect(hydrationCalls()).toEqual([])
    expect(container.querySelector('textarea')).toBeNull()
  })
})

describe('LivingTreeView home composition', () => {
  /** App-shaped provider: the home you-node talk call mounts the
      real TreeTalkSheet with home resolution (as App's talk branch
      does); every other (node, item) is a stub. */
  function appLikeProvider(node: unknown, item: string, opts?: Record<string, unknown>) {
    const n = node as { kind: string }
    if (item === 'talk' && n.kind === 'you' && opts?.homeInline) {
      return React.createElement(TreeTalkSheet, {
        seatKey: null,
        homeInline: true,
        onOpenMeeting: opts?.onOpenMeeting as ((seat: string) => void) | undefined,
      })
    }
    return React.createElement('div', null, `stub-${item}`)
  }

  function renderTree() {
    navigations = []
    act(() => {
      root.render(
        React.createElement(LivingTreeView, {
          onNavigate: (view: string) => {
            navigations.push(view)
          },
          renderSheetContent: appLikeProvider,
          currentUserId: 'user-1',
        } as never),
      )
    })
  }

  it('the conversation stands below the tree at rest — composer present, a turn sends with no click', async () => {
    listFixture = [
      talk(TALK_CHAMPION, ['champion'], 'champion preview'),
      talk(TALK_MENTOR, ['mentor'], 'mentor preview'),
    ]
    renderTree()
    await flush()
    const scene = container.querySelector('.ltree-scene')
    const homeTalk = container.querySelector('.lhome-talk')
    if (!scene || !homeTalk) throw new Error('home composition not rendered')
    // Below the tree: the talk mount follows the scene in the column.
    expect(
      scene.compareDocumentPosition(homeTalk) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    // The resumed conversation is mounted inside it, composer ready.
    expect(homeTalk.querySelector(`[data-conversation="${TALK_CHAMPION}"]`)).not.toBeNull()
    expect(homeTalk.querySelector('textarea')).not.toBeNull()
    // Zero clicks: type and the turn goes to the resumed conversation.
    typeText('hello from home')
    const send = Array.from(homeTalk.querySelectorAll('button')).find(
      (b) => (b.textContent ?? '').trim() === 'Send',
    )
    if (!send) throw new Error('Send button not found')
    expect((send as HTMLButtonElement).disabled).toBe(false)
    await act(async () => {
      ;(send as HTMLButtonElement).click()
    })
    await flush()
    const turn = requests.find(
      (r) => r.method === 'POST' && r.url.includes('/conversation/turn'),
    )
    if (!turn) throw new Error('no turn was posted')
    const body = JSON.parse(turn.body ?? '{}') as Record<string, unknown>
    expect(body.conversation_id).toBe(TALK_CHAMPION)
    expect(body.archetype_id).toBe('champion')
    expect(container.textContent).toContain('home turn reply')
  })

  it('tapping a plaque reaches its place — the Living Palace navigation fires, no strand panel, no trunk fall-through (scroll2 fix; tap map 2026-12-11)', async () => {
    listFixture = [talk(TALK_CHAMPION, ['champion'], 'champion preview')]
    renderTree()
    await flush()
    // At rest: the home conversation stands below the scene and
    // no strand panel is open — the state the founder's plaque
    // taps never left.
    expect(container.querySelector('.lhome-talk')).not.toBeNull()
    expect(container.querySelector('.lnarr')).toBeNull()
    expect(calls.some((u) => u.includes('/conversation/strand/'))).toBe(false)
    // Tap the rotunda plaque's own hit rect (the on-device tap
    // target), not the group: the place's destination must fire.
    const rect = container.querySelector(
      'g.lplaque[data-plaque-for="agent-word"] rect.lplaque-hit',
    )
    if (!rect) throw new Error('rotunda plaque hit rect not found')
    act(() => {
      rect.dispatchEvent(new window.MouseEvent('click', { bubbles: true }))
    })
    await flush()
    // The tap-map ruling (2026-12-11): the plaque opens its
    // place's interface — the Guardian's Living Palace — through
    // the shell navigation this render records. The strand panel
    // the plaque used to open (the scroll2-era destination) no
    // longer fires from the painting, and the tap never falls
    // through to the world/trunk conversation: no strand
    // conversation was fetched. (The shell owns the view swap
    // itself; the resting talk's unmount on navigation is the
    // shell's act, outside this harness.)
    expect(navigations).toContain('living_palace')
    expect(calls.some((u) => u.includes('/conversation/strand/'))).toBe(false)
  })

  it('opening a sheet unmounts the inline talk — the mounts never coexist', async () => {
    listFixture = [talk(TALK_CHAMPION, ['champion'], 'champion preview')]
    renderTree()
    await flush()
    expect(container.querySelector('.lhome-talk')).not.toBeNull()
    // Tap the YOU medallion: the sheet opens, the inline mount goes.
    const you = container.querySelector('g.lnode[data-node-id="you"]')
    if (!you) throw new Error('you node not found')
    act(() => {
      const el = you as unknown as { click?: () => void }
      if (typeof el.click === 'function') el.click()
      else you.dispatchEvent(new window.MouseEvent('click', { bubbles: true }))
    })
    await flush()
    expect(container.querySelector('[role="dialog"]')).not.toBeNull()
    expect(container.querySelector('.lhome-talk')).toBeNull()
  })
})
