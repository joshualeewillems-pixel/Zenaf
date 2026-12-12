// @vitest-environment jsdom
/**
 * Living Tree navigation correction at component level (T2/T5/T6/T7
 * + C1/C2 wiring): seat taps open the conversation directly (no menu
 * interstitial), the compact head carries the "Other actions" menu,
 * the invitation shortcut fires an override + navigation nonce, the
 * you-node keeps its Talk entry and menu-back, and a long press opens
 * no menu.
 *
 * The sheet content is a stub provider (not the real TreeTalkSheet):
 * it records every (node, item, opts) call and renders a stub chat
 * that reports a fixed conversation id back through onChatIdChange.
 * The App-side key remount on nonce bump is covered by
 * TreeTalkSheet.test.ts (fresh mount consumes the new override).
 *
 * Sheet header (2026-11-12): the seat talk sheet's chrome header
 * carries the seat's identity row (Other actions, emblem, name/tag)
 * where the fellowship title used to sit, with Viability at the top
 * right (label + value only — the "training comes first" caption is
 * gone); the identity row's display name and emblem are the
 * full-character openers, its tag the personal name once the seat is
 * opened (role name until then); the body head keeps the quote and
 * the meeting door.
 *
 * Sheet stand-in handover (the seat whose tap opens its talk sheet
 * for the sheet-behaviour tests below): the Champion carried them
 * until 2026-11-24 (his tap landed on the Campaign Board), the
 * Mentor until 2026-11-30 (his tap landed on the Garden), the
 * Ambassador later that day — until his tap landed on the Workshop
 * and EVERY seat had a home surface. The founder's tap-map ruling
 * (2026-12-11) then changed the scene's map: a seat's LOGO opens
 * its conversation again, and the home surfaces are reached
 * through the places' structures and plaques. The setup below
 * still holds the Ambassador world-less (his SEAT_HOME_NAV entry
 * removed per test, restored after) — his logo tap reaches the
 * sheet either way, and the place-routing tests can tell the
 * logo's conversation apart from a home-surface landing.
 *
 * No JSX (vitest includes *.test.ts only): createElement throughout.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { buildSeatHeaderMenu, LivingTreeView, SEAT_HOME_NAV, seatHeadTag } from './LivingTree'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

function ok(payload: unknown) {
  return { ok: true, status: 200, json: async () => payload } as Response
}

const TALK_A = 'talk-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
const TALK_B = 'talk-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'

type ProviderCall = {
  nodeKind: string
  seatKey?: string
  item: string
  opts: Record<string, unknown>
}

let container: HTMLDivElement
let root: Root
let providerCalls: ProviderCall[]
let stubReportId: string | null
/** Extra keystone-attention markers merged into the fetch stub's
    payload (e.g. a seat whose first meeting is still to begin). */
let extraMarkers: Record<string, unknown> = {}
let navigations: string[]

/** The Ambassador's home-surface entry, captured at module load.
    The sheet tests hold him world-less (see the header note): his
    entry is deleted before each test and restored after, so a tap
    on his node takes the tap handler's talk-sheet fallback — the
    production door for a seat without a home surface. */
const AMBASSADOR_HOME = SEAT_HOME_NAV['ambassador']

function StubChat({
  reportId,
  onChatIdChange,
}: {
  reportId: string | null
  onChatIdChange?: (id: string | null) => void
}) {
  React.useEffect(() => {
    onChatIdChange?.(reportId)
  }, [reportId, onChatIdChange])
  return React.createElement('div', null, 'stub chat')
}

function stubProvider(node: unknown, item: string, opts?: Record<string, unknown>) {
  const n = node as { kind: string; seatKey?: string }
  providerCalls.push({ nodeKind: n.kind, seatKey: n.seatKey, item, opts: opts ?? {} })
  if (item === 'talk' && n.kind === 'seat') {
    return React.createElement(StubChat, {
      reportId: stubReportId,
      onChatIdChange: opts?.onChatIdChange as ((id: string | null) => void) | undefined,
    })
  }
  return React.createElement('div', null, `stub-${item}`)
}

function installFetch() {
  const fetchMock = vi.fn((url: string) => {
    if (url.includes('/council/archetypes/status')) {
      // Empty list: the honest seed fallback renders (7 seats).
      return Promise.resolve(ok({ archetypes: [] }))
    }
    if (url.includes('/vision-execution/keystone-attention')) {
      return Promise.resolve(
        ok({
          seeded: true,
          markers: {
            ambassador: {
              attention: false,
              reason: null,
              invitation_count: 1,
              invitation_conversation_ids: [TALK_A],
            },
            ...extraMarkers,
          },
        }),
      )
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

function renderTree() {
  act(() => {
    root.render(
      React.createElement(LivingTreeView, {
        onNavigate: (view: string) => {
          navigations.push(view)
        },
        renderSheetContent: stubProvider,
        currentUserId: 'user-1',
      } as never),
    )
  })
}

/**
 * Living Sky (Increment 1, port plan §9): the painted hit groups
 * carry no initials text, so the finder resolves the initials the
 * call sites use to the medallion's production datum id. This switch
 * is the only edit in this file — every behavioural assertion below
 * is unmodified.
 */
const NODE_ID_BY_INITIALS: Record<string, string> = {
  ME: 'arch-mentor',
  CH: 'arch-champion',
  GU: 'arch-guardian',
  MA: 'arch-maverick',
  AM: 'arch-ambassador',
  CO: 'arch-conductor',
  SK: 'arch-skeptic',
  YOU: 'you',
}

function nodeByInitials(initials: string): Element {
  const id = NODE_ID_BY_INITIALS[initials]
  const found = id
    ? container.querySelector(`g.lnode[data-node-id="${id}"]`)
    : null
  if (!found) throw new Error(`tree node "${initials}" not found`)
  return found
}

function clickNode(initials: string) {
  const el = nodeByInitials(initials) as unknown as { click?: () => void }
  act(() => {
    if (typeof el.click === 'function') el.click()
    else nodeByInitials(initials).dispatchEvent(new window.MouseEvent('click', { bubbles: true }))
  })
}

/** Dispatches a click on a scene element by selector (the tap-map
 *  tests tap plaques, structures and place logos directly). */
async function tapScene(selector: string) {
  const el = container.querySelector(selector)
  if (!el) throw new Error(`scene element "${selector}" not found`)
  act(() => {
    el.dispatchEvent(new window.MouseEvent('click', { bubbles: true }))
  })
  await flush()
}

async function click(el: Element) {
  await act(async () => {
    ;(el as HTMLElement).click()
  })
  await flush()
}

function buttonByLabel(label: string): HTMLButtonElement {
  const btn = Array.from(container.querySelectorAll('button')).find(
    (b) => b.getAttribute('aria-label') === label,
  )
  if (!btn) throw new Error(`button with aria-label "${label}" not found`)
  return btn as HTMLButtonElement
}

function rowByTitle(title: string): HTMLButtonElement {
  const btn = Array.from(container.querySelectorAll('button.lrow')).find(
    (b) => b.querySelector('.lrow-t')?.textContent === title,
  )
  if (!btn) throw new Error(`menu row "${title}" not found`)
  return btn as HTMLButtonElement
}

function dialog(): Element | null {
  return container.querySelector('[role="dialog"]')
}

function talkCalls(seatKey?: string): ProviderCall[] {
  return providerCalls.filter(
    (c) => c.item === 'talk' && (seatKey === undefined || c.seatKey === seatKey),
  )
}

beforeEach(() => {
  providerCalls = []
  navigations = []
  stubReportId = TALK_B
  extraMarkers = {}
  // The Ambassador stands in as a seat without a home surface (see
  // the header's handover note); restored in afterEach.
  delete SEAT_HOME_NAV['ambassador']
  installFetch()
  ;(window.Element.prototype as unknown as { scrollIntoView: () => void }).scrollIntoView =
    () => {}
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
})

afterEach(() => {
  if (AMBASSADOR_HOME) SEAT_HOME_NAV['ambassador'] = AMBASSADOR_HOME
  act(() => root.unmount())
  container.remove()
  vi.unstubAllGlobals()
})

describe('direct seat tap (T2)', () => {
  it('a seat tap opens its conversation directly: no menu, head + Other actions present', async () => {
    // The ambassador stands in for a seat whose tap opens its talk
    // sheet: the setup holds him world-less (his Workshop home
    // surface exists — its nav entry is removed per test), so his
    // tap takes the fallback every world-less seat takes.
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    expect(dialog()).not.toBeNull()
    // The fellowship chrome title is gone from the seat talk sheet
    // (founder, 2026-11-12 header cleanup) — the seat is identified
    // by its identity row in the header instead.
    expect(dialog()?.textContent).not.toContain('The Crane')
    // The compact head's Other actions button is always visible.
    expect(buttonByLabel('Other actions')).toBeDefined()
    // Direct navigation: the provider was called for 'talk' (the menu
    // path never calls the provider), and the old Talk menu copy is gone.
    expect(talkCalls('ambassador').length).toBeGreaterThan(0)
    expect(dialog()?.textContent).not.toContain('Meet the seat, then talk it through.')
  })

  it('a long press opens no menu and the following tap navigates exactly once to the conversation', async () => {
    renderTree()
    await flush()
    const node = nodeByInitials('AM')
    // 600ms-style hold, then a longer hold: mousedown + mouseup with
    // no click must never open anything (no long-press handler exists).
    act(() => {
      node.dispatchEvent(new window.MouseEvent('mousedown', { bubbles: true }))
    })
    await flush()
    expect(dialog()).toBeNull()
    act(() => {
      node.dispatchEvent(new window.MouseEvent('mouseup', { bubbles: true }))
    })
    await flush()
    expect(dialog()).toBeNull()
    expect(talkCalls('ambassador')).toHaveLength(0)
    clickNode('AM')
    await flush()
    expect(dialog()).not.toBeNull()
    expect(talkCalls('ambassador').length).toBeGreaterThan(0)
  })
})

describe('seat home surfaces (founder, 2026-11-24; tap map re-ruled 2026-12-11)', () => {
  it('tapping the Champion’s LOGO opens his conversation — the board is reached through his place', async () => {
    renderTree()
    await flush()
    clickNode('CH')
    await flush()
    // Tap map (2026-12-11): logos open conversations only. The
    // Campaign Board landing moved to the strategy board's
    // structure and plaque (see the tap-map suite below).
    expect(navigations).not.toContain('campaign_board')
    expect(dialog()).not.toBeNull()
    expect(talkCalls('champion').length).toBeGreaterThan(0)
  })

  it('tapping the Maverick’s LOGO opens their conversation, not the Scroll', async () => {
    renderTree()
    await flush()
    clickNode('MA')
    await flush()
    expect(navigations).not.toContain('jynx_scroll')
    expect(dialog()).not.toBeNull()
    expect(talkCalls('maverick').length).toBeGreaterThan(0)
  })

  it('a seat without a home surface still opens its talk sheet on tap', async () => {
    // A seat without a home surface still opens its talk sheet on
    // tap, as every seat's did before the worlds were built: the
    // ambassador stands in for one (the setup removes his Workshop
    // entry per test; every seat has a world now).
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    expect(navigations).not.toContain('campaign_board')
    expect(dialog()).not.toBeNull()
    expect(talkCalls('ambassador').length).toBeGreaterThan(0)
  })
})

describe('the landing scroll’s tap map (founder ruling, 2026-12-11)', () => {
  it('the strategy board’s structure lands on the Campaign Board — no talk sheet', async () => {
    renderTree()
    await flush()
    await tapScene('g.lstructure[data-structure-for="agent-number"] rect.lstructure-hit')
    expect(navigations).toContain('campaign_board')
    expect(dialog()).toBeNull()
    expect(talkCalls('champion')).toHaveLength(0)
  })

  it('the rotunda’s structure lands on the Living Palace', async () => {
    renderTree()
    await flush()
    await tapScene('g.lstructure[data-structure-for="agent-word"] rect.lstructure-hit')
    expect(navigations).toContain('living_palace')
    expect(dialog()).toBeNull()
    expect(talkCalls('guardian')).toHaveLength(0)
  })

  it('the security plaque lands on the Living Palace — not the strand roots panel', async () => {
    renderTree()
    await flush()
    await tapScene('g.lplaque[data-plaque-for="agent-word"] rect.lplaque-hit')
    expect(navigations).toContain('living_palace')
    expect(dialog()).toBeNull()
    // The strand Conductor panel never opens: no strand panel
    // state is visible in the narrative area.
    expect(container.textContent).not.toContain('with the Conductor')
  })

  it('the well’s bottom-line logo opens the Conductor’s conversation', async () => {
    renderTree()
    await flush()
    await tapScene('g.lnode[data-node-id="agent-image"]')
    expect(navigations).not.toContain('aria_atelier')
    expect(dialog()).not.toBeNull()
    expect(talkCalls('conductor').length).toBeGreaterThan(0)
  })

  it('the tea table’s structure lands on the Ambassador’s interface when he has one', async () => {
    // The setup holds the Ambassador world-less; restore his home
    // surface for this test so the structure tap can land on it.
    if (AMBASSADOR_HOME) SEAT_HOME_NAV['ambassador'] = AMBASSADOR_HOME
    renderTree()
    await flush()
    await tapScene('g.lstructure[data-structure-for="agent-sound"] rect.lstructure-hit')
    expect(navigations).toContain('lucian_workshop')
    expect(dialog()).toBeNull()
  })
})

describe('compact-head menu (T6 + C1/C2)', () => {
  it('the head menu lists Today/Review/Upload, no Talk, and routes a sheet item', async () => {
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    await click(buttonByLabel('Other actions'))
    expect(rowByTitle('Today')).toBeDefined()
    expect(rowByTitle('Review')).toBeDefined()
    expect(rowByTitle('Upload')).toBeDefined()
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'Talk',
      ),
    ).toBe(false)
    await click(rowByTitle('Today'))
    expect(providerCalls.some((c) => c.item === 'today' && c.seatKey === 'ambassador')).toBe(true)
    // Seat sheets have no menu-back: X is the only way back to the Tree.
    expect(
      Array.from(container.querySelectorAll('button')).some(
        (b) => b.getAttribute('aria-label') === 'Back to menu',
      ),
    ).toBe(false)
  })

  it('the mentor’s logo opens his conversation (tap map, 2026-12-11)', async () => {
    renderTree()
    await flush()
    clickNode('ME')
    await flush()
    // Until 2026-12-11 this tap landed on the Garden (the
    // 2026-11-24 seat landing). The tap-map ruling moved the
    // interface landing to his place: the bamboo grove's structure
    // and plaque. His head menu's composition — The Garden, Vision
    // map, Vision (tables) — is unchanged and covered in
    // livingTreeHeaderMenu.test.ts.
    expect(navigations).not.toContain('rumi_garden')
    expect(dialog()).not.toBeNull()
    expect(talkCalls('mentor').length).toBeGreaterThan(0)
  })

  it('the skeptic’s logo opens her conversation (tap map, 2026-12-11)', async () => {
    renderTree()
    await flush()
    clickNode('SK')
    await flush()
    // The Bench landing moved to the bonsai bench's structure and
    // plaque. Her head menu's composition — The Bench, Signal
    // review — is unchanged and covered in
    // livingTreeHeaderMenu.test.ts.
    expect(navigations).not.toContain('bench')
    expect(dialog()).not.toBeNull()
    expect(talkCalls('skeptic').length).toBeGreaterThan(0)
  })

  it('the conductor’s logo opens her conversation (tap map, 2026-12-11)', async () => {
    renderTree()
    await flush()
    clickNode('CO')
    await flush()
    // The Atelier landing moved to the well's structure and
    // plaque. Her head menu's composition — Workspace Organizer,
    // The Atelier — is unchanged and covered in
    // livingTreeHeaderMenu.test.ts.
    expect(navigations).not.toContain('aria_atelier')
    expect(dialog()).not.toBeNull()
    expect(talkCalls('conductor').length).toBeGreaterThan(0)
  })

  it('the well tap lands on the Atelier even while her first meeting is still to begin (founder ruling, 2026-11-24, carried by the 2026-12-11 tap map)', async () => {
    // An 'intro' marker is the fresh-tree invitation — her sheet head
    // would carry the Begin door. The 2026-11-24 ruling (a pending
    // first meeting does not preempt the interface landing) now
    // rides the place's targets: the well opens the Atelier.
    extraMarkers = {
      conductor: {
        attention: true,
        reason: 'intro',
        invitation_count: 0,
        invitation_conversation_ids: [],
      },
    }
    renderTree()
    await flush()
    await tapScene('g.lstructure[data-structure-for="agent-image"] rect.lstructure-hit')
    expect(navigations).toContain('aria_atelier')
    expect(dialog()).toBeNull()
    expect(talkCalls('conductor')).toHaveLength(0)
  })

  it('the invitation shortcut fires an override + nonce bump (C1) from an open conversation', async () => {
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    // Stub chat reports TALK_B as the open conversation; the
    // ambassador invitation lives in TALK_A, so the shortcut must show.
    await click(buttonByLabel('Other actions'))
    await click(rowByTitle('View invitation in another conversation'))
    const shortcutCalls = providerCalls.filter(
      (c) =>
        c.item === 'talk' &&
        c.seatKey === 'ambassador' &&
        (c.opts.conversationOverride as { conversationId?: string } | undefined)?.conversationId ===
          TALK_A,
    )
    expect(shortcutCalls.length).toBeGreaterThan(0)
    expect(shortcutCalls.some((c) => typeof c.opts.navNonce === 'number' && (c.opts.navNonce as number) > 0)).toBe(true)
  })

  it('the shortcut hides when the invitation target IS the open conversation (C2 visibility)', async () => {
    stubReportId = TALK_A
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    await click(buttonByLabel('Other actions'))
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'View invitation in another conversation',
      ),
    ).toBe(false)
  })
})

describe('you-node directory (Section A)', () => {
  function groupHead(verb: string): HTMLButtonElement {
    const btn = Array.from(container.querySelectorAll('button.ldir-head')).find((b) =>
      (b.textContent ?? '').includes(verb),
    )
    if (!btn) throw new Error(`directory group header "${verb}" not found`)
    return btn as HTMLButtonElement
  }

  function chip(label: string): HTMLButtonElement {
    const btn = Array.from(container.querySelectorAll('button.ldir-chip')).find(
      (b) => b.textContent === label,
    )
    if (!btn) throw new Error(`scoped chip "${label}" not found`)
    return btn as HTMLButtonElement
  }

  function backButton(): Element {
    const back = Array.from(container.querySelectorAll('button')).find(
      (b) => b.getAttribute('aria-label') === 'Back to menu',
    )
    if (!back) throw new Error('Back to menu button not found')
    return back
  }

  it('the you-node keeps its Talk entry and its menu-back', async () => {
    renderTree()
    await flush()
    clickNode('YOU')
    await flush()
    expect(dialog()).not.toBeNull()
    // Menu first: the sheet's menu never calls the provider. The
    // only calls on record are the home view's inline talk mount
    // (founder, 2026-11-29 — the conversation standing below the
    // tree), which happens at rest, before any sheet opens.
    expect(providerCalls.every((c) => c.opts.homeInline === true)).toBe(true)
    expect(container.textContent).toContain('Think something through with your whole council.')
    const talkRow = Array.from(container.querySelectorAll('button.lrow')).find(
      (b) => b.querySelector('.lrow-t')?.textContent === 'Talk',
    )
    if (!talkRow) throw new Error('you-node Talk row not found')
    const sheetTalkBefore = providerCalls.filter(
      (c) => c.item === 'talk' && !c.opts.homeInline,
    ).length
    await click(talkRow)
    expect(
      providerCalls.filter((c) => c.item === 'talk' && !c.opts.homeInline).length,
    ).toBeGreaterThan(sheetTalkBefore)
    await click(backButton())
    expect(container.textContent).toContain('Think something through with your whole council.')
  })

  it('the seven groups start collapsed under their seat headers', async () => {
    renderTree()
    await flush()
    clickNode('YOU')
    await flush()
    for (const verb of ['Cultivate', 'Act', 'Protect', 'Create', 'Connect', 'Organize', 'Examine']) {
      expect(groupHead(verb)).toBeDefined()
    }
    // Collapsed: no group rows and no scoped chips are rendered yet.
    expect(container.querySelectorAll('button.ldir-chip')).toHaveLength(0)
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'Vision map',
      ),
    ).toBe(false)
    // Expanding one group shows its strip and rows; the accordion is
    // single-open, so expanding another closes the first.
    await click(groupHead('Cultivate'))
    expect(container.querySelectorAll('button.ldir-chip')).toHaveLength(3)
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'Vision map',
      ),
    ).toBe(true)
    await click(groupHead('Examine'))
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'Vision map',
      ),
    ).toBe(false)
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'Signal review',
      ),
    ).toBe(true)
  })

  it('a scoped chip mounts the seat’s Today inside the YOU sheet; menu-back returns to the same group with the scope cleared', async () => {
    renderTree()
    await flush()
    clickNode('YOU')
    await flush()
    await click(groupHead('Cultivate'))
    await click(chip('Today'))
    // The provider received a seat node for the mentor — the scoped
    // mount — while the sheet itself stayed open on the you-node.
    expect(
      providerCalls.some(
        (c) => c.item === 'today' && c.nodeKind === 'seat' && c.seatKey === 'mentor',
      ),
    ).toBe(true)
    expect(dialog()).not.toBeNull()
    await click(backButton())
    // Back lands on the directory with the group still expanded…
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'Vision map',
      ),
    ).toBe(true)
    // …and the scope is cleared: the universal Today row now mounts
    // the unscoped (you-node) Today.
    providerCalls = []
    await click(rowByTitle('Today'))
    expect(providerCalls.some((c) => c.item === 'today' && c.nodeKind === 'you')).toBe(true)
  })

  it('a group nav row navigates the shell and closes the sheet', async () => {
    renderTree()
    await flush()
    clickNode('YOU')
    await flush()
    await click(groupHead('Cultivate'))
    await click(rowByTitle('Vision map'))
    expect(navigations).toContain('vision_map')
    expect(dialog()).toBeNull()
  })

  it('the Mint row mounts through the provider’s maverick branch', async () => {
    renderTree()
    await flush()
    clickNode('YOU')
    await flush()
    await click(groupHead('Create'))
    await click(rowByTitle('Mint'))
    expect(
      providerCalls.some(
        (c) => c.item === 'mint' && c.nodeKind === 'seat' && c.seatKey === 'maverick',
      ),
    ).toBe(true)
  })

  it('Projects mounts in-sheet on the you-node (unscoped)', async () => {
    renderTree()
    await flush()
    clickNode('YOU')
    await flush()
    await click(groupHead('Act'))
    await click(rowByTitle('Projects'))
    expect(providerCalls.some((c) => c.item === 'projects' && c.nodeKind === 'you')).toBe(true)
  })
})

describe('sheet header actions (2026-11-12)', () => {
  it('the seat header carries Viability at the top right and no Full character link', async () => {
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    const dlg = dialog()
    expect(dlg).not.toBeNull()
    const head = dlg?.querySelector('.nsh-head')
    const kids = Array.from(head?.children ?? []).map((c) => (c as Element).className)
    const actionsIdx = kids.indexOf('nsh-actions')
    const closeIdx = kids.indexOf('nsh-close')
    expect(actionsIdx).toBeGreaterThan(-1)
    expect(closeIdx).toBeGreaterThan(-1)
    // Actions sit between the titles and the close control.
    expect(actionsIdx).toBeGreaterThan(kids.indexOf('nsh-titles'))
    expect(actionsIdx).toBeLessThan(closeIdx)
    const actions = dlg?.querySelector('.nsh-actions')
    expect(actions?.textContent).toContain('Viability')
    // Seed fallback: 0%, same value as before. The "training comes
    // first" caption was removed (founder, 2026-11-12 header cleanup).
    expect(actions?.textContent).toContain('0%')
    expect(actions?.textContent).not.toContain('training comes first')
    // Exactly one Viability, and no Full character control anywhere in
    // the sheet — the display name is the opener now.
    expect((dlg?.textContent?.match(/Viability/g) ?? []).length).toBe(1)
    expect(
      Array.from(dlg?.querySelectorAll('button') ?? []).some((b) =>
        ['Full character →', 'Hide full character ↑'].includes((b.textContent ?? '').trim()),
      ),
    ).toBe(false)
  })

  it('the display name opens the full character sheet', async () => {
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    const btn = Array.from(dialog()?.querySelectorAll('button') ?? []).find(
      (b) => (b.textContent ?? '').trim() === 'Ambassador',
    )
    if (!btn) throw new Error('display-name button not found')
    expect(btn.getAttribute('aria-expanded')).toBe('false')
    await click(btn)
    expect(btn.getAttribute('aria-expanded')).toBe('true')
    // The expanded character body renders (Marketplace section).
    expect(dialog()?.textContent).toContain('Marketplace')
    // Tapping the name again collapses it.
    await click(btn)
    expect(btn.getAttribute('aria-expanded')).toBe('false')
    expect(dialog()?.textContent).not.toContain('Marketplace')
  })

  it('the tag shows the role name until the seat is opened', async () => {
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    // Seed fallback: unopened (face_revealed false, avatar_unlocked
    // false) — the tag is the role name, not SEED and not a name.
    const tag = dialog()?.querySelector('.lavatar-head .ltag')
    expect(tag?.textContent).toBe('AMBASSADOR')
  })

  it('Other actions sits left of the avatar in the compact head', async () => {
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    const head = dialog()?.querySelector('.lavatar-head')
    expect(head).not.toBeNull()
    const first = head?.firstElementChild as Element | null
    expect(first?.getAttribute('aria-label')).toBe('Other actions')
    expect(first?.textContent).toContain('···')
    // The moved button still opens the menu.
    await click(buttonByLabel('Other actions'))
    expect(rowByTitle('Today')).toBeDefined()
  })
})

describe('maverick mint (2026-11-12)', () => {
  it('buildSeatHeaderMenu gives Mint to the Maverick only, after Upload — and the Scroll doorway after it', () => {
    const maverick = buildSeatHeaderMenu({
      seatKey: 'maverick',
      invitationCount: 0,
      currentChatId: null,
    })
    // 2026-11-24: the Maverick's home surface joined the menu as a
    // nav item (the Scroll); Mint's sheet item is unchanged.
    expect(maverick.map((m) => m.title)).toEqual(['Today', 'Review', 'Upload', 'Mint', 'The Scroll'])
    const mint = maverick.find((m) => m.title === 'Mint')
    expect(mint?.kind).toBe('sheet')
    if (mint?.kind === 'sheet') expect(mint.id).toBe('mint')
    const scroll = maverick.find((m) => m.title === 'The Scroll')
    expect(scroll?.kind).toBe('nav')
    if (scroll?.kind === 'nav') expect(scroll.nav).toBe('jynx_scroll')
    for (const seat of ['mentor', 'champion', 'guardian', 'ambassador', 'conductor', 'skeptic']) {
      const items = buildSeatHeaderMenu({
        seatKey: seat,
        invitationCount: 0,
        currentChatId: null,
      })
      expect(items.some((m) => m.title === 'Mint')).toBe(false)
    }
  })

  it('tapping the Maverick’s logo opens the talk sheet again — Mint row in its menu (tap map, 2026-12-11)', async () => {
    // From 2026-11-24 to 2026-12-11 the Maverick's tap landed on
    // the Scroll and the sheet never opened. The tap-map ruling
    // restored the logo → conversation map: the sheet opens, and
    // its Other actions menu carries the Mint row (the header-menu
    // model itself is unchanged — test above). The Scroll is now
    // reached through the scroll stall's structure and plaque.
    renderTree()
    await flush()
    clickNode('MA')
    await flush()
    expect(navigations).not.toContain('jynx_scroll')
    expect(dialog()).not.toBeNull()
    expect(talkCalls('maverick').length).toBeGreaterThan(0)
    await click(buttonByLabel('Other actions'))
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'Mint',
      ),
    ).toBe(true)
  })

  it('other seats show no Mint row', async () => {
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    await click(buttonByLabel('Other actions'))
    expect(
      Array.from(container.querySelectorAll('button.lrow')).some(
        (b) => b.querySelector('.lrow-t')?.textContent === 'Mint',
      ),
    ).toBe(false)
  })
})

describe('seat head tag (personal name once opened, 2026-11-12)', () => {
  it('unopened seats show the role name; opened seats show the personal name', () => {
    const unopened = { avatar_url: null, avatar_unlocked: false, face_revealed: false }
    expect(seatHeadTag({ ...unopened, id: 'mentor' })).toBe('MENTOR')
    expect(seatHeadTag({ ...unopened, id: 'ambassador' })).toBe('AMBASSADOR')
    expect(seatHeadTag({ ...unopened, id: 'skeptic' })).toBe('SKEPTIC')
    expect(seatHeadTag({ ...unopened, id: 'maverick' })).toBe('MAVERICK')
    const opened = { avatar_url: null, avatar_unlocked: false, face_revealed: true }
    expect(seatHeadTag({ ...opened, id: 'mentor' })).toBe('Rumi')
    expect(seatHeadTag({ ...opened, id: 'champion' })).toBe('Valen')
    expect(seatHeadTag({ ...opened, id: 'guardian' })).toBe('Maeve')
    expect(seatHeadTag({ ...opened, id: 'ambassador' })).toBe('Lucian')
    expect(seatHeadTag({ ...opened, id: 'conductor' })).toBe('Aria')
    expect(seatHeadTag({ ...opened, id: 'skeptic' })).toBe('Severine')
    expect(seatHeadTag({ ...opened, id: 'maverick' })).toBe('Jynx')
    // Older payloads without face_revealed fall back to the depth door.
    expect(
      seatHeadTag({ id: 'maverick', avatar_url: null, avatar_unlocked: true }),
    ).toBe('Jynx')
  })
})

describe('seat-aimed upload from the full profile (2026-11-12)', () => {
  it('the profile Upload link opens the sheet upload item for that seat', async () => {
    renderTree()
    await flush()
    clickNode('AM')
    await flush()
    // Open the full character via the display name (seed fallback:
    // depth 0, so the profile's Upload link renders).
    const nameBtn = Array.from(dialog()?.querySelectorAll('button') ?? []).find(
      (b) => (b.textContent ?? '').trim() === 'Ambassador',
    )
    if (!nameBtn) throw new Error('display-name button not found')
    await click(nameBtn)
    const uploadBtn = Array.from(dialog()?.querySelectorAll('button') ?? []).find(
      (b) => (b.textContent ?? '').trim() === 'Upload source materials to begin training ›',
    )
    if (!uploadBtn) throw new Error('profile Upload button not found')
    await click(uploadBtn)
    expect(providerCalls.some((c) => c.item === 'upload' && c.seatKey === 'ambassador')).toBe(true)
    expect(navigations).not.toContain('agent_intake')
  })
})
