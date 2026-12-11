#include "blast_detector.h"

namespace blast {

Level classify(const Config& cfg, float peak_kpa, float peak_g, uint8_t yellow_count_24h) {
  if (peak_kpa >= cfg.red_kpa || peak_g >= cfg.red_g) return Level::Red;
  if (peak_kpa >= cfg.yellow_kpa || peak_g >= cfg.yellow_g) {
    return (yellow_count_24h + 1 >= cfg.cumulative_yellow_to_red) ? Level::Red : Level::Yellow;
  }
  return Level::Green;
}

Event analyze(const Config& cfg, const float* p, size_t n, size_t baseline_n, float peak_g, uint32_t t_unix) {
  Event e{};
  e.t_unix = t_unix;
  e.peak_g = peak_g;

  // 1) База: середнє до тригера (атмосферний тиск у місці події)
  double base = 0;
  for (size_t i = 0; i < baseline_n; ++i) base += p[i];
  base /= (baseline_n ? baseline_n : 1);
  e.ambient_kpa = (float)base;

  const float dt = 1.0f / cfg.fs_hz;
  const float k = cfg.tau_s / dt;

  // 2) Корекція інерції сенсора першого порядку: x = y + tau * dy/dt
  //    Похідна береться від ковзного середнього по 3 відліках (0.15 мс), щоб не підсилювати шум АЦП.
  //    Етап 2 (після події, ~5 мс обчислень): підгонка моделі Фрідлендера методом Гаусса–Ньютона — див. sim/.
  auto ys = [&](size_t i) -> float {
    if (i == 0 || i + 1 >= n) return p[i];
    return (p[i - 1] + p[i] + p[i + 1]) / 3.0f;
  };
  float peak_raw = 0, peak_corr = 0;
  float impulse = 0;  // кПа*с
  size_t pos_start = 0, pos_end = 0;
  bool in_pos = false, done = false;
  for (size_t i = baseline_n; i < n; ++i) {
    float y = ys(i) - (float)base;
    float dy = (i + 1 < n && i >= 1) ? (ys(i + 1) - ys(i - 1)) * 0.5f : 0.0f;
    float x = y + k * dy;
    if (y > peak_raw) peak_raw = y;
    if (x > peak_corr) peak_corr = x;
    if (!done) {
      if (!in_pos && x > cfg.trigger_kpa) { in_pos = true; pos_start = i; }
      if (in_pos) {
        if (x <= 0.0f) { in_pos = false; done = true; pos_end = i; }
        else impulse += x * dt;
      }
    }
  }
  if (in_pos) pos_end = n;
  e.peak_raw_kpa = peak_raw;
  e.peak_kpa = peak_corr;
  e.impulse_kpa_ms = impulse * 1000.0f;
  e.duration_ms = (pos_end > pos_start) ? (pos_end - pos_start) * dt * 1000.0f : 0.0f;
  e.level = classify(cfg, e.peak_kpa, peak_g, 0);
  return e;
}

}  // namespace blast
