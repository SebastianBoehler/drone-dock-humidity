"""Steady-state 3.3 V estimate from Wokwi timings with the quantized model.

Use the power build with the unchanged diagram at 21.9 C and 49.5% RH.
Each phase starts with a 5 s warm-up sleep, then records four complete
one-minute baseline cycles. Save each phase from its timing title through
the fourth timing row in original.txt and revised.txt. Run budget.py.
This measures steady polling. Startup, benchmark and event inference
are outside these windows. Wakes between sleep calls count as awake.

Elapsed time inside light sleep calls includes entry/exit. It approximates sleep.
Use 5 V sensor currents as a proxy at 3.3 V, assuming constant charge per read.
The two estimates vary CPU current only. Excludes startup, the measurement
dump, USB bridge, external flash, LEDs, pull-up and regulator losses.
"""

import csv
from itertools import pairwise
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
# Espressif ESP32 Series Datasheet v5.3 p.30, dual core 240 MHz, RF off
# https://documentation.espressif.com/esp32_datasheet_en.pdf#page=30
CPU_MA = (30, 68)
SLEEP_MA = 0.8
# Aosong AM2302 Technical Manual, table 2 and note 5. Use the specified
# 2-second average to estimate extra charge per conversion above idle.
# https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf#page=2
SENSOR_IDLE_MA = 0.015
SENSOR_CHARGE_MC = (0.600 - SENSOR_IDLE_MA) * 2
VOLTAGE = 3.3


def estimate(awake, sleep):
    period = mean(awake) + mean(sleep)
    duty = mean(awake) / period
    sensor = SENSOR_IDLE_MA + SENSOR_CHARGE_MC / period
    result = dict(
        period_s=period,
        frequency_hz=1 / period,
        awake_ms=mean(awake) * 1000,
        sleep_call_ms=mean(sleep) * 1000,
        duty_pct=100 * duty,
        sensor_ma=sensor,
    )
    for endpoint, cpu in zip(('low', 'high'), CPU_MA, strict=True):
        ma = cpu * duty + SLEEP_MA * (1 - duty) + sensor
        result.update(
            {
                f'{endpoint}_ma': ma,
                f'{endpoint}_mw': VOLTAGE * ma,
                f'{endpoint}_mj_per_cycle': VOLTAGE * ma * period,
            }
        )
    return result


def analyse(name):
    lines = (HERE / f'{name}.txt').read_text().splitlines()
    header = lines.index('awake_us,sleep_call_us')
    reads = lines[1:header]
    cycles = list(csv.reader(lines[header + 1 :]))
    assert len(cycles) == len(reads) == 4
    assert lines[0] == name.capitalize() + ' timing'
    for i, line in enumerate(reads, 1):
        assert line.endswith(f'timer=1 T=21.9 RH=49.5 baseline {i}/6')
    times = [int(line.split()[0].split('=')[1]) for line in reads]
    awake, sleep = zip(*[(int(a) / 1e6, int(b) / 1e6) for a, b in cycles], strict=True)
    intervals = [(b - a) / 1000 for a, b in pairwise(times)]
    assert all(0 < a < 1 and 59 < s < 61 for a, s in zip(awake, sleep, strict=True))
    assert all(
        abs(dt - a - s) < 0.01 for dt, a, s in zip(intervals, awake[:-1], sleep[:-1], strict=True)
    )
    return dict(
        schedule=name,
        samples=len(reads),
        sample_min_s=min(intervals),
        sample_max_s=max(intervals),
        **estimate(awake, sleep),
    )


if __name__ == '__main__':
    results = [analyse(k) for k in ('original', 'revised')]
    with (HERE / 'budget.csv').open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=results[0])
        writer.writeheader()
        for row in results:
            writer.writerow({k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()})
    for key in ('awake_ms', 'low_mw', 'high_mw', 'low_mj_per_cycle', 'high_mj_per_cycle'):
        print(f'{key} reduction {100 * (1 - results[1][key] / results[0][key]):.2f}%')
