#!/bin/bash
set -u
while ! test -s audit/adapter-r003.exit; do sleep 30; done
test "$(cat audit/adapter-r003.exit)" != 0 || exit 0
python3 - <<'PY' || exit 0
import json
from pathlib import Path
calls=Path('training/skilltta-adapter-r003/method_evidence/model_calls')
receipts=[json.loads(p.read_text()) for p in (calls/'diagnosis-r0').glob('attempt-*/receipt.json')]
raise SystemExit(not receipts or any(r['http_status'] not in {'000','500','502','503','504'} for r in receipts))
PY
python3 -u method_source/resume_projected_diagnosis.py --method-source method_source/run_skilltta_controlled.py --env "$WML_GPT52_ENV_FILE" --retrieval-data method_source/BigCodeBench-v0.1.1.jsonl.gz --task-prompt training/inputs/task_prompt.md --failure-output training/inputs/records/acp_trajectory.jsonl --allowed-feedback training/inputs/outputs/allowed_feedback.json --execution-metadata training/inputs/index.json --original-skills training/inputs/original_skills --pdf-text training/inputs/original_pdf_text.json --reuse-synthesis training/skilltta-adapter-r001/method_evidence/model_calls/synthesis-r0 --output training/skilltta-adapter-r004 >audit/adapter-r004.log 2>&1
code=$?
printf '%s\n' "$code" >audit/adapter-r004.exit
test "$code" = 0 || exit "$code"
python3 -u method_source/campaign_projected.py >audit/campaign-projected.log 2>&1
code=$?
printf '%s\n' "$code" >audit/campaign-projected.exit
exit "$code"
