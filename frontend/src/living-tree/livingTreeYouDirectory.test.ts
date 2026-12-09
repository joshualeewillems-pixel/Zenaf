// @vitest-environment jsdom
/**
 * YOU directory composition rules (YOU menu Section A): pure-function
 * tests for buildYouDirectory — no rendering.
 *
 * The directory is navigation only: a universal section (6 working
 * destinations + 1 info row + 1 inline row — the Living sky
 * switches, relocated here 2026-12-09 — + the Log in / out action
 * row), then
 * seven seat groups in the accepted map's order, each with its
 * distinctive rows; every group's scoped strip (Today / Review /
 * Upload through the seat) is structural and never appears as rows.
 * 51 working actions in total for an admin (6 universal + 24
 * distinctive + 7 strips × 3 chips). No planned doorway
 * (Commitments, growth, takeout/delete, mirror,
 * disputes, twigs, convened sessions) appears anywhere.
 *
 * The Log in / out row became an action row on 2026-11-24 (founder
 * bug report): as an info row it only expanded "You are signed in
 * on this device." and never signed out.
 */
import { describe, it, expect } from 'vitest'
import { buildYouDirectory, type YouDirectoryRow } from './LivingTree'

const NODE_MENU_ITEM_IDS = [
  'today',
  'talk',
  'review',
  'upload',
  'mint',
  'projects',
  'settings',
  'content',
]
const SHEET_NAV_VIEWS = [
  'vision_map',
  'vision_execution',
  'provenance',
  'perspectives',
  'agent_intake',
  'signal_review',
  'steward_review',
  'workspace',
  'campaign_board',
  'bench',
  'aria_atelier',
  'living_palace',
  'rumi_garden',
  'isp_docgen',
]

function allRows(isAdmin: boolean): YouDirectoryRow[] {
  const d = buildYouDirectory({ isAdmin })
  return [...d.universal, ...d.groups.flatMap((g) => g.rows)]
}

function titles(rows: YouDirectoryRow[]): string[] {
  return rows.map((r) => r.title)
}

describe('buildYouDirectory', () => {
  it('the universal section holds the six universal destinations, one info row, the Living sky inline row and the Log in / out action row — no seat-group rows leak up', () => {
    const { universal } = buildYouDirectory({ isAdmin: true })
    expect(titles(universal)).toEqual([
      'Today',
      'Talk',
      'Review',
      'Upload source materials',
      'Settings',
      'Document generator',
      'Snapshot era',
      'Living sky',
      'Log in / out',
    ])
    const destinations = universal.filter((r) => r.kind === 'sheet' || r.kind === 'nav')
    expect(destinations).toHaveLength(6)
    // The Document generator has its own top-level row directly
    // under Settings (founder fix, 2026-12-09 — as a section inside
    // Settings it was not findable). It navigates the shell to the
    // generator view, the same destination the Settings section's
    // button opens.
    expect(universal.find((r) => r.title === 'Document generator')).toMatchObject({
      kind: 'nav',
      nav: 'isp_docgen',
    })
    expect(universal.filter((r) => r.kind === 'info')).toHaveLength(1)
    // The Living Sky switches live in the universal section as their
    // own inline row (founder fix, 2026-12-09 — they were first
    // buried inside the mentor group's Stats expansion).
    expect(universal.filter((r) => r.kind === 'inline')).toHaveLength(1)
    expect(universal.find((r) => r.title === 'Living sky')).toMatchObject({
      kind: 'inline',
      id: 'sky',
    })
    // Log in / out must ACT (call the shell's logout), not just
    // expand a description — the 2026-11-24 founder bug.
    expect(universal.find((r) => r.title === 'Log in / out')).toMatchObject({
      kind: 'action',
      id: 'login',
    })
    // Projects, Content, Foundation and Stats live in their seat
    // groups now — never in the universal section.
    for (const absent of ['Projects', 'Content', 'Foundation (actors)', 'Stats']) {
      expect(titles(universal)).not.toContain(absent)
    }
  })

  it('groups come in the accepted map order, each with its verb and at least two distinctive rows', () => {
    const { groups } = buildYouDirectory({ isAdmin: true })
    expect(groups.map((g) => g.seatKey)).toEqual([
      'mentor',
      'champion',
      'guardian',
      'maverick',
      'ambassador',
      'conductor',
      'skeptic',
    ])
    expect(groups.map((g) => g.verb)).toEqual([
      'Cultivate',
      'Act',
      'Protect',
      'Create',
      'Connect',
      'Organize',
      'Examine',
    ])
    for (const g of groups) {
      expect(g.rows.length).toBeGreaterThanOrEqual(2)
    }
  })

  it('distinctive rows sit in exactly one group each', () => {
    const { groups } = buildYouDirectory({ isAdmin: true })
    const homes = (title: string) =>
      groups.filter((g) => titles(g.rows).includes(title)).map((g) => g.seatKey)
    expect(homes('Projects')).toEqual(['champion'])
    expect(homes('Content')).toEqual(['conductor'])
    expect(homes('Foundation (actors)')).toEqual(['conductor'])
    expect(homes('Stats')).toEqual(['mentor'])
    expect(homes('Vision map')).toEqual(['mentor'])
    expect(homes('Provenance')).toEqual(['guardian'])
    expect(homes('Signal review')).toEqual(['skeptic'])
    expect(homes('Steward review')).toEqual(['skeptic'])
    expect(homes('Mint')).toEqual(['maverick'])
    expect(homes('The Atelier')).toEqual(['conductor'])
    expect(homes('The Garden')).toEqual(['mentor'])
  })

  it('totals 51 working actions for an admin: 6 universal + 24 distinctive + 21 strip chips', () => {
    const { universal, groups } = buildYouDirectory({ isAdmin: true })
    const universalActions = universal.filter((r) => r.kind === 'sheet' || r.kind === 'nav').length
    const distinctive = groups.reduce((n, g) => n + g.rows.length, 0)
    expect(universalActions).toBe(6)
    expect(distinctive).toBe(24)
    expect(universalActions + distinctive + groups.length * 3).toBe(51)
  })

  it('the scoped strip never appears as distinctive rows', () => {
    const { groups } = buildYouDirectory({ isAdmin: true })
    for (const g of groups) {
      for (const row of g.rows) {
        if (row.kind === 'sheet') {
          expect(['today', 'review', 'upload']).not.toContain(row.id)
        }
      }
    }
  })

  it('the Mint row is the only scoped distinctive row, scoped to the maverick', () => {
    const scoped = allRows(true).filter((r) => r.kind === 'sheet' && r.scopeSeat !== undefined)
    expect(scoped).toHaveLength(1)
    expect(scoped[0]).toMatchObject({ kind: 'sheet', id: 'mint', scopeSeat: 'maverick' })
  })

  it('the Invites row is present iff isAdmin', () => {
    expect(titles(allRows(true))).toContain('Invites')
    expect(titles(allRows(false))).not.toContain('Invites')
    // Without the admin row the ambassador group keeps its fan-out row.
    const { groups } = buildYouDirectory({ isAdmin: false })
    const ambassador = groups.find((g) => g.seatKey === 'ambassador')
    expect(ambassador?.rows).toHaveLength(1)
    expect(titles(ambassador?.rows ?? [])).toEqual(['Council fan-out'])
  })

  it('no planned doorway appears anywhere in the directory', () => {
    const serialized = JSON.stringify(buildYouDirectory({ isAdmin: true })).toLowerCase()
    for (const planned of [
      'commitment',
      'growth',
      'takeout',
      'delete',
      'mirror',
      'dispute',
      'twig',
      'convened',
    ]) {
      expect(serialized).not.toContain(planned)
    }
  })

  it('every row points at a mechanism that exists: sheet ids and nav targets are valid', () => {
    for (const row of allRows(true)) {
      if (row.kind === 'sheet') {
        expect(NODE_MENU_ITEM_IDS).toContain(row.id)
      }
      if (row.kind === 'nav') {
        expect(SHEET_NAV_VIEWS).toContain(row.nav)
      }
    }
  })
})
