// BlastTag — каркас прошивки (Seeed XIAO nRF52840 Sense, ядро "Seeed nRF52 Boards", бібліотека Bluefruit)
// Статус: КАРКАС MVP. Логіка аналізу — у src/blast_detector.* (протестована на ПК),
// драйвери апаратної частини позначені TODO і доробляються на етапі прототипу.
//
// Схема живлення/сну:
//  - п'єзо-диск -> компаратор LPCOMP (A0) — будить МК за мікросекунди фронту хвилі;
//  - SAADC безперервно пише швидкий канал тиску MPXH6400A (A1) у кільцевий буфер через EasyDMA,
//    тому є 20 мс «до події» (pre-trigger) і 80 мс після;
//  - вбудований IMU XIAO Sense (LSM6DS3TR-C, ±16 g) пише прискорення у FIFO (1660 Гц), зчитуємо після тригера;
//  - атмосферний тиск = середнє MPXH6400A за 50 мс до фронту (окремий барометр не потрібен).

#include <Arduino.h>
#include <bluefruit.h>
#include <Wire.h>
#include "src/blast_detector.h"

// ---------------- піни (XIAO nRF52840)
constexpr uint8_t PIN_PIEZO   = A0;  // LPCOMP вхід
constexpr uint8_t PIN_PFAST   = A1;  // MPXH6400A через дільник 5 В -> 3.0 В
constexpr uint8_t PIN_BOOST_EN = D2; // TPS61023 EN (живлення MPXH6400A)
constexpr uint8_t PIN_MOTOR   = D3;
constexpr uint8_t PIN_BTN     = D6;
constexpr uint8_t PIN_ADXL_INT = D7;

constexpr float FS = 20000.0f;
constexpr size_t PRE = 400, POST = 1600, WIN = PRE + POST;   // 20 мс + 80 мс

blast::Config cfg;
volatile bool g_triggered = false;
float window_kpa[WIN];
uint8_t yellow_24h = 0;

// ---------------- BLE: сервіс подій (UUID власні)
BLEService     svc("6e4a0001-b1a5-4d1a-9e3b-7a6f00000001");
BLECharacteristic chEvent("6e4a0002-b1a5-4d1a-9e3b-7a6f00000001");   // notify: нова подія
BLECharacteristic chCfg("6e4a0003-b1a5-4d1a-9e3b-7a6f00000001");     // write: пороги, час
BLECharacteristic chLog("6e4a0004-b1a5-4d1a-9e3b-7a6f00000001");     // read: журнал з флеш

// ---------------- індикація
void showLevel(blast::Level lv) {
  // Вбудований RGB XIAO: LED_RED / LED_GREEN / LED_BLUE (активний 0). Через світловод у кришці.
  digitalWrite(LED_RED,   lv == blast::Level::Green);
  digitalWrite(LED_GREEN, lv == blast::Level::Red);
  if (lv != blast::Level::Green) {               // тактильний сигнал у шумі бою
    for (int i = 0; i < (lv == blast::Level::Red ? 3 : 1); ++i) {
      digitalWrite(PIN_MOTOR, HIGH); delay(250); digitalWrite(PIN_MOTOR, LOW); delay(150);
    }
  }
}

// ---------------- апаратні заглушки (TODO на етапі прототипу)
void saadcStartRingBuffer() { /* TODO: nrfx_saadc у continuous mode + TIMER->PPI @20 кГц, подвійний буфер */ }
void saadcFreezeWindow(float* out, size_t n) { /* TODO: скопіювати PRE до тригера і POST після, кПа */ }
void lpcompArmWake() { /* TODO: NRF_LPCOMP, REFSEL ~ 1/8 VDD, ANADETECT=UP, PPI на SAADC/таймстемп */ }
float imuReadPeakG() { /* TODO: зчитати FIFO LSM6DS3TR-C, повернути max |a| */ return 0.0f; }
float ambientKpaFromRing() { /* TODO: середнє кільцевого буфера MPXH до тригера */ return 101.3f; }
void flashAppend(const blast::Event& e) { /* TODO: QSPI 2 МБ, LittleFS, ~40 000 подій */ }

extern "C" void LPCOMP_COMP_IRQHandler() { g_triggered = true; /* скинути EVENTS_UP */ }

void setup() {
  pinMode(LED_RED, OUTPUT); pinMode(LED_GREEN, OUTPUT); pinMode(LED_BLUE, OUTPUT);
  pinMode(PIN_MOTOR, OUTPUT); pinMode(PIN_BOOST_EN, OUTPUT); pinMode(PIN_BTN, INPUT_PULLUP);
  digitalWrite(PIN_BOOST_EN, HIGH);
  Wire.begin();

  Bluefruit.begin();
  Bluefruit.setName("BlastTag");
  Bluefruit.setTxPower(-8);                       // низька помітність в ефірі
  svc.begin();
  chEvent.setProperties(CHR_PROPS_NOTIFY); chEvent.setFixedLen(sizeof(blast::Event)); chEvent.begin();
  chCfg.setProperties(CHR_PROPS_WRITE);   chCfg.setFixedLen(sizeof(blast::Config));  chCfg.begin();
  chLog.setProperties(CHR_PROPS_READ);    chLog.setMaxLen(244);                       chLog.begin();
  // Реклама BLE вмикається лише кнопкою (2 с) — щоб пристрій не «світився» постійно
  saadcStartRingBuffer();
  lpcompArmWake();
  showLevel(blast::Level::Green);
}

void loop() {
  if (g_triggered) {
    g_triggered = false;
    delay(80);                                   // дочекатися POST-частини вікна
    saadcFreezeWindow(window_kpa, WIN);
    float g = imuReadPeakG();
    blast::Event e = blast::analyze(cfg, window_kpa, WIN, PRE, g, /*t_unix*/ 0);
    e.ambient_kpa = ambientKpaFromRing();
    e.level = blast::classify(cfg, e.peak_kpa, g, yellow_24h);
    if (e.level == blast::Level::Yellow) ++yellow_24h;
    flashAppend(e);
    showLevel(e.level);
    if (Bluefruit.connected()) chEvent.notify(&e, sizeof(e));
    lpcompArmWake();
  }
  if (digitalRead(PIN_BTN) == LOW) {
    uint32_t t0 = millis();
    while (digitalRead(PIN_BTN) == LOW && millis() - t0 < 2500) delay(10);
    if (millis() - t0 >= 2000) { Bluefruit.Advertising.start(60); }  // 60 с для підключення телефону
    // коротке натискання — показати поточний рівень (блимання світловода)
  }
  __WFE();                                        // сон до наступної події
}
