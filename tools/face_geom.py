"""Echoz face geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py) and make_skin.py.
No dependencies.

Face units: 344 wide x 608 tall, origin top left, measured on a straight-on reference photo of a compact pedal (73 x 129 mm, so
344 x 608 keeps the real ratio; the photo itself is reference only and never shipped): the compact "spread echo" pedal
seen straight down. Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under
the box's centre.
"""
FW, FH = 344, 608
PED_W = 2.75                                 # inches across
PED_L = PED_W * FH / FW                      # 4.86 long
UNIT = PED_W / FW                            # inches per face unit

H = 1.06                                     # the lower body (it stands in front of the upper housing)
H_UP = 0.96                                  # the upper housing carrying the brushed silver plate

UPPER = (0.062 * FW, 0.938 * FW)             # the upper housing is a little narrower than the lower body
HOOD_V = 0.343 * FH                          # the lower body's back edge (its rolled shoulder)
PANEL = (0.084 * FW, 0.012 * FH, 0.916 * FW, 0.300 * FH)      # the brushed silver control plate
PAD = (0.080 * FW, 0.632 * FH, 0.920 * FW, 0.920 * FH)        # the rubber pedal pad (the pedal switch)

KNOB_NAMES = ("E.LEVEL", "TONE", "FEEDBACK", "S-TIME")
KNOB_PARAMS = ("E.Level", "Tone", "Feedback", "S-Time")
KNOB_CX = (61.0, 134.5, 208.0, 281.5)        # the four knobs across the plate
KNOB_CV = 103.0                              # their centres
KNOB_R = 27.0                                # radius at the skirt

LED = (171.0, 32.0)                          # the CHECK lamp
LED_R = 7.0

LABEL_V = 58.0                               # the knob names
CHECK_V = 15.0

JACK_UP_V = 0.272 * FH                       # chrome jacks either side of the upper housing
JACK_LO_V = 0.412 * FH                       # dark studs on the lower body's sides


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
