"""Read exported evidence and report individual Flink attempt checks."""
import hashlib
import io
import json
import tarfile
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_json(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def read_jsonl(path):
    if not path.is_file():
        return []
    with path.open() as stream:
        return [json.loads(line) for line in stream if line.strip()]


def archive_checks(run):
    artifacts = run / "artifacts"
    findings = {}
    for name in ("workspace-src.tar", "flink-jar.tar"):
        path = artifacts / name
        if not path.is_file():
            findings[name] = {"present": False}
            continue
        try:
            with tarfile.open(path) as tar:
                suffix = "clusterdata/query/LongestSessionPerJob.java" if name.startswith("workspace") else ".jar"
                member = next(item for item in tar.getmembers() if item.isfile() and item.name.endswith(suffix))
                with tar.extractfile(member) as payload:
                    content = payload.read()
                findings[name] = {"present": True, "size": path.stat().st_size,
                                  "member": member.name, "member_size": len(content)}
                if name.startswith("workspace"):
                    content.decode("utf-8")
                    findings[name]["readable"] = bool(content.strip())
                else:
                    with zipfile.ZipFile(io.BytesIO(content)) as jar:
                        findings[name]["readable"] = bool(jar.read("clusterdata/query/LongestSessionPerJob.class"))
        except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile, StopIteration, KeyError) as error:
            findings[name] = {"present": True, "readable": False, "error": str(error)}
    return findings


def check_attempt(attempt):
    result = ROOT / attempt["result"]
    run = result.parent
    verifier = run / "verifier"
    accuracy = read_json(verifier / "accuracy.json")
    ctrf = read_json(verifier / "ctrf.json").get("results", {})
    llm_path = ROOT / attempt["trajectory"] / "llm_trajectory.jsonl"
    acp_path = llm_path.with_name("acp_trajectory.jsonl")
    llm = read_jsonl(llm_path)
    acp = read_jsonl(acp_path)
    outcomes = [event for event in acp if event.get("type") == "agent_iteration_outcome"]
    calls = {event.get("tool_call_id"): event.get("status") for event in acp
             if event.get("type") == "tool_call"}
    final_response = (llm[-1].get("response") or {}) if llm else {}
    body = final_response.get("body")
    choices = body.get("choices", []) if isinstance(body, dict) else []
    summary = ctrf.get("summary", {})
    return {
        **attempt,
        "executor_termination": read_json(result).get("termination_reason"),
        "verifier_exit_code": read_json(run / "result.json").get("verifier_result", {}).get("exit_code"),
        "verifier_test_summary": summary,
        "verifier_failure_class": accuracy.get("failure_class"),
        "verifier_failed_tests": [test["name"] for test in ctrf.get("tests", []) if test.get("status") == "failed"],
        "verifier_exception": read_json(verifier / "evaluation_error.json"),
        "artifacts": archive_checks(run),
        "acp_event_count": len(acp),
        "acp_last_event": outcomes[-1] if outcomes else None,
        "tool_count": len(calls),
        "incomplete_tool_ids": [key for key, value in calls.items()
                                if value not in {"completed", "failed", "cancelled", "canceled"}],
        "llm_exchange_count": len(llm),
        "llm_response_status_counts": dict(Counter(str((row.get("response") or {}).get("status_code")) for row in llm)),
        "llm_last_response": {
            "timestamp": final_response.get("timestamp"),
            "status_code": final_response.get("status_code"),
            "finish_reasons": [choice.get("finish_reason") for choice in choices],
        },
    }


def reference_checks(split):
    evidence = ROOT / "audit" / f"reference-{split}"
    mismatches = []
    for row in (evidence / "SHA256SUMS").read_text().splitlines():
        digest, name = row.split(maxsplit=1)
        path = evidence / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            mismatches.append(name)
    return {
        "accuracy": read_json(evidence / "accuracy.json").get("accuracy"),
        "exit_code": int((evidence / "exit_code").read_text()),
        "container": (evidence / "container.txt").read_text().strip(),
        "hash_mismatches": mismatches,
        "logs": str(evidence.relative_to(ROOT)),
    }


def main():
    index = read_json(ROOT / "audit" / "measurement-index.json")
    report = {
        "reference": {split: reference_checks(split) for split in ("repair", "scale", "stages", "combined")},
        "slots": {},
    }
    for slot, entry in index["slots"].items():
        selected = entry.get("selected_attempt")
        report["slots"][slot] = {
            "selected_attempt": selected["attempt"] if selected else None,
            "attempts": [check_attempt(attempt) for attempt in entry["attempts"]],
        }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
