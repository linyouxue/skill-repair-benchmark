"""Audit a Flink attempt against its recorded run and the frozen inputs."""
import hashlib
import json
import math
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = "vllm/gpt-5.2@AZUREOPENAI-default"
BASE = "https://maas.tatucloud.com/deployer/coding_tatu/v1"


def audit(split, run_id):
    run = ROOT / "rollouts" / split / "jobs/skilltta" / run_id
    evidence = ROOT / "audit"
    issues = []

    def read(relative):
        return json.loads((run / relative).read_text())

    def rows(path):
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    def check(condition, message):
        if not condition:
            issues.append(message)

    result = {}
    score = {}
    output_count = None
    termination = None
    final_events = []
    verifier_log_hashes = {}
    container = None
    reproduction = None
    recovered_exchanges = []
    try:
        result = read("benchmark_result.json")
        raw = read("result.json")
        request = read("executor_request.json")
        config = read("config.json")
        score = read("verifier/accuracy.json")
        ctrf = read("verifier/ctrf.json")["results"]
        reward = float((run / "verifier/reward.txt").read_text())
        container = json.loads((evidence / f"container-{run_id}.json").read_text())
        accepted = (evidence / f"image-{split}.accepted.txt").read_text().split()[0].split("=", 1)[1]
        wire = rows(evidence / f"wire-{run_id}.jsonl")
        started = rows(evidence / f"wire-{run_id}.started.jsonl")
        sent = Counter((row["timestamp"], row["body_sha256"]) for row in started)
        received = Counter((row["timestamp"], row["body_sha256"]) for row in wire)
        check(sent == received, "Outbound model requests and received responses do not match")
        successes = {}
        for line, row in reversed(list(enumerate(wire, start=1))):
            body_hash = row["body_sha256"]
            if row.get("status_code") == 200:
                successes[body_hash] = line
            elif body_hash in successes:
                recovered_exchanges.append({
                    "failed_line": line,
                    "successful_retry_line": successes[body_hash],
                    "body_sha256": body_hash,
                    "error": row.get("error_type") or row.get("status_code"),
                })
        recovered_exchanges.reverse()
        check(all(result.get(k) for k in (
            "execution_ok", "trajectory_complete", "iteration_accounting_complete",
            "protocol_evidence_valid", "skill_exposure_verified",
        )), "Executor reported incomplete execution or evidence")
        check(not any(raw.get(k) or result.get(k) for k in (
            "error", "verifier_error", "export_error", "partial_trajectory",
        )), "Execution, export or verifier error")
        check(request.get("condition") == "method-skill" and config.get("agent") == "openhands", "Wrong agent or condition")
        check(result.get("model") == MODEL and result.get("provider_base_url") == BASE
              and result.get("reasoning_effort") == "xhigh", "Wrong executor model route")
        check(config["executor"]["max_parent_iterations_per_step"] == 60
              and request["completion_guard"]["text_only_retry_limit_per_step"] == 3,
              "Wrong iteration or continuation budget")
        check(container == {"image_id": accepted, "cpu_nanos": 2000000000, "memory_bytes": 4294967296},
              "Observed container differs from accepted configuration")
        failed_exchanges = sum(row.get("status_code") != 200 for row in wire)
        check(bool(wire) and all(
            row.get("model") == MODEL.split("/", 1)[1]
            and row.get("endpoint") == BASE + "/chat/completions"
            and row.get("reasoning_effort") == "xhigh" for row in wire
        ), "Provider traffic does not match the model configuration")
        check(failed_exchanges == len(recovered_exchanges),
              "Provider traffic contains an exchange without a successful retry")
        manifest = json.loads((evidence / "frozen_skill_manifest.json").read_text())["bundle_sha256"]
        bundle = run / "inputs/skills"
        hashes = {str(path.relative_to(bundle)): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in bundle.rglob("*") if path.is_file()}
        check(hashes == manifest, "Copied Skill differs from frozen manifest")
        check(not (run / "verifier/evaluation_error.json").exists(), "Verifier raised an exception")
        summary = ctrf["summary"]
        check(summary["tests"] == len(ctrf["tests"]) == summary["passed"] + summary["failed"]
              and summary["tests"] > 0, "Incomplete CTRF results")
        check(math.isclose(reward, score["reward"], abs_tol=1e-12)
              and math.isclose(reward, result["reward"], abs_tol=1e-12)
              and score["task_passed"] == result["task_passed"], "Verifier reward disagrees with executor")
        events = rows(run / "trajectory/acp_trajectory.jsonl")
        tool_calls = {event["tool_call_id"]: event for event in events if event.get("type") == "tool_call"}
        incomplete = [call_id for call_id, event in tool_calls.items()
                      if event.get("status") not in {"completed", "failed", "cancelled", "canceled"}]
        check(not incomplete, "Unfinished ACP tool calls: " + ", ".join(incomplete))
        termination = raw.get("agent_result", {}).get("acp_stop_reason")
        final_events = [{"index": index, "type": event.get("type"), "status": event.get("status"),
                         "timestamp": event.get("timestamp"), "text": (event.get("text") or event.get("title") or "")[-2000:]}
                        for index, event in enumerate(events) if index >= len(events) - 8]
        verifier_log_hashes = {str(path.relative_to(run)): hashlib.sha256(path.read_bytes()).hexdigest()
                               for path in (run / "verifier").iterdir() if path.is_file()}
        actual = run / "verifier/actual-flink.txt"
        if actual.is_file():
            output_count = len(actual.read_text().splitlines())
        elif actual.is_dir():
            parts = [file for file in actual.rglob("*") if file.is_file() and not file.name.startswith(".")]
            output_count = sum(len(file.read_text().splitlines()) for file in parts)
        if output_count in (None, 0):
            issues.append("No readable nonempty Flink output. Review trajectory and verifier before adoption.")
        else:
            verifier = ROOT / "tasks" / split / "flink-query/verifier"
            replay_path = evidence / f"verifier-replay-{run_id}.json"
            replay = subprocess.run(
                [sys.executable, str(verifier / "score_flink.py"), "--actual", str(actual),
                 "--expected", str(verifier / "expected.json"), "--report", str(replay_path)],
                capture_output=True, text=True,
            )
            reproduction = {"exit_code": replay.returncode, "path": str(replay_path.relative_to(ROOT))}
            check(replay.returncode == 0 and all(
                json.loads(replay_path.read_text()).get(key) == score.get(key)
                for key in ("accuracy", "task_passed", "correct_items", "total_items", "delivery_issues")
            ), "Official scorer replay differs from recorded evaluation")
    except (KeyError, ValueError, OSError, TypeError) as exc:
        issues.append(f"Missing or invalid evidence: {exc}")

    validation = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("validate_run_artifacts.py")), "--json", str(run)],
        capture_output=True, text=True,
    )
    validation_name = f"validator-{run_id}.json"
    (evidence / validation_name).write_text(validation.stdout or validation.stderr)
    if validation.returncode:
        issues.append("BenchFlow artifact validator reported findings")
    return {
        "split": split,
        "attempt": run_id,
        "status": "pending_review" if issues else "artifact_checks_passed",
        "issues": issues,
        "verifier_report_available": bool(score),
        "model": result.get("model"),
        "container": container,
        "verifier_logs_sha256": verifier_log_hashes,
        "scorer_replay": reproduction,
        "recovered_gateway_exchanges": recovered_exchanges,
        "acp_stop_reason": termination,
        "trajectory_tail": final_events,
        "reward": result.get("reward"),
        "strict_pass": result.get("task_passed"),
        "output_lines": output_count,
        "result": str((run / "benchmark_result.json").relative_to(ROOT)),
        "trajectory": str((run / "trajectory").relative_to(ROOT)),
        "validator_report": f"audit/{validation_name}",
    }


if __name__ == "__main__":
    print(json.dumps(audit(*sys.argv[1:]), indent=2))
