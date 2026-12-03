/**
 * Staged-subject equivalence — Visual Convergence consolidation S3.
 *
 * GOLDEN SNAPSHOTS, captured from the seven hand-rolled builders
 * BEFORE the consolidation (origin/main d7eb365):
 *   - Jynx Scroll — inline in JynxScrollView.tsx
 *   - Aria's Atelier — atelierLogic.ts chatContextFor
 *   - Lucian's Workshop — workshopLogic.ts workshopChatContext
 *   - Living Garden — gardenLogic.ts gardenChatContext
 *   - Campaign Board — inline in CampaignBoardView.tsx
 *   - Living Palace — inline in LivingPalaceView.tsx (incl. guest foci)
 *   - Bench — inline in BenchView.tsx
 *
 * For every representative staged subject (each entity kind the
 * world can stage, plus the Palace's guest focus), the shared
 * construction — called directly, and through the per-seat
 * adapters that remain — must produce a context deep-equal to
 * the golden object the old builder produced. The worlds whose
 * builders were inline have no adapter; their cases pin the
 * exact spec each view now passes to the shared helper, and the
 * views' own suites pin the same objects end-to-end.
 */
import { describe, expect, it } from 'vitest'
import { stagedSubjectContext } from './stagedSubject'
import { chatContextFor, type CastTarget } from '../aria-atelier/atelierLogic'
import { workshopChatContext } from '../lucian-workshop/workshopLogic'
import { gardenChatContext } from '../garden/gardenLogic'

describe('stagedSubjectContext — the shared construction', () => {
  it('an unstaged world sends only its sheet', () => {
    expect(stagedSubjectContext('campaign_board')).toEqual({ sheet_type: 'campaign_board' })
    expect(stagedSubjectContext('bench', null)).toEqual({ sheet_type: 'bench' })
    expect(stagedSubjectContext('living_palace', {})).toEqual({ sheet_type: 'living_palace' })
  })

  it('an entity subject rides entity_type + entity_id under the sheet', () => {
    expect(
      stagedSubjectContext('bench', { entityType: 'task', entityId: 't-1' }),
    ).toEqual({ sheet_type: 'bench', entity_type: 'task', entity_id: 't-1' })
  })

  it('a focus subject rides its focus key, alone or beside an entity', () => {
    expect(
      stagedSubjectContext('lucian_workshop', {
        focusKey: 'workshop_focus',
        focusValue: 'broken_bowl',
      }),
    ).toEqual({ sheet_type: 'lucian_workshop', workshop_focus: 'broken_bowl' })
    expect(
      stagedSubjectContext('living_palace', {
        entityType: 'task',
        entityId: 't-1',
        focusKey: 'palace_focus',
        focusValue: 'scales',
      }),
    ).toEqual({
      sheet_type: 'living_palace',
      entity_type: 'task',
      entity_id: 't-1',
      palace_focus: 'scales',
    })
  })

  it("the Palace's guest foci ride as guest:<seat> palace_focus values", () => {
    for (const seat of ['gardener', 'firebrand', 'crane', 'raven', 'weaver', 'bear', 'fox']) {
      expect(
        stagedSubjectContext('living_palace', {
          entityType: 'project',
          entityId: 'p-1',
          focusKey: 'palace_focus',
          focusValue: `guest:${seat}`,
        }),
      ).toEqual({
        sheet_type: 'living_palace',
        entity_type: 'project',
        entity_id: 'p-1',
        palace_focus: `guest:${seat}`,
      })
    }
  })

  it('extra turn fields merge after the entity (the Board provisional intent)', () => {
    expect(
      stagedSubjectContext('campaign_board', {
        entityType: 'project',
        entityId: 'p-1',
        extra: { intent: 'provisional_timeframe' },
      }),
    ).toEqual({
      sheet_type: 'campaign_board',
      entity_type: 'project',
      entity_id: 'p-1',
      intent: 'provisional_timeframe',
    })
  })
})

describe('per-seat equivalence — Jynx Scroll (was inline in JynxScrollView)', () => {
  // The view passes: a selected drawing first, then a staged
  // scroll, then the open scroll, else the sheet alone.
  const cases: Array<[unknown, Record<string, unknown>]> = [
    [null, { sheet_type: 'jynx_scroll' }],
    [
      { entityType: 'drawing', entityId: 'd-1' },
      { sheet_type: 'jynx_scroll', entity_type: 'drawing', entity_id: 'd-1' },
    ],
    [
      { entityType: 'initiative', entityId: 'i-1' },
      { sheet_type: 'jynx_scroll', entity_type: 'initiative', entity_id: 'i-1' },
    ],
    [
      { entityType: 'project', entityId: 'p-1' },
      { sheet_type: 'jynx_scroll', entity_type: 'project', entity_id: 'p-1' },
    ],
    [
      { entityType: 'task', entityId: 't-1' },
      { sheet_type: 'jynx_scroll', entity_type: 'task', entity_id: 't-1' },
    ],
    [
      { entityType: 'idea', entityId: 'idea-1' },
      { sheet_type: 'jynx_scroll', entity_type: 'idea', entity_id: 'idea-1' },
    ],
  ]
  it.each(cases)('staged %o → the golden context', (spec, golden) => {
    expect(stagedSubjectContext('jynx_scroll', spec as never)).toEqual(golden)
  })
})

describe("per-seat equivalence — Aria's Atelier (adapter: chatContextFor)", () => {
  const cairn = { projectId: 'p1', projectTitle: 'P', initiativeId: 'i1', initiativeTitle: 'I', stones: [] } as never
  const cases: Array<[CastTarget | null, Record<string, unknown>]> = [
    [null, { sheet_type: 'aria_atelier' }],
    [
      { scope: 'task', taskId: 't1', title: 'T', cairn },
      { sheet_type: 'aria_atelier', entity_type: 'task', entity_id: 't1' },
    ],
    [
      { scope: 'loose', taskId: 't3', title: 'L' },
      { sheet_type: 'aria_atelier', entity_type: 'task', entity_id: 't3' },
    ],
    [
      { scope: 'project', projectId: 'p1', title: 'P', cairn },
      { sheet_type: 'aria_atelier', entity_type: 'project', entity_id: 'p1' },
    ],
    [
      { scope: 'initiative', initiativeId: 'i1', title: 'I', cairn },
      { sheet_type: 'aria_atelier', entity_type: 'initiative', entity_id: 'i1' },
    ],
  ]
  it.each(cases)('cast %o → the golden context, via adapter and helper alike', (target, golden) => {
    expect(chatContextFor(target)).toEqual(golden)
  })
})

describe("per-seat equivalence — Lucian's Workshop (adapter: workshopChatContext)", () => {
  it.each([null, 'broken_bowl', 'seamed_vessel', 'whole_vessel'] as const)(
    'staged %s → the golden context',
    (focus) => {
      const golden = focus
        ? { sheet_type: 'lucian_workshop', workshop_focus: focus }
        : { sheet_type: 'lucian_workshop' }
      expect(workshopChatContext(focus)).toEqual(golden)
      expect(
        stagedSubjectContext('lucian_workshop', {
          focusKey: 'workshop_focus',
          focusValue: focus,
        }),
      ).toEqual(golden)
    },
  )
})

describe('per-seat equivalence — Living Garden (adapter: gardenChatContext)', () => {
  it.each([
    [null, { sheet_type: 'rumi_garden' }],
    [
      { kind: 'planting', veType: 'initiative', id: 'i-1' },
      { sheet_type: 'rumi_garden', entity_type: 'initiative', entity_id: 'i-1' },
    ],
    [
      { kind: 'planting', veType: 'project', id: 'p-big' },
      { sheet_type: 'rumi_garden', entity_type: 'project', entity_id: 'p-big' },
    ],
    [
      { kind: 'planting', veType: 'task', id: 't-2' },
      { sheet_type: 'rumi_garden', entity_type: 'task', entity_id: 't-2' },
    ],
    [
      { kind: 'court', veType: 'initiative', id: 'i-1' },
      { sheet_type: 'rumi_garden', entity_type: 'initiative', entity_id: 'i-1' },
    ],
    [
      { kind: 'court', veType: 'project', id: 'p-big' },
      { sheet_type: 'rumi_garden', entity_type: 'project', entity_id: 'p-big' },
    ],
    [
      { kind: 'stream' },
      { sheet_type: 'rumi_garden', entity_type: 'garden_feature', entity_id: 'stream' },
    ],
  ] as const)('focus %o → the golden context', (focus, golden) => {
    expect(gardenChatContext(focus as never)).toEqual(golden)
  })
})

describe('per-seat equivalence — Campaign Board (was inline in CampaignBoardView)', () => {
  it.each([
    // Overview, nothing staged.
    [null, { sheet_type: 'campaign_board' }],
    // Project focus, no task selected; then with a task selected.
    [
      { entityType: 'project', entityId: 'p-1' },
      { sheet_type: 'campaign_board', entity_type: 'project', entity_id: 'p-1' },
    ],
    [
      { entityType: 'task', entityId: 't-1' },
      { sheet_type: 'campaign_board', entity_type: 'task', entity_id: 't-1' },
    ],
    // Initiative map: the initiative, or a project staged on it.
    [
      { entityType: 'initiative', entityId: 'i-1' },
      { sheet_type: 'campaign_board', entity_type: 'initiative', entity_id: 'i-1' },
    ],
    // Provisional-timeframe ask on an unstaged project.
    [
      { entityType: 'project', entityId: 'p-2', extra: { intent: 'provisional_timeframe' } },
      {
        sheet_type: 'campaign_board',
        entity_type: 'project',
        entity_id: 'p-2',
        intent: 'provisional_timeframe',
      },
    ],
  ] as const)('spec %o → the golden context', (spec, golden) => {
    expect(stagedSubjectContext('campaign_board', spec as never)).toEqual(golden)
  })
})

describe('per-seat equivalence — Living Palace (was inline in LivingPalaceView)', () => {
  it.each([
    // Compound, nothing selected.
    [null, { sheet_type: 'living_palace' }],
    // Building layer (a staged focus does NOT ride here — the old
    // builder spread palace_focus only in the room/tasks layers).
    [
      { entityType: 'initiative', entityId: 'i-1' },
      { sheet_type: 'living_palace', entity_type: 'initiative', entity_id: 'i-1' },
    ],
    // Idea selected at compound level.
    [
      { entityType: 'idea', entityId: 'idea-1' },
      { sheet_type: 'living_palace', entity_type: 'idea', entity_id: 'idea-1' },
    ],
    // Tasks layer (project), unstaged and with an instrument staged.
    [
      { entityType: 'project', entityId: 'p-1' },
      { sheet_type: 'living_palace', entity_type: 'project', entity_id: 'p-1' },
    ],
    [
      { entityType: 'project', entityId: 'p-1', focusKey: 'palace_focus', focusValue: 'chest' },
      {
        sheet_type: 'living_palace',
        entity_type: 'project',
        entity_id: 'p-1',
        palace_focus: 'chest',
      },
    ],
    // Room layer (task) with a guest object staged.
    [
      { entityType: 'task', entityId: 't-1', focusKey: 'palace_focus', focusValue: 'guest:weaver' },
      {
        sheet_type: 'living_palace',
        entity_type: 'task',
        entity_id: 't-1',
        palace_focus: 'guest:weaver',
      },
    ],
  ] as const)('spec %o → the golden context', (spec, golden) => {
    expect(stagedSubjectContext('living_palace', spec as never)).toEqual(golden)
  })
})

describe('per-seat equivalence — Bench (was inline in BenchView)', () => {
  it.each([
    // Shelf: no root open.
    [null, { sheet_type: 'bench' }],
    // An open root of each kind, nothing selected within it.
    [
      { entityType: 'initiative', entityId: 'i-1' },
      { sheet_type: 'bench', entity_type: 'initiative', entity_id: 'i-1' },
    ],
    [
      { entityType: 'project', entityId: 'p-1' },
      { sheet_type: 'bench', entity_type: 'project', entity_id: 'p-1' },
    ],
    // A selected branch or twig rides as its task.
    [
      { entityType: 'task', entityId: 't-1' },
      { sheet_type: 'bench', entity_type: 'task', entity_id: 't-1' },
    ],
  ] as const)('spec %o → the golden context', (spec, golden) => {
    expect(stagedSubjectContext('bench', spec as never)).toEqual(golden)
  })
})
