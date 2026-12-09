#!/bin/bash
set -eu
while ! test -s audit/adapter-r018.exit; do sleep 20; done
test "$(cat audit/adapter-r018.exit)" != 0 || exit 0
test ! -s audit/campaign-aihubmix.exit || exit 0
while ! test -s audit/adapter-r019.exit; do sleep 20; done
test "$(cat audit/adapter-r019.exit)" = 1 || exit 0
python3 - <<'CHECK' || exit 0
from pathlib import Path
import json
root = Path("training/skilltta-adapter-r019/method_evidence/model_calls")
for call in ("repair-r1-file1", "repair-r1-file2"):
    receipts = sorted(root.glob(call + "/attempt-*/receipt.json"))
    assert any(json.loads(p.read_text())["finish_reason"] == "stop" for p in receipts)
receipts = sorted(root.glob("repair-r2-file1/attempt-*/receipt.json"))
assert len(receipts) == 3
assert all(json.loads(p.read_text())["finish_reason"] != "stop" for p in receipts)
CHECK
exec 9>audit/aihubmix-r020.lock
flock -n 9
test ! -e training/skilltta-adapter-r020
test ! -e audit/adapter-r020.exit
export WML_GPT52_ENV_FILE="${WML_GPT52_ENV_FILE:-../../private/skilltta-flink-azure.DhS4Il.env}"
code=0
python3 -u method_source/resume_aihubmix_diagnosis_r020.py \
  --method-source method_source/run_skilltta_controlled.py \
  --env "$WML_GPT52_ENV_FILE" \
  --retrieval-data method_source/BigCodeBench-v0.1.1.jsonl.gz \
  --task-prompt training/inputs/task_prompt.md \
  --failure-output training/inputs/records/acp_trajectory.jsonl \
  --allowed-feedback training/inputs/outputs/allowed_feedback.json \
  --execution-metadata training/inputs/index.json \
  --original-skills training/inputs/original_skills \
  --pdf-text training/inputs/original_pdf_text.json \
  --reuse-synthesis training/skilltta-adapter-r001/method_evidence/model_calls/synthesis-r0 \
  --reuse-diagnosis training/skilltta-adapter-r008/method_evidence/model_calls/diagnosis-r0 \
  --output training/skilltta-adapter-r020 >audit/adapter-r020.log 2>&1 || code=$?
printf '%s\n' "$code" >audit/adapter-r020.exit
test "$code" = 0 || exit "$code"
python3 -u method_source/campaign_aihubmix_r020.py >audit/campaign-aihubmix.log 2>&1 || code=$?
printf '%s\n' "$code" >audit/campaign-aihubmix.exit
exit "$code"
