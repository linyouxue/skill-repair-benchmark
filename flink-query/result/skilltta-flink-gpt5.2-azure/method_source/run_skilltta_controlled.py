#!/usr/bin/env python3
"""Isolated SkillTTA adapter for the controlled repair datasets.

The adapter is invoked by tools/runner.py with exactly one exported request and
one fresh output directory.  It performs retrieval-backed temporary Skill
synthesis, evidence-grounded diagnosis, and two iterative repair rounds.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


BASE_URL = "https://maas.tatucloud.com/deployer/coding_tatu/v1"
MODEL = "gpt-5.2@AZUREOPENAI-default"
DELIVERED_MODEL = "gpt-5.2-2025-12-11"
MAX_TOKENS = 32768
REASONING_EFFORT = "high"

# Deterministic top-3 retrievals previously produced by the packaged SkillTTA
# BigCodeBench index for the same task prompts.  Only the generic BigCodeBench
# examples are sent to the model; no previous repair, Gold, or verifier content
# is loaded or sent.
RETRIEVALS = {
    "dialogue-parser": ["BigCodeBench/398", "BigCodeBench/490", "BigCodeBench/30"],
    "data-to-d3": ["BigCodeBench/640", "BigCodeBench/68", "BigCodeBench/1011"],
    "flink-query": ["BigCodeBench/68", "BigCodeBench/844", "BigCodeBench/721"],
    "manufacturing-equipment-maintenance": [
        "BigCodeBench/764", "BigCodeBench/69", "BigCodeBench/761"
    ],
    "pddl-airport-planning": ["BigCodeBench/676", "BigCodeBench/731", "BigCodeBench/730"],
    "video-silence-remover": ["BigCodeBench/175", "BigCodeBench/54", "BigCodeBench/265"],
    "sec-financial-report": ["BigCodeBench/408", "BigCodeBench/784", "BigCodeBench/381"],
    "fix-build-google-auto": ["BigCodeBench/826", "BigCodeBench/722", "BigCodeBench/906"],
}


def read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def response_text(body: dict[str, Any]) -> str:
    choices = body.get("choices") or []
    if not choices:
        return ""
    content = (choices[0].get("message") or {}).get("content")
    return content.strip() if isinstance(content, str) else ""


def extract_json(text: str) -> dict[str, Any]:
    candidates = re.findall(r"```(?:json)?\s*(.*?)```", text, re.S | re.I) + [text]
    for candidate in candidates:
        candidate = candidate.strip()
        variants = [candidate]
        # Some gateways occasionally return an otherwise valid object with one
        # extra brace between the updates map and the following root keys.
        # Keep this deterministic and narrowly scoped instead of asking the
        # model to regenerate an already completed repair.
        repaired = re.sub(
            r'\}\}\s*,\s*"(rationale|residual_risks)"\s*:',
            r'},"\1":',
            candidate,
            count=1,
        )
        if repaired != candidate:
            variants.append(repaired)
        for variant in variants:
            try:
                value = json.loads(variant)
                if isinstance(value, dict):
                    return value
            except json.JSONDecodeError:
                pass
        start, end = candidate.find("{"), candidate.rfind("}")
        if start >= 0 and end > start:
            try:
                value = json.loads(candidate[start : end + 1])
                if isinstance(value, dict):
                    return value
            except json.JSONDecodeError:
                pass
    raise ValueError("Model response did not contain a JSON object")


class OpenAICompatibleCaller:
    def __init__(self, api_key: str, log_root: Path):
        if not api_key:
            raise ValueError("API_KEY is empty")
        self.api_key = api_key
        self.log_root = log_root

    def call(self, call_id: str, system: str, content: str, stage: str) -> dict[str, Any]:
        directory = self.log_root / call_id
        directory.mkdir(parents=True, exist_ok=True)
        request_path = directory / "request.json"
        response_path = directory / "response.json"
        receipt_path = directory / "receipt.json"
        payload = {
            "model": MODEL,
            "max_completion_tokens": MAX_TOKENS,
            "reasoning_effort": REASONING_EFFORT,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
        }
        request_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        audit = {
            "call_id": call_id,
            "stage": stage,
            "endpoint": f"{BASE_URL}/chat/completions",
            "model": MODEL,
            "max_tokens": MAX_TOKENS,
            "reasoning_effort": REASONING_EFFORT,
            "request_sha256": sha256_bytes(request_path.read_bytes()),
            "request_bytes": request_path.stat().st_size,
            "credential_in_request_file": False,
        }
        write_json(directory / "request_audit.json", audit)
        last_error = ""
        for attempt in range(1, 4):
            config = f'header = "Authorization: Bearer {self.api_key}"\n'.encode("utf-8")
            command = [
                "curl", "--silent", "--show-error", "--connect-timeout", "30",
                "--max-time", "3600", "--config", "-", "--output", str(response_path),
                "--write-out", "%{http_code}",
                "-H", "content-type: application/json", "--data-binary", f"@{request_path}",
                f"{BASE_URL}/chat/completions",
            ]
            started = time.time()
            completed = subprocess.run(command, input=config, capture_output=True)
            elapsed = time.time() - started
            http_code = completed.stdout.decode("ascii", errors="replace").strip()
            if completed.returncode == 0 and http_code == "200":
                body = json.loads(response_path.read_text(encoding="utf-8"))
                if not body.get("error") and response_text(body):
                    delivered = body.get("model")
                    if delivered != DELIVERED_MODEL:
                        raise RuntimeError(f"Unexpected delivered model: {delivered!r}")
                    choice = (body.get("choices") or [{}])[0]
                    write_json(
                        receipt_path,
                        {
                            **audit,
                            "attempt": attempt,
                            "http_status": 200,
                            "elapsed_sec": round(elapsed, 3),
                            "response_model": delivered,
                            "response_id": body.get("id"),
                            "finish_reason": choice.get("finish_reason"),
                            "usage": body.get("usage"),
                            "response_sha256": sha256_bytes(response_path.read_bytes()),
                            "actual_model_delivery_verified": True,
                        },
                    )
                    with request_path.open("rb") as source, gzip.open(
                        str(request_path) + ".gz", "wb", compresslevel=6
                    ) as target:
                        shutil.copyfileobj(source, target)
                    request_path.unlink()
                    return body
            stderr = completed.stderr.decode("utf-8", errors="replace")[:1000]
            response = (
                response_path.read_text(encoding="utf-8", errors="replace")[:2000]
                if response_path.exists() else ""
            )
            last_error = (
                f"attempt={attempt} curl={completed.returncode} http={http_code} "
                f"stderr={stderr!r} response={response!r}"
            )
            if attempt < 3:
                time.sleep(5 * attempt)
        raise RuntimeError(f"Provider call {call_id} failed: {last_error}")


def load_bigcodebench(path: Path, selected: list[str]) -> list[dict[str, Any]]:
    wanted = set(selected)
    found: dict[str, dict[str, Any]] = {}
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("task_id") in wanted:
                found[row["task_id"]] = row
    missing = wanted - set(found)
    if missing:
        raise ValueError(f"Missing retrieval examples: {sorted(missing)}")
    return [
        {
            "task_id": task_id,
            "instruct_prompt": found[task_id].get("instruct_prompt"),
            "canonical_solution": found[task_id].get("canonical_solution"),
        }
        for task_id in selected
    ]


def text_files(root: Path) -> dict[str, str]:
    """Load the repair-relevant textual view while preserving the whole bundle."""
    result: dict[str, str] = {}
    optional: list[tuple[Path, int]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        size = path.stat().st_size
        rel = path.relative_to(root).as_posix()
        if path.name == "SKILL.md":
            result[rel] = path.read_text(encoding="utf-8", errors="replace")
        elif size <= 20_000 and path.suffix.lower() in {
            ".md", ".txt", ".py", ".sh", ".json", ".yaml", ".yml", ".toml", ".xml"
        }:
            optional.append((path, size))
    # Keep requests bounded for large general-purpose bundles such as Flink.
    budget = 90_000
    for path, size in optional:
        if size <= budget:
            rel = path.relative_to(root).as_posix()
            result[rel] = path.read_text(encoding="utf-8", errors="replace")
            budget -= size
    return result


def apply_updates(skills: Path, updates: Any) -> list[str]:
    if not isinstance(updates, dict):
        raise ValueError("updates must be a JSON object mapping paths to complete file text")
    changed: list[str] = []
    for rel, content in updates.items():
        if not isinstance(rel, str) or not isinstance(content, str) or not content.strip():
            raise ValueError("Invalid update entry")
        pure = Path(rel)
        if pure.is_absolute() or ".." in pure.parts or not pure.parts:
            raise ValueError(f"Unsafe update path: {rel!r}")
        destination = (skills / pure).resolve()
        if skills.resolve() not in destination.parents:
            raise ValueError(f"Update escaped skills directory: {rel!r}")
        if not destination.exists():
            raise ValueError(f"Repair tried to add an undeclared file: {rel!r}")
        old = destination.read_text(encoding="utf-8", errors="replace")
        if old != content:
            destination.write_text(content.rstrip() + "\n", encoding="utf-8")
            changed.append(rel)
    return sorted(changed)


def model_json(caller: OpenAICompatibleCaller, call_id: str, stage: str, system: str, value: Any) -> dict[str, Any]:
    body = caller.call(call_id, system, json.dumps(value, ensure_ascii=False), stage)
    parsed = extract_json(response_text(body))
    parsed["_usage"] = body.get("usage")
    return parsed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--retrieval-data", type=Path, required=True)
    parser.add_argument("request", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    request_path = args.request.resolve()
    trial_root = request_path.parent
    output = args.output.resolve()
    request = json.loads(request_path.read_text(encoding="utf-8"))
    task_id = request["task_id"]
    trial_id = request["trial_id"]
    if task_id not in RETRIEVALS:
        raise ValueError(f"No packaged SkillTTA retrieval for task {task_id!r}")

    allowed_names = {"prompt.md", "hint.txt", "skills", "request.json", "INPUT_SHA256.json"}
    if {path.name for path in trial_root.iterdir()} != allowed_names:
        raise ValueError("Trial directory is not an isolated five-entry export")

    skills = output / "skills"
    shutil.copytree(trial_root / request["skills_dir"], skills)
    evidence = output / "evidence"
    env = read_env(args.env.resolve())
    caller = OpenAICompatibleCaller(env.get("WML_API_KEY", ""), evidence / "model_calls")
    prompt = (trial_root / request["prompt_file"]).read_text(encoding="utf-8")
    hint = (trial_root / request["hint_file"]).read_text(encoding="utf-8")
    retrieved = load_bigcodebench(args.retrieval_data.resolve(), RETRIEVALS[task_id])

    synthesis = model_json(
        caller,
        "synthesis-r0",
        "skilltta_retrieval_synthesis",
        "You are the retrieval-and-temporary-synthesis stage of SkillTTA. Return strict JSON only.",
        {
            "trial_id": trial_id,
            "task_prompt": prompt,
            "location_hint": hint,
            "retrieved_passing_examples": retrieved,
            "instruction": (
                "Synthesize a reusable temporary task-guidance Skill that transfers useful problem-solving "
                "patterns from the retrieved examples to this task. Do not claim access to Gold, verifier, "
                "reference repairs, or other trials. Return keys skill_markdown and rationale. The markdown "
                "must be a complete SKILL.md with YAML frontmatter name: skilltta-task-guidance."
            ),
        },
    )
    guidance = synthesis.get("skill_markdown")
    if not isinstance(guidance, str) or not guidance.strip():
        raise ValueError("Synthesis did not return skill_markdown")
    guidance_path = skills / "skilltta-task-guidance" / "SKILL.md"
    guidance_path.parent.mkdir(parents=True)
    guidance_path.write_text(guidance.rstrip() + "\n", encoding="utf-8")
    write_json(evidence / "synthesis.json", synthesis)

    diagnosis = model_json(
        caller,
        "diagnosis-r0",
        "evidence_grounded_diagnosis",
        "You are the evidence-grounded diagnosis stage of SkillTTA. Return strict JSON only.",
        {
            "trial_id": trial_id,
            "task_prompt": prompt,
            "location_hint": hint,
            "repair_request": request["instruction"],
            "current_skill_files": text_files(skills),
            "instruction": (
                "Diagnose concrete defects in the supplied reusable Skill bundle using only this trial. "
                "Do not solve the end task, and do not assume unseen verifier or Gold details. Return keys "
                "diagnoses, affected_files, repair_plan, preservation_constraints, confidence."
            ),
        },
    )
    write_json(evidence / "diagnosis.json", diagnosis)

    rounds: list[dict[str, Any]] = []
    for round_number in (1, 2):
        repair = model_json(
            caller,
            f"repair-r{round_number}",
            "iterative_repair",
            "You are the iterative repair stage of SkillTTA. Return strict JSON only.",
            {
                "trial_id": trial_id,
                "repair_round": round_number,
                "task_prompt": prompt,
                "location_hint": hint,
                "diagnosis": diagnosis,
                "current_skill_files": text_files(skills),
                "instruction": (
                    "Repair or self-review the reusable Skill bundle. Preserve unrelated correct guidance and "
                    "attachments. Do not solve the end task or hard-code its answer. Return keys updates, "
                    "rationale, residual_risks. updates must map only existing relative file paths to complete "
                    "replacement text; use an empty object if this review round needs no change."
                ),
            },
        )
        repair["applied_updates"] = apply_updates(skills, repair.get("updates", {}))
        rounds.append(repair)
        write_json(evidence / f"repair_round_{round_number}.json", repair)

    initial_files = {
        path.relative_to(trial_root / "skills").as_posix()
        for path in (trial_root / "skills").rglob("*") if path.is_file()
    }
    candidate_files = {
        path.relative_to(skills).as_posix() for path in skills.rglob("*") if path.is_file()
    }
    missing = sorted(initial_files - candidate_files)
    if missing:
        raise ValueError(f"Candidate bundle lost input files: {missing}")

    audit = {
        "method": "SkillTTA retrieval + temporary synthesis + diagnosis + two iterative repair rounds",
        "trial_id": trial_id,
        "task_id": task_id,
        "provider": "tatumass-coding",
        "base_url": BASE_URL,
        "model": MODEL,
        "delivered_model": DELIVERED_MODEL,
        "retrieved_task_ids": RETRIEVALS[task_id],
        "retrieval_corpus_sha256": sha256_bytes(args.retrieval_data.read_bytes()),
        "model_calls": 4,
        "changed_files_by_round": [row["applied_updates"] for row in rounds],
        "added_method_files": ["skilltta-task-guidance/SKILL.md"],
        "missing_input_files": missing,
        "gold_read_by_adapter": False,
        "verifier_read_by_adapter": False,
        "other_trial_read_by_adapter": False,
        "credentials_logged": False,
        "actual_model_delivery_verified": True,
    }
    write_json(output / "adapter_audit.json", audit)
    write_json(
        output / "response.json",
        {
            "method": audit["method"],
            "diagnosis": diagnosis,
            "round_summaries": [
                {"round": index + 1, "applied_updates": row["applied_updates"], "rationale": row.get("rationale")}
                for index, row in enumerate(rounds)
            ],
            "audit_file": "adapter_audit.json",
        },
    )
    print(json.dumps(audit, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"SkillTTA adapter failed: {error}", file=sys.stderr, flush=True)
        raise
