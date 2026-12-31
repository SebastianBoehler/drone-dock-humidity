"""One-minute DHT22 windows from Henrichs et al., doi:10.5281/zenodo.15130001."""

import csv
import hashlib
from datetime import datetime, timedelta
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
EVAL = ROOT / 'evaluation'
MODEL = ROOT / 'models' / 'models.json'
FEATURES = ['current_rh', 'excess_pp', 'change_pp', 'temp_c', 'change_c']
# Experiment Begin and End from experiment_actions.csv, in logger time.
START = datetime(2024, 9, 2, 9, 45)
END = datetime(2024, 9, 11, 11, 22)
FIRST = int((START - datetime(2024, 9, 1)).total_seconds()) // 5
N = int((END - START).total_seconds()) // 5 + 1
SPLITS = ('train', 'valid', 'test')
CUTS = [(day - 1) * 17280 - FIRST for day in (6, 9)]
SHA256 = '3590d19a2002cb473061af9ffbffacd7036e962b0f79b86d237590a74f0ec324'


def sensors():
    archive = DATA / 'Raw.zip'
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError('Expected the original Raw.zip from Zenodo record 15130001')
    with ZipFile(archive) as z:
        for index in range(1, 10):
            name = f'SENSOR{index:02}'
            with TextIOWrapper(z.open(name + '.CSV')) as stream:
                yield name, timeline(stream)


def timeline(stream):
    # Both channels are tenths. A negative RH marks a missing reading.
    data = np.full((N, 2), -1, dtype=np.int16)
    for date, clock, temp, rh in csv.reader(stream, delimiter=';'):
        if date == 'Date':
            continue
        h, m, s = map(int, clock.split(':'))
        assert date.endswith('.09.2024') and s % 5 == 0
        i = (int(date[:2]) - 1) * 17280 + h * 720 + m * 12 + s // 5 - FIRST
        if 0 <= i < N:
            assert data[i, 0] == -1 and 0 <= float(rh) <= 100 and -40 <= float(temp) <= 80
            data[i] = round(float(rh) * 10), round(float(temp) * 10)
    return data


def windows(series):
    # Non-overlapping per sensor. Take the median in 0.05 point ticks, like the ESP32.
    w = sliding_window_view(series[:, 0], 16)
    mid = np.partition(w[:, :6], (2, 3), axis=1)
    baseline = mid[:, 2] + mid[:, 3]
    eligible = (w.min(axis=1) >= 0) & (2 * w[:, 6] >= baseline + 100)
    next_start = 0
    for i in np.flatnonzero(eligible):
        if i >= next_start:
            yield int(i), int(baseline[i]), int(sum(2 * w[i, 13:] >= baseline[i] + 100) >= 2)
            next_start = i + 16


def collect():
    records = []
    counts = np.zeros((3, 3, 2), dtype=int)
    with (DATA / 'readings.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['id', 'split', 'step', 'rh_pct', 'temp_c'])
        for sensor, data in sensors():
            for j, part in enumerate(np.split(data, CUTS)):
                # Align to the clock before taking every 1st, 12th or 60th reading.
                start = [0, *CUTS][j]
                for k, stride in enumerate((1, 12, 60)):
                    series = part[::stride]
                    for i, base, label in windows(series):
                        counts[k, j, label] += 1
                        if stride != 12:
                            continue
                        stamp = START + timedelta(seconds=5 * (start + (i + 6) * stride))
                        key = f'{sensor}-{stamp:%Y%m%d-%H%M}'
                        window = series[i : i + 16]
                        rh, temp = window[8]
                        features = [
                            rh / 10,
                            (2 * rh - base) / 20,
                            (rh - window[6, 0]) / 10,
                            temp / 10,
                            (temp - window[6, 1]) / 10,
                        ]
                        records.append(
                            [key, SPLITS[j], stamp.isoformat(), sensor, base / 20, *features, label]
                        )
                        for step, (r, t) in enumerate(window, -6):
                            writer.writerow([key, SPLITS[j], step, r / 10, t / 10])
    with (DATA / 'events.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(
            ['id', 'split', 'trigger', 'sensor', 'baseline_rh', *FEATURES, 'persistent']
        )
        writer.writerows(records)
    with (EVAL / 'sampling.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(['seconds', 'split', 'clear', 'persist'])
        for seconds, parts in zip((5, 60, 300), counts, strict=True):
            for split, totals in zip(SPLITS, parts, strict=True):
                writer.writerow([seconds, split, *totals])


if __name__ == '__main__':
    collect()
