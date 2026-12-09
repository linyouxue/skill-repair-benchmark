#!/bin/bash
set -u
proof=audit/route.json
test -s "$proof" || exit 2
python3 -u method_source/run_skilltta_paper.py --method-source method_source/run_skilltta_controlled.py --env "$WML_GPT52_ENV_FILE" --retrieval-data method_source/BigCodeBench-v0.1.1.jsonl.gz --task-prompt training/inputs/task_prompt.md --failure-output training/inputs/records/acp_trajectory.jsonl --allowed-feedback training/inputs/outputs/allowed_feedback.json --execution-metadata training/inputs/index.json --original-skills training/inputs/original_skills --pdf-text training/inputs/original_pdf_text.json --output training/skilltta-adapter-r001 >audit/adapter-r001.log 2>&1
code=$?
printf '%s\n' "$code" >audit/adapter-r001.exit
test "$code" = 0 || exit "$code"
python3 -u method_source/campaign.py >audit/campaign.log 2>&1
code=$?
printf '%s\n' "$code" >audit/campaign.exit
exit "$code"
