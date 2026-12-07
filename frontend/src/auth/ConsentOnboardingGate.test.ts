// @vitest-environment jsdom
/**
 * PR-1 entry authorization (founder ruling 2026-12-07). The gate
 * is the single informed authorization: the unified disclosure is
 * presented, the acknowledgment IS the grant, in-purpose flags
 * submit true by default, analytics stays false, an unchecked
 * included toggle submits false (restriction respected), and the
 * unenforced standing-permissions framework block is NOT in the
 * gate (it remains in Settings). Fail-closed behaviour is
 * preserved: without the authorization checkbox, Continue stays
 * disabled and nothing submits.
 * No JSX (vitest includes *.test.ts only): createElement throughout.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import * as React from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { act } from 'react-dom/test-utils'
import { ConsentOnboardingGate } from './ConsentOnboardingGate'

;(globalThis as unknown as { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true

let container: HTMLDivElement
let root: Root

async function flush(times = 8) {
  for (let i = 0; i < times; i++) {
    await act(async () => {})
  }
}

beforeEach(() => {
  container = document.createElement('div')
  document.body.appendChild(container)
  root = createRoot(container)
})

afterEach(() => {
  act(() => root.unmount())
  container.remove()
  vi.unstubAllGlobals()
})

function renderGate(onSubmit: (payload: unknown) => Promise<void>) {
  act(() => {
    root.render(
      React.createElement(ConsentOnboardingGate, { onSubmit } as never),
    )
  })
}

function checkboxes(): HTMLInputElement[] {
  return Array.from(container.querySelectorAll('input[type="checkbox"]'))
}

function checkboxForLabel(text: string): HTMLInputElement {
  const labels = Array.from(container.querySelectorAll('label'))
  const label = labels.find((l) => l.textContent?.includes(text))
  if (!label) throw new Error(`label not found: ${text}`)
  const input = label.querySelector('input[type="checkbox"]')
  if (!input) throw new Error(`checkbox not found for: ${text}`)
  return input as HTMLInputElement
}

async function click(el: HTMLElement) {
  await act(async () => {
    el.click()
  })
  await flush()
}

describe('ConsentOnboardingGate', () => {
  it('presents the unified disclosure and the authorization label', async () => {
    renderGate(async () => {})
    await flush()
    expect(container.textContent).toContain('Authorization for personalized intelligence development')
    expect(container.textContent).toContain('never trains model weights')
    expect(container.textContent).toContain('Model training is never included in this authorization.')
    expect(container.textContent).toContain(
      'Included in this authorization — turn any off to restrict it, now or later in Settings.',
    )
    expect(container.textContent).toContain('Not included — optional extra')
    expect(container.textContent).toContain('Cross-conversation noticing')
    expect(container.textContent).toContain(
      'I authorize Zenaf to retain, derive, associate, interpret, synthesize, and personalize as described above.',
    )
  })

  it('does not embed the standing-permissions framework block (removed in PR-1)', async () => {
    renderGate(async () => {})
    await flush()
    expect(container.textContent).not.toContain('Standing permissions')
    expect(container.textContent).not.toContain('Saved choices, not yet enforced')
    expect(container.textContent).not.toContain('saved immediately as you set them')
  })

  it('fail-closed: Continue is disabled and nothing submits without the authorization', async () => {
    const onSubmit = vi.fn(async () => {})
    renderGate(onSubmit as never)
    await flush()
    const button = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Continue'),
    ) as HTMLButtonElement
    expect(button.disabled).toBe(true)
    await click(button)
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('submit payload: consent_version permissions-v3, in-purpose flags true, analytics false', async () => {
    const onSubmit = vi.fn(async () => {})
    renderGate(onSubmit as never)
    await flush()
    // In-purpose toggles start checked; analytics starts unchecked.
    expect(checkboxForLabel('Behavioral tracking').checked).toBe(true)
    expect(checkboxForLabel('Narrative Steward derivation').checked).toBe(true)
    expect(checkboxForLabel('Cross-conversation noticing').checked).toBe(true)
    expect(checkboxForLabel('Optional analytics / product improvement').checked).toBe(false)
    await click(
      checkboxForLabel(
        'I authorize Zenaf to retain, derive, associate, interpret, synthesize, and personalize',
      ),
    )
    const button = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Continue'),
    ) as HTMLButtonElement
    expect(button.disabled).toBe(false)
    await click(button)
    expect(onSubmit).toHaveBeenCalledTimes(1)
    const payload = (onSubmit.mock.calls[0] as unknown[])[0] as {
      consent_acknowledged: boolean
      consent_version: string
      permissions: Record<string, boolean>
    }
    expect(payload.consent_acknowledged).toBe(true)
    expect(payload.consent_version).toBe('permissions-v3')
    for (const key of [
      'behavioral_tracking',
      'personalization',
      'interaction_pattern_storage',
      'profile_learning',
      'aspiration_store_explicit',
      'aspiration_infer_suggestions',
      'aspiration_use_in_guidance',
      'steward_derivation',
      'steward_coordination',
      'fellowship_derivation',
    ]) {
      expect(payload.permissions[key], key).toBe(true)
    }
    expect(payload.permissions.analytics_product_improvement).toBe(false)
    expect(checkboxes().length).toBeGreaterThan(0)
  })

  it('unchecking an included toggle submits it false (restriction respected)', async () => {
    const onSubmit = vi.fn(async () => {})
    renderGate(onSubmit as never)
    await flush()
    await click(checkboxForLabel('Behavioral tracking'))
    expect(checkboxForLabel('Behavioral tracking').checked).toBe(false)
    await click(
      checkboxForLabel(
        'I authorize Zenaf to retain, derive, associate, interpret, synthesize, and personalize',
      ),
    )
    const button = Array.from(container.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Continue'),
    ) as HTMLButtonElement
    await click(button)
    expect(onSubmit).toHaveBeenCalledTimes(1)
    const payload = (onSubmit.mock.calls[0] as unknown[])[0] as {
      permissions: Record<string, boolean>
    }
    expect(payload.permissions.behavioral_tracking).toBe(false)
    expect(payload.permissions.steward_derivation).toBe(true)
  })
})
