#!/usr/bin/env python3
"""Resume a saved second repair round after an infrastructure interruption."""
from __future__ import annotations

import json
import argparse
import shutil
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.common.bundles import write_bundle_diff  # noqa: E402
from adapters.common.diagnosis_report import write_method_diagnosis_report  # noqa: E402
from adapters.common.executor_api import run_method_skill, write_json  # noqa: E402
from adapters.common.repair_loop import score_benchmark_result  # noqa: E402
from scripts.patch_generalization_runtime import patch  # noqa: E402
from scripts.run_generalization_pipeline import RUN_ID, RUN_ROOT, configure_env, healthy  # noqa: E402
from scripts.run_method import SAME_TASK_GATE_LEAKAGE, _collect_rejected_proposal  # noqa: E402


def read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main(task: str = "paper-anonymizer") -> int:
    configure_env()
    if task == "flink-query":
        import os
        os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
    method = RUN_ROOT / "methods" / "skillopt" / task
    failed = read(method / "method_result.json")
    if failed.get("error_category") != "method_generation_failed":
        raise RuntimeError("Expected the recorded infrastructure-invalid method result")
    round_1 = method / "workspace" / "round_1"
    round_2 = method / "workspace" / "round_2"
    first = read(round_1 / "decision.json")
    if first.get("decision") != "revert":
        raise RuntimeError("Unexpected repair history; refusing automatic recovery")
    second_path = round_2 / "decision.json"
    second = read(second_path) if second_path.exists() else {
        "candidate_id": f"{task}-round-2-candidate-1", "gate_attempts": [],
    }
    candidate = round_2 / "candidate_skill"
    runtime = RUN_ROOT / "runtime_tasks" / task
    patch(task, runtime)
    if not candidate.is_dir():
        from adapters.skillopt_adapter.runner import generate_candidate_skill
        evidence = read(round_2 / "evidence_bundle.json")
        rejected = _collect_rejected_proposal(round_1, 1, "gate_no_improve")
        print(f"[recovery] {task}: resuming second-round candidate generation", flush=True)
        generate_candidate_skill(
            task_id=task, workspace=round_2, before_skill=method / "best_skill",
            after_skill=method / "after_skill",
            baseline_result=RUN_ROOT / "baseline" / "original-skill" / task / "benchmark_result.json",
            run_id=RUN_ID, repair_round=2, allow_overwrite=True,
            rejected_buffer=[rejected] if rejected else [],
            evidence_paths=[(e["label"], Path(e["result_path"])) for e in evidence["entries"]],
        )
        shutil.copytree(method / "after_skill", candidate)
        write_json(round_2 / "candidate_manifest.json", {
            "candidate_id": second["candidate_id"], "task_id": task, "repair_round": 2,
            "skill_bundle": str(candidate), "generated_from": str(method / "best_skill"),
            "optimization_manifest": str(round_2 / "optimization_manifest.json"),
        })

    selected = None
    recovery_attempts = []
    for attempt in (1, 2):
        print(f"[recovery-gate] {task} round=2 attempt={attempt}/2", flush=True)
        try:
            result = run_method_skill(
                task_id=task, method_id="skillopt", run_id=RUN_ID,
                skill_bundle=candidate, task_root_override=runtime,
                stage=f"round-2-recovery-gate-attempt-{attempt}",
                persist_method_result=False,
            )
        except Exception as exc:
            result = {"execution_ok": False, "comparable": False,
                      "termination_reason": "infrastructure_error",
                      "error_category": "evaluation_exception", "error": repr(exc),
                      "traceback": traceback.format_exc()}
        attempt_path = round_2 / "gate_attempts" / f"recovery_attempt_{attempt}.json"
        write_json(attempt_path, result)
        recovery_attempts.append({"attempt": attempt, "path": str(attempt_path),
                                  "valid": healthy(result), "rollout_id": result.get("rollout_id")})
        print(f"[recovery-gate] valid={healthy(result)} reason={result.get('termination_reason')} reward={result.get('reward')}", flush=True)
        if healthy(result):
            selected = result
            break

    baseline = read(RUN_ROOT / "baseline" / "original-skill" / task / "benchmark_result.json")
    if not healthy(baseline):
        raise RuntimeError("Train baseline is not comparable")
    original_error = method / "method_result.infrastructure_failed.json"
    if original_error.exists():
        raise FileExistsError(original_error)
    shutil.copy2(method / "method_result.json", original_error)
    for name in ("decision", "gate_result"):
        source = round_2 / f"{name}.json"
        if source.exists():
            shutil.copy2(source, round_2 / f"{name}.infrastructure_failed.json")

    improved = bool(selected and (
        score_benchmark_result(selected) > score_benchmark_result(baseline) + 1e-12
        or (selected.get("task_passed") is True and baseline.get("task_passed") is not True)
    ))
    best = method / "best_skill"
    if improved:
        shutil.rmtree(best)
        shutil.copytree(candidate, best)
    final = selected if improved else baseline
    decision = {
        "round": 2, "candidate_id": second.get("candidate_id"),
        "decision": "keep" if improved else "revert",
        "reason": "recovered_gate_improved" if improved else (
            "recovered_gate_no_improve" if selected else "gate_infrastructure_failed_retain_prior_best"
        ),
        "score": score_benchmark_result(selected) if selected else None,
        "best_score": score_benchmark_result(final),
        "passed": selected.get("task_passed") if selected else None,
        "comparable": selected.get("comparable") if selected else False,
        "gate_attempts": second.get("gate_attempts", []) + recovery_attempts,
        "recovery_note": "No held-out group was used to select the Skill.",
    }
    write_json(round_2 / "decision.json", decision)
    if selected:
        write_json(round_2 / "gate_result.json", selected)
    after = method / "after_skill"
    if after.exists():
        shutil.rmtree(after)
    shutil.copytree(best, after)
    write_bundle_diff(method / "before_skill", after, method / "diff.patch")
    rounds = [first, decision]
    write_json(method / "workspace" / "repair_loop.json", {
        "rounds": rounds, "final_best_score": score_benchmark_result(final),
        "final_best_passed": final.get("task_passed") is True,
        "same_task_gate": True, "same_task_gate_leakage": SAME_TASK_GATE_LEAKAGE,
        "recovered_from": str(original_error),
    })
    payload = dict(final)
    payload.update({"repair_loop": rounds, "gated_best": True,
                    "same_task_gate_leakage": SAME_TASK_GATE_LEAKAGE,
                    "infrastructure_recovery": {"attempts": recovery_attempts,
                                                "selected_round_2": improved}})
    write_json(method / "method_result.json", payload)
    if payload.get("rollout_id"):
        write_json(method / "rollout_pointer.json", {
            "method_id": "skillopt", "rollout_id": payload["rollout_id"],
            "selected_by_gate": True,
        })
    write_method_diagnosis_report(run_id=RUN_ID, method_id="skillopt", task_id=task)
    print(f"[recovery] selected_round_2={improved} comparable={healthy(payload)} reward={payload.get('reward')}", flush=True)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", default="paper-anonymizer", choices=("paper-anonymizer", "reserves-at-risk-calc", "flink-query"))
    raise SystemExit(main(parser.parse_args().task))
