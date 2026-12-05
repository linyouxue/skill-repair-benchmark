#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 -B "$here/score.py" --answers "${ANSWERS_DIR:-/opt/syzkaller/sys/linux}" --logs "${VERIFIER_LOGS:-/logs/verifier}"
