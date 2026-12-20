"""Run the four predefined Flink groups with append-only attempt records."""
import argparse
import fcntl
import hashlib
import json
import subprocess
from pathlib import Path

from audit_rollout import ROOT, audit

SPLITS = ("repair", "scale", "stages", "combined")
EVIDENCE = ROOT / "audit"
SOURCE = ROOT / "method_source"


def atomic_json(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n")
    temp.replace(path)


def run_attempt(split, attempt, existing=False):
    if not existing:
        bundle = ROOT / "frozen_skill/flink-query"
        expected = json.loads((EVIDENCE / "frozen_skill_manifest.json").read_text())["bundle_sha256"]
        actual = {str(path.relative_to(bundle)): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in bundle.rglob("*") if path.is_file()}
        if actual != expected:
            raise RuntimeError("Frozen Skill files changed")
        complete = json.loads((EVIDENCE / f"reference-{split}/accuracy.json").read_text())
        if complete["accuracy"] != 1 or (EVIDENCE / f"reference-{split}/exit_code").read_text().strip() != "0":
            raise RuntimeError(f"Unaccepted environment: {split}")
        with (EVIDENCE / f"launch-{attempt}.log").open("xb") as stream:
            process = subprocess.Popen(["bash", str(SOURCE / "launch_flink_rollout.sh"), split, attempt],
                                       stdout=stream, stderr=subprocess.STDOUT)
            try:
                observer = subprocess.Popen(["bash", str(SOURCE / "watch_rollout_container.sh"), split, attempt],
                                            stdout=stream, stderr=subprocess.STDOUT)
                return_code = process.wait()
                try:
                    observer.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    observer.terminate()
                    observer.wait(timeout=5)
            finally:
                if process.poll() is None:
                    process.wait()
            print(f"{attempt} launcher exit {return_code}", flush=True)
    row = audit(split, attempt)
    atomic_json(EVIDENCE / f"review-{attempt}.json", row)
    return row


def transport_failed(split, attempt):
    formal = ROOT / "rollouts" / split / "jobs/skilltta" / attempt / "benchmark_result.json"
    if not formal.exists():
        return False
    result = json.loads(formal.read_text())
    return result["execution_ok"] is False and result.get("error_category") in {
        "acp_error", "idle_timeout", "api_error", "transport_error", "sandbox_startup_error",
    }


def provider_denied(attempt):
    wire = EVIDENCE / f"wire-{attempt}.jsonl"
    return wire.is_file() and any(json.loads(line).get("status_code") in {401, 403}
                                  for line in wire.read_text().splitlines())


def record_blocked_slot(matrix, progress, slot, row, prior):
    row["prior_attempts"] = prior
    progress[slot] = row
    atomic_json(matrix, progress)
    print(f"{slot}: provider denied the request with HTTP 401 or 403. Dispatch stopped.", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--recover", action="store_true")
    options = parser.parse_args()
    with (EVIDENCE / "matrix.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        matrix = EVIDENCE / "matrix.json"
        progress = json.loads(matrix.read_text()) if matrix.exists() else {}
        slots = [(split, number) for split in SPLITS for number in range(1, 4)]
        for split, number in slots:
            slot = f"{split}-{number:02d}"
            previous = progress.get(slot)
            if options.recover and (
                previous is None or previous.get("prior_attempts")
            ):
                continue
            if previous and not transport_failed(split, previous["attempt"]):
                if not options.recover or previous.get("reward") != 0 or previous.get("output_lines"):
                    continue
            start = number * 10
            attempt = f"skilltta-flink-{split}-r{start:03d}"
            if previous:
                prior = previous.get("prior_attempts", []) + [previous["attempt"]]
                used = {int(item.rsplit("r", 1)[1]) for item in prior}
                next_id = max(start, max(used) + 1)
                attempt = f"skilltta-flink-{split}-r{next_id:03d}"
            else:
                prior = []
            print(f"{slot} {attempt}", flush=True)
            row = run_attempt(split, attempt)
            if provider_denied(attempt):
                record_blocked_slot(matrix, progress, slot, row, prior)
                return
            if not options.recover and transport_failed(split, attempt):
                prior.append(attempt)
                attempt = f"skilltta-flink-{split}-r{int(attempt.rsplit('r', 1)[1]) + 1:03d}"
                print(f"{slot} retrying provider or execution infrastructure failure as {attempt}", flush=True)
                row = run_attempt(split, attempt)
                if provider_denied(attempt):
                    record_blocked_slot(matrix, progress, slot, row, prior)
                    return
            row["prior_attempts"] = prior
            progress[slot] = row
            atomic_json(matrix, progress)
        print("All twelve measurement slots attempted. Review before adoption.", flush=True)


if __name__ == "__main__":
    main()
