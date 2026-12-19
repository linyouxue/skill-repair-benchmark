#!/usr/bin/env python3
"""Supervise the corrected-runtime group_01 rerun and preserve interrupted jobs."""
from __future__ import annotations

from datetime import UTC, datetime
import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.rerun_reserves_group01_compat import RERUN  # noqa: E402
from scripts.run_generalization_pipeline import PYTHON, RUN_ROOT, healthy  # noqa: E402
from adapters.common.executor_api import write_json  # noqa: E402


def latest_job(since: float) -> Path | None:
    for job in sorted((RUN_ROOT / "jobs/skillopt").glob("reserves-at-risk-calc-*"), reverse=True):
        request = job / "executor_request.json"
        if not request.is_file() or request.stat().st_mtime < since:
            continue
        if str(json.loads(request.read_text()).get("stage", "")).startswith("frozen-group_01-toolchain-fixed-"):
            return job
    return None


def main() -> int:
    lock = (RERUN / "watch.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("rerun watchdog already active", flush=True)
        return 0
    deadline = time.time() + 10 * 3600
    for restart in range(4):
        final = RERUN / "result.json"
        if final.is_file() and healthy(json.loads(final.read_text())):
            print("corrected-runtime rerun complete", flush=True)
            return 0
        launched = time.time()
        with (RERUN / "runner.log").open("a", encoding="utf-8") as out:
            proc = subprocess.Popen([str(PYTHON), str(ROOT / "scripts/rerun_reserves_group01_compat.py")],
                                    cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, start_new_session=True,
                                    env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        print(f"runner pid={proc.pid}, recovery={restart}", flush=True)
        while proc.poll() is None:
            job = latest_job(launched)
            started = (job / "executor_request.json").stat().st_mtime if job else launched
            paths = [job / p for p in ("trajectory/acp_trajectory.jsonl", "trajectory/llm_trajectory.jsonl",
                     "agent/install-stdout.txt", "benchmark_result.json")] if job else []
            updated = max([started] + [p.stat().st_mtime for p in paths if p.is_file()])
            at = time.time()
            status = {"checked_at": datetime.now(UTC).isoformat(), "runner_pid": proc.pid,
                      "job": job.name if job else None, "idle_seconds": round(at - updated),
                      "job_elapsed_seconds": round(at - started), "recovery_count": restart}
            write_json(RERUN / "watch_status.json", status)
            print(json.dumps(status), flush=True)
            if at - updated > 3600 or at - started > 10800 or at >= deadline:
                if job:
                    write_json(job / "runtime_fix_rerun_interrupted.json", {
                        **status, "valid_result": False, "reason": "watchdog inactivity/runtime limit"})
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=10)
                if job:
                    query = subprocess.run(["docker", "ps", "-aq", "--filter",
                        f"label=com.docker.compose.project={job.name.lower()}"],
                        capture_output=True, text=True, timeout=30)
                    if query.stdout.split():
                        subprocess.run(["docker", "rm", "-f", *query.stdout.split()],
                                       capture_output=True, timeout=60)
                break
            for _ in range(30):
                if proc.poll() is not None:
                    break
                time.sleep(10)
        if final.is_file() and healthy(json.loads(final.read_text())):
            print("corrected-runtime rerun complete; no further attempts", flush=True)
            return 0
        if time.time() >= deadline:
            break
        print(f"runner ended rc={proc.returncode}; recheck and resume in five minutes", flush=True)
        time.sleep(300)
    write_json(RERUN / "watch_status.json", {"status": "needs_review",
               "checked_at": datetime.now(UTC).isoformat(),
               "reason": "recovery limit reached; original and failed-run evidence retained"})
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
