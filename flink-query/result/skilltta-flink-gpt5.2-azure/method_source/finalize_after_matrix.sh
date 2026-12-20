#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
for pid in "$@"; do
    while [[ -r "/proc/$pid/stat" ]] &&
          [[ "$(ps -p "$pid" -o stat= 2>/dev/null)" != Z* ]]; do
        sleep 45
    done
done
python3 method_source/finalize_flink.py
python3 method_source/summarize_flink.py
