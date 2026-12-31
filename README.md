# Will the humidity in my drone dock stay up?

The ESP32 polls a DHT22 once a minute and sleeps between readings. A rise of at least five relative humidity percentage points above the median of the previous six readings starts an event. Two minutes later a logistic regression predicts whether the rise will last. It counts as persistent if at least two of the readings at minutes 7, 8 and 9 reach that same threshold. A failed read discards the window.

The sensor data came from a cold room. The board and the two manual slider tests ran in Wokwi.

[Read the five-page report](report/DRONE-DOCK-HUMIDITY-REPORT.pdf) · [Reproduce the results](#reproduce-the-results) · [Run the ESP32 in Wokwi](#run-the-esp32-in-wokwi)

| Project component | Files |
| --- | --- |
| Sensor and firmware | [ESP32 sketch](firmware/monitor/monitor.ino) · [Wokwi circuit](firmware/monitor/diagram.json) |
| Training | [Data preparation](training/collect.py) · [Training](training/train.py) · [Quantisation](training/quantize.py) |
| On-device inference | [Model parameters](models/models.json) · [ESP32 constants](firmware/monitor/parameters.cpp) · [Prediction code](firmware/monitor/predict.cpp) |
| Evaluation | [Test metrics](evaluation/metrics.csv) · [Wokwi replay](evaluation/esp32-serial.txt) · [Build sizes](evaluation/build.txt) · [Power estimates](evaluation/power/budget.csv) |

## Data

[Raw.zip](data/Raw.zip) is the original archive from E. Henrichs, F. Stoll and C. Krupitzer (2025), [Temperature and Humidity Time Series of Cold Storage Room Monitoring, v1](https://doi.org/10.5281/zenodo.15130001), University of Hohenheim, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The windows, labels, models and figures are derived here. The archive is unchanged.

I used the experiment log's Begin and End times, 2 September 2024 at 09:45 through 11 September at 11:22. The nine sensors recorded every five seconds. I took the reading on each full minute. There is no interpolation. I split all sensors at the same midnights before extracting non-overlapping 16-reading windows per sensor. Sensors in the same room can see the same event.

| September 2024 | Use | Clear | Persistent | Total |
| --- | --- | ---: | ---: | ---: |
| 2–5 | Training | 287 | 541 | 828 |
| 6–8 | Cutoff selection | 431 | 466 | 897 |
| 9–11 | Test | 329 | 551 | 880 |

[Sampling counts](evaluation/sampling.csv) also show what happens when each step is 5 seconds or 5 minutes. This changes the forecast horizon. Only the one-minute windows enter training and evaluation. Figure 1 uses SENSOR04 at 02:38 and SENSOR06 at 05:46 on 10 September.

## Reproduce the results

Run from the repository root with Python 3.12, a POSIX shell and a C++17 compiler.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
sh reproduce.sh
```

This verifies the archive, extracts the readings, trains the models and exports [ESP32 parameters](firmware/monitor/parameters.cpp) and test vectors. It checks all 880 test decisions in C++, checks the recorded [Wokwi replay](evaluation/esp32-serial.txt), and recalculates [estimated power](evaluation/power/budget.csv) from the timing logs. It does not launch Wokwi.

| Method | Correct on test | Parameter bytes | Wokwi µs per call |
| --- | ---: | ---: | ---: |
| FP32 | 726/880 | 12 | 2.841 |
| INT8 weights, 16-bit cutoff | 726/880 | 4 | 2.773 |
| Trend rule | 725/880 | 2 | 2.225 |

Across 2,805,401 feasible inputs, the C++ check counts 132 differences from FP32 with the first scale and 29 with the revised scale. This comparison uses no outcome labels.

## Run the ESP32 in Wokwi

Use Arduino CLI 1.6.1 with the ESP32 DevKit v1 and DHT22 on GPIO 15.

```sh
index=https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core update-index --additional-urls "$index"
arduino-cli core install esp32:esp32@3.1.1 --additional-urls "$index"
arduino-cli lib install 'DHT sensor library for ESPx@1.19.0'
sh firmware/build.sh
```

On Apple Silicon with Intel-only ctags, unpack [Arduino’s ARM64 ctags](https://downloads.arduino.cc/tools/ctags/ctags-5.8-arduino12-darwin_arm64.tar.gz) in the repository’s `build/` directory and run `sh firmware/build.sh --build-property "runtime.tools.ctags.path=$PWD/build/darwin_arm64"` instead.

Open [Uri Shaked’s circuit](https://wokwi.com/projects/322410731508073042) and replace the diagram with [diagram.json](firmware/monitor/diagram.json) (240 MHz). Press F1 in the editor, choose **Upload Firmware and Start Simulation** and select `build/<variant>/monitor.ino.merged.bin`. Serial runs at 115200 baud.

- **replay** checks all 880 held-out feature pairs against the Python decisions. Expect three rows with `mismatch=0`. Divide each timing column’s median over nine batches by 22,000 for µs per call, including loop overhead. Live one-minute sampling follows.
- **fp32**, **int8**, **trend** each run one method at the full minute interval. Compare their flash and static RAM in the [Arduino CLI output](evaluation/build.txt). Paths embedded by the compiler can affect exact flash sizes.
- **demo** repeats the replay and then reads the live sensor every five seconds. Each step represents one minute (12×). Only the demonstration runs faster. For PERSIST, start at 49.5% for six samples and hold 60% for ten. For CLEAR, repeat the baseline, set 71.5% once, 60% twice and 49.5% seven times. Check the forecasts at model minute 2 and the outcomes at minute 9.
- **power** compares two one-minute schedules. Leave the sliders untouched for about 8 minutes 15 seconds. Follow [budget.py](evaluation/power/budget.py) to save the two phases. Power is estimated from datasheet currents and simulator timing. No physical current was measured.

To refresh the recorded benchmark, save the build output in `evaluation/build.txt` and the replay lines from `test fp32` through the live banner in `evaluation/esp32-serial.txt`. After replacing both power logs, run `sh reproduce.sh` again.
