#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/[user]/skillrevise-handoff-experiments
WORK=/mnt/wsl/skillrevise-e-work
SOCKET=/mnt/wsl/skillrevise-e-docker/docker.sock
cd "$ROOT"
if [[ ${1:-} != worker ]]; then
  test -S "$SOCKET"
  test -x "$WORK/bin/docker"
  test -d "$WORK/paper-xhigh-dd8d8921"
  exec setpriv --reuid=1000 --regid=1000 --groups="1000,1001,$(stat -c '%g' "$SOCKET")" \
    env HOME=/home/eraser PATH="$WORK/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
    DOCKER_HOST="unix://$SOCKET" DOCKER_CONFIG="$WORK/docker-config" TMPDIR="$WORK/tmp" \
    XDG_CACHE_HOME="$WORK/tmp" PYTHONDONTWRITEBYTECODE=1 \
    SKILLREVISE_GENERALIZATION_PROXY=http://host.docker.internal:18744 bash "$0" worker
fi
.venv/bin/python - <<'PY'
from pathlib import Path
import subprocess
shell=Path('scripts/run_generalization_gpt52.sh')
source=shell.read_text()
entry='.venv/bin/python scripts/generalization_gpt52.py "$stage" --task "$task"'
assert source.count(entry)==1
subprocess.run(['bash','-c',source.replace(entry,
  'export NO_PROXY="${NO_PROXY:+$NO_PROXY,}maas.tatucloud.com"\n'
  'export no_proxy="$NO_PROXY"\n'
  'export PR130_UPSTREAM_PROXY=http://host.docker.internal:18744\n'
  'export SKILL_REVISE_REVISION_LLM_EFFORT=xhigh\n'
  'export SKILL_REVISE_REVISION_LLM_MAX_TOKENS=32768\n'
  '.venv/bin/python /mnt/d/project/skillrevise-handoff-experiments/scripts/run_paper_updated_xhigh.py'),
  str(shell),'test','paper-anonymizer'],check=True)
PY
