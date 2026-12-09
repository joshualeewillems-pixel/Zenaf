import { useCallback, useState } from 'react'
import { DEFAULT_SEAT_COLOR, VOICE_COLORS } from '../components/VoiceWeave'
import { STRANDS } from '../living-tree/strands'
import { SYMBOL_COUNT } from '../assets/symbols/symbols'

/**
 * Per-conversation color + symbol identity (founder, 2026-11-12):
 * conversations are identified by color + symbol, not by text
 * titles. The SERVER conversation row is the primary store now —
 * the "+" disposition flow writes symbol + color there (archive /
 * keep open), and list entries carry them. This localStorage map
 * remains as the fallback for conversations that predate the
 * server field and as the write-through mirror when an identity is
 * set (the disposition flow, and — founder, 2026-12-08 — the
 * long-press logo settings on a conversation's strip badge), so
 * badges agree across surfaces.
 */
export type TalkIdentity = {
  color: string | null
  symbol: number | null
}

export const TALK_IDENTITY_STORAGE_KEY = 'zenaf.talkIdentity.v1'

/** Palette: the 7 seat colors + the 7 strand colors (deduped) + neutrals. */
export const TALK_PALETTE: string[] = (() => {
  const seen = new Set<string>()
  const out: string[] = []
  const push = (c: string) => {
    const k = c.toLowerCase()
    if (!seen.has(k)) {
      seen.add(k)
      out.push(c)
    }
  }
  for (const id of ['mentor', 'champion', 'guardian', 'maverick', 'ambassador', 'conductor', 'skeptic']) {
    push(VOICE_COLORS[id] ?? DEFAULT_SEAT_COLOR)
  }
  for (const s of STRANDS) push(s.color)
  push('#f5f0e8')
  push('#e8a33d')
  return out
})()

type IdentityMap = Record<string, TalkIdentity>

function readAll(): IdentityMap {
  try {
    const raw = localStorage.getItem(TALK_IDENTITY_STORAGE_KEY)
    if (!raw) return {}
    const data: unknown = JSON.parse(raw)
    if (!data || typeof data !== 'object' || Array.isArray(data)) return {}
    const out: IdentityMap = {}
    for (const [k, v] of Object.entries(data as Record<string, unknown>)) {
      if (!v || typeof v !== 'object') continue
      const color =
        typeof (v as { color?: unknown }).color === 'string'
          ? ((v as { color: string }).color as string)
          : null
      const symbol =
        typeof (v as { symbol?: unknown }).symbol === 'number'
          ? ((v as { symbol: number }).symbol as number)
          : null
      if (color || symbol) out[k] = { color, symbol }
    }
    return out
  } catch {
    return {}
  }
}

function writeAll(map: IdentityMap): void {
  try {
    localStorage.setItem(TALK_IDENTITY_STORAGE_KEY, JSON.stringify(map))
  } catch {
    // Storage full or unavailable — identity stays in-memory for the session.
  }
}

export function getTalkIdentity(conversationId: string): TalkIdentity {
  return readAll()[conversationId] ?? { color: null, symbol: null }
}

/** FNV-1a (32-bit) over the conversation id, salted per use: the
 *  deterministic seed for assigned emblems. Pure in the id, so the
 *  same conversation derives the same assignment on every surface,
 *  every render, every device — no store write is needed for an
 *  unchosen conversation to carry a stable logo. */
function hashConversationId(conversationId: string, salt: number): number {
  let h = (0x811c9dc5 ^ salt) >>> 0
  for (let i = 0; i < conversationId.length; i++) {
    h ^= conversationId.charCodeAt(i)
    h = Math.imul(h, 0x01000193) >>> 0
  }
  return h >>> 0
}

/** The symbol a conversation carries when none was chosen for it:
 *  derived from its id alone, in the founder's 1-based numbering. */
export function assignedSymbol(conversationId: string): number {
  return (hashConversationId(conversationId, 0x5bd1) % SYMBOL_COUNT) + 1
}

/** The color a conversation carries when neither a choice nor the
 *  showing surface provides one: derived from its id over the
 *  existing palette. */
export function assignedColor(conversationId: string): string {
  return TALK_PALETTE[hashConversationId(conversationId, 0x9e37) % TALK_PALETTE.length]
}

/**
 * A conversation's COMPLETE emblem (founder, 2026-12-08: "force
 * every conversation to have a logo"): color + symbol, never a
 * bare disc. A chosen identity always wins — a picked symbol is
 * returned untouched (its art renders as chosen, with or without a
 * color), and a picked color is kept as-is. Only the missing pieces
 * are filled: the symbol deterministically from the conversation
 * id, the color from the surface's own fallback when it offers one
 * (a seat's strip passes the seat's color, as its plain discs did
 * before) and otherwise from the id over the palette. Completion is
 * a render-time derivation, not a write: the stores keep holding
 * only what was actually chosen.
 */
export function completeIdentity(
  identity: TalkIdentity,
  conversationId: string,
  fallbackColor?: string | null,
): TalkIdentity {
  if (identity.symbol) return identity
  return {
    symbol: assignedSymbol(conversationId),
    color: identity.color ?? fallbackColor ?? assignedColor(conversationId),
  }
}

/**
 * Local state + write-through for the identity map. Components read
 * identities through this hook so a pick re-renders every badge.
 */
export function useTalkIdentities(): {
  identities: IdentityMap
  setIdentity: (conversationId: string, patch: Partial<TalkIdentity>) => void
  clearIdentity: (conversationId: string) => void
} {
  const [identities, setIdentities] = useState<IdentityMap>(() => readAll())
  const setIdentity = useCallback((conversationId: string, patch: Partial<TalkIdentity>) => {
    setIdentities((prev) => {
      const next = { ...prev }
      const cur = next[conversationId] ?? { color: null, symbol: null }
      const merged = { ...cur, ...patch }
      if (!merged.color && !merged.symbol) delete next[conversationId]
      else next[conversationId] = merged
      writeAll(next)
      return next
    })
  }, [])
  const clearIdentity = useCallback((conversationId: string) => {
    setIdentities((prev) => {
      if (!(conversationId in prev)) return prev
      const next = { ...prev }
      delete next[conversationId]
      writeAll(next)
      return next
    })
  }, [])
  return { identities, setIdentity, clearIdentity }
}
