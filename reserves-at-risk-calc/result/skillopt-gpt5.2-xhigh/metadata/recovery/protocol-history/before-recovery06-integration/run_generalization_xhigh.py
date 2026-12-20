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
from scripts.gpt52_probe_observer_runtime import DiagnosticObserverRuntime
from scripts.gateway_log_retention_candidate import GatewayLogRetention, redact

OLD = ROOT / "experiments/gpt52-generalization-20261211"
BATCH = ROOT / "experiments/gpt52-generalization-xhigh-20261219"
SOURCE = ROOT / "generalization-source"
PYTHON = ROOT / "skill-repair-benchmark/.venv/bin/python"
TASKS = {"reserves-at-risk-calc": ("group_01", "group_02", "group_03"),
         "flink-query": ("scale", "stages", "combined")}


def configure_env():
    planpath = BATCH / "plan.json"
    assert planpath.is_file(), "Prepared protocol required before credentials or model calls"
    prepared_plan = json.loads(planpath.read_text())
    assert prepared_plan["controller_sha256"] == sha(__file__), "Prepared protocol source changed before credential loading"
    network = prepared_plan["network_environment"]
    assert isinstance(network, dict) and {"runtime_sha256", "host_proxy", "private_config_sha256"} <= network.keys()
    runtime_path = ROOT / ".local/tatu-network/runtime.json"
    assert sha(runtime_path) == network["runtime_sha256"], "Reviewed transport runtime changed"
    runtime = json.loads(runtime_path.read_text())
    assert runtime["proxy_url"] == network["host_proxy"]
    assert runtime["target_tls_verification_enabled"] is True
    assert sha(Path(runtime["private_directory"]) / "config.yaml") == network["private_config_sha256"]
    _base_configure_env()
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


def assert_execution_approval(task, plan):
    provider_path = BATCH / "PROVIDER_PREFLIGHT.json"
    provider = json.loads(provider_path.read_text())
    assert provider.get("passed") is True and provider.get("functional_reply_gate") is True
    assert provider.get("actual_trajectory_gate") is True and provider.get("gateway_logs_retained") is True
    assert provider.get("validation_controller_sha256", provider["controller_sha256"]) == plan["controller_sha256"] == sha(__file__)
    if "validation_controller_sha256" in provider:
        certificate = Path(provider["offline_revalidation_file"])
        assert certificate.resolve().is_relative_to(BATCH.resolve())
        assert sha(certificate) == provider["offline_revalidation_sha256"]
        certified = json.loads(certificate.read_text())
        assert certified["passed"] is True and certified["real_model_requests"] == 0
        assert certified["execution_controller_sha256"] == provider["controller_sha256"]
        assert certified["validation_controller_sha256"] == plan["controller_sha256"]
    assert provider["network_environment"] == plan["network_environment"]
    review = json.loads((BATCH / f"AGENT_PREFLIGHT_{task}.json").read_text())
    assert review.get("requirements_reviewed") and (review.get("ready") or review.get("ready_for_formal_execution"))
    assert review["reviewed_plan_sha256"] == sha(BATCH / "plan.json")
    for key in ("controller_sha256", "resource_collector_sha256", "runtime_check_script_sha256",
                "network_helper_sha256", "gateway_timeout_helper_sha256", "gateway_log_retention_helper_sha256",
                "gateway_connection_policy_helper_sha256"):
        assert review["reviewed_source_sha256"][key] == plan[key], "Independent review source changed"
    assert review["reviewed_provider_preflight_sha256"] == sha(provider_path)
    canary_path = BATCH / f"RUNTIME_CANARY_{task}.json"
    assert review["reviewed_runtime_canary_sha256"] == sha(canary_path)
    assert json.loads(canary_path.read_text()).get("passed") is True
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
    plan["controller_sha256"] = sha(__file__)
    plan["resource_collector_sha256"] = sha(ROOT / "scripts/generalization_resources.py")
    plan["runtime_check_script_sha256"] = sha(ROOT / "scripts/check_generalization_xhigh_runtime.py")
    plan["network_helper_sha256"] = sha(ROOT / "scripts/tatu_network.py")
    plan["gateway_timeout_helper_sha256"] = sha(ROOT / "scripts/gpt52_gateway_timeout.py")
    plan["upstream_transport_timeout_seconds"] = TIMEOUT_SECONDS
    plan["gateway_log_retention_helper_sha256"] = sha(ROOT / "scripts/gateway_log_retention_candidate.py")
    plan["gateway_connection_policy_helper_sha256"] = sha(ROOT / "scripts/gpt52_gateway_connection_policy.py")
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
    # Clear any older successful route before setup, imports, or gateway launch.
    result = {"checked_at": now(), "model": "ai360/gpt-5.2", "reasoning_effort": "xhigh",
              "formal_trial": False, "upstream_transport_timeout_seconds": TIMEOUT_SECONDS,
              "checks": [], "passed": False, "phase": "starting", "errors": []}
    write_json(BATCH / "PROVIDER_PREFLIGHT.json", result)
    proxy = observer = connection_observer = directory = None
    directory_created = False
    primary_error = primary_traceback = None

    def remember(phase, exc):
        nonlocal primary_error, primary_traceback
        result["errors"].append({"phase": phase, "exception_type": type(exc).__name__})
        if primary_error is None:
            primary_error, primary_traceback = exc, exc.__traceback__
        result["passed"] = False

    def positive_usage(usage):
        if not isinstance(usage, dict):
            return False
        fields = (("prompt_tokens", "completion_tokens", "total_tokens")
                  if "prompt_tokens" in usage else ("input_tokens", "output_tokens", "total_tokens"))
        return (all(type(usage.get(k)) is int and usage[k] >= 0 for k in fields)
                and usage["total_tokens"] > 0)

    def actual_model(model, client_alias=None):
        aliases = {client_alias} if client_alias else {route.model_alias, route.model_alias + "-responses-bridge"}
        if model == "gpt-5.2" or model in aliases:
            return True
        if not isinstance(model, str):
            return False
        try:
            return datetime.strptime(model, "gpt-5.2-%Y-%m-%d").strftime("gpt-5.2-%Y-%m-%d") == model
        except ValueError:
            return False

    def text(value):
        return isinstance(value, str) and bool(value.strip())

    def nonempty_reply(value):
        if not isinstance(value, dict):
            return False
        for choice in value.get("choices") or []:
            if not isinstance(choice, dict) or not isinstance(choice.get("message"), dict):
                continue
            message = choice["message"]
            if text(message.get("content")):
                return True
        for item in value.get("output") or []:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "message" and any(isinstance(part, dict)
                    and part.get("type") in {"output_text", "text"} and text(part.get("text"))
                    for part in item.get("content") or []):
                return True
        return False

    try:
        result["controller_sha256"] = sha(__file__)
        result["network_environment"] = configure_env()
        apply_gpt52_gateway_timeout(evidence_path=BATCH / "PROVIDER_TIMEOUT_CONFIG.json")
        install_gpt52_gateway_connection_policy(evidence_path=BATCH / "PROVIDER_CONNECTION_POLICY.json")
        import httpx
        from benchflow.providers import litellm_runtime
        from benchflow.providers.litellm_config import resolve_litellm_route
        if os.environ.get("DEBUG", "").lower() not in {"", "0", "1", "true", "false", "yes", "no", "on", "off"}:
            os.environ.pop("DEBUG", None)
        route = resolve_litellm_route("ai360/gpt-5.2", dict(os.environ))
        assert route.requested_model == "ai360/gpt-5.2" and route.provider_name == "ai360"
        key = "sk-xhigh-probe-" + uuid.uuid4().hex
        directory = BATCH / "provider_probes" / ("native-" + uuid.uuid4().hex[:12])
        result["directory"] = str(directory)
        directory.mkdir(parents=True, exist_ok=False, mode=0o700)
        directory_created = True
        observer = log_observer(directory, "provider-diagnostic")
        probe_plan = json.loads((BATCH / "plan.json").read_text())
        diagnostic = probe_plan["provider_diagnostic_observer"]
        assert diagnostic["parent_helper_sha256"] == sha(ROOT / "scripts/gpt52_probe_observer_runtime.py")
        child_path = diagnostic.get("child_helper_path", "scripts/gpt52_probe_connection_observer.py")
        assert child_path in {"scripts/gpt52_probe_connection_observer.py", "scripts/gpt52_probe_connection_observer_v2.py"}
        connection_observer = DiagnosticObserverRuntime(directory, purpose="provider-diagnostic",
            child_source=ROOT / child_path,
            child_sha256=diagnostic["child_helper_sha256"]).install(litellm_runtime)
        proxy = await litellm_runtime._start_host_litellm(route=route, master_key=key, agent_env={},
                    environment="local", session_id="xhigh-generalization-provider-probe", agent_name="openhands")
        profiles = [
                ("/v1/chat/completions", {"model": route.model_alias, "reasoning_effort": "xhigh",
                    "max_completion_tokens": 128, "messages": [{"role": "user", "content": "Reply only OK."}]}),
                ("/v1/responses", {"model": route.model_alias + "-responses-bridge", "reasoning": {"effort": "xhigh"},
                    "max_output_tokens": 128, "input": [{"role": "user", "content": "Reply only OK."}]}),
        ]
        profile_name = probe_plan.get("provider_probe_profile", "short-native-dual-v1")
        assert profile_name in {"short-native-dual-v1", "recovery05-short-chat-large-responses-80k"}
        if profile_name == "recovery05-short-chat-large-responses-80k":
            assert probe_plan["provider_probe_profile_helper_sha256"] == sha(ROOT / "scripts/gpt52_recovery05_probe_profiles.py")
            from scripts.gpt52_recovery05_probe_profiles import build_recovery05_probe_profiles
            profiles = build_recovery05_probe_profiles(route)
        assert len(profiles) == 2 and [item[0] for item in profiles] == ["/v1/chat/completions", "/v1/responses"]
        result["diagnostic_profile"] = profile_name
        async with httpx.AsyncClient(timeout=180, trust_env=False) as client:
            for endpoint, body in profiles:
                response = await client.post(proxy.endpoint.local_base_url + endpoint,
                    headers={"Authorization": "Bearer " + key}, json=body)
                value = response.json()
                usage = value.get("usage") if isinstance(value, dict) else None
                model = value.get("model") if isinstance(value, dict) else None
                result["checks"].append({"endpoint": endpoint, "model_alias": body["model"],
                    "reasoning_effort": "xhigh", "status": response.status_code,
                    "usage": usage if response.status_code == 200 else None,
                    "positive_usage": positive_usage(usage), "response_model": model,
                    "response_model_matches": actual_model(model, body["model"]),
                    "nonempty_reply_or_tool_call": nonempty_reply(value)})
        result["functional_reply_gate"] = len(result["checks"]) == 2 and all(
            c["status"] == 200 and c["positive_usage"] and c["response_model_matches"]
            and c["nonempty_reply_or_tool_call"] for c in result["checks"])
    except BaseException as exc:
        remember("setup_or_requests", exc)
    finally:
        connection_gate = False
        if connection_observer is not None and proxy is not None:
            try:
                observed = await connection_observer.capture_before_shutdown(expected_proxy_pid=proxy.process.pid)
                result["upstream_connection_observation"] = observed
                connection_gate = observed.get("actual_client_connection_lifecycle_observed") is True
                if result.get("diagnostic_profile") == "recovery05-short-chat-large-responses-80k":
                    events = [json.loads(line) for line in (connection_observer.evidence / "PRE_SHUTDOWN_EVENTS.jsonl").read_text().splitlines()]
                    sdk_events = [event for event in events if event["kind"] == "sdk_prepared"]
                    sent_events = [event for event in events if event["kind"] == "aiohttp_outbound"]
                    large_gate = (len(sdk_events) == len(sent_events) == 2
                        and all(event.get("method") == "POST" for event in sdk_events + sent_events)
                        and sdk_events[1]["body_bytes"] > 65536 and sent_events[1]["body_bytes"] > 65536
                        and sdk_events[1]["body_sha256"] == sent_events[1]["body_sha256"])
                    result["large_wire_and_post_scope_gate"] = large_gate
                    connection_gate = connection_gate and large_gate
            except BaseException as exc:
                remember("pre_shutdown_upstream_connection_observation", exc)
        if proxy is not None:
            try:
                await proxy.stop()
            except BaseException as exc:
                remember("gateway_stop", exc)
        if connection_observer is not None:
            try:
                connection_observer.uninstall()
            except BaseException as exc:
                remember("diagnostic_observer_uninstall", exc)
        if observer is not None:
            try:
                observer.uninstall()
            except BaseException as exc:
                remember("gateway_observer_uninstall", exc)
        retained = trajectory_gate = False
        try:
            if directory_created:
                indexpath = directory / "gateway-logs/GATEWAY_LOG_RETENTION.json"
                if indexpath.exists():
                    index = json.loads(indexpath.read_text())
                    retained = (index.get("artifact_retention_gate") is True
                                and index.get("installation_purpose") == "provider-diagnostic")
            if proxy is not None and proxy.trajectory is not None:
                parsed = proxy.trajectory.model_dump(mode="json")
                serialized = (json.dumps(parsed, ensure_ascii=False, indent=2) + "\n").encode()
                secrets = {key}
                if observer is not None:
                    for record in observer.records.values():
                        secrets.update(record["secrets"])
                safe, categories = redact(serialized, secrets)
                path = directory / "llm_trajectory.parsed.sanitized.json"
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, "wb") as handle:
                    handle.write(safe)
                exchanges = parsed.get("exchanges", [])
                actual_checks = []
                for exchange in exchanges:
                    request = exchange["request"]["body"]
                    response = exchange["response"]
                    response_body = response["body"]
                    actual_checks.append({"request_model": request.get("model"),
                        "provider_model": exchange.get("metadata", {}).get("provider_model"),
                        "reasoning_effort": request.get("reasoning_effort"),
                        "response_model": response_body.get("model"),
                        "status": response["status_code"],
                        "positive_usage": positive_usage(response_body.get("usage")),
                        "nonempty_reply_or_tool_call": nonempty_reply(response_body)})
                trajectory_gate = len(actual_checks) == 2 and all(
                    c["request_model"] == c["provider_model"] == "gpt-5.2" and c["reasoning_effort"] == "xhigh"
                    and c["status"] == 200 and actual_model(c["response_model"])
                    and c["positive_usage"] and c["nonempty_reply_or_tool_call"] for c in actual_checks)
                result.update(parsed_provider_trajectory_sha256=sha(path),
                              parsed_provider_trajectory_redactions=categories,
                              provider_exchanges=len(exchanges), actual_provider_checks=actual_checks)
        except BaseException as exc:
            remember("gateway_evidence_validation", exc)
        result.update(gateway_logs_retained=retained, actual_trajectory_gate=bool(trajectory_gate),
                      upstream_connection_gate=connection_gate,
                      passed=bool(result.get("functional_reply_gate") and retained and trajectory_gate and connection_gate
                                  and not result["errors"]), phase="completed")
        try:
            if directory_created:
                write_json(directory / "PROVIDER_PREFLIGHT.json", result)
        except BaseException as exc:
            remember("per_probe_report_write", exc)
        try:
            write_json(BATCH / "PROVIDER_PREFLIGHT.json", result)
        except BaseException as exc:
            remember("latest_report_write", exc)
    if primary_error is not None:
        raise primary_error.with_traceback(primary_traceback)
    if not result["passed"]:
        raise RuntimeError("Exact provider preflight failed before formal trials")
    print(json.dumps(result), flush=True)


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
    recorder.start()
    try:
        result = executor.run(task_id=args.task, condition="method-skill", method_id="skillopt", skill_bundle=bundle,
                              stage=f"frozen-xhigh-{args.split}-r{args.trial:02d}", rollout_id=rollout).to_dict()
        write_json(out / "method_result.json", result)
    except BaseException as exc:
        write_json(out / "WORKER_EXCEPTION.json", safe_exception(exc))
        raise
    finally:
        try:
            recorder.stop()
        finally:
            observer.uninstall()
    assert skill_hash(bundle) == plan["tasks"][args.task]["frozen_skill_sha256"]
    resource = json.loads((out / "resource_summary.json").read_text())
    stopped_path = out / "RESOURCE_STOP.json"
    stopped = json.loads(stopped_path.read_text()) if stopped_path.exists() else {}
    log_index = out / "gateway-logs/GATEWAY_LOG_RETENTION.json"
    logs = json.loads(log_index.read_text()) if log_index.exists() else {}
    retained = (logs.get("artifact_retention_gate") is True and logs.get("installation_purpose") == "formal-trial"
                and logs.get("retention_helper_sha256") == plan["gateway_log_retention_helper_sha256"])
    accepted = bool(result.get("execution_ok") and result.get("comparable") and resource_gates_passed(resource) and retained
                    and stopped.get("background_thread_stopped_before_container_stop")
                    and stopped.get("final_live_probe_complete") and stopped.get("final_live_containers") == 1
                    and (out / "OUTPUT_EXPORT.json").exists())
    write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": accepted, "resources": resource,
               "gateway_logs_retained": retained, "independent_review_required": True, "probe_errors_require_review": resource["probe_errors"]})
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
        ok = process.returncode == 0 and gate.returncode == 0 and row.get("actual_xhigh_verified")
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
