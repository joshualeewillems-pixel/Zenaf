import { useCallback, useEffect, useRef, useState } from 'react'
import type { CurrentUser } from '../auth/session'
import {
  addInput,
  addInputPdf,
  createProject,
  deleteInput,
  deleteProject,
  discuss,
  editSection,
  exportUrl,
  generate,
  getDraft,
  getProject,
  listMessages,
  listProjects,
  type DocGenDraft,
  type DocGenMessage,
  type DocGenProject,
  type DocGenProjectDetail,
  type DocGenSection,
  type DispatchResolution,
  type WithheldInput,
} from './api'
import {
  INPUT_TYPE_OPTIONS,
  OVERRIDE_OPTIONS,
  captureFormatLabel,
  dispatchText,
  inputStatusText,
  isPdfFileName,
  restrictionText,
  restrictionsForOverride,
  sectionStatusLabel,
  sectionToEditableText,
  withheldText,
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
  const [pdfFile, setPdfFile] = useState<File | null>(null)
  const [chatText, setChatText] = useState('')
  const [editingIdx, setEditingIdx] = useState<number | null>(null)
  const [editText, setEditText] = useState('')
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

  async function onDiscuss() {
    if (!detail || !chatText.trim()) return
    setError(null)
    setBusy('discuss')
    try {
      const out = await discuss(detail.id, chatText.trim())
      setMessages(out.messages)
      setDiscussDispatch(out.dispatch)
      setDiscussWithheld(out.withheld_inputs)
      setDiscussLimitation(out.limitation ?? null)
      setChatText('')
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

  const draft = drafts[activeService] ?? null

  return (
    <div className="flex-1 overflow-auto p-6 max-w-6xl mx-auto space-y-6 w-full">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">
            Document generator — ISP (ILS / TDS)
          </h1>
          <p className="text-sm text-slate-400 mt-1 max-w-3xl">
            Upload documents for one person — the system washes them automatically
            as they arrive: names and identifying details are replaced inside the
            protected environment before anything else happens, and originals are
            not kept. The system determines what each document requires, what must
            be preserved, and where it may be processed — by your external model
            when the material is cleared for it, by a local model when it is not —
            and every dispatch still passes a governed release evaluation first.
            Anything that cannot be processed safely is named here with the
            specific reason; the protection is the system's job, not yours.
            Discuss the material, generate a draft in the ILS or TDS format,
            review and edit it, then export your document with the details
            restored into it. Nothing here trains anything; a section with no
            supplied basis stays incomplete rather than being filled in.
          </p>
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
                  onClick={() => setSelectedId(p.id)}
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
                </button>
              </li>
            ))}
          </ul>
          <div className="border-t border-slate-700 pt-3 space-y-2">
            <label className="block text-xs text-slate-400">
              New person — a working label (kept in your account; never sent to a model)
              <input
                className={inputCls}
                value={newLabel}
                onChange={(e) => setNewLabel(e.target.value)}
                placeholder="e.g. Daniel R. — ILS renewal"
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
                    void deleteProject(detail.id).then(async () => {
                      setSelectedId(null)
                      await refreshProjects(false)
                    })
                  }
                }}
              >
                Delete workspace
              </button>
            </div>

            {/* Inputs */}
            <section className="border border-slate-700 rounded-lg p-4 space-y-3">
              <h3 className="text-base font-semibold text-slate-100">
                Material — washed automatically on upload
              </h3>
              {detail.inputs.length === 0 && (
                <p className="text-sm text-slate-400">
                  Nothing uploaded yet. Add the previous ISP first (it is treated as
                  history), then current observations and notes.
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
                          See exactly what the system works from (identifying details replaced)
                        </summary>
                        <pre className="mt-2 whitespace-pre-wrap text-xs text-slate-300 bg-slate-900 border border-slate-700 rounded-lg p-3 max-h-64 overflow-auto">
                          {inp.washed_text}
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
                  Period (e.g. 2025, or October 2026 — a past year marks it historical)
                  <input className={inputCls} value={inPeriod} onChange={(e) => setInPeriod(e.target.value)} />
                </label>
                <label className="block text-xs text-slate-400">
                  File name
                  <input
                    className={inputCls}
                    value={inFilename}
                    onChange={(e) => setInFilename(e.target.value)}
                    placeholder="previous-isp.txt"
                  />
                </label>
                <label className="block text-xs text-slate-400">
                  Source (where it came from)
                  <input className={inputCls} value={inSource} onChange={(e) => setInSource(e.target.value)} />
                </label>
                <details className="md:col-span-2 text-xs text-slate-400">
                  <summary className="cursor-pointer text-slate-400">
                    Advanced — protection override for this upload (optional)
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
                    <span className="block mt-1 text-slate-500">
                      Optional. The system determines each upload's protection
                      automatically — undetermined material is never cleared for
                      an external model on its own. Use this only to tighten a
                      state, or to explicitly clear material you know may go to
                      an external model. Leaving it on Automatic is the normal
                      flow; nothing here is required.
                    </span>
                  </label>
                </details>
              </div>
              <label className="block text-xs text-slate-400">
                Document text — paste it, or choose a text or PDF file
                <textarea
                  className={`${inputCls} min-h-[120px]`}
                  value={inText}
                  onChange={(e) => setInText(e.target.value)}
                  placeholder="Paste the document or notes here…"
                />
              </label>
              {pdfFile && (
                <p className="text-xs text-slate-300 border border-slate-700 rounded-lg px-3 py-2">
                  PDF staged: <span className="font-medium">{pdfFile.name}</span> — on
                  upload the system extracts its text on this server and washes it
                  automatically; the PDF itself is not kept.{' '}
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
                  Choose a file (text or PDF)
                </button>
              </div>
            </section>

            {/* Discussion */}
            <section className="border border-slate-700 rounded-lg p-4 space-y-3">
              <h3 className="text-base font-semibold text-slate-100">Discuss the material</h3>
              <p className="text-xs text-slate-400">
                Your messages are processed and protected automatically, just like
                uploads — write naturally. What you establish here feeds the next
                generation as current material.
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
              {discussLimitation && (
                <p className="text-xs text-amber-300">{discussLimitation}</p>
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

            {/* Draft */}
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
                <button
                  type="button"
                  className={btnCls}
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
                    <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'md')}>
                      Export .md
                    </a>
                    <a className={ghostBtnCls + ' inline-flex items-center'} href={exportUrl(detail.id, activeService, 'html')}>
                      Export .html
                    </a>
                  </>
                )}
              </div>
              {draft?.model_errors ? (
                <p className="text-xs text-amber-300">
                  {draft.model_errors} section(s) could not reach the model and are
                  marked incomplete — regenerate to retry them.
                </p>
              ) : null}
              {draft?.dispatch_refusals ? (
                <p className="text-xs text-red-300">
                  {draft.dispatch_refusals} section(s) were refused by the governed
                  release evaluation and are marked incomplete — nothing was sent to
                  the model for them. The refusal reasons are stated in each section.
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
                <p className="text-xs text-slate-400">
                  {restrictionText(draft.restrictions)} (inherited from the material
                  composed into this draft)
                </p>
              )}
              {draft && draft.unresolved_tokens.length > 0 && (
                <p className="text-xs text-amber-300">
                  {draft.unresolved_tokens.length} anonymised reference(s) in this draft
                  could not be restored and are shown as tokens — they reveal nothing,
                  but the section may need a manual edit.
                </p>
              )}
              {!draft && (
                <p className="text-sm text-slate-400">
                  No {activeService} draft yet. Generate one from the material you have
                  supplied — sections without a basis will be left incomplete, with the
                  questions that would establish them.
                </p>
              )}
              {draft &&
                draft.sections.map((s, idx) => (
                  <SectionCard
                    key={s.title}
                    section={s}
                    editing={editingIdx === idx}
                    editText={editText}
                    busy={busy === 'edit'}
                    onEdit={() => {
                      setEditingIdx(idx)
                      setEditText(sectionToEditableText(s))
                    }}
                    onCancel={() => setEditingIdx(null)}
                    onChange={setEditText}
                    onSave={() => void onSaveEdit()}
                  />
                ))}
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
        ) : (
          <p className="text-sm text-slate-400">
            {user ? 'Start a document from the roster to begin.' : 'Sign in to use the document generator.'}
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
  onEdit: () => void
  onCancel: () => void
  onChange: (v: string) => void
  onSave: () => void
}) {
  const s = props.section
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
          <button type="button" className="ml-auto text-xs text-slate-400 underline" onClick={props.onEdit}>
            Edit
          </button>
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
          <p className="text-sm text-slate-400">
            Incomplete — no supplied material establishes this section; nothing has been
            invented to fill it.
          </p>
          {s.to_establish.length > 0 && (
            <>
              <p className="text-xs text-slate-400 mt-1">To establish:</p>
              <ul className="list-disc ml-5 text-sm text-slate-300">
                {s.to_establish.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </>
          )}
        </div>
      ) : (
        <div className="mt-2 space-y-2 text-sm text-slate-200">
          {s.established.length > 0 && (
            <Group title="Established (current material)" lines={s.established} />
          )}
          {s.historical.length > 0 && (
            <Group
              title="Historical (previous ISP / prior period — not current observation)"
              lines={s.historical}
            />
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
              <p className="text-xs text-slate-400">To establish (to move beyond preliminary):</p>
              <ul className="list-disc ml-5">
                {s.to_establish.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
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
