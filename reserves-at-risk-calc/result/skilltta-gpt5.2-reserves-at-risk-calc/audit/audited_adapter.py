#!/usr/bin/env python3
"""Run the existing SkillTTA stages against the paper-anonymizer training evidence."""

from __future__ import annotations

import argparse
from collections import Counter
import math
import re
import gzip
import hashlib
import importlib.util
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

BASE_URL = "https://maas.tatucloud.com/deployer/coding_tatu/v1"
MODEL = "gpt-5.2@AIHUBMIX-default"
DELIVERED_MODEL = json.loads((Path(__file__).resolve().parent.parent / "audit/route.json").read_text())["response_model"]
REPAIR_COMPLETION_TOKENS = 20480
DIAGNOSIS_COMPLETION_TOKENS = 32768
REASONING_EFFORT = "xhigh"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def file_map(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): sha256(p)
        for p in sorted(root.rglob("*"))
        if p.is_file() and not p.is_symlink()
    }


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_stream(text: str) -> dict[str, Any]:
    chunks = [line[5:].strip() for line in text.splitlines() if line.startswith("data:")]
    if not chunks:
        return json.loads(text)
    if chunks[-1] != "[DONE]":
        raise ValueError("Incomplete SSE response")
    answer, models, reasons = [], set(), set()
    usage = None
    response_id = None
    for payload in chunks[:-1]:
        event = json.loads(payload)
        if event.get("error"):
            return event
        if event.get("model"):
            models.add(event["model"])
        response_id = event.get("id") or response_id
        usage = event.get("usage") or usage
        for choice in event.get("choices", []):
            if choice.get("index", 0) != 0:
                raise ValueError("Unexpected extra completion")
            answer.append((choice.get("delta") or {}).get("content") or "")
            if choice.get("finish_reason"):
                reasons.add(choice["finish_reason"])
    if len(models) != 1 or len(reasons) != 1:
        raise ValueError("Missing or inconsistent SSE model or finish reason")
    return {"id": response_id, "model": models.pop(), "usage": usage,
            "choices": [{"finish_reason": reasons.pop(), "message": {"content": "".join(answer)}}]}


class AuditedCaller:
    def __init__(self, api_key: str, log_root: Path):
        if not api_key:
            raise ValueError("WML_API_KEY is empty")
        self.api_key = api_key
        self.log_root = log_root

    def call(self, call_id: str, system: str, content: str, stage: str) -> dict[str, Any]:
        directory = self.log_root / call_id
        directory.mkdir(parents=True, exist_ok=False)
        payload = {
            "model": MODEL,
            "stream": True,
            "max_completion_tokens": (DIAGNOSIS_COMPLETION_TOKENS if call_id == "diagnosis-r0"
                                      else REPAIR_COMPLETION_TOKENS),
            "reasoning_effort": REASONING_EFFORT,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
        }
        request_path = directory / "request.json"
        request_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        audit = {
            "call_id": call_id,
            "stage": stage,
            "endpoint": BASE_URL + "/chat/completions",
            "model": MODEL,
            "reasoning_effort": REASONING_EFFORT,
            "max_completion_tokens": payload["max_completion_tokens"],
            "request_sha256": sha256(request_path),
            "credential_in_request": False,
            "transport": "OpenAI-compatible server-sent events",
        }
        write_json(directory / "request_audit.json", audit)

        for attempt in range(1, 4):
            attempt_dir = directory / f"attempt-{attempt:03d}"
            attempt_dir.mkdir()
            response_path = attempt_dir / "response.raw.json"
            config = f'header = "Authorization: Bearer {self.api_key}"\n'
            command = [
                "curl", "--silent", "--show-error", "--connect-timeout", "30",
                "--max-time", "3600" if call_id == "diagnosis-r0" else "1800", "--no-buffer", "--config", "-", "--output", str(response_path),
                "--write-out", "%{http_code}", "-H", "content-type: application/json",
                "--data-binary", f"@{request_path}", f"{BASE_URL}/chat/completions",
            ]
            started = time.time()
            result = subprocess.run(command, input=config.encode(), capture_output=True)
            elapsed = round(time.time() - started, 3)
            status = result.stdout.decode("ascii", errors="replace").strip()
            response: dict[str, Any] = {}
            if response_path.exists():
                try:
                    response = parse_stream(response_path.read_text(encoding="utf-8"))
                except ValueError:
                    pass
            receipt = {
                **audit,
                "attempt": attempt,
                "curl_exit_code": result.returncode,
                "http_status": status,
                "elapsed_sec": elapsed,
                "response_sha256": sha256(response_path) if response_path.exists() else None,
                "response_model": response.get("model"),
                "response_id": response.get("id"),
                "finish_reason": ((response.get("choices") or [{}])[0].get("finish_reason")),
                "usage": response.get("usage"),
                "stderr": result.stderr.decode("utf-8", errors="replace")[:2000],
                "error_body": bool(response.get("error")),
            }
            write_json(attempt_dir / "receipt.json", receipt)
            if result.returncode == 0 and status == "200" and not response.get("error") and receipt["finish_reason"] == "stop":
                content = ((response.get("choices") or [{}])[0].get("message") or {}).get("content")
                if not isinstance(content, str) or not content.strip():
                    if attempt < 3:
                        continue
                    raise RuntimeError(f"Provider returned no text for {call_id}")
                if response.get("model") != DELIVERED_MODEL:
                    raise RuntimeError(f"Unexpected delivered model {response.get('model')!r}")
                with request_path.open("rb") as source, gzip.open(
                    str(request_path) + ".gz", "wb", compresslevel=6
                ) as target:
                    shutil.copyfileobj(source, target)
                request_path.unlink()
                write_json(attempt_dir / "response.json", response)
                return response
            if attempt < 3:
                time.sleep(5 * attempt)
        raise RuntimeError(f"Provider call failed after three preserved attempts: {call_id}")


def retrieve(prompt: str, corpus: Path) -> list[str]:
    def tokens(text):
        return re.findall(r"[a-z][a-z0-9]{2,}", text.lower())

    with gzip.open(corpus, "rt", encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream]
    documents = [Counter(tokens(row["instruct_prompt"])) for row in rows]
    query = set(tokens(prompt))
    frequency = Counter(word for doc in documents for word in query.intersection(doc))
    weights = {word: math.log1p((len(rows) - count + .5) / (count + .5))
               for word, count in frequency.items()}
    average_length = sum(sum(doc.values()) for doc in documents) / len(documents)
    scores = []
    for row, doc in zip(rows, documents):
        normalization = 1.2 * (.25 + .75 * sum(doc.values()) / average_length)
        score = sum(weights[word] * (2.2 * doc[word]) / (doc[word] + normalization)
                    for word in sorted(query.intersection(doc)))
        scores.append((-score, row["task_id"]))
    return [task_id for _, task_id in sorted(scores)[:3]]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--method-source", type=Path, required=True)
    parser.add_argument("--env", type=Path, required=True)
    parser.add_argument("--retrieval-data", type=Path, required=True)
    parser.add_argument("--task-prompt", type=Path, required=True)
    parser.add_argument("--failure-output", type=Path, required=True)
    parser.add_argument("--allowed-feedback", type=Path, required=True)
    parser.add_argument("--execution-metadata", type=Path, required=True)
    parser.add_argument("--original-skills", type=Path, required=True)
    parser.add_argument("--pdf-text", type=Path, required=True)
    parser.add_argument("--reuse-synthesis", type=Path, required=True)
    parser.add_argument("--reuse-diagnosis", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    spec = importlib.util.spec_from_file_location("skilltta_original", args.method_source)
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load the preserved SkillTTA adapter")
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)

    inputs = {
        "task_prompt": args.task_prompt.resolve(),
        "failure_output": args.failure_output.resolve(),
        "allowed_feedback": args.allowed_feedback.resolve(),
        "execution_metadata": args.execution_metadata.resolve(),
        "original_skills": args.original_skills.resolve(),
        "retrieval_data": args.retrieval_data.resolve(),
        "method_source": args.method_source.resolve(),
    }
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    evidence = output / "method_evidence"
    skills = output / "working_skills"
    shutil.copytree(inputs["original_skills"], skills)
    prompt = inputs["task_prompt"].read_text(encoding="utf-8")
    records = inputs["failure_output"]
    training = {
        "historical_baseline_acp": [json.loads(line) for line in records.read_text().splitlines() if line.strip()],
        "official_allowed_feedback": json.loads(inputs["allowed_feedback"].read_text()),
        "historical_execution_metadata": json.loads(inputs["execution_metadata"].read_text()),
        "original_training_pdfs_text_by_page": json.loads(args.pdf_text.read_text()),
    }
    acp = training["historical_baseline_acp"]
    projected = []
    for ordinal, event in enumerate(acp, 1):
        entry = {"event": ordinal, "type": event["type"]}
        for field, limit in (("text", 400), ("title", 340), ("status", 80), ("stop_reason", 80)):
            value = event.get(field)
            if isinstance(value, str):
                entry[field] = value if len(value) <= limit else value[:limit // 2] + " … " + value[-limit // 2:]
        projected.append(entry)
    training["historical_baseline_acp"] = projected
    pdfs = training["original_training_pdfs_text_by_page"]
    training["original_training_pdfs_text_by_page"] = {
        name: [{"page": i, "excerpt": page[:900] if i == 1 else page[-450:]}
               for i, page in enumerate(pages, 1) if i in (1, len(pages))]
        for name, pages in pdfs.items()
    }
    write_json(output / "resume.json", {
        "previous_attempt": "skilltta-adapter-r022",
        "transport": "OpenAI-compatible non-streaming JSON",
        "synthesis_reused_from_same_route": True,
        "diagnosis_projection": "All ACP event ordinals and bounded action titles, messages and status; first and last page excerpts of each training PDF. Includes all official feedback and execution metadata. Full inputs archived separately.",
        "original_evidence": "training/inputs",
    })
    retrieval_ids = retrieve(prompt, inputs["retrieval_data"])
    retrieval = core.load_bigcodebench(inputs["retrieval_data"], retrieval_ids)
    credential = core.read_env(args.env.resolve()).get("WML_API_KEY", "")
    class ResumeSynthesis(AuditedCaller):
        def call(self, call_id, system, content, stage):
            sources = {"synthesis-r0": args.reuse_synthesis, "diagnosis-r0": args.reuse_diagnosis}
            if call_id in {"repair-r1-file1", "repair-r1-file2"}:
                sources[call_id] = output.parent / "skilltta-adapter-r019/method_evidence/model_calls" / call_id
            if call_id == "repair-r2-file1":
                sources[call_id] = output.parent / "skilltta-adapter-r022/method_evidence/model_calls" / call_id
            if call_id not in sources:
                return super().call(call_id, system, content, stage)
            source = sources[call_id]
            with gzip.open(source / "request.json.gz", "rt") as stream:
                request = json.load(stream)
            assert request["messages"] == [
                {"role": "system", "content": system}, {"role": "user", "content": content}]
            assert request["model"] == MODEL and request["reasoning_effort"] == REASONING_EFFORT
            for receipt in sorted(source.glob("attempt-*/receipt.json")):
                response = receipt.with_name("response.json")
                proof = json.loads(receipt.read_text())
                if proof["http_status"] == "200" and proof["finish_reason"] == "stop":
                    raw = receipt.with_name("response.raw.json")
                    assert proof["response_sha256"] == sha256(raw if raw.exists() else response)
                    assert proof["request_sha256"] == hashlib.sha256(gzip.decompress((source / "request.json.gz").read_bytes())).hexdigest()
                    assert proof["response_model"] == DELIVERED_MODEL
                    shutil.copytree(source, self.log_root / call_id)
                    return json.loads(response.read_text())
            raise RuntimeError(f"No verified response for {call_id}")

    caller = ResumeSynthesis(credential, evidence / "model_calls")

    write_json(
        output / "input_provenance.json",
        {
            "training_inputs": {
                "task_prompt_sha256": sha256(inputs["task_prompt"]),
                "original_training_pdf_text_sha256": sha256(args.pdf_text),
                "original_training_pdf_sha256": {p.name: sha256(p) for p in sorted(args.pdf_text.parent.glob("inputs/paper*.pdf"))},
                "retrieval": "BM25 over the task prompt and BigCodeBench instruction text",
                "failure_output_sha256": sha256(inputs["failure_output"]),
                "allowed_feedback_sha256": sha256(inputs["allowed_feedback"]),
                "execution_metadata_sha256": sha256(inputs["execution_metadata"]),
                "original_skill_files_sha256": file_map(inputs["original_skills"]),
                "retrieval_corpus_sha256": sha256(inputs["retrieval_data"]),
            },
            "holdout_data_accessed": False,
            "gold_or_verifier_accessed_by_adapter": False,
            "method_source_sha256": sha256(inputs["method_source"]),
            "model": MODEL,
            "reasoning_effort": REASONING_EFFORT,
            "endpoint": BASE_URL,
        },
    )

    synthesis = core.model_json(
        caller,
        "synthesis-r0",
        "skilltta_retrieval_synthesis",
        "You are the retrieval-and-temporary-synthesis stage of SkillTTA. Return strict JSON only.",
        {
            "task_prompt": prompt,
            "retrieved_passing_examples": retrieval,
            "instruction": (
                "Synthesize a reusable temporary task-guidance Skill that transfers useful problem-solving "
                "patterns from these examples to the paper-anonymizer task. Do not use or infer hidden Gold or verifier "
                "details. Return keys skill_markdown and rationale. skill_markdown must be complete Markdown "
                "with YAML frontmatter name: skilltta-task-guidance."
            ),
        },
    )
    guidance = synthesis.get("skill_markdown")
    if not isinstance(guidance, str) or not guidance.strip():
        raise ValueError("Synthesis returned no skill_markdown")
    guidance_dir = skills / "skilltta-task-guidance"
    guidance_dir.mkdir()
    (guidance_dir / "SKILL.md").write_text(guidance.rstrip() + "\n", encoding="utf-8")
    write_json(evidence / "synthesis.json", synthesis)

    diagnosis = core.model_json(
        caller,
        "diagnosis-r0",
        "evidence_grounded_diagnosis",
        "You are the evidence-grounded diagnosis stage of SkillTTA. Return strict JSON only.",
        {
            "task_prompt": prompt,
            "current_skill_files": {name: content for name, content in core.text_files(skills).items() if name in ("academic-pdf-redaction/SKILL.md", "skilltta-task-guidance/SKILL.md")},
            "training_failure_evidence": training,
            "instruction": (
                "Diagnose concrete defects in the supplied reusable Skill bundle using only the supplied "
                "historical baseline ACP, official allowed feedback, original PDF text, and execution metadata. Do not solve "
                "the end task or claim access to holdout splits, hidden Gold, or verifier implementation. "
                "Return keys diagnoses, affected_files, repair_plan, preservation_constraints, confidence. Cite the supplied ACP event ordinals or feedback fields supporting each finding. Use at most four concrete diagnoses supported by the attached evidence. Focus on changes that address those failures. Return JSON directly."
            ),
        },
    )
    write_json(evidence / "diagnosis.json", diagnosis)

    affected_files = {
        entry["path"] if isinstance(entry, dict) else entry
        for entry in diagnosis["affected_files"]
    }
    original_text = core.text_files(skills)
    if not affected_files or not affected_files <= original_text.keys():
        raise ValueError(f"Invalid diagnosis file list: {affected_files!r}")
    write_json(evidence / "repair_input_paths.json", sorted(affected_files))

    rounds = []
    for number in (1, 2):
        repair = {"updates": {}, "file_responses": {}}
        files = core.text_files(skills)
        for index, name in enumerate(sorted(affected_files), 1):
            checkpoint = number == 1 and index == 1
            result = core.model_json(
                caller, f"repair-r{number}-file{index}", "iterative_repair",
                "Apply a focused SkillTTA repair to one file. Return strict JSON only." if number == 1 else "Review the revised Skill for the listed defects. Return JSON only.",
                {
                    "repair_round": number,
                    "task_prompt": prompt,
                    "diagnoses": diagnosis["diagnoses"] if checkpoint else [{k: d[k] for k in ("id", "title")} for d in diagnosis["diagnoses"]],
                    "official_allowed_feedback": training["official_allowed_feedback"] if number == 1 else training["official_allowed_feedback"]["reward"],
                    "current_skill_files": {name: files[name] if checkpoint else "\n".join(f"{i}: {line}" for i, line in enumerate(files[name].splitlines(), 1))},
                    "instruction": (
                        "Repair the diagnosed defects applicable to this file. In round two review "
                        "the current revision, changing only remaining defects. Preserve correct "
                        "guidance and attachments. Return JSON with updates mapping this existing "
                        "path to its full replacement text, rationale and residual_risks. "
                        "Use an empty updates object if no edit is needed. Avoid hard-coded answers."
                        if checkpoint else
                        'Return only {"edits":[{"start":1,"end":1,"text":"replacement"}]}. '
                        "Use inclusive, original line numbers, excluding the numbering from replacement text. "
                        "Use at most four non-overlapping ranges. Use short, actionable replacements. Do not write or rewrite sample code. "
                        "Preserve unrelated content, Markdown fences, and YAML frontmatter. "
                        "If sample code conflicts with changed guidance, mark its limitation in the revised guidance. In round two review the revised file and use an empty edits list if no change is needed."
                        if number == 1 else
                        'Check each listed issue once. If the revised guidance covers them, return {"edits":[]}. '
                        'For a concrete omission, return at most two short edits as {"edits":[{"start":1,"end":1,"text":"replacement"}]}. '
                        "Numbered original lines define inclusive edit ranges. Preserve unrelated text and code. Do not repeat the analysis."
                        if index == 1 else
                        'Review the prose guidance on detecting identifiers, safe redaction ranges, and verification. '
                        'If those instructions cover the listed defects, return {"edits":[]}. '
                        'For an unresolved defect, give one brief replacement as {"edits":[{"start":1,"end":1,"text":"replacement"}]}. '
                        "Use inclusive original line numbers. Leave the sample code as is and flag a limitation in its surrounding prose if needed."
                    ),
                },
            )
            if checkpoint:
                updates = result["updates"]
            else:
                edits = result["edits"]
                if not isinstance(edits, list):
                    raise ValueError("The repair response must contain an edits list")
                lines = files[name].splitlines()
                upper = len(lines) + 1
                for edit in sorted(edits, key=lambda row: row["start"], reverse=True):
                    start, end, replacement = edit["start"], edit["end"], edit["text"]
                    if type(start) is not int or type(end) is not int or not (1 <= start <= end < upper):
                        raise ValueError(f"Invalid or overlapping replacement range in {name}")
                    if not isinstance(replacement, str):
                        raise ValueError(f"Invalid replacement text in {name}")
                    lines[start - 1:end] = replacement.splitlines()
                    upper = start
                revised = "\n".join(lines) + "\n"
                updates = {name: revised} if revised != files[name] else {}
            if not isinstance(updates, dict) or not updates.keys() <= {name}:
                raise ValueError(f"Unexpected repair scope for {name}")
            repair["updates"].update(updates)
            repair["file_responses"][name] = result
        repair["applied_updates"] = core.apply_updates(skills, repair["updates"])
        rounds.append(repair)
        write_json(evidence / f"repair_round_{number}.json", repair)

    target = output / "repaired_skill"
    shutil.copytree(skills, target)
    write_json(output / "candidate_sha256.json", file_map(target))
    write_json(
        output / "adapter_audit.json",
        {
            "method": "SkillTTA retrieval + temporary synthesis + training-evidence diagnosis + two iterative repair rounds",
            "task_id": "paper-anonymizer",
            "model": MODEL,
            "delivered_model": DELIVERED_MODEL,
            "reasoning_effort": REASONING_EFFORT,
            "base_url": BASE_URL,
            "retrieved_examples": retrieval_ids,
            "model_calls": 2 + 2 * len(affected_files),
            "changed_files_by_round": [r["applied_updates"] for r in rounds],
            "holdout_splits_read": [],
            "gold_read": False,
            "verifier_read": False,
            "credential_logged": False,
        },
    )
    print(json.dumps({"output": str(output), "skill_files": len(file_map(target)), "model_calls": 2 + 2 * len(affected_files)}))


if __name__ == "__main__":
    main()
