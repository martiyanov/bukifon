// SPDX-License-Identifier: GPL-3.0-or-later
// Tests: ReverbFx, CompressorFx and Engine::processExternal (live FX for AUDIO IN).
#include <cmath>
#include <cstddef>
#include <vector>

#include "audio/engine.hpp"
#include "core/params.hpp"
#include "dsp/effects.hpp"
#include "test_framework.hpp"

using namespace bukifon;

namespace {
constexpr double kPi = 3.14159265358979323846;
double rms(const std::vector<float>& x, int from, int to) {
  double a = 0.0;
  for (int i = from; i < to; ++i) a += static_cast<double>(x[static_cast<size_t>(i)]) * x[static_cast<size_t>(i)];
  return std::sqrt(a / static_cast<double>(to - from));
}
}  // namespace

TEST(ReverbDryBypassExact) {
  ReverbFx rv;
  rv.init(48000.0f);
  rv.setMix(0.0f);
  std::vector<float> l(512), r(512), inL(512), inR(512);
  for (int i = 0; i < 512; ++i) {
    inL[static_cast<size_t>(i)] = l[i] = std::sin(2.0 * kPi * 440.0 * i / 48000.0) * 0.5f;
    inR[static_cast<size_t>(i)] = r[i] = std::sin(2.0 * kPi * 660.0 * i / 48000.0) * 0.5f;
  }
  rv.process(l.data(), r.data(), 512);
  float maxDiff = 0.0f;
  for (int i = 0; i < 512; ++i) {
    maxDiff = std::fmax(maxDiff, std::fabs(l[i] - inL[static_cast<size_t>(i)]));
    maxDiff = std::fmax(maxDiff, std::fabs(r[i] - inR[static_cast<size_t>(i)]));
  }
  CHECK(maxDiff == 0.0f);
}

TEST(ReverbTailAndStereo) {
  ReverbFx rv;
  rv.init(48000.0f);
  rv.setMix(1.0f);
  rv.setSize(0.8f);
  rv.setDamping(0.3f);
  const int n = 24000;
  std::vector<float> l(static_cast<size_t>(n), 0.0f), r(static_cast<size_t>(n), 0.0f);
  l[0] = 1.0f;
  r[0] = 1.0f;
  rv.process(l.data(), r.data(), n);
  bool finite = true;
  double diff = 0.0;
  for (int i = 0; i < n; ++i) {
    if (!std::isfinite(l[static_cast<size_t>(i)]) || !std::isfinite(r[static_cast<size_t>(i)])) finite = false;
    const double d = l[static_cast<size_t>(i)] - r[static_cast<size_t>(i)];
    diff += d * d;
  }
  const double early = rms(l, 1300, 2100);  // first comb ≈1215 samples at 48 kHz
  const double mid = rms(l, 4000, 8000);
  const double late = rms(l, 18000, 23000);
  INFO("reverb wet: rms early=%.6f mid=%.6f late=%.6f stereo=%.6f", early, mid, late, std::sqrt(diff / n));
  CHECK(finite);
  CHECK(early > 1e-4);
  CHECK(mid > 1e-6);
  CHECK(early > late);              // tail decays
  CHECK(std::sqrt(diff / n) > 1e-5);  // stereo width
  bool any = false; for (int i = 1200; i < 3000; ++i) if (l[static_cast<size_t>(i)] != 0.0f) any = true;
  CHECK(any);                       // not silent after first reflection
}

TEST(CompressorReducesLoudStereoLinked) {
  CompressorFx c;
  c.init(48000.0f);
  c.setThresholdDb(-20.0f);
  c.setRatio(8.0f);
  c.setAttackMs(2.0f);
  c.setReleaseMs(80.0f);
  const int n = 9600;
  std::vector<float> l(static_cast<size_t>(n)), r(static_cast<size_t>(n));
  for (int i = 0; i < n; ++i) {
    const float s = static_cast<float>(std::sin(2.0 * kPi * 1000.0 * i / 48000.0));
    l[static_cast<size_t>(i)] = 0.8f * s;
    r[static_cast<size_t>(i)] = 0.05f * s;  // quiet channel must get the same gain
  }
  c.process(l.data(), r.data(), n);
  const double rL = rms(l, 4800, n);
  const double rR = rms(r, 4800, n);
  INFO("compressor: rms L=%.4f R=%.4f reduction=%.2f dB", rL, rR, c.gainReductionDb());
  CHECK(c.gainReductionDb() < -6.0f);
  CHECK(rL < 0.30);                      // 0.8/sqrt(2)=0.566 dry, reduced
  CHECK(std::fabs((rL / rR) - 16.0) < 0.5);  // same gain on both channels
  bool finite = true;
  for (int i = 0; i < n; ++i) if (!std::isfinite(l[static_cast<size_t>(i)]) || !std::isfinite(r[static_cast<size_t>(i)])) finite = false;
  CHECK(finite);
}

TEST(CompressorTransparentAtZeroThreshold) {
  CompressorFx c;
  c.init(48000.0f);
  c.setThresholdDb(0.0f);
  c.setRatio(4.0f);
  std::vector<float> l(1024), r(1024), inL(1024);
  for (int i = 0; i < 1024; ++i) {
    inL[static_cast<size_t>(i)] = l[i] = r[i] = 0.25f * std::sin(2.0 * kPi * 220.0 * i / 48000.0);
  }
  c.process(l.data(), r.data(), 1024);
  float maxDiff = 0.0f;
  for (int i = 0; i < 1024; ++i) maxDiff = std::fmax(maxDiff, std::fabs(l[i] - inL[static_cast<size_t>(i)]));
  INFO("compressor transparent max diff=%.8f", maxDiff);
  CHECK(maxDiff < 1e-6f);
}

TEST(ExternalFxBypassIsClean) {
  Engine e;
  e.init(48000.0f);
  e.setGlobalParam(MasterVolume, 1.0f);
  e.setGlobalParam(FxDrive, 0.0f);
  e.setGlobalParam(FxChorusMix, 0.0f);
  e.setGlobalParam(FxDelayMix, 0.0f);
  e.setGlobalParam(FxReverbMix, 0.0f);
  e.setGlobalParam(FxCompThr, 0.0f);
  e.setGlobalParam(FxCompRatio, 4.0f);
  std::vector<float> inL(256), inR(256), outL(256), outR(256);
  for (int i = 0; i < 256; ++i) {
    inL[static_cast<size_t>(i)] = 0.05f * static_cast<float>(std::sin(2.0 * kPi * 440.0 * i / 48000.0));
    inR[static_cast<size_t>(i)] = inL[static_cast<size_t>(i)];
  }
  e.processExternal(inL.data(), inR.data(), outL.data(), outR.data(), 256);
  float maxDiff = 0.0f, peak = 0.0f;
  for (int i = 0; i < 256; ++i) {
    maxDiff = std::fmax(maxDiff, std::fabs(outL[static_cast<size_t>(i)] - inL[static_cast<size_t>(i)]));
    peak = std::fmax(peak, std::fabs(outL[static_cast<size_t>(i)]));
    if (!std::isfinite(outL[static_cast<size_t>(i)])) maxDiff = 1e9f;
  }
  INFO("external bypass: peak=%.4f maxDiff=%.6f", peak, maxDiff);
  CHECK(peak > 0.04f);
  // Limiter has a soft-knee makeup (×1.05·1/tanh) even below threshold → ~5 % at 0.05.
  CHECK(maxDiff < 6e-3f);
}

TEST(ExternalFxChainAndTail) {
  Engine e;
  e.init(48000.0f);
  e.setGlobalParam(MasterVolume, 0.7f);
  e.setGlobalParam(FxDrive, 0.3f);
  e.setGlobalParam(FxChorusMix, 0.4f);
  e.setGlobalParam(FxChorusRate, 0.5f);
  e.setGlobalParam(FxDelayMix, 0.35f);
  e.setGlobalParam(FxDelayTime, 0.3f);
  e.setGlobalParam(FxDelayFb, 0.45f);
  e.setGlobalParam(FxReverbMix, 0.5f);
  e.setGlobalParam(FxReverbSize, 0.7f);
  e.setGlobalParam(FxCompThr, -20.0f);
  e.setGlobalParam(FxCompRatio, 4.0f);
  std::vector<float> inL(256), inR(256), outL(256), outR(256), tailL, tailR;
  for (int blk = 0; blk < 12; ++blk) {
    for (int i = 0; i < 256; ++i) {
      const int k = blk * 256 + i;
      inL[static_cast<size_t>(i)] = 0.3f * static_cast<float>(std::sin(2.0 * kPi * 330.0 * k / 48000.0));
      inR[static_cast<size_t>(i)] = 0.3f * static_cast<float>(std::sin(2.0 * kPi * 440.0 * k / 48000.0));
    }
    e.processExternal(inL.data(), inR.data(), outL.data(), outR.data(), 256);
    if (blk == 0) {
      // must not be identical to input: effects active
      float diff = 0.0f;
      for (int i = 0; i < 256; ++i) diff = std::fmax(diff, std::fabs(outL[static_cast<size_t>(i)] - inL[static_cast<size_t>(i)]));
      CHECK(diff > 0.01f);
    }
    tailL.insert(tailL.end(), outL.begin(), outL.end());
    tailR.insert(tailR.end(), outR.begin(), outR.end());
  }
  // feed silence: delay/reverb tail must continue
  double tailEnergy = 0.0;
  bool finite = true;
  for (int blk = 0; blk < 4; ++blk) {
    std::fill(inL.begin(), inL.end(), 0.0f); std::fill(inR.begin(), inR.end(), 0.0f);
    e.processExternal(inL.data(), inR.data(), outL.data(), outR.data(), 256);
    for (int i = 0; i < 256; ++i) {
      if (!std::isfinite(outL[static_cast<size_t>(i)])) finite = false;
      tailEnergy += static_cast<double>(outL[static_cast<size_t>(i)]) * outL[static_cast<size_t>(i)];
    }
  }
  const double dryTail = rms(tailL, 0, 256);
  double diff = 0.0;
  for (size_t i = 0; i < tailL.size(); ++i) { const double d = tailL[i] - tailR[i]; diff += d * d; }
  INFO("external chain: first-block rms=%.4f, tail energy=%.6f, stereo diff=%.6f", dryTail, tailEnergy, std::sqrt(diff / static_cast<double>(tailL.size())));
  CHECK(finite);
  CHECK(tailEnergy > 1e-5);
  CHECK(std::sqrt(diff / static_cast<double>(tailL.size())) > 1e-3);  // reverb/delay/chorus width
}
