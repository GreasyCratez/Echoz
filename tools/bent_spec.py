"""bent_spec.py - Echoz's BENT page: the spread-echo pedal's board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Echoz's board).

The board: a crystal (Y1) clocks the DSP (U1), which keeps the echoes in two memory chips (U2 DELAY RAM, U3 SPREAD RAM),
a codec (U4) takes the guitar in, a filter block (U5) shapes each repeat and the mix amp (U6) sends them out. The bends:
  CLOCK   a pot spliced into the crystal's timing     -> the sample clock runs slow: longer echoes, held samples
  SKIP    a wire across two address lines              -> the read address jumps about
  DRIP    a fat cap across the filter's Q              -> the resonance climbs until it squeals
  RUST    kapton over the memory's data pins           -> fewer bits: gritty repeats
  FEED    a resistor from the spread RAM back round    -> the bands leak into each other: the echo climbs
  LEAK    a bodge wire from the clock into the output  -> whine and hiss
  CHIP    three jumpers on the address counter         -> Stock / Reverse / Scatter
  BEND    the toggle that switches all of it in (down = the stock pedal)
Abyss mask (deep sea blue-green), a humpback whale singing into the copper, REV GC-97.

Q-Links in COLUMNS (the house direction): left column (bank 1) Clock, Skip, Drip, Rust; right column (bank 2) Feed,
Leak, Chip, BEND.
"""

import math

import bent_board as bb

# ---- Echoz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("abyss", dict(sub=(6, 34, 46), pour=(14, 74, 92), hi=(22, 96, 116), hi2=(48, 132, 150),
                                  hatch=(36, 116, 134), panel=(3, 18, 26), line=(228, 250, 250),
                                  dim=(166, 216, 220), edge=(4, 24, 34), bevel=(30, 112, 132)))

_mascot_mask = bb.mascot_mask


def _whale_mask(kind, x, y, s=1.0):
    """A humpback from the side, singing: the long body and arched back, the knobbly long flipper, the fluke up at the
    tail and three rings of song spreading from its mouth (the echo). Swims to the left."""
    if kind != "whale":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def ell(cx, cy, rx, ry, fill=255):
        a, b = T(cx - rx, cy - ry), T(cx + rx, cy + ry)
        d.ellipse([bb.P(a[0]), bb.P(a[1]), bb.P(b[0]), bb.P(b[1])], fill=fill)

    # the body: a great rounded head tapering back to the tail stock
    poly([(20, 92), (34, 66), (78, 46), (140, 42), (200, 52), (256, 74), (306, 92), (332, 80), (340, 96), (306, 108),
          (250, 126), (170, 150), (96, 152), (46, 134)])
    ell(62, 100, 46, 34)
    # the dorsal hump
    poly([(214, 56), (232, 40), (244, 64)])
    # the fluke, raised
    poly([(322, 90), (330, 52), (356, 24), (404, 16), (380, 40), (360, 58), (346, 92)])
    poly([(328, 94), (368, 112), (412, 112), (388, 98), (364, 90), (342, 84)])
    # the long flipper with its knobbly edge
    poly([(110, 128), (138, 162), (172, 192), (214, 206), (196, 186), (182, 168), (164, 142)])
    for gx, gy in ((150, 180), (170, 194), (192, 206)):
        ell(gx, gy, 6, 6)
    # the eye and the mouth line, cut out
    ell(66, 90, 5.5, 5.5, 0)
    extras.append((bb.bezier(T(20, 102), T(60, 122), T(110, 112), T(132, 96), 30), 2.2))
    # throat grooves
    for k in range(5):
        extras.append((bb.bezier(T(30 + k * 6, 120 + k * 6), T(70, 140 + k * 4), T(120, 142 + k * 2), T(160, 138 + k), 24), 1.4))
    # the song: three arcs spreading left of the mouth
    for k, r in enumerate((24, 42, 62)):
        cx, cy = 14, 104
        pts = [T(cx - r * math.cos(a), cy + r * math.sin(a)) for a in [(-0.8 + 1.6 * i / 16) for i in range(17)]]
        extras.append((pts, 3.0 - k * 0.6))
    return m, extras, dots


bb.mascot_mask = _whale_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)

# ---- the parts -------------------------------------------------------------------------------------------------
U1 = (470, 108)          # the DSP
RV1 = (410, 188)         # CLOCK pot on the crystal
U2 = (700, 122)          # delay RAM
U3 = (700, 318)          # spread RAM
U4 = (470, 300)          # codec
U5 = (880, 238)          # filter block
C9 = (860, 336)          # DRIP cap
U6 = (880, 430)          # mix amp
R12 = (600, 820, 206)    # FEED resistor (x0, x1, y)
JMP = (478, 388)         # CHIP jumpers


def parts(d, lyr):
    _ = lyr
    bb.crystal(d, 420, 60, "24.57")
    bb.silk_text(d, (398, 36), "Y1", 13)
    bb.dip(d, U1[0], U1[1], 8, 120, 44, ["DSP", "SPREAD V2"], print_size=13)
    bb.silk_text(d, (U1[0] - 90, U1[1] + 30), "U1", 14)
    bb.trimpot(d, RV1[0], RV1[1], 28, 60)
    bb.silk_text(d, (RV1[0] - 14, RV1[1] + 24), "RV1", 13)
    bb.dip(d, U2[0], U2[1], 16, 190, 58, ["DELAY RAM", "64K x 8"], print_size=14)
    bb.silk_text(d, (U2[0] - 138, U2[1] + 36), "U2", 14)
    bb.dip(d, U3[0], U3[1], 16, 190, 58, ["SPREAD RAM", "64K x 8"], print_size=14)
    bb.silk_text(d, (U3[0] - 138, U3[1] + 36), "U3", 14)
    bb.dip(d, U4[0], U4[1], 8, 120, 42, ["CODEC", "24-BIT"], print_size=13)
    bb.silk_text(d, (U4[0] - 86, U4[1] - 34), "U4", 14)
    bb.dip(d, U5[0], U5[1], 8, 100, 40, ["FILTER", "6-BAND"], print_size=13)
    bb.silk_text(d, (U5[0] + 66, U5[1] - 30), "U5", 14)
    bb.electrolytic(d, C9[0], C9[1], 22, "470u")
    bb.silk_text(d, (C9[0] + 28, C9[1] + 24), "C9", 12)
    bb.dip(d, U6[0], U6[1], 8, 96, 40, ["MIX AMP", "A + B"], print_size=13)
    bb.silk_text(d, (U6[0] + 66, U6[1] + 6), "U6", 14)
    bb.resistor(d, R12[0], R12[1], R12[2])
    bb.silk_text(d, (R12[0] + 40, R12[2] - 30), "R12", 13)
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 34 + k * 34 - 12, JMP[1] - 10, JMP[0] - 34 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 58, JMP[1] + 16), "JP1  STOCK REV SCAT", 12)
    bb.ceramic(d, 590, 238, 9, "10n")
    bb.led(d, 1160, 380, 9, (222, 30, 38))
    bb.silk_text(d, (1140, 398), "CHECK", 12)


SPEC = dict(
    mask="abyss",
    title="ECHOZ",
    rev="REV GC-97",
    mascot=("whale", 420, 396, 0.62),
    seed=97,
    top=[
        dict(kind="knob", param="Clock", name="Clock", pad_dx=LPAD, to=(RV1[0] - 14, RV1[1] + 8),
             path=bb.route_hv(lpad(0), (RV1[0] - 14, RV1[1] + 8))),
        dict(kind="knob", param="Skip", name="Skip", pad_dx=LPAD, to=(U2[0] - 100, U2[1] + 18),
             path=bb.route_hv(lpad(1), (U2[0] - 100, U2[1] + 18))),
        dict(kind="knob", param="Drip", name="Drip", pad_dx=LPAD, to=(C9[0] - 20, C9[1] + 14),
             path=bb.route_hv(lpad(2), (C9[0] - 20, C9[1] + 14))),
        dict(kind="knob", param="Rust", name="Rust", pad_dx=LPAD, to=(U3[0] - 100, U3[1] + 20),
             path=bb.route_hv(lpad(3), (U3[0] - 100, U3[1] + 20))),
    ],
    bottom=[
        dict(kind="knob", param="Feed", name="Feed", pad_dx=RPAD, to=(R12[1] - 6, R12[2]),
             path=bb.route_hv(rpad(0), (R12[1] - 6, R12[2]))),
        dict(kind="knob", param="Leak", name="Leak", pad_dx=RPAD, to=(U6[0] + 60, U6[1] - 20),
             path=bb.route_hv(rpad(1), (U6[0] + 60, U6[1] - 20))),
        dict(kind="seg", param="Chip", name="Chip", options=["Stock", "Reverse", "Scatter"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U1[0] + 62, U1[1]), (U2[0] - 96, U2[1] - 14)],
        [(U1[0] + 40, U1[1] + 26), (U1[0] + 40, 244), (U3[0] - 96, U3[1] - 14)],
        [(U4[0] + 40, U4[1] - 26), (U4[0] + 40, 250), (580, 250), (580, U2[1] + 20)],
        [(U2[0] + 96, U2[1]), (U5[0] - 52, U5[1] - 12)],
        [(U3[0] + 96, U3[1]), (U5[0] - 52, U5[1] + 12)],
        [(U5[0], U5[1] + 22), (U6[0], U6[1] - 22)],
        [(C9[0], C9[1] - 22), (U5[0] + 20, U5[1] + 22)],
    ],
    parts=parts,
    tape=[(620, 400, 70, 20, -8, 97)],
    wires=[
        ((U1[0] + 50, U1[1] - 22), (560, 70), (780, 60), (U2[0] + 80, U2[1] - 28), (226, 60, 60)),
        ((U6[0] - 40, U6[1] - 22), (800, 380), (760, 400), (U6[0] - 60, U6[1] + 22), (60, 160, 236)),
        ((RV1[0] + 12, RV1[1] - 10), (420, 150), (430, 132), (U1[0] - 50, U1[1] + 20), (240, 200, 40)),
    ],
    leads=[((R12[0] - 6, R12[2]), (U2[0] - 60, U2[1] + 30), 20, 160, (220, 40, 40), 50)],
    glue=[(C9[0], C9[1], 36, 28)],
    kapton=[(U3[0] - 20, U3[1] + 34, 80, 14, 6, 97)],
    sticker=(742, 446),
    notes=[
        (360, 232, "slow the clock", 19, -3),
        (560, 40, "cross the lines", 19, 3),
        (790, 372, "fat cap", 19, 3),
        (738, 508, "leak it out", 19, -3),
        (322, 376, "pick a chip", 19, 4),
        (690, 226, "feed the whale", 19, -4),
        (580, 380, "rust the pins", 19, 3),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(920, 557), (933, 550), (948, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(352, 128), (930, 300)],
    tag=(832, 530),
    legend=(360, 566),
)

PRODUCT = "Echoz"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Clock": (0.35, "35 %"), "Skip": (0.2, "20 %"), "Drip": (0.0, "Off"), "Rust": (0.4, "40 %"),
        "Feed": (0.5, "50 %"), "Leak": (0.15, "15 %"), "Chip": (1, ""), "Bend": (1, "")}
