// Independently enumerate feasible inputs and run the actual firmware predictors.
#include "monitor/predict.h"
#include <cassert>
#include <cstdio>

struct Sample { int16_t x, y; uint8_t label, expected; };
#include "monitor/vectors.h"

int main() {
  static_assert(sizeof(test) / sizeof(Sample) == 880);
  for (const Sample& row : test) {
    Features f{row.x, row.y};
    int mask = predictFloat(f) | (predictInt(f) << 1) | (predictTrend(f) << 2);
    assert(mask == row.expected);
  }
  int total = 0, before = 0, after = 0;
  for (int x = -2000; x <= 2000; ++x) {
    for (int y = -2000; y <= 2000; y += 2) {
      // Smallest representable current reading giving nonnegative baseline and trigger.
      int current = (x > y ? x : y);
      current = current < 0 ? 0 : (current + 1) & ~1;
      int base = current - x, trigger = current - y;
      if (current > 2000 || base > 2000 || trigger > 2000 || trigger - base < 100) continue;
      Features f{int16_t(x), int16_t(y)};
      const bool fp = predictFloat(f);
      before += fp != predictFixed(f, firstPass);
      after += fp != predictInt(f);
      ++total;
    }
  }
  std::printf("pairs=%d initial_flips=%d revised_flips=%d\n", total, before, after);
  assert(total == 2805401 && before == 132 && after == 29);
}
