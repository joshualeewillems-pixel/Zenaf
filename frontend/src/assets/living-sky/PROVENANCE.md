# Living Sky scene assets — provenance

Shipped WebP conversions of the accepted Living Sky study assets
(founder acceptance 2026-11-16 02:05 PT; port plan
`zenaf-living-sky-port-plan-2026-11-16.md` §6). Converted once with PIL
at native resolution; do not re-derive from the study page (it inlines
base64 — these files are the shipped form).

| Shipped file | Study source | WebP quality | Bytes |
|---|---|---:|---:|
| `plate.webp` | `rendering-test-assets/world-plate/founder-world-plate-v2-2x3-2026-11-14.jpg` | q80 | 336,666 |
| `canopy-back.webp` | `rendering-test-assets/world-sky/canopy-back.png` | q82 | 248,798 |
| `canopy-fore.webp` | `rendering-test-assets/world-sky/canopy-fore.png` | q82 | 206,592 |
| `tree-painted.webp` | `rendering-test-assets/world-sky/tree-painted.png` | q85 | 100,300 |
| `glow-colour.webp` | `rendering-test-assets/world-sky/glow-colour.png` | q80 | 67,412 |
| `glow-white.webp` | `rendering-test-assets/world-sky/glow-white.png` | q80 | 64,676 |
| `enso-sun.webp` | `rendering-test-assets/world-sky/enso-sun-v3.png` (the founder's own ensō painting, crop/pad/resize only) | q88 | 68,040 |
| `enso-moon.webp` | `rendering-test-assets/world-sky/enso-moon.png` (the sun painting flipped, red keyed out) | q88 | 48,704 |
| `moon-face.webp` | `rendering-test-assets/world-sky/moon-face.png` (lavender face sampled from the founder's reference photo) | q85 | 20,076 |
| `wash-dawn.webp` | `rendering-test-assets/world-sky/wash-dawn.jpg` (pre-rendered ink wash, dawn/dusk) | q80 | 40,352 |

Total shipped image payload: 1,201,616 bytes.

Notes:
- The paper-moon variant (`moon-face-paper.png` in the study folder) is
  deliberately NOT ported — built 2026-11-16 01:03 PT, reverted by the
  founder 01:11 PT ("purple was better").
- The painted tree layers are 800×1320 (2× the 400×660 scene frame);
  the ensō assets are 480×480 displayed at 126/62 units; the moon face
  is 600×600 displayed at 40 local units (×1.5 wrapper).
- Sky data (stars, constellation lines, mountain silhouette path) lives
  with the code in `frontend/src/living-tree/sky-data/`, copied verbatim
  from `rendering-test-assets/world-sky/{stars-compact,lines-compact,sky-path}.json`.

## v3 repaint (2026-12-10, founder commission)

The six world layers below were rebuilt with PIL from the founder's
v3 sprites (in `~/workspace/user/files/`): the composition master
`79EC54FD…jpg` ("v3"), the tree alone on white `D144E402…jpg`, and the
separated parts sheet `0C224E78…jpg`. The labelled reference
`CD263A68…jpg` was used only to confirm which medallion sits in which
canopy cluster and which place is which; it is not shipped. The
painted red ensō sun and the scroll frame in the sprites do NOT ship
(the live sky owns the sky; the scene is borderless in-app). The
sprites' painted mid-air falling leaves were removed (the tree's
detached leaf components were dropped at keying); the fall itself is
now the ambient CSS leaf layer in `LivingSkyScene.tsx`. The ensō,
moon-face and wash assets above are unchanged. Anchors were
re-measured against the new painting (see `skyGeometry.ts`); the
build is recorded in `landing-imagery-v3-report-2026-12-10.md`.

| Shipped file | v3 source + method | WebP quality | Bytes |
|---|---|---:|---:|
| `plate.webp` | Composited at 1024×1536 (the established plate frame): procedural parchment (tone sampled from the v3 master) + mountain/waterfall cuts and the arched bridge keyed from the parts sheet with edge fades + raked-sand from the sheet's ground strip + the seven painted places (Rotunda, Bonsai, Scrolls, Strategy Board, Bamboo, Well, Tea) cut from the parts sheet by seed-filtered components, halo-suppressed, placed per the v3 master | q80 | 88,680 |
| `canopy-back.webp` | The tree from `D144E402…jpg`: white keyed (un-matted), detached falling-leaf components removed (largest component kept), placed so the canopy spans scene x 10–390 with its top at scene y 75 | q82 | 164,760 |
| `canopy-fore.webp` | Derived from the same keyed tree: per-column canopy bottom fringe + the hanging wisteria + branch/leaf edge detail, with holes punched at the seven seat medallions | q82 | 77,844 |
| `tree-painted.webp` | The fifteen medallion discs + YOU disc extracted as circular patches from the previous `tree-painted.webp` (they exist only as paint), re-seated at the v3 anchors over regenerated soft painted shadows | q82 | 97,008 |
| `glow-colour.webp` | The fifteen glow rings extracted as patches from the previous `glow-colour.webp` and re-seated at the v3 anchors (each ring travels with its node) | q82 | 87,528 |
| `glow-white.webp` | Same extraction from the previous `glow-white.webp` | q82 | 86,188 |

Total shipped image payload after the v3 repaint: 779,180 bytes
(the six rebuilt layers: 602,008; the four untouched assets: 177,172).

## Blending pass (2026-12-10, founder direction)

The v3 plate carried the seven places as composited rectangular
cuts; the founder sent the imagery back so the places would read as
one inhabited landscape while remaining independent interactive
assets. The places now ship as seven separate full-frame layers
(1024×1536, transparent elsewhere) over a ground-only plate, wired
into `LivingSkyScene.tsx` in the plate's own stack position (below
the tree/glows/medallions, under the same grades). Pipeline scripts:
`tools/blend/ground.py` and `tools/blend/places.py` in the repo.

- `plate.webp` is now the ground alone: the places' footprints are
  filled with the plate's own ground field (per-channel row-median
  field diffused into the masked rectangles, original non-art pixels
  restored), the raked-sand ring family (fitted from the surviving
  strokes: centre (478, 1133), aspect 0.32, radii 179/234/322/394/
  446/491, stroke (183, 154, 113)) redrawn continuously across the
  footprints it crosses, and the mist bridge — ground scenery the
  scrolls cut overlapped — restored from the v3 plate within its
  box. The places band reads as continuous parchment.
- Each `place-*.webp` was cut from the same parts sheet
  (`0C224E78…jpg`): keyed by RGB distance from the crop's border
  median (alpha ramp 15→46) with fringe un-matting, the sheet's
  neutral pale glow faded by a chroma rule (high luminance, low
  R−B), a crop-border fade so nothing ends at a straight edge, and
  specks under 24 px dropped. Each cut was aligned to its shipped
  plate position by whole-art edge cross-correlation, verified by
  independent landmark matches (rotunda door/steps, well spout/
  plaque, tea bowl/cloth agreed within 2 px), graded toward the
  plate's light on matched art pixels (per-channel median gains,
  clamped [0.95, 1.04]), matte-feathered (σ 1.1), and given a
  painted ground contact: a pooled shadow (the silhouette's base
  band squashed downward, colour (74, 58, 38)) plus raked-sand
  strokes overlapping the footprint's front edge and a few small
  stones at the seam. The places' painted content is unchanged —
  integration, not redesign. The tree layers, falling-leaf
  animation, sky/weather/ensō/moon/wash layers, medallion anchors
  and the avatar position are untouched.
- Consequence for the other plate consumers: `GardenScene`,
  `gardenPreload` and `palaceCanvas` use `plate.webp` as a backdrop;
  their backdrops now show the ground without the places (the
  living-tree scene composites the places back on top).

| Shipped file | Blending-pass source + method | WebP quality | Bytes |
|---|---|---:|---:|
| `plate.webp` | Ground only, per above (was the composited plate, 88,680) | q80 | 37,736 |
| `place-rotunda.webp` | Parts-sheet crop (462, 344, 816, 592), scale 0.890 at plate offset (344, 672) | q85 | 62,132 |
| `place-bonsai.webp` | Parts-sheet crop (0, 338, 330, 572), scale 0.755 at plate offset (125, 667) | q85 | 35,660 |
| `place-scrolls.webp` | Parts-sheet crop (936, 378, 1262, 564), scale 0.850 at plate offset (631, 683); the sheet bridge's right end excluded from the crop's top-left | q85 | 32,156 |
| `place-board.webp` | Parts-sheet crop (76, 532, 380, 758), scale 0.895 at plate offset (90, 861) | q85 | 44,692 |
| `place-bamboo.webp` | Parts-sheet crop (826, 556, 1034, 770), scale 1.035 at plate offset (624, 813) | q85 | 38,170 |
| `place-well.webp` | Parts-sheet crop (502, 586, 808, 794), scale 0.845 at plate offset (367, 1024); bamboo leaf tips excluded from the crop's top-right | q85 | 32,826 |
| `place-tea.webp` | Parts-sheet crop (1002, 608, 1280, 812), scale 1.020 at plate offset (645, 1056) | q85 | 38,634 |

Total shipped image payload after the blending pass: 1,012,506
bytes (ground + seven place layers: 322,006; the five rebuilt tree
layers: 513,328; the four untouched assets: 177,172) — +233,326
bytes against the v3 repaint's 779,180, the cost of the seven
places shipping as independent full-frame layers instead of art
baked into a single plate. The build is recorded in
`landing-imagery-blending-pass-report-2026-12-10.md`.

## Fable build (2026-12-10, founder direction — "have fable build it")

The founder rejected the v3/blending imagery live on device (the
paint-stack frame clipped the canopy into a visible rectangle at
the seat anchors, the glows bled past the foliage, and the places
still read as pasted cards) and directed that Claude Fable 5.2
build the replacement. Production was **authored by Claude Fable
5.2** as a single deterministic PIL script — preserved in the repo
at `tools/fable-build/build_layers.py` — and executed locally,
unmodified. Fable's diagnosis and script are recorded in
`landing-imagery-fable-build-report-2026-12-10.md`.

What changed in shape: the tree left the paint stack for the plate
frame (the stack's 800×1320 frame, placed by PAINTSTACK_TRANSFORM,
covers only scene x 30.6–369.4 / y ≥ 101.05, while the seat discs
reach x 25.3–377.1 and y 91.8 — the "rectangle" in the founder's
screenshot was the stack frame itself). The tree now ships as
`tree-world.webp`, a cropped plate-frame layer at the same
placement as before (canopy scene x 10–390, top y 75, knot at
YOU), and the stack's three tree layers ship fully transparent by
design (the glows, re-derived below, remain in the stack). The
seven places ship as cropped silhouette layers in the plate frame
(exact sub-rects, placed in `LivingSkyScene.tsx` at the scene
rects the script's audit printed), no longer full-frame. The plate
is ground + mountains + the places' contact shadows only.

| Shipped file | Fable-build source + method | WebP quality | Bytes |
|---|---|---:|---:|
| `plate.webp` | 1024×1536 opaque: parchment (tone sampled from the v3 master `79EC54FD…jpg`); the parts sheet's mountains multiplied in as ink (white vanishes — no rectangle possible), desaturated, set high behind the canopy as in v3; the sheet's raked-sand swirls multiplied into the middle ground and around the well; each place's contact shadow painted in at its footprint | auto (≤84) | 56,322 |
| `tree-world.webp` | The tree from `D144E402…jpg`: border-referenced density key with a haze gate, un-matting, component filter (the detached painted leaves dropped), zero-alpha frame; cropped 784×548 in the plate frame at plate offset (120, 128) — scene rect (−0.06, 65.33, 400.12, 279.67) | auto (≤84) | 151,800 |
| `place-bonsai.webp` | Parts sheet `0C224E78…jpg`: soft-keyed off the white (enclosed white transparent, ground shows through), hand-drawn garbage polygon, component filter, un-matted, tone-matched toward the parchment; cropped 246×190 at plate offset (112, 650) — scene rect (−4.14, 331.73, 125.55, 96.97) | auto (≤84) | 24,824 |
| `place-scrolls.webp` | Same pipeline; cropped 222×174 at plate offset (634, 664) — scene rect (262.26, 338.87, 113.30, 88.80) | auto (≤84) | 15,126 |
| `place-rotunda.webp` | Same pipeline; the garbage polygon hugs the dome to exclude the tree roots; cropped 384×240 at plate offset (316, 666) — scene rect (99.97, 339.89, 195.98, 122.48) | auto (≤84) | 30,038 |
| `place-board.webp` | Same pipeline; cropped 256×180 at plate offset (122, 886) — scene rect (0.96, 452.17, 130.65, 91.86) | auto (≤84) | 19,380 |
| `place-bamboo.webp` | Same pipeline; cropped 196×182 at plate offset (624, 848) — scene rect (257.16, 432.78, 100.03, 92.88) | auto (≤84) | 16,438 |
| `place-well.webp` | Same pipeline; cropped 314×172 at plate offset (324, 1028) — scene rect (104.05, 524.64, 160.25, 87.78) | auto (≤84) | 22,486 |
| `place-tea.webp` | Same pipeline; cropped 184×198 at plate offset (668, 1034) — scene rect (279.61, 527.70, 93.90, 101.05) | auto (≤84) | 13,144 |
| `glow-colour.webp` | Seat-centred glow fields multiplied by the eroded tree matte and a feathered frame guard, so no glow exists outside the foliage or reaches the stack frame; 800×1320 paint-stack frame | auto (≤84) | 70,834 |
| `glow-white.webp` | Same construction as `glow-colour.webp` | auto (≤84) | 38,668 |
| `canopy-back.webp` | Fully transparent by design (the tree ships as `tree-world.webp` in the plate frame); the stack slot is kept so the scene's layer order is unchanged | lossless | 86 |
| `tree-painted.webp` | Fully transparent by design, as above | lossless | 86 |
| `canopy-fore.webp` | Fully transparent by design, as above | lossless | 86 |

Total shipped image payload after the Fable build: 636,490 bytes
(the fourteen produced files: 459,318; the four untouched assets —
`enso-sun`, `enso-moon`, `moon-face`, `wash-dawn`: 177,172). The
script's audit gate passed before integration: every transparent
layer reports max alpha 0 in its outer 6-px frame (no rectangular
residue), and the production was verified in a full-stack dusk
composite before merge. On-device visual acceptance remains the
founder's verdict. The other plate consumers (`GardenScene`,
`gardenPreload`, `palaceCanvas`) still receive the ground plate as
their backdrop, now with the Fable ground and contact shadows.

## The painting itself (2026-12-10, founder ruling — "Put in the picture", refined the same evening)

The founder ruled that the layered rebuilds did not reduplicate
his v3 master painting and directed that the painting itself ship,
then refined the ruling the same evening: its painted sky comes
out (the built sky keeps that region), the seat light pulses stay,
and everything below the sky cut must remain visible.

| Shipped file | Source + method | WebP quality | Bytes |
|---|---|---:|---:|
| `world-scroll.webp` | The v3 master `79EC54FD…jpg` (941×1670) at its full frame, with its painted sky removed ALONG THE MOUNTAIN-RIDGE CONTOUR (amendment 2026-12-10 — the founder rejected the first build's straight row-335 cut, which took the ridge's highest tips with the sky): alpha above the ridge silhouette, every tip preserved, the wordmark, red ensō sun and all cloud swirls removed with the sky. The boundary was fitted per column (a seam over a parchment/ink classification, crest-tracked across both left peaks, hand-finished where a swirl dips to the right-hand ridge) and feathered over ~3 px. Converted once with PIL; no retouching, no cropping, no repainting below the contour | q85 | 445,848 |
| `glow-colour.webp` | Re-seated 2026-12-10 (supersedes the Fable-build row above): the same seat-centred glow fields (same colours, same measured radial profile, peak alpha 158) re-centred on the amended seat anchors, multiplied by a foliage matte derived from the painting itself and a feathered frame guard; 800×1320 paint-stack frame | q85 | 5,554 |
| `glow-white.webp` | Same re-seating as `glow-colour.webp` (peak alpha 128, warm white) | q85 | 4,732 |

In `LivingSkyScene` the painting replaces the plate, the
plate-frame tree/place layers and the paint stack's tree layers,
placed contained in the 400×660 frame at x=0, y=−49.88, w=400,
h=709.88 (full width at its own aspect, bottom flush with the
frame; the frame clip crops the transparent band's overflow, and
every painting row keeps the scene position the first build's
mapping gave it). The seat glow layers (`glow-colour`,
`glow-white`) stay in the paint stack — the light pulses at the
seven seat anchors, per the founder's refinement, re-seated on
the amended anchors below. `plate.webp` is untouched: `GardenScene`,
`gardenPreload` and `palaceCanvas` keep the Fable ground plate as
their backdrop. The layered files (`tree-world`, `place-*`,
`canopy-*`, `tree-painted`) remain on disk; the scene no longer
references them. The scene's image payload is now 633,306 bytes
(world-scroll 445,848 + glows 10,286 + the four untouched assets
177,172).

Anchor standing (amendment 2026-12-10, on the founder's ruling):
the seven seat anchors were re-measured onto the painting as an
EQUIDISTANT ARC of the same character as the old arc — a circle
of radius 162.6 about (204.8, 307.2), span 148.5°, discs equally
spaced 24.75° (70.2 units of arc) apart, fitted jointly to the
painting's seven hue-cluster centroids as placed. Residuals to
the centroids run 2.1–23.3 units and every disc centre lands on
its own cluster's foliage (verified against hue masks). YOU and
all seven place nodes are exactly where they were — the founder
has the roots under consideration and no root treatment is made.
Method and full tables are in
`landing-scroll-implementation-report-2026-12-10.md` (Amendment
addendum). On-device visual acceptance remains the founder's
verdict.

## Bottom line (2026-12-10, founder ruling 21:18 PT)

Two rulings on the shipped painting scene; no asset file changes.

**Place labels are quality words, not names.** The seven place
nodes' `name` fields in `skyGeometry.ts` (the hit overlay's
aria-labels) are now the founder's own words: Rotunda —
**security**; Strategy Board — **strategy**; Bonsai —
**discernment**; Scrolls — **creativity**; Bamboo Garden —
**growth**; Well — **coordinating**; Tea & Kintsugi —
**relationships**. Rotunda's "security" is the founder's word
and OVERRIDES the record's "architecture" (the Guardian's domain
"Architecture & Stewardship" in `local_ai/council/jurisdictions.py`,
which the earlier label examination had designated); his word
stands. Seat-circle labels are untouched.

**The root circles are out; the place logos stand in a line.**
The seven place nodes no longer sit at their ground positions in
the painting — the places and the root zone are left clear. Their
strand logos (the circular emblems resolved by
`resolveStrandLogo`, until now carried on this surface only as
paint) render in the hit overlay in ONE horizontal line across
the bottom of the scene, just above the painting's bottom scroll
roller, at 0.625× their root-disc size (disc 25.4 → 15.9, hit
30 → 18.8), evenly spaced on the (i + ½)·400/7 grid (x = 28.6,
85.7, 142.9, 200, 257.1, 314.3, 371.4), in the painting's own
left-to-right place order: Bonsai, Strategy Board, Rotunda,
Well, Bamboo Garden, Tea & Kintsugi, Scrolls. The roller's band,
measured on the placed asset (x=0, y=−49.88, w=400, h=709.88):
its end-knob tops stand at scene y ≈ 623.9 (source row ≈1585)
and the cylinder's top at ≈ 628.6 (row ≈1596), its bottom flush
with the frame at 660. The line's centre is y = 604, so the
logos' lower edge (619.9) clears the roller by ~4 units and the
line sits inside the frame. Node ids, tap behaviour and
destinations are unchanged — only position, size, and the label
words moved. The "Anchor standing" paragraph above is superseded
for the place nodes by this section; the seat arc, YOU, and the
glow pair stand as amended. On-device visual acceptance remains
the founder's verdict.

## Scroll completion (2026-12-11, founder directives)

Five directives on the shipped painting scene; the build is
recorded in `landing-scroll-completion-report-2026-12-11.md`.

- `world-scroll.webp` — matte EXTENDED (was 445,848 bytes; now
  465,262): the cream scroll-parchment behind and between the
  branches and trunk is cut away so the built sky shows through
  behind the tree. Method: on the 941×1670 source, a pixel was a
  cut candidate where it was clean parchment (luminance > 192,
  R−B > 45, local 9×9 std < 20), inside the region rows
  250–1010 / cols 24–917, and on an already-transparent-adjacent
  or ≥350 px component (36 components, 28,879 px kept).
  Protected spatially, never cut: the rotunda dome and body, the
  bridge, both waterfalls, the wisteria trellis interior, the
  scrolls stall, and the grey mountain masses (they fail the
  warm-cream test in any case). The cut is the candidate mask
  eroded 3×3 and feathered (gaussian σ 1.2) into the alpha; no
  colour pixel changed. Mountains, tree, buildings and the
  ground/sand world stay opaque.
- `scroll-top-roller.webp` — NEW (27,658 bytes): the source
  painting's top roller, rows 0–76 of the 941×1670 master —
  cylinder, end knobs and the centre lotus emblem. Smooth plain
  parchment keyed out (luminance > 195, R−B > 45, local 7×7
  std < 10), the cylinder core band (rows 19–61) forced opaque,
  feather σ 0.9; the wordmark lotus's stray petal tip at the
  strip's bottom centre (rows 70–76, cols 440–505) cleared. The
  wordmark and painted ensō do NOT ship. Placed across the
  scene's top at 400 × 32.31 units.
- `falls-mask-left.png` (3,491 bytes) / `falls-mask-right.png`
  (2,205 bytes) — NEW: the two waterfall channels for Aria's
  water (fallsWater.ts), luminance-encoded like the Garden's
  channel mask. Left: crop box (100, 428)–(175, 556) of the
  source — the hand-measured cascade polygon modulated by the
  water brightness score (L − 1.1·(R−B)), feather σ 1.2. Right:
  crop box (648, 892)–(758, 975) — the cascade thresholded on
  the same score (> 158), opened/closed, largest component,
  holes filled, feather σ 1.2.
- `sky-data/sky-path.json` — regenerated from the extended
  matte's FULL alpha (boundary-edge loops on the 400×660 scene
  grid, Douglas-Peucker ε 0.7 sky / 0.9 pockets): 28 loops,
  609 points, raster agreement with the asset's alpha 99.58%.
  The mask is now the painting's transparency itself — the
  ridge sky plus the behind-tree pockets.

Code-side, same build: the ambient falling-leaves layer is
removed entirely; the seven plaques are lettered in the hit
overlay (PLAQUE_LABELS in skyGeometry.ts, measured cartouche
boxes on the source: bonsai (102–228, 912–962), rotunda
(386–560, 955–1001), scrolls (725–870, 951–996), board
(78–182, 1155–1198), bamboo (747–887, 1147–1200), well
(362–507, 1442–1487), tea (692–850, 1462–1515)); the
waterfalls run Aria's ResonanceField water downward under the
Garden's flip law. On-device visual acceptance remains the
founder's verdict.

## Scroll2 fix (2026-12-11, founder's on-device defect report)

- `falls-mask-left.png` / `falls-mask-right.png` — RETIRED.
  Their ink sat on the rock beside the left cascade (source
  x 110–160, where the white channel runs at x 78–125) and
  covered only the left ~60% of the right fan; the founder's
  zooms showed both painted falls bare with the field running
  on bare rock.
- `falls-channel-left.webp` (2,882 bytes, 94×172) /
  `falls-channel-right.webp` (3,878 bytes, 166×96) — NEW:
  the channels re-traced on the white water itself, per-pixel
  on the placed asset. Left: source box (74, 416)–(168, 588),
  the ribbon beside the red maples, lip to pool. Right: source
  box (622, 874)–(788, 970), the full fan under the bridge,
  lip to the stall canopy. Method (both): a hand polygon
  around the cascade ∩ a water score (luminance − 1.1·(R−B);
  measured water ≈170–249 against rock/parchment ≈122–137),
  soft alpha ramp, closing + hole fill inside the polygon,
  components < 60 px dropped, purple-canopy pixels excluded
  (right), feather σ 1.2, shipped as lossless luminance WebP
  (the loader's maskAlphaFromLuminance contract is unchanged).
  Ink bounds verified against the cascades visually (overlay
  renders) and by score sampling. FALL_CHANNELS in
  fallsWater.ts carries the matching scene rects.
- No other asset changed. Code-side, same fix: the celestial
  group rides below the painting (occlusion by the painting's
  alpha; grades paint as backdrop + world-masked passes; the
  wash stays with the sky); the plaque words are re-centred on
  flood-fill-measured INNER cartouches (PLAQUE_LABELS); the
  plaque hit rects claim their own taps (pointer-events: all,
  stopPropagation, data-node-id parity with the bottom line).

## Scroll3 fix (2026-12-11, founder's on-device defect report)

- `world-scroll.webp` — the painting's painted static leaves
  REMOVED (was 465,262 bytes; now 458,216 bytes, re-encoded
  once at the established q85). Five isolated leaf+halo
  motifs hanging in the sky pockets were cut to transparency
  (they sat over regions the extended matte had already made
  transparent, so the cuts open onto the built sky; no
  inpainting). Inventory (source px, 941×1670 frame; scene
  rect = ×0.42508, y −49.88): P1 red leaf, left trunk pocket,
  final cut 1,256 px, bbox x[301,341] y[715,762] (scene
  (128.0, 254.0)–(145.0, 274.0)); P2 orange leaf, same pocket
  upper right, 862 px, x[335,367] y[712,748]; P3 orange leaf,
  same pocket lower, 1,590 px, x[252,313] y[754,812]; P4 red
  leaf, same pocket lower left, 1,819 px, x[239,294]
  y[784,841]; B1 blue leaf, pocket right of the trunk above
  the bridge, 1,361 px, x[596,645] y[705,754]. Method: each
  motif taken as its leaf+stem+halo body (the alpha≥128
  component where the matte had isolated it; an
  erosion-severed core dilated back inside painted pixels
  where a thin wisp bridge joined it; a hand polygon ∩
  painted pixels ∩ a distance cap where the halo merges with
  the pocket's parchment rim), then extended twice over the
  motif's own faint painted outline strokes (alpha 25–200,
  then 6–200, within a few px) so no contour ghost survives;
  dark form pixels (bark/stone) were excluded throughout
  except at each leaf's own stem. One further candidate was
  PROTECTED, not cut: a purple leaf at source (578–620,
  765–800), right of the trunk — it hangs on OPAQUE parchment,
  not over a pocket, so cutting it would have opened a
  leaf-shaped hole in the parchment field. The animated
  falling-leaves layer is restored in code the same build
  (LivingSkyScene.tsx, LEAF_SPEC).
- `sky-data/sky-path.json` — regenerated from the new alpha
  by the documented derivation (see skyData.ts): 30 loops,
  636 points, 99.46% raster agreement (was 28 loops, 609
  points).
- `world-grade-mask.webp` — NEW (28,500 bytes, 800×1320,
  lossless): the painting's alpha rendered in FRAME
  coordinates (the painting's placed footprint: full 800
  width, height 709.88×2, top at −49.88×2), stored with the
  alpha value in both the RGB channels and the alpha channel
  so it reads identically as an alpha-mode or luminance-mode
  CSS mask. It scopes the scene's world grade pass
  (LivingSkyScene.tsx's grade divs), replacing the 30-loop
  vector `lsky-world-mask` in the zoom-crash fix.
- `well-pool-mask.webp` — NEW (1,026 bytes, 199×44, lossless
  luminance): the Well basin's water surface. Source box
  (344, 1365)–(543, 1409); an ellipse fitted to the measured
  violet water surface (source (352, 1373)–(535, 1401),
  inset inside the stone rim), feathered σ1.6. Scene rect
  WELL_POOL_CHANNEL (146.2, 530.4, 84.6×18.7) in
  fallsWater.ts.
- `well-spout-mask.webp` — NEW (2,144 bytes, 70×106, lossless
  luminance): the Well spout's falling stream. Source box
  (420, 1298)–(490, 1404); the stream's bright water (min
  RGB > 165, saturation < 55) inside a tapering hand polygon
  from the pipe mouth to the splash, components < 6 px
  dropped, feathered σ1.4. Scene rect WELL_SPOUT_CHANNEL
  (178.5, 501.9, 29.8×45.1).
- Code-side, same fix: the water composite runs per channel
  on small canvases from one shared field (fallsWater.ts);
  the precip canvas hides outside precipitation; the fog's
  backdrop-filter and the clouds'/shadows' filters exist only
  while their weather shows. On-device visual acceptance
  remains the founder's verdict — for the zoom crash,
  explicitly unconfirmed until he zooms.
