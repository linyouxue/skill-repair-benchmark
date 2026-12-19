"""Fresh, score-independent xhigh repeat matrix; never reuses old test scores.

Training selection remains the disclosed historical high run. Native scoring,
agent/network policy, 60-iteration budget and native hardening are unchanged.
"""
from __future__ import annotations

import argparse
import asyncio
import fcntl
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skill-repair-benchmark/src"))
from adapters.common.executor_api import new_executor
from scripts.jpg_repair_runtime import write_json, safe_exception
from scripts.generalization_resources import ResourceRecorder, command, resource_gates_passed
from scripts.run_generalization_pipeline import configure_env as _base_configure_env, skill_hash
from scripts.patch_generalization_runtime import patch
from scripts.tatu_network import apply_tatu_proxy
from scripts.gpt52_gateway_timeout import apply_gpt52_gateway_timeout, TIMEOUT_SECONDS
from scripts.gpt52_gateway_connection_policy import install_gpt52_gateway_connection_policy
from scripts.gateway_log_retention_candidate import GatewayLogRetention, redact
from scripts.gpt52_frozen_agent_install import FrozenAgentInstall
from scripts.gpt52_prebody_injection_runtime_azure_candidate import PrebodyInjectionRuntime
from scripts.gpt52_azure_route_candidate import apply_gpt52_azure_route, BASE_URL as AZURE_BASE_URL

OLD = ROOT / "experiments/gpt52-generalization-20261211"
BATCH = ROOT / "experiments/gpt52-generalization-xhigh-20261219"
SOURCE = ROOT / "generalization-source"
PYTHON = ROOT / "skill-repair-benchmark/.venv/bin/python"
TASKS = {"reserves-at-risk-calc": ("group_01", "group_02", "group_03"),
         "flink-query": ("scale", "stages", "combined")}
_FROZEN_AGENT_INSTALL = None
SOURCE_FILES = {
    "controller_sha256": Path(__file__).resolve().relative_to(ROOT).as_posix(),
    "backend_route_helper_sha256": "scripts/gpt52_azure_route_candidate.py",
    "resource_collector_sha256": "scripts/generalization_resources.py",
    "runtime_check_script_sha256": "scripts/check_generalization_xhigh_runtime.py",
    "network_helper_sha256": "scripts/tatu_network.py",
    "gateway_timeout_helper_sha256": "scripts/gpt52_gateway_timeout.py",
    "gateway_log_retention_helper_sha256": "scripts/gateway_log_retention_candidate.py",
    "gateway_connection_policy_helper_sha256": "scripts/gpt52_gateway_connection_policy.py",
}


def backend_route_contract():
    """Fixed requested route and truthful previously executed one-call identity."""
    return {
        "schema": "controlled-Azure-GPT52-formal-route-v1",
        "base_url": AZURE_BASE_URL, "requested_backend": "AZUREOPENAI-default",
        "requested_model": "ai360/gpt-5.2", "upstream_model": "gpt-5.2",
        "scope": "Future pending trials only; retained R1 historical deployer remains unknown",
        "route_helper_sha256": "62a755dc4fc53a903e314af8b9243dc2b1829ed166399c1d31e6dd8f0fe70256",
        "actual_diagnostic_directory": str(BATCH / "provider_probes/native-azure-single-d9163038b288"),
        "actual_result_sha256": "12698307118d53543b35eac1d568a21f6e20c5a68383bf3b92da44143e8fc5c5",
        "actual_execution_controller_sha256": "7b80246b99403aca570fec64036242a0281b1745f014ef481415957eedf7d5c4",
        "actual_execution_driver_sha256": "b751365ea36353a892a5f8f9de1767b8daccda39c07e822f09a447de9c8b8f19",
        "actual_execution_plan_sha256": "27a54b285a00b0871474729716d60b81611fa6be63a21227f5557edc3675b40c",
        "actual_profile_sha256": "904c685f9f04e9e9e866420b5d75410418c8542d9b3c518a20cd00376cf7ca33",
        "actual_profile": "single-native-Azure-forced-function-80k-v1",
        "actual_review_file": str(BATCH / "startup_checks/RECOVERY08_ACTUAL_SINGLE_AZURE_DIAGNOSTIC_INDEPENDENT_REVIEW.json"),
        "actual_review_sha256": "c81fef44896f06c262bdba562d6d327f05a8a6ee995e183d9c2c846ed6994462",
        "actual_source_ledger_file": str(BATCH / "startup_checks/RECOVERY08_ACTUAL_SINGLE_AZURE_DIAGNOSTIC_SOURCE_HASHES.json"),
        "actual_source_ledger_sha256": "97080e5f662a87bc7f65b09eee0ed560072ca3ba6058086ab17bc092fedc1583",
        "execution_controller_archive": str(BATCH / "startup_checks/attempt08-preparation/history/run_generalization_xhigh.py"),
        "execution_plan_archive": str(BATCH / "startup_checks/attempt08-preparation/history/plan.json"),
        "long_wait_reliability_or_fault_rootcause_proven": False,
        "formal_request_generation_budget_changed": False,
    }


def checked_public_file(path, within=ROOT):
    path = Path(path)
    assert path.is_absolute() and path.resolve().is_relative_to(Path(within).resolve())
    for node in (path, *path.parents):
        if node == ROOT.parent:
            break
        assert not node.is_symlink(), "Public evidence symlink forbidden"
    assert path.is_file()
    return path


def validate_backend_route(plan):
    expected = backend_route_contract()
    assert plan.get("provider_route") == expected, "Controlled backend metadata changed before credentials"
    assert plan["backend_route_helper_sha256"] == expected["route_helper_sha256"]
    reviewfile = checked_public_file(expected["actual_review_file"], BATCH / "startup_checks")
    ledgerfile = checked_public_file(expected["actual_source_ledger_file"], BATCH / "startup_checks")
    assert sha(reviewfile) == expected["actual_review_sha256"] and sha(ledgerfile) == expected["actual_source_ledger_sha256"]
    review = json.loads(reviewfile.read_text())
    assert review["terminal_evidence_review_passed"] is True and review["controlled_route_functional_diagnostic_passed"] is True
    assert review["blocking_findings"] == [] and review["profile_sha256"] == expected["actual_profile_sha256"]
    assert review["source_ledger_sha256"] == expected["actual_source_ledger_sha256"]
    ledger = json.loads(ledgerfile.read_text())
    for relative, digest in ledger["source_files_sha256"].items():
        source = checked_public_file(ROOT / relative)
        assert sha(source) == digest, "Actual Azure diagnostic original changed"
    for relative, digest in ledger["approved_source_sha256"].items():
        source = (Path(expected["execution_controller_archive"]) if relative == "scripts/run_generalization_xhigh.py" else ROOT / relative)
        assert sha(checked_public_file(source)) == digest, "Actual diagnostic execution source changed"
    assert sha(checked_public_file(expected["execution_controller_archive"])) == expected["actual_execution_controller_sha256"]
    assert sha(checked_public_file(expected["execution_plan_archive"])) == expected["actual_execution_plan_sha256"]
    resultfile = checked_public_file(Path(expected["actual_diagnostic_directory"]) / "RESULT.json", BATCH / "provider_probes")
    assert sha(resultfile) == expected["actual_result_sha256"]
    result = json.loads(resultfile.read_text())
    for key in ("passed", "front_protocol_gate", "native_protocol_gate", "native_function_gate",
                "native_front_function_identity_matches", "owned_proxy_exited", "gateway_logs_retained", "canonical_files_unchanged"):
        assert result[key] is True, "Actual single diagnostic acceptance changed"
    assert result["frontend_requests_submitted"] == result["native_provider_exchanges"] == 1
    assert result["native_response_model"] == "gpt-5.2-2025-12-11"
    assert result["upstream_connection_gate"]["actual_client_connection_lifecycle_observed"] is True
    assert result["upstream_connection_gate"]["sdk_requests"] == result["upstream_connection_gate"]["aiohttp_sends"] == 1
    assert result["recovery_terminal_gate"]["passed"] is True and result["recovery_terminal_gate"]["model_sends"] == 1
    assert result["execution_controller_sha256"] == expected["actual_execution_controller_sha256"]
    assert result["execution_plan_sha256"] == expected["actual_execution_plan_sha256"]
    return expected


def validate_provider_compatibility(provider, plan):
    route = validate_backend_route(plan)
    assert provider.get("root_adopted") is True and provider.get("provider_profile") == route["actual_profile"]
    assert provider.get("controller_sha256") == route["actual_execution_controller_sha256"]
    assert provider.get("execution_driver_sha256") == route["actual_execution_driver_sha256"]
    assert provider.get("execution_plan_sha256") == route["actual_execution_plan_sha256"]
    assert provider.get("validation_controller_sha256") == plan["controller_sha256"] == sha(__file__)
    assert provider.get("validation_plan_sha256") == sha(BATCH / "plan.json")
    assert provider.get("backend_route") == route
    certificate = checked_public_file(provider["compatibility_certificate_file"], BATCH / "startup_checks")
    assert certificate == BATCH / "startup_checks/RECOVERY08_PROVIDER_COMPATIBILITY_CERTIFICATE.json"
    assert sha(certificate) == provider["compatibility_certificate_sha256"]
    certified = json.loads(certificate.read_text())
    assert certified["schema"] == "single-Azure-native-provider-compatibility-v1"
    assert certified["passed"] is True and certified["root_adopted"] is True and certified["real_model_requests"] == 0
    for key in ("validation_controller_sha256", "validation_plan_sha256", "execution_driver_sha256", "execution_plan_sha256"):
        assert certified[key] == provider[key]
    assert certified["execution_controller_sha256"] == provider["controller_sha256"]
    assert certified["backend_route"] == route
    assert certified["actual_result_sha256"] == route["actual_result_sha256"]
    assert certified["actual_review_sha256"] == route["actual_review_sha256"]
    assert certified["actual_source_ledger_sha256"] == route["actual_source_ledger_sha256"]
    assert provider.get("functional_reply_kind") == "one forced function call, not legacy two OK probes"
    return provider["compatibility_certificate_sha256"]


def formal_route_evidence(recovery, logger, plan):
    processes = [record.get("process") for record in logger.records.values()]
    assert len(processes) == 1 and processes[0] is not None
    installed = recovery.verify_installation(proxy_pid=processes[0].pid)
    assert installed["installation_identity_verified"] is True
    assert installed["child_source_sha256"] == plan["prebody_connection_recovery"]["child_helper_sha256"]
    assert installed["parent_source_sha256"] == plan["prebody_connection_recovery"]["parent_helper_sha256"]
    assert installed["actual_config_projection_sha256"] == recovery.expected["public_config_projection_sha256"]
    return {"passed": True, "actual_base_url": AZURE_BASE_URL, "requested_backend": "AZUREOPENAI-default",
            "actual_proxy_pid": processes[0].pid, "public_config_projection_sha256": installed["actual_config_projection_sha256"],
            "child_source_sha256": installed["child_source_sha256"], "parent_source_sha256": installed["parent_source_sha256"],
            "evidence_basis": "Actual PID/source-bound public projection enforces the exact Azure API base on all six deployments",
            "actual_backend_served_or_longwait_reliability_independently_proven": False}


def validate_infrastructure_plan(plan):
    for key, relative in SOURCE_FILES.items():
        assert plan[key] == sha(ROOT / relative), "Prepared infrastructure source changed"
    validate_backend_route(plan)
    frozen = plan["frozen_agent_install"]
    assert frozen["helper_sha256"] == sha(ROOT / "scripts/gpt52_frozen_agent_install.py")
    assert frozen["helper_sha256"] == "790e33e113c57e5cfd11f324116af1f1eb202fb0a3551d18170bba3619c35023"
    manifest = Path(frozen["manifest_path"])
    if not manifest.is_absolute():
        manifest = ROOT / manifest
    assert not manifest.is_symlink() and manifest.resolve() == (ROOT / "experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json").resolve()
    assert frozen["manifest_sha256"] == sha(manifest) == "94e77ea2451b915bc2d95ca215b197d300e3082df55f3f79330175008bfde74e"
    recovery = plan["prebody_connection_recovery"]
    assert recovery["child_helper_sha256"] == sha(ROOT / "scripts/gpt52_prebody_connect_retry_azure_candidate.py") == "2fa7c9069427a090982344c67e959c0156aaf6746bf15a8eed786e4f4bfcd838"
    assert recovery["parent_helper_sha256"] == sha(ROOT / "scripts/gpt52_prebody_injection_runtime_azure_candidate.py") == "c840501202c333b29211bc1c73e86e0edc51fe5776c6f03a00dbc02bbdb25c89"
    return manifest


def configure_env():
    global _FROZEN_AGENT_INSTALL
    planpath = BATCH / "plan.json"
    assert planpath.is_file(), "Prepared protocol required before credentials or model calls"
    prepared_plan = json.loads(planpath.read_text())
    assert prepared_plan["controller_sha256"] == sha(__file__), "Prepared protocol source changed before credential loading"
    manifest = validate_infrastructure_plan(prepared_plan)
    network = prepared_plan["network_environment"]
    assert isinstance(network, dict) and {"runtime_sha256", "host_proxy", "private_config_sha256"} <= network.keys()
    runtime_path = ROOT / ".local/tatu-network/runtime.json"
    assert sha(runtime_path) == network["runtime_sha256"], "Reviewed transport runtime changed"
    runtime = json.loads(runtime_path.read_text())
    assert runtime["proxy_url"] == network["host_proxy"]
    assert runtime["target_tls_verification_enabled"] is True
    assert sha(Path(runtime["private_directory"]) / "config.yaml") == network["private_config_sha256"]
    if _FROZEN_AGENT_INSTALL is None:
        candidate = FrozenAgentInstall(manifest)
        candidate.install()
        _FROZEN_AGENT_INSTALL = candidate
    else:
        assert _FROZEN_AGENT_INSTALL.manifest_path.resolve() == manifest.resolve()
        _FROZEN_AGENT_INSTALL.install()
    _base_configure_env()
    assert apply_gpt52_azure_route(approved=True, requested_model="ai360/gpt-5.2")["applied"] is True
    apply_tatu_proxy()
    apply_gpt52_gateway_timeout()
    install_gpt52_gateway_connection_policy()
    return network


def log_observer(out, purpose):
    plan = json.loads((BATCH / "plan.json").read_text())
    assert plan["gateway_log_retention_helper_sha256"] == sha(ROOT / "scripts/gateway_log_retention_candidate.py")
    from benchflow.providers import litellm_runtime
    return GatewayLogRetention(
        private_root=ROOT / ".local/gateway-log-vault" / BATCH.name / out.relative_to(BATCH),
        public_root=out / "gateway-logs", installation_purpose=purpose).install(litellm_runtime)


def connection_recovery_observer(out):
    plan = json.loads((BATCH / "plan.json").read_text())
    validate_infrastructure_plan(plan)
    from benchflow.providers import litellm_runtime
    return PrebodyInjectionRuntime(out,
        child_source=ROOT / "scripts/gpt52_prebody_connect_retry_azure_candidate.py",
        child_sha256=plan["prebody_connection_recovery"]["child_helper_sha256"],
        proxy_url=plan["network_environment"]["host_proxy"]).install(litellm_runtime)


def valid_gpt52_response_model(value):
    if value in {"gpt-5.2", "benchflow-ai360-gpt-5.2", "benchflow-ai360-gpt-5.2-responses-bridge"}:
        return True
    if not isinstance(value, str):
        return False
    try:
        return datetime.strptime(value, "gpt-5.2-%Y-%m-%d").strftime("gpt-5.2-%Y-%m-%d") == value
    except ValueError:
        return False


def native_callback_gate(exchanges):
    """Validate transport/provenance; finish reason, text and reward are unrestricted."""
    failures = []
    if not isinstance(exchanges, list) or not exchanges:
        return {"passed": False, "callbacks": 0, "failure_classes": ["missing_native_callbacks"]}
    for ordinal, exchange in enumerate(exchanges, 1):
        try:
            request = exchange["request"]["body"]
            response = exchange["response"]
            body = response["body"]
            assert response["status_code"] == 200, "provider_non200"
            assert not (exchange.get("error") or response.get("error") or body.get("error")), "provider_error"
            assert request.get("model") == exchange.get("metadata", {}).get("provider_model") == "gpt-5.2", "provider_model_mismatch"
            assert request.get("reasoning_effort") == "xhigh", "effort_mismatch"
            assert valid_gpt52_response_model(body.get("model")), "response_model_mismatch"
            usage = body.get("usage")
            assert isinstance(usage, dict), "missing_usage"
            fields = (("prompt_tokens", "completion_tokens", "total_tokens") if "prompt_tokens" in usage
                      else ("input_tokens", "output_tokens", "total_tokens"))
            assert all(type(usage.get(key)) is int and usage[key] >= 0 for key in fields) and usage["total_tokens"] > 0, "invalid_usage"
        except (AssertionError, KeyError, TypeError, AttributeError) as exc:
            reason = str(exc) if type(exc) is AssertionError else "malformed_callback"
            failures.append({"ordinal": ordinal, "class": reason})
    return {"passed": not failures, "callbacks": len(exchanges), "failures": failures,
            "failure_classes": sorted({entry["class"] for entry in failures})}


def validate_connection_events(events, *, proxy_pid, expected_model_sends):
    assert type(proxy_pid) is int and proxy_pid > 1
    assert type(expected_model_sends) is int and expected_model_sends > 0
    assert isinstance(events, list) and events
    groups = {}
    last_time = -math.inf
    for event in events:
        assert type(event.get("pid")) is int and event["pid"] == proxy_pid
        assert event.get("original_connect_budget_seconds") == 3600
        stamp = event.get("monotonic")
        assert type(stamp) in (int, float) and math.isfinite(stamp) and stamp >= last_time
        last_time = stamp
        ordinal = event.get("request_ordinal")
        assert type(ordinal) is int and ordinal > 0
        groups.setdefault(ordinal, []).append(event)
    assert sorted(groups) == list(range(1, expected_model_sends + 1))
    total_attempts = 0
    for entries in groups.values():
        cursor, attempt = 0, 1
        while True:
            assert attempt <= 3 and cursor+1 < len(entries)
            begin, outcome = entries[cursor:cursor+2]
            assert begin["event"] == "connect_begin" and type(begin["attempt"]) is int and begin["attempt"] == attempt
            assert type(outcome["attempt"]) is int and outcome["attempt"] == attempt
            total_attempts += 1
            cursor += 2
            if outcome["event"] == "connect_failed":
                assert isinstance(outcome.get("error_class"), str) and outcome["error_class"]
                attempt += 1
                continue
            assert outcome["event"] == "connect_returned"
            assert cursor == len(entries)-1
            sent = entries[cursor]
            assert sent["event"] == "model_send_entered" and type(sent["attempt"]) is int and sent["attempt"] == 0
            break
    return {"passed": True, "model_sends": len(groups), "connector_attempts": total_attempts,
            "per_connection_max_attempts": 3, "original_connect_budget_seconds": 3600}


def recovery_terminal_gate(recovery, logger, *, expected_model_sends):
    try:
        processes = [record.get("process") for record in logger.records.values()]
        assert len(processes) == 1 and processes[0] is not None
        pid = processes[0].pid
        installed = recovery.verify_installation(proxy_pid=pid)
        journal = recovery.evidence / "CONNECTION_ATTEMPTS.jsonl"
        events = [json.loads(line) for line in journal.read_text().splitlines()]
        result = validate_connection_events(events, proxy_pid=pid, expected_model_sends=expected_model_sends)
        return {**result, "installation": installed, "journal_sha256": sha(journal), "failure_classes": []}
    except (Exception,):
        return {"passed": False, "failure_classes": ["prebody_recovery_terminal_evidence_invalid"]}


def frozen_install_terminal_gate(out, plan):
    try:
        paths = list(out.glob("jobs/skillopt/*/agent/FROZEN_AGENT_INSTALL.json"))
        assert len(paths) == 1
        report = json.loads(paths[0].read_text())
        manifest = Path(plan["frozen_agent_install"]["manifest_path"])
        if not manifest.is_absolute():
            manifest = ROOT / manifest
        expected = json.loads(manifest.read_text())
        assert report.get("passed") is True and report["actual_packages"] == 171
        assert report["actual_versions"] == expected["expected_versions"]
        assert report["manifest_sha256"] == plan["frozen_agent_install"]["manifest_sha256"]
        assert report["helper_sha256"] == plan["frozen_agent_install"]["helper_sha256"]
        assert not report["missing"] and not report["extra"] and not report["changed"]
        return {"passed": True, "evidence_sha256": sha(paths[0]), "actual_packages": 171, "failure_classes": []}
    except Exception:
        return {"passed": False, "failure_classes": ["frozen_agent_install_terminal_evidence_invalid"]}


def assert_execution_approval(task, plan):
    validate_infrastructure_plan(plan)
    provider_path = BATCH / "PROVIDER_PREFLIGHT.json"
    provider = json.loads(provider_path.read_text())
    assert provider.get("passed") is True and provider.get("functional_reply_gate") is True
    assert provider.get("actual_trajectory_gate") is True and provider.get("gateway_logs_retained") is True
    certificate_sha256 = validate_provider_compatibility(provider, plan)
    assert provider["network_environment"] == plan["network_environment"]
    review = json.loads((BATCH / f"AGENT_PREFLIGHT_{task}.json").read_text())
    assert review.get("requirements_reviewed") and (review.get("ready") or review.get("ready_for_formal_execution"))
    assert review["reviewed_plan_sha256"] == sha(BATCH / "plan.json")
    assert review["reviewed_frozen_agent_install"] == plan["frozen_agent_install"]
    assert review["reviewed_prebody_connection_recovery"] == plan["prebody_connection_recovery"]
    assert provider.get("prebody_recovery_gate", {}).get("passed") is True
    assert review["reviewed_backend_route"] == plan["provider_route"]
    assert review["reviewed_provider_compatibility_certificate_sha256"] == certificate_sha256
    assert review["reviewed_actual_provider_review_sha256"] == plan["provider_route"]["actual_review_sha256"]
    for key in ("controller_sha256", "resource_collector_sha256", "runtime_check_script_sha256",
                "network_helper_sha256", "gateway_timeout_helper_sha256", "gateway_log_retention_helper_sha256",
                "gateway_connection_policy_helper_sha256", "backend_route_helper_sha256"):
        assert review["reviewed_source_sha256"][key] == plan[key], "Independent review source changed"
    assert review["reviewed_provider_preflight_sha256"] == sha(provider_path)
    canary_path = BATCH / f"RUNTIME_CANARY_{task}.json"
    assert review["reviewed_runtime_canary_sha256"] == sha(canary_path)
    assert json.loads(canary_path.read_text()).get("passed") is True
    canary_certificate = checked_public_file(review["runtime_canary_compatibility_certificate_file"], BATCH / "startup_checks")
    assert sha(canary_certificate) == review["reviewed_canary_compatibility_certificate_sha256"]
    canary_compat = json.loads(canary_certificate.read_text())
    assert canary_compat["canary_reusable"] is True and canary_compat["new_model_calls"] == 0
    assert canary_compat["new_docker_or_native_or_canary_runs"] == 0
    assert canary_compat["validation_controller_sha256"] == plan["controller_sha256"]
    assert canary_compat["current_plan_sha256_at_validation"] == sha(BATCH / "plan.json")
    assert canary_compat["original_report_sha256"] == sha(canary_path)
    assert not json.loads((BATCH / "AUDIT.json").read_text()).get("blocking_findings")
    for prior in list(TASKS)[:list(TASKS).index(task)]:
        assert json.loads((BATCH / f"PUBLICATION_VERIFIED_{prior}.json").read_text()).get("remote_files_verified") is True


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def runpath(task, split, trial):
    default = BATCH / "runs" / task / split / f"run_{trial:02d}"
    if not (BATCH / "plan.json").exists():
        return default
    spec = json.loads((BATCH / "plan.json").read_text())["tasks"][task]
    slot = next(e for e in spec["slots"] if e["split"] == split and e["trial"] == trial)
    selected = Path(slot.get("output_path", str(default)))
    assert selected.is_absolute() and selected.resolve().is_relative_to(BATCH.resolve())
    return selected


def taskpath(task, split, trial):
    return BATCH / "runtime_tasks" / task / split / f"run_{trial:02d}" / task


def prepare():
    assert not (BATCH / "plan.json").exists(), "Do not overwrite a prepared/started batch"
    BATCH.mkdir(parents=True, exist_ok=True)
    plan = {"created_at": now(), "model": "ai360/gpt-5.2", "actual_provider": "Tatu",
            "reasoning_effort": "xhigh", "method": "skillopt", "parent_iteration_limit": 60,
            "trials_per_group": 3, "total_trials": 18, "concurrency": 1,
            "automatic_score_based_retries": False, "training_selection_effort": "high (historical)",
            "selection_rule": "reuse previously frozen train-only selection; no test-based optimization",
            "source_commit": (SOURCE / "SOURCE_COMMIT").read_text().strip(),
            "training_batch": OLD.name, "paper_included": False, "jpg_included": False,
            "publication_authorization": "User: xhigh rerun each group 3 times, then upload per-task as PR126; PR only, no merge",
            "publish_after_independent_audit": True, "tasks": {}}
    for task, groups in TASKS.items():
        previous = OLD / "methods/skillopt" / task
        freeze = json.loads((previous / "frozen_skill.json").read_text())
        assert skill_hash(previous / "best_skill") == freeze["skill_sha256"]
        bundle = BATCH / "frozen" / task / "skills"
        shutil.copytree(previous / "best_skill", bundle)
        write_json(bundle.parent / "selection_provenance.json", {**freeze,
                   "historical_selection_effort": "high", "new_test_effort": "xhigh",
                   "source_method_directory": str(previous), "new_skill_optimization_performed": False})
        spec = importlib.util.spec_from_file_location("prepare_" + task.replace("-", "_"), SOURCE / task / "evaluation/prepare_task.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        entries = []
        for split in groups:
            for trial in (1, 2, 3):
                target = taskpath(task, split, trial)
                target.parent.mkdir(parents=True, exist_ok=True)
                module.prepare(split, target)
                # Core fixture hashes are recorded before infrastructure patches.
                core = {p.relative_to(target).as_posix(): sha(p) for p in sorted(target.rglob("*"))
                        if p.is_file() and (p.name == "task.md" or "verifier" in p.relative_to(target).parts
                        or p.suffix in {".xlsx", ".gz", ".java", ".pdf"} or p.name == "pom.xml")}
                patch(task, target)
                if task == "reserves-at-risk-calc":
                    env = target / "environment"
                    oldenv = OLD / "reruns/reserves-group01-toolchain-20261213/runtime_tasks/reserves-at-risk-calc/environment"
                    for filename in ("rar_xlsx_compat.py", "rar_xlsx_compat.pth", "check_rar_xlsx_compat.py", "uv-linux-aarch64"):
                        shutil.copy2(oldenv / filename, env / filename)
                    text = (env / "Dockerfile").read_text()
                    marker = "FROM runtime AS task"
                    addition = ("COPY rar_xlsx_compat.py rar_xlsx_compat.pth /usr/lib/python3/dist-packages/\n"
                                "COPY check_rar_xlsx_compat.py /opt/check_rar_xlsx_compat.py\n"
                                "COPY --chmod=0755 uv-linux-aarch64 /root/.local/bin/uv\n"
                                'ENV PATH="/root/.local/bin:${PATH}"\n\n')
                    assert text.count(marker) == 1
                    (env / "Dockerfile").write_text(text.replace(marker, addition + marker))
                for rel, digest in core.items():
                    assert sha(target / rel) == digest, (task, split, rel)
                label = f"xhigh-{task}-{split}-r{trial:02d}"
                compose = target / "environment/docker-compose.yaml"
                text = compose.read_text()
                assert text.count("  main:\n") == 1
                text = text.replace("  main:\n", f"  main:\n    labels:\n      jpg.repair.run: {label}\n", 1)
                compose.write_text(text)
                manifest = {p.relative_to(target).as_posix(): sha(p) for p in sorted(target.rglob("*")) if p.is_file()}
                entry = {"task": task, "split": split, "trial": trial, "label": label,
                         "task_path": str(target), "core_sha256": core, "prepared_sha256": manifest}
                entries.append(entry)
        plan["tasks"][task] = {"groups": list(groups), "frozen_skill_sha256": freeze["skill_sha256"], "slots": entries}
    plan["provider_route"] = backend_route_contract()
    plan["backend_route_helper_sha256"] = sha(ROOT / "scripts/gpt52_azure_route_candidate.py")
    plan["controller_sha256"] = sha(__file__)
    plan["resource_collector_sha256"] = sha(ROOT / "scripts/generalization_resources.py")
    plan["runtime_check_script_sha256"] = sha(ROOT / "scripts/check_generalization_xhigh_runtime.py")
    plan["network_helper_sha256"] = sha(ROOT / "scripts/tatu_network.py")
    plan["gateway_timeout_helper_sha256"] = sha(ROOT / "scripts/gpt52_gateway_timeout.py")
    plan["upstream_transport_timeout_seconds"] = TIMEOUT_SECONDS
    plan["gateway_log_retention_helper_sha256"] = sha(ROOT / "scripts/gateway_log_retention_candidate.py")
    plan["gateway_connection_policy_helper_sha256"] = sha(ROOT / "scripts/gpt52_gateway_connection_policy.py")
    manifest_path = ROOT / "experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json"
    plan["frozen_agent_install"] = {"helper_sha256": sha(ROOT / "scripts/gpt52_frozen_agent_install.py"),
        "manifest_path": str(manifest_path), "manifest_sha256": sha(manifest_path)}
    plan["prebody_connection_recovery"] = {
        "child_helper_sha256": sha(ROOT / "scripts/gpt52_prebody_connect_retry_azure_candidate.py"),
        "parent_helper_sha256": sha(ROOT / "scripts/gpt52_prebody_injection_runtime_azure_candidate.py")}
    runtime_path = ROOT / ".local/tatu-network/runtime.json"
    runtime = json.loads(runtime_path.read_text())
    assert runtime["target_tls_verification_enabled"] is True
    plan["network_environment"] = {"runtime_sha256": sha(runtime_path), "host_proxy": runtime["proxy_url"],
                                   "private_config_sha256": sha(Path(runtime["private_directory"]) / "config.yaml")}
    write_json(BATCH / "plan.json", plan)
    write_json(BATCH / "status.json", {"created_at": now(), "phase": "prepared", "completed": 0, "active": 0,
               "trials": [{"task": e["task"], "split": e["split"], "trial": e["trial"], "status": "pending"}
                          for v in plan["tasks"].values() for e in v["slots"]]})
    print(json.dumps({"prepared": True, "slots": 18, "batch": str(BATCH)}), flush=True)


async def probe():
    raise RuntimeError("Legacy two-request probe disabled for controlled Azure route. Use the separately reviewed isolated single-native driver with fresh root approval; no automatic new API call.")


class InputGate:
    def __init__(self, slot, out):
        self.slot, self.out = slot, out

    async def __call__(self, env):
        task = self.slot["task"]
        if task == "reserves-at-risk-calc":
            files = {"/root/data/" + Path(k).name: v for k, v in self.slot["core_sha256"].items() if k.endswith(".xlsx")}
            extra = "import openpyxl; subprocess.run(['python3','/opt/check_rar_xlsx_compat.py'],check=True,capture_output=True)"
        else:
            files = {"/app/workspace/" + k.removeprefix("environment/workspace/"): v
                     for k, v in self.slot["core_sha256"].items() if k.startswith("environment/workspace/")}
            extra = "subprocess.run(['java','-version'],check=True,capture_output=True); subprocess.run(['mvn','-version'],check=True,capture_output=True)"
        code = ("import json,hashlib,subprocess\nfrom pathlib import Path\n"
                f"expected={files!r}\n"
                "actual={k:hashlib.sha256(Path(k).read_bytes()).hexdigest() for k in expected}\n"
                "assert actual==expected\n" + extra + "\nprint(json.dumps({'passed':True,'actual_sha256':actual}))")
        check = await env.exec("python3 -c " + shlex.quote(code), user="root", timeout_sec=180)
        report = json.loads(check.stdout) if check.return_code == 0 else {"passed": False, "return_code": check.return_code}
        report["timing"] = "before agent installation and task prompt"
        write_json(self.out / "INPUT_GATE.json", report)
        if not report["passed"]:
            raise RuntimeError("Input or generic dependency control failed before formal prompting")


class KeptSandbox:
    def __init__(self, inner, recorder):
        self.inner, self.recorder = inner, recorder

    def __getattr__(self, key):
        return getattr(self.inner, key)

    async def stop(self, *args, **kwargs):
        # Drain periodic Docker probes while the container is still alive.
        # Otherwise inspect may see Running just before stop makes exec fail.
        self.recorder.stop_event.set()
        thread = self.recorder.thread
        if thread is not None and thread.is_alive():
            await asyncio.to_thread(thread.join, 60)
            if thread.is_alive():
                raise RuntimeError("Resource sampler did not quiesce before container stop")
        final_sample = await asyncio.to_thread(self.recorder.sample)
        write_json(self.recorder.directory / "RESOURCE_STOP.json", {
            "background_thread_stopped_before_container_stop": thread is None or not thread.is_alive(),
            "final_live_probe_complete": final_sample.get("probe_complete") is True,
            "final_live_containers": sum(bool(c.get("state", {}).get("Running"))
                                         for c in final_sample.get("containers", [])),
            "sample_unix_time": final_sample["unix_time"],
        })
        return await self.inner.stop(*args, **kwargs)


class EvidencePlanes:
    def __init__(self, native, task, out, recorder):
        self.native, self.task, self.out, self.recorder = native, task, out, recorder

    def __getattr__(self, key):
        return getattr(self.native, key)

    def create_environment(self, *args, **kwargs):
        env = self.native.create_environment(*args, **kwargs)
        env._keep_containers = True
        return KeptSandbox(env, self.recorder)

    async def harden_before_verify(self, *args, **kwargs):
        env = args[0] if args else kwargs["env"]
        # Freeze actual agent work before the trusted grader can alter anything.
        archive = "/tmp/xhigh-agent-output.tar.gz"
        if self.task == "flink-query":
            cmd = "tar --exclude=./data --exclude=./.agents --exclude=./.openhands --exclude=./.git --exclude=./.env -czf " + archive + " -C /app/workspace ."
        else:
            cmd = "tar -czf " + archive + " -C /root output"
        code = await env.exec(cmd, user="root", timeout_sec=180)
        if code.return_code != 0:
            write_json(self.out / "OUTPUT_EXPORT.json", {"passed": False, "return_code": code.return_code})
            raise RuntimeError("Actual agent output export failed; not publishable")
        local = self.out / "actual-output.tar.gz"
        await env.download_file(archive, local)
        write_json(self.out / "OUTPUT_EXPORT.json", {"passed": True, "timing": "after agent exit, before verifier hardening",
                   "sha256": sha(local), "bytes": local.stat().st_size, "source": "/app/workspace excluding original data and agent state" if self.task == "flink-query" else "/root/output"})
        await asyncio.to_thread(self.recorder.sample)
        return await self.native.harden_before_verify(*args, **kwargs)


def worker(args):
    network = configure_env()
    if args.task == "flink-query":
        os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
    else:
        os.environ.pop("DOCKER_DEFAULT_PLATFORM", None)
    plan = json.loads((BATCH / "plan.json").read_text())
    assert plan["controller_sha256"] == sha(__file__), "Prepared protocol code changed"
    assert plan["resource_collector_sha256"] == sha(ROOT / "scripts/generalization_resources.py"), "Resource collector changed"
    assert plan["network_helper_sha256"] == sha(ROOT / "scripts/tatu_network.py")
    assert plan["gateway_timeout_helper_sha256"] == sha(ROOT / "scripts/gpt52_gateway_timeout.py")
    assert plan["gateway_connection_policy_helper_sha256"] == sha(ROOT / "scripts/gpt52_gateway_connection_policy.py")
    assert plan["upstream_transport_timeout_seconds"] == TIMEOUT_SECONDS
    assert_execution_approval(args.task, plan)
    slot = next(e for e in plan["tasks"][args.task]["slots"] if e["split"] == args.split and e["trial"] == args.trial)
    task = Path(slot["task_path"])
    for rel, digest in slot["prepared_sha256"].items():
        assert sha(task / rel) == digest, rel
    bundle = BATCH / "frozen" / args.task / "skills"
    assert skill_hash(bundle) == plan["tasks"][args.task]["frozen_skill_sha256"]
    out = runpath(args.task, args.split, args.trial)
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "slot.json", {**slot, "started_at": now(), "reasoning_effort": "xhigh", "parent_iteration_limit": 60,
               "upstream_transport_timeout_seconds": TIMEOUT_SECONDS})
    write_json(out / "NETWORK_ENVIRONMENT.json", network)
    apply_gpt52_gateway_timeout(evidence_path=out / "GATEWAY_TIMEOUT_CONFIG.json")
    install_gpt52_gateway_connection_policy(evidence_path=out / "GATEWAY_CONNECTION_POLICY.json")
    observer = log_observer(out, "formal-trial")
    try:
        recovery_observer = connection_recovery_observer(out)
    except BaseException:
        observer.uninstall()
        write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": False,
            "failure_classes": ["prebody_recovery_observer_setup_failed"], "independent_review_required": True})
        raise
    recorder = ResourceRecorder(out, slot["label"],
                                workspace="/root" if args.task == "reserves-at-risk-calc" else "/app/workspace")
    import benchmark_executor.executor as module
    from benchflow.contracts import default_rollout_planes
    native_run = module.bf.run
    async def observed_run(config):
        assert config.reasoning_effort == "xhigh"
        config.planes = EvidencePlanes(default_rollout_planes(), args.task, out, recorder)
        config.pre_agent_hooks = list(config.pre_agent_hooks or []) + [InputGate(slot, out)]
        return await native_run(config)
    module.bf.run = observed_run
    executor = new_executor(out / "jobs", task_id=args.task, task_root_override=task)
    assert executor.reasoning_effort == "xhigh" and executor.max_parent_iterations_per_step == 60
    rollout = hashlib.sha256(slot["label"].encode()).hexdigest()[:12] + "-" + slot["label"]
    primary_error = primary_traceback = None
    result = {}
    cleanup_errors = []
    recorder.start()
    try:
        result = executor.run(task_id=args.task, condition="method-skill", method_id="skillopt", skill_bundle=bundle,
                              stage=f"frozen-xhigh-{args.split}-r{args.trial:02d}", rollout_id=rollout).to_dict()
        try:
            result["provider_route_evidence"] = formal_route_evidence(recovery_observer, observer, plan)
        except Exception as route_error:
            result["provider_route_evidence"] = {"passed": False, "error_class": type(route_error).__name__}
        write_json(out / "method_result.json", result)
    except BaseException as exc:
        primary_error, primary_traceback = exc, exc.__traceback__
        write_json(out / "WORKER_EXCEPTION.json", safe_exception(exc))
    finally:
        for cleanup in (recorder.stop, recovery_observer.uninstall, observer.uninstall):
            try:
                cleanup()
            except BaseException as exc:
                cleanup_errors.append(type(exc).__name__)
    failures = []
    if primary_error is not None:
        failures.append("worker_native_exception_" + type(primary_error).__name__)
    if cleanup_errors:
        failures.extend("cleanup_" + name for name in cleanup_errors)
    def evidence(name):
        try:
            return json.loads((out / name).read_text())
        except Exception:
            failures.append("missing_or_invalid_" + name.replace(".", "_"))
            return {}
    resource = evidence("resource_summary.json")
    stopped = evidence("RESOURCE_STOP.json")
    logs = evidence("gateway-logs/GATEWAY_LOG_RETENTION.json")
    retained = (logs.get("artifact_retention_gate") is True and logs.get("installation_purpose") == "formal-trial"
                and logs.get("retention_helper_sha256") == plan["gateway_log_retention_helper_sha256"])
    exchanges = []
    try:
        paths = list(out.glob("jobs/skillopt/*/trajectory/llm_trajectory.jsonl"))
        assert len(paths) == 1
        exchanges = [json.loads(line) for line in paths[0].read_text().splitlines() if line.strip()]
    except Exception:
        failures.append("missing_or_invalid_native_LLM_trajectory")
    callbacks = native_callback_gate(exchanges)
    recovery = recovery_terminal_gate(recovery_observer, observer, expected_model_sends=len(exchanges))
    frozen = frozen_install_terminal_gate(out, plan)
    write_json(out / "NATIVE_CALLBACK_GATE.json", callbacks)
    write_json(out / "PREBODY_RECOVERY_GATE.json", recovery)
    failures.extend(callbacks["failure_classes"] + recovery["failure_classes"] + frozen["failure_classes"])
    gates = {
        "frozen_skill_changed": skill_hash(bundle) == plan["tasks"][args.task]["frozen_skill_sha256"],
        "native_execution_incomplete": bool(result.get("execution_ok") and result.get("comparable")),
        "resource_evidence_invalid": resource_gates_passed(resource),
        "gateway_logs_not_retained": retained,
        "resource_stop_evidence_invalid": bool(stopped.get("background_thread_stopped_before_container_stop")
            and stopped.get("final_live_probe_complete") and stopped.get("final_live_containers") == 1),
        "output_export_missing": (out / "OUTPUT_EXPORT.json").exists(),
        "backend_route_evidence_invalid": result.get("provider_route_evidence", {}).get("passed") is True,
    }
    failures.extend(name for name, passed in gates.items() if not passed)
    accepted = not failures
    write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": accepted, "resources": resource,
               "gateway_logs_retained": retained, "native_callback_gate": callbacks,
               "prebody_recovery_gate": recovery, "frozen_agent_install_gate": frozen,
               "failure_classes": sorted(set(failures)), "cleanup_error_classes": cleanup_errors,
               "independent_review_required": True, "probe_errors_require_review": resource.get("probe_errors")})
    if primary_error is not None:
        raise primary_error.with_traceback(primary_traceback)
    if not accepted:
        raise RuntimeError("Formal trial needs environment review; preserve score and halt")


def refresh(row):
    out = runpath(row["task"], row["split"], row["trial"])
    row["output"] = str(out)
    row["progress"] = {"phase": "building_or_installing"}
    acp = next(out.glob("jobs/skillopt/*/trajectory/acp_trajectory.jsonl"), None)
    if acp:
        row["progress"]["acp_events"] = sum(1 for _ in acp.open())
        row["progress"]["last_acp_update_unix"] = acp.stat().st_mtime
    llm = next(out.glob("jobs/skillopt/*/trajectory/llm_trajectory.jsonl"), None)
    if llm and llm.stat().st_size:
        row["progress"].update(phase="model_running", last_model_update_unix=llm.stat().st_mtime)
        if not row.get("actual_xhigh_verified"):
            with llm.open() as h:
                r = json.loads(h.readline())
            row["actual_xhigh_verified"] = bool(r.get("request", {}).get("body", {}).get("reasoning_effort") == "xhigh"
                                                      and r.get("response", {}).get("status_code") == 200)
    if (out / "OUTPUT_EXPORT.json").exists():
        row["progress"]["phase"] = "verifying_or_exporting"


def supervise():
    lock = (BATCH / "supervisor.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    (BATCH / "supervisor.pid").write_text(str(os.getpid()))
    provider = json.loads((BATCH / "PROVIDER_PREFLIGHT.json").read_text())
    plan = json.loads((BATCH / "plan.json").read_text())
    assert provider["passed"] and provider.get("validation_controller_sha256", provider["controller_sha256"]) == plan["controller_sha256"] == sha(__file__)
    assert provider["network_environment"] == plan["network_environment"]
    statepath = BATCH / "status.json"
    state = json.loads(statepath.read_text())
    assert not any(r["status"] == "running" for r in state["trials"]), "Manual recovery required for prior live slots"
    state["phase"] = "running"
    for row in state["trials"]:
        if row["status"] == "completed_pending_independent_audit":
            continue
        if row["status"] != "pending":
            raise RuntimeError("Previous unhealthy trial requires explicit recovery, never score-based replacement")
        task_order = list(TASKS)
        for prior in task_order[:task_order.index(row["task"])]:
            publication = BATCH / f"PUBLICATION_VERIFIED_{prior}.json"
            if not publication.exists() or not json.loads(publication.read_text()).get("remote_files_verified"):
                state.update(phase="awaiting_prior_task_audit_and_upload", waiting_for_task=prior, active=0, updated_at=now())
                write_json(statepath, state)
                return
        preflight = BATCH / f"AGENT_PREFLIGHT_{row['task']}.json"
        review = json.loads(preflight.read_text()) if preflight.exists() else {}
        if not (review.get("requirements_reviewed") and (review.get("ready") or review.get("ready_for_formal_execution"))):
            state.update(phase="awaiting_task_agent_preflight", waiting_for_task=row["task"], active=0, updated_at=now())
            write_json(statepath, state)
            return
        audit = BATCH / "AUDIT.json"
        if audit.exists() and json.loads(audit.read_text()).get("blocking_findings"):
            state["phase"] = "needs_review"
            write_json(statepath, state)
            return
        assert_execution_approval(row["task"], plan)
        cap = json.loads(command(["docker", "info", "--format", '{"cpus":{{.NCPU}},"memory_bytes":{{.MemTotal}}}']))
        assert cap["cpus"] >= 4 and cap["memory_bytes"] >= 6 * 1024**3 and shutil.disk_usage(BATCH).free > 15 * 1024**3
        slot = next(e for e in json.loads((BATCH / "plan.json").read_text())["tasks"][row["task"]]["slots"]
                    if e["split"] == row["split"] and e["trial"] == row["trial"])
        attempt = slot.get("attempt", 1)
        suffix = f"-a{attempt:02d}" if attempt > 1 else ""
        logfile = BATCH / f"{row['task']}-{row['split']}-r{row['trial']:02d}{suffix}.log"
        with logfile.open("ab") as handle:
            process = subprocess.Popen([str(PYTHON), str(Path(__file__).resolve()), "--worker", "--task", row["task"],
                    "--split", row["split"], "--trial", str(row["trial"])], cwd=ROOT,
                    stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        row.update(status="running", pid=process.pid, started_at=now(), log=str(logfile))
        state["active"] = 1
        print(f"[{now()}] Started {row['task']}/{row['split']}/r{row['trial']:02d} pid={process.pid}", flush=True)
        while process.poll() is None:
            refresh(row)
            state["updated_at"] = now()
            write_json(statepath, state)
            time.sleep(20)
        refresh(row)
        out = Path(row["output"])
        row.update(exit_code=process.returncode, ended_at=now())
        result = out / "method_result.json"
        if result.exists():
            data = json.loads(result.read_text())
            row["result"] = {k: data.get(k) for k in ("reward", "agent_iterations", "provider_requests", "execution_ok", "comparable", "termination_reason")}
        gatepath = ROOT / "skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py"
        gate = subprocess.run([str(PYTHON), str(gatepath), str(out / "jobs"), "--json"], capture_output=True, text=True)
        write_json(out / "ARTIFACT_GATE.json", {"exit_code": gate.returncode, "report": json.loads(gate.stdout) if gate.stdout.strip() else None})
        environment_gate = out / "ENVIRONMENT_ACCEPTANCE.json"
        environment_passed = environment_gate.exists() and json.loads(environment_gate.read_text()).get("passed") is True
        ok = process.returncode == 0 and gate.returncode == 0 and row.get("actual_xhigh_verified") and environment_passed
        row["status"] = "completed_pending_independent_audit" if ok else "needs_review"
        state.update(active=0, completed=sum(r["status"] == "completed_pending_independent_audit" for r in state["trials"]), updated_at=now())
        if not ok:
            state["phase"] = "needs_review"
            write_json(statepath, state)
            return
        write_json(statepath, state)
    state["phase"] = "completed_pending_independent_audit"
    write_json(statepath, state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--task", choices=list(TASKS))
    parser.add_argument("--split")
    parser.add_argument("--trial", type=int, choices=[1, 2, 3])
    args = parser.parse_args()
    if args.prepare:
        prepare()
    elif args.probe:
        asyncio.run(probe())
    elif args.worker:
        assert args.task and args.split in TASKS[args.task] and args.trial
        worker(args)
    else:
        supervise()
