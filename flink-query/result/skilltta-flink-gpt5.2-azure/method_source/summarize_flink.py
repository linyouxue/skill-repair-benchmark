"""Inventory all original and replacement attempts without adopting scores."""
import json
from pathlib import Path

from audit_rollout import ROOT
from run_flink_matrix import SPLITS, atomic_json


def main():
    audit_dir = ROOT / "audit"
    matrix_path = audit_dir / "matrix.json"
    matrix = json.loads(matrix_path.read_text()) if matrix_path.exists() else {}
    groups = {}
    attempts = []
    for split in SPLITS:
        reference = audit_dir / f"reference-{split}/accuracy.json"
        report = json.loads(reference.read_text()) if reference.exists() else {}
        groups[split] = {
            "planned": 3,
            "reference_accuracy": report.get("accuracy"),
            "reference_exit_code": int(reference.with_name("exit_code").read_text()) if reference.exists() else None,
            "recorded_slot_reviews": sum(key.startswith(split + "-") for key in matrix),
        }
        jobs = ROOT / "rollouts" / split / "jobs/skilltta"
        for job in sorted(jobs.glob("skilltta-flink-*")):
            result_file = job / "benchmark_result.json"
            result = json.loads(result_file.read_text()) if result_file.exists() else {}
            attempt_id = job.name
            trace = audit_dir / f"wire-{attempt_id}.jsonl"
            requests = [json.loads(row) for row in trace.read_text().splitlines()] if trace.exists() else []
            review = audit_dir / f"review-{attempt_id}.json"
            attempts.append({
                "split": split,
                "attempt": attempt_id,
                "has_formal_result": bool(result),
                "reward_raw": result.get("reward"),
                "task_passed_raw": result.get("task_passed"),
                "execution_ok": result.get("execution_ok"),
                "error_category": result.get("error_category"),
                "matched_xhigh_requests": sum(row.get("reasoning_effort") == "xhigh" and row.get("status_code") == 200 for row in requests),
                "transport_records": len(requests),
                "bundle": str(job.relative_to(ROOT)),
                "review": str(review.relative_to(ROOT)) if review.exists() else None,
            })
    atomic_json(audit_dir / "progress.json", {
        "model": "gpt-5.2@AZUREOPENAI-default",
        "reasoning_effort": "xhigh",
        "planned_slots": 12,
        "groups": groups,
        "slots": matrix,
        "attempts": attempts,
    })


if __name__ == "__main__":
    main()
