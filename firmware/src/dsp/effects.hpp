// SPDX-License-Identifier: GPL-3.0-or-later
// Global stereo FX: delay, chorus (re-used Ensemble), drive, bitcrush, reverb, compressor, limiter.
#pragma once

#include <cstdint>

#include "core/config.hpp"
#include "dsp/ensemble.hpp"

namespace bukifon {

class StereoDelay {
 public:
  void init(float sampleRate = static_cast<float>(kSampleRate));
  void reset();
  void setTime(float seconds);
  void setFeedback(float feedback);
  void setMix(float mix);
  void setPingPong(bool pingPong);
  void setDamping(float hz);
  void process(float* l, float* r, int n);
  float timeSamples() const { return timeSamples_; }

 private:
  float read(int channel, float delaySamples) const;
  float sampleRate_ = static_cast<float>(kSampleRate);
  float timeSamples_ = 12000.0f;
  float feedback_ = 0.35f;
  float mix_ = 0.25f;
  bool pingPong_ = false;
  float damp_ = 0.35f;
  int write_ = 0;
  int16_t buffer_[2][kDelayMaxSamples] = {};
  float dampState_[2] = {};
};

class DriveFx {
 public:
  void init();
  void reset() { lp_ = 0.0f; }
  void setAmount(float a);
  void setTone(float t);      // 0 dark .. 1 bright
  void setMix(float m);
  void process(float* l, float* r, int n);

 private:
  float amount_ = 0.1f;
  float tone_ = 0.6f;
  float mix_ = 1.0f;
  float lp_ = 0.0f;
};

class BitcrushFx {
 public:
  void init();
  void reset() { holdCounter_ = 0; holdL_ = holdR_ = 0.0f; }
  void setBits(float bits);       // 1..16
  void setRate(float rate);       // 0..1 -> decimation 1..64
  void setMix(float mix);
  void process(float* l, float* r, int n);

 private:
  int bits_ = 16;
  float rate_ = 0.0f;
  float mix_ = 0.0f;
  int holdCounter_ = 0;
  float holdL_ = 0.0f, holdR_ = 0.0f;
};


// Stereo Freeverb-style reverb (8 combs + 4 allpasses per channel).
// Dry signal is preserved; mix=0 is bit-exact pass-through.
class ReverbFx {
 public:
  void init(float sampleRate = static_cast<float>(kSampleRate));
  void reset();
  void setMix(float mix);          // 0..1
  void setSize(float size);        // 0..1 -> feedback
  void setDamping(float damp);     // 0..1
  void process(float* l, float* r, int n);

 private:
  static constexpr int kCombs = 8;
  static constexpr int kAllpasses = 4;
  static constexpr int kCombMax = 2048;
  static constexpr int kApMax = 1024;
  float sampleRate_ = static_cast<float>(kSampleRate);
  float mix_ = 0.0f, size_ = 0.5f, damping_ = 0.5f;
  float feedback_ = 0.82f, dampCoef_ = 0.4f;
  int combLen_[2][kCombs] = {};
  int apLen_[2][kAllpasses] = {};
  float combBuf_[2][kCombs][kCombMax] = {};
  float apBuf_[2][kAllpasses][kApMax] = {};
  float combFilt_[2][kCombs] = {};
  int combIdx_[2][kCombs] = {};
  int apIdx_[2][kAllpasses] = {};
  void updateParams();
};

// Stereo-linked feed-forward compressor (peak detector, soft-ish knee none).
// threshold=0 dB and ratio=1 are transparent. Shared gain for L/R.
class CompressorFx {
 public:
  void init(float sampleRate = static_cast<float>(kSampleRate));
  void reset();
  void setThresholdDb(float db);   // -60..0
  void setRatio(float ratio);      // 1..20
  void setAttackMs(float ms);
  void setReleaseMs(float ms);
  void setMakeupDb(float db);
  void process(float* l, float* r, int n);
  float gainReductionDb() const { return gainReductionDb_; }

 private:
  float sampleRate_ = static_cast<float>(kSampleRate);
  float thresholdDb_ = 0.0f, ratio_ = 4.0f, attackMs_ = 10.0f, releaseMs_ = 120.0f, makeupDb_ = 0.0f;
  float attackCoef_ = 0.0f, releaseCoef_ = 0.0f, makeup_ = 1.0f;
  float env_ = 0.0f, gain_ = 1.0f, gainReductionDb_ = 0.0f;
  void updateCoefs();
};

class Limiter {
 public:
  void init(float sampleRate = static_cast<float>(kSampleRate));
  void reset() { env_ = 0.0f; }
  void setThreshold(float t);   // 0.3..1
  void setRelease(float s);
  void process(float* l, float* r, int n);

 private:
  float sampleRate_ = static_cast<float>(kSampleRate);
  float threshold_ = 0.95f;
  float releaseCoef_ = 0.001f;
  float env_ = 0.0f;
};

// TPDF dither for the 16-bit PCM5102A output.
class Dither {
 public:
  void seed(uint32_t s) { rng_ = s ? s : 0x9E3779B9u; }
  float tick();
  int16_t toPcm16(float x);

 private:
  uint32_t rng_ = 0x9E3779B9u;
};

}  // namespace bukifon
