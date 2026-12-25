#!/usr/bin/env bash
set -euo pipefail
cd /home/eraser/skillrevise-handoff-experiments
set -a
source .env.unified.local
set +a
# Verified from the pinned Scala image: direct provider TLS returns401 (network
# healthy), whereas inherited localhost:7890 proxy is unreachable in sandbox.
# Agent web lockdown remains enabled; this only fixes trusted provider transport.
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
export OPENAI_API_KEY="${TATU_API_KEY:-${OPENAI_API_KEY:-}}"
test -n "$OPENAI_API_KEY"
export OPENAI_BASE_URL="${OPENAI_BASE_URL:-https://maas.tatucloud.com/v1}"
export SKILL_REVISE_REVISION_LLM_API_KEY="$OPENAI_API_KEY"
export SKILL_REVISE_REVISION_LLM_BASE_URL="$OPENAI_BASE_URL"
export SKILL_REVISE_REVISION_LLM_MAX_TOKENS=32
export SKILL_REVISE_REVISION_LLM_HTTP_TIMEOUT=120
export SKILL_REVISE_REVISION_LLM_HTTP_RETRY_ATTEMPTS=2
export SKILL_REVISE_LLM_COMMAND_ATTEMPTS=1
export SKILL_REVISE_BYPASS_PROXY=1
export BENCHMARK_EXECUTOR_VERIFIER_PROXY_MODE=off
export BENCHFLOW_OPENHANDS_RUNTIME_VOLUME=benchflow-openhands-runtime-v2-glibc231
export BENCHFLOW_FORCE_SANDBOX_LITELLM=1
export BENCHFLOW_SANDBOX_LITELLM_VENV=/opt/benchflow/openhands-runtime/litellm-venv
export PYTHONUNBUFFERED=1
unset SKILL_REVISE_JPG_DIAGNOSIS_PACKAGE SKILL_REVISE_JPG_EVIDENCE_ROOT SKILL_REVISE_JPG_RESUME_REQUESTS
unset BENCHMARK_EXECUTOR_VERIFIER_HTTP_PROXY BENCHMARK_EXECUTOR_VERIFIER_HTTPS_PROXY BENCHMARK_EXECUTOR_VERIFIER_ALL_PROXY
if [[ "${1:?model required}" == opus ]]; then
 export BENCHMARK_MODEL=tatu-anthropic/claude-opus-4-7
 export BENCHFLOW_PROVIDER_BASE_URL="${OPENAI_BASE_URL%/v1}"
 export SKILL_REVISE_REVISION_LLM_PROVIDER=anthropic
 export SKILL_REVISE_REVISION_LLM_MODEL=claude-opus-4-7
 export SKILL_REVISE_REVISION_LLM_EFFORT=high
 # Current native Opus backends may reject explicit thinking=disabled.
 # This is only the 32-token service probe; rollout parameters come from saved requests.
 unset SKILL_REVISE_REVISION_LLM_THINKING
 unset BENCHMARK_REASONING_EFFORT
else
 export BENCHMARK_MODEL=vllm/gpt-5.2
 export BENCHFLOW_PROVIDER_BASE_URL="$OPENAI_BASE_URL"
 export SKILL_REVISE_REVISION_LLM_PROVIDER=openai
 export SKILL_REVISE_REVISION_LLM_MODEL=gpt-5.2
 unset SKILL_REVISE_REVISION_LLM_EFFORT SKILL_REVISE_REVISION_LLM_THINKING BENCHMARK_REASONING_EFFORT
fi
printf 'Reply READY only.' | .venv/bin/python -m skillrevise.llm.command
if [[ "${2:-probe}" == probe ]]; then exit 0; fi
bash scripts/bootstrap_unified_openhands_runtime_cache.sh
bash scripts/patch_unified_egress_firewall_cap.sh
exec .venv/bin/python /mnt/d/project/skillrevise-handoff-experiments/scripts/notification_evidence_replay.py "${@:2}"
