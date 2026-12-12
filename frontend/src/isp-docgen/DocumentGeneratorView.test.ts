// @vitest-environment jsdom
/**
 * Document Generator view — jsdom render verification against a
 * stubbed /isp-docgen API carrying the shapes the backend serves.
 *
 * The stub's washed material contains an opaque wash token where the
 * synthetic person's name stood; the draft the stub serves is the
 * RESTORED founder-facing view (as the backend composes it), so the
 * assertions check: the settings-linked page renders the roster, the
 * workspace shows the washed-at-capture status and the washed text
 * itself, generation renders populated + honestly-incomplete
 * sections, and the discussion pane posts and renders.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { DocumentGeneratorView } from './DocumentGeneratorView'

const TOKEN = '[[WASH_REF:person_name:0123456789abcdef0123456789abcdef]]'

const project = {
  id: 'p1',
  label: 'Daniel R. — ILS renewal',
  services: ['ILS'],
  created_at: '2026-12-09T00:00:00Z',
  updated_at: '2026-12-09T00:00:00Z',
  drafts: {},
}

const detail = {
  ...project,
  inputs: [
    {
      id: 'i1',
      filename: 'previous-isp.txt',
      input_type: 'prev-isp',
      period: '2025',
      source: 'previous plan',
      historical: true,
      status: 'washed',
      refusal_reasons: [],
      washed_text: `${TOKEN} lives with family.`,
      capture: null,
      substitutions: { 'identity:person_name': 2 },
      recognizer_available: true,
      identity_version: 'identity_wash_v5',
      restrictions: { v: 1, provenance: 'established', constraints: [], via: null },
      created_at: '2026-12-09T00:00:00Z',
    },
    {
      id: 'i2',
      filename: 'clinic-letter.pdf',
      input_type: 'other',
      period: '2026',
      source: 'clinic',
      historical: false,
      status: 'washed',
      refusal_reasons: [],
      washed_text: `${TOKEN} attends the clinic monthly.`,
      capture: { format: 'pdf', pages: 3, extracted_chars: 1234 },
      substitutions: { 'identity:person_name': 1 },
      recognizer_available: true,
      identity_version: 'identity_wash_v5',
      created_at: '2026-12-09T00:00:00Z',
    },
  ],
}

const draft = {
  project_id: 'p1',
  service: 'ILS',
  label: project.label,
  origin: 'model-synthesis (washed material only)',
  updated_at: '2026-12-09T00:00:00Z',
  unresolved_tokens: [],
  sections: [
    {
      title: 'Introduction',
      status: 'complete',
      established: ['Daniel Reyes enjoys swimming and library visits.'],
      historical: [],
      preliminary: [],
      changes: [],
      to_establish: [],
      edited_text: null,
      generation: null,
    },
    {
      title: 'Diagnosis',
      status: 'incomplete',
      established: [],
      historical: [],
      preliminary: [],
      changes: [],
      to_establish: ['What diagnosis is documented?'],
      edited_text: null,
      generation: null,
    },
  ],
  questions: { coaches: ['Diagnosis: What diagnosis is documented?'], client: [] },
  restrictions: { v: 1, provenance: 'established', constraints: [], via: null },
  dispatch: {
    kind: 'generation',
    outcome: 'dispatched',
    destination: 'external',
    provider: 'openai',
    model: 'gpt-test',
    tier: 'cloud',
    detector_identity: 'identity_wash_v5',
    assurance_version: 'coverage_assurance_v1',
    assertion_count: 0,
    gate_reasons: [],
    refusal_reasons: [],
    restrictions: { v: 1, provenance: 'established', constraints: [], via: null },
    withheld: [],
  },
  dispatch_refusals: 0,
  withheld_inputs: [],
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function installFetch() {
  const calls: { url: string; method: string }[] = []
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    calls.push({ url: String(url), method })
    const u = String(url)
    if (u === '/isp-docgen/projects' && method === 'GET') return json({ projects: [project] })
    if (u === '/isp-docgen/projects/p1' && method === 'GET') return json(detail)
    if (u === '/isp-docgen/projects/p1/messages') return json({ messages: [] })
    if (u === '/isp-docgen/projects/p1/draft/ILS') return json(draft)
    if (u === '/isp-docgen/projects/p1/generate' && method === 'POST') return json(draft)
    if (u === '/isp-docgen/projects/p1/discuss' && method === 'POST')
      return json({
        reply: 'The Diagnosis section still has no supplied basis.',
        dispatch: {
          kind: 'discussion',
          outcome: 'dispatched',
          destination: 'external',
          provider: 'openai',
          model: 'gpt-test',
          tier: 'cloud',
          detector_identity: 'identity_wash_v5',
          assurance_version: 'coverage_assurance_v1',
          assertion_count: 0,
          gate_reasons: [],
          refusal_reasons: [],
          restrictions: { v: 1, provenance: 'established', constraints: [], via: null },
          withheld: [],
        },
        withheld_inputs: [],
        messages: [
          { id: 'm1', role: 'founder', text: 'What is missing?', created_at: '' },
          {
            id: 'm2',
            role: 'system',
            text: 'The Diagnosis section still has no supplied basis.',
            created_at: '',
          },
        ],
      })
    return json({ detail: `unstubbed ${method} ${u}` }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  return calls
}

let container: HTMLDivElement
let root: Root

async function mount() {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
  await act(async () => {
    root.render(
      React.createElement(DocumentGeneratorView, { user: null, onBack: () => {} }),
    )
  })
  // let the mount effects (projects -> project -> draft) settle
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0))
  })
}

beforeEach(() => {
  installFetch()
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.unstubAllGlobals()
})

describe('DocumentGeneratorView', () => {
  it('renders the roster, the material and the draft loop', async () => {
    await mount()
    const text = container.textContent ?? ''
    // Roster + workspace for the synthetic person.
    expect(text).toContain('Daniel R. — ILS renewal')
    const headings = Array.from(container.querySelectorAll('h3')).map(
      (h) => h.textContent,
    )
    expect(headings).toContain('Material')
    // The washed status reports the substitution counts...
    expect(text).toContain('Washed at capture')
    expect(text).toContain('person_name ×2')
    // ...and a PDF upload carries its provenance chip.
    expect(text).toContain('clinic-letter.pdf')
    expect(text).toContain('PDF · 3 pages')
    // ...the recorded restriction state is stated plainly, as a
    // system determination (and the override is an optional advanced
    // control, not a step in the upload form)...
    expect(text).toContain('Protection: no restrictions recorded')
    expect(text).toContain('protection override (optional)')
    // ...and the draft carries its recorded dispatch resolution.
    expect(text).toContain('governed release evaluation passed')
    expect(text).toContain('identity_wash_v5')
    // ...and the draft renders populated + incomplete honestly.
    expect(text).toContain('Daniel Reyes enjoys swimming')
    expect(text).toContain('Incomplete — nothing invented')
    expect(text).toContain('What diagnosis is documented?')
    expect(text).toContain('Questions for coaches')
    // Export links point at the backend export for this project.
    const links = Array.from(container.querySelectorAll('a')).map((a) =>
      a.getAttribute('href'),
    )
    expect(links).toContain('/isp-docgen/projects/p1/export/ILS?format=md')
    expect(links).toContain('/isp-docgen/projects/p1/export/ILS?format=html')
    // The discussion counterparty is identified honestly: the
    // interim document-preparation assistant, not the Council.
    expect(text).toContain('document-preparation assistant')
    expect(text).toContain('not the Council')
  })

  it('renders the canonical document: header, numbered goals, canonical export, changed review standing', async () => {
    const canonicalDraft = {
      project_id: 'p1',
      service: 'ILS',
      label: project.label,
      origin: 'canonical-supersede',
      updated_at: '2026-12-10T00:00:00Z',
      unresolved_tokens: [],
      reviewed_at: '2026-12-10T10:00:00Z',
      reviewed_by: 'u1',
      review_current: false,
      archived: null,
      sections: [
        {
          title: 'Document details',
          kind: 'header',
          status: 'complete',
          established: [],
          historical: [],
          preliminary: [],
          changes: [],
          to_establish: [],
          edited_text: null,
          generation: null,
          header_fields: {
            uci: '1234567',
            name: 'Daniel Reyes',
            dob: '03/04/1995',
            age: '31',
            email: 'family@example.org',
            phone: '831-555-0100',
            parents: 'Ana Reyes',
            address: '12 Ocean Ave',
            service_coordinator: 'Sam Ortiz',
            service_coordinator_email: 'sam@example.org',
          },
        },
        {
          title: 'Independent Bus Travel',
          kind: 'goal',
          category: 'Community Access',
          goal_title: 'Independent Bus Travel',
          goal_text: 'Ride the bus to the library with verbal prompts only.',
          baseline_text: 'Taps the travel card unprompted on most rides.',
          baseline_pending: false,
          indicators: ['Boards at the usual stop.'],
          status: 'complete',
          established: [],
          historical: [],
          preliminary: [],
          changes: [],
          to_establish: [],
          edited_text: null,
          generation: null,
        },
        {
          title: 'Library Group Visits',
          kind: 'goal',
          category: 'Social Participation',
          goal_title: 'Library Group Visits',
          goal_text: 'Joins the Saturday library group.',
          baseline_text: 'Attends with a coach nearby.',
          baseline_pending: true,
          indicators: ['Greets one group member.'],
          status: 'complete',
          established: [],
          historical: [],
          preliminary: [],
          changes: [],
          to_establish: [],
          edited_text: null,
          generation: null,
        },
      ],
      questions: { coaches: [], client: [] },
      restrictions: { v: 1, provenance: 'established', constraints: [], via: null },
      dispatch: null,
      dispatch_refusals: 0,
      withheld_inputs: [],
    }
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? 'GET'
        const u = String(url)
        if (u === '/isp-docgen/projects' && method === 'GET') return json({ projects: [project] })
        if (u === '/isp-docgen/projects/p1' && method === 'GET') return json(detail)
        if (u === '/isp-docgen/projects/p1/messages') return json({ messages: [] })
        if (u === '/isp-docgen/projects/p1/draft/ILS') return json(canonicalDraft)
        return json({ detail: `unstubbed ${method} ${u}` }, 404)
      }),
    )
    await mount()
    const text = container.textContent ?? ''
    expect(text).toContain('Document details')
    expect(text).toContain('UCI #')
    expect(text).toContain('Goal 1: Independent Bus Travel')
    expect(text).toContain('Goal 2: Library Group Visits')
    expect(text).toContain('Community Access')
    expect(text).toContain('Social Participation')
    expect(text).toContain('Assessment pending')
    expect(text).toContain('Add a goal')
    // Review standing: the attestation is shown, marked changed
    // since, and re-attestation is offered again.
    expect(text).toContain('Reviewed')
    expect(text).toContain('changed since')
    const markBtn = Array.from(container.querySelectorAll('button')).find(
      (b) => b.textContent === 'Mark reviewed',
    )
    expect(markBtn).toBeTruthy()
    // The canonical export is the finished ISP; the working draft
    // remains a separate, clearly named artifact.
    const links = Array.from(container.querySelectorAll('a')).map((a) =>
      a.getAttribute('href'),
    )
    expect(links).toContain('/isp-docgen/projects/p1/export/ILS?format=canonical-md')
    expect(links).toContain('/isp-docgen/projects/p1/export/ILS?format=canonical-html')
    expect(links).toContain('/isp-docgen/projects/p1/export/ILS?format=md')
  })

  it('offers per-section retry for a failed section and renders the recovered draft', async () => {
    const failedDraft = {
      ...draft,
      model_errors: 1,
      sections: [
        {
          title: 'Introduction',
          status: 'incomplete',
          established: [],
          historical: [],
          preliminary: [],
          changes: [],
          to_establish: ['Current information for this section'],
          edited_text: null,
          generation: { error: 'RuntimeError: HTTP 500 from the model endpoint' },
        },
        draft.sections[1],
      ],
    }
    const fixedDraft = {
      ...draft,
      model_errors: 0,
      sections: [
        { ...draft.sections[0], generation: { provenance_guard_retagged: 0 } },
        draft.sections[1],
      ],
    }
    const calls: { url: string; method: string }[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? 'GET'
        calls.push({ url: String(url), method })
        const u = String(url)
        if (u === '/isp-docgen/projects' && method === 'GET') return json({ projects: [project] })
        if (u === '/isp-docgen/projects/p1' && method === 'GET') return json(detail)
        if (u === '/isp-docgen/projects/p1/messages') return json({ messages: [] })
        if (u === '/isp-docgen/projects/p1/draft/ILS' && method === 'GET')
          return json(failedDraft)
        if (
          u === '/isp-docgen/projects/p1/draft/ILS/sections/0/retry' &&
          method === 'POST'
        )
          return json(fixedDraft)
        return json({ detail: `unstubbed ${method} ${u}` }, 404)
      }),
    )
    await mount()
    expect(container.textContent).toContain('could not reach the model')
    const retry = Array.from(container.querySelectorAll('button')).find(
      (b) => b.textContent === 'Retry section',
    )
    expect(retry).toBeTruthy()
    await act(async () => {
      retry!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0))
    })
    expect(
      calls.some(
        (c) =>
          c.url === '/isp-docgen/projects/p1/draft/ILS/sections/0/retry' &&
          c.method === 'POST',
      ),
    ).toBe(true)
    expect(container.textContent).toContain('Daniel Reyes enjoys swimming')
    expect(container.textContent).not.toContain('could not reach the model')
  })

  it('posts a discussion message and renders the reply', async () => {
    await mount()
    const textarea = Array.from(container.querySelectorAll('textarea')).find(
      (t) => t.placeholder.includes('Ask about the material'),
    )
    expect(textarea).toBeTruthy()
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(
        HTMLTextAreaElement.prototype,
        'value',
      )?.set
      setter?.call(textarea, 'What is missing?')
      textarea!.dispatchEvent(new Event('input', { bubbles: true }))
    })
    const send = Array.from(container.querySelectorAll('button')).find(
      (b) => b.textContent === 'Send',
    )
    await act(async () => {
      send!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0))
    })
    expect(container.textContent).toContain(
      'The Diagnosis section still has no supplied basis.',
    )
    // The discussion dispatch resolution is surfaced, not silent.
    expect(container.textContent).toContain('governed release evaluation passed')
  })

  it('renders an empty discussion reply as a failure with a working retry', async () => {
    const discussionDispatch = {
      kind: 'discussion',
      outcome: 'dispatched',
      destination: 'external',
      provider: 'openai',
      model: 'gpt-test',
      tier: 'cloud',
      detector_identity: 'identity_wash_v5',
      assurance_version: 'coverage_assurance_v1',
      assertion_count: 0,
      gate_reasons: [],
      refusal_reasons: [],
      restrictions: { v: 1, provenance: 'established', constraints: [], via: null },
      withheld: [],
    }
    const founderMessage = {
      id: 'm1',
      role: 'founder',
      text: 'What is missing?',
      created_at: '',
    }
    const calls: { url: string; method: string }[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? 'GET'
        calls.push({ url: String(url), method })
        const u = String(url)
        if (u === '/isp-docgen/projects' && method === 'GET') return json({ projects: [project] })
        if (u === '/isp-docgen/projects/p1' && method === 'GET') return json(detail)
        if (u === '/isp-docgen/projects/p1/messages') return json({ messages: [] })
        if (u === '/isp-docgen/projects/p1/draft/ILS') return json(draft)
        if (u === '/isp-docgen/projects/p1/discuss' && method === 'POST')
          // The failed turn: the message was captured, the model's
          // reply came back empty, and NO empty assistant message
          // was stored — the messages list holds the founder's alone.
          return json({
            reply: null,
            captured: true,
            reply_failed: true,
            limitation:
              "Your message was saved to the working packet. The model's reply came back empty — nothing was added to the discussion. Retry the reply; your message does not need to be sent again.",
            dispatch: { ...discussionDispatch, reply_outcome: 'empty' },
            withheld_inputs: [],
            messages: [founderMessage],
          })
        if (u === '/isp-docgen/projects/p1/discuss/retry' && method === 'POST')
          return json({
            reply: 'The Diagnosis section still has no supplied basis.',
            dispatch: discussionDispatch,
            withheld_inputs: [],
            messages: [
              founderMessage,
              {
                id: 'm2',
                role: 'system',
                text: 'The Diagnosis section still has no supplied basis.',
                created_at: '',
              },
            ],
          })
        return json({ detail: `unstubbed ${method} ${u}` }, 404)
      }),
    )
    await mount()
    const textarea = Array.from(container.querySelectorAll('textarea')).find(
      (t) => t.placeholder.includes('Ask about the material'),
    )
    expect(textarea).toBeTruthy()
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(
        HTMLTextAreaElement.prototype,
        'value',
      )?.set
      setter?.call(textarea, 'What is missing?')
      textarea!.dispatchEvent(new Event('input', { bubbles: true }))
    })
    const send = Array.from(container.querySelectorAll('button')).find(
      (b) => b.textContent === 'Send',
    )
    await act(async () => {
      send!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0))
    })
    // The failure is stated plainly, with the retry offered — and
    // the founder is not left staring at an empty bubble.
    expect(container.textContent).toContain('came back empty')
    const retry = Array.from(container.querySelectorAll('button')).find(
      (b) => b.textContent === 'Retry reply',
    )
    expect(retry).toBeTruthy()
    await act(async () => {
      retry!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0))
    })
    expect(
      calls.some(
        (c) =>
          c.url === '/isp-docgen/projects/p1/discuss/retry' && c.method === 'POST',
      ),
    ).toBe(true)
    expect(container.textContent).toContain(
      'The Diagnosis section still has no supplied basis.',
    )
    expect(container.textContent).not.toContain('came back empty')
    expect(
      Array.from(container.querySelectorAll('button')).some(
        (b) => b.textContent === 'Retry reply',
      ),
    ).toBe(false)
  })

  it('deletes the workspace and shows the receipt confirmation', async () => {
    let deleted = false
    const calls: { url: string; method: string }[] = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        const method = init?.method ?? 'GET'
        calls.push({ url: String(url), method })
        const u = String(url)
        if (u === '/isp-docgen/projects' && method === 'GET')
          return json({ projects: deleted ? [] : [project] })
        if (u === '/isp-docgen/projects/p1' && method === 'GET') return json(detail)
        if (u === '/isp-docgen/projects/p1/messages') return json({ messages: [] })
        if (u === '/isp-docgen/projects/p1/draft/ILS') return json(draft)
        if (u === '/isp-docgen/projects/p1' && method === 'DELETE') {
          deleted = true
          return json({
            deleted: true,
            receipt: {
              receipt_id: 'del-abc123def456',
              ts: '2026-12-10T00:00:00Z',
              summary: {
                store: 'isp_docgen',
                act: 'project_delete',
                projects: 1,
                tables: {
                  projects: 1,
                  token_maps: 2,
                  inputs: 2,
                  drafts: 1,
                  messages: 2,
                  dispatch_resolutions: 1,
                },
                vacuum: 'completed',
              },
              signature: 'sig',
            },
          })
        }
        return json({ detail: `unstubbed ${method} ${u}` }, 404)
      }),
    )
    vi.stubGlobal('confirm', () => true)
    await mount()
    const del = Array.from(container.querySelectorAll('button')).find(
      (b) => b.textContent === 'Delete workspace',
    )
    expect(del).toBeTruthy()
    await act(async () => {
      del!.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    })
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0))
    })
    expect(
      calls.some(
        (c) => c.url === '/isp-docgen/projects/p1' && c.method === 'DELETE',
      ),
    ).toBe(true)
    const text = container.textContent ?? ''
    expect(text).toContain(
      'Workspace deleted. 9 records removed. ' +
        'Deletion receipt del-abc123def456 recorded.',
    )
    expect(text).toContain('No documents yet.')
  })
})
