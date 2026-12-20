// echoz_engine.h - Echoz DSP: an ambience "spread echo" effect modelled on the behaviour of compact spread-echo pedals as
// their manuals and reviews describe them. Not a measurement of any hardware: such algorithms are not published.
//
// SPDX-License-Identifier: MIT
//
// What such a pedal does (manuals + reviews): neither reverb nor delay; E.LEVEL sets the effect volume, TONE its brightness,
// FEEDBACK how slowly it dies, S-TIME (spread time) how long it is; repeats come at uneven times and move in pitch and
// tone; harder playing brings out the filtering and modulation; holding the pedal holds the current effect sound; the
// direct sound always passes.
//
// Signal flow (per sample):
//   in L/R -> mono m -> high-pass -> [input muted when bypassed or held]
//   m -> split into 6 bands -> each band: two short all-passes (the smear) -> its own delay line
//        (spread time: every band has its own delay length, so S-TIME spreads the echo out in time)
//        loop: line(T) -> damping -> FEEDBACK -> back into the line   (held: the line recirculates itself unchanged)
//        heard: two taps of the line, pitch-drifting (more the harder you play) -> a resonant low-pass that follows the
//        ECHO's own level (each repeat "drips" shut) -> panned left / right
//   band sum + input -> all-pass diffusers -> 8-line feedback delay network (the space around the echoes)
//   echoes + space -> TONE -> LO CUT -> WIDTH -> E.LEVEL -> level governor (wet never much louder than the input)
//   out = (dry * DIRECT + wet) -> LEVEL (with a small trim as E.LEVEL rises) -> safety limiter
//
// BENT: all bends are gated by the Bend master and use their own random generator, so the stock path is bit-identical
// while Bend is Off.
//
// Realtime: nothing is allocated in process(); lines are sized once in the constructor. exp / tan / sin run once per
// control block (16 samples), never per sample.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace ez {

constexpr float kPi = 3.14159265358979f;
constexpr int kBands = 6;
constexpr int kFdn = 8;
constexpr int kBlk = 16;                       // control-rate step
constexpr int kLine = 1 << 17;                 // 131072: 1.36 s at 96 kHz (the longest spread is about 0.92 s)
constexpr int kLineMask = kLine - 1;
constexpr int kApLen = 1 << 11;                // 2048: all-pass memory
constexpr int kApMask = kApLen - 1;
constexpr int kFdnLen = 1 << 13;               // 8192: 85 ms at 96 kHz
constexpr int kFdnMask = kFdnLen - 1;

inline float clamp127(float v) { return v < 0.0f ? 0.0f : (v > 127.0f ? 127.0f : v); }
inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

// --- parameter laws (shared with the plugin's value texts) ----------------------------------------------------------
inline float levelDb(float v)
{
    v = clamp127(v);
    return v <= 64.0f ? (v - 64.0f) / 64.0f * 12.0f : (v - 64.0f) / 63.0f * 12.0f;
}
inline float levelGain(float v) { return std::pow(10.0f, levelDb(v) / 20.0f); }
inline float frac127(float v) { return clamp127(v) / 127.0f; }
inline float pct200(float v) { v = clamp127(v); return v <= 64.0f ? v / 64.0f : 1.0f + (v - 64.0f) / 63.0f; }
inline float toneT(float v) { return (clamp127(v) - 64.0f) / 64.0f; }                       // -1 .. +1
inline float eLevelGain(float v) { const float x = frac127(v); return x * x * 2.2f + x * 0.35f; }
// S-TIME: 0 .. 1 of a curve that gives more knob travel to the short, slapback end
inline float spread01(float v) { const float x = frac127(v); return 0.35f * x + 0.65f * x * x; }
// Lo Cut: 0 = off (the path's own 90 Hz), 1..127 = 100 .. 1200 Hz
inline float lowCutHz(float v) { v = clamp127(v); return v < 0.5f ? 0.0f : 100.0f * std::pow(12.0f, (v - 1.0f) / 126.0f); }

// Delay of band b (0 = lowest) in milliseconds at spread s. The low bands travel furthest, so a long spread arrives as a
// falling, "dripping" cluster; a short one is a tight slapback cloud.
inline float bandMs(int b, float s)
{
    static const float base[kBands] = { 86.0f, 73.0f, 61.0f, 52.0f, 43.0f, 37.0f };
    static const float span[kBands] = { 830.0f, 590.0f, 450.0f, 330.0f, 235.0f, 170.0f };
    return base[b] + s * span[b];
}
// the second, uneven tap of each band, as a fraction of its delay
inline float tapRatio(int b)
{
    static const float r[kBands] = { 0.41f, 0.64f, 0.47f, 0.72f, 0.55f, 0.66f };
    return r[b];
}

struct Settings
{
    float level = 64, eLevel = 56, tone = 64, feedback = 56, sTime = 64;
    float sense = 64, motion = 64, width = 64, direct = 127, lowCut = 0;
    int voice = 0;                                   // 0 Pedal, 1 Lush, 2 Laser
    bool engage = true, hold = false;
    bool bend = false;
    float bClock = 0, bSkip = 0, bDrip = 0, bRust = 0, bFeed = 0, bLeak = 0;
    int bChip = 0;                                   // 0 Stock, 1 Reverse, 2 Scatter
};

class Engine
{
public:
    Engine()
    {
        for (int b = 0; b < kBands; ++b)
        {
            line_[b].assign((size_t)kLine, 0.0f);
            apA_[b].assign((size_t)kApLen, 0.0f);
            apB_[b].assign((size_t)kApLen, 0.0f);
        }
        for (int i = 0; i < kFdn; ++i) fdn_[i].assign((size_t)kFdnLen, 0.0f);
        for (int i = 0; i < 2; ++i) inAp_[i].assign((size_t)kApLen, 0.0f);
        prepare(48000.0f);
    }

    void prepare(float fs)
    {
        fs_ = fs > 8000.0f ? fs : 48000.0f;
        static const float fdnMs[kFdn] = { 23.3f, 29.7f, 37.1f, 41.3f, 47.9f, 53.7f, 61.9f, 71.3f };
        for (int i = 0; i < kFdn; ++i)
            fdnD_[i] = std::min(kFdnLen - 8, (int)(fdnMs[i] * 0.001f * fs_));
        static const float ap1[kBands] = { 9.1f, 7.7f, 6.1f, 5.3f, 4.1f, 3.1f };
        static const float ap2[kBands] = { 14.9f, 12.3f, 10.7f, 8.9f, 7.3f, 5.9f };
        for (int b = 0; b < kBands; ++b)
        {
            apD1_[b] = std::min(kApLen - 4, (int)(ap1[b] * 0.001f * fs_));
            apD2_[b] = std::min(kApLen - 4, (int)(ap2[b] * 0.001f * fs_));
        }
        inApD_[0] = std::min(kApLen - 4, (int)(0.0047f * fs_));
        inApD_[1] = std::min(kApLen - 4, (int)(0.0103f * fs_));
        // crossover points of the band split, two one-poles each (the bands add back to the input exactly)
        static const float xo[kBands - 1] = { 260.0f, 520.0f, 1050.0f, 2100.0f, 4200.0f };
        for (int b = 0; b < kBands - 1; ++b) xoC_[b] = 1.0f - std::exp(-2.0f * kPi * xo[b] / fs_);
        hpC_ = 1.0f - std::exp(-2.0f * kPi * 90.0f / fs_);
        gainC_ = 1.0f - std::exp(-1.0f / (0.015f * fs_));
        engC_ = 1.0f - std::exp(-1.0f / (0.008f * fs_));
        fastA_ = 1.0f - std::exp(-1.0f / (0.0015f * fs_));
        fastR_ = 1.0f - std::exp(-1.0f / (0.090f * fs_));
        bandA_ = 1.0f - std::exp(-1.0f / (0.0015f * fs_));
        bandR_ = 1.0f - std::exp(-1.0f / (0.120f * fs_));
        govC_ = 1.0f - std::exp(-1.0f / (0.200f * fs_));
        holdC_ = std::exp(-1.0f / (4.0f * fs_));
        dcC_ = 1.0f - std::exp(-2.0f * kPi * 25.0f / fs_);
        pkC_ = std::exp(-(float)kBlk / (0.9f * fs_));
        reset();
    }

    void reset()
    {
        for (int b = 0; b < kBands; ++b)
        {
            std::fill(line_[b].begin(), line_[b].end(), 0.0f);
            std::fill(apA_[b].begin(), apA_[b].end(), 0.0f);
            std::fill(apB_[b].begin(), apB_[b].end(), 0.0f);
            damp_[b] = dc_[b] = ev_[b] = pk_[b] = back_[b] = 0.0f;
            ic1_[b] = ic2_[b] = 0.0f;
            lfoPh_[b] = 0.17f * (float)b;
            lfo_[b] = lfoStep_[b] = 0.0f;
            skipOff_[b] = 0.0f;
        }
        for (int i = 0; i < kFdn; ++i) { std::fill(fdn_[i].begin(), fdn_[i].end(), 0.0f); fdnLp_[i] = 0.0f; }
        for (int i = 0; i < 2; ++i) std::fill(inAp_[i].begin(), inAp_[i].end(), 0.0f);
        std::memset(xoS_, 0, sizeof xoS_);
        hp_ = 0.0f;
        w_ = 0;
        fw_ = 0;
        ctl_ = 0;
        fast_ = 0.0f;
        dyn_ = 0.0f;
        pIn_ = pHold_ = pWet_ = 0.0f;
        gov_ = 1.0f;
        toneLo_[0] = toneLo_[1] = 0.0f;
        cutLo_[0] = cutLo_[1] = 0.0f;
        holdR_ = 0.0f;
        holdL_ = 0.0f;
        holdCount_ = 0;
        rng_ = 0x13579BDFu;
        wander_ = 0.0f;
        eng_ = s_.engage ? 1.0f : 0.0f;
        frz_ = s_.hold ? 1.0f : 0.0f;
        fresh_ = true;
    }

    void set(const Settings& s)
    {
        s_ = s;
        if (fresh_)                                  // first settings after a reset: no ramps, no pop
        {
            fresh_ = false;
            eng_ = s_.engage ? 1.0f : 0.0f;
            frz_ = s_.hold ? 1.0f : 0.0f;
            const float sp = spread01(s_.sTime);
            for (int b = 0; b < kBands; ++b) { t_[b] = bandSamples(b, sp); tHeld_[b] = t_[b]; tStep_[b] = 0.0f; }
            eG_ = eLevelGain(s_.eLevel);
            dirG_ = frac127(s_.direct);
            control();
            outG_ = levelGain(s_.level) * trim_;
        }
    }

    // true while the hold loop is running (the CHECK lamp blinks)
    bool holding() const { return frz_ > 0.5f; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        for (int i = 0; i < n; ++i)
        {
            if (ctl_ <= 0) { control(); ctl_ = kBlk; }
            --ctl_;

            const float l = inL[i], r = inR[i];
            const float mono = 0.5f * (l + r);
            const float side = 0.5f * (l - r);

            eng_ += engC_ * ((s_.engage ? 1.0f : 0.0f) - eng_);
            frz_ += engC_ * ((s_.hold ? 1.0f : 0.0f) - frz_);
            if (std::fabs(eng_ - (s_.engage ? 1.0f : 0.0f)) < 1e-4f) eng_ = s_.engage ? 1.0f : 0.0f;
            if (std::fabs(frz_ - (s_.hold ? 1.0f : 0.0f)) < 1e-4f) frz_ = s_.hold ? 1.0f : 0.0f;
            const float feed = eng_ * (1.0f - frz_);

            // how hard you are playing (only counts what goes into the effect)
            const float a = std::fabs(mono) * feed;
            fast_ += (a > fast_ ? fastA_ : fastR_) * (a - fast_);

            hp_ += hpC_ * (mono - hp_);
            const float x = (mono - hp_) * feed;

            // band split
            float band[kBands];
            float rest = x;
            for (int b = 0; b < kBands - 1; ++b)
            {
                xoS_[b][0] += xoC_[b] * (rest - xoS_[b][0]);
                xoS_[b][1] += xoC_[b] * (xoS_[b][0] - xoS_[b][1]);
                band[b] = xoS_[b][1];
                rest -= band[b];
            }
            band[kBands - 1] = rest;

            float wl = 0.0f, wr = 0.0f, mid = 0.0f;
            for (int b = 0; b < kBands; ++b)
            {
                // smear the attack a little before it enters the line
                float v = allpass(apA_[b], apD1_[b], 0.55f, band[b]);
                v = allpass(apB_[b], apD2_[b], 0.45f, v);

                t_[b] += tStep_[b];
                // the loop reads a whole number of samples, so a held loop repeats exactly
                const int loopD = (int)(tHeld_[b] + 0.5f);
                const float y = line_[b][(size_t)((w_ - loopD) & kLineMask)];

                damp_[b] += dampC_ * (y - damp_[b]);
                dc_[b] += dcC_ * (damp_[b] - dc_[b]);
                float back = (damp_[b] - dc_[b]) * loopG_[b];
                float wr0 = v + back;
                if (bendOn_ && bFeed_ > 0.0f)     // bands leak into each other: the echo starts to climb
                    wr0 += bFeed_ * 0.42f * back_[(b + 1) % kBands];
                back_[b] = back;
                wr0 = softKnee(wr0);
                line_[b][(size_t)w_] = wr0 + frz_ * (y - wr0);

                // what you hear: two taps of the line, drifting in pitch
                lfo_[b] += lfoStep_[b];
                const float mod = lfo_[b];
                float d1 = t_[b] + mod + skipOff_[b];
                float d2 = t_[b] * tapR_[b] - mod * 0.7f + skipOff_[b] * 0.5f;
                if (bendOn_ && s_.bChip == 1) d2 = 2.0f * t_[b] - grain_;   // the chip reads the line backwards
                float t1 = read(line_[b], d1);
                float t2 = read(line_[b], d2);
                if (bendOn_ && s_.bChip == 1) t2 *= grainWin_;
                if (bendOn_ && bRust_ > 0.0f) { t1 = crush(t1); t2 = crush(t2); }

                // each echo opens a resonant filter with its own level and drips shut as it dies
                const float mag = std::fabs(t1) + 0.6f * std::fabs(t2);
                ev_[b] += (mag > ev_[b] ? bandA_ : bandR_) * (mag - ev_[b]);

                const float both = t1 + 0.8f * t2;
                const float v3 = both - ic2_[b];
                const float v1 = a1_[b] * ic1_[b] + a2_[b] * v3;
                const float v2 = ic2_[b] + a2_[b] * ic1_[b] + a3_[b] * v3;
                ic1_[b] = 2.0f * v1 - ic1_[b];
                ic2_[b] = 2.0f * v2 - ic2_[b];
                const float filt = 0.75f * v2 + k_[b] * v1;
                const float tap1 = t1 + filtMix_ * (filt * 0.62f - t1);
                const float tap2 = 0.8f * t2 + filtMix_ * (filt * 0.45f - 0.8f * t2);

                wl += tap1 * panL_[b] + tap2 * panR_[b];
                wr += tap1 * panR_[b] + tap2 * panL_[b];
                mid += tap1 + tap2;
            }
            w_ = (w_ + 1) & kLineMask;

            // ---- the space around the echoes: 8-line feedback delay network -----------------------------------
            float fin = 0.16f * mid * (1.0f - frz_) + 0.30f * x;
            fin = allpass(inAp_[0], inApD_[0], 0.62f, fin);
            fin = allpass(inAp_[1], inApD_[1], 0.62f, fin);
            float q[kFdn];
            for (int k = 0; k < kFdn; ++k)
            {
                const float y = fdn_[k][(size_t)((fw_ - fdnD_[k]) & kFdnMask)];
                fdnLp_[k] += fdnDamp_ * (y - fdnLp_[k]);
                const float lossy = fdnLp_[k] * fdnG_[k];
                q[k] = lossy + frz_ * (y - lossy);                     // held: lossless
            }
            hadamard(q);
            for (int k = 0; k < kFdn; ++k)
            {
                const float in = (k & 1) ? fin - side * feed * 0.25f : fin + side * feed * 0.25f;
                fdn_[k][(size_t)fw_] = q[k] + in;
            }
            fw_ = (fw_ + 1) & kFdnMask;
            const float rl = (q[0] - q[2] + q[4] - q[6]) * 0.5f;
            const float rr = (q[1] - q[3] + q[5] - q[7]) * 0.5f;

            float el = wl * 0.74f + rl * spaceG_;
            float er = wr * 0.74f + rr * spaceG_;

            // ---- tone, lo cut, width ---------------------------------------------------------------------------
            toneLo_[0] += toneC_ * (el - toneLo_[0]);
            toneLo_[1] += toneC_ * (er - toneLo_[1]);
            el = toneLo_[0] + toneHi_ * (el - toneLo_[0]);
            er = toneLo_[1] + toneHi_ * (er - toneLo_[1]);
            cutLo_[0] += cutC_ * (el - cutLo_[0]);
            cutLo_[1] += cutC_ * (er - cutLo_[1]);
            el -= cutLo_[0];
            er -= cutLo_[1];
            const float wm = 0.5f * (el + er);
            const float ws = 0.5f * (el - er) * widthG_;
            el = wm + ws;
            er = wm - ws;

            if (bendOn_)
            {
                if (bClock_ > 0.0f)                                   // a slow clock: held samples
                {
                    if (--holdCount_ <= 0) { holdL_ = el; holdR_ = er; holdCount_ = 1 + (int)(bClock_ * 7.0f); }
                    el = holdL_;
                    er = holdR_;
                }
                if (bLeak_ > 0.0f)                                    // clock whine and hiss
                {
                    const float hiss = bendNoise() * 0.012f * bLeak_;
                    whinePh_ += 3150.0f / fs_;
                    if (whinePh_ >= 1.0f) whinePh_ -= 1.0f;
                    const float whine = (whinePh_ < 0.5f ? 1.0f : -1.0f) * 0.004f * bLeak_;
                    el += (hiss + whine) * eng_;
                    er += (hiss - whine) * eng_;
                }
            }

            eG_ += gainC_ * (eLevelGain(s_.eLevel) - eG_);
            el *= eG_;
            er *= eG_;

            // ---- level governor: the effect is kept from rising above the music that made it ---------------------
            const float pi = mono * mono * eng_;
            pIn_ += govC_ * (pi - pIn_);
            pHold_ = std::max(pIn_, pHold_ * holdC_);
            const float pw = 0.5f * (el * el + er * er);
            pWet_ += govC_ * (pw - pWet_);
            float g = 1.0f;
            const float ceil = pHold_ * govRoom_;
            if (!(frz_ > 0.5f) && pWet_ > ceil && pWet_ > 1e-7f) g = std::sqrt(std::max(ceil, 1e-7f) / pWet_);
            gov_ += gainC_ * (g - gov_);
            el *= gov_;
            er *= gov_;

            // ---- out: the direct sound always passes -----------------------------------------------------------
            dirG_ += gainC_ * (frac127(s_.direct) - dirG_);
            const float dry = 1.0f + eng_ * (dirG_ - 1.0f);
            outG_ += gainC_ * (levelGain(s_.level) * trim_ - outG_);
            const float lg = 1.0f + eng_ * (outG_ - 1.0f);
            outL[i] = safety((l * dry + el) * lg);
            outR[i] = safety((r * dry + er) * lg);
        }
    }

private:
    float bandSamples(int b, float sp) const
    {
        const float stretch = (bendOn_ ? 1.0f + bClock_ * (0.55f + 0.08f * wander_) : 1.0f);
        const float s = bandMs(b, sp) * 0.001f * fs_ * stretch;
        return clampf(s, 32.0f, (float)(kLine - 4096));
    }

    void control()
    {
        // ---- bends ------------------------------------------------------------------------------------------------
        bendOn_ = s_.bend;
        bClock_ = bendOn_ ? frac127(s_.bClock) : 0.0f;
        bSkip_ = bendOn_ ? frac127(s_.bSkip) : 0.0f;
        bDrip_ = bendOn_ ? frac127(s_.bDrip) : 0.0f;
        bRust_ = bendOn_ ? frac127(s_.bRust) : 0.0f;
        bFeed_ = bendOn_ ? frac127(s_.bFeed) : 0.0f;
        bLeak_ = bendOn_ ? frac127(s_.bLeak) : 0.0f;
        if (bendOn_)
        {
            wander_ = clampf(wander_ + bendNoise() * 0.08f, -1.0f, 1.0f);
            rustStep_ = 2.0f / std::pow(2.0f, 13.0f - 10.0f * bRust_);
            for (int b = 0; b < kBands; ++b)
            {
                const bool jump = bSkip_ > 0.0f && bendUni() < bSkip_ * 0.010f;
                if (jump) skipOff_[b] = -bendUni() * t_[b] * 0.5f;
                if (s_.bChip == 2 && bendUni() < 0.004f) skipOff_[b] = -bendUni() * t_[b] * 0.8f;
                if (bSkip_ <= 0.0f && s_.bChip != 2) skipOff_[b] = 0.0f;
            }
        }
        else
        {
            wander_ = 0.0f;
            for (float& v : skipOff_) v = 0.0f;
        }
        // a slow ramp 0..2*len for the backwards read
        const float glen = 0.09f * fs_;
        grainPos_ += (float)kBlk;
        if (grainPos_ >= glen) grainPos_ -= glen;
        grain_ = -2.0f * grainPos_;
        const float ph = grainPos_ / glen;
        grainWin_ = std::sin(kPi * ph);

        const float sense = pct200(s_.sense);
        const float motion = pct200(s_.motion);
        const float sp = spread01(s_.sTime);
        const int voice = s_.voice;

        // ---- how hard you play, held a little so a phrase keeps its character --------------------------------------
        const float db = 20.0f * std::log10(fast_ + 1e-6f);
        const float now = clampf((db + 36.0f) / 30.0f, 0.0f, 1.0f);
        dyn_ = now > dyn_ ? now : dyn_ + (now - dyn_) * (float)kBlk / (0.45f * fs_);

        // ---- delay times -----------------------------------------------------------------------------------------
        for (int b = 0; b < kBands; ++b)
        {
            const float want = bandSamples(b, sp);
            // held: the loop keeps the length it had; S-TIME still moves the taps you hear
            if (!s_.hold) tHeld_[b] = want;
            const float c = 1.0f - std::exp(-(float)kBlk / (0.11f * fs_));
            const float next = t_[b] + (want - t_[b]) * c;
            tStep_[b] = (next - t_[b]) / (float)kBlk;
            tapR_[b] = tapRatio(b);
        }

        // ---- feedback: every band dies over a similar time, and the top of the knob hangs on ----------------------
        const float fb = frac127(s_.feedback);
        float per = 0.10f + 0.80f * fb;                                       // gain per 300 ms
        if (fb > 0.82f) per += (fb - 0.82f) / 0.18f * 0.115f;                 // the last part of the knob nearly never stops
        if (voice == 1) per = std::min(1.01f, per * 1.04f);
        const float tail = 0.35f + 0.65f * eng_;                             // bypassed: the echoes trail off
        for (int b = 0; b < kBands; ++b)
        {
            const float tms = tHeld_[b] / fs_ * 1000.0f;
            const float g = std::pow(per, clampf(tms / 300.0f, 0.12f, 3.0f));
            loopG_[b] = std::min(1.02f, g) * tail;
        }

        // ---- the space: bigger and longer with feedback, a "bathtub" at short spread ---------------------------------
        float rt = 0.45f + 3.4f * fb * fb + 1.0f * sp;
        if (fb > 0.82f) rt += (fb - 0.82f) / 0.18f * 12.0f;
        if (voice == 1) rt *= 1.35f;
        for (int k = 0; k < kFdn; ++k)
            fdnG_[k] = std::min(0.985f, std::pow(10.0f, -3.0f * (float)fdnD_[k] / (rt * fs_))) * tail;
        spaceG_ = (voice == 1 ? 0.68f : (voice == 2 ? 0.22f : 0.34f)) * (1.45f - 0.75f * sp);   // most at short spread: the bathtub

        // ---- tone ------------------------------------------------------------------------------------------------
        const float tt = toneT(s_.tone);
        const float pivot = 1800.0f * std::pow(2.0f, tt * 0.7f);
        toneC_ = 1.0f - std::exp(-2.0f * kPi * pivot / fs_);
        // hard playing also opens the top of the effect, soft playing keeps it mellow
        toneHi_ = (tt < 0.0f ? 1.0f + tt * 0.88f : 1.0f + tt * 1.1f)
                * clampf(1.0f + sense * (dyn_ - 0.6f) * 1.3f, 0.45f, 1.8f);
        dampC_ = 1.0f - std::exp(-2.0f * kPi * std::min(0.45f * fs_, 7400.0f * std::pow(2.0f, tt * 1.4f)) / fs_);
        fdnDamp_ = 1.0f - std::exp(-2.0f * kPi * std::min(0.45f * fs_, 6200.0f * std::pow(2.0f, tt * 1.2f)) / fs_);
        const float lc = lowCutHz(s_.lowCut);
        cutC_ = lc > 0.0f ? 1.0f - std::exp(-2.0f * kPi * lc / fs_) : 0.0f;
        widthG_ = pct200(s_.width);

        // ---- the drip filters --------------------------------------------------------------------------------------
        static const float centre[kBands] = { 260.0f, 560.0f, 1100.0f, 2200.0f, 4500.0f, 8200.0f };
        const float push = sense * (0.15f + 1.05f * dyn_) * (voice == 2 ? 1.55f : 1.0f);
        const float res = 1.2f + (voice == 2 ? 5.5f : 3.2f) * clampf(sense * dyn_, 0.0f, 1.6f) + bDrip_ * 16.0f;
        filtMix_ = clampf(0.30f + 0.45f * push + (voice == 2 ? 0.2f : 0.0f) + bDrip_, 0.0f, 0.95f);
        // Each repeat is measured against its own recent peak, so every echo drips the same way at any volume; how hard
        // you play then sets how far the filter travels and how open it sits.
        const float depth = 0.55f + 1.9f * push + 2.0f * bDrip_;
        const float lift = sense * (1.7f * dyn_ - 0.7f);
        for (int b = 0; b < kBands; ++b)
        {
            pk_[b] = std::max(ev_[b], pk_[b] * pkC_);
            const float e = pk_[b] > 1e-4f ? clampf(ev_[b] / pk_[b], 0.0f, 1.0f) : 0.0f;
            const float oct = depth * (e - 0.55f) + lift;
            const float fc = clampf(centre[b] * std::pow(2.0f, oct + tt * 0.5f), 60.0f, 0.45f * fs_);
            const float g = std::tan(kPi * fc / fs_);
            k_[b] = 1.0f / res;
            a1_[b] = 1.0f / (1.0f + g * (g + k_[b]));
            a2_[b] = g * a1_[b];
            a3_[b] = g * a2_[b];
        }

        // ---- pitch drift: stronger the harder you play ----------------------------------------------------------
        static const float rate[kBands] = { 0.23f, 0.37f, 0.52f, 0.71f, 0.93f, 1.17f };
        static const float pan[kBands] = { -0.18f, 0.50f, -0.68f, 0.74f, -0.86f, 0.92f };
        const float depthMs = motion * (0.18f + 1.25f * clampf(dyn_ * sense, 0.0f, 1.4f)) * (voice == 1 ? 1.6f : 1.0f);
        for (int b = 0; b < kBands; ++b)
        {
            lfoPh_[b] += rate[b] * (voice == 2 ? 1.5f : 1.0f) * (float)kBlk / fs_;
            if (lfoPh_[b] >= 1.0f) lfoPh_[b] -= 1.0f;
            const float amp = depthMs * 0.001f * fs_ * (1.0f - 0.09f * (float)b);
            const float want = amp * std::sin(2.0f * kPi * lfoPh_[b]);
            lfoStep_[b] = (want - lfo_[b]) / (float)kBlk;
            const float p = (pan[b] + 1.0f) * 0.25f * kPi;
            panL_[b] = std::cos(p) * 1.1f;
            panR_[b] = std::sin(p) * 1.1f;
        }

        // How loud the effect may get, as power against the music that made it: more E.Level buys more of it, the top of
        // FEEDBACK lets it swell a little further. The output gives back most of that room (trim_), so direct + effect
        // never comes out clearly louder than what went in. E.Level 0 = no room, no trim: the direct sound untouched.
        const float eg = eLevelGain(s_.eLevel);
        float room = clampf(0.5f * eg, 0.0f, 1.0f);
        if (eg > 0.0f) room += (fb > 0.82f ? (fb - 0.82f) * 2.0f : 0.0f) + (bendOn_ ? 0.25f : 0.0f);
        govRoom_ = room;
        trim_ = 1.0f / std::sqrt(1.0f + 0.75f * room);
    }

    static float read(const std::vector<float>& line, float delay, int w)
    {
        const float d = clampf(delay, 2.0f, (float)(kLine - 4));
        const int di = (int)d;
        const float f = d - (float)di;
        const float a = line[(size_t)((w - di) & kLineMask)];
        const float b = line[(size_t)((w - di - 1) & kLineMask)];
        return a + f * (b - a);
    }
    float read(const std::vector<float>& line, float delay) const { return read(line, delay, w_); }

    static float allpass(std::vector<float>& m, int d, float g, float x, int w)
    {
        const float z = m[(size_t)((w - d) & kApMask)];
        const float v = x - g * z;
        m[(size_t)(w & kApMask)] = v;
        return z + g * v;
    }
    float allpass(std::vector<float>& m, int d, float g, float x) const { return allpass(m, d, g, x, w_); }

    static void hadamard(float* v)
    {
        for (int h = 1; h < kFdn; h <<= 1)
            for (int i = 0; i < kFdn; i += h << 1)
                for (int j = i; j < i + h; ++j)
                {
                    const float x = v[j], y = v[j + h];
                    v[j] = x + y;
                    v[j + h] = x - y;
                }
        for (int i = 0; i < kFdn; ++i) v[i] *= 0.35355339059327f;
    }

    // linear below 0.8, rounds off above: keeps a hot loop bounded without colouring normal levels
    static float softKnee(float x)
    {
        const float a = std::fabs(x);
        if (a <= 0.8f) return x;
        const float o = a - 0.8f;
        const float y = 0.8f + o / (1.0f + o * 2.5f);
        return x < 0.0f ? -y : y;
    }
    // the output limiter: bit-exact below 0.95
    static float safety(float x)
    {
        const float a = std::fabs(x);
        if (a <= 0.95f) return x;
        const float o = a - 0.95f;
        const float y = 0.95f + 0.048f * o / (0.048f + o);
        return x < 0.0f ? -y : y;
    }

    float crush(float x) const { return std::floor(x / rustStep_ + 0.5f) * rustStep_; }
    float bendUni()
    {
        rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5;
        return (float)(rng_ >> 8) * (1.0f / 16777216.0f);
    }
    float bendNoise() { return bendUni() * 2.0f - 1.0f; }

    Settings s_;
    float fs_ = 48000.0f;
    std::vector<float> line_[kBands], apA_[kBands], apB_[kBands], fdn_[kFdn], inAp_[2];
    int apD1_[kBands] = {}, apD2_[kBands] = {}, inApD_[2] = {}, fdnD_[kFdn] = {};
    int w_ = 0, fw_ = 0, ctl_ = 0;
    bool fresh_ = true;

    float xoC_[kBands - 1] = {}, xoS_[kBands - 1][2] = {};
    float hpC_ = 0, hp_ = 0, gainC_ = 0, engC_ = 0, fastA_ = 0, fastR_ = 0, bandA_ = 0, bandR_ = 0, govC_ = 0, holdC_ = 0,
          dcC_ = 0;
    float eng_ = 1, frz_ = 0, fast_ = 0, dyn_ = 0, eG_ = 0, dirG_ = 1, outG_ = 1;
    float pIn_ = 0, pHold_ = 0, pWet_ = 0, gov_ = 1, govRoom_ = 1, trim_ = 1;

    float t_[kBands] = {}, tHeld_[kBands] = {}, tStep_[kBands] = {}, tapR_[kBands] = {}, loopG_[kBands] = {};
    float damp_[kBands] = {}, dc_[kBands] = {}, dampC_ = 1;
    float pk_[kBands] = {}, back_[kBands] = {}, pkC_ = 0;
    float ev_[kBands] = {}, ic1_[kBands] = {}, ic2_[kBands] = {}, a1_[kBands] = {}, a2_[kBands] = {}, a3_[kBands] = {},
          k_[kBands] = {};
    float filtMix_ = 0.5f, lfoPh_[kBands] = {}, lfo_[kBands] = {}, lfoStep_[kBands] = {}, panL_[kBands] = {},
          panR_[kBands] = {};
    float fdnG_[kFdn] = {}, fdnLp_[kFdn] = {}, fdnDamp_ = 1, spaceG_ = 0.5f;
    float toneC_ = 0, toneHi_ = 1, toneLo_[2] = {}, cutC_ = 0, cutLo_[2] = {}, widthG_ = 1;

    // bends
    bool bendOn_ = false;
    float bClock_ = 0, bSkip_ = 0, bDrip_ = 0, bRust_ = 0, bFeed_ = 0, bLeak_ = 0;
    float wander_ = 0, rustStep_ = 0.001f, skipOff_[kBands] = {}, grain_ = 0, grainPos_ = 0, grainWin_ = 0,
          whinePh_ = 0, holdL_ = 0, holdR_ = 0;
    int holdCount_ = 0;
    uint32_t rng_ = 1;
};

}  // namespace ez
