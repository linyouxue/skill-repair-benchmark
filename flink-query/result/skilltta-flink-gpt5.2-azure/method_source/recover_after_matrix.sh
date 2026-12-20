#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
pid=$1
while test "$(ps -p "$pid" -o comm= 2>/dev/null)" = python3 &&
      test "$(ps -p "$pid" -o stat= 2>/dev/null | cut -c1)" != Z; do
    sleep 45
done
if ! grep -qx 'All twelve measurement slots attempted. Review before adoption.' audit/matrix.log; then
    echo 'Primary queue ended early. See audit/matrix.log.'
    exit 1
fi
python3 -u method_source/run_flink_matrix.py --recover
python3 method_source/summarize_flink.py
