"""Choose an int8 scale from the sensor resolution and fitted model alone."""

from math import ceil


def decision_edges(a, b, cut):
    # x = current - baseline, y = current - trigger, in 0.05 point units.
    # Trigger and current are multiples of 2. A six-sample median can be odd.
    # Trigger - baseline >= 100. At each y, feasible x is a contiguous interval.
    for y in range(-2000, 1901, 2):
        low = y + 100
        high = min(2000, 2000 + y)
        yield min(high + 1, max(low, ceil((cut - b * y) / a)))


def quantize(a, b, cut):
    assert a >= abs(b) and a > 0
    reference = tuple(decision_edges(a, b, cut))

    def candidate(peak):
        scale = a / peak
        params = tuple(round(v / scale) for v in (a, b, cut))
        assert abs(params[2]) < 32768
        # Both classifiers increase monotonically with x. The distance between
        # their first positive x values counts every changed decision in this row.
        flips = sum(abs(i - j) for i, j in zip(reference, decision_edges(*params), strict=True))
        return flips, params

    # Prefer the largest peak in a tie. No examples or outcomes enter this search.
    options = [candidate(i) for i in range(127, 0, -1)]
    best = min(options, key=lambda row: row[0])
    print('PTQ (flips, coefficients):', options[0], '->', best)
    return options[0][1], best[1]
