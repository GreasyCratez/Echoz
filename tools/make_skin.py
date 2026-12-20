#!/usr/bin/env python3
"""Echoz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The PEDAL page: a path-traced 3D plate of the pedal (tools/render_pedal.py, face_paint.py, face_geom.py; after the
a reference photo of a compact pedal, never shipped) on the family's butcher-block desk: a gloss white compact enclosure, the brushed
silver plate with four cream knobs, teal jack print, the "Echoz" wordmark and the rubber pad with the Greasy.wtf mark.
The checked-in results are in tools/chassis/, so the build never needs Blender. The pointers on the four knobs turn
(touch or deck), the whole pad is the pedal switch, and the CHECK lamp is red when on and blinks green while held.

On the right, the deck (ours, labelled so), three Q-Link columns:
  A  PEDAL    E.Level, Tone, Feedback, S-Time      (the pedal's own four knobs, in its own order)
  B  FEEL     Voice, Sense, Motion, Width
  C  OUTPUT   Direct, Lo Cut, Level, Hold
and the echo field card (what SPREAD and DECAY do, read from the DSP's own numbers), a press-and-hold key (the pedal
held down) and the ON key.

BENT: the circuit-bent DSP board (tools/bent_board.py, shared by the family; tools/bent_spec.py), two Q-Link columns.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
sys.path.insert(0, HERE)
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import face_geom as G  # noqa: E402
from knob_indent_line import indent_line_strip  # noqa: E402  house asset (handbook shared/)

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")          # OFL
CHASSIS = os.path.join(HERE, "chassis")

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/echoz_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "E.Level", "Tone", "Feedback", "S-Time", "Effect", "Hold", "Voice", "Sense", "Motion", "Width",
          "Direct", "Lo Cut", "Clock", "Skip", "Drip", "Rust", "Feed", "Leak", "Chip", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Voice": ["Pedal", "Lush", "Laser"], "Chip": ["Stock", "Reverse", "Scatter"]}
BOOLS = ["Effect", "Hold", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight=800):
    f = ImageFont.truetype(FONT_MONT, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def rgba(rgb, a=255):
    return tuple(rgb[:3]) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm", stroke=0):
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * max(0, len(text) - 1)
    x, y = xy
    if anchor[0] == "m":
        x -= total / 2
    elif anchor[0] == "r":
        x -= total
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill, anchor="l" + anchor[1], stroke_width=stroke, stroke_fill=fill)
        x += w + track


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / size
    r = np.clip(np.hypot(xx - centre[0], yy - centre[1]) * 2.0, 0, 1) ** power
    a, b = np.array(inner, np.float32), np.array(outer, np.float32)
    rgb = a + (b - a) * r[:, :, None]
    return Image.fromarray(rgb.astype(np.uint8), "RGB").convert("RGBA")


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def noise(w, h, seed, blur=0.0, amp=1.0):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (h, w)).astype(np.float32)
    if blur:
        im = Image.fromarray(np.clip(n * 40 + 128, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(blur))
        n = (np.asarray(im, np.float32) - 128) / 40
        n *= 1.0 / max(1e-6, n.std())
    return n * amp


# ------------------------------------------------------------------------------------------------------------------
# Palette and the plate
# ------------------------------------------------------------------------------------------------------------------
PRINT_W = (228, 232, 232)
DECK = (13, 17, 20)
TEAL = (86, 206, 220)            # the pedal's teal, lifted so it reads on the dark deck
TEAL_DEEP = (0, 138, 158)
VAL_COL = (238, 246, 248)
LED_RED = (255, 30, 46)
LED_GREEN = (50, 235, 110)
LED_UNLIT = (78, 20, 18)
W, HT = 1280, 628
SS = 4

with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)
LED_C = tuple(ANCH["led"])
LED_S = 22
_KX = [ANCH["knobs"][n]["c"][0] for n in G.KNOB_PARAMS]
FACE_S = int(min(b - a for a, b in zip(_KX, _KX[1:]))) - 2          # touch cells may not overlap


def _pedal_right():
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


MARGIN = 26
GAP = 22
DX0, DX1 = _pedal_right() + GAP, W - MARGIN
DY0, DY1 = MARGIN, HT - MARGIN
CARD_X1 = DX1 - 12
CARD_X0 = CARD_X1 - 316
_A0, _A1 = DX0 + 10, CARD_X0 - 14
COL_CX = tuple(int(round(_A0 + (_A1 - _A0) / 3 * (i + 0.5))) for i in range(3))
DKNOB = 72
ROW_CY = tuple(88 + DKNOB // 2 + 125 * r for r in range(4))
NAME_DY = 11
PILL_DY = 22
VAL_H = 28
VAL_W = 124
CELL_W = 136
SPREAD = (CARD_X0 + 6, 66, 304, 164)                  # the spread display (x, y, w, h)
DECAY = (CARD_X0 + 6, 240, 304, 92)                   # the decay display
HOLD_BOX = (CARD_X0 + 10, 346, 296, 92)
STOMP_BOX = (CARD_X0 + 10, 452, 296, 110)
FRAMES_D = 32                                         # display film strips


def plate(name):
    im = Image.open(os.path.join(CHASSIS, name)).convert("RGBA")
    if im.size != (W, HT):
        sys.exit("make_skin: tools/chassis/%s must be %dx%d" % (name, W, HT))
    return im


# ------------------------------------------------------------------------------------------------------------------
# The pedal's live parts
# ------------------------------------------------------------------------------------------------------------------
def face_origin(name):
    c = ANCH["knobs"][name]["c"]
    return int(round(c[0] - FACE_S / 2.0)), int(round(c[1] - FACE_S / 2.0))


def face_pointer_strip(name, frames=127, sweep=300.0):
    """The dark line on a rendered cream knob, turned in the plate's own perspective (three projected points)."""
    a_ = ANCH["knobs"][name]
    c = np.array(a_["c"])
    ex, ey = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c
    ox, oy = face_origin(name)
    strip = Image.new("RGBA", (FACE_S, FACE_S * frames), (0, 0, 0, 0))
    ink = (26, 20, 16, 255)

    def px(rho, ang):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang))
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    wd = 4.0 * SS
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (FACE_S * SS, FACE_S * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        line = [px(0.16, ang), px(0.86, ang)]
        hi = [(x + 0.9 * SS, y + 0.9 * SS) for x, y in line]                      # a lit lip makes it read engraved
        d.line(hi, fill=(255, 252, 240, 150), width=int(wd))
        d.line(line, fill=ink, width=int(wd))
        for q in line:
            d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=ink)
        strip.paste(downsample(im, FACE_S, FACE_S), (0, fi * FACE_S))
    return strip


def lens_frame(size, col, lit, glow_a=120):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if lit:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([c - big * 0.46, c - big * 0.46, c + big * 0.46, c + big * 0.46], fill=rgba(col, glow_a))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.09)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.24, c - big * 0.24, c + big * 0.24, c + big * 0.24], fill=(10, 10, 10, 255))
    lens = radial(big, mix(col, (255, 255, 255), 0.55 if lit else 0.15), mix(col, (0, 0, 0), 0.20 if lit else 0.45),
                  centre=(0.44, 0.40), power=0.9)
    im.paste(lens, (0, 0), circle_mask(big, big * 0.20, c, c))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.10, c - big * 0.13, c - big * 0.01, c - big * 0.05], fill=(255, 255, 255, 200 if lit else 100))
    return downsample(im, size, size)


def led_strip(size):
    """Frame 0 = dark (bypassed), 1 = red (on)."""
    strip = Image.new("RGBA", (size, size * 2), (0, 0, 0, 0))
    strip.paste(lens_frame(size, LED_UNLIT, False), (0, 0))
    strip.paste(lens_frame(size, LED_RED, True), (0, size))
    return strip


def blink_strip(size, frames=24):
    """The held pedal: the CHECK lamp blinks green (an animated film strip)."""
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    on, off = lens_frame(size, LED_GREEN, True, 150), lens_frame(size, (20, 90, 46), False)
    for i in range(frames):
        strip.paste(on if i < frames // 2 else off, (0, i * size))
    return strip


def blank(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def rubber_pad(w, h, seed, radius=16):
    k = 2
    bw, bh = w * k, h * k
    base = np.zeros((bh, bw, 3), np.float32) + np.array((40, 42, 45), np.float32)
    yy = np.linspace(0, 1, bh, dtype=np.float32)[:, None]
    base += (8 - 14 * yy)[:, :, None]
    base += noise(bw, bh, seed, blur=0.7, amp=3.0)[:, :, None]
    m = Image.new("L", (bw * 2, bh * 2), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, bw * 2 - 1, bh * 2 - 1], radius=radius * k * 2, fill=255)
    m = m.resize((bw, bh), Image.LANCZOS)
    hmap = np.asarray(m.filter(ImageFilter.GaussianBlur(2.6 * k)), np.float32) / 255.0
    gy, gx = np.gradient(hmap)
    s = np.clip((gx + gy) * 2.6 * k * 1.9, -1, 1)
    base += (np.clip(s, 0, 1) * 46.0)[:, :, None]
    base -= (np.clip(-s, 0, 1) * 20.0)[:, :, None]
    out = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    out.putalpha(m)
    d = ImageDraw.Draw(out, "RGBA")
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=radius * k, outline=(6, 6, 8, 230), width=2)
    d.rounded_rectangle([5 * k, 5 * k, bw - 1 - 5 * k, bh - 1 - 5 * k], radius=(radius - 4) * k, outline=(14, 14, 16, 190), width=k)
    return downsample(out, w, h)


def deck_knob_strip(size, frames, sweep):
    """The deck knob: the family's rated Blender part (deck_knob.png) with an engraved white line turned on it."""
    base = Image.open(os.path.join(CHASSIS, "deck_knob.png")).convert("RGBA")
    a = np.asarray(base, np.float32).copy()
    n = base.width
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    r = np.hypot(xx - n / 2, yy - n / 2) / (n / 2)
    solid = np.clip((a[:, :, 3] - 150.0) / 80.0, 0.0, 1.0)
    fade = np.clip((1.0 - r) / 0.16, 0.0, 1.0)
    a[:, :, 3] *= fade + (1 - fade) * solid
    base = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA").resize((size, size), Image.LANCZOS)
    ppi = size / 2.48
    tilt = math.radians(14)
    centre = (size / 2, size / 2 - 0.586 * math.sin(tilt) * ppi)
    lines = indent_line_strip(size, frames, centre, (0.755 * ppi, 0), (0, -0.755 * ppi * math.cos(tilt)),
                              sweep=sweep, rho=(0.34, 0.92), width=0.15, depth=1.0)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        im = base.copy()
        im.alpha_composite(lines.crop((0, fi * size, size, (fi + 1) * size)))
        strip.paste(im, (0, fi * size))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# The deck
# ------------------------------------------------------------------------------------------------------------------
DECK_COLS = (("PEDAL", ("E.Level", "Tone", "Feedback", "S-Time")),
             ("FEEL", ("Voice", "Sense", "Motion", "Width")),
             ("OUTPUT", ("Direct", "Lo Cut", "Level", "Hold")))
DECK_NAMES = {"E.Level": "E.LEVEL", "Tone": "TONE", "Feedback": "FEEDBACK", "S-Time": "S-TIME", "Voice": "VOICE",
              "Sense": "SENSE", "Motion": "MOTION", "Width": "WIDTH", "Direct": "DIRECT", "Lo Cut": "LO CUT",
              "Level": "LEVEL"}


def aa_mask(w, h, shapes, s=4):
    m = Image.new("L", (w * s, h * s), 0)
    d = ImageDraw.Draw(m)
    for (x0, y0, x1, y1, r) in shapes:
        d.rounded_rectangle([x0 * s, y0 * s, x1 * s - 1, y1 * s - 1], radius=r * s, fill=255)
    return m.resize((w, h), Image.LANCZOS)


def satin_white(w, h, seed):
    """The pedal's own gloss white, as the deck's frame: a soft sheen from the left and a fine tooth."""
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    base = np.zeros((h, w, 3), np.float32) + np.array((206, 208, 205), np.float32)
    base += (14 * np.cos((xx - 0.25) * 2.4) - 26 * yy)[:, :, None]
    base += noise(w, h, seed, blur=0.6, amp=1.8)[:, :, None]
    base += (np.exp(-(((xx * 0.85 + yy * 0.15) - 0.24) / 0.13) ** 2) * 16.0)[:, :, None]
    return base


def lay_panel(im, pan, x, y):
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def draw_deck(im):
    frame = Image.fromarray(np.clip(satin_white(DX1 - DX0, DY1 - DY0, 71), 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    frame.putalpha(aa_mask(frame.width, frame.height, [(0, 0, frame.width, frame.height, 18)]))
    lay_panel(im, frame, DX0, DY0)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([DX0, DY0, DX1 - 1, DY1 - 1], radius=18, outline=(255, 255, 255, 150), width=1)
    d.line([(DX0 + 16, DY1 - 1), (DX1 - 16, DY1 - 1)], fill=(120, 122, 118, 255), width=2)
    inner = Image.new("RGBA", (DX1 - DX0 - 14, DY1 - DY0 - 14), rgba(DECK))
    arr = np.asarray(inner, np.float32)
    arr[:, :, :3] += noise(inner.width, inner.height, 11, blur=0.8, amp=1.5)[:, :, None]
    inner = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    m = Image.new("L", inner.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, inner.width - 1, inner.height - 1], radius=12, fill=255)
    im.paste(inner, (DX0 + 7, DY0 + 7), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([DX0 + 7, DY0 + 7, DX1 - 8, DY1 - 8], radius=12, outline=(0, 0, 0, 255), width=1)
    tracked(d, (DX0 + 22, 44), "ECHO DECK", font(FONT_SEMI, 17), rgba(PRINT_W), track=3.0, anchor="lm")
    tracked(d, (CARD_X0 - 16, 44), "OURS: NOT ON THE PEDAL", font(FONT_MED, 14), rgba(TEAL), track=2.0, anchor="rm")
    d.line([(DX0 + 22, 56), (CARD_X0 - 16, 56)], fill=rgba(PRINT_W, 90), width=1)
    for (title, params), cx in zip(DECK_COLS, COL_CX):
        tracked(d, (cx, 70), title, font(FONT_SEMI, 15), rgba(TEAL), track=2.4)
        for r, p in enumerate(params):
            if p in DECK_NAMES:
                tracked(d, (cx, ROW_CY[r] + DKNOB // 2 + NAME_DY), DECK_NAMES[p], font(FONT_SEMI, 17), rgba(PRINT_W), track=1.2)
    d.line([(CARD_X0 - 6, DY0 + 14), (CARD_X0 - 6, DY1 - 14)], fill=rgba(PRINT_W, 50), width=1)
    tracked(d, ((CARD_X0 + CARD_X1) / 2, 46), "THE ECHO FIELD", font(FONT_SEMI, 17), rgba(PRINT_W), track=3.0)
    for x, y, w, h in (SPREAD, DECAY):
        d.rounded_rectangle([x - 4, y - 4, x + w + 4, y + h + 4], radius=8, fill=(4, 8, 10, 255), outline=(52, 66, 72, 255), width=1)
    tracked(d, ((CARD_X0 + CARD_X1) / 2, 581), "HOLD THE PEDAL: THE ECHO STAYS", font(FONT_MED, 15), rgba(TEAL, 225), track=0.8)


# ---- the echo field, from the DSP's own numbers (keep in step with src/echoz_engine.h) ---------------------------
BASE_MS = (86.0, 73.0, 61.0, 52.0, 43.0, 37.0)
SPAN_MS = (830.0, 590.0, 450.0, 330.0, 235.0, 170.0)
RATIO = (0.41, 0.64, 0.47, 0.72, 0.55, 0.66)
BAND_NAMES = ("LOW", "", "", "", "", "HIGH")


def spread01(v):
    x = v / 127.0
    return 0.35 * x + 0.65 * x * x


def band_colour(b):
    return mix((24, 132, 150), (170, 240, 230), b / 5.0)


def spread_frame(k):
    x0, y0, w, h = SPREAD
    s = spread01(k * 127.0 / (FRAMES_D - 1))
    S = 2
    im = Image.new("RGBA", (w * S, h * S), (4, 8, 10, 255))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (12 * S, 14 * S), "SPREAD", font(FONT_SEMI, 16 * S), rgba(PRINT_W), track=2.0 * S, anchor="lm")
    tracked(d, (w * S - 12 * S, 14 * S), "%d ms" % round(BASE_MS[0] + s * SPAN_MS[0]), font(FONT_SEMI, 17 * S), rgba(TEAL), track=1.0 * S, anchor="rm")
    left, right, top, bot = 34 * S, (w - 12) * S, 30 * S, (h - 22) * S
    for ms in (0, 250, 500, 750, 1000):
        x = left + (right - left) * ms / 1000.0
        d.line([(x, top), (x, bot)], fill=(30, 44, 50, 255), width=S)
        tracked(d, (x, bot + 9 * S), "%d" % ms if ms < 1000 else "1 s", font(FONT_MED, 13 * S), rgba(PRINT_W, 130), track=0)
    for b in range(6):
        y = bot - (b + 0.5) * (bot - top) / 6.0
        d.line([(left, y), (right, y)], fill=(18, 30, 34, 255), width=S)
        t = BASE_MS[b] + s * SPAN_MS[b]
        col = band_colour(b)
        for ms, r, a in ((t * RATIO[b], 3.2, 170), (t, 5.0, 255), (2 * t, 3.6, 110), (2 * t * RATIO[b] + t * (1 - RATIO[b]), 2.6, 80)):
            if ms > 1000.0:
                continue
            x = left + (right - left) * ms / 1000.0
            d.ellipse([x - r * S, y - r * S, x + r * S, y + r * S], fill=rgba(col, a))
    tracked(d, (6 * S, top + 8 * S), "HI", font(FONT_MED, 12 * S), rgba(PRINT_W, 150), track=0, anchor="lm")
    tracked(d, (6 * S, bot - 8 * S), "LO", font(FONT_MED, 12 * S), rgba(PRINT_W, 150), track=0, anchor="lm")
    return downsample(im, w, h)


def decay_frame(k):
    x0, y0, w, h = DECAY
    fb = k / (FRAMES_D - 1)
    per = 0.10 + 0.80 * fb + (max(0.0, fb - 0.82) / 0.18 * 0.115)
    S = 2
    im = Image.new("RGBA", (w * S, h * S), (4, 8, 10, 255))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (12 * S, 14 * S), "DECAY", font(FONT_SEMI, 16 * S), rgba(PRINT_W), track=2.0 * S, anchor="lm")
    note = "SHORT" if fb < 0.3 else ("MEDIUM" if fb < 0.6 else ("LONG" if fb < 0.82 else "HANGS"))
    tracked(d, (w * S - 12 * S, 14 * S), note, font(FONT_SEMI, 16 * S), rgba(TEAL), track=1.5 * S, anchor="rm")
    left, right, bot = 12 * S, (w - 12) * S, (h - 8) * S
    n = 30
    for i in range(n):
        t = i * 4000.0 / n                                  # milliseconds across 4 s
        amp = min(1.0, per ** (t / 300.0))
        x = left + (right - left) * i / n
        hh = amp * (h - 36) * S
        d.rounded_rectangle([x, bot - max(S * 2, hh), x + (right - left) / n - 3 * S, bot], radius=2 * S,
                            fill=rgba(mix((12, 70, 84), (130, 232, 236), amp), 235))
    return downsample(im, w, h)


def display_strip(fn, w, h):
    strip = Image.new("RGBA", (w, h * FRAMES_D), (0, 0, 0, 0))
    for k in range(FRAMES_D):
        strip.paste(fn(k), (0, k * h))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Keys on the deck
# ------------------------------------------------------------------------------------------------------------------
PILL_H = 52


def deck_pill(text, on, w, h, caption):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    y0, y1 = (DKNOB - PILL_H) / 2 * SS, (DKNOB + PILL_H) / 2 * SS
    r = PILL_H * SS / 2 - SS
    if on:
        glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle([SS * 2, y0, w * SS - SS * 2, y1], radius=r, fill=rgba(TEAL, 140))
        big = Image.alpha_composite(big, glow.filter(ImageFilter.GaussianBlur(SS * 3)))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS * 2, y0, w * SS - SS * 2, y1], radius=r,
                        fill=rgba(TEAL) if on else (24, 30, 36, 255), outline=rgba(TEAL) if on else (86, 100, 108, 255),
                        width=int(SS * 1.6))
    tracked(d, (w * SS / 2, (y0 + y1) / 2), text, font(FONT_SEMI, int(PILL_H * SS * 0.40)), (4, 24, 30, 255) if on else rgba(PRINT_W),
            track=SS * 1.2)
    cf = font(FONT_MED, 15 * SS)
    ctrack = 1.0
    while d.textlength(caption, font=cf) / SS + ctrack * (len(caption) - 1) > w - 6 and ctrack > 0:
        ctrack -= 0.1
    tracked(d, (w * SS / 2, (DKNOB + NAME_DY + 4) * SS), caption, cf, rgba(TEAL if on else PRINT_W, 230), track=SS * max(0, ctrack))
    if d.textlength(caption, font=cf) / SS > w - 4:
        sys.exit("make_skin: pill caption too wide for its cell: " + caption)
    return downsample(big, w, h)


def hold_key(on):
    """The press-and-hold key: the pedal held down. Lit while your finger is on it."""
    tw, th = HOLD_BOX[2], HOLD_BOX[3]
    base = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    base.alpha_composite(rubber_pad(tw, th, seed=19, radius=12))
    d = ImageDraw.Draw(base, "RGBA")
    if on:
        d.rounded_rectangle([0, 0, tw - 1, th - 1], radius=12, fill=rgba(LED_GREEN, 46), outline=rgba(LED_GREEN), width=3)
    tracked(d, (tw / 2, th / 2 - 12), "HOLDING" if on else "HOLD", mont(36, 900), rgba(LED_GREEN) if on else (196, 204, 210, 255), track=5.0)
    tracked(d, (tw / 2, th - 20), "PRESS AND KEEP YOUR FINGER ON IT", font(FONT_MED, 15), (150, 162, 170, 255), track=0.8)
    return base


def stomp_image(on):
    tw, th = STOMP_BOX[2], STOMP_BOX[3]
    base = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    base.alpha_composite(rubber_pad(tw, th, seed=9, radius=12))
    d = ImageDraw.Draw(base, "RGBA")
    if on:
        d.rounded_rectangle([0, 0, tw - 1, th - 1], radius=12, outline=rgba(TEAL), width=3)
    tracked(d, (tw / 2, th / 2 - 10), "ON" if on else "OFF", mont(40, 900), rgba(TEAL, 240) if on else (110, 120, 128, 220), track=5.0)
    tracked(d, (tw / 2, th - 20), "STOMP: TOUCH TO SWITCH THE EFFECT", font(FONT_MED, 15), (150, 162, 170, 255), track=1.0)
    return base


# ------------------------------------------------------------------------------------------------------------------
# TUI helpers
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay):
    return [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", overlay),
            action("Enter Pressed", "Show Overlay", "Data", overlay)]


def knob_cell_def(strip, size, frames):
    w, h = CELL_W, size + PILL_DY + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, frames), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(VAL_COL), 22.0), "%d %d %d %d" % ((w - VAL_W) // 2, size + PILL_DY, VAL_W, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def face_knob_def(strip, size, frames):
    children = [focus_child(size, size),
                entry("knob", "Knob", knob_filmstrip_data(strip, frames), "0 0 %d %d" % (size, size), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def frames_of(p):
    return len(CHOICES[p]) if p in CHOICES else 127


def led_box():
    return int(round(LED_C[0] - LED_S / 2)), int(round(LED_C[1] - LED_S / 2))


def face_widgets():
    wg = []
    for name, param in zip(G.KNOB_PARAMS, G.KNOB_PARAMS):
        x, y = face_origin(name)
        wg.append(dict(kind="face", param=param, x=x, y=y, size=FACE_S, frames=127, strip="face_%s.png" % slug(name)))
    px0, py0, px1, py1 = ANCH["pad"]
    wg.append(dict(kind="button", param="Effect", x=int(px0), y=int(py0), w=int(px1 - px0), h=int(py1 - py0),
                   on="pad_on.png", off="pad_off.png"))
    lx, ly = led_box()
    wg.append(dict(kind="led", param="Effect", x=lx, y=ly, size=LED_S, strip="led_check.png", frames=2, when_hold=0))
    wg.append(dict(kind="blink", param="Hold", x=lx, y=ly, size=LED_S, strip="led_blink.png", frames=24, when_hold=1))
    return wg


def slug(name):
    return name.lower().replace(".", "").replace("-", "").replace(" ", "")


def deck_widgets():
    wg = []
    for c, ((_title, params), cx) in enumerate(zip(DECK_COLS, COL_CX)):
        for r, p in enumerate(params):
            cy = ROW_CY[r]
            if p == "Hold":
                pw, ph = CELL_W, DKNOB + PILL_DY + VAL_H
                wg.append(dict(kind="pill", param=p, x=cx - pw // 2, y=cy - DKNOB // 2, w=pw, h=ph, img="pill_hold",
                               text="LATCH", caption=("HOLD: KEEPS IT ON", "HOLDING"), col=c))
            else:
                wg.append(dict(kind="knob", param=p, cx=cx, cy=cy, size=DKNOB, frames=frames_of(p),
                               strip="deck_knob_%d.png" % frames_of(p), col=c))
    hx, hy, hw, hh = HOLD_BOX
    wg.append(dict(kind="momentary", param="Hold", x=hx, y=hy, w=hw, h=hh, on="hold_on.png", off="hold_off.png"))
    tx, ty, tw, th = STOMP_BOX
    wg.append(dict(kind="button", param="Effect", x=tx, y=ty, w=tw, h=th, on="stomp_on.png", off="stomp_off.png"))
    for nm, p, box in (("spread", "S-Time", SPREAD), ("decay", "Feedback", DECAY)):
        wg.append(dict(kind="display", param=p, x=box[0], y=box[1], w=box[2], h=box[3], strip="disp_%s.png" % nm))
    return wg


def pedal_widgets():
    return face_widgets() + deck_widgets()


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        return wd["cx"] - CELL_W // 2, wd["cy"] - wd["size"] // 2, CELL_W, wd["size"] + PILL_DY + VAL_H
    if k in ("face", "led", "blink"):
        return wd["x"], wd["y"], wd["size"], wd["size"]
    return wd["x"], wd["y"], wd["w"], wd["h"]


def column_qrect(col, gap=6):
    boxes = [widget_box(wd) for wd in deck_widgets() if wd.get("col") == col]
    every = [widget_box(wd) for wd in deck_widgets() if wd.get("col") is not None]
    left = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in every) - gap
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in every) + gap
    return "%d %d %d %d" % (left, t, r - left, btm - t)


def pedal_qrects():
    return [column_qrect(c) for c in range(3)]


def build_tui(widgets, defs_extra):
    defs = list(defs_extra.items())
    bgc = "ff101214"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        x, y, w, h = widget_box(wd)
        bounds = "%d %d %d %d" % (x, y, w, h)
        if k == "knob":
            name = "deck_knob_%d" % wd["frames"]
            ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide", "Always", remap=remap))
        elif k == "face":
            ch.append(entry("face " + p, "face_" + slug(p), obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide",
                            "Always", remap=remap))
        elif k == "pill":
            ch.append(entry(p, "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", 1, 1), bounds, "No", "Hide",
                            "Always", remap=remap))
        elif k == "button":
            ch.append(entry(p + " button " + wd["on"].split("_")[0], "Button", button_data(wd["on"], wd["off"], 1, 1),
                            bounds, "No", "Hide", "Always", remap=remap))
        elif k == "momentary":
            # lifts with the finger: the parameter goes back to Off (ResetOnGestureEnd)
            ch.append(entry("hold key", "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always",
                            remap=[("Data", "ResetOnGestureEnd/" + H(p))]))
        elif k in ("led", "blink"):
            pairs = [("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                     ("numFrames", wd["frames"]), ("handleName", "Data")]
            if k == "blink":
                pairs.append(("animated", True))
            ch.append(entry(k + " lamp", "Image", obj(*pairs), bounds, "No", "Hide", "Always", remap=remap,
                            invalidating=["IndexedEnabling/%d/2/%s" % (wd["when_hold"], H("Hold"))]))
        elif k == "display":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", FRAMES_D), ("handleName", "Data"))
            ch.append(entry("display " + p, "Image", strip, bounds, "No", "Hide", "Always", remap=remap))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff101214", bg_image="bg_pedal.png")),
                ("qlinkBoundsData", pedal_qrects())),
            obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], bchildren, "ff101214", bg_image="bg_bent.png")),
                ("qlinkBoundsData", brects))]
    replacements = []
    for n, c in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(c))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                if p:
                    m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    face = [list(DECK_COLS[0][1]), list(DECK_COLS[1][1]), list(DECK_COLS[2][1]), [None] * 4]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(face))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", qmap(face)))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 64, "E.Level": 64, "Tone": 64, "Feedback": 56, "S-Time": 64, "Effect": 1, "Hold": 0, "Voice": 0,
        "Sense": 64, "Motion": 64, "Width": 64, "Direct": 127, "Lo Cut": 0}
DEMO_TEXT = {"Level": "+0.0 dB", "E.Level": "50 %", "Tone": "Flat", "Feedback": "44 %", "S-Time": "369 ms",
             "Voice": "Pedal", "Sense": "100 %", "Motion": "100 %", "Width": "100 %", "Direct": "100 %", "Lo Cut": "Off"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    return v / 127.0


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 21)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * (wd["frames"] - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], wd["cy"] - s // 2 + s + PILL_DY + VAL_H / 2), DEMO_TEXT.get(p, ""), vf, rgba(VAL_COL), track=0.5)
        elif k == "face":
            fi = int(round(norm_of(p) * (wd["frames"] - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, wd["frames"]), (wd["x"], wd["y"]))
        elif k == "pill":
            im.alpha_composite(assets[wd["img"] + ("_on.png" if norm_of(p) >= 0.5 else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("button", "momentary"):
            im.alpha_composite(assets[wd["on"] if norm_of(p) >= 0.5 else wd["off"]], (wd["x"], wd["y"]))
        elif k == "led":
            if not DEMO["Hold"]:
                im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["x"], wd["y"]))
        elif k == "blink":
            if DEMO["Hold"]:
                im.alpha_composite(frame(assets[wd["strip"]], 0, wd["frames"]), (wd["x"], wd["y"]))
        elif k == "display":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (FRAMES_D - 1))), FRAMES_D), (wd["x"], wd["y"]))
    for q in (qrects or []):
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def draw_pedal_tab():
    """Desk, the deck's shadows and the deck, then the pedal plate on top (so its shadow falls across the deck)."""
    im = plate("desk.png")
    draw_deck(im)
    im.alpha_composite(plate("pedal.png"))
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("led_check.png", led_strip(LED_S))
    save("led_blink.png", blink_strip(LED_S))
    for name in G.KNOB_PARAMS:
        save("face_%s.png" % slug(name), face_pointer_strip(name))
    px0, py0, px1, py1 = ANCH["pad"]
    pad_w, pad_h = int(px1 - px0), int(py1 - py0)
    save("pad_on.png", blank(pad_w, pad_h))
    save("pad_off.png", blank(pad_w, pad_h))
    for fr in sorted({wd["frames"] for wd in deck_widgets() if wd["kind"] == "knob"}):
        sweep = 300 if fr > 3 else 120
        save("deck_knob_%d.png" % fr, deck_knob_strip(DKNOB, fr, sweep))
    for wd in deck_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", deck_pill(wd["text"], True, wd["w"], wd["h"], wd["caption"][1]))
            save(wd["img"] + "_off.png", deck_pill(wd["text"], False, wd["w"], wd["h"], wd["caption"][0]))
    save("hold_on.png", hold_key(True))
    save("hold_off.png", hold_key(False))
    save("stomp_on.png", stomp_image(True))
    save("stomp_off.png", stomp_image(False))
    save("disp_spread.png", display_strip(spread_frame, SPREAD[2], SPREAD[3]))
    save("disp_decay.png", display_strip(decay_frame, DECAY[2], DECAY[3]))

    bg_pedal = draw_pedal_tab()
    dd = ImageDraw.Draw(bg_pedal, "RGBA")
    for wd in deck_widgets():
        if wd["kind"] == "knob":
            x0 = wd["cx"] - VAL_W // 2
            y0 = wd["cy"] - wd["size"] // 2 + wd["size"] + PILL_DY
            dd.rounded_rectangle([x0, y0, x0 + VAL_W - 1, y0 + VAL_H - 1], radius=6, fill=(2, 6, 8, 255), outline=(52, 66, 72, 255))
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    defs = {}
    for fr in sorted({wd["frames"] for wd in deck_widgets() if wd["kind"] == "knob"}):
        defs["deck_knob_%d" % fr] = knob_cell_def("deck_knob_%d.png" % fr, DKNOB, fr)
    for name in G.KNOB_PARAMS:
        defs["face_" + slug(name)] = face_knob_def("face_%s.png" % slug(name), FACE_S, 127)
    tui = build_tui(pedal_widgets(), defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, pedal_widgets(), assets, pedal_qrects()).convert("RGB").save(os.path.join(a.preview, "Echoz - PEDAL.png"))
        render_preview(bg_pedal, pedal_widgets(), assets, None).convert("RGB").save(os.path.join(a.preview, "Echoz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Echoz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
