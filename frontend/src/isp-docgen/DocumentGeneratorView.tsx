import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import type { CurrentUser } from '../auth/session'
import {
  addGoal,
  addInput,
  addInputPdf,
  applyProposal,
  confirmIdentityLink,
  createProject,
  deleteInput,
  deleteProject,
  discuss,
  dismissIdentityCandidate,
  editElement,
  editHeader,
  editSection,
  exportUrl,
  generate,
  getDraft,
  getInputRestored,
  getProject,
  listMessages,
  listProjects,
  markReviewed,
  moveCategory,
  moveGoal,
  removeCategory,
  removeGoal,
  renameCategory,
  retryDiscuss,
  retrySection,
  scaffoldDraft,
  setSelectionOverrides,
  supersedeDraft,
  updateGoal,
  type DiscussResult,
  type DocGenDraft,
  type DocGenMessage,
  type DocGenProject,
  type DocGenProjectDetail,
  type DocGenProposal,
  type DocGenSection,
  type DispatchResolution,
  type SelectionOverrides,
  type WithheldInput,
} from './api'
import {
  HEADER_FIELD_DEFS,
  INPUT_TYPE_OPTIONS,
  OVERRIDE_OPTIONS,
  canRetrySection,
  captureFormatLabel,
  caseloadIndicators,
  deletionNoticeText,
  dispatchText,
  goalCategories,
  inputStatusText,
  isCanonicalSections,
  isPdfFileName,
  numberedGoals,
  proposalSummary,
  restrictionText,
  restrictionsForOverride,
  sectionStatusLabel,
  sectionToEditableText,
  selectionStateFor,
  withheldText,
  type CaseloadIndicatorKind,
} from './docgenLogic'

type Props = {
  user: CurrentUser | null
  onBack: () => void
}

const inputCls =
  'w-full bg-slate-800 border border-slate-600 rounded-lg px-3 py-2 text-sm text-slate-100 placeholder-slate-500'
const btnCls =
  'min-h-[44px] px-4 py-2 rounded-lg text-sm bg-amber-600 text-white hover:bg-amber-500 disabled:opacity-50'
const ghostBtnCls =
  'min-h-[44px] px-4 py-2 rounded-lg text-sm bg-slate-600 text-slate-100 hover:bg-slate-500 disabled:opacity-50'

/** Caseload chip styling by kind. Reviewed (an attested fact) is a
 * solid emerald chip; ready-for-review (a derived state) is an amber
 * outline — the two must never look alike. */
function indicatorChipCls(kind: CaseloadIndicatorKind): string {
  switch (kind) {
    case 'reviewed':
      return 'bg-emerald-700 border-emerald-500 text-emerald-50 font-semibold'
    case 'reviewed-changed':
      return 'bg-emerald-950 border-amber-500 text-emerald-100 font-semibold'
    case 'review':
      return 'bg-transparent border-amber-500 text-amber-300'
    case 'answers':
      return 'bg-slate-800 border-slate-500 text-slate-200'
    default:
      return 'bg-slate-800 border-slate-600 text-slate-300'
  }
}

/**
 * The ISP Document Generator page (founder direction 2026-12-09):
 * the founder uploads documents for one person; the system washes
 * them automatically, determines what may be processed where, and
 * allocates the work accordingly. Discuss the material (the system
 * works from washed representations only), generate a populated
 * draft in the ILS or TDS format, review and edit it, and export the
 * finished working document — with identifiers restored into the
 * founder's own export, never sent to a model.
 */
export function DocumentGeneratorView({ user, onBack }: Props) {
  const [projects, setProjects] = useState<DocGenProject[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [detail, setDetail] = useState<DocGenProjectDetail | null>(null)
  const [messages, setMessages] = useState<DocGenMessage[]>([])
  const [drafts, setDrafts] = useState<Record<string, DocGenDraft | null>>({})
  const [activeService, setActiveService] = useState<string>('ILS')
  const [error, setError] = useState<string | null>(null)
  const [deleteNotice, setDeleteNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  // forms
  const [newLabel, setNewLabel] = useState('')
  const [newServices, setNewServices] = useState<string[]>(['ILS'])
  const [inType, setInType] = useState('prev-isp')
  const [inPeriod, setInPeriod] = useState('')
  const [inSource, setInSource] = useState('')
  const [inFilename, setInFilename] = useState('')
  const [inText, setInText] = useState('')
  const [inOverride, setInOverride] = useState('automatic')
  const [discussDispatch, setDiscussDispatch] = useState<DispatchResolution | null>(null)
  const [discussWithheld, setDiscussWithheld] = useState<WithheldInput[]>([])
  const [discussLimitation, setDiscussLimitation] = useState<string | null>(null)
  const [discussReplyFailed, setDiscussReplyFailed] = useState(false)
  const [discussProposals, setDiscussProposals] = useState<DocGenProposal[]>([])
  const [pdfFile, setPdfFile] = useState<File | null>(null)
  const [chatText, setChatText] = useState('')
  const [editingIdx, setEditingIdx] = useState<number | null>(null)
  const [editText, setEditText] = useState('')
  // Canonical document editing state: header form, one goal element
  // at a time, and the add-goal form.
  const [headerEditing, setHeaderEditing] = useState(false)
  const [headerValues, setHeaderValues] = useState<Record<string, string>>({})
  const [elementEdit, setElementEdit] = useState<{
    index: number
    element: 'goal' | 'baseline' | 'indicators'
  } | null>(null)
  const [elementText, setElementText] = useState('')
  const [elementLines, setElementLines] = useState<string[]>([])
  const [elementPending, setElementPending] = useState(false)
  const [newGoalCategory, setNewGoalCategory] = useState('')
  const [newGoalTitle, setNewGoalTitle] = useState('')
  // Working packet per-input text view: washed is the default; the
  // restored text is fetched lazily, per input, on explicit request
  // and held only in this session's memory (never stored).
  const [inputViewMode, setInputViewMode] = useState<Record<string, 'washed' | 'restored'>>({})
  const [restoredTexts, setRestoredTexts] = useState<Record<string, string>>({})
  const fileRef = useRef<HTMLInputElement>(null)

  const fail = (e: unknown) => setError(e instanceof Error ? e.message : String(e))

  const refreshProjects = useCallback(async (keepSelection = true) => {
    try {
      const { projects: rows } = await listProjects()
      setProjects(rows)
      setSelectedId((cur) => {
        if (keepSelection && cur && rows.some((r) => r.id === cur)) return cur
        return rows[0]?.id ?? null
      })
    } catch (e) {
      fail(e)
    }
  }, [])

  useEffect(() => {
    void refreshProjects(false)
  }, [refreshProjects])

  const loadProject = useCallback(async (id: string) => {
    try {
      const [d, msgs] = await Promise.all([getProject(id), listMessages(id)])
      setDetail(d)
      setMessages(msgs.messages)
      setDiscussDispatch(null)
      setDiscussWithheld([])
      setDiscussLimitation(null)
      setDiscussReplyFailed(false)
      setDiscussProposals([])
      setHeaderEditing(false)
      setElementEdit(null)
      setActiveService((cur) => (d.services.includes(cur) ? cur : d.services[0] ?? 'ILS'))
      const next: Record<string, DocGenDraft | null> = {}
      for (const svc of d.services) {
        try {
          next[svc] = await getDraft(id, svc)
        } catch {
          next[svc] = null
        }
      }
      setDrafts(next)
    } catch (e) {
      fail(e)
    }
  }, [])

  useEffect(() => {
    if (selectedId) void loadProject(selectedId)
    else {
      setDetail(null)
      setMessages([])
      setDrafts({})
    }
  }, [selectedId, loadProject])

  async function onCreateProject() {
    setError(null)
    try {
      const created = await createProject(newLabel.trim(), newServices)
      setNewLabel('')
      await refreshProjects()
      setSelectedId(created.id)
    } catch (e) {
      fail(e)
    }
  }

  async function onAddInput() {
    if (!detail) return
    setError(null)
    setBusy('input')
    try {
      if (pdfFile) {
        // A PDF is uploaded as a file: the server extracts its text
        // in-process and the system washes it automatically — the
        // same protected path as pasted text. The PDF itself is not
        // retained. The same optional protection override applies.
        await addInputPdf(detail.id, pdfFile, {
          input_type: inType,
          period: inPeriod.trim(),
          source: inSource.trim(),
          restrictions: restrictionsForOverride(inOverride),
        })
        setPdfFile(null)
      } else {
        await addInput(detail.id, {
          filename: inFilename.trim() || 'pasted-text',
          input_type: inType,
          period: inPeriod.trim(),
          source: inSource.trim(),
          text: inText,
          restrictions: restrictionsForOverride(inOverride),
        })
      }
      setInText('')
      setInFilename('')
      await loadProject(detail.id)
      await refreshProjects()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  /** Identity decisions: confirm a proposed link (the forms are
   * one person) or keep a candidate's forms separate. Either way
   * the project reloads — a confirmation can also fill the
   * canonical header's name field. */
  async function onConfirmIdentity(candidateKey: string) {
    if (!detail) return
    setError(null)
    setBusy('identity')
    try {
      await confirmIdentityLink(detail.id, candidateKey)
      await loadProject(detail.id)
      await refreshProjects()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  async function onDismissIdentity(candidateKey: string) {
    if (!detail) return
    setError(null)
    setBusy('identity')
    try {
      await dismissIdentityCandidate(detail.id, candidateKey)
      await loadProject(detail.id)
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  function applyDiscussResult(out: DiscussResult) {
    setMessages(out.messages)
    setDiscussDispatch(out.dispatch)
    setDiscussWithheld(out.withheld_inputs)
    setDiscussLimitation(out.limitation ?? null)
    setDiscussReplyFailed(Boolean(out.reply_failed))
    setDiscussProposals(out.proposals ?? [])
  }

  async function onDiscuss() {
    if (!detail || !chatText.trim()) return
    setError(null)
    setBusy('discuss')
    try {
      const out = await discuss(detail.id, chatText.trim())
      applyDiscussResult(out)
      setChatText('')
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  /** Re-run the reply for the latest message after an empty reply.
   * The message already stands in the working packet — nothing is
   * re-sent; only the model turn runs again. */
  async function onRetryDiscuss() {
    if (!detail) return
    setError(null)
    setBusy('discuss')
    try {
      const out = await retryDiscuss(detail.id)
      applyDiscussResult(out)
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  async function onGenerate() {
    if (!detail) return
    setError(null)
    setBusy('generate')
    try {
      const draft = await generate(detail.id, activeService)
      setDrafts((cur) => ({ ...cur, [activeService]: draft }))
      await refreshProjects()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  async function onRetrySection(idx: number) {
    if (!detail) return
    setError(null)
    setBusy(`retry-${idx}`)
    try {
      const draft = await retrySection(detail.id, activeService, idx)
      setDrafts((cur) => ({ ...cur, [activeService]: draft }))
      await refreshProjects()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  async function onSaveEdit() {
    if (!detail || editingIdx == null) return
    setError(null)
    setBusy('edit')
    try {
      const draft = await editSection(detail.id, activeService, editingIdx, editText)
      setDrafts((cur) => ({ ...cur, [activeService]: draft }))
      setEditingIdx(null)
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  /** Start a draft WITHOUT inference: the deterministic scaffold so
   * writing, pasting and editing work from minute one — with or
   * without material, with or without an eligible model. The
   * canonical document is the primary start; the previous section
   * format remains available as the secondary choice. */
  async function onScaffold(format: 'legacy' | 'canonical') {
    if (!detail) return
    setError(null)
    setBusy('scaffold')
    try {
      const draft = await scaffoldDraft(detail.id, activeService, format)
      setDrafts((cur) => ({ ...cur, [activeService]: draft }))
      await refreshProjects()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  /** Run one canonical-document operation and adopt the returned
   * draft. Returns whether it succeeded, so callers can clear their
   * local form state only on success. */
  async function runDraft(
    key: string,
    thunk: () => Promise<DocGenDraft>,
    service: string = activeService,
  ): Promise<boolean> {
    if (!detail) return false
    setError(null)
    setBusy(key)
    try {
      const next = await thunk()
      setDrafts((cur) => ({ ...cur, [service]: next }))
      await refreshProjects()
      return true
    } catch (e) {
      fail(e)
      return false
    } finally {
      setBusy(null)
    }
  }

  /** Archive-and-supersede, on the founder's explicit action only:
   * the legacy draft is preserved on its own record and the
   * canonical document becomes the working draft. */
  async function onSupersede() {
    if (!detail) return
    if (
      !window.confirm(
        'Move this draft to the canonical document? The current draft will be preserved as an archived draft and will stay exportable.',
      )
    ) {
      return
    }
    await runDraft('supersede', () => supersedeDraft(detail.id, activeService))
  }

  async function onSaveHeader() {
    if (!detail) return
    const ok = await runDraft('header', () =>
      editHeader(detail.id, activeService, headerValues),
    )
    if (ok) setHeaderEditing(false)
  }

  function startElementEdit(
    section: DocGenSection,
    index: number,
    element: 'goal' | 'baseline' | 'indicators',
  ) {
    setElementEdit({ index, element })
    setElementText(
      element === 'goal'
        ? (section.goal_text ?? '')
        : (section.baseline_text ?? ''),
    )
    setElementLines(section.indicators ?? [])
    setElementPending(!!section.baseline_pending)
  }

  async function onSaveElement() {
    if (!detail || !elementEdit) return
    const { index, element } = elementEdit
    const ok = await runDraft('element', () =>
      editElement(
        detail.id,
        activeService,
        index,
        element === 'indicators'
          ? { element, lines: elementLines.filter((l) => l.trim() !== '') }
          : element === 'baseline'
            ? { element, text: elementText, baseline_pending: elementPending }
            : { element, text: elementText },
      ),
    )
    if (ok) setElementEdit(null)
  }

  async function onAddGoal() {
    if (!detail || !newGoalTitle.trim()) return
    const ok = await runDraft('add-goal', () =>
      addGoal(detail.id, activeService, newGoalCategory.trim(), newGoalTitle.trim()),
    )
    if (ok) setNewGoalTitle('')
  }

  /** Apply ONE discussion proposal the founder explicitly accepted.
   * An unaccepted proposal is stored nowhere and changes nothing. */
  async function onApplyProposal(proposal: DocGenProposal, idx: number) {
    if (!detail) return
    const service =
      proposal.service && detail.services.includes(proposal.service)
        ? proposal.service
        : activeService
    const ok = await runDraft(
      `proposal-${idx}`,
      () => applyProposal(detail.id, service, proposal),
      service,
    )
    if (ok) {
      setDiscussProposals((cur) => cur.filter((_, i) => i !== idx))
    }
  }

  /** Record completed professional review — an attested fact, set
   * only by this explicit action. */
  async function onMarkReviewed() {
    if (!detail) return
    setError(null)
    setBusy('reviewed')
    try {
      const draft = await markReviewed(detail.id, activeService)
      setDrafts((cur) => ({ ...cur, [activeService]: draft }))
      await refreshProjects()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  /** Show one input's restored text: fetched on request, shown only
   * here, never stored. The washed view stays one tap away. */
  async function onShowRestored(inputId: string) {
    if (!detail) return
    setError(null)
    if (restoredTexts[inputId] == null) {
      try {
        const out = await getInputRestored(detail.id, inputId)
        setRestoredTexts((cur) => ({ ...cur, [inputId]: out.text }))
      } catch (e) {
        fail(e)
        return
      }
    }
    setInputViewMode((cur) => ({ ...cur, [inputId]: 'restored' }))
  }

  /** Record one input's selection state for a section (auto /
   * include-only / excluded). Takes effect on the next generation
   * or retry of that section; no overrides = established selection. */
  async function onSelectionChange(
    sectionIdx: number,
    inputId: string,
    mode: 'auto' | 'only' | 'excluded',
  ) {
    if (!detail || !draft) return
    const current: SelectionOverrides = draft.sections[sectionIdx]?.selection_overrides ?? {
      exclude_input_ids: [],
      include_input_ids: [],
    }
    let exclude = current.exclude_input_ids.filter((x) => x !== inputId)
    let include = current.include_input_ids.filter((x) => x !== inputId)
    if (mode === 'excluded') exclude = [...exclude, inputId]
    if (mode === 'only') include = [...include, inputId]
    setError(null)
    setBusy(`selection-${sectionIdx}`)
    try {
      const next = await setSelectionOverrides(detail.id, activeService, sectionIdx, {
        exclude_input_ids: exclude,
        include_input_ids: include,
      })
      setDrafts((cur) => ({ ...cur, [activeService]: next }))
    } catch (e) {
      fail(e)
    } finally {
      setBusy(null)
    }
  }

  const draft = drafts[activeService] ?? null

  const canonicalDraft = !!draft && isCanonicalSections(draft.sections)
  const headerSection = canonicalDraft
    ? draft.sections.find((s) => s.kind === 'header')
    : undefined
  const goalEntries = canonicalDraft ? numberedGoals(draft.sections) : []
  const goalRows = goalEntries.map((entry, i) => ({
    ...entry,
    showCategory:
      i === 0 || entry.section.category !== goalEntries[i - 1].section.category,
  }))

  // Material-selection candidates for the active draft's sections:
  // the project's washed inputs, plus the discussion itself when the
  // founder has contributed messages (discussion counts as current
  // material and can be overridden like any input).
  const selectionCandidates: { id: string; label: string }[] = detail
    ? [
        ...detail.inputs
          .filter((i) => i.status === 'washed')
          .map((i) => ({ id: i.id, label: i.filename })),
        ...(messages.some((m) => m.role === 'founder')
          ? [{ id: 'discussion', label: 'Discussion with the professional' }]
          : []),
      ]
    : []

  const draftPopulated = draft
    ? draft.sections.filter(
        (s) => s.edited_text != null || s.status === 'complete' || s.status === 'preliminary-only',
      ).length
    : 0
  const draftReadyForReview =
    !!draft && draft.sections.length > 0 && draftPopulated >= draft.sections.length

  return (
    <div className="flex-1 overflow-auto p-6 max-w-6xl mx-auto space-y-6 w-full">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">
            Document generator — ISP (ILS / TDS)
          </h1>
        </div>
        <button type="button" onClick={onBack} className={ghostBtnCls}>
          Back to Settings
        </button>
      </div>

      {error && (
        <p className="text-sm text-red-300 border border-red-800 bg-red-950/40 rounded-lg px-3 py-2">
          {error}
        </p>
      )}

      {deleteNotice && (
        <p className="text-sm text-slate-300 border border-slate-700 bg-slate-900 rounded-lg px-3 py-2">
          {deleteNotice}
        </p>
      )}

      <div className="grid gap-6 md:grid-cols-[280px_1fr] items-start">
        {/* Roster */}
        <section className="border border-slate-700 rounded-lg p-4 space-y-3">
          <h2 className="text-base font-semibold text-slate-100">People in progress</h2>
          {projects.length === 0 && (
            <p className="text-sm text-slate-400">No documents yet. Start one below.</p>
          )}
          <ul className="space-y-2">
            {projects.map((p) => (
              <li key={p.id}>
                <button
                  type="button"
                  onClick={() => {
                    setDeleteNotice(null)
                    setSelectedId(p.id)
                  }}
                  className={`w-full text-left px-3 py-2 rounded-lg text-sm border ${
                    p.id === selectedId
                      ? 'border-amber-500 bg-slate-800 text-slate-100'
                      : 'border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800'
                  }`}
                >
                  <span className="block font-medium">{p.label}</span>
                  <span className="block text-xs text-slate-400">
                    {p.services.join(' + ')}
                    {p.drafts &&
                      Object.entries(p.drafts).map(([svc, s]) => (
                        <span key={svc}>
                          {' · '}
                          {svc}: {s.complete}/{s.total} populated, {s.incomplete} incomplete
                        </span>
                      ))}
                  </span>
                  {/* Caseload indicators: a SET of coexisting facts
                      per service — never a single pipeline stage.
                      Reviewed (attested) renders distinctly from
                      ready-for-review (derived). */}
                  {p.services.map((svc) => {
                    const inds = caseloadIndicators(p.drafts?.[svc], p.inputs)
                    if (inds.length === 0) return null
                    return (
                      <span key={svc} className="mt-1 flex flex-wrap gap-1">
                        {inds.map((ind) => (
                          <span
                            key={`${svc}-${ind.kind}`}
                            className={`text-[11px] px-2 py-0.5 rounded-full border ${indicatorChipCls(ind.kind)}`}
                          >
                            {svc} · {ind.label}
                          </span>
                        ))}
                      </span>
                    )
                  })}
                </button>
              </li>
            ))}
          </ul>
          <div className="border-t border-slate-700 pt-3 space-y-2">
            <label className="block text-xs text-slate-400">
              New person
              <input
                className={inputCls}
                value={newLabel}
                onChange={(e) => setNewLabel(e.target.value)}
                placeholder="e.g. Daniel R."
              />
            </label>
            <div className="flex gap-4 text-sm text-slate-300">
              {['ILS', 'TDS'].map((svc) => (
                <label key={svc} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={newServices.includes(svc)}
                    onChange={(e) =>
                      setNewServices((cur) =>
                        e.target.checked ? [...cur, svc] : cur.filter((s) => s !== svc),
                      )
                    }
                  />
                  {svc}
                </label>
              ))}
            </div>
            <button
              type="button"
              className={btnCls}
              disabled={!newLabel.trim() || newServices.length === 0}
              onClick={() => void onCreateProject()}
            >
              Start document
            </button>
          </div>
        </section>

        {/* Workspace */}
        {detail ? (
          <div className="space-y-6 min-w-0">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg font-semibold text-slate-100">{detail.label}</h2>
              <button
                type="button"
                className="text-xs text-slate-400 underline"
                onClick={() => {
                  if (window.confirm('Delete this document workspace and everything in it?')) {
                    void deleteProject(detail.id).then(async (res) => {
                      setSelectedId(null)
                      setDeleteNotice(deletionNoticeText(res.receipt))
                      await refreshProjects(false)
                    })
                  }
                }}
              >
                Delete workspace
              </button>
            </div>

            {/* Working packet (left) and draft (right): the packet —
                source material plus the professional's own
                contributions — sits beside the document it feeds.
                Stacks on small screens, packet first. */}
            <div className="grid gap-6 xl:grid-cols-2 items-start">
            <div className="space-y-6 min-w-0">
            {/* Inputs */}
            <section className="border border-slate-700 rounded-lg p-4 space-y-3">
              <h3 className="text-base font-semibold text-slate-100">Material</h3>
              {detail.inputs.length === 0 && (
                <p className="text-sm text-slate-400">
                  Nothing uploaded yet. Add any documents you have — a previous
                  plan, an IPP, notes — or start with the discussion below.
                </p>
              )}
              <ul className="space-y-2">
                {detail.inputs.map((inp) => (
                  <li key={inp.id} className="border border-slate-700 rounded-lg px-3 py-2">
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="font-medium text-slate-100">{inp.filename}</span>
                      <span className="text-xs px-2 py-0.5 rounded bg-slate-700 text-slate-200">
                        {inp.input_type}
                      </span>
                      <span className="text-xs px-2 py-0.5 rounded bg-slate-700 text-slate-200">
                        {inp.historical ? 'Historical' : 'Current'}
                      </span>
                      {captureFormatLabel(inp) && (
                        <span className="text-xs px-2 py-0.5 rounded bg-slate-700 text-slate-200">
                          {captureFormatLabel(inp)}
                        </span>
                      )}
                      {inp.period && <span className="text-xs text-slate-400">{inp.period}</span>}
                      <button
                        type="button"
                        className="ml-auto text-xs text-slate-400 underline"
                        onClick={() => void deleteInput(detail.id, inp.id).then(() => loadProject(detail.id))}
                      >
                        Remove
                      </button>
                    </div>
                    <p
                      className={`text-xs mt-1 ${inp.status === 'refused' ? 'text-red-300' : 'text-emerald-300'}`}
                    >
                      {inputStatusText(inp)}
                    </p>
                    <p className="text-xs mt-1 text-slate-400">{restrictionText(inp.restrictions)}</p>
                    {inp.washed_text != null && (
                      <details className="mt-2">
                        <summary className="text-xs text-slate-400 cursor-pointer">
                          View text
                        </summary>
                        {/* Washed is the default view. The restored
                            view is per-input and explicit: fetched on
                            request for your own viewing, shown only
                            here, never stored. */}
                        <div className="mt-2 flex gap-1">
                          <button
                            type="button"
                            className={`px-2 py-1 rounded text-xs border ${
                              (inputViewMode[inp.id] ?? 'washed') === 'washed'
                                ? 'border-amber-500 bg-slate-800 text-slate-100'
                                : 'border-slate-700 text-slate-300'
                            }`}
                            onClick={() =>
                              setInputViewMode((cur) => ({ ...cur, [inp.id]: 'washed' }))
                            }
                          >
                            Washed
                          </button>
                          <button
                            type="button"
                            className={`px-2 py-1 rounded text-xs border ${
                              inputViewMode[inp.id] === 'restored'
                                ? 'border-amber-500 bg-slate-800 text-slate-100'
                                : 'border-slate-700 text-slate-300'
                            }`}
                            onClick={() => void onShowRestored(inp.id)}
                          >
                            Restored
                          </button>
                        </div>
                        <pre className="mt-2 whitespace-pre-wrap text-xs text-slate-300 bg-slate-900 border border-slate-700 rounded-lg p-3 max-h-64 overflow-auto">
                          {inputViewMode[inp.id] === 'restored'
                            ? (restoredTexts[inp.id] ?? 'Loading…')
                            : inp.washed_text}
                        </pre>
                      </details>
                    )}
                  </li>
                ))}
              </ul>
              <div className="border-t border-slate-700 pt-3 grid gap-2 md:grid-cols-2">
                <label className="block text-xs text-slate-400">
                  Kind
                  <select className={inputCls} value={inType} onChange={(e) => setInType(e.target.value)}>
                    {INPUT_TYPE_OPTIONS.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-xs text-slate-400">
                  Period
                  <input
                    className={inputCls}
                    value={inPeriod}
                    onChange={(e) => setInPeriod(e.target.value)}
                    placeholder="e.g. October 2026"
                  />
                </label>
                <label className="block text-xs text-slate-400">
                  File name
                  <input
                    className={inputCls}
                    value={inFilename}
                    onChange={(e) => setInFilename(e.target.value)}
                    placeholder="e.g. notes.txt"
                  />
                </label>
                <label className="block text-xs text-slate-400">
                  Source
                  <input className={inputCls} value={inSource} onChange={(e) => setInSource(e.target.value)} />
                </label>
                <details className="md:col-span-2 text-xs text-slate-400">
                  <summary className="cursor-pointer text-slate-400">
                    Advanced — protection override (optional)
                  </summary>
                  <label className="block mt-2">
                    <select
                      className={inputCls}
                      value={inOverride}
                      onChange={(e) => setInOverride(e.target.value)}
                    >
                      {OVERRIDE_OPTIONS.map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </details>
              </div>
              <label className="block text-xs text-slate-400">
                Document text
                <textarea
                  className={`${inputCls} min-h-[120px]`}
                  value={inText}
                  onChange={(e) => setInText(e.target.value)}
                  placeholder="Paste the document or notes here…"
                />
              </label>
              {pdfFile && (
                <p className="text-xs text-slate-300 border border-slate-700 rounded-lg px-3 py-2">
                  PDF staged: <span className="font-medium">{pdfFile.name}</span>{' '}
                  <button
                    type="button"
                    className="underline text-slate-400"
                    onClick={() => {
                      setPdfFile(null)
                      setInFilename('')
                    }}
                  >
                    Clear
                  </button>
                </p>
              )}
              <div className="flex gap-2 items-center">
                <button
                  type="button"
                  className={btnCls}
                  disabled={busy === 'input' || (!inText.trim() && !pdfFile)}
                  onClick={() => void onAddInput()}
                >
                  {busy === 'input' ? 'Uploading…' : 'Upload document'}
                </button>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".txt,.md,.text,.pdf,text/plain,text/markdown,application/pdf"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    e.target.value = ''
                    if (!f) return
                    setInFilename(f.name)
                    if (isPdfFileName(f.name)) {
                      // PDFs are never read as text in the browser —
                      // the file itself is uploaded for server-side
                      // extraction into the same capture path.
                      setPdfFile(f)
                      setInText('')
                    } else {
                      setPdfFile(null)
                      void f.text().then(setInText)
                    }
                  }}
                />
                <button type="button" className={ghostBtnCls} onClick={() => fileRef.current?.click()}>
                  Choose file
                </button>
              </div>
            </section>

            {/* Identity links: name forms of the document's
                subject that may be one person. The system proposes
                the subject only — other people in the material are
                never proposed or named here — and only the
                founder's confirmation links the forms. Rendered
                only when there is something to decide or a link
                stands. */}
            {detail.identity &&
              (detail.identity.candidates.length > 0 ||
                detail.identity.links.length > 0) && (
                <section className="border border-slate-700 rounded-lg p-4 space-y-3">
                  <h3 className="text-base font-semibold text-slate-100">
                    Names in the material
                  </h3>
                  {detail.identity.candidates.map((cand) => (
                    <div
                      key={cand.key}
                      className="border border-slate-700 rounded-lg px-3 py-2 space-y-2"
                    >
                      <p className="text-sm text-slate-200">
                        These forms may be the same person:
                      </p>
                      <ul className="text-sm text-slate-100 space-y-1">
                        {cand.forms.map((f) => (
                          <li key={`${f.input_id}-${f.token}`}>
                            {f.form}
                            <span className="text-xs text-slate-400">
                              {' '}
                              — {f.filename}
                            </span>
                          </li>
                        ))}
                      </ul>
                      <p className="text-xs text-slate-400">
                        If they are one person, the document will use the
                        name {cand.canonical_name}.
                      </p>
                      <p className="text-sm text-slate-200">Same person?</p>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          className={btnCls}
                          disabled={busy === 'identity'}
                          onClick={() => void onConfirmIdentity(cand.key)}
                        >
                          Same person
                        </button>
                        <button
                          type="button"
                          className={ghostBtnCls}
                          disabled={busy === 'identity'}
                          onClick={() => void onDismissIdentity(cand.key)}
                        >
                          Keep separate
                        </button>
                      </div>
                    </div>
                  ))}
                  {detail.identity.links.map((link) => (
                    <p key={link.id} className="text-sm text-slate-300">
                      Confirmed as one person:{' '}
                      <span className="text-slate-100">{link.canonical_name}</span>
                      <span className="text-xs text-slate-400">
                        {' '}
                        — from {link.forms.map((f) => f.form).join(' · ')}
                      </span>
                    </p>
                  ))}
                </section>
              )}

            {/* Discussion */}
            <section className="border border-slate-700 rounded-lg p-4 space-y-3">
              <h3 className="text-base font-semibold text-slate-100">Discussion</h3>
              <p className="text-xs text-slate-400">
                What you add here counts as current material for the draft.
              </p>
              <p className="text-xs text-slate-400">
                You are talking with the document-preparation assistant — an
                interim helper, not the Council.
              </p>
              <div className="space-y-2 max-h-80 overflow-auto pr-1">
                {messages.length === 0 && (
                  <p className="text-sm text-slate-400">
                    No discussion yet. Ask what is missing, or supply it.
                  </p>
                )}
                {messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-lg px-3 py-2 text-sm whitespace-pre-wrap ${
                      m.role === 'founder'
                        ? 'bg-slate-800 text-slate-100 ml-8'
                        : 'bg-slate-900 border border-slate-700 text-slate-200 mr-8'
                    }`}
                  >
                    {m.text}
                  </div>
                ))}
              </div>
              {dispatchText(discussDispatch) && (
                <p className="text-xs text-slate-400">{dispatchText(discussDispatch)}</p>
              )}
              {withheldText(discussWithheld) && (
                <p className="text-xs text-amber-300">{withheldText(discussWithheld)}</p>
              )}
              {discussLimitation && !discussReplyFailed && (
                <p className="text-xs text-amber-300">{discussLimitation}</p>
              )}
              {discussReplyFailed && (
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-xs text-amber-300">
                    {discussLimitation ?? 'The reply came back empty.'}
                  </p>
                  <button
                    type="button"
                    className={ghostBtnCls}
                    disabled={busy === 'discuss'}
                    onClick={() => void onRetryDiscuss()}
                  >
                    {busy === 'discuss' ? 'Thinking…' : 'Retry reply'}
                  </button>
                </div>
              )}
              {discussProposals.length > 0 && (
                <div className="border border-slate-700 rounded-lg p-3 space-y-2">
                  <p className="text-xs font-semibold text-slate-300">
                    Suggested for the document
                  </p>
                  <p className="text-xs text-slate-400">
                    Nothing is added unless you apply it.
                  </p>
                  {discussProposals.map((p, i) => (
                    <div
                      key={i}
                      className="flex flex-wrap items-center gap-2 text-sm text-slate-200"
                    >
                      <span className="min-w-0 flex-1">{proposalSummary(p)}</span>
                      <span className="flex gap-2">
                        <button
                          type="button"
                          className="text-xs text-amber-300 underline"
                          disabled={busy === `proposal-${i}`}
                          onClick={() => void onApplyProposal(p, i)}
                        >
                          {busy === `proposal-${i}` ? 'Applying…' : 'Apply'}
                        </button>
                        <button
                          type="button"
                          className="text-xs text-slate-400 underline"
                          onClick={() =>
                            setDiscussProposals((cur) =>
                              cur.filter((_, j) => j !== i),
                            )
                          }
                        >
                          Dismiss
                        </button>
                      </span>
                    </div>
                  ))}
                </div>
              )}
              <div className="flex gap-2 items-start">
                <textarea
                  className={`${inputCls} min-h-[44px]`}
                  value={chatText}
                  onChange={(e) => setChatText(e.target.value)}
                  placeholder="Ask about the material, or add what is missing…"
                />
                <button
                  type="button"
                  className={btnCls}
                  disabled={busy === 'discuss' || !chatText.trim()}
                  onClick={() => void onDiscuss()}
                >
                  {busy === 'discuss' ? 'Thinking…' : 'Send'}
                </button>
              </div>
            </section>

            </div>

            {/* Draft */}
            <div className="min-w-0">
            <section className="border border-slate-700 rounded-lg p-4 space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-semibold text-slate-100">Draft</h3>
                <div className="flex gap-1 ml-2">
                  {detail.services.map((svc) => (
                    <button
                      key={svc}
                      type="button"
                      onClick={() => setActiveService(svc)}
                      className={`px-3 py-1 rounded-lg text-sm border ${
                        svc === activeService
                          ? 'border-amber-500 bg-slate-800 text-slate-100'
                          : 'border-slate-700 text-slate-300'
                      }`}
                    >
                      {svc}
                    </button>
                  ))}
                </div>
                {!draft && (
                  <>
                    <button
                      type="button"
                      className={btnCls}
                      disabled={busy === 'scaffold'}
                      onClick={() => void onScaffold('canonical')}
                    >
                      {busy === 'scaffold' ? 'Starting…' : `Start ${activeService} draft`}
                    </button>
                    <button
                      type="button"
                      className={ghostBtnCls}
                      disabled={busy === 'scaffold'}
                      onClick={() => void onScaffold('legacy')}
                    >
                      Start with the previous section format
                    </button>
                  </>
                )}
                <button
                  type="button"
                  className={draft ? btnCls : ghostBtnCls}
                  disabled={busy === 'generate'}
                  onClick={() => void onGenerate()}
                >
                  {busy === 'generate'
                    ? 'Generating…'
                    : draft
                      ? `Regenerate ${activeService} draft`
                      : `Generate ${activeService} draft`}
                </button>
                {draft && (
                  <>
                    {canonicalDraft ? (
                      <>
                        <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'canonical-md')}>
                          Export ISP .md
                        </a>
                        <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'canonical-html')}>
                          Export ISP .html
                        </a>
                        <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'md')}>
                          Working draft .md
                        </a>
                        <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'html')}>
                          Working draft .html
                        </a>
                      </>
                    ) : (
                      <>
                        <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'md')}>
                          Export .md
                        </a>
                        <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'html')}>
                          Export .html
                        </a>
                        {!draft.archived && (
                          <button
                            type="button"
                            className={ghostBtnCls}
                            disabled={busy === 'supersede'}
                            onClick={() => void onSupersede()}
                          >
                            {busy === 'supersede'
                              ? 'Moving…'
                              : 'Move to the canonical document'}
                          </button>
                        )}
                      </>
                    )}
                    {draft.archived && (
                      <>
                        <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'archived-md')}>
                          Archived draft .md
                        </a>
                        <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'archived-html')}>
                          Archived draft .html
                        </a>
                      </>
                    )}
                    {draft.reviewed_at ? (
                      <>
                        <span
                          className={`text-xs px-2 py-1 rounded-full font-semibold ${
                            draft.review_current === false
                              ? 'bg-transparent border border-amber-500 text-amber-300'
                              : 'bg-emerald-700 text-emerald-50'
                          }`}
                        >
                          Reviewed {new Date(draft.reviewed_at).toLocaleDateString()}
                          {draft.review_current === false ? ' · changed since' : ''}
                        </span>
                        {draft.review_current === false && (
                          <button
                            type="button"
                            className={ghostBtnCls}
                            disabled={busy === 'reviewed'}
                            onClick={() => void onMarkReviewed()}
                          >
                            {busy === 'reviewed' ? 'Recording…' : 'Mark reviewed'}
                          </button>
                        )}
                      </>
                    ) : draftReadyForReview ? (
                      <button
                        type="button"
                        className={ghostBtnCls}
                        disabled={busy === 'reviewed'}
                        onClick={() => void onMarkReviewed()}
                      >
                        {busy === 'reviewed' ? 'Recording…' : 'Mark reviewed'}
                      </button>
                    ) : null}
                  </>
                )}
              </div>
              {draft?.model_errors ? (
                <p className="text-xs text-amber-300">
                  {draft.model_errors} section(s) could not reach the model — marked
                  incomplete. Each can be retried on its own below.
                </p>
              ) : null}
              {draft?.preserved_edited_sections ? (
                <p className="text-xs text-slate-400">
                  {draft.preserved_edited_sections} edited section(s) were kept
                  exactly as edited.
                </p>
              ) : null}
              {draft?.preserved_completed_sections ? (
                <p className="text-xs text-slate-400">
                  {draft.preserved_completed_sections} completed section(s) were
                  kept unchanged.
                </p>
              ) : null}
              {draft?.dispatch_refusals ? (
                <p className="text-xs text-red-300">
                  {draft.dispatch_refusals} section(s) refused by the release
                  evaluation — marked incomplete; nothing was sent. Reasons are
                  stated in each section.
                </p>
              ) : null}
              {draft && dispatchText(draft.dispatch) && (
                <p className="text-xs text-slate-400">{dispatchText(draft.dispatch)}</p>
              )}
              {draft && withheldText(draft.withheld_inputs ?? draft.dispatch?.withheld) && (
                <p className="text-xs text-amber-300">
                  {withheldText(draft.withheld_inputs ?? draft.dispatch?.withheld)}
                </p>
              )}
              {draft?.limitation && (
                <p className="text-xs text-amber-300">{draft.limitation}</p>
              )}
              {draft?.restrictions && (
                <p className="text-xs text-slate-400">{restrictionText(draft.restrictions)}</p>
              )}
              {draft && draft.unresolved_tokens.length > 0 && (
                <p className="text-xs text-amber-300">
                  {draft.unresolved_tokens.length} reference(s) could not be restored —
                  shown as tokens; the section may need a manual edit.
                </p>
              )}
              {!draft && (
                <p className="text-sm text-slate-400">
                  No {activeService} draft yet. “Start draft” opens the writing
                  scaffold right away — no generation needed; you can write and
                  paste every section yourself.
                </p>
              )}
              {draft && canonicalDraft ? (
                <div className="space-y-3">
                  {headerSection && (
                    <HeaderCard
                      section={headerSection}
                      editing={headerEditing}
                      values={headerValues}
                      busy={busy === 'header'}
                      onStart={() => {
                        setHeaderValues({ ...(headerSection.header_fields ?? {}) })
                        setHeaderEditing(true)
                      }}
                      onCancel={() => setHeaderEditing(false)}
                      onSave={() => void onSaveHeader()}
                      onChange={(key, value) =>
                        setHeaderValues((cur) => ({ ...cur, [key]: value }))
                      }
                    />
                  )}
                  {goalRows.map((row) => (
                    <div key={row.index} className="space-y-3">
                      {row.showCategory && (
                        <CategoryHeader
                          category={row.section.category ?? ''}
                          busy={busy}
                          onRename={(oldName, newName) =>
                            void runDraft('category', () =>
                              renameCategory(detail.id, activeService, oldName, newName),
                            )
                          }
                          onMove={(category, direction) =>
                            void runDraft('category', () =>
                              moveCategory(detail.id, activeService, category, direction),
                            )
                          }
                          onRemove={(category) => {
                            if (
                              window.confirm(
                                `Remove the category “${category || 'No category'}” and its goals?`,
                              )
                            ) {
                              void runDraft('category', () =>
                                removeCategory(detail.id, activeService, category),
                              )
                            }
                          }}
                        />
                      )}
                      <GoalCard
                        section={row.section}
                        index={row.index}
                        number={row.number}
                        canMoveUp={row.index > 1}
                        canMoveDown={row.index < draft.sections.length - 1}
                        busy={busy}
                        elementEdit={elementEdit}
                        elementText={elementText}
                        elementLines={elementLines}
                        elementPending={elementPending}
                        candidates={selectionCandidates}
                        selectionBusy={busy === `selection-${row.index}`}
                        onSelectionChange={(inputId, mode) =>
                          void onSelectionChange(row.index, inputId, mode)
                        }
                        onRetry={() => void onRetrySection(row.index)}
                        onUpdate={(changes) =>
                          void runDraft(`goal-${row.index}`, () =>
                            updateGoal(detail.id, activeService, row.index, changes),
                          )
                        }
                        onRemove={() => {
                          if (
                            window.confirm(
                              `Remove goal ${row.number} (${row.section.goal_title || 'untitled'})?`,
                            )
                          ) {
                            void runDraft(`goal-${row.index}`, () =>
                              removeGoal(detail.id, activeService, row.index),
                            )
                          }
                        }}
                        onMove={(newIndex) =>
                          void runDraft(`goal-${row.index}`, () =>
                            moveGoal(detail.id, activeService, row.index, newIndex),
                          )
                        }
                        onStartElement={(element) =>
                          startElementEdit(row.section, row.index, element)
                        }
                        onElementTextChange={setElementText}
                        onElementLinesChange={setElementLines}
                        onElementPendingChange={setElementPending}
                        onSaveElement={() => void onSaveElement()}
                        onCancelElement={() => setElementEdit(null)}
                      />
                    </div>
                  ))}
                  <div className="border border-slate-700 rounded-lg px-3 py-3 space-y-2">
                    <h4 className="text-sm font-semibold text-slate-100">Add a goal</h4>
                    <div className="grid gap-2 md:grid-cols-2">
                      <label className="block text-xs text-slate-400">
                        Category
                        <input
                          className={inputCls}
                          value={newGoalCategory}
                          onChange={(e) => setNewGoalCategory(e.target.value)}
                          placeholder="e.g. Community Access"
                        />
                      </label>
                      <label className="block text-xs text-slate-400">
                        Goal title
                        <input
                          className={inputCls}
                          value={newGoalTitle}
                          onChange={(e) => setNewGoalTitle(e.target.value)}
                          placeholder="e.g. Independent Bus Travel"
                        />
                      </label>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {goalCategories(draft.sections).map((c) => (
                        <button
                          key={c || '(none)'}
                          type="button"
                          className="text-[11px] px-2 py-0.5 rounded-full border border-slate-600 text-slate-300"
                          onClick={() => setNewGoalCategory(c)}
                        >
                          {c || 'No category'}
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      className={btnCls}
                      disabled={busy === 'add-goal' || !newGoalTitle.trim()}
                      onClick={() => void onAddGoal()}
                    >
                      {busy === 'add-goal' ? 'Adding…' : 'Add goal'}
                    </button>
                  </div>
                </div>
              ) : (
                draft &&
                draft.sections.map((s, idx) => (
                  <SectionCard
                    key={s.title}
                    section={s}
                    editing={editingIdx === idx}
                    editText={editText}
                    busy={busy === 'edit'}
                    canRetry={canRetrySection(s)}
                    retryBusy={busy === `retry-${idx}`}
                    candidates={selectionCandidates}
                    selectionBusy={busy === `selection-${idx}`}
                    onSelectionChange={(inputId, mode) =>
                      void onSelectionChange(idx, inputId, mode)
                    }
                    onRetry={() => void onRetrySection(idx)}
                    onEdit={() => {
                      setEditingIdx(idx)
                      setEditText(sectionToEditableText(s))
                    }}
                    onCancel={() => setEditingIdx(null)}
                    onChange={setEditText}
                    onSave={() => void onSaveEdit()}
                  />
                ))
              )}
              {draft && (draft.questions.coaches.length > 0 || draft.questions.client.length > 0) && (
                <div className="border-t border-slate-700 pt-3 grid gap-4 md:grid-cols-2">
                  <div>
                    <h4 className="text-sm font-semibold text-slate-200">Questions for coaches</h4>
                    <ul className="list-disc ml-5 text-sm text-slate-300 space-y-1 mt-1">
                      {draft.questions.coaches.map((q, i) => (
                        <li key={i}>{q}</li>
                      ))}
                      {draft.questions.coaches.length === 0 && <li>(none)</li>}
                    </ul>
                  </div>
                  <div>
                    <h4 className="text-sm font-semibold text-slate-200">Questions for the client</h4>
                    <ul className="list-disc ml-5 text-sm text-slate-300 space-y-1 mt-1">
                      {draft.questions.client.map((q, i) => (
                        <li key={i}>{q}</li>
                      ))}
                      {draft.questions.client.length === 0 && <li>(none)</li>}
                    </ul>
                  </div>
                </div>
              )}
            </section>
            </div>
            </div>
          </div>
        ) : (
          <p className="text-sm text-slate-400">
            {user ? 'Start a document to begin.' : 'Sign in to use the document generator.'}
          </p>
        )}
      </div>
    </div>
  )
}

function SectionCard(props: {
  section: DocGenSection
  editing: boolean
  editText: string
  busy: boolean
  canRetry: boolean
  retryBusy: boolean
  candidates: { id: string; label: string }[]
  selectionBusy: boolean
  onSelectionChange: (inputId: string, mode: 'auto' | 'only' | 'excluded') => void
  onRetry: () => void
  onEdit: () => void
  onCancel: () => void
  onChange: (v: string) => void
  onSave: () => void
}) {
  const s = props.section
  const candidateLabel = (id: string | null): string =>
    props.candidates.find((c) => c.id === id)?.label ?? id ?? 'material'
  const manifestEntries = [
    ...(s.selection?.historical ?? []).map((e) => ({ ...e, bucket: 'Historical' })),
    ...(s.selection?.current ?? []).map((e) => ({ ...e, bucket: 'Current' })),
  ]
  return (
    <article className="border border-slate-700 rounded-lg px-3 py-2">
      <div className="flex items-center gap-2">
        <h4 className="text-sm font-semibold text-slate-100">{s.title}</h4>
        <span
          className={`text-xs px-2 py-0.5 rounded ${
            s.status === 'complete' && s.edited_text == null
              ? 'bg-emerald-900 text-emerald-200'
              : s.status === 'incomplete'
                ? 'bg-red-950 text-red-200'
                : 'bg-slate-700 text-slate-200'
          }`}
        >
          {sectionStatusLabel(s)}
        </span>
        {!props.editing && (
          <span className="ml-auto flex gap-3">
            {props.canRetry && (
              <button
                type="button"
                className="text-xs text-slate-400 underline"
                disabled={props.retryBusy}
                onClick={props.onRetry}
              >
                {props.retryBusy ? 'Retrying…' : 'Retry section'}
              </button>
            )}
            <button type="button" className="text-xs text-slate-400 underline" onClick={props.onEdit}>
              Edit
            </button>
          </span>
        )}
      </div>
      {props.editing ? (
        <div className="mt-2 space-y-2">
          <textarea
            className="w-full bg-slate-800 border border-slate-600 rounded-lg px-3 py-2 text-sm text-slate-100 min-h-[140px]"
            value={props.editText}
            onChange={(e) => props.onChange(e.target.value)}
            placeholder="Write this section…"
          />
          <div className="flex gap-2">
            <button type="button" className={btnCls} disabled={props.busy} onClick={props.onSave}>
              Save edit
            </button>
            <button type="button" className={ghostBtnCls} onClick={props.onCancel}>
              Cancel
            </button>
          </div>
        </div>
      ) : s.edited_text != null ? (
        <p className="text-sm text-slate-200 whitespace-pre-wrap mt-2">{s.edited_text}</p>
      ) : s.status === 'incomplete' ? (
        <div className="mt-2">
          {s.to_establish.length > 0 ? (
            <>
              <p className="text-xs text-slate-400 mt-1">To establish:</p>
              <ul className="list-disc ml-5 text-sm text-slate-300">
                {s.to_establish.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </>
          ) : (
            <p className="text-sm text-slate-400">No material supplied for this section.</p>
          )}
        </div>
      ) : (
        <div className="mt-2 space-y-2 text-sm text-slate-200">
          {s.established.length > 0 && (
            <Group title="Established (current material)" lines={s.established} />
          )}
          {s.historical.length > 0 && (
            <Group title="Historical (prior period)" lines={s.historical} />
          )}
          {s.preliminary.length > 0 && (
            <Group title="Preliminary — requires confirmation" lines={s.preliminary} />
          )}
          {s.changes.map((c, i) => (
            <p key={i} className="border-l-2 border-emerald-700 pl-2">
              <b>Changes from baseline:</b> {c}
            </p>
          ))}
          {s.status === 'preliminary-only' && s.to_establish.length > 0 && (
            <div>
              <p className="text-xs text-slate-400">To establish:</p>
              <ul className="list-disc ml-5">
                {s.to_establish.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
      {!props.editing && s.selection && (
        <div className="mt-3 border-t border-slate-700 pt-2">
          <p className="text-xs font-semibold text-slate-400">
            Material selected for this section
          </p>
          {manifestEntries.length === 0 ? (
            <p className="text-xs text-slate-400 mt-1">
              Nothing selected — no supplied material matched this section.
            </p>
          ) : (
            <ul className="mt-1 space-y-0.5">
              {manifestEntries.map((e, i) => (
                <li key={i} className="text-xs text-slate-300">
                  {candidateLabel(e.input_id)}
                  {e.period ? ` (${e.period})` : ''} · {e.bucket} ·{' '}
                  {e.via === 'heading' ? 'matched by section' : 'matched by content'}
                </li>
              ))}
            </ul>
          )}
          <p className="text-[11px] text-slate-500 mt-1">
            This records selection only — what a governed dispatch actually
            sent is in the dispatch record above, and selection alone does not
            mean material was used in the text.
          </p>
        </div>
      )}
      {!props.editing && props.candidates.length > 0 && (
        <details className="mt-2">
          <summary className="text-xs text-slate-400 cursor-pointer">
            Choose material for this section
          </summary>
          <ul className="mt-2 space-y-1">
            {props.candidates.map((c) => {
              const state = selectionStateFor(c.id, s.selection_overrides)
              return (
                <li key={c.id} className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-slate-200">{c.label}</span>
                  <span className="ml-auto flex gap-1">
                    {(
                      [
                        ['auto', 'Auto'],
                        ['only', 'Include only'],
                        ['excluded', 'Exclude'],
                      ] as const
                    ).map(([mode, label]) => (
                      <button
                        key={mode}
                        type="button"
                        disabled={props.selectionBusy}
                        className={`px-2 py-1 rounded border ${
                          state === mode
                            ? 'border-amber-500 bg-slate-800 text-slate-100'
                            : 'border-slate-700 text-slate-300'
                        }`}
                        onClick={() => props.onSelectionChange(c.id, mode)}
                      >
                        {label}
                      </button>
                    ))}
                  </span>
                </li>
              )
            })}
          </ul>
          <p className="text-[11px] text-slate-500 mt-1">
            Changes apply the next time this section is generated or retried.
            They never change a document's own protection rules.
          </p>
        </details>
      )}
    </article>
  )
}

type GoalElement = 'goal' | 'baseline' | 'indicators'

/** The canonical header block: the document's demographic header,
 * edited field by field. Values arrive restored for the founder's
 * own view; what is stored is their washed form. */
function HeaderCard(props: {
  section: DocGenSection
  editing: boolean
  values: Record<string, string>
  busy: boolean
  onStart: () => void
  onCancel: () => void
  onSave: () => void
  onChange: (key: string, value: string) => void
}) {
  const s = props.section
  const fields = s.header_fields ?? {}
  return (
    <article className="border border-slate-700 rounded-lg px-3 py-2">
      <div className="flex items-center gap-2">
        <h4 className="text-sm font-semibold text-slate-100">Document details</h4>
        <span
          className={`text-xs px-2 py-0.5 rounded ${
            s.status === 'complete'
              ? 'bg-emerald-900 text-emerald-200'
              : s.status === 'incomplete'
                ? 'bg-red-950 text-red-200'
                : 'bg-slate-700 text-slate-200'
          }`}
        >
          {sectionStatusLabel(s)}
        </span>
        {!props.editing && (
          <span className="ml-auto">
            <button
              type="button"
              className="text-xs text-slate-400 underline"
              onClick={props.onStart}
            >
              Edit header
            </button>
          </span>
        )}
      </div>
      {props.editing ? (
        <div className="mt-2 space-y-2">
          <div className="grid gap-2 md:grid-cols-2">
            {HEADER_FIELD_DEFS.map((f) => (
              <label key={f.key} className="block text-xs text-slate-400">
                {f.label}
                <input
                  className={inputCls}
                  value={props.values[f.key] ?? ''}
                  onChange={(e) => props.onChange(f.key, e.target.value)}
                />
              </label>
            ))}
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              className={btnCls}
              disabled={props.busy}
              onClick={props.onSave}
            >
              Save header
            </button>
            <button type="button" className={ghostBtnCls} onClick={props.onCancel}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <dl className="mt-2 grid gap-x-4 gap-y-1 md:grid-cols-2 text-sm">
          {HEADER_FIELD_DEFS.map((f) => (
            <div key={f.key} className="flex gap-2">
              <dt className="text-slate-400 shrink-0">{f.label}:</dt>
              <dd className="text-slate-100">{fields[f.key] || '—'}</dd>
            </div>
          ))}
        </dl>
      )}
    </article>
  )
}

/** A goal category heading with its structure operations: rename
 * (across all its blocks), move the group, or remove it with its
 * goals — each an explicit founder action. */
function CategoryHeader(props: {
  category: string
  busy: string | null
  onRename: (oldName: string, newName: string) => void
  onMove: (category: string, direction: 'up' | 'down') => void
  onRemove: (category: string) => void
}) {
  const [renaming, setRenaming] = useState(false)
  const [name, setName] = useState(props.category)
  const busy = props.busy === 'category'
  return (
    <div className="flex flex-wrap items-center gap-2 pt-2">
      <h4 className="text-sm font-semibold text-amber-200">
        {props.category || 'No category'}
      </h4>
      <span className="ml-auto flex flex-wrap gap-3">
        <button
          type="button"
          className="text-xs text-slate-400 underline"
          disabled={busy}
          onClick={() => props.onMove(props.category, 'up')}
        >
          Move category up
        </button>
        <button
          type="button"
          className="text-xs text-slate-400 underline"
          disabled={busy}
          onClick={() => props.onMove(props.category, 'down')}
        >
          Move category down
        </button>
        <button
          type="button"
          className="text-xs text-slate-400 underline"
          disabled={busy}
          onClick={() => props.onRemove(props.category)}
        >
          Remove category
        </button>
      </span>
      {renaming ? (
        <span className="flex w-full gap-2 mt-1">
          <input
            className={inputCls}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Category name"
          />
          <button
            type="button"
            className={btnCls}
            disabled={busy || !name.trim() || name.trim() === props.category}
            onClick={() => {
              props.onRename(props.category, name.trim())
              setRenaming(false)
            }}
          >
            Save name
          </button>
          <button
            type="button"
            className={ghostBtnCls}
            onClick={() => setRenaming(false)}
          >
            Cancel
          </button>
        </span>
      ) : (
        <span className="w-full">
          <button
            type="button"
            className="text-xs text-slate-400 underline"
            onClick={() => {
              setName(props.category)
              setRenaming(true)
            }}
          >
            Rename category
          </button>
        </span>
      )}
    </div>
  )
}

/** The selection manifest + per-input overrides for one block — the
 * same records the legacy section card shows: selection only, never
 * a claim about exposure or incorporation. */
function BlockSelection(props: {
  section: DocGenSection
  candidates: { id: string; label: string }[]
  selectionBusy: boolean
  onSelectionChange: (inputId: string, mode: 'auto' | 'only' | 'excluded') => void
}) {
  const s = props.section
  const candidateLabel = (id: string | null): string =>
    props.candidates.find((c) => c.id === id)?.label ?? id ?? 'material'
  const manifestEntries = [
    ...(s.selection?.historical ?? []).map((e) => ({ ...e, bucket: 'Historical' })),
    ...(s.selection?.current ?? []).map((e) => ({ ...e, bucket: 'Current' })),
  ]
  return (
    <>
      <div className="mt-3 border-t border-slate-700 pt-2">
        <p className="text-xs font-semibold text-slate-400">
          Material selected for this goal
        </p>
        {manifestEntries.length === 0 ? (
          <p className="text-xs text-slate-400 mt-1">
            Nothing selected — no supplied material matched this goal.
          </p>
        ) : (
          <ul className="mt-1 space-y-0.5">
            {manifestEntries.map((e, i) => (
              <li key={i} className="text-xs text-slate-300">
                {candidateLabel(e.input_id)}
                {e.period ? ` (${e.period})` : ''} · {e.bucket} ·{' '}
                {e.via === 'heading' ? 'matched by section' : 'matched by content'}
              </li>
            ))}
          </ul>
        )}
        <p className="text-[11px] text-slate-500 mt-1">
          This records selection only — what a governed dispatch actually sent
          is in the dispatch record above, and selection alone does not mean
          material was used in the text.
        </p>
      </div>
      {props.candidates.length > 0 && (
        <details className="mt-2">
          <summary className="text-xs text-slate-400 cursor-pointer">
            Choose material for this goal
          </summary>
          <ul className="mt-2 space-y-1">
            {props.candidates.map((c) => {
              const state = selectionStateFor(c.id, s.selection_overrides)
              return (
                <li key={c.id} className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-slate-200">{c.label}</span>
                  <span className="ml-auto flex gap-1">
                    {(
                      [
                        ['auto', 'Auto'],
                        ['only', 'Include only'],
                        ['excluded', 'Exclude'],
                      ] as const
                    ).map(([mode, label]) => (
                      <button
                        key={mode}
                        type="button"
                        disabled={props.selectionBusy}
                        className={`px-2 py-1 rounded border ${
                          state === mode
                            ? 'border-amber-500 bg-slate-800 text-slate-100'
                            : 'border-slate-700 text-slate-300'
                        }`}
                        onClick={() => props.onSelectionChange(c.id, mode)}
                      >
                        {label}
                      </button>
                    ))}
                  </span>
                </li>
              )
            })}
          </ul>
          <p className="text-[11px] text-slate-500 mt-1">
            Changes apply the next time this goal is generated or retried.
            They never change a document's own protection rules.
          </p>
        </details>
      )}
    </>
  )
}

/** One element of a goal block (goal / baseline / indicators) with
 * its provenance flags and its own edit affordance. */
function ElementView(props: {
  title: string
  authored?: boolean
  proposalApplied?: boolean
  onEdit: () => void
  children: ReactNode
}) {
  return (
    <div className="mt-2">
      <div className="flex items-center gap-2">
        <p className="text-xs font-semibold text-slate-400">{props.title}</p>
        {props.authored && (
          <span className="text-[11px] px-2 py-0.5 rounded bg-slate-700 text-slate-200">
            Written by you
          </span>
        )}
        {props.proposalApplied && (
          <span className="text-[11px] px-2 py-0.5 rounded bg-slate-700 text-slate-200">
            Applied from a discussion proposal
          </span>
        )}
        <span className="ml-auto">
          <button
            type="button"
            className="text-xs text-slate-400 underline"
            onClick={props.onEdit}
          >
            Edit
          </button>
        </span>
      </div>
      <div className="mt-1">{props.children}</div>
    </div>
  )
}

/** One canonical goal block: its three distinct elements, its
 * structure operations, and element-level editing. An authored or
 * proposal-applied element is protected from generation overwrite —
 * the flags are shown so that protection is visible. */
function GoalCard(props: {
  section: DocGenSection
  index: number
  number: number
  canMoveUp: boolean
  canMoveDown: boolean
  busy: string | null
  elementEdit: { index: number; element: GoalElement } | null
  elementText: string
  elementLines: string[]
  elementPending: boolean
  candidates: { id: string; label: string }[]
  selectionBusy: boolean
  onSelectionChange: (inputId: string, mode: 'auto' | 'only' | 'excluded') => void
  onRetry: () => void
  onUpdate: (changes: { category?: string; goal_title?: string }) => void
  onRemove: () => void
  onMove: (newIndex: number) => void
  onStartElement: (element: GoalElement) => void
  onElementTextChange: (v: string) => void
  onElementLinesChange: (v: string[]) => void
  onElementPendingChange: (v: boolean) => void
  onSaveElement: () => void
  onCancelElement: () => void
}) {
  const s = props.section
  const [metaEditing, setMetaEditing] = useState(false)
  const [metaCategory, setMetaCategory] = useState(s.category ?? '')
  const [metaTitle, setMetaTitle] = useState(s.goal_title ?? '')
  const editingElement =
    props.elementEdit?.index === props.index ? props.elementEdit.element : null
  const elementBusy = props.busy === 'element'

  const editForm = (element: GoalElement) => (
    <div className="mt-2 space-y-2 border border-slate-600 rounded-lg p-2">
      {element === 'indicators' ? (
        <div className="space-y-2">
          {props.elementLines.map((line, i) => (
            <div key={i} className="flex gap-2">
              <input
                className={inputCls}
                value={line}
                onChange={(e) => {
                  const next = [...props.elementLines]
                  next[i] = e.target.value
                  props.onElementLinesChange(next)
                }}
                placeholder={`Indicator ${i + 1}`}
              />
              <button
                type="button"
                className="text-xs text-slate-400 underline shrink-0"
                onClick={() =>
                  props.onElementLinesChange(
                    props.elementLines.filter((_, j) => j !== i),
                  )
                }
              >
                Remove
              </button>
            </div>
          ))}
          <button
            type="button"
            className="text-xs text-slate-400 underline"
            onClick={() => props.onElementLinesChange([...props.elementLines, ''])}
          >
            Add an indicator
          </button>
        </div>
      ) : (
        <>
          <textarea
            className="w-full bg-slate-800 border border-slate-600 rounded-lg px-3 py-2 text-sm text-slate-100 min-h-[80px]"
            value={props.elementText}
            onChange={(e) => props.onElementTextChange(e.target.value)}
            placeholder={
              element === 'goal' ? 'Write the goal statement…' : 'Write the baseline…'
            }
          />
          {element === 'baseline' && (
            <label className="flex items-start gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={props.elementPending}
                onChange={(e) => props.onElementPendingChange(e.target.checked)}
              />
              Assessment pending — this baseline states what remains to be
              assessed.
            </label>
          )}
        </>
      )}
      <div className="flex gap-2">
        <button
          type="button"
          className={btnCls}
          disabled={elementBusy}
          onClick={props.onSaveElement}
        >
          Save element
        </button>
        <button type="button" className={ghostBtnCls} onClick={props.onCancelElement}>
          Cancel
        </button>
      </div>
    </div>
  )

  return (
    <article className="border border-slate-700 rounded-lg px-3 py-2">
      <div className="flex items-center gap-2">
        <h4 className="text-sm font-semibold text-slate-100">
          Goal {props.number}: {s.goal_title || 'Untitled goal'}
        </h4>
        <span
          className={`text-xs px-2 py-0.5 rounded ${
            s.status === 'complete'
              ? 'bg-emerald-900 text-emerald-200'
              : s.status === 'incomplete'
                ? 'bg-red-950 text-red-200'
                : 'bg-slate-700 text-slate-200'
          }`}
        >
          {sectionStatusLabel(s)}
        </span>
        <span className="ml-auto flex flex-wrap gap-3">
          {canRetrySection(s) && (
            <button
              type="button"
              className="text-xs text-slate-400 underline"
              disabled={props.busy === `retry-${props.index}`}
              onClick={props.onRetry}
            >
              {props.busy === `retry-${props.index}` ? 'Retrying…' : 'Retry goal'}
            </button>
          )}
          <button
            type="button"
            className="text-xs text-slate-400 underline"
            disabled={!props.canMoveUp}
            onClick={() => props.onMove(props.index - 1)}
          >
            Move up
          </button>
          <button
            type="button"
            className="text-xs text-slate-400 underline"
            disabled={!props.canMoveDown}
            onClick={() => props.onMove(props.index + 1)}
          >
            Move down
          </button>
          <button
            type="button"
            className="text-xs text-slate-400 underline"
            onClick={props.onRemove}
          >
            Remove goal
          </button>
        </span>
      </div>
      <p className="text-xs text-slate-400 mt-1">
        Category: {s.category || 'No category'}{' '}
        <button
          type="button"
          className="underline"
          onClick={() => {
            setMetaCategory(s.category ?? '')
            setMetaTitle(s.goal_title ?? '')
            setMetaEditing((cur) => !cur)
          }}
        >
          Edit title / category
        </button>
      </p>
      {metaEditing && (
        <div className="mt-2 space-y-2 border border-slate-600 rounded-lg p-2">
          <div className="grid gap-2 md:grid-cols-2">
            <label className="block text-xs text-slate-400">
              Category
              <input
                className={inputCls}
                value={metaCategory}
                onChange={(e) => setMetaCategory(e.target.value)}
              />
            </label>
            <label className="block text-xs text-slate-400">
              Goal title
              <input
                className={inputCls}
                value={metaTitle}
                onChange={(e) => setMetaTitle(e.target.value)}
              />
            </label>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              className={btnCls}
              disabled={!metaTitle.trim()}
              onClick={() => {
                props.onUpdate({
                  category: metaCategory.trim(),
                  goal_title: metaTitle.trim(),
                })
                setMetaEditing(false)
              }}
            >
              Save
            </button>
            <button
              type="button"
              className={ghostBtnCls}
              onClick={() => setMetaEditing(false)}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      {s.generation?.error && (
        <p className="text-xs text-amber-300 mt-2">
          Generation could not complete for this goal — retry it, or write the
          elements yourself.
        </p>
      )}
      <ElementView
        title="Goal"
        authored={!!s.authored?.goal}
        proposalApplied={!!s.proposal_applied?.goal}
        onEdit={() => props.onStartElement('goal')}
      >
        {s.goal_text ? (
          <p className="text-sm text-slate-200 whitespace-pre-wrap">{s.goal_text}</p>
        ) : (
          <p className="text-sm text-slate-400">Not yet written.</p>
        )}
      </ElementView>
      {editingElement === 'goal' && editForm('goal')}
      <ElementView
        title="Baseline"
        authored={!!s.authored?.baseline}
        proposalApplied={!!s.proposal_applied?.baseline}
        onEdit={() => props.onStartElement('baseline')}
      >
        {s.baseline_text ? (
          <p className="text-sm text-slate-200 whitespace-pre-wrap">
            {s.baseline_text}
            {s.baseline_pending && (
              <span className="ml-2 text-[11px] px-2 py-0.5 rounded border border-amber-500 text-amber-300">
                Assessment pending
              </span>
            )}
          </p>
        ) : (
          <p className="text-sm text-slate-400">Not yet written.</p>
        )}
      </ElementView>
      {editingElement === 'baseline' && editForm('baseline')}
      <ElementView
        title="Progress Indicators"
        authored={!!s.authored?.indicators}
        proposalApplied={!!s.proposal_applied?.indicators}
        onEdit={() => props.onStartElement('indicators')}
      >
        {(s.indicators ?? []).length > 0 ? (
          <ul className="list-disc ml-5 text-sm text-slate-200">
            {(s.indicators ?? []).map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-400">None yet.</p>
        )}
      </ElementView>
      {editingElement === 'indicators' && editForm('indicators')}
      {s.to_establish.length > 0 && (
        <div className="mt-2">
          <p className="text-xs text-slate-400">To establish:</p>
          <ul className="list-disc ml-5 text-sm text-slate-300">
            {s.to_establish.map((q, i) => (
              <li key={i}>{q}</li>
            ))}
          </ul>
        </div>
      )}
      {s.selection && (
        <BlockSelection
          section={s}
          candidates={props.candidates}
          selectionBusy={props.selectionBusy}
          onSelectionChange={props.onSelectionChange}
        />
      )}
    </article>
  )
}

function Group({ title, lines }: { title: string; lines: string[] }) {
  return (
    <div>
      <p className="text-xs font-semibold text-slate-400">{title}</p>
      <ul className="list-disc ml-5">
        {lines.map((x, i) => (
          <li key={i}>{x}</li>
        ))}
      </ul>
    </div>
  )
}
