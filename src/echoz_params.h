// echoz_params.h - Echoz parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The real pedal's face: E.LEVEL, TONE, FEEDBACK, S-TIME, the CHECK lamp and the pedal switch (hold it down to hold the
// effect sound). Everything else is ours and lives on the deck. Knobs are 0..127 like the rest of the family.

#pragma once

namespace ezp {

enum P
{
    kLevel,                                     // output trim, +-12 dB. Parameter 0 is nudged by the host on load.
    // --- the pedal face --------------------------------------------------------------------------------------------
    kELevel,                                    // E.LEVEL: volume of the effect sound
    kTone,                                      // TONE: brightness of the effect sound
    kFeedback,                                  // FEEDBACK: how slowly the effect dies
    kSTime,                                     // S-TIME (spread time): how long the effect is
    kEngage,                                    // the pedal switch (CHECK lamp)
    kHold,                                      // the pedal held down: the current effect sound is held
    // --- ours, on the deck -----------------------------------------------------------------------------------------
    kVoice,                                     // Pedal / Lush / Laser
    kSense,                                     // how much your playing drives the filtering and drift
    kMotion,                                    // pitch drift depth
    kWidth,                                     // stereo width of the effect, 0..200 %
    kDirect,                                    // direct (dry) level; 0 = effect only, for a send
    kLowCut,                                    // high-pass on the effect only
    // --- BENT page: circuit bends on the DSP board, all inert while Bend is down ----------------------------------
    kBClock, kBSkip, kBDrip, kBRust, kBFeed, kBLeak, kBChip, kBend,
    kNumParams
};

}  // namespace ezp
