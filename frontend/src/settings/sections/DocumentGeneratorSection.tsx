import { useCallback, useEffect, useState } from 'react'
import {
  clearProviderConfig,
  getProviderConfig,
  saveProviderConfig,
  type ProviderConfig,
} from '../../isp-docgen/api'

type Props = {
  onOpen: () => void
}

/**
 * The ISP Document Generator's settings: the page link, and the
 * generator's own drafting-model configuration.
 *
 * The configuration is scoped to the document generator only — it
 * is NOT the account's model-connections profile, and saving it
 * changes no other part of Zenaf. The key is the founder's own
 * Anthropic key, entered here, stored encrypted on the server, and
 * never shown again. Saving it records the founder clearance
 * (ruling 2026-12-11, "Precedent"): washed material in this
 * workspace may be dispatched to Anthropic for drafting.
 */
export function DocumentGeneratorSection({ onOpen }: Props) {
  const [config, setConfig] = useState<ProviderConfig | null>(null)
  const [model, setModel] = useState('')
  const [keyInput, setKeyInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)

  const reload = useCallback(async () => {
    const c = await getProviderConfig()
    setConfig(c)
    setModel(c.model || '')
  }, [])

  useEffect(() => {
    ;(async () => {
      try {
        await reload()
      } catch (e) {
        setErr(e instanceof Error ? e.message : 'Load failed')
      }
    })()
  }, [reload])

  const save = async () => {
    setErr(null)
    setMsg(null)
    setBusy(true)
    try {
      const c = await saveProviderConfig({
        provider: 'anthropic',
        model: model.trim(),
        api_key: keyInput.trim(),
      })
      setConfig(c)
      setModel(c.model || '')
      setKeyInput('')
      setMsg('Drafting model saved for the document generator.')
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Save failed')
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    setErr(null)
    setMsg(null)
    setBusy(true)
    try {
      const c = await clearProviderConfig()
      setConfig(c)
      setModel(c.model || '')
      setKeyInput('')
      setMsg('Drafting model removed. The generator uses the account default again.')
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Remove failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="border border-slate-700 rounded-lg p-4 space-y-3">
      <h2 className="text-lg font-semibold text-slate-100">Document generator — ISP (ILS / TDS)</h2>
      <p className="text-sm text-slate-400">
        Upload documents, discuss, and generate ISP drafts in the ILS and TDS formats.
      </p>
      <button
        type="button"
        onClick={onOpen}
        className="min-h-[44px] px-4 py-2 rounded-lg text-sm bg-amber-600 text-white hover:bg-amber-500 disabled:opacity-50"
      >
        Open document generator
      </button>

      <div className="border-t border-slate-700 pt-3 space-y-3">
        <h3 className="text-sm font-medium text-slate-200">Drafting model</h3>
        <p className="text-xs text-slate-500">
          The model the document generator drafts with. This setting belongs to the document
          generator only — it does not change the account&apos;s model connections or any other
          part of Zenaf. The provider is Anthropic. Washed material only is ever sent: documents
          are washed on this server before any drafting, and saving this key records your
          clearance for that dispatch in this workspace.
        </p>
        <div className="grid gap-2 max-w-xl">
          <label className="text-sm text-slate-400">Model</label>
          <input
            className="bg-slate-800 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm"
            placeholder="claude-sonnet-4-20250514"
            value={model}
            onChange={(e) => setModel(e.target.value)}
          />
          <label className="text-sm text-slate-400">
            Anthropic API key{' '}
            {config?.key_present ? (
              <span className="text-emerald-500">· key stored</span>
            ) : (
              <span className="text-slate-600">· no key</span>
            )}
          </label>
          <input
            type="password"
            autoComplete="off"
            className="bg-slate-800 border border-slate-600 rounded px-3 py-2 text-slate-100 text-sm"
            placeholder={
              config?.key_present
                ? 'API key — leave blank to keep the stored key'
                : 'API key — not shown after save'
            }
            value={keyInput}
            onChange={(e) => setKeyInput(e.target.value)}
          />
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={save}
              className="min-h-[44px] px-4 py-2 rounded-lg text-sm bg-amber-600 text-white hover:bg-amber-500 disabled:opacity-50"
            >
              Save drafting model
            </button>
            {config?.configured && (
              <button
                type="button"
                disabled={busy}
                onClick={remove}
                className="min-h-[44px] px-4 py-2 rounded-lg text-sm border border-slate-600 text-slate-300 disabled:opacity-50"
              >
                Remove
              </button>
            )}
          </div>
        </div>
        {config?.configured && (
          <p className="text-xs text-emerald-400">
            Configured: Anthropic / {config.model} — drafting is on for this workspace.
          </p>
        )}
        {msg && <p className="text-emerald-400 text-sm">{msg}</p>}
        {err && <p className="text-red-400 text-sm">{err}</p>}
      </div>
    </section>
  )
}
