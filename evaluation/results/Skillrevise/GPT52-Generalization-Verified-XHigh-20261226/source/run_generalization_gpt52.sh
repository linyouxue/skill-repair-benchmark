#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
stage="${1:-prepare}"
task="${2:-all}"
export BENCHFLOW_OPENHANDS_RUNTIME_VOLUME=benchflow-openhands-runtime-v2-glibc231
export BENCHFLOW_FORCE_SANDBOX_LITELLM=1
export BENCHFLOW_SANDBOX_LITELLM_VENV=/opt/benchflow/openhands-runtime/litellm-venv
if [[ "$stage" != prepare && "$stage" != build ]]; then
  set -a
  source .env.unified.local
  set +a
  export OPENAI_API_KEY="${TATU_API_KEY:-${OPENAI_API_KEY:-}}"
  test -n "$OPENAI_API_KEY" || { echo 'Missing configured Tatu API key' >&2; exit 2; }
  export OPENAI_BASE_URL="${OPENAI_BASE_URL:-https://maas.tatucloud.com/v1}"
  export BENCHFLOW_PROVIDER_BASE_URL="$OPENAI_BASE_URL"
  export SKILL_REVISE_REVISION_LLM_PROVIDER=openai
  export SKILL_REVISE_REVISION_LLM_MODEL=gpt-5.2
  export SKILL_REVISE_REVISION_LLM_BASE_URL="$OPENAI_BASE_URL"
  export SKILL_REVISE_REVISION_LLM_API_KEY="$OPENAI_API_KEY"
  export SKILL_REVISE_REVISION_LLM_MAX_TOKENS=8192
  export SKILL_REVISE_REVISION_LLM_EFFORT=''
  export SKILL_REVISE_REVISION_LLM_THINKING=''
  unset SKILL_HARNESS_REVISION_LLM_THINKING SKILL_HARNESS_REVISION_LLM_EFFORT
  export SKILL_REVISE_REVISION_LLM_HTTP_TIMEOUT=1200
  export SKILL_REVISE_REVISION_LLM_HTTP_RETRY_ATTEMPTS=1
  export SKILL_REVISE_LLM_COMMAND_ATTEMPTS=1
  export SKILL_REVISE_BYPASS_PROXY=1
  export BENCHMARK_MODEL=vllm/gpt-5.2
  unset BENCHMARK_REASONING_EFFORT
  bash scripts/bootstrap_unified_openhands_runtime_cache.sh
  bash scripts/patch_unified_egress_firewall_cap.sh
fi
unset SKILL_REVISE_JPG_DIAGNOSIS_PACKAGE SKILL_REVISE_JPG_EVIDENCE_ROOT SKILL_REVISE_JPG_RESUME_REQUESTS
unset BENCHMARK_EXECUTOR_VERIFIER_HTTP_PROXY BENCHMARK_EXECUTOR_VERIFIER_HTTPS_PROXY BENCHMARK_EXECUTOR_VERIFIER_ALL_PROXY
export BENCHMARK_EXECUTOR_VERIFIER_PROXY_MODE=off
export BENCHFLOW_OPENHANDS_RUNTIME_VOLUME=benchflow-openhands-runtime-v2-glibc231
export BENCHFLOW_FORCE_SANDBOX_LITELLM=1
export BENCHFLOW_SANDBOX_LITELLM_VENV=/opt/benchflow/openhands-runtime/litellm-venv
export PYTHONUNBUFFERED=1
.venv/bin/python scripts/generalization_gpt52.py "$stage" --task "$task"
