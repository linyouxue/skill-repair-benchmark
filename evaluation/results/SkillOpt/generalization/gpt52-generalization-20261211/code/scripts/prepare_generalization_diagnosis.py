#!/usr/bin/env python3
"""Expose the public, train-only diagnosis packet to the SkillOpt adapter."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def prepare(run_id: str, task: str) -> Path:
    source = ROOT / "generalization-source" / task / "diagnosis"
    if not (source / "index.json").is_file():
        raise FileNotFoundError(source)
    output = ROOT / "experiments" / run_id / "diagnosis" / task
    rollout = output / "provided_rollout"
    (rollout / "verifier").mkdir(parents=True, exist_ok=True)
    (rollout / "trajectory").mkdir(parents=True, exist_ok=True)

    feedback = source / "outputs" / "allowed_feedback.json"
    shutil.copy2(feedback, rollout / "verifier" / "test-stdout.txt")
    llm = source / "records" / "llm_trajectory.jsonl"
    if llm.is_file():
        shutil.copy2(llm, rollout / "trajectory" / llm.name)
    index = json.loads((source / "index.json").read_text(encoding="utf-8"))
    payload = {
        "task_id": task,
        "method_id": "provided-train-diagnosis",
        "rollout_id": str(index.get("rollout_id") or index.get("run_id") or "provided"),
        "rollout_dir": str(rollout),
        "task_passed": False,
        "comparable": False,
        "summary": "Public train/repair diagnosis packet; source files are under generalization-source/<task>/diagnosis.",
        "verifier_result": json.loads(feedback.read_text(encoding="utf-8")),
        "source_commit": (ROOT / "generalization-source" / "SOURCE_COMMIT").read_text().strip(),
        "training_only": True,
    }
    target = output / "benchmark_result.json"
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--task", action="append", required=True)
    args = parser.parse_args()
    for task in args.task:
        print(prepare(args.run_id, task))
