#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${1:-}" == "--wait-for-data" ]]; then
  for ((i=0; i<720; i++)); do
    [[ -s data/generalization-set3-59fe5695/DOWNLOAD_MANIFEST.json ]] && break
    sleep 10
  done
  [[ -s data/generalization-set3-59fe5695/DOWNLOAD_MANIFEST.json ]] || { echo 'Git export did not complete; no paid runs started' >&2; exit 2; }
fi
.venv/bin/python - <<'PY'
from pathlib import Path
import subprocess
shell=Path("scripts/run_generalization_gpt52.sh")
source=shell.read_text()
entry='.venv/bin/python scripts/generalization_gpt52.py "$stage" --task "$task"'
assert source.count(entry)==1
subprocess.run(["bash","-c",source.replace(entry,
    'export NO_PROXY="${NO_PROXY:+$NO_PROXY,}maas.tatucloud.com"\n'
    'export no_proxy="$NO_PROXY"\n'
    'export PR130_UPSTREAM_PROXY="${SKILLREVISE_GENERALIZATION_PROXY:-http://host.docker.internal:18743}"\n'
    "export SKILL_REVISE_REVISION_LLM_EFFORT=xhigh\n"
    "export SKILL_REVISE_REVISION_LLM_MAX_TOKENS=32768\n"
    ".venv/bin/python scripts/run_generalization_set3.py"),
    str(shell),"test","all"],check=True)
PY
