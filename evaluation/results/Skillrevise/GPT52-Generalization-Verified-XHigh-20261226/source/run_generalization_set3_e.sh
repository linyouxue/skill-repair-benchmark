#!/usr/bin/env bash
# Run the existing xhigh experiment on the E-drive Docker daemon and outputs.
set -euo pipefail
ROOT=/home/[user]/skillrevise-handoff-experiments
RUN="$ROOT/runs/generalization-set3-gpt52-xhigh"
WORK=/mnt/wsl/skillrevise-e-work
SOCKET=/mnt/wsl/skillrevise-e-docker/docker.sock

test -S "$SOCKET"
test -x "$WORK/bin/docker"
test -d "$WORK/run/video-silence-remover/train"
mountpoint -q "$RUN" || mount --bind "$WORK/run" "$RUN"
test "$(findmnt -n -o MAJ:MIN --target "$RUN")" = "$(findmnt -n -o MAJ:MIN --target "$WORK/run")"
test "$(stat -c '%i' "$RUN")" = "$(stat -c '%i' "$WORK/run")"
test -f "$RUN/video-silence-remover/train/infrastructure-attempt-20261223-1836/result.json"
printf 'E-drive run filesystem: '
findmnt -n -o SOURCE,TARGET --target "$RUN"
printf 'Existing evaluation receipts: '
find "$RUN" -name evaluation.json | wc -l
cd "$ROOT"
exec setpriv --reuid=1000 --regid=1000 --groups="1000,1001,$(stat -c '%g' "$SOCKET")" \
  env HOME=/home/eraser PATH="$WORK/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
  DOCKER_HOST="unix://$SOCKET" DOCKER_CONFIG="$WORK/docker-config" \
  TMPDIR="$WORK/tmp" XDG_CACHE_HOME="$WORK/tmp" PYTHONDONTWRITEBYTECODE=1 \
  SKILLREVISE_GENERALIZATION_PROXY=http://host.docker.internal:18744 \
  bash scripts/run_generalization_set3.sh
