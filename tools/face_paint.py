"""The Echoz face print: the flat artwork that tools/render_pedal.py lays on the 3D box.

    python tools/face_paint.py
writes, into tools/chassis/:
    face.png         the colour
    face_metal.png   white where the surface is bare metal (the brushed silver plate)
    face_height.png  the rubber pad's relief (its lip and the moulded Greasy.wtf mark) and the plate's edge

After the reference product photo (reference only, never shipped): a gloss white compact enclosure, a brushed silver
control plate with CHECK and E.LEVEL / TONE / FEEDBACK / S-TIME, the teal jack labels, the teal wordmark (ours: "Echoz",
drawn in our own letterforms, its z echoing away), EZ-2, and the rubber pad with the Greasy.wtf mark where a maker's
logo would normally sit. No maker name, logo or product name. Everything is drawn from code with fixed seeds.
MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 6                                        # texture pixels per face unit
SS = 4
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")          # OFL
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")  # OFL
OUT = os.path.join(HERE, "chassis")

WHITE = (234, 235, 232)                      # the body paint (the 3D walls use the same colour)
SILVER = (166, 160, 147)                     # the brushed plate, warm like the photo's
TEAL = (0, 138, 158)
INK = (20, 19, 18)
RUBBER = (34, 34, 36)


def var_font(path, size, weight):
    f = ImageFont.truetype(path, int(round(size * K)))
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def mont(size, weight=800):
    return var_font(FONT_MONT, size, weight)


def semi(size):
    return ImageFont.truetype(FONT_SEMI, int(round(size * K)))


def P(*v):
    return [a * K for a in v]


def text(im, xy, s, fnt, fill, track=0.2, anchor="mm", xs=0.90, stroke=0.0):
    """Tracked text in face units, set a little narrow (xs); returns its width in face units."""
    tmp = ImageDraw.Draw(Image.new("L", (4, 4)))
    st = int(round(stroke * K))
    widths = [tmp.textlength(ch, font=fnt) + 2 * st for ch in s]
    total = sum(widths) + track * K / xs * (len(s) - 1)
    asc, desc = fnt.getmetrics()
    th = asc + desc
    pad = 4 * K
    m = Image.new("L", (int(total) + 2 * pad, th + 2 * pad), 0)
    d = ImageDraw.Draw(m)
    x = pad
    for ch, w_ in zip(s, widths):
        d.text((x + st, pad), ch, font=fnt, fill=255, stroke_width=st, stroke_fill=255)
        x += w_ + track * K / xs
    out_w = total * xs
    m = m.resize((int(round(m.width * xs)), m.height), Image.LANCZOS)
    x0 = xy[0] * K - out_w / 2 if anchor[0] == "m" else (xy[0] * K - out_w if anchor[0] == "r" else xy[0] * K)
    y0 = xy[1] * K - th / 2
    ink = Image.new("RGBA", m.size, tuple(fill) + (255,))
    ink.putalpha(m)
    im.alpha_composite(ink, (int(round(x0 - pad * xs)), int(round(y0 - pad))))
    return out_w / K


def arrow_left(im, x, y, s=1.0, col=TEAL):
    """The pedal's jack arrow: a heavy shaft and a chevron head with round ends."""
    d = ImageDraw.Draw(im)
    L, hh = 22 * s, 8.0 * s
    ws, wh = 3.8 * s, 4.6 * s
    d.line(P(x + 2, y, x + L, y), fill=col, width=int(round(ws * K)))
    d.line(P(x + hh, y - hh, x, y, x + hh, y + hh), fill=col, width=int(round(wh * K)), joint="curve")
    for ex, ey in ((x + hh, y - hh), (x + hh, y + hh), (x, y)):
        d.ellipse(P(ex - wh / 2, ey - wh / 2, ex + wh / 2, ey + wh / 2), fill=col)


def boxed(im, x, y, ch, hw=10.5, hh=11.5):
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(P(x - hw, y - hh, x + hw, y + hh), radius=3 * K, fill=TEAL)
    text(im, (x, y), ch, mont(16.5), WHITE, 0, xs=1.0)


def _arc(cx, cy, r, a0, a1, n=18):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / n)))
            for k in range(n + 1)]


def wordmark(scale=1.0):
    """'Echoz' as an L mask plus the baseline's y inside it: the wide, rounded, even-weight geometric of the pedal's own
    lettering, stroked from centre lines (no font has it). Returns (mask, cap height, z box) with the z box in mask px."""
    s = SS
    A, X, t, g = 48.0 * scale, 35.0 * scale, 7.2 * scale, 11.0 * scale
    r = 11.0 * scale
    top, xt, base = t / 2, A - X + t / 2, A - t / 2
    paths = []
    # E: stem, three arms, rounded corners
    x = t / 2
    ew = 34.0 * scale
    paths.append([(x + ew, top), (x + r, top)] + _arc(x + r, top + r, r, -90, -180) + _arc(x + r, base - r, r, 180, 90)
                 + [(x + ew, base)])
    paths.append([(x, (top + base) / 2), (x + ew * 0.82, (top + base) / 2)])
    x += ew + t + g
    # c: an open rounded box
    cw = 33.0 * scale
    paths.append([(x + cw, xt + r * 0.15)] + [(x + cw - r * 0.6, xt)] + [(x + r, xt)] + _arc(x + r, xt + r, r, -90, -180)
                 + _arc(x + r, base - r, r, 180, 90) + [(x + cw - r * 0.6, base), (x + cw, base - r * 0.15)])
    x += cw + t + g * 0.9
    # h: tall stem and a rounded shoulder
    hw = 33.0 * scale
    paths.append([(x, top), (x, base)])
    paths.append([(x, xt + r)] + _arc(x + r, xt + r, r, -180, -90) + _arc(x + hw - r, xt + r, r, -90, 0) + [(x + hw, base)])
    x += hw + t + g
    # o: a rounded box
    ow = 36.0 * scale
    paths.append([(x + ow, xt + r)] + _arc(x + ow - r, xt + r, r, 0, -90) + _arc(x + r, xt + r, r, -90, -180)
                 + _arc(x + r, base - r, r, 180, 90) + _arc(x + ow - r, base - r, r, 90, 0) + [(x + ow, xt + r)])
    x += ow + t + g * 0.85
    # z
    zw = 31.0 * scale
    zx0 = x
    paths.append([(x, xt), (x + zw, xt), (x, base), (x + zw, base)])
    x += zw + t / 2
    w, h = int(math.ceil(x)) + 2, int(math.ceil(A)) + 2
    m = Image.new("L", (w * s, h * s), 0)
    d = ImageDraw.Draw(m)
    rr = t * s / 2
    for pts in paths:
        q = [(px * s, py * s) for (px, py) in pts]
        d.line(q, fill=255, width=int(round(t * s)), joint="curve")
        for (px, py) in q:
            d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=255)
    return m.resize((w, h), Image.LANCZOS), A, (zx0 - t / 2, xt - t / 2, zx0 + zw + t / 2, base + t / 2)


def noise(w, h, seed, cell):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (max(2, int(h / cell) + 1), max(2, int(w / cell) + 1))).astype(np.float32)
    im = Image.fromarray(np.clip(n * 40 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.BICUBIC)
    return (np.asarray(im, np.float32) - 128) / 40


def brushed(w, h, seed):
    """Horizontal brushing: noise stretched very wide, two scales."""
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), np.float32)
    for cell_x, cell_y, amp in ((170 * K, 1, 1.0), (40 * K, 1, 0.6), (8 * K, 1, 0.35)):
        n = rng.normal(0, 1, (max(2, h // cell_y + 1), max(2, w // cell_x + 2))).astype(np.float32)
        im = Image.fromarray(np.clip(n * 40 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.BILINEAR)
        out += (np.asarray(im, np.float32) - 128) / 40 * amp
    return out


def silver_plate(im):
    x0, y0, x1, y1 = G.PANEL
    W_, H_ = im.size
    pm = Image.new("L", im.size, 0)
    ImageDraw.Draw(pm).rounded_rectangle(P(x0, y0, x1, y1), radius=8 * K, fill=255)
    pa = np.zeros((H_, W_, 3), np.float32) + np.array(SILVER, np.float32)
    pa += brushed(W_, H_, 3)[:, :, None] * 9.0
    yy = np.linspace(0, 1, H_, dtype=np.float32)[:, None, None]
    xx = np.linspace(0, 1, W_, dtype=np.float32)[None, :, None]
    pa += 10.0 * np.exp(-((xx - 0.34) / 0.20) ** 2) - 6.0 * yy          # a soft vertical sheen, like light on brushing
    im.paste(Image.fromarray(np.clip(pa, 0, 255).astype(np.uint8), "RGB").convert("RGBA"), (0, 0), pm)
    return pm


def paint():
    W_, H_ = G.FW * K, G.FH * K
    arr = np.zeros((H_, W_, 3), np.float32) + np.array(WHITE, np.float32)
    arr += noise(W_, H_, 70, 1.5 * K)[:, :, None] * 0.9
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    metal = silver_plate(im)

    # --- the silver plate's print -------------------------------------------------------------------------------
    text(im, (G.LED[0], G.CHECK_V), "CHECK", semi(17.5), INK, 0.6, xs=0.92)
    for u, name in zip(G.KNOB_CX, G.KNOB_NAMES):
        text(im, (u, G.LABEL_V), name, semi(18.0), INK, 0.3, xs=0.88, stroke=0.18)
    d = ImageDraw.Draw(im)
    for u in G.KNOB_CX:                       # the scale's end dots at 7 and 5 o'clock
        for ang in (-133.0, 133.0):
            a = math.radians(ang)
            px = u + (G.KNOB_R + 9.0) * math.sin(a)
            py = G.KNOB_CV - (G.KNOB_R + 9.0) * math.cos(a)
            d.ellipse(P(px - 2.6, py - 2.6, px + 2.6, py + 2.6), fill=INK)

    # --- the jack print on the white body (teal) ----------------------------------------------------------------
    yb, ya = 0.393 * G.FH, 0.437 * G.FH
    for y_, ch in ((yb, "B"), (ya, "A")):
        arrow_left(im, 0.066 * G.FW, y_)
        wt = text(im, (0.150 * G.FW, y_), "OUTPUT", mont(17.0, 700), TEAL, 0.2, "lm")
        boxed(im, 0.150 * G.FW + wt + 15, y_, ch)
        xr = 0.934 * G.FW
        arrow_left(im, xr - 22, y_)
        boxed(im, xr - 36, y_, ch)
        text(im, (xr - 50, y_), "INPUT", mont(17.0, 700), TEAL, 0.2, "rm")
    text(im, (0.150 * G.FW + 2, 0.4635 * G.FH), "(MONO)", mont(11.5, 700), TEAL, 0.3, "lm")
    text(im, (0.934 * G.FW - 50 - 56, 0.4635 * G.FH), "(MONO)", mont(11.5, 700), TEAL, 0.3, "lm")

    # --- the wordmark: our own letters, and the z echoing away --------------------------------------------------
    wm, cap, zbox = wordmark(float(K) * 1.04)
    wx0 = int(round(0.5 * G.FW * K - wm.width / 2 - 7 * K))
    base_y = 0.556 * G.FH
    ytop = int(round(base_y * K - cap))
    z = wm.crop((int(zbox[0]), int(zbox[1]), int(zbox[2]) + 2, int(zbox[3]) + 2))
    for k, alpha in ((3, 46), (2, 90), (1, 150)):              # three echoes, the furthest the faintest
        ghost = Image.new("RGBA", z.size, TEAL + (255,))
        ghost.putalpha(z.point(lambda v, a=alpha: int(v * a / 255)))
        im.alpha_composite(ghost, (wx0 + int(zbox[0]) + int(k * 7.5 * K), ytop + int(zbox[1]) - int(k * 4.0 * K)))
    ink = Image.new("RGBA", wm.size, TEAL + (255,))
    ink.putalpha(wm)
    im.alpha_composite(ink, (wx0, ytop))
    text(im, (0.908 * G.FW, base_y + 25), "EZ-2", mont(20, 800), TEAL, 0.8, "rm", xs=0.95)

    # --- the rubber pad: charcoal, a raised lip, the Greasy.wtf mark moulded in --------------------------------
    px0, py0, px1, py1 = G.PAD
    pm = Image.new("L", im.size, 0)
    ImageDraw.Draw(pm).rounded_rectangle(P(px0, py0, px1, py1), radius=11 * K, fill=255)
    ra = np.zeros((H_, W_, 3), np.float32) + np.array(RUBBER, np.float32)
    ra += noise(W_, H_, 5, 1.1 * K)[:, :, None] * 2.6
    mk = gc_mark.mask(int(0.68 * (px1 - px0) * K))
    lm = Image.new("L", im.size, 0)
    lm.paste(mk, (int((px0 + px1) / 2 * K - mk.width / 2), int((py0 + 0.34 * (py1 - py0)) * K - mk.height / 2)))
    ma = np.asarray(lm, np.float32)[:, :, None] / 255.0
    ra = ra * (1 - ma) + (ra + 24.0) * ma                        # the moulding's top is rubbed a little paler
    halo = np.asarray(ImageChops.offset(lm, K, int(1.6 * K)).filter(ImageFilter.GaussianBlur(1.6 * K)), np.float32)[:, :, None] / 255.0
    ra -= halo * (1 - ma) * 14.0
    im.paste(Image.fromarray(np.clip(ra, 0, 255).astype(np.uint8), "RGB").convert("RGBA"), (0, 0), pm)

    # relief: 128 = flat
    h = Image.new("L", im.size, 128)
    hd = ImageDraw.Draw(h)
    hd.rounded_rectangle(P(px0 + 5, py0 + 5, px1 - 5, py1 - 5), radius=8 * K, outline=176, width=int(2.6 * K))
    h.paste(255, (0, 0), lm)
    h = h.filter(ImageFilter.GaussianBlur(0.8 * K))
    return im.convert("RGB"), metal.filter(ImageFilter.GaussianBlur(0.3 * K)), h


def main():
    os.makedirs(OUT, exist_ok=True)
    face, metal, height = paint()
    face.save(os.path.join(OUT, "face.png"), optimize=True)
    metal.save(os.path.join(OUT, "face_metal.png"), optimize=True)
    height.save(os.path.join(OUT, "face_height.png"), optimize=True)
    print("face.png %dx%d" % face.size)


if __name__ == "__main__":
    main()
