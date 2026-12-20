// dsp_test.cpp - Echoz engine tests. Built and run by tools/run_tests.py (exit code = number of failures).
//
// SPDX-License-Identifier: MIT

#include "echoz_engine.h"
#include "echoz_map.h"
#include "echoz_params.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <memory>
#include <random>
#include <vector>

using namespace ezp;

static int gFail = 0;
static void check(bool ok, const char* what)
{
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++gFail;
}

constexpr float FS = 48000.0f;

static std::vector<float> defaults()
{
    std::vector<float> v(kNumParams);
    for (int i = 0; i < kNumParams; ++i) v[(size_t)i] = kDef[i];
    return v;
}

// plucked saw notes: one every 0.5 s, decaying, slightly different left and right
static void pluckIn(std::vector<float>& L, std::vector<float>& R, int n, float amp = 0.5f, int onlyFirst = -1)
{
    L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
    static const double f[] = { 220.0, 277.2, 329.6, 440.0 };
    const int step = (int)(FS * 0.5f);
    for (int i = 0; i < n; ++i)
    {
        const int note = i / step;
        if (onlyFirst >= 0 && note >= onlyFirst) continue;
        const double t = (i % step) / (double)FS;
        const double s = 2.0 * std::fmod(t * f[note % 4], 1.0) - 1.0;
        const float v = (float)(amp * s * std::exp(-t * 9.0));
        L[(size_t)i] = v;
        R[(size_t)i] = v * 0.93f;
    }
}

struct Out { std::vector<float> l, r; };

static Out render(const std::vector<float>& v, const std::vector<float>& inL, const std::vector<float>& inR, int block = 128)
{
    auto e = std::make_unique<ez::Engine>();
    e->prepare(FS);
    const int n = (int)inL.size();
    Out o;
    o.l.assign((size_t)n, 0.0f); o.r.assign((size_t)n, 0.0f);
    e->set(toSettings(v.data()));
    for (int i = 0; i < n; i += block)
    {
        const int m = std::min(block, n - i);
        e->set(toSettings(v.data()));
        e->process(inL.data() + i, inR.data() + i, o.l.data() + i, o.r.data() + i, m);
    }
    return o;
}

static double rms(const std::vector<float>& x, size_t a, size_t b)
{
    double s = 0.0;
    for (size_t i = a; i < b && i < x.size(); ++i) s += (double)x[i] * x[i];
    return std::sqrt(s / std::max<size_t>(1, b - a));
}
static double peak(const std::vector<float>& x)
{
    double p = 0.0;
    for (float s : x) p = std::max(p, (double)std::fabs(s));
    return p;
}
static bool finite(const std::vector<float>& x)
{
    for (float s : x) if (!std::isfinite(s)) return false;
    return true;
}
static double db(double x) { return 20.0 * std::log10(std::max(1e-12, x)); }
static size_t at(double sec) { return (size_t)(sec * FS); }

int main()
{
    // ---- bypass and dry ---------------------------------------------------------------------------------------------
    {
        std::vector<float> iL, iR;
        pluckIn(iL, iR, (int)at(2.0));
        auto v = defaults();
        v[kEngage] = 0;
        Out o = render(v, iL, iR);
        bool same = true;
        for (size_t i = 0; i < iL.size(); ++i) same = same && o.l[i] == iL[i] && o.r[i] == iR[i];
        check(same, "switched off from the start: bit-exact dry");

        auto v2 = defaults();
        v2[kELevel] = 0;
        Out o2 = render(v2, iL, iR);
        same = true;
        for (size_t i = 0; i < iL.size(); ++i) same = same && o2.l[i] == iL[i] && o2.r[i] == iR[i];
        check(same, "E.Level at zero: the direct sound is untouched (bit-exact)");
    }

    // ---- an echo exists, tails die, direct off removes dry ------------------------------------------------------------
    {
        std::vector<float> iL, iR;
        pluckIn(iL, iR, (int)at(6.0), 0.5f, 1);
        auto v = defaults();
        Out o = render(v, iL, iR);
        check(rms(o.l, at(0.55), at(1.2)) > 1e-3, "defaults: an echo is heard after the note ends");
        check(rms(o.l, at(5.0), at(6.0)) < rms(o.l, at(0.55), at(1.2)) * 0.1, "defaults: the echo dies away");

        auto s = defaults();
        s[kSTime] = 0;
        auto l = defaults();
        l[kSTime] = 127;
        Out a = render(s, iL, iR), b = render(l, iL, iR);
        check(rms(b.l, at(0.75), at(1.0)) > rms(a.l, at(0.75), at(1.0)), "S-Time longer: the echo lasts further out");

        auto f0 = defaults(); f0[kFeedback] = 0;
        auto f1 = defaults(); f1[kFeedback] = 110;
        Out c = render(f0, iL, iR), d = render(f1, iL, iR);
        check(rms(d.l, at(2.5), at(3.5)) > rms(c.l, at(2.5), at(3.5)) * 3.0, "Feedback up: the effect dies more slowly");

        auto dark = defaults(); dark[kTone] = 0; dark[kDirect] = 0;
        auto bright = defaults(); bright[kTone] = 127; bright[kDirect] = 0;
        Out e = render(dark, iL, iR), f = render(bright, iL, iR);
        auto bri = [](const std::vector<float>& x) {
            double h = 0, t = 0;
            for (size_t i = 1; i < x.size(); ++i) { h += (x[i] - x[i - 1]) * (double)(x[i] - x[i - 1]); t += x[i] * (double)x[i]; }
            return h / std::max(1e-12, t);
        };
        check(bri(f.l) > bri(e.l) * 1.6, "Tone clockwise: the effect is brighter");

        double d0 = 0.0;
        for (size_t i = 0; i < at(0.02); ++i) d0 = std::max(d0, (double)std::fabs(e.l[i]));
        check(d0 < 0.05, "Direct at zero: effect only (no dry in the first 20 ms)");
        check(std::fabs(peak(o.l) - peak(iL)) < 0.35, "defaults: the output peak stays near the input peak");

        double diff = 0.0, both = 0.0;
        for (size_t i = at(0.6); i < at(2.0); ++i)
        {
            diff += (o.l[i] - o.r[i]) * (double)(o.l[i] - o.r[i]);
            both += o.l[i] * (double)o.l[i];
        }
        check(diff > both * 0.05, "the echo is stereo");
    }

    // ---- dynamics: harder playing brings more movement ----------------------------------------------------------------
    {
        std::vector<float> hl, hr, sl, sr;
        pluckIn(hl, hr, (int)at(3.0), 0.8f);
        pluckIn(sl, sr, (int)at(3.0), 0.08f);
        auto v = defaults(); v[kDirect] = 0;
        Out h = render(v, hl, hr), s = render(v, sl, sr);
        auto bri = [](const std::vector<float>& x) {
            double hf = 0, t = 0;
            for (size_t i = at(0.5) + 1; i < at(3.0); ++i) { hf += (x[i] - x[i - 1]) * (double)(x[i] - x[i - 1]); t += x[i] * (double)x[i]; }
            return hf / std::max(1e-12, t);
        };
        check(bri(h.l) > bri(s.l) * 1.15, "playing harder opens the filters (the effect follows your dynamics)");
    }

    // ---- hold -------------------------------------------------------------------------------------------------------
    {
        auto e = std::make_unique<ez::Engine>();
        e->prepare(FS);
        std::vector<float> iL, iR;
        pluckIn(iL, iR, (int)at(16.0), 0.5f, 3);
        auto v = defaults(); v[kDirect] = 0;
        std::vector<float> oL(iL.size()), oR(iL.size());
        for (size_t i = 0; i < iL.size(); i += 128)
        {
            v[kHold] = i >= at(1.6) && i < at(12.0) ? 1.0f : 0.0f;
            e->set(toSettings(v.data()));
            e->process(iL.data() + i, iR.data() + i, oL.data() + i, oR.data() + i, (int)std::min<size_t>(128, iL.size() - i));
        }
        const double early = rms(oL, at(3.0), at(5.0)), late = rms(oL, at(9.0), at(11.0));
        std::printf("      hold: 3-5 s %.1f dB, 9-11 s %.1f dB, 14-16 s %.1f dB\n", db(early), db(late), db(rms(oL, at(14.0), at(16.0))));
        check(early > 2e-3, "held: the effect sound stays");
        check(late > early * 0.6 && late < early * 1.5, "held: it neither fades nor grows over 8 s");
        check(rms(oL, at(14.0), at(16.0)) < late * 0.35, "released: it dies away again");
        check(finite(oL) && finite(oR) && peak(oL) <= 1.0, "held: finite and under full scale");
    }

    // ---- switching off lets the tail trail out ------------------------------------------------------------------------
    {
        auto e = std::make_unique<ez::Engine>();
        e->prepare(FS);
        std::vector<float> iL, iR;
        pluckIn(iL, iR, (int)at(8.0));
        auto v = defaults();
        std::vector<float> oL(iL.size()), oR(iL.size());
        for (size_t i = 0; i < iL.size(); i += 128)
        {
            v[kEngage] = i < at(2.0) ? 1.0f : 0.0f;
            e->set(toSettings(v.data()));
            e->process(iL.data() + i, iR.data() + i, oL.data() + i, oR.data() + i, (int)std::min<size_t>(128, iL.size() - i));
        }
        bool same = true;
        for (size_t i = at(7.0); i < iL.size(); ++i) same = same && std::fabs(oL[i] - iL[i]) < 1e-3f;
        check(same, "switched off: the tail trails out and only the dry is left");
    }

    // ---- BENT: off is bit-identical ----------------------------------------------------------------------------------
    {
        std::vector<float> iL, iR;
        pluckIn(iL, iR, (int)at(3.0));
        bool same = true;
        for (int voice = 0; voice < 3; ++voice)
        {
            auto a = defaults(); a[kVoice] = (float)voice; a[kFeedback] = 90;
            auto b = a;
            b[kBClock] = 100; b[kBSkip] = 100; b[kBDrip] = 100; b[kBRust] = 100; b[kBFeed] = 100; b[kBLeak] = 100; b[kBChip] = 2;
            Out x = render(a, iL, iR), y = render(b, iL, iR);
            for (size_t i = 0; i < iL.size(); ++i) same = same && x.l[i] == y.l[i] && x.r[i] == y.r[i];
        }
        check(same, "Bend off: bend knobs change nothing, bit for bit, on all three voices");
    }

    // ---- every program ------------------------------------------------------------------------------------------------
    {
        std::vector<float> iL, iR;
        pluckIn(iL, iR, (int)at(12.0), 0.6f, 6);
        bool allOk = true;
        for (const ProgDef& pd : programs())
        {
            auto v = defaults();
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            Out o = render(v, iL, iR);
            const double mid = rms(o.l, at(1.0), at(3.0)), tail = rms(o.l, at(10.0), at(12.0));
            const bool endless = v[kFeedback] >= 108 || v[kBend] > 0.5f;
            const bool ok = finite(o.l) && finite(o.r) && peak(o.l) <= 0.999 && peak(o.r) <= 0.999 && mid > 1e-3
                            && (endless || tail < mid * 0.3);
            std::printf("      %-22s mid %6.1f dB  tail %6.1f dB  peak %.2f%s\n", pd.name, db(mid), db(tail), peak(o.l), ok ? "" : "  <-- ");
            allOk = allOk && ok;
        }
        check(allOk, "every program: finite, under full scale, audible, and dies away unless made to hang");
    }

    // ---- long runs and wild settings ---------------------------------------------------------------------------------
    {
        std::mt19937 g(7);
        std::uniform_real_distribution<float> d(-0.9f, 0.9f);
        const size_t n = at(60.0);
        std::vector<float> iL(n), iR(n);
        for (size_t i = 0; i < n; ++i) { iL[i] = d(g); iR[i] = d(g); }
        auto v = defaults();
        v[kFeedback] = 127; v[kSTime] = 127; v[kELevel] = 127; v[kWidth] = 127; v[kSense] = 127;
        v[kBend] = 1; v[kBFeed] = 127; v[kBDrip] = 127; v[kBClock] = 127; v[kBSkip] = 127; v[kBLeak] = 127;
        Out o = render(v, iL, iR);
        check(finite(o.l) && finite(o.r) && peak(o.l) <= 1.0 && peak(o.r) <= 1.0, "60 s of noise, everything up: bounded");
        double dc = 0.0;
        for (size_t i = at(50.0); i < n; ++i) dc += o.l[i];
        check(std::fabs(dc / (double)(n - at(50.0))) < 0.02, "no DC build-up in the loops");

        auto e = std::make_unique<ez::Engine>();
        e->prepare(FS);
        std::vector<float> oL(n), oR(n);
        std::uniform_int_distribution<int> blk(1, 512), par(0, kNumParams - 1);
        std::uniform_real_distribution<float> val(0.0f, 127.0f);
        auto w = defaults();
        size_t i = 0;
        while (i < at(30.0))
        {
            const int p = par(g);
            w[(size_t)p] = p == kEngage || p == kHold || p == kBend ? (float)(val(g) > 63.0f) : p == kVoice || p == kBChip ? (float)((int)val(g) % 3) : val(g);
            const int m = blk(g);
            e->set(toSettings(w.data()));
            e->process(iL.data() + i, iR.data() + i, oL.data() + i, oR.data() + i, m);
            i += (size_t)m;
        }
        check(finite(oL) && finite(oR) && peak(oL) <= 1.0 && peak(oR) <= 1.0, "random knobs, switches and block sizes: bounded");

        for (float fsr : { 44100.0f, 96000.0f, 192000.0f })
        {
            auto k = std::make_unique<ez::Engine>();
            k->prepare(fsr);
            std::vector<float> a(48000), b(48000);
            k->set(toSettings(v.data()));
            k->process(iL.data(), iR.data(), a.data(), b.data(), 48000);
            check(finite(a) && finite(b), "other sample rates render");
        }
    }

    // ---- block size independence and speed ----------------------------------------------------------------------------
    {
        std::vector<float> iL, iR;
        pluckIn(iL, iR, (int)at(2.0));
        auto v = defaults();
        Out a = render(v, iL, iR, 512), b = render(v, iL, iR, 37);
        double m = 0.0;
        for (size_t i = 0; i < iL.size(); ++i) m = std::max(m, (double)std::fabs(a.l[i] - b.l[i]));
        check(m < 0.02, "the sound does not depend on the block size");

        std::vector<float> lL, lR;
        pluckIn(lL, lR, (int)at(10.0));
        const auto t0 = std::chrono::steady_clock::now();
        Out c = render(v, lL, lR);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("      10 s rendered in %.3f s (%.2f %% of a core)\n", sec, sec * 10.0);
        check(sec < 1.0 && finite(c.l), "faster than 10x real time");
    }

    std::printf("%d failures\n", gFail);
    return gFail;
}
