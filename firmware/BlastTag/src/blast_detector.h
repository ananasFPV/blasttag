// BlastTag — портативне ядро виявлення вибухової хвилі (без залежностей від заліза).
// Компілюється і на nRF52840 (Arduino), і на ПК для тестів:  g++ -std=c++17 test/test_detector.cpp BlastTag/src/blast_detector.cpp
#pragma once
#include <stdint.h>
#include <stddef.h>

namespace blast {

// Пороги (за замовчуванням). Жовтий = 4 psi — тимчасовий безпековий поріг МО США (серпень 2024).
// Червоний = 10 psi. Значення налаштовуються з телефону і МАЮТЬ бути погоджені з медиками.
struct Config {
  float fs_hz          = 20000.0f;  // частота дискретизації швидкого каналу тиску
  float tau_s          = 0.0010f;   // стала часу сенсора MPXH6400A (~1 мс), для корекції піку
  float trigger_kpa    = 3.0f;      // поріг старту події (надлишковий тиск)
  float yellow_kpa     = 27.6f;     // 4 psi
  float red_kpa        = 68.9f;     // 10 psi
  float yellow_g       = 15.0f;     // вбудований IMU XIAO Sense ±16 g: близько до межі = сильний удар
  float red_g          = 1000.0f;   // недосяжно для ±16 g: червоний рівень дає тільки тиск
  uint8_t cumulative_yellow_to_red = 3;  // 3 жовті події за 24 год -> червоний
};

enum class Level : uint8_t { Green = 0, Yellow = 1, Red = 2 };

struct Event {
  uint32_t t_unix;          // час події (синхронізується з телефоном)
  float    peak_kpa;        // піковий надлишковий тиск (скоригований)
  float    peak_raw_kpa;    // пік без корекції інерції сенсора
  float    impulse_kpa_ms;  // імпульс позитивної фази, кПа·мс
  float    duration_ms;     // тривалість позитивної фази
  float    peak_g;          // пікове прискорення (IMU XIAO Sense, ±16 g)
  float    ambient_kpa;     // атмосферний тиск до події (середнє MPXH перед фронтом)
  Level    level;
};

// Аналіз одного вікна семплів (кПа абсолютного тиску), pre-trigger частина містить базу.
// baseline_n — скільки перших семплів є «до події».
Event analyze(const Config& cfg, const float* p_kpa, size_t n, size_t baseline_n,
              float peak_g, uint32_t t_unix);

// Рівень з урахуванням накопичення за добу.
Level classify(const Config& cfg, float peak_kpa, float peak_g, uint8_t yellow_count_24h);

}  // namespace blast
