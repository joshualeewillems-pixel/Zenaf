#!/usr/bin/env python3
"""
build_layers.py -- Zenaf landing scene imagery (Fable build).

usage: python3 build_layers.py <sprite_dir> <out_dir> [--bake-places]

Reads   79EC54FD* (v3 master: parchment tone), 0C224E78* (parts sheet),
        D144E402* (tree sprite) from <sprite_dir>.
Writes  plate.webp                      1024x1536 opaque
        tree-world.webp + place-*.webp  cropped RGBA layers in the PLATE frame
        glow-colour.webp glow-white.webp   800x1320 RGBA (paint stack frame)
        canopy-back.webp tree-painted.webp canopy-fore.webp  800x1320, empty
Python 3.12 + Pillow only. Deterministic.

All sheet coordinates below are in a 1284x856 reference space (the size the
attachments were measured at) and are rescaled to the real file size.
"""
import io
import os
import random
import sys
from array import array
from collections import Counter

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

LANCZOS = Image.Resampling.LANCZOS
BICUBIC = Image.Resampling.BICUBIC

# ----------------------------------------------------------------- geometry
REF_W, REF_H = 1284.0, 856.0
PLATE_W, PLATE_H = 1024, 1536
RECT_X, RECT_Y, RECT_W, RECT_H = -61.3, 0.0, 522.6, 783.9      # SKY_PLATE_RECT
K = PLATE_W / RECT_W                      # plate px per scene unit (1.95943)
STACK_W, STACK_H = 800, 1320
SCENE_W, SCENE_H = 400.0, 660.0
ST_TX, ST_TY, ST_SC = 0.0765 * SCENE_W, 0.1531 * SCENE_H, 0.8469  # PAINTSTACK

SEATS = [  # (name, x, y, disc radius) scene units -- DO NOT MOVE
    ("mentor", 50.7, 221.2, 25.4), ("champion", 95.4, 164.9, 25.4),
    ("guardian", 136.0, 123.3, 25.4), ("maverick", 207.9, 117.2, 25.4),
    ("ambassador", 293.3, 147.2, 25.4), ("conductor", 351.7, 160.4, 25.4),
    ("skeptic", 331.8, 223.1, 25.4), ("you", 198.1, 246.0, 28.8),
]

# tree placement (scene units): canopy x 10..390, top y 75 (knot lands on YOU)
TREE_LEFT, TREE_RIGHT, TREE_TOP = 10.0, 390.0, 75.0
TREE_BOX = (120, 128, 784, 548)           # x, y, w, h in plate px

# zones of the tree sprite that hold the detached painted leaves (ref coords)
LEAF_ZONES = [
    (372, 420, 500, 520), (350, 520, 480, 592),   # left fall
    (770, 430, 875, 590),                          # right fall
    (575, 268, 632, 322), (695, 312, 760, 368),    # two in the branch gaps
]

# places: polygon/seed/anchor in ref coords of the parts sheet; anchor_scene
# is the hit node; s = scene units per ref px; box = layer rect in plate px.
PLACES = [
    dict(name="bonsai", file="place-bonsai.webp", s=0.36,
         poly=[(2, 338), (308, 338), (308, 563), (2, 563)],
         seed=(130, 410, 215, 445), anchor_ref=(170, 428),
         anchor_scene=(64.0, 372.0), box=(112, 650, 246, 190)),
    dict(name="scrolls", file="place-scrolls.webp", s=0.40,
         poly=[(990, 376), (1150, 376), (1186, 392), (1190, 520), (1150, 560),
               (975, 560), (945, 520), (945, 425), (968, 400)],
         seed=(1040, 425, 1120, 455), anchor_ref=(1080, 440),
         anchor_scene=(324.0, 372.0), box=(634, 664, 222, 174)),
    dict(name="rotunda", file="place-rotunda.webp", s=0.42,
         poly=[(640, 347), (612, 352), (585, 364), (566, 380), (554, 398),
               (545, 420), (538, 432), (512, 440), (498, 455), (470, 470),
               (466, 555), (420, 575), (420, 600), (850, 600), (850, 575),
               (814, 555), (810, 470), (782, 455), (768, 440), (742, 432),
               (735, 420), (726, 398), (714, 380), (695, 364), (668, 352)],
         seed=(600, 480, 680, 540), anchor_ref=(640, 447),
         anchor_scene=(200.0, 390.0), box=(316, 666, 384, 240)),
    dict(name="board", file="place-board.webp", s=0.40,
         poly=[(128, 560), (352, 560), (364, 600), (362, 690), (408, 696),
               (408, 746), (165, 750), (158, 690), (122, 650), (122, 590)],
         seed=(215, 612, 295, 642), anchor_ref=(255, 627),
         anchor_scene=(62.0, 487.0), box=(122, 886, 256, 180)),
    dict(name="bamboo", file="place-bamboo.webp", s=0.40,
         poly=[(835, 556), (1040, 556), (1040, 645), (990, 682), (990, 748),
               (852, 748), (830, 700)],
         seed=(900, 620, 960, 700), anchor_ref=(935, 650),
         anchor_scene=(307.0, 478.0), box=(624, 848, 196, 182)),
    dict(name="well", file="place-well.webp", s=0.40,
         poly=[(610, 602), (705, 602), (712, 640), (795, 645), (800, 740),
               (770, 780), (465, 780), (440, 740), (445, 645), (560, 640),
               (600, 620)],
         seed=(560, 690, 690, 740), anchor_ref=(625, 700),
         anchor_scene=(186.0, 572.0), box=(324, 1028, 314, 172)),
    dict(name="tea", file="place-tea.webp", s=0.40,
         poly=[(1075, 580), (1160, 580), (1160, 650), (1186, 668), (1186, 752),
               (1158, 752), (1158, 792), (1028, 792), (1028, 752), (990, 752),
               (990, 668), (1030, 650)],
         seed=(1040, 690, 1140, 715), anchor_ref=(1088, 705),
         anchor_scene=(326.0, 586.0), box=(668, 1034, 184, 198)),
]

# plate ink (multiplied into the parchment): polygon in ref coords, the
# polygon bbox top-left lands at dest (scene units), s = scene units / ref px.
POLY_MTN_L = [(62, 100), (388, 100), (388, 150), (335, 165), (290, 185),
              (262, 205), (240, 230), (205, 232), (140, 196), (98, 146),
              (62, 140)]
POLY_MTN_R = [(965, 122), (1050, 122), (1078, 132), (1100, 152), (1150, 158),
              (1200, 152), (1262, 152), (1262, 178), (1180, 178), (1085, 225),
              (1010, 225), (965, 190)]
POLY_CLIFF_L = [(4, 146), (95, 146), (140, 200), (200, 235), (246, 280),
                (246, 336), (4, 336)]
POLY_CLIFF_R = [(1180, 172), (1284, 172), (1284, 318), (1090, 318),
                (1085, 285), (1100, 235), (1150, 195)]
POLY_BRIDGE = [(778, 378), (830, 352), (880, 342), (935, 350), (990, 376),
               (990, 412), (905, 412), (880, 396), (778, 396)]
POLY_SAND_A = [(215, 752), (450, 752), (470, 784), (615, 784), (615, 840),
               (215, 840)]
POLY_SAND_B = [(640, 784), (800, 784), (810, 752), (1022, 752), (1022, 840),
               (640, 840)]
POLY_CAIRN = [(6, 722), (84, 722), (86, 686), (156, 686), (156, 760),
              (218, 766), (218, 838), (6, 838)]
POLY_BLOSSOM = [(3, 596), (120, 596), (120, 650), (86, 684), (84, 720),
                (3, 720)]
POLY_ROCKS_R = [(1162, 730), (1270, 730), (1270, 838), (1030, 838),
                (1030, 800), (1162, 796)]

PLATE_INK = [  # (label, polygon, dest scene (x, y), s, opacity, desat)
    ("mountains-left", POLY_MTN_L, (-28.0, 118.0), 0.50, 0.70, 1.0),
    ("mountains-right", POLY_MTN_R, (270.0, 100.0), 0.50, 0.70, 1.0),
    ("cliff-left", POLY_CLIFF_L, (-22.0, 250.0), 0.42, 0.85, 0.0),
    ("cliff-right", POLY_CLIFF_R, (322.0, 262.0), 0.42, 0.85, 0.0),
    ("bridge", POLY_BRIDGE, (262.0, 322.0), 0.40, 0.80, 0.0),
    ("sand-mid-a", POLY_SAND_A, (120.0, 462.0), 0.38, 0.90, 0.0),
    ("sand-mid-b", POLY_SAND_B, (150.0, 498.0), 0.36, 0.90, 0.0),
    ("sand-low-a", POLY_SAND_A, (40.0, 612.0), 0.45, 0.90, 0.0),
    ("sand-low-b", POLY_SAND_B, (205.0, 622.0), 0.45, 0.90, 0.0),
    ("cairn", POLY_CAIRN, (0.0, 548.0), 0.40, 0.95, 0.0),
    ("blossom", POLY_BLOSSOM, (-4.0, 604.0), 0.42, 0.95, 0.0),
    ("rocks-right", POLY_ROCKS_R, (305.0, 622.0), 0.40, 0.95, 0.0),
]

PARCHMENT_REF = (232, 203, 154)
OTHER_ASSETS_BYTES = 177_172        # enso-sun/moon, moon-face, wash-dawn
PAYLOAD_LIMIT = 1_200_000
QUALITIES = (84, 78, 72, 64, 56, 48)


# ------------------------------------------------------------------ helpers
def clampi(v):
    return 0 if v < 0 else 255 if v > 255 else int(round(v))


def find_sprite(src_dir, prefix):
    for fn in sorted(os.listdir(src_dir)):
        if fn.upper().startswith(prefix):
            return os.path.join(src_dir, fn)
    raise SystemExit("missing sprite with prefix %s in %s" % (prefix, src_dir))


def thresh(img, t):
    return img.point([255 if v >= t else 0 for v in range(256)])


def ramp_lut(lo, hi):
    return [0 if v <= lo else 255 if v >= hi
            else clampi((v - lo) * 255.0 / (hi - lo)) for v in range(256)]


def border_bg(rgb):
    """Median colour of the outer frame of a sprite sheet (its 'white')."""
    w, h = rgb.size
    t = max(4, w // 200)
    strip = Image.new("RGB", (2 * w + 2 * h, t))
    strip.paste(rgb.crop((0, 0, w, t)), (0, 0))
    strip.paste(rgb.crop((0, h - t, w, h)), (w, 0))
    strip.paste(rgb.crop((0, 0, t, h)).transpose(Image.Transpose.ROTATE_90),
                (2 * w, 0))
    strip.paste(rgb.crop((w - t, 0, w, h)).transpose(Image.Transpose.ROTATE_90),
                (2 * w + h, 0))
    out = []
    for ch in strip.split():
        hist = ch.histogram()
        half = sum(hist) / 2.0
        acc = 0
        med = 255
        for v, c in enumerate(hist):
            acc += c
            if acc >= half:
                med = v
                break
        out.append(max(200, med))
    return tuple(out)


def density(rgb, bg):
    """Ink density: how far any channel falls below the sheet white."""
    d = None
    for ch, b in zip(rgb.split(), bg):
        e = ch.point([max(0, b - v) for v in range(256)])
        d = e if d is None else ImageChops.lighter(d, e)
    return d


def make_matte(rgb, lo, hi, solid_thr):
    """Soft key off the white + haze gate. Returns (alpha, bg)."""
    bg = border_bg(rgb)
    d = density(rgb, bg)
    alpha = d.point(ramp_lut(lo, hi))
    r = max(3, int(round(rgb.size[0] * 0.004)))
    gate = thresh(d, solid_thr).filter(ImageFilter.MaxFilter(2 * r + 1))
    gate = gate.filter(ImageFilter.GaussianBlur(r * 0.5))
    alpha = ImageChops.multiply(alpha, gate)
    alpha = alpha.point([0 if v < 10 else v for v in range(256)])
    return alpha, bg


def unmatte(rgb, alpha, bg):
    """Remove the white the edge pixels were blended with (banded divide)."""
    out = rgb.copy()
    step = 12
    for a0 in range(12, 252, step):
        a1 = a0 + step
        am = a0 + step / 2.0
        band = alpha.point([255 if a0 <= v < a1 else 0 for v in range(256)])
        if band.getbbox() is None:
            continue
        lut = []
        for b in bg:
            lut += [clampi(b - (b - v) * 255.0 / am) for v in range(256)]
        out.paste(rgb.point(lut), (0, 0), band)
    return out


def label(mask):
    """8-connected components of a 0/255 'L' image.
    Returns (labels array over the 1px-padded grid, n, W, H)."""
    w, h = mask.size
    W, H = w + 2, h + 2
    pad = Image.new("L", (W, H), 0)
    pad.paste(mask, (1, 1))
    m = bytearray(pad.tobytes())
    lab = array("i", [0]) * (W * H)
    offs = (-W - 1, -W, -W + 1, -1, 1, W - 1, W, W + 1)
    n = 0
    pos = m.find(255)
    while pos != -1:
        n += 1
        m[pos] = 0
        lab[pos] = n
        stack = [pos]
        while stack:
            p = stack.pop()
            for o in offs:
                q = p + o
                if m[q]:
                    m[q] = 0
                    lab[q] = n
                    stack.append(q)
        pos = m.find(255, pos + 1)
    return lab, n, W, H


def pad1_bytes(img):
    w, h = img.size
    pad = Image.new("L", (w + 2, h + 2), 0)
    pad.paste(img, (1, 1))
    return pad.tobytes()


def mask_from_labels(lab, W, H, table):
    data = bytes(map(table.__getitem__, lab))
    return Image.frombytes("L", (W, H), data).crop((1, 1, W - 1, H - 1))


def frame_guard(size, zero=8, full=20):
    """0 in the outer `zero` px, feathering up to 255 by ~`full` px."""
    w, h = size
    g = Image.new("L", (w, h), 0)
    mid = (zero + full) // 2
    ImageDraw.Draw(g).rectangle((mid, mid, w - 1 - mid, h - 1 - mid), fill=255)
    g = g.filter(ImageFilter.GaussianBlur((full - zero) / 3.0))
    hard = Image.new("L", (w, h), 0)
    ImageDraw.Draw(hard).rectangle((zero, zero, w - 1 - zero, h - 1 - zero),
                                   fill=255)
    return ImageChops.multiply(g, hard)


def scene_to_plate(sx, sy):
    return (sx - RECT_X) * K, (sy - RECT_Y) * K


# ---------------------------------------------------------------- parchment
def sample_parchment(v3):
    w, h = v3.size
    box = (int(0.51 * w), int(0.13 * h), int(0.63 * w), int(0.175 * h))
    px = v3.crop(box).resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    return tuple(max(r - 28, min(r + 28, int(c)))
                 for c, r in zip(px, PARCHMENT_REF))


def make_parchment(tone):
    rng = random.Random(20261210)
    acc = Image.new("L", (PLATE_W, PLATE_H), 128)
    for (w, h, amp) in ((7, 10, 9.0), (26, 39, 6.0), (128, 192, 4.0),
                        (512, 768, 2.0)):
        n = Image.frombytes("L", (w, h), rng.randbytes(w * h))
        n = n.resize((PLATE_W, PLATE_H), BICUBIC)
        n = n.point([clampi(128 + (v - 128) * amp / 128.0) for v in range(256)])
        acc = ImageChops.add(acc, n, 1, -128)
    chans = []
    for c, g in zip(tone, (1.0, 1.0, 1.15)):
        chans.append(acc.point([clampi(c + (v - 128) * g) for v in range(256)]))
    img = Image.merge("RGB", chans)
    vg = Image.radial_gradient("L").resize((PLATE_W, PLATE_H), BICUBIC)
    vg = vg.point([255 - int(max(0, v - 120) * 0.16) for v in range(256)])
    return ImageChops.multiply(img, Image.merge("RGB", (vg, vg, vg)))


# ---------------------------------------------------------------- plate ink
def ink(plate, sheet, fx, fy, poly, dest, s, opacity, desat, feather=5.0):
    """Multiply a polygon of the white-normalised sheet into the plate."""
    W, H = sheet.size
    xs = [p[0] * fx for p in poly]
    ys = [p[1] * fy for p in poly]
    pad = int(round(3 * feather * fx)) + 2
    bx0 = max(0, int(min(xs)) - pad)
    by0 = max(0, int(min(ys)) - pad)
    bx1 = min(W, int(max(xs)) + pad + 1)
    by1 = min(H, int(max(ys)) + pad + 1)
    cw, ch = bx1 - bx0, by1 - by0
    crop = sheet.crop((bx0, by0, bx1, by1))
    m = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(m).polygon([(x - bx0, y - by0) for x, y in zip(xs, ys)],
                              fill=255)
    m = m.filter(ImageFilter.GaussianBlur(feather * fx))
    if desat > 0:
        g = crop.convert("L").convert("RGB")
        crop = Image.blend(crop, g, desat)
    scx, scy = s * K / fx, s * K / fy
    tw, th = max(1, int(round(cw * scx))), max(1, int(round(ch * scy)))
    crop = crop.resize((tw, th), LANCZOS)
    m = m.resize((tw, th), LANCZOS)
    m = m.point([clampi(v * opacity) for v in range(256)])
    px, py = scene_to_plate(dest[0], dest[1])
    X0 = int(round(px - (min(xs) - bx0) * scx))
    Y0 = int(round(py - (min(ys) - by0) * scy))
    region = plate.crop((X0, Y0, X0 + tw, Y0 + th))
    plate.paste(ImageChops.multiply(region, crop), (X0, Y0), m)


def contact_shadow(plate, layer, x0, y0):
    """Soft ground shadow under a place, painted into the plate."""
    a = layer.getchannel("A")
    w, h = a.size
    ramp = Image.linear_gradient("L").resize((w, h), BICUBIC)
    ramp = ramp.point([0 if v < 150 else min(255, int((v - 150) * 255 / 70))
                       for v in range(256)])
    sh = ImageChops.multiply(a, ramp)
    big = Image.new("L", (w + 48, h + 48), 0)
    big.paste(sh, (24, 29))
    big = big.filter(ImageFilter.GaussianBlur(7))
    big = big.point([int(v * 0.32) for v in range(256)])
    X, Y = x0 - 24, y0 - 24
    region = plate.crop((X, Y, X + w + 48, Y + h + 48))
    dark = ImageChops.multiply(
        region, Image.new("RGB", region.size, (158, 128, 104)))
    plate.paste(dark, (X, Y), big)


# ------------------------------------------------------------------- places
def cut_place(spec, um, alpha, hard, fx, fy, tone):
    W, H = um.size
    xs = [p[0] * fx for p in spec["poly"]]
    ys = [p[1] * fy for p in spec["poly"]]
    pad = int(round(40 * fx))
    bx0 = max(0, int(min(xs)) - pad)
    by0 = max(0, int(min(ys)) - pad)
    bx1 = min(W, int(max(xs)) + pad + 1)
    by1 = min(H, int(max(ys)) + pad + 1)
    box = (bx0, by0, bx1, by1)
    cw, ch = bx1 - bx0, by1 - by0

    poly_l = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(poly_l).polygon(
        [(x - bx0, y - by0) for x, y in zip(xs, ys)], fill=255)
    seed_l = Image.new("L", (cw, ch), 0)
    sx0, sy0, sx1, sy1 = spec["seed"]
    ImageDraw.Draw(seed_l).rectangle(
        (sx0 * fx - bx0, sy0 * fy - by0, sx1 * fx - bx0, sy1 * fy - by0),
        fill=255)

    lab, n, W2, H2 = label(hard.crop(box))
    pb = pad1_bytes(poly_l)
    sb = pad1_bytes(seed_l)
    area = [0] * (n + 1)
    inp = [0] * (n + 1)
    sd = [0] * (n + 1)
    for i, l in enumerate(lab):
        if l:
            area[l] += 1
            if pb[i]:
                inp[l] += 1
            if sb[i]:
                sd[l] += 1
    keep = [0] * (n + 1)
    kept = 0
    if n:
        best = max(range(1, n + 1), key=inp.__getitem__)
        keep[best] = 255
        for l in range(1, n + 1):
            if sd[l] > 0 or (area[l] >= 20 and inp[l] >= 0.85 * area[l]):
                keep[l] = 255
        kept = sum(1 for v in keep if v)
    km = mask_from_labels(lab, W2, H2, keep).filter(ImageFilter.MaxFilter(5))
    a = ImageChops.multiply(alpha.crop(box), km)
    a = ImageChops.multiply(a, poly_l.filter(ImageFilter.GaussianBlur(3 * fx)))

    rgb = um.crop(box)
    toned = ImageChops.multiply(rgb, Image.new("RGB", rgb.size, tone))
    rgb = Image.blend(rgb, toned, 0.45)
    rgba = Image.merge("RGBA", (*rgb.split(), a))

    S = spec["s"] * K
    scx, scy = S / fx, S / fy
    tw, th = max(1, int(round(cw * scx))), max(1, int(round(ch * scy)))
    rgba = rgba.resize((tw, th), LANCZOS)

    AX, AY = scene_to_plate(*spec["anchor_scene"])
    arx, ary = spec["anchor_ref"]
    X0 = AX - (arx * fx - bx0) * scx
    Y0 = AY - (ary * fy - by0) * scy
    lx, ly, lw, lh = spec["box"]
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    layer.paste(rgba, (int(round(X0 - lx)), int(round(Y0 - ly))))
    la = ImageChops.multiply(layer.getchannel("A"), frame_guard((lw, lh)))
    layer.putalpha(la)
    print("  place %-8s components=%d kept=%d" % (spec["name"], n, kept))
    return layer


# --------------------------------------------------------------------- tree
def build_tree(sprite):
    w, h = sprite.size
    alpha, bg = make_matte(sprite, 14, 52, 80)
    hard = thresh(alpha, 128)

    # 1) detached painted leaves: isolated small components inside the zones
    limit = 0.0008 * w * h
    removed = 0
    for (zx0, zy0, zx1, zy1) in LEAF_ZONES:
        box = (int(zx0 / REF_W * w), int(zy0 / REF_H * h),
               int(zx1 / REF_W * w), int(zy1 / REF_H * h))
        lab, n, W2, H2 = label(hard.crop(box))
        if not n:
            continue
        cnt = Counter(lab)
        touch = set()
        for x in range(1, W2 - 1):
            touch.add(lab[W2 + x])
            touch.add(lab[(H2 - 2) * W2 + x])
        for y in range(1, H2 - 1):
            touch.add(lab[y * W2 + 1])
            touch.add(lab[y * W2 + W2 - 2])
        kill = [0] * (n + 1)
        for l in range(1, n + 1):
            if l not in touch and cnt[l] < limit:
                kill[l] = 255
                removed += 1
        if any(kill):
            km = mask_from_labels(lab, W2, H2, kill)
            km = km.filter(ImageFilter.MaxFilter(7))
            alpha.paste(0, (box[0], box[1], box[0] + km.size[0],
                            box[1] + km.size[1]), km)

    # 2) global: keep the tree (largest merged component) and large pieces
    hard = thresh(alpha, 128)
    r = max(1, int(round(w * 0.0023)))
    dil = hard.filter(ImageFilter.MaxFilter(2 * r + 1))
    lab, n, W2, H2 = label(dil)
    cnt = Counter(lab)
    cnt[0] = 0
    biggest = max(cnt.values()) if n else 0
    min_keep = 0.0012 * w * h
    keep = [0] * (n + 1)
    dropped = 0
    for l in range(1, n + 1):
        if cnt[l] == biggest or cnt[l] >= min_keep:
            keep[l] = 255
        else:
            dropped += 1
    alpha = ImageChops.multiply(alpha, mask_from_labels(lab, W2, H2, keep))

    um = unmatte(sprite, alpha, bg)
    bbox = thresh(alpha, 9).getbbox()
    if bbox is None:
        raise SystemExit("tree matte is empty -- sprite white level wrong?")
    rgba = Image.merge("RGBA", (*um.split(), alpha)).crop(bbox)
    bw, bh = rgba.size
    sc = (TREE_RIGHT - TREE_LEFT) * K / bw
    tw, th = int(round(bw * sc)), int(round(bh * sc))
    rgba = rgba.resize((tw, th), LANCZOS)
    XL, YT = scene_to_plate(TREE_LEFT, TREE_TOP)
    lx, ly, lw, lh = TREE_BOX
    layer = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    layer.paste(rgba, (int(round(XL - lx)), int(round(YT - ly))))
    la = ImageChops.multiply(layer.getchannel("A"), frame_guard((lw, lh)))
    layer.putalpha(la)
    print("  tree: sheet white=%s bbox=%s zone-leaves removed=%d "
          "stray components dropped=%d placed %dx%d px, roots end scene y=%.1f"
          % (bg, bbox, removed, dropped, tw, th, (YT + th) / K))
    return layer


# -------------------------------------------------------------------- glows
def build_glows(tree_layer):
    a_ = 2.0 / (K * ST_SC)                    # stack px per plate px
    lx, ly, lw, lh = TREE_BOX
    U0 = a_ * lx + 2.0 * (RECT_X - ST_TX) / ST_SC
    V0 = a_ * ly + 2.0 * (RECT_Y - ST_TY) / ST_SC
    ts = tree_layer.resize((int(round(lw * a_)), int(round(lh * a_))), LANCZOS)
    stack = Image.new("RGBA", (STACK_W, STACK_H), (0, 0, 0, 0))
    stack.paste(ts, (int(round(U0)), int(round(V0))))
    matte = stack.getchannel("A")
    matte_in = matte.filter(ImageFilter.MinFilter(5))
    matte_in = matte_in.filter(ImageFilter.GaussianBlur(2.5))
    guard = frame_guard((STACK_W, STACK_H), zero=8, full=36)

    def field(radius_mul):
        P = 320
        f = Image.new("L", (STACK_W + 2 * P, STACK_H + 2 * P), 0)
        base = Image.radial_gradient("L")
        lut = []
        for v in range(256):
            t = (255 - v) / 255.0
            lut.append(clampi(255 * t * t * (3 - 2 * t)))
        base = base.point(lut)
        for (_, sx, sy, rad) in SEATS:
            u = 2.0 * (sx - ST_TX) / ST_SC
            v = 2.0 * (sy - ST_TY) / ST_SC
            r = int(round(2.0 * rad / ST_SC * radius_mul))
            tile = base.resize((2 * r, 2 * r), BICUBIC)
            x, y = int(round(u)) - r + P, int(round(v)) - r + P
            reg = f.crop((x, y, x + 2 * r, y + 2 * r))
            f.paste(ImageChops.lighter(reg, tile), (x, y))
        return f.crop((P, P, P + STACK_W, P + STACK_H))

    def clip(fld, gain):
        a = ImageChops.multiply(ImageChops.multiply(fld, matte_in), guard)
        return a.point([clampi(v * gain) for v in range(256)])

    col = Image.new("RGB", (STACK_W, STACK_H), (255, 255, 255))
    col.paste(stack.convert("RGB"), (0, 0), matte)
    col = ImageEnhance.Color(col).enhance(1.3)
    col = Image.blend(col, ImageChops.screen(col, col), 0.5)
    col = col.filter(ImageFilter.GaussianBlur(8))
    glow_colour = Image.merge("RGBA", (*col.split(), clip(field(2.0), 0.62)))

    white = Image.new("RGB", (STACK_W, STACK_H), (255, 248, 236))
    glow_white = Image.merge("RGBA", (*white.split(), clip(field(1.35), 0.50)))
    return glow_colour, glow_white


# ------------------------------------------------------------- encode/audit
def encode(img, q, lossless=False):
    buf = io.BytesIO()
    if lossless:
        img.save(buf, "WEBP", lossless=True, quality=100, method=6)
    else:
        img.save(buf, "WEBP", quality=q, method=6)
    return buf.getvalue()


def audit_one(name, data):
    im = Image.open(io.BytesIO(data))
    im.load()
    ok = True
    if im.mode != "RGBA":
        print("  %-20s %4dx%-4d %8d B  opaque" %
              (name, im.size[0], im.size[1], len(data)))
        return ok
    a = im.getchannel("A")
    w, h = a.size
    t = 6
    fm = 0
    for box in ((0, 0, w, t), (0, h - t, w, h), (0, 0, t, h), (w - t, 0, w, h)):
        fm = max(fm, a.crop(box).getextrema()[1])
    bbox = thresh(a, 9).getbbox()
    if fm != 0:
        ok = False
    print("  %-20s %4dx%-4d %8d B  alpha-bbox=%s  frame-max-alpha=%d%s" %
          (name, w, h, len(data), bbox,           fm, "" if fm == 0 else "  FAIL: alpha touches the frame"))
    return ok


def audit(files):
    """files: list of (name, bytes, expected size or None, must_be_opaque)."""
    print("audit:")
    ok = True
    total = 0
    for name, data, want_size, want_opaque in files:
        total += len(data)
        if not audit_one(name, data):
            ok = False
        im = Image.open(io.BytesIO(data))
        if want_size is not None and im.size != want_size:
            print("    FAIL: %s is %dx%d, expected %dx%d" %
                  (name, im.size[0], im.size[1], want_size[0], want_size[1]))
            ok = False
        if want_opaque and im.mode == "RGBA":
            print("    FAIL: %s must be opaque" % name)
            ok = False
        if not want_opaque and im.mode != "RGBA":
            print("    FAIL: %s must carry alpha" % name)
            ok = False
    grand = total + OTHER_ASSETS_BYTES
    print("  layers written here : %8d B" % total)
    print("  other scene assets  : %8d B" % OTHER_ASSETS_BYTES)
    print("  total payload       : %8d B  (limit %d B)%s" %
          (grand, PAYLOAD_LIMIT,
           "" if grand <= PAYLOAD_LIMIT else "  FAIL: over budget"))
    if grand > PAYLOAD_LIMIT:
        ok = False
    return ok


# ------------------------------------------------------------ plate assembly
def load_rgb(path):
    """Open a sprite as RGB; any transparency is flattened onto white."""
    im = Image.open(path)
    im.load()
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        flat = Image.new("RGB", im.size, (255, 255, 255))
        flat.paste(im.convert("RGB"), (0, 0), im.getchannel("A"))
        return flat
    return im.convert("RGB")


def normalise_white(rgb, bg):
    """Scale each channel so the sheet's own 'white' becomes 255."""
    lut = []
    for b in bg:
        lut += [clampi(v * 255.0 / b) for v in range(256)]
    return rgb.point(lut)


def build_plate(v3, parts, bake_places):
    """Returns (plate RGB 1024x1536, [(spec, layer RGBA)])."""
    tone = sample_parchment(v3)
    print("  parchment tone=%s" % (tone,))
    plate = make_parchment(tone)

    w, h = parts.size
    fx, fy = w / REF_W, h / REF_H
    alpha, bg = make_matte(parts, 14, 52, 80)
    hard = thresh(alpha, 128)
    um = unmatte(parts, alpha, bg)
    sheet = normalise_white(parts, bg)
    print("  parts sheet %dx%d white=%s" % (w, h, bg))

    for (lbl, poly, dest, s, opacity, desat) in PLATE_INK:
        ink(plate, sheet, fx, fy, poly, dest, s, opacity, desat)
        print("  ink %-16s at scene (%.1f, %.1f)" % (lbl, dest[0], dest[1]))

    places = []
    for spec in PLACES:
        layer = cut_place(spec, um, alpha, hard, fx, fy, tone)
        lx, ly = spec["box"][0], spec["box"][1]
        contact_shadow(plate, layer, lx, ly)
        places.append((spec, layer))

    if bake_places:
        for spec, layer in places:
            lx, ly = spec["box"][0], spec["box"][1]
            plate.paste(layer.convert("RGB"), (lx, ly), layer.getchannel("A"))
        print("  places baked into the plate")

    return plate, places


# --------------------------------------------------------------------- main
def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a for a in sys.argv[1:] if a.startswith("--")]
    for f in flags:
        if f != "--bake-places":
            raise SystemExit("unknown flag %s" % f)
    if len(args) != 2:
        raise SystemExit(
            "usage: python3 build_layers.py <sprite_dir> <out_dir> "
            "[--bake-places]")
    sprite_dir, out_dir = args
    bake_places = "--bake-places" in flags
    os.makedirs(out_dir, exist_ok=True)

    v3 = load_rgb(find_sprite(sprite_dir, "79EC54FD"))
    parts = load_rgb(find_sprite(sprite_dir, "0C224E78"))
    tree_sprite = load_rgb(find_sprite(sprite_dir, "D144E402"))

    print("build:")
    plate, places = build_plate(v3, parts, bake_places)
    tree_layer = build_tree(tree_sprite)
    glow_colour, glow_white = build_glows(tree_layer)
    empty = Image.new("RGBA", (STACK_W, STACK_H), (0, 0, 0, 0))

    # (name, image, expected size or None, opaque, lossless)
    items = [("plate.webp", plate.convert("RGB"),
              (PLATE_W, PLATE_H), True, False)]
    offsets = [("tree-world.webp", TREE_BOX[0], TREE_BOX[1],
                TREE_BOX[2], TREE_BOX[3])]
    items.append(("tree-world.webp", tree_layer,
                  (TREE_BOX[2], TREE_BOX[3]), False, False))
    if not bake_places:
        for spec, layer in places:
            lx, ly, lw, lh = spec["box"]
            items.append((spec["file"], layer, (lw, lh), False, False))
            offsets.append((spec["file"], lx, ly, lw, lh))
    items.append(("glow-colour.webp", glow_colour,
                  (STACK_W, STACK_H), False, False))
    items.append(("glow-white.webp", glow_white,
                  (STACK_W, STACK_H), False, False))
    for name in ("canopy-back.webp", "tree-painted.webp", "canopy-fore.webp"):
        items.append((name, empty, (STACK_W, STACK_H), False, True))

    # pick the highest quality that keeps the whole scene under budget
    encoded = None
    used_q = None
    for q in QUALITIES:
        encoded = [(name, encode(img, q, lossless), size, opaque)
                   for (name, img, size, opaque, lossless) in items]
        used_q = q
        total = sum(len(d) for (_, d, _, _) in encoded) + OTHER_ASSETS_BYTES
        if total <= PAYLOAD_LIMIT:
            break
    print("  encoded at quality %d" % used_q)

    for name, data, _, _ in encoded:
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)

    print("layer offsets (plate frame %dx%d, px):" % (PLATE_W, PLATE_H))
    for name, x, y, w, h in offsets:
        print("  %-20s offset=(%d, %d) size=%dx%d  scene rect x=%.2f y=%.2f "
              "w=%.2f h=%.2f" % (name, x, y, w, h,
                                 x / K + RECT_X, y / K + RECT_Y, w / K, h / K))
    if bake_places:
        print("  (--bake-places: places are in plate.webp, "
              "no place-*.webp written)")

    ok = audit(encoded)
    if not ok:
        raise SystemExit(1)
    print("ok")


if __name__ == "__main__":
    main()