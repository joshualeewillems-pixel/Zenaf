import { useCallback, useEffect, useState } from 'react'
import {
  applyDevelopmentAuthorization,
  fetchUserPermissionsSettings,
  saveUserPermissionsSettings,
  USER_PERMISSION_DEFAULTS,
  type UserPermissionFlags,
} from '../api'
import { FrameworkPermissionsSurface } from '../FrameworkPermissionsSurface'

const CONSENT_VERSION = 'permissions-v3'

type PermissionRow = {
  key: keyof UserPermissionFlags
  label: string
  hint: string
}

const OPTIONAL_PERMISSION_ROWS: PermissionRow[] = [
  {
    key: 'behavioral_tracking',
    label: 'Behavioral tracking',
    hint: 'Allow Zenaf to store interaction events used to understand usage patterns.',
  },
  {
    key: 'personalization',
    label: 'Personalization / adaptive responses',
    hint: 'Allow Zenaf to adapt guidance and response style from prior behavior signals.',
  },
  {
    key: 'interaction_pattern_storage',
    label: 'Store interaction patterns',
    hint: 'Allow storing derived interaction pattern summaries over time.',
  },
  {
    key: 'profile_learning',
    label: 'Profile learning from usage',
    hint: 'Allow updates to developmental/profile learning systems from your actions.',
  },
  {
    key: 'analytics_product_improvement',
    label: 'Optional analytics / product improvement',
    hint: 'Allow anonymized learning outcomes to improve product quality.',
  },
  {
    key: 'aspiration_store_explicit',
    label: 'Store explicit aspirations',
    hint: 'Allow saving your authored aspiration profile (Foundation).',
  },
  {
    key: 'aspiration_infer_suggestions',
    label: 'Infer aspiration suggestions',
    hint: 'Allow bounded, non-canonical aspiration theme suggestions you can accept or dismiss.',
  },
  {
    key: 'aspiration_use_in_guidance',
    label: 'Use aspirations in guidance',
    hint: 'Allow compact aspiration blocks in council / core-profile guidance when you opt in per profile.',
  },
  {
    key: 'steward_derivation',
    label: 'Narrative Steward derivation',
    hint: "Can Zenaf connect our talks into ongoing threads and note what they might mean? The notes are kept in your narrative record. You can turn this off at any time — that stops new notes. If you mention someone who isn't in your records yet, Zenaf may keep a provisional note of their name and where they came up. The note isn't a person record, and it doesn't claim anything about who they are. Its only use is to ask — when coordination is also on — whether you'd like them tracked properly. These notes clear and erase with the rest of your narrative record.",
  },
  {
    key: 'steward_coordination',
    label: 'Narrative Steward coordination',
    hint: 'Can Zenaf share derived observations across branches (conversation lines), so a pattern recognized in one place can inform another?',
  },
]

export function PermissionsSection({ onOpenToday }: { onOpenToday?: () => void }) {
  const [consentGiven, setConsentGiven] = useState(false)
  const [consentAt, setConsentAt] = useState<string | null>(null)
  const [permissions, setPermissions] = useState<UserPermissionFlags>(USER_PERMISSION_DEFAULTS)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)

  const load = useCallback(async () => {
    const data = await fetchUserPermissionsSettings()
    setConsentGiven(data.consent_given)
    setConsentAt(data.consent_at)
    setPermissions(data.permissions)
  }, [])

  useEffect(() => {
    ;(async () => {
      try {
        await load()
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Failed to load permissions')
      } finally {
        setLoading(false)
      }
    })()
  }, [load])

  const commit = async (nextPermissions: UserPermissionFlags) => {
    setError(null)
    setMessage(null)
    setSaving(true)
    try {
      const data = await saveUserPermissionsSettings({
        consent_acknowledged: consentGiven,
        consent_version: consentGiven ? CONSENT_VERSION : '',
        permissions: nextPermissions,
      })
      setPermissions(data.permissions)
      setConsentGiven(data.consent_given)
      setConsentAt(data.consent_at)
      setMessage('Permissions updated.')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save permissions')
    } finally {
      setSaving(false)
    }
  }

  const commitConsent = async (nextConsent: boolean) => {
    setError(null)
    setMessage(null)
    setSaving(true)
    try {
      // Transition off -> on is the authorization act (PR-1,
      // founder ruling 2026-12-07): apply the development
      // authorization grant to the form's flags (in-purpose on)
      // before saving. On -> off keeps the reset-to-defaults
      // behaviour. Re-saves while already consented go through
      // `commit`, which keeps the flags exactly as shown.
      const wasConsentGiven = consentGiven
      const nextPermissions = !nextConsent
        ? USER_PERMISSION_DEFAULTS
        : !wasConsentGiven
          ? applyDevelopmentAuthorization(permissions)
          : permissions
      const data = await saveUserPermissionsSettings({
        consent_acknowledged: nextConsent,
        consent_version: nextConsent ? CONSENT_VERSION : '',
        permissions: nextPermissions,
      })
      setPermissions(data.permissions)
      setConsentGiven(data.consent_given)
      setConsentAt(data.consent_at)
      setMessage('Consent status updated.')
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save permissions')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="rounded-xl border border-slate-600/80 bg-slate-800/40 p-5 space-y-3">
      <div>
        <h2 className="text-lg font-medium text-slate-100">Data permissions</h2>
        <p className="text-sm text-slate-400 mt-1">
          Control what learning, tracking, and personalization systems can use from your activity.
        </p>
        <div className="mt-3 rounded-lg border border-slate-700 bg-slate-900/50 p-3 space-y-2">
          <p className="text-xs uppercase tracking-wide text-slate-500">
            Authorization for personalized intelligence development
          </p>
          <p className="text-sm text-slate-300">
            When consent is on, Zenaf retains your conversations, meetings, and the records created
            in them; derives an ongoing narrative record — threads, readings, and patterns — kept in
            your record and erasable with it; associates material across your conversations;
            interprets it provisionally, with provenance and uncertainty carried, revisable, and
            never established by silence or time; synthesizes encounter summaries and longer
            syntheses; and personalizes seat guidance, follow-through, and a personality profile
            used in conversation, prepared from your material. Zenaf never trains model weights
            under this authorization (training is always separate, per claim, never bulk), never
            shares your material outside your account, and never spends money, publishes as you, or
            acts outside Zenaf. You can inspect, correct, restrict, export, erase, or withdraw at
            any time here in Settings, effective going forward, with no obligation to administer.
            Turning a switch below off restricts that part at any time.
          </p>
        </div>
        <div className="mt-3 rounded-lg border border-slate-700 bg-slate-900/50 p-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">Data used by optional permissions</p>
          <ul className="mt-1 text-xs text-slate-400 space-y-1 list-disc pl-4">
            <li>Interaction events (response ratings, prompt actions, workflow actions)</li>
            <li>Feature context metadata (surface, seat/context kind, timestamps)</li>
            <li>Derived interaction-pattern summaries used for adaptive behavior</li>
            <li>Decision and profile snapshots used for developmental/profile learning</li>
          </ul>
        </div>
      </div>
      {loading ? <p className="text-sm text-slate-400">Loading…</p> : null}
      {!loading ? (
        <>
          <div className="rounded-lg border border-slate-700 bg-slate-900/40 p-3">
            <p className="text-xs uppercase tracking-wide text-slate-500">Required</p>
            <p className="text-sm text-slate-200 mt-1">
              Basic account/session operation is always enabled while you are signed in.
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Consent status: {consentGiven ? `Granted${consentAt ? ` (${consentAt})` : ''}` : 'Not granted'}
            </p>
            <label className="mt-2 inline-flex items-center gap-2 text-sm text-slate-200 cursor-pointer">
              <input
                type="checkbox"
                className="rounded border-slate-600"
                checked={consentGiven}
                disabled={saving}
                onChange={(e) => {
                  setConsentGiven(e.target.checked)
                  void commitConsent(e.target.checked)
                }}
              />
              Enable consent for optional behavior permissions
            </label>
          </div>
          <div className="rounded-lg border border-slate-700 bg-slate-900/40 p-3 space-y-2">
            <p className="text-xs uppercase tracking-wide text-slate-500">Optional (default off)</p>
            {OPTIONAL_PERMISSION_ROWS.map((row) => (
              <label key={row.key} className="flex items-start gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  className="mt-1 rounded border-slate-600"
                  checked={permissions[row.key]}
                  disabled={saving || !consentGiven}
                  onChange={(e) => {
                    const next = { ...permissions, [row.key]: e.target.checked }
                    setPermissions(next)
                    void commit(next)
                  }}
                />
                <span>
                  <span className="text-sm text-slate-200">{row.label}</span>
                  <span className="block text-xs text-slate-500">{row.hint}</span>
                </span>
              </label>
            ))}
          </div>
          {message ? <p className="text-xs text-emerald-400">{message}</p> : null}
          {error ? <p className="text-xs text-red-300">{error}</p> : null}
          <div className="rounded-lg border border-slate-700 bg-slate-900/40 p-3 space-y-3">
            <div>
              <p className="text-xs uppercase tracking-wide text-slate-500">Standing permissions</p>
              <p className="text-sm text-slate-400 mt-1">
                What Zenaf may do, repeatedly, as product behavior — Ask me, Just do it, or Don&apos;t
                do it, per capability. Separate from the switches above: those stay authoritative for
                steward behavior until the capabilities are wired (Slice 6).
              </p>
            </div>
            <FrameworkPermissionsSurface onOpenToday={onOpenToday} />
          </div>
        </>
      ) : null}
    </section>
  )
}
