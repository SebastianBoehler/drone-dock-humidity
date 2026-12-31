#include "predict.h"
bool predictFloat(Features f) {
  return f.excess * original.a + f.change * original.b >= original.cut;
}

bool predictInt(Features f) {
  return predictFixed(f, compact);
}

bool predictTrend(Features f) {
  return f.excess + f.change >= trendCut;
}
