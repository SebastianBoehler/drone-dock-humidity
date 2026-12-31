#pragma once

// Keep the measurement log in RAM until all four baseline cycles have finished.
void powerTest() {
  struct Cycle { uint32_t awake, sleep; };
  Cycle samples[4];
  for (bool originalTiming : {true, false}) {
    count = 0;
    step = -1;
    Serial.println(originalTiming ? "Original timing" : "Revised timing");
    Serial.flush();
    ESP_ERROR_CHECK(esp_sleep_enable_timer_wakeup(5000000ULL));
    ESP_ERROR_CHECK(esp_light_sleep_start());
    uint32_t woke = micros();
    for (auto& sample : samples) {
      const uint32_t asleep = sampleAndSleep(woke, originalTiming);
      const uint32_t next = micros();
      sample = {next - woke - asleep, asleep};
      woke = next;
    }
    Serial.println("awake_us,sleep_call_us");
    for (auto s : samples) Serial.printf("%lu,%lu\n", s.awake, s.sleep);
  }
  Serial.println("Timing complete");
  Serial.flush();
  while (true) delay(1000);
}
