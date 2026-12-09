#!/bin/bash
set -eu
while ! test -s audit/adapter-r006.exit; do sleep 15; done
test "$(cat audit/adapter-r006.exit)" != 0 || exit 0
exec 9>audit/aihubmix-r007.lock
flock -n 9
test ! -e training/skilltta-adapter-r007
test ! -e audit/adapter-r007.exit
export WML_GPT52_ENV_FILE="${WML_GPT52_ENV_FILE:-../../private/skilltta-flink-azure.DhS4Il.env}"
code=0
python3 -u method_source/resume_aihubmix_diagnosis_r007.py \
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
  --output training/skilltta-adapter-r007 >audit/adapter-r007.log 2>&1 || code=$?
printf '%s\n' "$code" >audit/adapter-r007.exit
test "$code" = 0 || exit "$code"
python3 -u method_source/campaign_aihubmix_r007.py >audit/campaign-aihubmix.log 2>&1 || code=$?
printf '%s\n' "$code" >audit/campaign-aihubmix.exit
exit "$code"
