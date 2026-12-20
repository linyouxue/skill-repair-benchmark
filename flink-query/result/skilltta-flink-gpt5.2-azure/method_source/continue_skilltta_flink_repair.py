#!/usr/bin/env python3
"""Continue SkillTTA repair round 2 from a preserved partial method attempt."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path
from typing import Any

BASE_URL = "https://maas.tatucloud.com/deployer/coding_tatu/v1"
MODEL = "gpt-5.2@AZUREOPENAI-default"
DELIVERED_MODEL = "gpt-5.2-2025-12-11"
REASONING_EFFORT = "xhigh"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def file_map(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): sha256(p)
        for p in sorted(root.rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {name}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--method-source", type=Path, required=True)
    parser.add_argument("--runner-source", type=Path, required=True)
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--task-prompt", type=Path, required=True)
    parser.add_argument("--failure-output", type=Path, required=True)
    parser.add_argument("--allowed-feedback", type=Path, required=True)
    parser.add_argument("--execution-metadata", type=Path, required=True)
    parser.add_argument("--parent-attempt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    core = load_module("skilltta_original", args.method_source.resolve())
    runner = load_module("skilltta_flink_runner", args.runner_source.resolve())
    parent = args.parent_attempt.resolve(strict=True)
    output = args.output.resolve()
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite continuation output {output}")
    parent_skills = parent / "working_skills"
    parent_evidence = parent / "method_evidence"
    if not (parent_evidence / "diagnosis.json").is_file():
        raise FileNotFoundError("Parent attempt has no completed diagnosis")
    if not (parent_evidence / "repair_round_1.json").is_file():
        raise FileNotFoundError("Parent attempt has no completed repair round 1")
    if (parent_evidence / "repair_round_2.json").exists():
        raise FileExistsError("Parent attempt already has a completed repair round 2")

    output.mkdir(parents=True, exist_ok=False)
    skills = output / "working_skills"
    evidence = output / "method_evidence"
    shutil.copytree(parent_skills, skills)
    shutil.copytree(parent_evidence, evidence)
    shutil.copy2(parent / "input_provenance.json", output / "input_provenance.json")
    (output / "parent_attempt.json").write_text(
        json.dumps(
            {
                "continuation_attempt": "r003",
                "parent_attempt": "r002",
                "reason": "r002 terminated with SIGTERM while repair round 2 had no provider response",
                "completed_stages_reused": ["synthesis-r0", "diagnosis-r0", "repair-r1"],
                "repeated_stage": "repair-r2",
                "previous_attempts_preserved": ["r001", "r002"],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    prompt_path = args.task_prompt.resolve()
    prompt = prompt_path.read_text(encoding="utf-8")
    training = {
        "actual_baseline_output": args.failure_output.resolve().read_text(encoding="utf-8"),
        "allowed_per_job_feedback": json.loads(
            args.allowed_feedback.resolve().read_text(encoding="utf-8")
        ),
        "execution_metadata": json.loads(
            args.execution_metadata.resolve().read_text(encoding="utf-8")
        ),
    }
    diagnosis = json.loads((parent_evidence / "diagnosis.json").read_text(encoding="utf-8"))
    credential = core.read_env(args.env.resolve()).get("WML_API_KEY", "")
    caller = runner.AuditedCaller(credential, evidence / "model_calls")
    repair = core.model_json(
        caller,
        "repair-r2-resume-r003",
        "iterative_repair",
        "You are the iterative repair stage of SkillTTA. Return strict JSON only.",
        {
            "repair_round": 2,
            "task_prompt": prompt,
            "diagnosis": diagnosis,
            "training_failure_evidence": training,
            "current_skill_files": core.text_files(skills),
            "instruction": (
                "Repair or self-review the reusable Skill bundle from the diagnosis and repair-set evidence. "
                "Preserve unrelated correct guidance and attachments. Do not solve the end task or hard-code "
                "answers. Return keys updates, rationale, residual_risks. updates maps only existing relative "
                "file paths to complete replacement text; use an empty object if no change is warranted."
            ),
        },
    )
    repair["applied_updates"] = core.apply_updates(skills, repair.get("updates", {}))
    core.write_json(evidence / "repair_round_2.json", repair)

    target = output / "repaired_skill"
    shutil.copytree(skills, target)
    manifest = file_map(target)
    core.write_json(output / "candidate_sha256.json", manifest)
    core.write_json(
        output / "adapter_audit.json",
        {
            "method": "SkillTTA retrieval + temporary synthesis + training-evidence diagnosis + two iterative repair rounds",
            "task_id": "flink-query",
            "model": MODEL,
            "delivered_model": DELIVERED_MODEL,
            "reasoning_effort": REASONING_EFFORT,
            "base_url": BASE_URL,
            "retrieved_examples": core.RETRIEVALS["flink-query"],
            "logical_model_stages_completed": 4,
            "provider_calls_completed_in_parent": 3,
            "provider_calls_completed_in_continuation": 1,
            "interrupted_provider_attempts": [
                "r001/synthesis-r0/attempt-001",
                "r002/repair-r2/attempt-001",
            ],
            "changed_files_by_round": [
                json.loads((parent_evidence / "repair_round_1.json").read_text()).get("applied_updates"),
                repair.get("applied_updates"),
            ],
            "holdout_splits_read": [],
            "gold_read": False,
            "verifier_read": False,
            "credential_logged": False,
            "candidate_sha256": manifest,
        },
    )
    core.write_json(
        output / "response.json",
        {
            "method": "SkillTTA",
            "parent_attempt": "r002",
            "diagnosis": diagnosis,
            "round_summaries": [
                {
                    "round": 1,
                    "applied_updates": json.loads(
                        (parent_evidence / "repair_round_1.json").read_text()
                    ).get("applied_updates"),
                },
                {"round": 2, "applied_updates": repair.get("applied_updates"), "rationale": repair.get("rationale")},
            ],
        },
    )
    print(json.dumps({"output": str(output), "skill_files": len(manifest), "round2_resumed": True}))


if __name__ == "__main__":
    main()
