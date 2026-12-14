#!/usr/bin/env python3
"""Finish GPT-5.2 train-only SkillOpt repair and frozen generalization runs."""
from __future__ import annotations

import hashlib
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from datetime import UTC, datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from adapters.common.executor_api import run_method_skill, write_json  # noqa: E402
from scripts.patch_generalization_runtime import patch as patch_runtime  # noqa: E402

RUN_ID = "gpt52-generalization-20261211"
PYTHON = ROOT / "skill-repair-benchmark" / ".venv" / "bin" / "python"
RUN_ROOT = ROOT / "experiments" / RUN_ID
SOURCE = ROOT / "generalization-source"
TASKS = {
    "paper-anonymizer": ("group_01", "group_02", "group_03", "group_04"),
    "reserves-at-risk-calc": ("group_01", "group_02", "group_03"),
    "flink-query": ("scale", "stages", "combined"),
}


def stamp() -> str:
    return datetime.now(UTC).isoformat()


def log(message: str) -> None:
    print(f"[{stamp()}] {message}", flush=True)


def running_baseline(task: str) -> bool:
    result = subprocess.run(["ps", "-A", "-o", "command="], capture_output=True, text=True, check=True)
    needle = f"scripts/run_original_baseline.py --run-id {RUN_ID} --task {task}"
    return any(needle in line for line in result.stdout.splitlines())


def running_method(task: str) -> bool:
    result = subprocess.run(["ps", "-A", "-o", "command="], capture_output=True, text=True, check=True)
    needle = f"scripts/run_method.py --run-id {RUN_ID} --method skillopt --task {task}"
    return any(needle in line for line in result.stdout.splitlines())


def launch(args: list[str], log_path: Path) -> int:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"\n[{stamp()}] COMMAND {' '.join(args)}\n")
        handle.flush()
        return subprocess.run(args, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, check=False).returncode


def healthy(data: dict) -> bool:
    return data.get("execution_ok") is True and data.get("comparable") is True


def wait_baseline(task: str) -> bool:
    path = RUN_ROOT / "baseline" / "original-skill" / task / "benchmark_result.json"
    for attempt in range(1, 4):
        while not path.is_file() and running_baseline(task):
            time.sleep(30)
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            if healthy(data):
                log(f"{task}: train baseline complete, reward={data.get('reward')}")
                return True
            archived = path.with_name(f"benchmark_result.invalid_attempt_{attempt}.json")
            shutil.move(path, archived)
            log(f"{task}: baseline invalid ({data.get('termination_reason')}/{data.get('error_category')}); archived {archived.name}")
        if attempt == 3:
            break
        log(f"{task}: starting baseline attempt {attempt + 1}")
        launch([str(PYTHON), "scripts/run_original_baseline.py", "--run-id", RUN_ID, "--task", task],
               RUN_ROOT / "pipeline_logs" / f"{task}-baseline.log")
    return False


def skill_hash(bundle: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in bundle.rglob("*") if p.is_file()):
        digest.update(path.relative_to(bundle).as_posix().encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def run_task(task: str, splits: tuple[str, ...]) -> None:
    if task == "flink-query":
        os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
    else:
        os.environ.pop("DOCKER_DEFAULT_PLATFORM", None)
    patch_runtime(task, RUN_ROOT / "runtime_tasks" / task)
    if not wait_baseline(task):
        log(f"{task}: baseline remained invalid; cannot select Skill")
        return
    method_dir = RUN_ROOT / "methods" / "skillopt" / task
    method_result = method_dir / "method_result.json"
    if not method_result.is_file() and method_dir.is_dir() and any(method_dir.iterdir()):
        if running_method(task):
            log(f"{task}: waiting for existing train-only SkillOpt repair")
            while running_method(task):
                time.sleep(30)
        if not method_result.is_file():
            archived = RUN_ROOT / "invalid_methods" / f"{task}-partial-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
            archived.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(method_dir), str(archived))
            log(f"{task}: archived incomplete method run to {archived}")
    if not method_result.is_file():
        log(f"{task}: starting train-only SkillOpt repair")
        rc = launch([str(PYTHON), "scripts/run_method.py", "--run-id", RUN_ID, "--method", "skillopt", "--task", task],
                    RUN_ROOT / "pipeline_logs" / f"{task}-method.log")
        log(f"{task}: SkillOpt process exited {rc}")
    if not method_result.is_file():
        log(f"{task}: no method result; skipping frozen tests")
        return
    data = json.loads(method_result.read_text(encoding="utf-8"))
    bundle = method_dir / "best_skill"
    if not healthy(data) or not bundle.is_dir():
        log(f"{task}: train gate invalid; skipping frozen tests")
        return
    frozen_hash = skill_hash(bundle)
    frozen_manifest = method_dir / "frozen_skill.json"
    if frozen_manifest.is_file():
        previous = json.loads(frozen_manifest.read_text(encoding="utf-8"))
        if previous.get("skill_sha256") != frozen_hash:
            raise RuntimeError(f"Frozen Skill hash mismatch for {task}; refusing to change the selected Skill")
    write_json(method_dir / "frozen_skill.json", {
        "task_id": task, "source_commit": (SOURCE / "SOURCE_COMMIT").read_text().strip(),
        "skill_sha256": frozen_hash, "selected_on": "train/repair only",
        "train_reward": data.get("reward"), "train_passed": data.get("task_passed"),
    })
    for split in splits:
        result_path = RUN_ROOT / "generalization" / task / split / "result.json"
        if result_path.is_file():
            recorded = json.loads(result_path.read_text(encoding="utf-8"))
            if healthy(recorded):
                log(f"{task}/{split}: already recorded")
                continue
            archived = result_path.with_name(f"result.invalid-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json")
            shutil.move(str(result_path), str(archived))
            log(f"{task}/{split}: archived invalid recorded result to {archived.name}")
        task_root = RUN_ROOT / "generalization_tasks" / task / split / task
        if not task_root.is_dir():
            script = SOURCE / task / "evaluation" / "prepare_task.py"
            launch([str(PYTHON), str(script), "--split", split, "--output", str(task_root)],
                   RUN_ROOT / "pipeline_logs" / f"{task}-{split}-prepare.log")
        if not all((task_root / p).exists() for p in ("task.md", "environment", "verifier")):
            log(f"{task}/{split}: task export incomplete")
            continue
        patch_runtime(task, task_root)
        invocation_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        for attempt in (1, 2):
            log(f"{task}/{split}: running frozen Skill attempt {attempt}")
            try:
                result = run_method_skill(task_id=task, method_id="skillopt", run_id=RUN_ID,
                                          skill_bundle=bundle, task_root_override=task_root,
                                          stage=f"frozen-{split}-attempt-{attempt}", persist_method_result=False)
                write_json(result_path if healthy(result) else result_path.with_name(f"invalid_{invocation_id}_attempt_{attempt}.json"), result)
                if healthy(result):
                    log(f"{task}/{split}: reward={result.get('reward')} passed={result.get('task_passed')}")
                    break
                log(f"{task}/{split}: invalid result ({result.get('termination_reason')}/{result.get('error_category')})")
            except Exception as exc:
                log(f"{task}/{split}: exception {exc!r}")
                write_json(result_path.with_name(f"exception_{invocation_id}_attempt_{attempt}.json"), {"error": repr(exc), "traceback": traceback.format_exc()})
        if skill_hash(bundle) != frozen_hash:
            raise RuntimeError(f"Frozen Skill changed during {task}/{split}")


def configure_env() -> None:
    os.environ["SKILLOPT_EVA_TASK_PACKAGE_ROOT"] = str(SOURCE)
    config = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            config[key.strip()] = value.strip().strip('"').strip("'")
    key = config.get("TATU_API_KEY", "")
    base = config.get("TATU_BASE_URL", "").rstrip("/") + "/v1"
    if not key or not base.startswith("https://"):
        raise RuntimeError("Tatu key or base URL is missing")
    # Both optimizer and agent use the verified OpenAI-compatible route.
    os.environ["MODEL_PROVIDER"] = "ai360"
    os.environ["AI360_API_KEY"] = key
    os.environ["AI360_BASE_URL"] = base
    os.environ["AI360_MODEL"] = "gpt-5.2"
    os.environ["OPENAI_API_KEY"] = key
    os.environ["OPENAI_API_BASE"] = base
    os.environ["OPENAI_BASE_URL"] = base
    os.environ["TATU_MODEL"] = "gpt-5.2"
    os.environ["SKILLOPT_MODEL"] = "gpt-5.2"
    os.environ["BENCHMARK_MODEL"] = "ai360/gpt-5.2"
    os.environ["SKILLOPT_EVA_AGENT_INSTALL_TIMEOUT"] = "7200"
    os.environ["PYTHONUNBUFFERED"] = "1"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", action="append", choices=tuple(TASKS))
    args = parser.parse_args()
    configure_env()
    log(f"pipeline started; source_commit={(SOURCE / 'SOURCE_COMMIT').read_text().strip()}")
    for task in (args.task or TASKS):
        splits = TASKS[task]
        try:
            run_task(task, splits)
        except Exception as exc:
            log(f"{task}: pipeline exception {exc!r}")
            write_json(RUN_ROOT / "pipeline_errors" / f"{task}.json", {"error": repr(exc), "traceback": traceback.format_exc()})
    log("pipeline finished")


if __name__ == "__main__":
    main()
