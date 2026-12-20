// Echoz.cpp - Echoz: a "spread echo" ambience effect for standalone MPCs, modelled on the behaviour of compact spread-echo pedals.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/echoz_engine.h (signal flow in its header), the parameter list in src/echoz_params.h, the
// defaults / settings map / factory programs in src/echoz_map.h (shared with the tests). This file feeds the engine
// and formats the values for the screen.
//
// Threads (the MoodRing 0.1.3 way): Echoz never calls the host, never writes its own parameters and starts no
// threads. prepare() / reset() can arrive on the UI thread while process() runs (host contract), so they only raise a
// flag and the engine is reset at the start of the next block, on the audio thread. The delay lines are allocated once,
// in the constructor. The CHECK lamp is drawn by the skin straight from the Engage and Hold parameters.
//
// MIDI: effects get none on the MPC.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "echoz_engine.h"
#include "echoz_map.h"
#include "echoz_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace ezp;

class Echoz : public mpc::Plugin
{
public:
    Echoz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        knob("level", "Level", kLevel);
        // the pedal face
        knob("elevel", "E.Level", kELevel);
        knob("tone", "Tone", kTone);
        knob("feedback", "Feedback", kFeedback);
        knob("stime", "S-Time", kSTime);
        sw("engage", "Effect", kEngage);
        sw("hold", "Hold", kHold);
        // ours, on the deck
        addParam(choiceParam("voice", "Voice", { "Pedal", "Lush", "Laser" }, (int)kDef[kVoice]));
        knob("sense", "Sense", kSense);
        knob("motion", "Motion", kMotion);
        knob("width", "Width", kWidth);
        knob("direct", "Direct", kDirect);
        knob("lowcut", "Lo Cut", kLowCut);
        // BENT page: circuit bends on the DSP board. Plugin-only; inert while Bend is down.
        knob("b_clock", "Clock", kBClock);        // the sample clock runs slow: longer echoes, held samples
        knob("b_skip", "Skip", kBSkip);           // address skips: the taps jump around the memory
        knob("b_drip", "Drip", kBDrip);           // the filter resonance is pulled up until it squeals
        knob("b_rust", "Rust", kBRust);           // fewer memory bits: gritty repeats
        knob("b_feed", "Feed", kBFeed);           // the bands leak into each other: the echo climbs
        knob("b_leak", "Leak", kBLeak);           // clock whine and hiss
        addParam(choiceParam("b_chip", "Chip", { "Stock", "Reverse", "Scatter" }, 0));   // the address chip
        addParam(boolParam("b_bend", "Bend", false));                                    // the master: down = stock
        if (numParams() != kNumParams) mpc::log("Echoz: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(false); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();

        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));
        engine_.set(toSettings(v));

        const int n = ctx.numFrames;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x * 100.0f)); out = buf; };
        switch (index)
        {
            case kLevel:
                std::snprintf(buf, sizeof buf, "%+.1f dB", (double)ez::levelDb(v)); out = buf; return true;
            case kELevel: case kFeedback: case kDirect: pct(ez::frac127(v)); return true;
            case kSense: case kMotion: case kWidth: pct(ez::pct200(v)); return true;
            case kTone:
            {
                const int t = (int)std::lround(ez::toneT(v) * 100.0f);
                if (t == 0) out = "Flat";
                else { std::snprintf(buf, sizeof buf, t < 0 ? "Dark %d" : "Bright %d", std::abs(t)); out = buf; }
                return true;
            }
            case kSTime:                                        // the longest echo at this spread
                std::snprintf(buf, sizeof buf, "%d ms", (int)std::lround(ez::bandMs(0, ez::spread01(v)))); out = buf;
                return true;
            case kLowCut:
            {
                const float f = ez::lowCutHz(v);
                if (f <= 0.0f) out = "Off"; else { std::snprintf(buf, sizeof buf, "%d Hz", (int)std::lround(f)); out = buf; }
                return true;
            }
            case kBClock: case kBSkip: case kBDrip: case kBRust: case kBFeed: case kBLeak:
                if (iv <= 0) { out = "Off"; return true; }
                pct(ez::frac127(v)); return true;
            default: break;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Echoz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('E', 'c', 'h', 'z');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    ez::Engine engine_;
    double fs_ = 48000.0;
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Echoz)
