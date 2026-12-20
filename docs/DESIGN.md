# Echoz: design notes

## What it recreates

A compact "spread echo" pedal of the kind sold since 2013: E.LEVEL, TONE, FEEDBACK and S-TIME knobs, a CHECK lamp, one
pedal switch that also holds the effect while pressed, stereo in and out. Sources (read 2026-12-20): published product
descriptions, owner's manuals and reviews of such pedals, a reference product photo (never shipped) and a photo the
owner sent. No schematic, firmware, text or art was copied. **The algorithm is not published: everything inside the
engine is our reading** of the behaviour described.

| The sources say | In Echoz |
|---|---|
| Neither reverb nor delay; an "ambience" effect | Six banded echo lines with a small diffuse space around them |
| E.LEVEL effect volume, TONE brightness, FEEDBACK decay, S-TIME length | The same four, same order |
| Near the top of FEEDBACK the sound swells almost for ever | Gain per 300 ms rises past unity share above 0.82 of the knob |
| Repeats come at uneven times (roughly 50, 120, 500 ms) | Each band its own delay (43..920 ms) and a second, uneven tap |
| Pitch and EQ move; harder playing brings out the filtering | Per-band LFO drift and a resonant filter that follows each echo, scaled by how hard you play |
| Short S-TIME: slapback and a "bathtub" reverb | The space is strongest at short spread |
| Hold the pedal: the effect sound is held, CHECK blinks green | Lossless loop while held; blinking green lamp |
| Switch off: the echoes trail; the direct sound always passes | The same; bypass is bit-exact once the trail is gone |

## Engine (src/echoz_engine.h)

See the signal flow at the top of the file. Six-band split at 260 / 520 / 1050 / 2100 / 4200 Hz. A held loop reads a
whole number of samples so it repeats exactly. A level governor keeps the effect's power under a ceiling that rises with
E.Level, and the output gives most of that back (a trim up to about 2 dB at full E.Level), so effect plus direct stays
level with the input; E.Level 0 is bit-exact.

## Face

Built the Slicez / Widez way (handbook pedal-3d-process.md): `tools/face_paint.py` paints the flat print,
`render_pedal.py` bakes `chassis/pedal.png` + `anchors.json` in Blender 5.1, `make_skin.py` draws only the moving
parts. `build_all.py` never calls Blender. To re-bake: `python tools/face_paint.py`, then
`blender -b -P tools/render_pedal.py`.

| Real pedal | Ours |
|---|---|
| Gloss white compact enclosure | The same, rendered, on the family's butcher-block desk |
| Brushed silver control plate, CHECK lamp over four cream knobs with dark skirts | The same layout; the pointers turn with the parameters |
| E.LEVEL, TONE, FEEDBACK, S-TIME | The same legends in Barlow Semi Condensed (OFL) |
| Teal OUTPUT B / A and INPUT B / A legends with (MONO) | The same |
| Side jacks, thumbscrew | Turned parts |
| The pedal's own name and model number | "Echoz" with three fading z's, "EZ-2" (our names) |
| Black rubber pad with the maker's logo | The Greasy.wtf mark moulded there; the whole pad is the switch |

The deck beside it is ours and labelled so.
