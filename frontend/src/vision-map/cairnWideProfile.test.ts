import { describe, expect, it } from 'vitest'
import {
  towerDebugForMembers,
  towerLayoutForMembers,
  type CairnMemberInput,
  type PortedTowerLayout,
} from './cairnTower'

/**
 * Step 2A STONE (Consolidation Ruling 2, 2026-12-02): the wide
 * assembly profile of the shared cairn process — the Garden
 * arrangement. These tests pin the wide profile's own laws:
 * determinism, member-count honesty (exactly the member stones —
 * no slab, no seeded decoration), the garden silhouette band, and
 * the seating invariants the engine guarantees. The tower
 * profile's preservation is pinned by the pre-existing cairn
 * suites, which run unmodified.
 */

const KINDS = ['branch', 'flower', 'flower', 'fruit', 'flower', 'branch', 'flower', 'fruit', 'flower', 'flower', 'branch', 'fruit']

function members(n: number, seed = 'm'): CairnMemberInput[] {
  const out: CairnMemberInput[] = []
  for (let i = 0; i < n; i++) {
    out.push({
      id: `${seed}-${i}`,
      kind: KINDS[i % KINDS.length]!,
      activity: 0.3 + ((i * 37) % 60) / 100,
      createdAt: `2026-01-${String(1 + i).padStart(2, '0')}T00:00:00.000Z`,
      ...(i === 0 ? { parent: true } : {}),
    })
  }
  return out
}

const CAIRN_IDS = ['cairn-proj-alpha', 'cairn-proj-beta', 'cairn-proj-gamma', 'garden-pile-7', 'cairn-x']
const COUNTS = [2, 3, 5, 8, 12]

/* Layouts are pure but not free (the seat search is real work);
   compute each (id, count) once and share across the suites. */
const cache = new Map<string, PortedTowerLayout>()
function wide(id: string, n: number): PortedTowerLayout {
  const key = `${id}|${n}`
  let hit = cache.get(key)
  if (!hit) {
    hit = towerLayoutForMembers(id, members(n), { profile: 'wide' })
    cache.set(key, hit)
  }
  return hit
}

describe('wide profile — determinism', () => {
  it('same inputs produce the identical layout, stone for stone', { timeout: 180_000 }, () => {
    for (const n of COUNTS) {
      const a = towerLayoutForMembers('cairn-proj-alpha', members(n), { profile: 'wide' })
      expect(a).toEqual(wide('cairn-proj-alpha', n))
    }
  })

  it('the default profile is the tower profile (the options argument changes nothing by default)', () => {
    const plain = towerLayoutForMembers('cairn-proj-alpha', members(5))
    const explicit = towerLayoutForMembers('cairn-proj-alpha', members(5), { profile: 'tower' })
    const empty = towerLayoutForMembers('cairn-proj-alpha', members(5), {})
    expect(explicit).toEqual(plain)
    expect(empty).toEqual(plain)
    // And the tower still stands on its slab, with its companions —
    // the wide profile's honesty rules are not the tower's.
    expect(plain.stones.some((s) => s.role === 'slab')).toBe(true)
  })
})

describe('wide profile — member-count honesty', () => {
  it('renders exactly the member stones: no slab, no companions, no accents, nobody invented', { timeout: 180_000 }, () => {
    for (const id of CAIRN_IDS) {
      for (const n of COUNTS) {
        const layout = wide(id, n)
        expect(layout.stones).toHaveLength(n)
        expect(layout.columnCount).toBe(n)
        expect(layout.memberCount).toBe(n)
        for (const s of layout.stones) {
          expect(s.role).toBe('column')
          expect(s.memberId).not.toBeNull()
        }
        expect(new Set(layout.stones.map((s) => s.memberId)).size).toBe(n)
      }
    }
  })

  it('a 2-member assembly renders exactly 2 stones (the descoped swap rendered 5)', () => {
    expect(wide('cairn-proj-alpha', 2).stones).toHaveLength(2)
  })

  it('caps at 12 stones like the tower; the rest ride the count', () => {
    const layout = towerLayoutForMembers('cairn-proj-alpha', members(15), { profile: 'wide' })
    expect(layout.stones).toHaveLength(12)
    expect(layout.memberCount).toBe(15)
  })
})

describe('wide profile — the garden silhouette', () => {
  it('stands wide and low: H/W inside the garden band 0.28–0.73 across representative counts', () => {
    for (const id of CAIRN_IDS) {
      for (const n of COUNTS) {
        const layout = wide(id, n)
        const ratio = layout.height / layout.width
        expect(ratio, `${id} n=${n}`).toBeGreaterThanOrEqual(0.28)
        expect(ratio, `${id} n=${n}`).toBeLessThanOrEqual(0.73)
      }
    }
  })

  it('the band also holds for arbitrary member sets (a deterministic random sweep)', { timeout: 180_000 }, () => {
    let s = 20261202 >>> 0
    const rand = () => {
      s = (Math.imul(s, 1664525) + 1013904223) >>> 0
      return s / 4294967296
    }
    const kinds = ['branch', 'flower', 'fruit', 'tree', 'seed']
    for (const n of COUNTS) {
      for (let k = 0; k < 6; k++) {
        const id = `sweep-pin-${n}-${k}`
        const ms: CairnMemberInput[] = []
        for (let i = 0; i < n; i++) {
          ms.push({
            id: `${id}-m${i}-${Math.floor(rand() * 1e6)}`,
            kind: kinds[Math.floor(rand() * kinds.length)]!,
            activity: rand(),
            createdAt: `2026-0${1 + Math.floor(rand() * 6)}-${String(1 + Math.floor(rand() * 27)).padStart(2, '0')}T00:00:00.000Z`,
            ...(i === 0 ? { parent: true } : {}),
          })
        }
        const layout = towerLayoutForMembers(id, ms, { profile: 'wide' })
        const ratio = layout.height / layout.width
        expect(ratio, `${id} n=${n}`).toBeGreaterThanOrEqual(0.28)
        expect(ratio, `${id} n=${n}`).toBeLessThanOrEqual(0.73)
        expect(layout.stones).toHaveLength(n)
      }
    }
  })
})

describe('wide profile — seating invariants', () => {
  it('every stone is paired with its supporter, or its exhaustion is disclosed in the diagnostics', { timeout: 180_000 }, () => {
    for (const id of CAIRN_IDS) {
      for (const n of COUNTS) {
        const dbg = towerDebugForMembers(id, members(n), { profile: 'wide' })
        const layout = wide(id, n)
        const exhausted = new Set(
          layout.diagnostics.insertions.filter((i) => i.exhausted).map((i) => i.memberId),
        )
        for (const body of dbg.col) {
          if (body.memberId && exhausted.has(body.memberId)) continue
          expect(body.pairOK, `${id} n=${n} ${body.memberId}`).toBe(true)
        }
        // No companions or accents ride along in wide mode.
        expect(dbg.accents).toHaveLength(0)
        expect(dbg.companions).toHaveLength(0)
      }
    }
  })

  it('no stone sinks far through the ground line, and the parent stands in the base row', () => {
    for (const n of COUNTS) {
      const layout = wide('cairn-proj-alpha', n)
      // Fitted space: the ground line is layout.groundY; a stone's
      // body bottom may pass it only by the seating depth the
      // ground gate allows (0.3 of its height, layout space).
      for (const s of layout.stones) {
        expect(s.bodyCy + s.bodyHeight / 2).toBeLessThanOrEqual(layout.groundY + 0.35 * s.bodyHeight)
      }
      // The parent (first member) is a base-row stone: its body
      // bottom is at the pile's ground line, and horizontally it
      // stands in the pile's middle region (base centre slot).
      const parent = layout.stones.find((s) => s.memberId === 'm-0')!
      const lowest = Math.max(...layout.stones.map((s) => s.bodyCy + s.bodyHeight / 2))
      expect(parent.bodyCy + parent.bodyHeight / 2).toBeGreaterThanOrEqual(lowest - 0.35 * parent.bodyHeight)
      expect(Math.abs(parent.bodyCx - layout.width / 2)).toBeLessThanOrEqual(parent.bodyWidth)
    }
  })

  it('stones render in build order (parentage, then arrival) — placement order is the pile’s order', () => {
    const layout = wide('cairn-proj-alpha', 8)
    expect(layout.stones.map((s) => s.memberId)).toEqual(members(8).map((m) => m.id))
  })
})
