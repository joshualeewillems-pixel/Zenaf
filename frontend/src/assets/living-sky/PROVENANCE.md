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
