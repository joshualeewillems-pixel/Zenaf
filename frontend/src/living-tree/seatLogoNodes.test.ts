// @vitest-environment jsdom
/**
 * Seat logos + you-node photo on the Living Tree (2026-11-12 founder
 * refinements): a met seat's node shows its logo instead of its letters,
 * an unmet seat keeps its letters, and the center you-node wears the
 * user's profile photo (the same avatar_data_url the header uses) instead
 * of the "YOU" text — falling back to the letters when no photo is set.
 * (The "YOU · TAP FOR OPTIONS" pill under the node and the footer text
 * were removed by the founder later the same day — strandLogoNodes.test.ts
 * covers those removals and the strand logos that landed with them.)
 *
 * RE-SCOPED for the Living Sky (2026-11-16, port plan §9; founder
 * ruling 2026-11-16 08:53 PT): the painted scene replaces the
 * computational nodes. The painted emblems are the seats' symbolic
 * identities — always visible in the painting — so the
 * logo-vs-initials rule LEAVES the tree surface (it still governs
 * faces and panels inside the sheets, untouched). What survives on
 * this surface, and what this file now asserts, is the YOU-photo
 * overlay contract: the photo renders over the painted YOU disc when
 * `userAvatarUrl` is set, and is absent otherwise (the painting's own
 * YOU is the fallback — there are no DOM letters anymore). The
 * retired assertions (met-seat logo hrefs, unmet-seat initials, the
 * YOU-letters fallback) tested presentation the founder's ruling
 * replaced; they are retired here, not re-expressed.
 *
 * BOTTOM LINE (2026-12-10, founder ruling): the seven place nodes
 * moved to a line across the bottom of the scene and their strand
 * logos render in the overlay there — so the no-photo case below
 * now expects exactly those seven logo images and no YOU image.
 *
 * LIVE-EXPRESSION FIX (2026-12-11, founder's dawn screenshot): the
 * re-scope above rested on a premise the founder's painting
 * falsified — it carries NO seat emblems in its canopy, so the arc
 * rendered nothing at all live. The overlay carries the seats'
 * marks again, under the tree's original law: a met seat shows
 * its logo (resolveSeatLogo, passed in by the view), an unmet
 * seat keeps its initials in its disc. The assertions below now
 * pin that contract alongside the YOU-photo one: the fixture's
 * mentor is revealed (logo), its champion is not (initials).
 *
 * No JSX (vitest includes *.test.ts only): createElement throughout.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { LivingTreeView } from './LivingTree'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

function ok(payload: unknown) {
  return { ok: true, status: 200, json: async () => payload } as Response
}

const YOU_PHOTO = 'https://example.com/you.jpg'

function seat(partial: Record<string, unknown>) {
  return {
    id: 'mentor',
    display_name: 'Mentor',
    strand_weights: { self: 0.5, word: 0.5 },
    depth: 40,
    band: 'developing',
    prompt_frame: 'The long view.',
    twigs: [],
    is_skeptic: false,
    avatar_url: null,
    avatar_unlocked: false,
    avatar_signals_to_unlock: 10,
    face_revealed: false,
    ...partial,
  }
}

let container: HTMLDivElement
let root: Root

function installFetch() {
  const fetchMock = vi.fn((url: string) => {
    if (url.includes('/council/archetypes/status')) {
      return Promise.resolve(
        ok({
          archetypes: [
            seat({ face_revealed: true }),
            seat({
              id: 'champion',
              display_name: 'Champion',
              strand_weights: { body: 1 },
              depth: 0,
              band: 'not yet trained',
              prompt_frame: 'Courage, action.',
              face_revealed: false,
            }),
          ],
        }),
      )
    }
    if (url.includes('/vision-execution/keystone-attention')) {
      return Promise.resolve(ok({ seeded: true, markers: {} }))
    }
    return Promise.resolve(ok({}))
  })
  vi.stubGlobal('fetch', fetchMock)
}

/**
 * The archetype fetch resolves through a promise chain; a microtask-only
 * flush does not let it land in this environment (the fallback stays),
 * and a bare timer wait is flaky — the chain needs both: ticks to drive
 * the promise chain, then a timer for React to commit the update.
 */
async function flush() {
  for (let i = 0; i < 8; i++) {
    await act(async () => {})
  }
  await act(async () => {
    await new Promise((r) => setTimeout(r, 200))
  })
}

function renderTree(userAvatarUrl?: string) {
  act(() => {
    root.render(
      React.createElement(LivingTreeView, {
        onNavigate: () => {},
        currentUserId: 'user-1',
        ...(userAvatarUrl ? { userAvatarUrl } : {}),
      } as never),
    )
  })
}

/** The hrefs of every <image> inside a hit group. The overlay's
 *  images are the YOU photo, the seven place nodes' strand logos
 *  (bottom-line ruling, 2026-12-10) and — since the live-expression
 *  fix of 2026-12-11 — each met seat's logo. */
function nodeImageHrefs(): string[] {
  return Array.from(container.querySelectorAll('g.lnode image')).map(
    (el) => el.getAttribute('href') ?? '',
  )
}

function youGroup(): Element {
  const g = container.querySelector('g.lnode[data-node-id="you"]')
  if (!g) throw new Error('you hit group not found')
  return g
}

function nodeGroup(id: string): Element {
  const g = container.querySelector(`g.lnode[data-node-id="${id}"]`)
  if (!g) throw new Error(`hit group ${id} not found`)
  return g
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

describe('the YOU-photo overlay on the painted scene', () => {
  it('the you hit group wears the profile photo when one is set', async () => {
    renderTree(YOU_PHOTO)
    await flush()
    const img = youGroup().querySelector('image')
    expect(img?.getAttribute('href')).toBe(YOU_PHOTO)
    // The seats' marks (2026-12-11): the revealed mentor wears its
    // logo in its disc; the unmet champion keeps its initials and
    // carries no image.
    const mentorImg = nodeGroup('arch-mentor').querySelector('image')
    expect(mentorImg?.getAttribute('href')?.split('/').pop()).toBe(
      'mentor-logo.png',
    )
    const champion = nodeGroup('arch-champion')
    expect(champion.querySelector('image')).toBeNull()
    expect(champion.querySelector('text')?.textContent).toBe('Ch')
    // The pill below the node is gone (founder, 2026-11-12).
    expect(container.textContent).not.toContain('TAP FOR OPTIONS')
  })

  it('without a photo the YOU group carries no image — the painted YOU disc is the fallback', async () => {
    renderTree()
    await flush()
    expect(youGroup().querySelector('image')).toBeNull()
    // The overlay images are the seven place logos on the bottom
    // line (founder ruling 2026-12-10) plus the one met seat's
    // logo (live-expression fix 2026-12-11); the unmet champion
    // contributes initials, not an image.
    expect(nodeImageHrefs().map((h) => h.split('/').pop()).sort()).toEqual([
      'compass-logo.png',
      'ear-logo.png',
      'eye-logo.png',
      'hands-logo.png',
      'heart-logo.png',
      'logic-logo.png',
      'mentor-logo.png',
      'voice-logo.png',
    ])
    expect(nodeGroup('arch-champion').querySelector('text')?.textContent).toBe(
      'Ch',
    )
    expect(container.textContent).not.toContain('TAP FOR OPTIONS')
  })
})
