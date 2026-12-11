"""Place layers (final): cut the seven places from the founder's
parts sheet with proper keying/matting (no rectangular slab), place
each at its shipped position in the #652 plate (transforms measured
by whole-art edge NCC and verified by independent landmark matches —
door/steps, spout/plaque, bowl/cloth agreed within 2 px), grade
toward the plate's light on matched art pixels, feather the matte,
and give each a painted ground contact: a pooled shadow squashed to
the base + raked-sand strokes overlapping the footprint edge.

Outputs: /tmp/blend/place-<name>.png (1024x1536 RGBA) per place.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

SHEET = '/home/hatch/workspace/user/files/' \
        '0C224E78-EDDE-47C0-8265-07312F662772-photo-' \
        '9668F21C-4A37-44E7-9369-CD14089C36F8.jpg'
PLATE = 'frontend/src/assets/living-sky/plate.webp'
W, H = 1024, 1536
PARCH = np.array([207.0, 172.0, 125.0])
SHADOW_COL = (74, 58, 38)
SAND_COL = (190, 162, 118)

# crop in the sheet; rect the place occupied in the shipped plate;
# measured transform: uniform scale + top-left offset in plate px.
PLACES = {
    'rotunda': dict(crop=(462, 344, 816, 592), rect=(318, 642, 648, 894),
                    scale=0.89, off=(344, 672)),
    'bonsai':  dict(crop=(0, 338, 330, 572), rect=(100, 664, 350, 890),
                    scale=0.755, off=(125, 667)),
    'scrolls': dict(crop=(936, 378, 1262, 564), rect=(606, 592, 878, 858),
                    scale=0.85, off=(631, 683)),
    'board':   dict(crop=(76, 532, 380, 758), rect=(94, 884, 346, 1038),
                    scale=0.895, off=(90, 861)),
    'bamboo':  dict(crop=(826, 556, 1034, 770), rect=(601, 844, 834, 1030),
                    scale=1.035, off=(624, 813)),
    'well':    dict(crop=(502, 586, 808, 794), rect=(316, 996, 600, 1210),
                    scale=0.845, off=(367, 1024)),
    'tea':     dict(crop=(1002, 608, 1280, 812), rect=(596, 1040, 918, 1226),
                    scale=1.02, off=(645, 1056)),
}
EXCLUDE = {'scrolls': (0, 0, 86, 40),
           # bamboo leaf tips intruding into the extended well crop
           'well': (288, 0, 306, 64)}
Z_ORDER = ['rotunda', 'bonsai', 'scrolls', 'board', 'bamboo', 'well', 'tea']

sheet = Image.open(SHEET).convert('RGB')
plate = np.asarray(Image.open(PLATE).convert('RGB')).astype(np.float64)


def key_cut(crop_im, t0=15.0, t1=46.0):
    a = np.asarray(crop_im).astype(np.float64)
    border = np.concatenate([
        a[:6, :, :].reshape(-1, 3), a[-6:, :, :].reshape(-1, 3),
        a[:, :6, :].reshape(-1, 3), a[:, -6:, :].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    d = np.sqrt(((a - bg) ** 2).sum(axis=2))
    alpha = np.clip((d - t0) / (t1 - t0), 0, 1)
    al = alpha[:, :, None]
    rgb = np.where(al > 0.001,
                   np.clip((a - (1 - al) * bg) / np.maximum(al, 0.001),
                           0, 255), a)
    return rgb, alpha


for name in Z_ORDER:
    cfg = PLACES[name]
    cx0, cy0, cx1, cy1 = cfg['crop']
    crop_im = sheet.crop((cx0, cy0, cx1, cy1))
    rgb, alpha = key_cut(crop_im)
    if name in EXCLUDE:
        ex0, ey0, ex1, ey1 = EXCLUDE[name]
        alpha[ey0:ey1, ex0:ex1] = 0
    # Fade the sheet's neutral pale glow (lum high, R-B low): it is
    # sheet dressing, not place — left in, it lands on the plate as a
    # soft light patch with the crop's shape. Warm pale art (stone,
    # plaques, sand swirls) has R-B well above the glow's and stays.
    lum = rgb.mean(axis=2)
    rb = rgb[:, :, 0] - rgb[:, :, 2]
    f1 = np.clip((lum - 185) / 50.0, 0, 1)
    f2 = np.clip((26 - rb) / 20.0, 0, 1)
    alpha = alpha * (1 - 0.82 * f1 * f2)
    alpha = alpha ** 1.2
    # Border fade: anything the crop rectangle cut (cloud strokes,
    # glow extents) tapers out instead of ending at a straight edge.
    hh, ww = alpha.shape
    xs_e = np.minimum(np.arange(ww), ww - 1 - np.arange(ww))
    fx = np.clip(xs_e / 12.0, 0, 1)[None, :]
    fy = np.minimum(np.clip(np.arange(hh) / 12.0, 0, 1),
                    np.clip((hh - 1 - np.arange(hh)) / 6.0, 0, 1))[:, None]
    alpha = alpha * fx * fy
    lab, n = ndimage.label(alpha > 0.35)
    if n:
        sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
        keep = np.zeros_like(alpha, bool)
        for i, s in enumerate(sizes, start=1):
            if s >= 24:
                keep |= lab == i
        alpha = np.where(keep, alpha, 0)

    s = cfg['scale']
    nw = max(8, int(round(crop_im.width * s)))
    nh = max(8, int(round(crop_im.height * s)))
    cut = Image.fromarray(
        np.dstack([rgb, alpha * 255]).astype(np.uint8), 'RGBA'
    ).resize((nw, nh), Image.LANCZOS)
    carr = np.asarray(cut).astype(np.float64)
    calpha = carr[:, :, 3] / 255.0
    px, py = cfg['off']
    win = plate[py:py + nh, px:px + nw]
    both = (calpha > 0.65) & \
        (np.abs(win - PARCH[None, None, :]).max(axis=2) > 26)
    if both.sum() > 200:
        gains = np.median(win[both], axis=0) / np.maximum(
            np.median(carr[:, :, :3][both], axis=0), 1)
        gains = np.clip(gains, 0.95, 1.04)
    else:
        gains = np.ones(3)
    carr[:, :, :3] = np.clip(carr[:, :, :3] * gains[None, None, :], 0, 255)
    cut = Image.fromarray(carr.astype(np.uint8), 'RGBA')

    # feather the matte (plate scale)
    ca = np.asarray(cut)[:, :, 3].astype(np.float64) / 255.0
    ca = np.asarray(Image.fromarray(
        (ca * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(1.1))).astype(np.float64) / 255.0
    cut.putalpha(Image.fromarray((ca * 255).astype(np.uint8)))

    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    layer.alpha_composite(cut, (px, py))
    la = np.asarray(layer).astype(np.float64)
    art_alpha = la[:, :, 3] / 255.0

    # --- ground contact, built in plate space under the art.
    ys, xs = np.where(art_alpha > 0.5)
    base_y = int(np.percentile(ys, 99.5))
    top_y = int(np.percentile(ys, 0.5))
    base_x0 = int(np.percentile(xs, 1))
    base_x1 = int(np.percentile(xs, 99))
    h_art = base_y - top_y

    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    # pooled shadow: bottom band of the silhouette, stretched down
    band_top = base_y - int(0.30 * h_art)
    band = Image.fromarray(
        (art_alpha[band_top:base_y + 1, :] * 255).astype(np.uint8))
    band_h = base_y - band_top + 17
    band = band.resize((W, band_h), Image.BICUBIC).filter(
        ImageFilter.GaussianBlur(6))
    ba = np.asarray(band).astype(np.float64) / 255.0
    # vertical ramp: strongest at the base line, fading downward
    ramp = np.clip(1.15 - np.abs(
        np.arange(band_h) - (base_y - band_top)) / 26.0, 0, 1)
    ba *= ramp[:, None]
    sh = np.zeros((H, W, 4), np.float64)
    sh[band_top:band_top + band_h, :, 3] = ba * 0.40 * 255
    sh[:, :, 0], sh[:, :, 1], sh[:, :, 2] = SHADOW_COL
    shadow = Image.fromarray(sh.astype(np.uint8), 'RGBA')
    # tight contact line at the base
    band2 = Image.fromarray(
        (art_alpha[max(0, base_y - 7):base_y + 1, :] * 255
         ).astype(np.uint8)).resize((W, 14), Image.BICUBIC).filter(
        ImageFilter.GaussianBlur(2.5))
    b2 = np.asarray(band2).astype(np.float64) / 255.0
    sh2 = np.zeros((H, W, 4), np.float64)
    sh2[base_y - 7:base_y + 7, :, 3] = b2 * 0.33 * 255
    sh2[:, :, 0], sh2[:, :, 1], sh2[:, :, 2] = SHADOW_COL
    shadow.alpha_composite(Image.fromarray(sh2.astype(np.uint8), 'RGBA'))

    final = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    final.alpha_composite(shadow)
    final.alpha_composite(layer)

    # --- raked-sand strokes overlapping the footprint edge: drawn
    # over the art's base but only where the art itself is faint, so
    # they read as ground lying in front of the base.
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    rng = np.random.default_rng(hash(name) % 997)
    cxm = (base_x0 + base_x1) / 2
    for j, (dy, wd, al0) in enumerate(((4, 5, 150), (12, 4, 110))):
        yy = base_y + dy
        x_a = base_x0 + 4 + rng.integers(0, 6)
        x_b = base_x1 - 4 - rng.integers(0, 6)
        # gentle arc: sag downward at the ends (raked curve)
        pts = []
        for t in np.linspace(0, 1, 24):
            xx = x_a + (x_b - x_a) * t
            yyy = yy + 5.5 * (2 * t - 1) ** 2 - 2
            pts.append((xx, yyy))
        dr.line(pts, fill=SAND_COL + (al0,), width=wd)
    # a few small stones at the base edge
    for _ in range(5):
        sx = rng.integers(base_x0 + 2, max(base_x0 + 3, base_x1 - 8))
        sy = base_y + rng.integers(1, 9)
        r = rng.integers(2, 5)
        dr.ellipse([sx - r, sy - r * 0.6, sx + r, sy + r * 0.6],
                   fill=(150, 132, 105, 120))
    ov = ov.filter(ImageFilter.GaussianBlur(1.2))
    oa = np.asarray(ov).astype(np.float64)
    oa[:, :, 3] *= np.clip(1.15 - art_alpha, 0, 1)
    final.alpha_composite(Image.fromarray(oa.astype(np.uint8), 'RGBA'))

    final.save('/tmp/blend/place-%s.png' % name)
    print('%s: placed scale %.3f off %s base_y %d' %
          (name, s, cfg['off'], base_y))

print('final layers saved')
