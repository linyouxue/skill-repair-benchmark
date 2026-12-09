#!/usr/bin/env python3
"""Run one SkillTTA paper rollout through BenchmarkExecutor."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from benchmark_executor import BenchmarkExecutor

EXPECTED_BASE_URL = "https://maas.tatucloud.com/deployer/coding_tatu/v1"
EXPECTED_MODEL = "vllm/gpt-5.2@AIHUBMIX-default"
EXPECTED_REASONING_PROFILE = "xhigh"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def bundle_manifest(root: Path) -> dict[str, str]:
    files = sorted(p for p in root.rglob("*") if p.is_file())
    if not files or any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError("Skill bundle is empty or contains a symlink")
    if not any(p.name == "SKILL.md" for p in files):
        raise ValueError("Skill bundle has no SKILL.md")
    return {p.relative_to(root).as_posix(): sha256(p) for p in files}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("train", "group_01", "group_02", "group_03", "group_04"), required=True)
    parser.add_argument("--rollout-id", required=True)
    parser.add_argument("--tasks-root", type=Path, required=True)
    parser.add_argument("--jobs-root", type=Path, required=True)
    parser.add_argument("--skill-bundle", type=Path, required=True)
    parser.add_argument("--method-id", default="skilltta")
    args = parser.parse_args()

    model = os.environ.get("BENCHMARK_MODEL", "")
    base_url = os.environ.get("BENCHFLOW_PROVIDER_BASE_URL", "")
    reasoning_profile = os.environ.get("BENCHMARK_REASONING_PROFILE", "")
    if (
        model != EXPECTED_MODEL
        or base_url != EXPECTED_BASE_URL
        or reasoning_profile != EXPECTED_REASONING_PROFILE
    ):
        raise ValueError("Benchmark model route, endpoint, or reasoning effort does not match the run plan")
    api_key = os.environ.get("BENCHFLOW_PROVIDER_API_KEY", "")
    openai_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key or api_key != openai_key:
        raise ValueError("Required provider credentials are missing or inconsistent")

    tasks_root = args.tasks_root.expanduser().resolve(strict=True)
    skill_bundle = args.skill_bundle.expanduser().resolve(strict=True)
    manifest = bundle_manifest(skill_bundle)
    rollout_dir = args.jobs_root.expanduser().resolve() / args.method_id / args.rollout_id
    if rollout_dir.exists():
        raise FileExistsError(f"Refusing to overwrite existing rollout directory: {rollout_dir}")

    executor = BenchmarkExecutor(
        tasks_root=tasks_root,
        jobs_root=args.jobs_root,
        model=model,
        reasoning_effort=reasoning_profile,
        experimental_text_only_retry_limit=3,
        protocol="skillrepair-v1",
    )
    result = executor.run(
        task_id="paper-anonymizer",
        condition="method-skill",
        method_id=args.method_id,
        stage=args.split,
        rollout_id=args.rollout_id,
        skill_bundle=skill_bundle,
    )
    result_data: dict[str, Any] = result.to_dict()
    report = {
        "task_id": "paper-anonymizer",
        "split": args.split,
        "method_id": args.method_id,
        "rollout_id": args.rollout_id,
        "condition": "method-skill",
        "protocol": "skillrepair-v1",
        "model": model,
        "base_url": base_url,
        "reasoning_effort": reasoning_profile,
        "reasoning_effort_profile": reasoning_profile,
        "max_parent_iterations_per_step": 60,
        "text_only_retry_limit_per_step": 3,
        "skill_bundle_path": str(skill_bundle),
        "skill_bundle_sha256": manifest,
        "execution_ok": result.execution_ok,
        "task_passed": result.task_passed,
        "trajectory_complete": result.trajectory_complete,
        "iteration_accounting_complete": result.iteration_accounting_complete,
        "result": result_data,
    }
    rollout_dir.mkdir(parents=True, exist_ok=True)
    (rollout_dir / "skilltta_rollout_summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({k: report[k] for k in (
        "task_id", "split", "method_id", "rollout_id", "model", "reasoning_effort_profile",
        "execution_ok", "task_passed", "trajectory_complete", "iteration_accounting_complete"
    )}, ensure_ascii=False), flush=True)
    if not result.execution_ok or result.task_passed is None:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
