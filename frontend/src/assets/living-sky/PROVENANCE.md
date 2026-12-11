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
