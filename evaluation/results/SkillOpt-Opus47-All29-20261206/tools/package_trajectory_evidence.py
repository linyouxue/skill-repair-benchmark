#!/usr/bin/env python3
"""Copy the exact Opus 4.7 before/after rollouts named by this submission.

Usage: python tools/package_trajectory_evidence.py SOURCE_WORKSPACE PACKAGE_DIR [--dry-run]
The source workspace is the directory containing experiments/. The script
never runs an agent or changes a score; it only copies existing run evidence.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import shutil
from pathlib import Path

JOB_FILES = (
    "executor_request.json",
    "benchmark_result.json",
    "result.json",
    "timing.json",
    "rewards.jsonl",
    "results.jsonl",
    "trajectory/acp_trajectory.jsonl",
    "trajectory/llm_trajectory.jsonl",
    "trajectory/llm_trajectory.jsonl.gz",
    "verifier/reward.txt",
    "verifier/ctrf.json",
    "verifier/test-stdout.txt",
)
GOLD15_RUN = "opus47-15-skillopt-opus47-tatu-20261008"


def read_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return data


def source_path(workspace: Path, value: str) -> Path:
    path = (workspace / value).resolve()
    if not path.is_relative_to(workspace):
        raise ValueError(f"Source path escapes workspace: {value}")
    return path


def original_job(workspace: Path, task: dict) -> Path:
    task_id = task["task_id"]
    run_id = GOLD15_RUN if task_id == "jpg-ocr-stat" else task["source_run_id"]
    run_root = workspace / "experiments" / run_id
    pointer = read_json(run_root / "baseline" / "original-skill" / task_id / "rollout_pointer.json")
    job = run_root / "jobs" / "baseline-original-skill" / pointer["rollout_id"]
    if not job.is_dir():
        raise FileNotFoundError(f"Original rollout absent for {task_id}: {job}")
    return job


def healthy_candidate(job: Path, task_id: str) -> bool:
    result_file = job / "benchmark_result.json"
    acp_file = job / "trajectory" / "acp_trajectory.jsonl"
    if not result_file.is_file() or not acp_file.is_file() or acp_file.stat().st_size == 0:
        return False
    result = read_json(result_file)
    return result.get("task_id") == task_id and result.get("execution_ok") is True


def repaired_job(workspace: Path, task: dict) -> tuple[Path, str]:
    task_id = task["task_id"]
    final = source_path(workspace, task["final_rollout"])
    if "/jobs/skillopt/" in final.as_posix():
        if not healthy_candidate(final, task_id):
            raise ValueError(f"Selected repaired rollout is not healthy: {final}")
        return final, "selected_final"

    candidates = [
        source_path(workspace, item["rollout_dir"])
        for item in task.get("rollouts", [])
        if item.get("valid") is True and item.get("rollout_dir")
    ]
    if not candidates:
        jobs_root = workspace / "experiments" / task["source_run_id"] / "jobs" / "skillopt"
        candidates = list(jobs_root.glob(f"{task_id}-skillopt-*"))
    valid = sorted(
        (job for job in candidates if healthy_candidate(job, task_id)),
        key=lambda job: job.name,
    )
    if not valid:
        raise FileNotFoundError(f"No healthy repaired candidate rollout for {task_id}")
    return valid[-1], "rejected_candidate_final_result_is_original"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_job(job: Path, task_id: str) -> dict:
    meta = read_json(job / "benchmark_result.json")
    if meta.get("task_id") != task_id or meta.get("rollout_id") != job.name:
        raise ValueError(f"Rollout identity mismatch: {job}")
    if meta.get("execution_ok") is not True:
        raise ValueError(f"Unhealthy selected rollout: {job}")
    files = {}
    for relative in JOB_FILES:
        path = job / relative
        if path.is_file():
            files[relative] = {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
    if not files.get("trajectory/acp_trajectory.jsonl", {}).get("bytes"):
        raise ValueError(f"Missing ACP trajectory: {job}")
    return {
        "rollout_id": job.name,
        "condition": read_json(job / "executor_request.json").get("condition"),
        "model": meta.get("model"),
        "task_passed": meta.get("task_passed"),
        "reward": meta.get("reward"),
        "execution_ok": meta.get("execution_ok"),
        "files": files,
    }


def gzip_copy(source: Path, target: Path) -> None:
    """Archive an uncompressed JSONL file without changing its content."""
    with source.open("rb") as input_file, target.open("wb") as output_file:
        with gzip.GzipFile(filename="", mode="wb", fileobj=output_file, mtime=0) as archive:
            shutil.copyfileobj(input_file, archive, length=1024 * 1024)


def copy_job_files(source: Path, dest: Path, source_files: dict) -> dict:
    repository_files = {}
    for relative in source_files:
        if relative in ("results.jsonl", "trajectory/llm_trajectory.jsonl"):
            archive_relative = relative + ".gz"
            if archive_relative in source_files:
                continue
            target = dest / archive_relative
            target.parent.mkdir(parents=True, exist_ok=True)
            gzip_copy(source / relative, target)
        else:
            archive_relative = relative
            target = dest / archive_relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / relative, target)
        repository_files[archive_relative] = {
            "bytes": target.stat().st_size,
            "sha256": sha256_file(target),
        }
    return repository_files


def copy_repaired_skill(workspace: Path, package: Path, entry: dict) -> None:
    task_id = entry["task_id"]
    repaired = entry["repaired_run"]
    job = source_path(workspace, repaired["source"])
    request = read_json(job / "executor_request.json")
    bundle_value = request.get("skill_bundle")
    if not isinstance(bundle_value, str) or not bundle_value:
        raise ValueError(f"No repaired Skill bundle in executor request: {task_id}")
    bundle = Path(bundle_value).resolve()
    if not bundle.is_relative_to(workspace) or not bundle.is_dir():
        raise ValueError(f"Repaired Skill bundle missing/outside workspace: {task_id}")
    target = package / "tasks" / task_id / "repaired_run" / "skills"
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite repaired Skill snapshot: {target}")
    shutil.copytree(bundle, target, ignore=shutil.ignore_patterns(".DS_Store", "__pycache__"))
    manifest = request.get("skill_bundle_manifest") or {}
    file_count = sum(1 for item in target.rglob("*") if item.is_file())
    if file_count != manifest.get("skill_bundle_file_count"):
        raise ValueError(f"Repaired Skill file count mismatch: {task_id}")
    repaired["skill_bundle_source"] = bundle.relative_to(workspace).as_posix()
    repaired["repository_skill_bundle"] = f"tasks/{task_id}/repaired_run/skills"
    repaired["skill_bundle_manifest"] = manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_workspace", type=Path)
    parser.add_argument("package_dir", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--add-skills-only", action="store_true")
    args = parser.parse_args()
    workspace = args.source_workspace.resolve()
    package = args.package_dir.resolve()
    if args.add_skills_only:
        index_path = package / "trajectory_evidence_index.json"
        index = read_json(index_path)
        for entry in index["tasks"]:
            copy_repaired_skill(workspace, package, entry)
        index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Copied {len(index['tasks'])} repaired Skill snapshots")
        return
    evidence = read_json(package / "evidence_index.json")
    status = read_json(package / "run_status.json")
    status_by_task = {item["task_id"]: item for item in status["tasks"]}
    if len(evidence["tasks"]) != 29 or len(status_by_task) != 29:
        raise ValueError("Expected exactly 29 tasks in both manifests")

    entries = []
    missing_llm = []
    missing_results = []
    total_bytes = 0
    for task in evidence["tasks"]:
        task_id = task["task_id"]
        original = original_job(workspace, task)
        repaired, repaired_role = repaired_job(workspace, task)
        final = source_path(workspace, task["final_rollout"])
        expected_id = status_by_task[task_id]["rollout_id"]
        if final.name != expected_id:
            raise ValueError(f"Final rollout mismatch for {task_id}: {final.name} != {expected_id}")
        before = inspect_job(original, task_id)
        after = inspect_job(repaired, task_id)
        final_meta = inspect_job(final, task_id)
        if final_meta["reward"] != status_by_task[task_id]["reward"]:
            raise ValueError(f"Score mismatch for {task_id}")
        if before["condition"] not in ("original-skill", "original_skill"):
            raise ValueError(f"Original condition mismatch for {task_id}")
        if after["condition"] not in ("method-skill", "method_skill"):
            raise ValueError(f"Repaired condition mismatch for {task_id}")
        for label, meta in (("original", before), ("repaired", after)):
            if not any(
                path in meta["files"]
                for path in ("trajectory/llm_trajectory.jsonl", "trajectory/llm_trajectory.jsonl.gz")
            ):
                missing_llm.append(f"{task_id}:{label}")
            if "results.jsonl" not in meta["files"]:
                missing_results.append(f"{task_id}:{label}")
            total_bytes += sum(item["bytes"] for item in meta["files"].values())
        entry = {
            "task_id": task_id,
            "selected_result_rollout_id": final.name,
            "repaired_run_role": repaired_role,
            "original_run": {"source": original.relative_to(workspace).as_posix(), **before},
            "repaired_run": {"source": repaired.relative_to(workspace).as_posix(), **after},
        }
        entries.append(entry)
        print(f"{task_id}: {original.name} -> {repaired.name} ({repaired_role})")
    print(f"pairs={len(entries)} total_source_bytes={total_bytes} missing_llm={len(missing_llm)} missing_results={len(missing_results)}")
    if missing_llm:
        print("missing_llm: " + ", ".join(missing_llm))
    if missing_results:
        print("missing_results: " + ", ".join(missing_results))
    if args.dry_run:
        return
    if missing_llm or missing_results:
        raise ValueError("Required model trajectory evidence is incomplete; no files copied")

    for entry in entries:
        task_dir = package / "tasks" / entry["task_id"]
        for label in ("original_run", "repaired_run"):
            info = entry[label]
            src = source_path(workspace, info["source"])
            dest = task_dir / label
            if dest.exists():
                raise FileExistsError(f"Refusing to overwrite existing evidence: {dest}")
            info["repository_files"] = copy_job_files(src, dest, info["files"])
            info["repository_path"] = f"tasks/{entry['task_id']}/{label}"
        copy_repaired_skill(workspace, package, entry)
    index = {
        "schema_version": "skillopt-opus47-trajectory-evidence-v1",
        "task_count": len(entries),
        "original_run_count": len(entries),
        "repaired_run_count": len(entries),
        "source_workspace": "external local experiment workspace; source paths below are provenance only",
        "tasks": entries,
    }
    (package / "trajectory_evidence_index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
