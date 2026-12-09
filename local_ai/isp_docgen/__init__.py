"""ISP Document Generator — the founder's in-app document workspace.

A per-account working surface for preparing Individual Service Plan
drafts (ILS / TDS formats the founder provided 2026-12-08):

  upload material -> washed at capture by the shared washing capability
  -> discuss with the system (washed representations only) -> generate a
  populated draft in the chosen format -> review / edit -> export with
  identifiers restored into the founder's own document.

Privacy architecture (founder rulings, binding):
- Washing governs every model-facing disclosure. Discussion and
  population prompts are built ONLY from washed payloads (opaque wash
  tokens). Original identifiers are restored only into the founder's
  own views/exports, server-side, inside his authenticated account.
- Dispatch is governed, not assumed (founder direction 2026-12-09:
  local wash -> larger model over the washed representation -> local
  reintegration). Every model dispatch passes the release evaluation
  in ``dispatch.py``. The protection is automatic (founder ruling
  2026-12-09 07:58 PT): the user uploads documents — each input's
  material-carried restrictions are SYSTEM-determined at capture from
  the washing capability's boundary policy (unknown provenance is NOT
  unrestricted; an optional override control may tighten or explicitly
  clear a state, never as a required step) and enforced by
  destination — only affirmatively-cleared material is composed into a
  cloud-destined prompt; material that cannot leave the protected
  environment is allocated to an authorized local tier when one is
  configured, and otherwise named with the specific limitation —
  never silently dropped or sent — and the exact outbound payload
  must clear the washing capability's destination gate, final-payload
  gate and independent coverage assertions. The resolution
  (destination, detector identity, assertion count, restrictions
  honoured, allocation) is stored with the draft/discussion record.
  A refused evaluation dispatches nothing; there is no unevaluated
  fallback.
- Uploaded ORIGINALS ARE NOT RETAINED: after the capture wash, the
  store keeps the washed text, the token map (server-side only, never
  serialized to a client or a model) and the trace (counts/classes
  only). Restoration runs off the map, not a stored original.
- Refused material (the washing gate is fail-closed) is stored as a
  refusal record — reasons + trace counts, NO payload — and reaches no
  downstream consumer: it is excluded from discussion context and from
  generation material.
- Nothing here trains anything. The store is the founder's own working
  papers, owner-scoped by account.

The population discipline is a port of the local prototype
(~/workspace/tracka-prototype/isp.py, 2026-12-08): template-ordered
sections, HISTORICAL vs CURRENT provenance, every populated line
labelled ESTABLISHED / HISTORICAL / PRELIMINARY / CHANGE, sections
without a supplied basis rendered INCOMPLETE with a "to establish"
list, consultation questions generated from the gaps. Nothing is
manufactured to fill a section.
"""
