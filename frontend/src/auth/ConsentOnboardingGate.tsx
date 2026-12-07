import { useMemo, useState } from 'react'
import {
  applyDevelopmentAuthorization,
  USER_PERMISSION_DEFAULTS,
  type UserPermissionFlags,
} from '../settings/api'

const CONSENT_VERSION = 'permissions-v3'

const STEWARD_DERIVATION_HINT =
  "Can Zenaf connect our talks into ongoing threads and note what they might mean? The notes are kept in your narrative record. You can turn this off at any time — that stops new notes. If you mention someone who isn't in your records yet, Zenaf may keep a provisional note of their name and where they came up. The note isn't a person record, and it doesn't claim anything about who they are. Its only use is to ask — when coordination is also on — whether you'd like them tracked properly. These notes clear and erase with the rest of your narrative record."

const INCLUDED_TOGGLES: { key: keyof UserPermissionFlags; label: string; hint: string }[] = [
  {
    key: 'behavioral_tracking',
    label: 'Behavioral tracking',
    hint: 'Store behavior events used for usage patterns and adaptive systems.',
  },
  {
    key: 'personalization',
    label: 'Personalization / adaptive responses',
    hint: 'Use your interaction history to tailor guidance and response style.',
  },
  {
    key: 'interaction_pattern_storage',
    label: 'Store interaction patterns',
    hint: 'Keep derived interaction-pattern summaries across sessions.',
  },
  {
    key: 'profile_learning',
    label: 'Profile/core profile learning from usage',
    hint: 'Allow profile-learning systems to update from your actions over time.',
  },
  {
    key: 'aspiration_store_explicit',
    label: 'Store explicit aspirations',
    hint: 'Save your authored aspiration profile in Foundation.',
  },
  {
    key: 'aspiration_infer_suggestions',
    label: 'Infer aspiration suggestions',
    hint: 'Receive bounded suggestion themes you confirm before they affect your profile.',
  },
  {
    key: 'aspiration_use_in_guidance',
    label: 'Use aspirations in guidance',
    hint: 'Include compact aspiration orientation in guidance when enabled in Foundation.',
  },
  {
    key: 'steward_derivation',
    label: 'Narrative Steward derivation',
    hint: STEWARD_DERIVATION_HINT,
  },
  {
    key: 'steward_coordination',
    label: 'Narrative Steward coordination',
    hint: 'Can Zenaf share derived observations across branches (conversation lines), so a pattern recognized in one place can inform another?',
  },
  {
    key: 'fellowship_derivation',
    label: 'Cross-conversation noticing',
    hint: 'Allow Zenaf to look across your conversations for things a seat would want to raise — each observation tied to the words it came from. You decide whether any of it matters.',
  },
]

const ANALYTICS_TOGGLE: { key: keyof UserPermissionFlags; label: string; hint: string } = {
  key: 'analytics_product_improvement',
  label: 'Optional analytics / product improvement',
  hint: 'Allow anonymized learning signals for product quality improvements.',
}

export function ConsentOnboardingGate({
  submitting = false,
  onSubmit,
}: {
  submitting?: boolean
  onSubmit: (payload: {
    consent_acknowledged: boolean
    consent_version: string
    permissions: UserPermissionFlags
  }) => Promise<void>
}) {
  const [permissions, setPermissions] = useState<UserPermissionFlags>(() =>
    applyDevelopmentAuthorization(USER_PERMISSION_DEFAULTS),
  )
  const [ack, setAck] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const canContinue = useMemo(() => ack && !submitting, [ack, submitting])

  const submit = async () => {
    if (!ack || submitting) return
    setError(null)
    try {
      await onSubmit({
        consent_acknowledged: true,
        consent_version: CONSENT_VERSION,
        permissions,
      })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save consent')
    }
  }

  const renderToggle = (row: { key: keyof UserPermissionFlags; label: string; hint: string }) => (
    <label key={row.key} className="flex items-start gap-2 cursor-pointer">
      <input
        type="checkbox"
        className="mt-1 rounded border-slate-600"
        checked={permissions[row.key]}
        onChange={(e) => setPermissions((p) => ({ ...p, [row.key]: e.target.checked }))}
      />
      <span>
        <span className="text-sm text-slate-200">{row.label}</span>
        <span className="block text-xs text-slate-500">{row.hint}</span>
      </span>
    </label>
  )

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 flex items-center justify-center p-6">
      <div className="w-full max-w-2xl rounded-xl border border-slate-700 bg-slate-800/70 p-6 space-y-4">
        <div>
          <h1 className="text-xl font-semibold">Permissions and consent</h1>
          <p className="text-sm text-slate-300 mt-1">
            Before enabling behavior-based features, choose what Zenaf is allowed to store and use.
          </p>
        </div>

        <div className="rounded-lg border border-slate-700 bg-slate-900/50 p-4 space-y-3">
          <p className="text-sm font-medium text-slate-100">
            Authorization for personalized intelligence development
          </p>
          <p className="text-sm text-slate-300">
            This authorization is how Zenaf learns to be useful to you over time. Under it, Zenaf:
          </p>
          <ul className="text-sm text-slate-300 space-y-2 list-disc pl-5">
            <li>
              <strong>Retains</strong> your conversations, meetings, and the records created in
              them.
            </li>
            <li>
              <strong>Derives</strong> an ongoing narrative record — threads, readings, and
              patterns — kept in your record and erasable with it.
            </li>
            <li>
              <strong>Associates</strong> material across your conversations, so what comes up in
              one place can be understood alongside another.
            </li>
            <li>
              <strong>Interprets</strong> that material provisionally — provenance and uncertainty
              are carried with every interpretation, interpretations are revisable, and nothing is
              ever established by silence or by the passage of time.
            </li>
            <li>
              <strong>Synthesizes</strong> encounter summaries and longer syntheses from your
              material.
            </li>
            <li>
              <strong>Personalizes</strong> seat guidance, follow-through, and a personality
              profile used in conversation, prepared from your material.
            </li>
          </ul>
          <p className="text-sm text-slate-300">{STEWARD_DERIVATION_HINT}</p>
          <p className="text-xs uppercase tracking-wide text-slate-500">Limitations</p>
          <ul className="text-sm text-slate-300 space-y-1 list-disc pl-5">
            <li>
              Zenaf never trains model weights under this authorization. Training is always
              separate, decided per claim, and never in bulk.
            </li>
            <li>Zenaf never shares your material outside your account.</li>
            <li>
              Zenaf never spends money, publishes as you, or acts outside Zenaf under this
              authorization.
            </li>
            <li>
              You can inspect, correct, restrict, export, erase, or withdraw this authorization at
              any time in Settings. Changes take effect going forward, and there is no obligation
              to administer anything.
            </li>
          </ul>
          <div className="rounded-lg border border-slate-700 bg-slate-900/50 p-3">
            <p className="text-xs uppercase tracking-wide text-slate-500">What data this can include</p>
            <ul className="mt-1 text-xs text-slate-400 space-y-1 list-disc pl-4">
              <li>Interaction events (e.g., when you rate responses or dismiss prompts)</li>
              <li>Context metadata (feature area, seat/context kind, timestamp)</li>
              <li>Derived pattern summaries (engagement trends, recurring preferences)</li>
              <li>Decision snapshots used for profile/core-profile learning</li>
            </ul>
          </div>
        </div>

        <div className="rounded-lg border border-slate-700 bg-slate-900/50 p-4 space-y-2">
          <p className="text-xs uppercase tracking-wide text-slate-500">Required for service operation</p>
          <p className="text-sm text-slate-200">
            Account authentication, session cookies, and basic app operation while signed in.
          </p>
        </div>

        <div className="rounded-lg border border-slate-700 bg-slate-900/50 p-4 space-y-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">
            Included in this authorization — turn any off to restrict it, now or later in Settings.
          </p>
          {INCLUDED_TOGGLES.map(renderToggle)}
        </div>

        <div className="rounded-lg border border-slate-700 bg-slate-900/50 p-4 space-y-3">
          <p className="text-xs uppercase tracking-wide text-slate-500">Not included — optional extra</p>
          {renderToggle(ANALYTICS_TOGGLE)}
          <p className="text-xs text-slate-400">
            Model training is never included in this authorization.
          </p>
        </div>

        <label className="flex items-start gap-2 cursor-pointer rounded-lg border border-slate-700 bg-slate-900/50 p-3">
          <input
            type="checkbox"
            className="mt-1 rounded border-slate-600"
            checked={ack}
            onChange={(e) => setAck(e.target.checked)}
          />
          <span className="text-sm text-slate-200">
            I authorize Zenaf to retain, derive, associate, interpret, synthesize, and personalize
            as described above.
          </span>
        </label>

        {error ? <p className="text-sm text-red-300">{error}</p> : null}

        <button
          type="button"
          disabled={!canContinue}
          onClick={() => void submit()}
          className="w-full rounded-lg bg-amber-600 hover:bg-amber-500 disabled:bg-slate-600 py-2 text-sm font-medium"
        >
          {submitting ? 'Saving…' : 'Continue'}
        </button>
      </div>
    </div>
  )
}
