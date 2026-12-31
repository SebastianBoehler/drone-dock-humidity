#include <Arduino.h>
#include <DHTesp.h>
#include <esp_sleep.h>
#include <algorithm>
#include "predict.h"

#ifndef METHOD
#define METHOD 0
#endif
#if METHOD == 0
#include "benchmark.h"
#endif

DHTesp sensor;
int16_t historyRH[6], referenceRH, triggerRH;
int count = 0, step = -1, elevated = 0;
uint32_t triggerMs;

const char* forecast(bool persistent) {
  return persistent ? "PERSIST" : "CLEAR";
}

void setup() {
  Serial.begin(115200);
  pinMode(15, INPUT_PULLUP);  // DHTesp writes the start level before setting output mode.
  sensor.setup(15, DHTesp::DHT22);
#if METHOD == 0
  benchmark();
#endif
#ifdef DEMO
  Serial.println("Drone dock | live DHT22 | DEMO 12x: 5 s per model minute");
#else
  Serial.println("Drone dock | live DHT22 | sampling every 60 s");
#endif
  delay(2100);
}

void decide(int16_t rh) {
  Features x = {int16_t(rh - referenceRH), int16_t(rh - triggerRH)};
#if METHOD == 0
  Serial.printf(" FP32 %s | PTQ %s", forecast(predictFloat(x)), forecast(predictInt(x)));
#elif METHOD == 1
  Serial.printf(" forecast=%s", forecast(predictFloat(x)));
#elif METHOD == 2
  Serial.printf(" forecast=%s", forecast(predictInt(x)));
#elif METHOD == 3
  Serial.printf(" forecast=%s", forecast(predictTrend(x)));
#else
#error Unknown prediction method
#endif
}

void observe(int16_t rh) {
  if (count < 6) {
    historyRH[count++] = rh;
    Serial.printf(" baseline %d/6", count);
    return;
  }
  if (step < 0) {
    int16_t sorted[6];
    std::copy_n(historyRH, 6, sorted);
    std::sort(sorted, sorted + 6);
    referenceRH = (sorted[2] + sorted[3]) / 2;
    if (rh < referenceRH + 100) {
      std::copy(historyRH + 1, historyRH + 6, historyRH);
      historyRH[5] = rh;
      Serial.print(" normal");
      return;
    }
    triggerRH = rh;
    triggerMs = millis();
    Serial.printf(" rise from %.2f", referenceRH / 20.0);
    elevated = 0;
  }
  ++step;
  Serial.printf(" +%.1fs", (millis() - triggerMs) / 1000.0);
#ifdef DEMO
  Serial.printf(" model=+%dmin", step);
#endif
  if (step == 2) decide(rh);
  if (step >= 7) elevated += rh >= referenceRH + 100;
  if (step == 9) {
    Serial.printf(" observed %s (%d/3 elevated)", forecast(elevated >= 2), elevated);
    step = -1;
    count = 0;
  }
}

uint32_t sampleAndSleep(uint32_t woke, bool originalTiming) {
#ifdef DEMO
  constexpr uint32_t period = 5000000;
#else
  constexpr uint32_t period = 60000000;
#endif
  const uint32_t settle = originalTiming ? 50000 : 10000;
  while (uint32_t(micros() - woke) < settle) delay(1);
  auto r = sensor.getTempAndHumidity();
  Serial.printf("ms=%lu timer=%d ", millis(), esp_sleep_get_wakeup_cause() == ESP_SLEEP_WAKEUP_TIMER);
  if (sensor.getStatus() != DHTesp::ERROR_NONE || !isfinite(r.humidity) ||
      !isfinite(r.temperature) || r.humidity < 0 || r.humidity > 100) {
    step = -1;
    count = 0;
    Serial.println("DHT_ERROR window discarded");
  } else {
    Serial.printf("T=%.1f RH=%.1f", r.temperature, r.humidity);
    observe(2 * lroundf(10 * r.humidity));
    Serial.println();
  }
  Serial.flush();
  const uint32_t work = micros() - woke;
  if (work >= period) {
    Serial.println("Sampling deadline missed");
    count = 0;
    step = -1;
    Serial.flush();
  }
  const uint32_t rest = originalTiming || work >= period ? period : period - work;
  // One 60 s light sleep triggered the interrupt watchdog in Wokwi.
  // Yield between short sleeps and count only time inside the sleep calls.
  uint32_t asleep = 0;
  const uint32_t begin = micros();
  for (;;) {
    const uint32_t elapsed = micros() - begin;
    if (elapsed >= rest) break;
    const uint32_t chunk = std::min<uint32_t>(5000000, rest - elapsed);
    ESP_ERROR_CHECK(esp_sleep_enable_timer_wakeup(chunk));
    const uint32_t start = micros();
    ESP_ERROR_CHECK(esp_light_sleep_start());
    asleep += micros() - start;
    if (chunk < 5000000 || micros() - begin >= rest) break;
    // A single RTOS tick between sleep calls was unreliable in the simulator.
    const uint32_t resumed = micros();
    while (uint32_t(micros() - resumed) < 10000) delay(1);
  }
  return asleep;
}

#ifdef POWER_TEST
#include "power_test.h"
void loop() { powerTest(); }
#else
void loop() { sampleAndSleep(micros(), false); }
#endif
