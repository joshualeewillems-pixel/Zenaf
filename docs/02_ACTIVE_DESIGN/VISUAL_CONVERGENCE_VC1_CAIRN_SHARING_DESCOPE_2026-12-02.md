# Visual Convergence VC1 — Cairn Geometry Sharing: DESCOPE record

**Status: DESCOPED at the binding appearance gate. This PR is a draft
evidence record only — it changes no code.** Base: `d7eb365` (origin/main,
PR #551). Item: Visual Convergence Consolidation, Item 1 (S1 of the
investigation, 2026-12-02).

## What was attempted

The Living Garden's private cairn pile (`garden/gardenLogic.ts:
pileLayoutUnits()`, its own level table and duplicate sprite files under
`garden/assets/stone-*.png`) was moved onto the shared machinery —
`vision-map/cairnTower.ts: towerLayoutForMembers()` over
`cairnMembersOf()` (the Map's own member derivation), drawn with
`CairnStoneSprite`, parameterised only by garden scale (court widths
unchanged: cairn 0.072 / stone 0.062 of plate width) and garden tint
(members handed to the tower unweighed → the neutral wash, under the
scene's existing warm filter). Lone court stones were run through the
same machinery as one-member towers. The Garden's private pile path and
its preload references were removed in the attempt. The attempt was
then reverted in full; this branch carries only this document and its
evidence images.

## Why it fails the appearance gate

The gate: the Garden's current cairn appearance is the accepted
baseline; the shared geometry must reproduce it within a small,
explainable tolerance. It cannot — the two piles are different
silhouettes, not two tunings of one silhouette:

1. **Aspect.** The garden pile is a wide, low pyramid: stones sit
   side-by-side in levels (3, 2, 1, 2, …), height/width 0.28–0.73
   across member counts 2–12. The tower is a vertical column stack:
   height/width 0.80–1.40 for the same counts. At the court's cairn
   width, tower piles stand 2.1–3.9× taller on the stub fixture
   (plate-height fractions: p-solo 0.0112 → 0.0293, p-big 0.0187 →
   0.0385, p-free 0.0116 → 0.0447).
2. **Invented stones.** The tower seats every pile on a structural
   slab (`cairn-slab`) and adds companions (a leaner, and a wedge for
   most cairns) and rim accents (≥6 members). A 2-member garden cairn
   renders 2 stones; the tower renders 5. A lone court stone renders
   1 stone today; the tower renders slab + stone. A 12-member cairn
   renders 12 stones today; the tower renders up to 17. The slab,
   leaner and wedge are objects the Garden's accepted composition
   does not contain — adding them is new artwork, not sharing.
3. **Court reflow.** Court item heights feed the garden's flow
   layout, so the taller towers move the court itself: on the stub
   fixture the p-free cairn moves a full row up (screen y 319 → 293
   at 390×844) and every cairn's box grows (34×9–16 px → 34×25–38 px).
   Placement changes beyond the pile swap itself.
4. **Artwork.** The garden's stone sprites are different paintings
   from `assets/cairn/stone-*.png` (MD5-verified in the investigation;
   visible in the crops below), and the tower introduces sprite
   artwork the garden has never carried (slab, pebble, stone-large,
   stone-standing). The tint stack also differs: the garden's uniform
   warm wash over its own sprites vs the tower's per-stone tint stack.
5. **Cost (secondary).** The tower's seat search is render-grade
   machinery for the Map's interactive piles; running it for every
   court item made the census-scale layout (24 cairns) take ~45 s in
   the layout dump harness, against the private pile's closed-form
   arithmetic. Not the reason for the descope, but it would be a
   standing cost of the swap on every garden load.

No parameter the tower exposes (scale, tint) can close gaps 1–3: they
are the tower's seating law itself. Closing them would mean adding a
wide-pile mode to the shared engine or redesigning the garden's
artwork to look like towers — both are redesign, which the ruling
forbids ("Do not redesign accepted artwork merely to unify its
implementation") and the item brief explicitly excludes.

## Evidence (real engine, identical conditions)

Playwright WebKit at 390×844, deviceScaleFactor 2, reduced motion,
clock pinned to 2026-12-02 17:07 PT, the garden's own stub fixture
(the `gardenLogic.test.ts` bundle: 2 initiatives, 4 projects, 8 tasks;
cairns p-big ×4, p-free ×3, p-solo ×2), the real `GardenScene`
component mounted in the composition study's harness pattern. Every
image asserted loaded and painted (`complete && naturalWidth > 0`):
BEFORE 28 images, 0 failed; AFTER 40 images, 0 failed. The BEFORE
render is pixel-identical (mean |Δ| = 0.0) to the composition study's
own `render-a-current.png` of the same scene and data.

Pixel diff, BEFORE vs AFTER (same fixture, same conditions):

- Full frame: 1.19% of pixels differ by >8/255 (the court is a small
  part of the frame; the soil/plantings region differs by 0.00%).
- Court region (CSS x 85–245, y 275–365): **26.25% of pixels differ
  by >8/255; 21.82% by >32/255** — the change is concentrated exactly
  where the cairns stand, and it is structural, not a tint shift.

Court crops (2× nearest-neighbour, CSS x 75–260, y 260–380):

BEFORE — low piles lying on the sand; lone stones are single stones:

![before](VISUAL_CONVERGENCE_VC1_CAIRN_EVIDENCE/crop-before.png)

AFTER — slab-based towers with leaning companions; the p-free cairn
(far right) stands ~4× taller and reaches the soil bank:

![after](VISUAL_CONVERGENCE_VC1_CAIRN_EVIDENCE/crop-after.png)

Full frames: `VISUAL_CONVERGENCE_VC1_CAIRN_EVIDENCE/full-before.jpg`,
`full-after.jpg`.

## What would have to be true for this item to proceed

A founder decision to accept the tower silhouette in the Garden
(taller, slab-based, companion-bearing cairns — a new garden
composition, in the territory of the Garden composition study, not
this consolidation item), or a shared-engine extension that seats a
wide level pile — new machinery, contrary to the consolidation's
reuse-first stopping rule. Neither is taken here.

## Gates

This branch changes no code (document + evidence images only), so the
frontend code is byte-identical to the base and every result below
holds for the branch by construction. Baseline measured on a pristine
worktree of `d7eb365`, TZ=UTC:

- Garden suite (`vitest run src/garden`): 4 files / 50 tests, **all
  passed**.
- Combined garden + vision-map + aria-atelier run: 23 files / 255
  tests — 250 passed, 5 failed in one file (`AriaAtelierView`), all
  five as 7.5 s test timeouts under memory pressure, with a vitest
  worker `onTaskUpdate` timeout (2 errors); a re-run of the combined
  set was OOM-killed by the 6 GB cell. Recorded as the
  environment-limited baseline, not an assertion failure set.
- `tsc -b`: exit 1 with exactly **18 `error TS` lines** — the known
  baseline set, unchanged.
