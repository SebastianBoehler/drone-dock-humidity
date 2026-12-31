#pragma once
#include <stdint.h>

// Both inputs are in 1/20 of a percentage point. The median of six
// DHT22 readings can fall halfway between two tenths.
struct Features { int16_t excess, change; };
struct FloatModel { float a, b, cut; };
struct SmallModel { int8_t a, b; int16_t cut; };
extern const FloatModel original;
extern const SmallModel firstPass, compact;
extern const int16_t trendCut;

static_assert(sizeof(FloatModel) == 12 && sizeof(SmallModel) == 4);

bool predictFloat(Features f);
inline bool predictFixed(Features f, const SmallModel& m) {
  const int32_t score = int32_t(f.excess) * m.a + int32_t(f.change) * m.b;
  return score >= m.cut;
}
bool predictInt(Features f);
bool predictTrend(Features f);
