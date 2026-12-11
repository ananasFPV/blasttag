// Тест ядра на ПК: синтетичні хвилі Фрідлендера через модель сенсора (1-й порядок, tau = 1 мс)
#include <cmath>
#include <cstdio>
#include <vector>
#include "../BlastTag/src/blast_detector.h"

static std::vector<float> make(float ps_kpa, float tpos_ms, float fs, float tau, size_t pre, size_t n) {
  std::vector<float> out(n);
  float y = 0, dt = 1.0f / fs;
  for (size_t i = 0; i < n; ++i) {
    float t = (float(i) - pre) * dt * 1000.0f;   // мс
    float x = (t < 0) ? 0 : ps_kpa * (1 - t / tpos_ms) * std::exp(-1.2f * t / tpos_ms);
    y += (x - y) * dt / (tau + dt);              // інерція сенсора
    out[i] = 100.0f + y + 0.05f * std::sin(i * 1.7f);  // атмосферний тиск + шум
  }
  return out;
}

int main() {
  blast::Config cfg;
  int fails = 0;
  struct C { float ps, tpos, g; blast::Level expect; } cases[] = {
    {10, 4.0, 5, blast::Level::Green}, {35, 3.0, 10, blast::Level::Yellow}, {90, 2.0, 20, blast::Level::Red},
    {15, 4.0, 16, blast::Level::Yellow},  // IMU ±16 g у насиченні -> жовтий
  };
  for (auto& c : cases) {
    auto w = make(c.ps, c.tpos, cfg.fs_hz, cfg.tau_s, 400, 2000);
    auto e = blast::analyze(cfg, w.data(), w.size(), 400, c.g, 0);
    float err = 100.0f * (e.peak_kpa - c.ps) / c.ps;
    bool ok = e.level == c.expect && std::fabs(err) < 12.0f;
    printf("Ps=%5.1f кПа t+=%.1f мс | сирий пік %5.1f, скоригований %5.1f (%+.1f%%), імпульс %.1f кПа·мс, рівень %d %s\n",
           c.ps, c.tpos, e.peak_raw_kpa, e.peak_kpa, err, e.impulse_kpa_ms, (int)e.level, ok ? "OK" : "FAIL");
    fails += !ok;
  }
  // накопичення: 3-тя жовта подія за добу -> червоний
  if (blast::classify(cfg, 30, 0, 2) != blast::Level::Red) { puts("cumulative FAIL"); ++fails; } else puts("накопичення 3×жовтий -> червоний OK");
  return fails;
}
