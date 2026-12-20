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

OLD = ROOT / "experiments/gpt52-generalization-20261211"
BATCH = ROOT / "experiments/gpt52-generalization-xhigh-20261219"
SOURCE = ROOT / "generalization-source"
PYTHON = ROOT / "skill-repair-benchmark/.venv/bin/python"
TASKS = {"reserves-at-risk-calc": ("group_01", "group_02", "group_03"),
         "flink-query": ("scale", "stages", "combined")}


def configure_env():
    _base_configure_env()
    apply_tatu_proxy()
    apply_gpt52_gateway_timeout()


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
    write_json(BATCH / "plan.json", plan)
    write_json(BATCH / "status.json", {"created_at": now(), "phase": "prepared", "completed": 0, "active": 0,
               "trials": [{"task": e["task"], "split": e["split"], "trial": e["trial"], "status": "pending"}
                          for v in plan["tasks"].values() for e in v["slots"]]})
    print(json.dumps({"prepared": True, "slots": 18, "batch": str(BATCH)}), flush=True)


async def probe():
    configure_env()
    apply_gpt52_gateway_timeout(evidence_path=BATCH / "PROVIDER_TIMEOUT_CONFIG.json")
    import httpx
    from benchflow.providers import litellm_runtime
    from benchflow.providers.litellm_config import resolve_litellm_route
    if os.environ.get("DEBUG", "").lower() not in {"", "0", "1", "true", "false", "yes", "no", "on", "off"}:
        os.environ.pop("DEBUG", None)
    route = resolve_litellm_route("ai360/gpt-5.2", dict(os.environ))
    key = "sk-xhigh-probe-" + uuid.uuid4().hex
    proxy = await litellm_runtime._start_host_litellm(route=route, master_key=key, agent_env={},
                environment="local", session_id="xhigh-generalization-provider-probe", agent_name="openhands")
    result = {"checked_at": now(), "model": "ai360/gpt-5.2", "reasoning_effort": "xhigh", "formal_trial": False,
              "upstream_transport_timeout_seconds": TIMEOUT_SECONDS, "checks": []}
    try:
        async with httpx.AsyncClient(timeout=180, trust_env=False) as client:
            for endpoint, body in [
                ("/v1/chat/completions", {"model": route.model_alias, "reasoning_effort": "xhigh",
                    "max_completion_tokens": 128, "messages": [{"role": "user", "content": "Reply only OK."}]}),
                ("/v1/responses", {"model": route.model_alias + "-responses-bridge", "reasoning": {"effort": "xhigh"},
                    "max_output_tokens": 128, "input": [{"role": "user", "content": "Reply only OK."}]}),
            ]:
                response = await client.post(proxy.endpoint.local_base_url + endpoint,
                    headers={"Authorization": "Bearer " + key}, json=body)
                result["checks"].append({"endpoint": endpoint, "model_alias": body["model"],
                    "reasoning_effort": "xhigh", "status": response.status_code,
                    "usage": response.json().get("usage") if response.status_code == 200 else None})
        result.update(passed=all(c["status"] == 200 and c["usage"] for c in result["checks"]))
        assert len(result["checks"]) == 2
    except Exception as exc:
        result.update(passed=False, exception_type=type(exc).__name__)
        raise
    finally:
        await proxy.stop()
        write_json(BATCH / "PROVIDER_PREFLIGHT.json", result)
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
    configure_env()
    if args.task == "flink-query":
        os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
    else:
        os.environ.pop("DOCKER_DEFAULT_PLATFORM", None)
    plan = json.loads((BATCH / "plan.json").read_text())
    assert plan["controller_sha256"] == sha(__file__), "Prepared protocol code changed"
    assert plan["resource_collector_sha256"] == sha(ROOT / "scripts/generalization_resources.py"), "Resource collector changed"
    assert plan["network_helper_sha256"] == sha(ROOT / "scripts/tatu_network.py")
    assert plan["gateway_timeout_helper_sha256"] == sha(ROOT / "scripts/gpt52_gateway_timeout.py")
    assert plan["upstream_transport_timeout_seconds"] == TIMEOUT_SECONDS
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
    apply_gpt52_gateway_timeout(evidence_path=out / "GATEWAY_TIMEOUT_CONFIG.json")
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
        recorder.stop()
    assert skill_hash(bundle) == plan["tasks"][args.task]["frozen_skill_sha256"]
    resource = json.loads((out / "resource_summary.json").read_text())
    stopped_path = out / "RESOURCE_STOP.json"
    stopped = json.loads(stopped_path.read_text()) if stopped_path.exists() else {}
    accepted = bool(result.get("execution_ok") and result.get("comparable") and resource_gates_passed(resource)
                    and stopped.get("background_thread_stopped_before_container_stop")
                    and stopped.get("final_live_probe_complete") and stopped.get("final_live_containers") == 1
                    and (out / "OUTPUT_EXPORT.json").exists())
    write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": accepted, "resources": resource,
               "independent_review_required": True, "probe_errors_require_review": resource["probe_errors"]})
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
    assert json.loads((BATCH / "PROVIDER_PREFLIGHT.json").read_text())["passed"]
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
