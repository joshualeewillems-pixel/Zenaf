"""Ground plate rebuild v4.

The #652 plate's ground is a smooth parchment field (large-scale glow
+ slow vertical drift; local std < 1 in flat areas) plus raked-sand
rings, swirl strokes and rock clusters. Each place was pasted in as an
opaque rectangle of sheet art whose own ground dressing (pale swirls,
glows, shadow strips, scenery fragments) terminates at the rectangle's
straight edges. This rebuild:

  1. replaces each cut rectangle with the plate's own parchment field
     (art-masked blur field: art replaced by per-row medians, then a
     wide Gaussian, so the field carries the same large-scale glow as
     the surrounding ground),
  2. redraws the raked-sand ring family across the rectangles
     (centre/aspect/radii fitted from dip crossings on clean border
     columns and cross-checked visually; colour sampled on the
     visible strokes; alpha noise-modulated so the rings read raked,
     not vector-drawn),
  3. copies the arched bridge (ground scenery overlapping the Scrolls
     rectangle) back from the original plate: low-saturation art
     flood-connected to the bridge's core, so the stall's drape and
     the wisteria remnants are not restored.

Output: /tmp/blend/ground.png (1024x1536 RGB) + the rect mask.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

PLATE = 'frontend/src/assets/living-sky/plate.webp'

# Cut rectangles in the shipped plate (x0, y0, x1, y1), measured at
# full size (see the blending-pass report); sized to contain every
# remnant of each pasted cut, including strays above/beside the main
# block (well flowers, tea cherry, scrolls blossoms, bamboo leaves).
RECTS = {
    'bonsai':  (100, 664, 350, 890),
    'rotunda': (318, 642, 648, 894),
    'scrolls': (606, 592, 878, 858),
    'board':   (94, 884, 346, 1038),
    'bamboo':  (601, 844, 834, 1030),
    'well':    (316, 996, 600, 1210),
    'tea':     (596, 1040, 918, 1226),
}
BRIDGE_BOX = (612, 626, 856, 700)

img = Image.open(PLATE).convert('RGB')
W, H = img.size
a = np.asarray(img).astype(np.float64)
lum = a.mean(axis=2)
mx = a.max(axis=2); mn = a.min(axis=2)
sat = (mx - mn) / np.maximum(mx, 1)

rect_mask = np.zeros((H, W), bool)
for (x0, y0, x1, y1) in RECTS.values():
    rect_mask[y0:y1, x0:x1] = True

# --- parchment field: mask art (rects + high local texture + strong
# deviation from the row median), seed masked pixels with per-row
# medians, then blur wide; a second tighter pass follows.
local_std = np.sqrt(np.maximum(
    ndimage.uniform_filter(lum ** 2, 11) -
    ndimage.uniform_filter(lum, 11) ** 2, 0))
row_med = np.zeros(H)
for y in range(H):
    row_med[y] = np.median(lum[y][~rect_mask[y]])
art = rect_mask | (local_std > 2.5) | (np.abs(lum - row_med[:, None]) > 12)

rough = a.copy()
for c in range(3):
    ch_med = np.zeros(H)
    for y in range(H):
        vals = a[y, ~rect_mask[y], c]
        ch_med[y] = np.median(vals) if len(vals) else np.median(a[y, :, c])
    rough[:, :, c] = np.where(art, ch_med[:, None], a[:, :, c])

def blur3(im_arr, radius):
    return np.asarray(Image.fromarray(
        np.clip(im_arr, 0, 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(radius))).astype(np.float64)

field = blur3(rough, 45)
field = np.where(art[:, :, None], field, a)
field = blur3(field, 18)
field = np.where(art[:, :, None], field, a)

ground = a.copy()
ground[rect_mask] = field[rect_mask]

# --- raked-sand rings (fitted; see header of the report).
cx, cy, k = 478, 1133, 0.32
radii = [179, 234, 322, 394, 446, 491]
arc_col = (183, 154, 113)
mask_im = Image.new('L', (W, H), 0)
dr = ImageDraw.Draw(mask_im)
for r0 in radii:
    dr.ellipse([cx - r0, cy - r0 * k, cx + r0, cy + r0 * k],
               outline=255, width=5)
am = np.asarray(mask_im.filter(
    ImageFilter.GaussianBlur(1.3))).astype(np.float64) / 255.0
rng = np.random.default_rng(11)
coarse = rng.normal(0, 1, (H // 24 + 2, W // 24 + 2))
mod = np.asarray(Image.fromarray(
    ((coarse - coarse.min()) / (coarse.max() - coarse.min()) * 255
     ).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    ).astype(np.float64) / 255.0
am *= (0.55 + 0.45 * mod)
am *= rect_mask
ground = ground * (1 - am[:, :, None] * 0.8) + \
    np.array(arc_col, float)[None, None, :] * (am[:, :, None] * 0.8)

# --- bridge copy-back: the bridge is mist-faded, so its pale stone
# sits close to the field; take any real deviation from the field
# inside the bridge box, excluding the purple family (wisteria and
# drape have B > R; the stone never does).
bx0, by0, bx1, by1 = BRIDGE_BOX
diff = np.abs(a - field).max(axis=2)
rb = a[:, :, 0] - a[:, :, 2]
cand = np.zeros((H, W), bool)
cand[by0:by1, bx0:bx1] = (diff[by0:by1, bx0:bx1] > 3.5) & \
                         (rb[by0:by1, bx0:bx1] > 12) & \
                         (rb[by0:by1, bx0:bx1] < 60) & \
                         (a[by0:by1, bx0:bx1, 2] <= a[by0:by1, bx0:bx1, 0] + 6)
bridge = cand & rect_mask
ground[bridge] = a[bridge]
print('bridge pixels restored:', int(bridge.sum()))

out = Image.fromarray(np.clip(ground, 0, 255).astype(np.uint8))
out.save('/tmp/blend/ground.png')
np.save('/tmp/blend/rect_mask.npy', rect_mask)
print('saved /tmp/blend/ground.png')
