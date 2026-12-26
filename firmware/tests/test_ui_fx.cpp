// SPDX-License-Identifier: GPL-3.0-or-later
// FX page (v0.64.0, B-106 host): concept layout — colour/shape/amount first,
// exact digits only on the selected encoder; 8 FX params + 8 macros.
#include <cmath>
#include <cstdint>
#include <cstring>

#include "bukifon_ui_theme.h"
#include "sim/simulator.hpp"
#include "test_framework.hpp"
#include "ui/ui800.hpp"

using namespace bukifon;
using namespace bukifon::sim;

namespace {

uint64_t checksum(const ui::Framebuffer800& fb) {
  uint64_t hash = 1469598103934665603ull;
  for (int y = 0; y < fb.height(); y += 5) {
    for (int x = 0; x < fb.width(); x += 5) {
      hash ^= fb.at(x, y);
      hash *= 1099511628211ull;
    }
  }
  return hash;
}

int nonBlack(const ui::Framebuffer800& fb) {
  int count = 0;
  for (int y = 0; y < fb.height(); y += 3) {
    for (int x = 0; x < fb.width(); x += 3) count += fb.at(x, y) != 0 ? 1 : 0;
  }
  return count;
}

uint64_t render(const ui::UiSnapshot& snapshot) {
  ui::Framebuffer800 fb;
  ui::drawUi800(fb, snapshot);
  return checksum(fb);
}

}  // namespace

TEST(UiFxSnapshotFields) {
  ui::UiSnapshot snapshot;
  ui::uiSnapshotDemo(&snapshot, ui::Screen::Fx);
  CHECK(snapshot.screen == ui::Screen::Fx);
  CHECK(std::strcmp(snapshot.page, "FX") == 0);
  CHECK(static_cast<int>(ui::Screen::Fx) == 7);           // 8th tab, after MIC
  CHECK(static_cast<int>(ui::Screen::kNumScreens) == 8);
  CHECK(std::strcmp(snapshot.selectedLabel, "FX") == 0);
  CHECK(std::strcmp(snapshot.params[0].label, "REVERB") == 0);
  CHECK(std::strcmp(snapshot.params[1].label, "SIZE") == 0);
  CHECK(std::strcmp(snapshot.params[2].label, "DELAY") == 0);
  CHECK(std::strcmp(snapshot.params[3].label, "TIME") == 0);
  CHECK(std::strcmp(snapshot.params[4].label, "FEEDBACK") == 0);
  CHECK(std::strcmp(snapshot.params[5].label, "DRIVE") == 0);
  CHECK(std::strcmp(snapshot.params[6].label, "COMP") == 0);
  CHECK(std::strcmp(snapshot.params[7].label, "RATIO") == 0);
  CHECK(std::strcmp(snapshot.hints[0], "REV") == 0);
  CHECK(std::strcmp(snapshot.hints[7], "RATIO") == 0);
  INFO("FX snapshot: 8 params А–З + 8 macros, page FX, 8th tab");
}

TEST(UiFxRendersAllThemes) {
  uint64_t hashes[4] = {};
  for (int theme = 0; theme < 4; ++theme) {
    CHECK(bukifon_ui_theme_set(bukifon_ui_theme_name(theme)));
    ui::Framebuffer800 fb;
    ui::UiSnapshot snapshot;
    ui::uiSnapshotDemo(&snapshot, ui::Screen::Fx);
    ui::drawUi800(fb, snapshot);
    CHECK(nonBlack(fb) > 2000);
    hashes[theme] = checksum(fb);
  }
  CHECK(hashes[0] != hashes[1]);
  CHECK(hashes[2] != hashes[3]);
  bukifon_ui_theme_set("Night");
  INFO("FX page renders in all 4 themes");
}

TEST(UiFxDigitsOnlyOnSelected) {
  ui::UiSnapshot base;
  ui::uiSnapshotDemo(&base, ui::Screen::Fx);
  base.selectedEncoder = 0;  // encoder А selected → its value visible
  const uint64_t before = render(base);
  ui::UiSnapshot changed = base;
  std::snprintf(changed.params[2].value, sizeof(changed.params[2].value), "%s", "999ms");
  CHECK(render(changed) == before);  // non-selected exact value is hidden
  changed.selectedEncoder = 2;      // select encoder В → value appears
  CHECK(render(changed) != before);
  INFO("FX digits: hidden for non-selected encoders, shown on the selected one");
}

TEST(UiFxSimulatorLiveParams) {
  Simulator sim;
  sim.init();
  sim.buildDemoPattern();
  sim.setGlobalParam(FxReverbMix, 0.73f);
  sim.setGlobalParam(FxCompRatio, 9.0f);
  sim.setGlobalParam(FxCompThr, -30.0f);
  const ui::UiSnapshot snapshot = sim.snapshot(ui::Screen::Fx);
  CHECK(snapshot.screen == ui::Screen::Fx);
  CHECK(std::strcmp(snapshot.page, "FX") == 0);
  CHECK(std::fabs(snapshot.params[0].norm - 0.73f) < 0.01f);  // reverb mix live
  CHECK(std::strcmp(snapshot.params[0].value, "73%") == 0);
  CHECK(snapshot.params[6].norm > 0.45f && snapshot.params[6].norm < 0.55f);  // thr −30 dB
  CHECK(std::strcmp(snapshot.params[7].value, "9:1") == 0);
  CHECK(snapshot.hints[0][0] != '\0');
  INFO("FX simulator: live globals → params: %s %s %s %s", snapshot.params[0].value,
       snapshot.params[3].value, snapshot.params[6].value, snapshot.params[7].value);
}
