import { useCallback, useEffect, useState } from 'react'
import { apiBase } from '../apiBase'
import {
  groupItems,
  kindLabel,
  precisionSummary,
  summarizePayload,
  verdictPath,
  type StewardReviewItem,
  type StewardVerdict,
} from './stewardReviewLogic'

/**
 * Steward review — the frontend caller for GET /steward/review.
 *
 * Pending steward proposals (births, readings, changes, fittings,
 * revisions, oversight, correspondences, reconsiderations,
 * diagnoses, and noted moments from seats) awaiting
 * a verdict. Each verdict posts to
 * POST /steward/review/{kind}/{row_id}/accept|reject|unresolve and
 * the queue is refreshed. This is a different surface from the
 * agent-intake ReviewView (personality claims).
 */

type ReviewResponse = {
  items: StewardReviewItem[]
  precision: unknown
}

async function api(path: string, opts: RequestInit = {}) {
  const r = await fetch(`${apiBase()}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  })
  if (r.status === 401) throw new Error('Please sign in.')
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.detail || 'Request failed')
  return data
}

const VERDICTS: Array<{ verdict: StewardVerdict; label: string }> = [
  { verdict: 'accept', label: 'Accept' },
  { verdict: 'reject', label: 'Reject' },
  { verdict: 'unresolve', label: 'Leave unresolved' },
]

export default function StewardReviewView() {
  const [items, setItems] = useState<StewardReviewItem[]>([])
  const [precision, setPrecision] = useState<unknown>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actingId, setActingId] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data: ReviewResponse = await api('/steward/review')
      setItems(Array.isArray(data.items) ? data.items : [])
      setPrecision(data.precision ?? null)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load steward review')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function applyVerdict(item: StewardReviewItem, verdict: StewardVerdict) {
    setActingId(item.item_id)
    setError('')
    try {
      await api(verdictPath(item, verdict), { method: 'POST', body: JSON.stringify({}) })
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not record the verdict')
    } finally {
      setActingId(null)
    }
  }

  const precisionLine = precisionSummary(precision)
  const groups = groupItems(items)

  return (
    <div className="mx-auto w-full max-w-2xl px-3 py-4">
      <h2 className="text-lg font-semibold text-stone-100">Steward review</h2>
      <p className="mt-1 text-sm text-stone-400">
        Steward proposals awaiting your verdict. Accepting confirms a proposal as standing
        state; rejecting is terminal; leaving one unresolved records that you chose not to
        decide it yet.
      </p>
      {precisionLine && <p className="mt-2 text-xs text-stone-500">{precisionLine}</p>}

      {error && (
        <p role="alert" className="mt-3 rounded-md border border-red-800 bg-red-950/60 px-3 py-2 text-sm text-red-200">
          {error}
        </p>
      )}

      {loading ? (
        <p className="mt-6 text-sm text-stone-500">Loading…</p>
      ) : items.length === 0 ? (
        <p className="mt-6 text-sm text-stone-500">No pending steward proposals.</p>
      ) : (
        <div className="mt-4 flex flex-col gap-5">
          {groups.map((group) => (
            <section key={group.kind} aria-label={group.label}>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-stone-400">{group.label}</h3>
              <div className="mt-2 flex flex-col gap-3">
                {group.items.map((item) => {
                  const summary = summarizePayload(item)
                  const acting = actingId === item.item_id
                  return (
                    <article key={item.item_id} className="rounded-xl border border-stone-700 bg-stone-900 p-3">
                      <div className="flex items-start justify-between gap-2">
                        <p className="text-sm font-medium text-stone-100">{item.title || item.item_id}</p>
                        <span className="shrink-0 rounded-full border border-stone-600/40 bg-stone-700/60 px-2 py-0.5 text-[11px] text-stone-300">
                          {kindLabel(item.item_kind)} · {item.status}
                        </span>
                      </div>
                      {summary.length > 0 && (
                        <dl className="mt-2 space-y-1">
                          {summary.map((line, i) => (
                            <p key={i} className="text-sm leading-snug text-stone-300">
                              {line}
                            </p>
                          ))}
                        </dl>
                      )}
                      {item.item_kind === 'note' && (
                        <p className="mt-2 text-xs text-stone-500">
                          A verdict here decides the note itself only — accept keeps the note,
                          reject dismisses it. It does not decide anything the note points to.
                        </p>
                      )}
                      <div className="mt-3 grid grid-cols-3 gap-2">
                        {VERDICTS.map(({ verdict, label }) => (
                          <button
                            key={verdict}
                            type="button"
                            disabled={acting}
                            onClick={() => applyVerdict(item, verdict)}
                            className="min-h-[44px] rounded-md border border-stone-600 bg-stone-800 px-3 text-sm font-medium text-stone-200 disabled:opacity-50"
                          >
                            {label}
                          </button>
                        ))}
                      </div>
                    </article>
                  )
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  )
}
