#!/bin/sh
set -eu
cd "$(dirname "$0")"
python -B training/collect.py
python -B training/train.py
python -B training/export.py
python -B training/check.py
python -B evaluation/power/budget.py
mkdir -p build
c++ -O2 -std=c++17 -ffp-contract=off -Ifirmware evaluation/check_grid.cpp \
  firmware/monitor/predict.cpp firmware/monitor/parameters.cpp -o build/check_grid
build/check_grid
