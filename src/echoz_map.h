// echoz_map.h - parameter defaults, the plain-value -> engine Settings map and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.

#pragma once

#include "echoz_engine.h"
#include "echoz_params.h"

#include <cmath>
#include <initializer_list>

namespace ezp {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1).
constexpr float kDef[kNumParams] = {
    64,                        // Level: 0 dB
    64, 64, 56, 64,            // E.Level, Tone, Feedback, S-Time
    1, 0,                      // Effect on, Hold off
    0, 64, 64, 64, 127, 0,     // Voice Pedal, Sense 100 %, Motion 100 %, Width 100 %, Direct 100 %, Lo Cut off
    0, 0, 0, 0, 0, 0, 0, 0,    // BENT
};

inline ez::Settings toSettings(const float* v)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    auto b = [&](int k) { return v[k] >= 0.5f; };
    ez::Settings s;
    s.level = v[kLevel]; s.eLevel = v[kELevel]; s.tone = v[kTone]; s.feedback = v[kFeedback]; s.sTime = v[kSTime];
    s.engage = b(kEngage);
    s.hold = b(kHold);
    s.voice = std::clamp(i(kVoice), 0, 2);
    s.sense = v[kSense]; s.motion = v[kMotion]; s.width = v[kWidth]; s.direct = v[kDirect]; s.lowCut = v[kLowCut];
    s.bend = b(kBend);
    s.bClock = v[kBClock]; s.bSkip = v[kBSkip]; s.bDrip = v[kBDrip]; s.bRust = v[kBRust]; s.bFeed = v[kBFeed];
    s.bLeak = v[kBLeak];
    s.bChip = std::clamp(i(kBChip), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Factory programs. Voice 0 = Pedal, 1 = Lush, 2 = Laser. The last four carry bends.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Slap Bath", { { kSTime, 6 }, { kFeedback, 48 }, { kELevel, 58 } } },
        { "Clean Lead Air", { { kSTime, 44 }, { kFeedback, 52 }, { kELevel, 54 }, { kTone, 72 } } },
        { "Spread Canyon", { { kSTime, 112 }, { kFeedback, 72 }, { kELevel, 70 }, { kWidth, 96 } } },
        { "Drip Cave", { { kSTime, 80 }, { kFeedback, 70 }, { kSense, 104 }, { kTone, 52 }, { kELevel, 70 } } },
        { "Bubble Bed", { { kSTime, 96 }, { kFeedback, 108 }, { kELevel, 56 }, { kSense, 90 } } },
        { "Glass Cloud", { { kVoice, 1 }, { kSTime, 74 }, { kFeedback, 86 }, { kTone, 96 }, { kELevel, 52 }, { kWidth, 104 } } },
        { "Dark Water", { { kSTime, 66 }, { kFeedback, 82 }, { kTone, 18 }, { kELevel, 68 }, { kMotion, 90 } } },
        { "Never Ending", { { kVoice, 1 }, { kSTime, 90 }, { kFeedback, 124 }, { kELevel, 40 } } },
        { "Laser Rain", { { kVoice, 2 }, { kSTime, 70 }, { kFeedback, 76 }, { kSense, 110 }, { kELevel, 68 } } },
        { "Robot Echo", { { kVoice, 2 }, { kSTime, 118 }, { kFeedback, 66 }, { kSense, 127 }, { kMotion, 20 } } },
        { "Vocal Halo", { { kVoice, 1 }, { kSTime, 36 }, { kFeedback, 60 }, { kELevel, 50 }, { kLowCut, 40 }, { kTone, 76 } } },
        { "Drum Splash", { { kSTime, 20 }, { kFeedback, 40 }, { kELevel, 60 }, { kLowCut, 52 }, { kSense, 96 } } },
        { "Keys Shimmer", { { kVoice, 1 }, { kSTime, 58 }, { kFeedback, 74 }, { kTone, 88 }, { kMotion, 96 }, { kELevel, 56 } } },
        { "Wide Soundtrack", { { kVoice, 1 }, { kSTime, 127 }, { kFeedback, 96 }, { kWidth, 127 }, { kELevel, 54 } } },
        { "Send: Effect Only", { { kDirect, 0 }, { kELevel, 96 }, { kSTime, 72 }, { kFeedback, 72 }, { kLowCut, 46 } } },
        { "Bent: Slow Clock", { { kBend, 1 }, { kBClock, 76 }, { kBRust, 46 }, { kSTime, 70 } } },
        { "Bent: Squealing Drip", { { kBend, 1 }, { kBDrip, 78 }, { kVoice, 2 }, { kFeedback, 60 } } },
        { "Bent: Skipping Whale", { { kBend, 1 }, { kBSkip, 90 }, { kBChip, 2 }, { kSTime, 84 } } },
        { "Bent: Backwards Leak", { { kBend, 1 }, { kBChip, 1 }, { kBLeak, 50 }, { kBFeed, 52 }, { kFeedback, 48 } } },
    };
    return p;
}

}  // namespace ezp
