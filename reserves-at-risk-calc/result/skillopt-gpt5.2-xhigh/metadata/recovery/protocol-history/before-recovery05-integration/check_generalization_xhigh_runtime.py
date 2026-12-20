"""Non-model native lifecycle checks, separate from the formal xhigh matrix."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skill-repair-benchmark/src"))
from benchflow.rollout import Rollout, RolloutConfig
from benchflow.contracts import default_rollout_planes
from scripts.run_generalization_xhigh import BATCH, OLD, taskpath, EvidencePlanes
from scripts.generalization_resources import ResourceRecorder, resource_gates_passed
from scripts.jpg_repair_runtime import write_json, safe_exception


async def check(task_id):
    label = "nonmodel-" + uuid.uuid4().hex[:12]
    directory = BATCH / "runtime_canaries" / task_id / label
    group = "group_01" if task_id == "reserves-at-risk-calc" else "scale"
    task = directory / "tasks" / task_id
    shutil.copytree(taskpath(task_id, group, 1), task)
    compose = task / "environment/docker-compose.yaml"
    compose.write_text(compose.read_text().replace(f"xhigh-{task_id}-{group}-r01", label))
    if task_id == "flink-query":
        os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
    else:
        os.environ.pop("DOCKER_DEFAULT_PLATFORM", None)
    recorder = ResourceRecorder(directory, label,
                                workspace="/root" if task_id == "reserves-at-risk-calc" else "/app/workspace")
    planes = EvidencePlanes(default_rollout_planes(), task_id, directory, recorder)
    config = RolloutConfig.from_legacy(task_path=task, agent="oracle", model=None,
             environment="docker", sandbox_user="agent", skill_mode="no-skill", usage_tracking="off",
             job_name="nonmodel-runtime-check", rollout_name=uuid.uuid4().hex[:12] + "-" + label,
             jobs_dir=directory / "jobs")
    config.planes = planes
    rollout = Rollout(config)
    report = {"model_calls": 0, "formal_test_run": False, "task": task_id, "directory": str(directory),
              "native_hardening_and_scorer_unchanged": True,
              "check_script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "controller_sha256": hashlib.sha256((ROOT / "scripts/run_generalization_xhigh.py").read_bytes()).hexdigest(),
              "resource_collector_sha256": hashlib.sha256((ROOT / "scripts/generalization_resources.py").read_bytes()).hexdigest()}
    recorder.start()
    try:
        await rollout.setup()
        await rollout.start()
        await rollout.install_agent()
        env = rollout._env
        if task_id == "reserves-at-risk-calc":
            controls = {}
            for key, prefix in (("enabled", ""), ("disabled", "RAR_XLSX_COMPAT_DISABLE=1 ")):
                result = await env.exec(prefix + "python3 /opt/check_rar_xlsx_compat.py", user="root", timeout_sec=180)
                assert result.return_code == 0, (key, result.stderr[:300])
                controls[key] = json.loads(result.stdout)
            assert controls["enabled"]["orphan_style_readable"] and controls["enabled"]["statistical_functions_correct"]
            assert not controls["disabled"]["orphan_style_readable"] and not controls["disabled"]["statistical_functions_correct"]
            report["synthetic_compat_controls"] = controls
            original = OLD / "jobs/skillopt/reserves-at-risk-calc-skillopt-20261213T131054Z/artifacts/task-output/rar_result.xlsx"
            original_sha = hashlib.sha256(original.read_bytes()).hexdigest()
            await env.upload_file(original, "/root/output/rar_result.xlsx")
            for name, expected in (("positive_existing_prediction", 1.0), ("negative_no_prediction", 0.0)):
                phase = directory / name
                phase.mkdir()
                planes.out = phase
                if expected == 0:
                    result = await env.exec("rm -f /root/output/rar_result.xlsx", user="root", timeout_sec=10)
                    assert result.return_code == 0
                rewards = await rollout.verify()
                assert rollout._verifier_error is None, str(rollout._verifier_error)
                assert rewards.get("reward") == expected, rewards
                shutil.copytree(rollout._rollout_paths.verifier_dir, phase / "verifier")
                report[name] = {"native_reward": rewards, "native_verifier_error": None,
                               "actual_output_export_passed": json.loads((phase / "OUTPUT_EXPORT.json").read_text())["passed"]}
            assert hashlib.sha256(original.read_bytes()).hexdigest() == original_sha
            report.update(positive_source_sha256=original_sha, source_prediction_unchanged=True)
        else:
            # Exercise the original POM against the offline cache using only
            # a fresh synthetic class, never the task implementation or GT.
            probe = """set -eu
work=$(mktemp -d /tmp/flink-dependency-control.XXXXXX)
cp /app/workspace/pom.xml "$work/pom.xml"
mkdir -p "$work/src/main/java"
printf '%s\n' 'public class DependencyProbe {}' > "$work/src/main/java/DependencyProbe.java"
cd "$work"
mvn --offline --batch-mode --no-transfer-progress clean package -q
test -n "$(find target -name '*.jar' -print -quit)"
java -version
flink --version
"""
            result = await env.exec(probe, user="agent", timeout_sec=600)
            assert result.return_code == 0, result.stderr[-1000:]
            report["offline_maven_synthetic_build_passed"] = True
            report["toolchain_versions"] = (result.stdout + result.stderr)[-2000:]
            # Explicitly exercise the same pre-verifier export hook with the
            # native hardening, without invoking an agent or modifying source.
            await planes.harden_before_verify(env, rollout._task, "agent", workspace="/app/workspace")
            report["output_export_passed"] = json.loads((directory / "OUTPUT_EXPORT.json").read_text())["passed"]
        report["native_lifecycle_passed"] = True
    except BaseException as exc:
        report.update(native_lifecycle_passed=False, passed=False, **safe_exception(exc))
        raise
    finally:
        try:
            await rollout.cleanup()
        except BaseException as exc:
            report.update(cleanup_passed=False, cleanup_error=safe_exception(exc))
            raise
        finally:
            recorder.stop()
            report["resources"] = json.loads((directory / "resource_summary.json").read_text())
            report["resource_gates_passed"] = resource_gates_passed(report["resources"])
            stopped_path = directory / "RESOURCE_STOP.json"
            stopped = json.loads(stopped_path.read_text()) if stopped_path.exists() else {}
            report["resource_sampler_stop"] = stopped
            report["resource_stop_gate_passed"] = bool(
                stopped.get("background_thread_stopped_before_container_stop")
                and stopped.get("final_live_probe_complete") and stopped.get("final_live_containers") == 1
            )
            report["passed"] = bool(report.get("native_lifecycle_passed") and report["resource_gates_passed"]
                                    and report["resource_stop_gate_passed"] and report.get("cleanup_passed", True))
            write_json(directory / "report.json", report)
            write_json(BATCH / f"RUNTIME_CANARY_{task_id}.json", report)
    if not report["passed"]:
        raise RuntimeError("Native runtime canary failed lifecycle/resource acceptance; see report.json")
    print(json.dumps({"task": task_id, "passed": report["passed"], "model_calls": 0, "directory": str(directory)}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", required=True, choices=["reserves-at-risk-calc", "flink-query"])
    args = parser.parse_args()
    asyncio.run(check(args.task))
