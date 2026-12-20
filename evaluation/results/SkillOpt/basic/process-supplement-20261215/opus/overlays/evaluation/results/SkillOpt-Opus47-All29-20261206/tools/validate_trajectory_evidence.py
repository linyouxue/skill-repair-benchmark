#!/usr/bin/env python3
"""Validate the uploaded 29 paired runs, compressed traces, and timelines."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path

KEY_PATTERNS = {
    "openai_style": re.compile(rb"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{25,}"),
    "google_style": re.compile(rb"AIza[A-Za-z0-9_-]{30,}"),
    "github_style": re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"),
    "aws_style": re.compile(rb"AKIA[A-Z0-9]{16}"),
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_line(line: bytes, path: Path, secrets: list[bytes]) -> None:
    for label, pattern in KEY_PATTERNS.items():
        if pattern.search(line):
            raise ValueError(f"Possible {label} credential in {path}")
    if any(secret in line for secret in secrets):
        raise ValueError(f"Configured credential found in {path}")


def jsonl_lines(path: Path, secrets: list[bytes], training: bool = False) -> int:
    opener = gzip.open if path.suffix == ".gz" else open
    count = 0
    with opener(path, "rb") as handle:
        for line in handle:
            if not line.strip():
                continue
            count += 1
            value = json.loads(line)
            scan_line(line, path, secrets)
            if training:
                if value.get("info", {}).get("training_ready") is not True:
                    raise ValueError(f"Training row is not ready: {path}")
                if not all(value.get(key) for key in ("prompt", "completion", "trajectory")):
                    raise ValueError(f"Incomplete training row: {path}")
                if value.get("token_usage", {}).get("total_tokens", 0) <= 0:
                    raise ValueError(f"Training row lacks provider token usage: {path}")
    if count == 0:
        raise ValueError(f"Empty JSONL: {path}")
    return count


def configured_secrets(path: Path | None) -> list[bytes]:
    if path is None:
        return []
    secrets = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split("=", 1)
        if not any(word in key.upper() for word in ("KEY", "TOKEN", "SECRET", "PASSWORD")):
            continue
        value = value.strip().strip('"\'')
        if len(value) >= 16:
            secrets.append(value.encode("utf-8"))
    return secrets


def validate(package: Path, secrets: list[bytes]) -> dict:
    evidence = read_json(package / "evidence_index.json")
    uploaded = read_json(package / "trajectory_evidence_index.json")
    timeline_index = read_json(package / "trajectory_timelines" / "trajectory_timeline_index.json")
    status = read_json(package / "run_status.json")
    if len(evidence["tasks"]) != len(uploaded["tasks"]) or len(uploaded["tasks"]) != 29:
        raise ValueError("Expected 29 task records in both evidence indexes")
    if len(timeline_index["trajectories"]) != 58:
        raise ValueError("Expected 58 timeline entries")
    timeline_by_key = {}
    for row in timeline_index["trajectories"]:
        key = (row["task_id"], row["label"])
        if key in timeline_by_key:
            raise ValueError(f"Duplicate timeline label for {key}")
        timeline_by_key[key] = row
        if not (package / row["output"]).is_file():
            raise FileNotFoundError(package / row["output"])
    evidence_by_task = {row["task_id"]: row for row in evidence["tasks"]}
    status_by_task = {row["task_id"]: row for row in status["tasks"]}
    if len(evidence_by_task) != len(status_by_task) or len(status_by_task) != 29:
        raise ValueError("Duplicate/missing task ID")

    file_count = 0
    acp_events = 0
    llm_events = 0
    training_rows = 0
    rejected = 0
    for entry in uploaded["tasks"]:
        task_id = entry["task_id"]
        source_record = evidence_by_task[task_id]
        repository_evidence = source_record["repository_evidence"]
        if entry["selected_result_rollout_id"] != status_by_task[task_id]["rollout_id"]:
            raise ValueError(f"Selected rollout mismatch: {task_id}")
        if entry["repaired_run_role"] != "selected_final":
            rejected += 1
            if entry["selected_result_rollout_id"] != entry["original_run"]["rollout_id"]:
                raise ValueError(f"Revert does not select original: {task_id}")
        elif entry["selected_result_rollout_id"] != entry["repaired_run"]["rollout_id"]:
            raise ValueError(f"Selected repaired rollout mismatch: {task_id}")
        for label, slot in (("before", "original_run"), ("after", "repaired_run")):
            run = entry[slot]
            root = package / run["repository_path"]
            meta = read_json(root / "benchmark_result.json")
            if meta["rollout_id"] != run["rollout_id"] or meta["task_id"] != task_id:
                raise ValueError(f"Run identity mismatch: {task_id}/{slot}")
            if meta["execution_ok"] is not True or meta["reward"] != run["reward"]:
                raise ValueError(f"Run score/health mismatch: {task_id}/{slot}")
            for relative, expected in run["repository_files"].items():
                path = root / relative
                if not path.is_file() or path.stat().st_size != expected["bytes"]:
                    raise ValueError(f"Missing/size mismatch: {path}")
                if sha256(path) != expected["sha256"]:
                    raise ValueError(f"SHA-256 mismatch: {path}")
                file_count += 1
            acp = root / "trajectory" / "acp_trajectory.jsonl"
            llm = root / "trajectory" / "llm_trajectory.jsonl.gz"
            rows = root / "results.jsonl.gz"
            acp_events += jsonl_lines(acp, secrets)
            llm_events += jsonl_lines(llm, secrets)
            training_rows += jsonl_lines(rows, secrets, training=True)
            expected_timeline = timeline_by_key[(task_id, label)]
            if expected_timeline["run_id"] != run["rollout_id"]:
                raise ValueError(f"Timeline rollout mismatch: {task_id}/{slot}")
            if expected_timeline["source"] != acp.relative_to(package).as_posix():
                raise ValueError(f"Timeline ACP source mismatch: {task_id}/{slot}")
            if run["timeline"] != expected_timeline["output"]:
                raise ValueError(f"Timeline link mismatch: {task_id}/{slot}")
            if repository_evidence[slot]["acp_trajectory"] != expected_timeline["source"]:
                raise ValueError(f"Repository evidence link mismatch: {task_id}/{slot}")
            if slot == "repaired_run":
                skills = package / run["repository_skill_bundle"]
                paths = sorted((p for p in skills.rglob("*") if p.is_file() and not p.is_symlink()), key=lambda p: p.relative_to(skills).as_posix())
                if len(paths) != run["skill_bundle_manifest"]["skill_bundle_file_count"]:
                    raise ValueError(f"Candidate Skill snapshot count mismatch: {task_id}")
                bundle_digest = hashlib.sha256()
                for path in paths:
                    relative = path.relative_to(skills).as_posix().encode("utf-8")
                    contents = path.read_bytes()
                    bundle_digest.update(len(relative).to_bytes(8, "big"))
                    bundle_digest.update(relative)
                    bundle_digest.update(len(contents).to_bytes(8, "big"))
                    bundle_digest.update(contents)
                actual_bundle = "sha256:" + bundle_digest.hexdigest()
                raw_result = read_json(root / "result.json")
                executor = raw_result.get("executor") or raw_result.get("agent_result", {}).get("executor", {})
                expected_bundle = run["skill_bundle_manifest"]["skill_bundle_sha256"]
                if actual_bundle != expected_bundle or actual_bundle != executor.get("skill_bundle_sha256") or actual_bundle != executor.get("observed_skill_bundle_sha256"):
                    raise ValueError(f"Candidate Skill snapshot content mismatch: {task_id}")
    if rejected != 11:
        raise ValueError(f"Expected 11 rejected candidates; found {rejected}")
    text_files_scanned = 0
    for path in package.rglob("*"):
        if not path.is_file() or path.suffix not in {".json", ".md", ".txt", ".py", ".yaml", ".yml"}:
            continue
        with path.open("rb") as handle:
            for line in handle:
                scan_line(line, path, secrets)
        text_files_scanned += 1
    return {
        "valid": True,
        "task_pairs": len(uploaded["tasks"]),
        "original_acp": 29,
        "repaired_acp": 29,
        "markdown_timelines": len(timeline_index["trajectories"]),
        "rejected_candidates": rejected,
        "hashed_run_files": file_count,
        "acp_events": acp_events,
        "llm_events": llm_events,
        "training_rows": training_rows,
        "text_files_scanned": text_files_scanned,
        "configured_credentials_checked": len(secrets),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_dir", type=Path)
    parser.add_argument("--secrets-env", type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.package_dir.resolve(), configured_secrets(args.secrets_env)), indent=2))


if __name__ == "__main__":
    main()
