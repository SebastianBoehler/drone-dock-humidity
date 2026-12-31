#pragma once
#include <esp_timer.h>
#include "predict.h"

struct Sample { int16_t x, y; uint8_t label, expected; };
#include "vectors.h"

using Predictor = bool (*)(Features);
const Predictor functions[] = {predictFloat, predictInt, predictTrend};
const char* names[] = {"fp32", "int8", "trend"};

template<size_t N>
void replay(const char* set, const Sample (&rows)[N]) {
  for (int j = 0; j < 3; j++) {
    int fp = 0, fn = 0, mismatch = 0;
    for (auto r : rows) {
      bool p = functions[j]({r.x, r.y});
      fp += p && !r.label;
      fn += !p && r.label;
      mismatch += p != ((r.expected >> j) & 1);
    }
    Serial.printf("%s %s n=%u fp=%d fn=%d mismatch=%d\n", set, names[j], N, fp, fn, mismatch);
  }
}

// Include identical input loads, indirect calls and result accumulation for all methods.
volatile unsigned consumed;
__attribute__((noinline)) int64_t timedBatch(Predictor predict) {
  unsigned hits = 0;
  int64_t start = esp_timer_get_time();
  for (int i = 0; i < 25; ++i) {
    for (const Sample& r : test) hits += predict({r.x, r.y});
  }
  int64_t elapsed = esp_timer_get_time() - start;
  consumed = hits;
  return elapsed;
}

void benchmark() {
  replay("test", test);
  static_assert(sizeof(test) / sizeof(Sample) == 880);
  Serial.println("22000 calls per batch, microseconds, fp32 int8 trend");
  Serial.flush();
  int64_t times[9][3];
  for (int i = -1; i < 9; i++) {
    for (int k = 0; k < 3; k++) {
      int j = (i + 1 + k) % 3;
      int64_t us = timedBatch(functions[j]);
      if (i >= 0) times[i][j] = us;
    }
  }
  for (auto& t : times) Serial.printf("%lld %lld %lld\n", t[0], t[1], t[2]);
}
