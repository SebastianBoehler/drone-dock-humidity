"""Check the cold-room windows, exported decisions and Wokwi benchmark."""

import csv
import json
import re
from collections import Counter
from datetime import datetime, timedelta
from statistics import median

import numpy as np
from collect import DATA, END, EVAL, FEATURES, MODEL, START, sensors
from export import read
from train import select


def check_windows(events):
    raw = read(DATA / 'readings.csv')
    assert len(raw) == 16 * len(events)
    assert len({r['id'] for r in events}) == len(events)
    assert Counter(r['split'] for r in events) == {'train': 828, 'valid': 897, 'test': 880}
    dates = (START, datetime(2024, 9, 6), datetime(2024, 9, 9), END + timedelta(seconds=5))
    spans = dict(zip(('train', 'valid', 'test'), zip(dates, dates[1:]), strict=True))
    for sensor, data in sensors():
        previous = START
        for i, row in enumerate(events):
            if row['sensor'] != sensor:
                continue
            start = datetime.fromisoformat(row['trigger']) - timedelta(minutes=6)
            lo, hi = spans[row['split']]
            assert start.second == 0 and lo <= start and start + timedelta(minutes=15) < hi
            assert start >= previous
            previous = start + timedelta(minutes=16)
            lines = raw[i * 16 : i * 16 + 16]
            assert all(r['id'] == row['id'] and r['split'] == row['split'] for r in lines)
            assert [int(r['step']) for r in lines] == list(range(-6, 10))
            index = int((start - START).total_seconds()) // 5
            w = data[index : index + 16 * 12 : 12]
            samples = [[float(r['rh_pct']), float(r['temp_c'])] for r in lines]
            np.testing.assert_array_equal(w / 10, samples)
            rh, temp = w.T
            base = int(2 * median(rh[:6]))
            assert (
                min(rh) >= 0 and rh[6] * 2 >= base + 100 and base / 20 == float(row['baseline_rh'])
            )
            expected = [
                rh[8] / 10,
                (rh[8] * 2 - base) / 20,
                (rh[8] - rh[6]) / 10,
                temp[8] / 10,
                (temp[8] - temp[6]) / 10,
            ]
            assert expected == [float(row[k]) for k in FEATURES]
            assert int(2 * median(rh[-3:]) >= base + 100) == int(row['persistent'])


def check_predictions(events):
    fitted = json.loads(MODEL.read_text())
    valid = [r for r in events if r['split'] == 'valid']
    labels = np.array([r['persistent'] == '1' for r in valid])
    ticks = np.array(
        [round(20 * float(r['excess_pp'])) + round(20 * float(r['change_pp'])) for r in valid]
    )
    assert select(labels, ticks)[1] == fitted['trend_cut'] * 20
    test = {r['id']: r for r in events if r['split'] == 'test'}
    predictions = read(EVAL / 'predictions.csv')
    assert len(test) == len(predictions) == 880
    assert {r['id'] for r in predictions} == set(test)
    for result in predictions:
        row = test[result['id']]
        assert result['split'] == 'test' and result['persistent'] == row['persistent']
        for name, model in fitted['models'].items():
            x = [float(row[k]) for k in model['inputs']]
            score = np.dot(x, model['weights']) + model['bias']
            assert int(score >= model['decision_logit']) == int(result[name])
    return predictions


def check_replay(predictions):
    lines = (EVAL / 'esp32-serial.txt').read_text().splitlines()
    start = lines.index('22000 calls per batch, microseconds, fp32 int8 trend') + 1
    timings = [list(map(int, line.split())) for line in lines[start : start + 9]]
    assert len(timings) == 9
    builds = (EVAL / 'build.txt').read_text()
    n = len(predictions)
    positives = sum(int(r['persistent']) for r in predictions)
    with (EVAL / 'esp32.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                'method',
                'test_n',
                'false_alarms',
                'misses',
                'accuracy',
                'balanced_accuracy',
                'parameter_bytes',
                'arduino_flash_bytes',
                'static_ram_bytes',
                'median_us_per_call',
            ]
        )
        for name, size, times in zip(
            ('fp32', 'int8', 'trend'), (12, 4, 2), zip(*timings, strict=True), strict=True
        ):
            key = 'trend' if name == 'trend' else 'logistic_two'
            fp = sum(r[key] > r['persistent'] for r in predictions)
            fn = sum(r[key] < r['persistent'] for r in predictions)
            assert f'test {name} n={n} fp={fp} fn={fn} mismatch=0' in lines
            match = re.search(
                rf'^{name}\nSketch uses (\d+).*\nGlobal variables use (\d+)', builds, re.M
            )
            assert match
            accuracy = (n - fp - fn) / n
            ba = 1 - (fp / (n - positives) + fn / positives) / 2
            us = median(times) / 22000
            writer.writerow([name, n, fp, fn, accuracy, ba, size, *match.groups(), us])
            print(f'{name} {accuracy:.4%} {us:.4f} us/call')


if __name__ == '__main__':
    rows = read(DATA / 'events.csv')
    check_windows(rows)
    check_replay(check_predictions(rows))
