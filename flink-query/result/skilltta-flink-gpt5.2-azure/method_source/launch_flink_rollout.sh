#!/usr/bin/env bash
set -u

BASE=/home/ubuntu/experiments/controlled55
ROOT="$BASE/generalization/skilltta-flink-gpt52-azure-20261128"
REPO="$BASE/generalization/skill-repair-benchmark"
SPLIT=${1:?pass a Flink split}
ROLLOUT_ID=${2:?pass a unique rollout ID}
case "$SPLIT" in
    repair|scale|stages|combined) ;;
    *) echo "invalid split" >&2; exit 2 ;;
esac
if [[ ! "$ROLLOUT_ID" =~ ^skilltta-flink-${SPLIT}-r[0-9]{3}$ ]]; then
    echo "invalid rollout ID" >&2
    exit 2
fi

TASK="$ROOT/tasks/$SPLIT/flink-query"
BUNDLE="$ROOT/frozen_skill/flink-query"
JOBS="$ROOT/rollouts/$SPLIT/jobs"
LOG="$ROOT/audit/rollout-$SPLIT-$ROLLOUT_ID.log"
test -s "$TASK/task.md" || { echo "task copy missing" >&2; exit 2; }
grep -q '  cpus: 2' "$TASK/task.md" || { echo "task copy is not configured for authorized 2 CPU run" >&2; exit 2; }
test -d "$BUNDLE" || { echo "frozen Skill bundle missing" >&2; exit 2; }
test ! -e "$JOBS/skilltta/$ROLLOUT_ID" || { echo "rollout already exists" >&2; exit 2; }

cd "$BASE"
: "${WML_GPT52_ENV_FILE:?Set the experiment credential file}"
export WML_GPT52_ENV_FILE
export BENCHFLOW_PROVIDER_BASE_URL="https://maas.tatucloud.com/deployer/coding_tatu/v1"
BENCHFLOW_PROVIDER_API_KEY=$(shared/.venv/bin/python -c 'import runpy; print(runpy.run_path("WML/method/run_all_evals.py")["load_key"]())')
export BENCHFLOW_PROVIDER_API_KEY
export OPENAI_API_KEY="$BENCHFLOW_PROVIDER_API_KEY"
export BENCHMARK_MODEL="vllm/gpt-5.2@AZUREOPENAI-default"
export BENCHMARK_REASONING_PROFILE="xhigh"
export PATH="$BASE/shared/cloud-bin:$BASE/WML/method/runtime-bin:$PATH"

# BenchmarkExecutor cleanup removes task images with `compose down --rmi all`.
# Restore the already accepted split image by immutable ID before each attempt.
IMAGE_ID=$(awk -F '[ =]' '/^image_id=/{print $2; exit}' "$ROOT/audit/image-$SPLIT.accepted.txt")
test -n "$IMAGE_ID" || { echo "accepted image ID missing" >&2; exit 2; }
docker tag "$IMAGE_ID" "$(sed -n 's/^  docker_image: //p' "$TASK/task.md" | tr -d '\r')"
test "$(docker image inspect "$(sed -n 's/^  docker_image: //p' "$TASK/task.md" | tr -d '\r')" --format '{{.Id}}')" = "$IMAGE_ID" || {
    echo "restored image tag does not match accepted image ID" >&2
    exit 2
}

export PYTHONPATH="$ROOT/runtime"
export SKILLTTA_REASONING_EFFORT="$BENCHMARK_REASONING_PROFILE"
export SKILLTTA_WIRE_AUDIT="$ROOT/audit/wire-$ROLLOUT_ID.jsonl"
export GIT_CONFIG_COUNT=1
export GIT_CONFIG_KEY_0="url.git://host.docker.internal:9418/extensions-git.insteadOf"
export GIT_CONFIG_VALUE_0="https://github.com/OpenHands/extensions"

date -u +%Y-%m-%dT%H:%M:%SZ > "$ROOT/audit/rollout-$SPLIT-$ROLLOUT_ID.started"
"$BASE/shared/.venv/bin/python" -u "$ROOT/method_source/run_flink_rollout.py" \
    --split "$SPLIT" \
    --rollout-id "$ROLLOUT_ID" \
    --tasks-root "$ROOT/tasks/$SPLIT" \
    --jobs-root "$JOBS" \
    --skill-bundle "$BUNDLE" > "$LOG" 2>&1
status=$?
printf '%s\n' "$status" > "$ROOT/audit/rollout-$SPLIT-$ROLLOUT_ID.exit_code"
date -u +%Y-%m-%dT%H:%M:%SZ > "$ROOT/audit/rollout-$SPLIT-$ROLLOUT_ID.finished"
sha256sum "$LOG" > "$ROOT/audit/rollout-$SPLIT-$ROLLOUT_ID.log.sha256"
exit "$status"
