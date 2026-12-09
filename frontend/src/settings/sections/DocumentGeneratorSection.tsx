type Props = {
  onOpen: () => void
}

/**
 * Link to the ISP Document Generator page, under Settings (founder
 * direction 2026-12-09: "a page built where I can upload safely and
 * washed relevant information and documents, discuss with the system
 * and have it populate in the format I provided for ils and tds
 * respectively. A document generator... Put a link under settings").
 *
 * Not admin-gated: the generator is a per-account workspace — the
 * backend owner-scopes every project to the signed-in account.
 */
export function DocumentGeneratorSection({ onOpen }: Props) {
  return (
    <section className="border border-slate-700 rounded-lg p-4 space-y-3">
      <h2 className="text-lg font-semibold text-slate-100">Document generator — ISP (ILS / TDS)</h2>
      <p className="text-sm text-slate-400">
        Prepare Individual Service Plan drafts in the ILS and TDS formats. Uploads are
        washed at capture — identifying details are replaced before anything else
        happens, and originals are not kept. Discuss the washed material with the
        system, generate the populated draft, review and edit it, and export your
        document with the details restored into it.
      </p>
      <button
        type="button"
        onClick={onOpen}
        className="min-h-[44px] px-4 py-2 rounded-lg text-sm bg-amber-600 text-white hover:bg-amber-500 disabled:opacity-50"
      >
        Open document generator
      </button>
    </section>
  )
}
