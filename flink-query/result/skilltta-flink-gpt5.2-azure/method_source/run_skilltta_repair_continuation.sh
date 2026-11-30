#!/usr/bin/env bash
set -u

BASE=/home/ubuntu/experiments/controlled55
ROOT="$BASE/generalization/skilltta-flink-gpt52-20261125"
OUT="$ROOT/training/skilltta-adapter-r003"
LOG="$ROOT/audit/skilltta-adapter-r003.log"
test ! -e "$OUT" || { echo "continuation output already exists" >&2; exit 2; }
date -u +%Y-%m-%dT%H:%M:%SZ > "$ROOT/audit/skilltta-adapter-r003.started"

python3 -u "$ROOT/method_source/continue_skilltta_flink_repair.py" \
    --method-source "$ROOT/method_source/run_skilltta_controlled.py" \
    --runner-source "$ROOT/method_source/run_skilltta_flink.py" \
    --env "$BASE/private/opus47-wml.env" \
    --task-prompt "$ROOT/training/inputs/task_prompt.md" \
    --failure-output "$ROOT/training/inputs/actual-flink.txt" \
    --allowed-feedback "$ROOT/training/inputs/allowed_feedback.json" \
    --execution-metadata "$ROOT/training/inputs/execution_metadata.json" \
    --parent-attempt "$ROOT/training/skilltta-adapter-r002" \
    --output "$OUT" > "$LOG" 2>&1
status=$?
printf '%s\n' "$status" > "$ROOT/audit/skilltta-adapter-r003.exit_code"
date -u +%Y-%m-%dT%H:%M:%SZ > "$ROOT/audit/skilltta-adapter-r003.finished"
sha256sum "$LOG" > "$ROOT/audit/skilltta-adapter-r003.log.sha256"
exit "$status"
