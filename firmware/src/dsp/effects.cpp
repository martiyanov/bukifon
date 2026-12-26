// SPDX-License-Identifier: GPL-3.0-or-later
#include "dsp/effects.hpp"

#include <cmath>

#include "core/math.hpp"

namespace bukifon {

// --- StereoDelay -----------------------------------------------------------
void StereoDelay::init(float sampleRate) {
  sampleRate_ = sampleRate;
  reset();
  setTime(0.25f);
}

void StereoDelay::reset() {
  for (int c = 0; c < 2; ++c)
    for (int i = 0; i < kDelayMaxSamples; ++i) buffer_[c][i] = 0;
  write_ = 0;
  dampState_[0] = dampState_[1] = 0.0f;
}

void StereoDelay::setTime(float seconds) {
  timeSamples_ = math::clamp(seconds, 0.001f, static_cast<float>(kDelayMaxSamples - 4) / sampleRate_) *
                 sampleRate_;
}
void StereoDelay::setFeedback(float feedback) { feedback_ = math::clamp(feedback, 0.0f, 0.95f); }
void StereoDelay::setMix(float mix) { mix_ = math::clamp(mix, 0.0f, 1.0f); }
void StereoDelay::setPingPong(bool pingPong) { pingPong_ = pingPong; }
void StereoDelay::setDamping(float hz) {
  damp_ = math::clamp((hz * 0.001f) * (sampleRate_ / 48000.0f), 0.01f, 0.99f);
}

float StereoDelay::read(int channel, float delaySamples) const {
  float pos = static_cast<float>(write_) - delaySamples;
  while (pos < 0.0f) pos += static_cast<float>(kDelayMaxSamples);
  const int i0 = static_cast<int>(pos) % kDelayMaxSamples;
  const float frac = pos - std::floor(pos);
  const int i1 = (i0 + 1) % kDelayMaxSamples;
  const float a = static_cast<float>(buffer_[channel][i0]) * (1.0f / 32768.0f);
  const float b = static_cast<float>(buffer_[channel][i1]) * (1.0f / 32768.0f);
  return a + (b - a) * frac;
}

void StereoDelay::process(float* l, float* r, int n) {
  for (int i = 0; i < n; ++i) {
    const float dl = read(0, timeSamples_);
    const float dr = read(1, timeSamples_);
    // Damping lowpass in the feedback path.
    dampState_[0] += (dl - dampState_[0]) * damp_;
    dampState_[1] += (dr - dampState_[1]) * damp_;
    const float fbL = (pingPong_ ? dampState_[1] : dampState_[0]) * feedback_;
    const float fbR = (pingPong_ ? dampState_[0] : dampState_[1]) * feedback_;
    buffer_[0][write_] = static_cast<int16_t>(math::clamp((l[i] + fbL) * 32767.0f, -32767.0f, 32767.0f));
    buffer_[1][write_] = static_cast<int16_t>(math::clamp((r[i] + fbR) * 32767.0f, -32767.0f, 32767.0f));
    write_ = (write_ + 1) % kDelayMaxSamples;
    l[i] = l[i] * (1.0f - mix_ * 0.5f) + dl * mix_;
    r[i] = r[i] * (1.0f - mix_ * 0.5f) + dr * mix_;
  }
}

// --- DriveFx ---------------------------------------------------------------
void DriveFx::init() { reset(); }
void DriveFx::setAmount(float a) { amount_ = math::clamp(a, 0.0f, 1.0f); }
void DriveFx::setTone(float t) { tone_ = math::clamp(t, 0.0f, 1.0f); }
void DriveFx::setMix(float m) { mix_ = math::clamp(m, 0.0f, 1.0f); }

void DriveFx::process(float* l, float* r, int n) {
  const float gain = 1.0f + amount_ * 12.0f;
  const float comp = 1.0f / (1.0f + amount_ * 3.0f);
  const float lpCoef = math::clamp(0.02f + tone_ * 0.6f, 0.01f, 0.99f);
  for (int i = 0; i < n; ++i) {
    const float dl = math::fastTanh(l[i] * gain) * comp;
    const float dr = math::fastTanh(r[i] * gain) * comp;
    lp_ += ((dl + dr) * 0.5f - lp_) * lpCoef;
    l[i] = l[i] * (1.0f - mix_) + dl * mix_;
    r[i] = r[i] * (1.0f - mix_) + dr * mix_;
  }
}

// --- BitcrushFx ------------------------------------------------------------
void BitcrushFx::init() { reset(); }
void BitcrushFx::setBits(float bits) { bits_ = math::clampInt(static_cast<int>(bits + 0.5f), 1, 16); }
void BitcrushFx::setRate(float rate) { rate_ = math::clamp(rate, 0.0f, 1.0f); }
void BitcrushFx::setMix(float mix) { mix_ = math::clamp(mix, 0.0f, 1.0f); }

void BitcrushFx::process(float* l, float* r, int n) {
  if (mix_ <= 0.0f) return;
  const int hold = 1 + static_cast<int>(rate_ * 63.0f);
  const float step = 1.0f / static_cast<float>((1 << (bits_ - 1)));
  for (int i = 0; i < n; ++i) {
    if (holdCounter_ <= 0) {
      holdL_ = std::floor(l[i] / step + 0.5f) * step;
      holdR_ = std::floor(r[i] / step + 0.5f) * step;
      holdCounter_ = hold;
    }
    --holdCounter_;
    l[i] = l[i] * (1.0f - mix_) + holdL_ * mix_;
    r[i] = r[i] * (1.0f - mix_) + holdR_ * mix_;
  }
}

// --- Limiter ---------------------------------------------------------------
void Limiter::init(float sampleRate) {
  sampleRate_ = sampleRate;
  reset();
  setThreshold(0.95f);
  setRelease(0.2f);
}
void Limiter::setThreshold(float t) { threshold_ = math::clamp(t, 0.3f, 1.0f); }
void Limiter::setRelease(float s) {
  const float t = math::clamp(s, 0.01f, 2.0f) * sampleRate_;
  releaseCoef_ = std::exp(-1.0f / t);
}

void Limiter::process(float* l, float* r, int n) {
  const float invThr = 1.0f / threshold_;
  for (int i = 0; i < n; ++i) {
    const float peak = std::fmax(std::fabs(l[i]), std::fabs(r[i]));
    env_ = (peak > env_) ? peak : env_ * releaseCoef_ + peak * (1.0f - releaseCoef_);
    float gain = 1.0f;
    if (env_ > threshold_) gain = threshold_ / env_;
    // Soft-knee safety clip: |out| stays strictly below threshold.
    float outL = math::fastTanh(l[i] * gain * invThr * 1.05f) * threshold_;
    float outR = math::fastTanh(r[i] * gain * invThr * 1.05f) * threshold_;
    l[i] = math::clamp(outL, -threshold_, threshold_);
    r[i] = math::clamp(outR, -threshold_, threshold_);
  }
}

// --- ReverbFx (Freeverb-style) ---------------------------------------------
void ReverbFx::init(float sampleRate) {
  sampleRate_ = sampleRate > 0.0f ? sampleRate : static_cast<float>(kSampleRate);
  reset();
  updateParams();
}

void ReverbFx::reset() {
  for (int c = 0; c < 2; ++c) {
    for (int k = 0; k < kCombs; ++k) {
      combIdx_[c][k] = 0;
      combFilt_[c][k] = 0.0f;
      for (int i = 0; i < kCombMax; ++i) combBuf_[c][k][i] = 0.0f;
    }
    for (int a = 0; a < kAllpasses; ++a) {
      apIdx_[c][a] = 0;
      for (int i = 0; i < kApMax; ++i) apBuf_[c][a][i] = 0.0f;
    }
  }
}

void ReverbFx::updateParams() {
  size_ = math::clamp(size_, 0.0f, 1.0f);
  damping_ = math::clamp(damping_, 0.0f, 1.0f);
  feedback_ = 0.70f + 0.28f * size_;
  dampCoef_ = 0.15f + 0.65f * damping_;
  static const int kCombBase[kCombs] = {1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617};
  static const int kApBase[kAllpasses] = {556, 441, 341, 225};
  const float scale = sampleRate_ / 44100.0f;
  for (int c = 0; c < 2; ++c) {
    for (int k = 0; k < kCombs; ++k) {
      int len = static_cast<int>(static_cast<float>(kCombBase[k]) * scale) + c * 23;
      combLen_[c][k] = math::clampInt(len, 32, kCombMax - 1);
    }
    for (int a = 0; a < kAllpasses; ++a) {
      int len = static_cast<int>(static_cast<float>(kApBase[a]) * scale) + c * 23;
      apLen_[c][a] = math::clampInt(len, 16, kApMax - 1);
    }
  }
}

void ReverbFx::setMix(float mix) { mix_ = math::clamp(mix, 0.0f, 1.0f); }
void ReverbFx::setSize(float size) { size_ = math::clamp(size, 0.0f, 1.0f); updateParams(); }
void ReverbFx::setDamping(float damp) { damping_ = math::clamp(damp, 0.0f, 1.0f); updateParams(); }

void ReverbFx::process(float* l, float* r, int n) {
  if (mix_ <= 0.0005f) return;  // dry only, bit-exact
  for (int i = 0; i < n; ++i) {
    const float dryL = l[i], dryR = r[i];
    const float in = (dryL + dryR) * 0.5f * 0.03f;
    float wet[2] = {0.0f, 0.0f};
    for (int c = 0; c < 2; ++c) {
      float sum = 0.0f;
      for (int k = 0; k < kCombs; ++k) {
        const int idx = combIdx_[c][k];
        const float out = combBuf_[c][k][idx];
        combFilt_[c][k] = out * (1.0f - dampCoef_) + combFilt_[c][k] * dampCoef_;
        combBuf_[c][k][idx] = in + combFilt_[c][k] * feedback_;
        combIdx_[c][k] = idx + 1 >= combLen_[c][k] ? 0 : idx + 1;
        sum += out;
      }
      for (int a = 0; a < kAllpasses; ++a) {
        const int idx = apIdx_[c][a];
        const float bufOut = apBuf_[c][a][idx];
        const float out = -sum + bufOut;
        apBuf_[c][a][idx] = sum + bufOut * 0.5f;
        apIdx_[c][a] = idx + 1 >= apLen_[c][a] ? 0 : idx + 1;
        sum = out;
      }
      wet[c] = sum * 0.5f;
    }
    l[i] = dryL * (1.0f - mix_) + wet[0] * mix_;
    r[i] = dryR * (1.0f - mix_) + wet[1] * mix_;
  }
}

// --- CompressorFx (stereo-linked peak compressor) --------------------------
void CompressorFx::init(float sampleRate) {
  sampleRate_ = sampleRate > 0.0f ? sampleRate : static_cast<float>(kSampleRate);
  reset();
  updateCoefs();
}

void CompressorFx::reset() {
  env_ = 0.0f;
  gain_ = 1.0f;
  gainReductionDb_ = 0.0f;
}

void CompressorFx::updateCoefs() {
  attackMs_ = math::clamp(attackMs_, 0.1f, 200.0f);
  releaseMs_ = math::clamp(releaseMs_, 5.0f, 2000.0f);
  ratio_ = math::clamp(ratio_, 1.0f, 20.0f);
  thresholdDb_ = math::clamp(thresholdDb_, -60.0f, 0.0f);
  attackCoef_ = std::exp(-1.0f / (attackMs_ * 0.001f * sampleRate_));
  releaseCoef_ = std::exp(-1.0f / (releaseMs_ * 0.001f * sampleRate_));
  makeup_ = std::pow(10.0f, makeupDb_ / 20.0f);
}

void CompressorFx::setThresholdDb(float db) { thresholdDb_ = db; updateCoefs(); }
void CompressorFx::setRatio(float ratio) { ratio_ = ratio; updateCoefs(); }
void CompressorFx::setAttackMs(float ms) { attackMs_ = ms; updateCoefs(); }
void CompressorFx::setReleaseMs(float ms) { releaseMs_ = ms; updateCoefs(); }
void CompressorFx::setMakeupDb(float db) { makeupDb_ = db; updateCoefs(); }

void CompressorFx::process(float* l, float* r, int n) {
  for (int i = 0; i < n; ++i) {
    const float peak = std::fmax(std::fabs(l[i]), std::fabs(r[i]));
    const float coef = peak > env_ ? attackCoef_ : releaseCoef_;
    env_ = coef * env_ + (1.0f - coef) * peak;
    const float envDb = 20.0f * std::log10(std::fmax(env_, 1e-9f));
    const float over = envDb - thresholdDb_;
    float grDb = 0.0f;
    if (over > 0.0f) grDb = -over * (1.0f - 1.0f / ratio_);
    const float target = std::pow(10.0f, grDb / 20.0f);
    const float gcoef = target < gain_ ? attackCoef_ : releaseCoef_;
    gain_ = gcoef * gain_ + (1.0f - gcoef) * target;
    gainReductionDb_ = 20.0f * std::log10(std::fmax(gain_, 1e-9f));
    l[i] *= gain_ * makeup_;
    r[i] *= gain_ * makeup_;
  }
}

// --- Dither ----------------------------------------------------------------

float Dither::tick() {
  rng_ ^= rng_ << 13;
  rng_ ^= rng_ >> 17;
  rng_ ^= rng_ << 5;
  const float a = static_cast<float>(static_cast<int32_t>(rng_)) * (1.0f / 2147483648.0f);
  rng_ ^= rng_ << 13;
  rng_ ^= rng_ >> 17;
  rng_ ^= rng_ << 5;
  const float b = static_cast<float>(static_cast<int32_t>(rng_)) * (1.0f / 2147483648.0f);
  return (a - b) * (1.0f / 32768.0f);
}

int16_t Dither::toPcm16(float x) {
  const float v = math::clamp(x + tick(), -1.0f, 1.0f);
  const float scaled = v * 32767.0f;
  const int32_t rounded = static_cast<int32_t>(scaled >= 0.0f ? scaled + 0.5f : scaled - 0.5f);
  return static_cast<int16_t>(math::clampInt(rounded, -32768, 32767));
}

}  // namespace bukifon
