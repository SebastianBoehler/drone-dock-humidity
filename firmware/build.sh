#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
for variant in power replay demo fp32 int8 trend; do
  case "$variant" in
    replay) flags=-DMETHOD=0 ;;
    demo)   flags="-DMETHOD=0 -DDEMO" ;;
    fp32)   flags=-DMETHOD=1 ;;
    int8)   flags=-DMETHOD=2 ;;
    trend)  flags=-DMETHOD=3 ;;
    power)  flags="-DMETHOD=2 -DPOWER_TEST" ;;
  esac
  echo "$variant"
  arduino-cli compile --fqbn esp32:esp32:esp32 --build-path "$PWD/build/$variant" \
    --build-property "build.extra_flags=$flags" "$@" firmware/monitor
done
