#!/usr/bin/env python3
"""Connect uploaded run files and generated timelines to the 29-task index."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: link_trajectory_evidence.py PACKAGE_DIR")
    package = Path(sys.argv[1]).resolve()
    evidence_path = package / "evidence_index.json"
    uploaded_path = package / "trajectory_evidence_index.json"
    timelines_path = package / "trajectory_timelines" / "trajectory_timeline_index.json"
    evidence = read_json(evidence_path)
    uploaded = read_json(uploaded_path)
    timelines = read_json(timelines_path)
    if len(evidence["tasks"]) != 29 or len(uploaded["tasks"]) != 29:
        raise ValueError("Expected 29 tasks in both indexes")
    timeline_by_key = {}
    for item in timelines["trajectories"]:
        key = (item["task_id"], item["label"], item["run_id"])
        if key in timeline_by_key:
            raise ValueError(f"Duplicate timeline: {key}")
        timeline_by_key[key] = item["output"]
    if len(timeline_by_key) != 58:
        raise ValueError("Expected 58 unique before/after timelines")

    uploaded_by_task = {item["task_id"]: item for item in uploaded["tasks"]}
    status_by_task = {item["task_id"]: item for item in read_json(package / "run_status.json")["tasks"]}
    rows = [
        "# Opus 4.7 trajectory pairs",
        "",
        "Each task links to the exact original run and one repaired candidate run. A reverted candidate is shown for audit, while the selected result remains the original run. Compressed LLM trajectories and training rows can be decompressed without changing their JSONL content.",
        "",
        "| Task | Original ACP | Repaired ACP | Candidate Skill | Before timeline | After timeline | Selected result |",
        "|---|---|---|---|---|---|---|",
    ]
    for task in evidence["tasks"]:
        task_id = task["task_id"]
        entry = uploaded_by_task[task_id]
        linked = {}
        for label, slot in (("before", "original_run"), ("after", "repaired_run")):
            run = entry[slot]
            key = (task_id, label, run["rollout_id"])
            timeline = timeline_by_key[key]
            if not (package / timeline).is_file():
                raise FileNotFoundError(timeline)
            run["timeline"] = timeline
            root = run["repository_path"]
            linked[slot] = {
                "rollout_id": run["rollout_id"],
                "run_root": root,
                "acp_trajectory": f"{root}/trajectory/acp_trajectory.jsonl",
                "llm_trajectory_gzip": f"{root}/trajectory/llm_trajectory.jsonl.gz",
                "results_jsonl_gzip": f"{root}/results.jsonl.gz",
                "benchmark_result": f"{root}/benchmark_result.json",
                "timeline": timeline,
            }
        linked["repaired_run_role"] = entry["repaired_run_role"]
        linked["selected_result_rollout_id"] = entry["selected_result_rollout_id"]
        linked["repaired_skill_bundle"] = entry["repaired_run"]["repository_skill_bundle"]
        task["repository_evidence"] = linked
        before = linked["original_run"]
        after = linked["repaired_run"]
        selected = "repaired" if entry["repaired_run_role"] == "selected_final" else "original (reverted)"
        score = status_by_task[task_id]["reward"]
        rows.append(
            f"| `{task_id}` | [ACP]({before['acp_trajectory']}) | [ACP]({after['acp_trajectory']}) | "
            f"[Skill]({linked['repaired_skill_bundle']}) | "
            f"[Before]({before['timeline']}) | [After]({after['timeline']}) | {selected}, {score} |"
        )
    evidence["repository_evidence_index"] = "trajectory_evidence_index.json"
    evidence["source_path_policy"] = "experiments/... paths preserve local provenance; repository_evidence paths are available in this package"
    write_json(evidence_path, evidence)
    write_json(uploaded_path, uploaded)
    (package / "TRAJECTORIES.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"Linked {len(uploaded_by_task)} task pairs and {len(timeline_by_key)} timelines")


if __name__ == "__main__":
    main()
