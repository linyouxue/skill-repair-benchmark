#!/usr/bin/env python3
"""Watch reserves then Flink for a bounded handoff window; preserve valid runs."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.run_generalization_pipeline import (  # noqa: E402
    PYTHON, RUN_ROOT, TASKS, healthy, skill_hash,
)

ORDER = ("reserves-at-risk-calc", "flink-query")
WATCH = RUN_ROOT / "handoff_watch"
SCRIPTS = ("run_generalization_pipeline.py", "recover_and_run_paper_generalization.py",
           "recover_generalization_paper_gate.py")
LOCAL = ZoneInfo("Asia/Shanghai")


def now() -> str:
    return datetime.now(UTC).isoformat()


def read(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def atomic_json(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def event(message: str) -> None:
    line = f"[{now()}] {message}"
    print(line, flush=True)
    with (WATCH / "checks.log").open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def audit() -> dict:
    tasks = {}
    for task, splits in TASKS.items():
        method = RUN_ROOT / "methods" / "skillopt" / task
        frozen = read(method / "frozen_skill.json")
        current_hash = skill_hash(method / "best_skill")
        unchanged = bool(frozen.get("skill_sha256") == current_hash)
        groups = []
        for split in splits:
            path = RUN_ROOT / "generalization" / task / split / "result.json"
            data = read(path)
            job = Path(data["rollout_dir"]) if data.get("rollout_dir") else None
            evidence = bool(job and (job / "benchmark_result.json").is_file()
                            and (job / "trajectory" / "acp_trajectory.jsonl").is_file()
                            and (job / "trajectory" / "llm_trajectory.jsonl").is_file())
            valid = healthy(data)
            groups.append({"split": split, "complete": valid,
                           "reward": data.get("reward"), "task_passed": data.get("task_passed"),
                           "result": str(path.relative_to(ROOT)),
                           "rollout_id": data.get("rollout_id"),
                           "evidence_present": evidence,
                           "protocol_evidence_valid": data.get("protocol_evidence_valid"),
                           "trajectory_complete": data.get("trajectory_complete")})
        tasks[task] = {"complete": sum(g["complete"] for g in groups),
                       "total": len(splits), "groups": groups,
                       "frozen_skill_unchanged": unchanged,
                       "frozen_skill_sha256": current_hash,
                       "train_reward": read(method / "method_result.json").get("reward")}
    return tasks


def processes(task: str) -> list[dict]:
    result = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,pgid=,command="],
                            capture_output=True, text=True, check=True, timeout=20)
    found = []
    for line in result.stdout.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) != 4:
            continue
        pid, ppid, pgid, cmd = parts
        if f"--task {task}" not in cmd or not any(f"/scripts/{s}" in cmd for s in SCRIPTS):
            continue
        found.append({"pid": int(pid), "ppid": int(ppid), "pgid": int(pgid)})
    return found


def latest_job(task: str, split: str) -> Path | None:
    for job in sorted((RUN_ROOT / "jobs" / "skillopt").glob(f"{task}-*"), reverse=True):
        stage = str(read(job / "executor_request.json").get("stage", ""))
        if stage.startswith(f"frozen-{split}-"):
            return job
    return None


def job_activity(job: Path | None, fallback: float) -> tuple[float, float]:
    if job is None:
        return fallback, fallback
    request = job / "executor_request.json"
    started = request.stat().st_mtime if request.exists() else fallback
    paths = [job / name for name in (
        "trajectory/acp_trajectory.jsonl", "trajectory/llm_trajectory.jsonl",
        "agent/install-stdout.txt", "benchmark_result.json")]
    updated = max([started] + [p.stat().st_mtime for p in paths if p.is_file()])
    return started, updated


def stalled(at: float, started: float, updated: float, idle: float, maximum: float) -> bool:
    return at - updated > idle or at - started > maximum


def stop_task(task: str, procs: list[dict], job: Path | None, reason: str) -> None:
    if job:
        atomic_json(job / f"watchdog_interruption_{int(time.time())}.json",
                    {"time": now(), "reason": reason, "counts_as_valid_result": False})
    for pgid in sorted({p["pgid"] for p in procs}):
        if pgid == os.getpgrp() or pgid < 2:
            raise RuntimeError("Refusing to signal the watchdog process group")
        try:
            os.killpg(pgid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    time.sleep(3)
    for proc in processes(task):
        try:
            os.kill(proc["pid"], signal.SIGKILL)
        except ProcessLookupError:
            pass
    # Only containers from this exact interrupted rollout are removed.
    if job:
        project = job.name.lower()
        result = subprocess.run(["docker", "ps", "-aq", "--filter",
                                 f"label=com.docker.compose.project={project}"],
                                capture_output=True, text=True, timeout=30)
        ids = result.stdout.split()
        if ids:
            subprocess.run(["docker", "rm", "-f", *ids], capture_output=True, timeout=60)
    event(f"recovered {task}: stopped interrupted processes; reason={reason}")


def launch(task: str) -> int:
    health = subprocess.run(["docker", "info"], capture_output=True, timeout=30)
    if health.returncode:
        subprocess.run(["open", "-a", "Docker"], capture_output=True, timeout=30)
        raise RuntimeError("Docker is unavailable; requested Docker Desktop startup and will recheck")
    log = WATCH / f"{task}-resume.log"
    with log.open("a", encoding="utf-8") as handle:
        proc = subprocess.Popen([
            str(PYTHON), str(ROOT / "scripts" / "run_generalization_pipeline.py"),
            "--task", task,
        ], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT,
            start_new_session=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    event(f"launched missing groups for {task}; pid={proc.pid}")
    return proc.pid


def report(state: dict) -> None:
    local = datetime.now(LOCAL).strftime("%Y-%m-%d %H:%M:%S %Z")
    lines = [f"# 泛化实验验收记录\n\n更新时间：{local}\n",
             "执行顺序：reserves-at-risk-calc 完成后执行 flink-query。paper 不再启动。\n",
             f"巡检截止：{state['deadline_local']}；每 {state['poll_seconds'] // 60} 分钟检查。\n",
             "| 任务 | 已完成 | 组别及得分 |",
             "|---|---:|---|"]
    for task, data in state["tasks"].items():
        scores = "; ".join(f"{g['split']}: {g['reward']:.4%}" if g["complete"] else f"{g['split']}: 待完成" for g in data["groups"])
        lines.append(f"| {task} | {data['complete']}/{data['total']} | {scores} |")
    lines.extend(["", f"当前状态：{state['status']}",
                  "", "完成按有效运行统计，部分得分也计为完成。有效结果不会为提高分数而重跑。",
                  "每组结果路径、轨迹完整性及冻结 Skill 哈希见 status.json。", ""])
    path = WATCH / "acceptance_report.md"
    temp = path.with_suffix(".tmp")
    temp.write_text("\n".join(lines), encoding="utf-8")
    temp.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=float, default=10)
    parser.add_argument("--poll-seconds", type=int, default=300)
    parser.add_argument("--idle-seconds", type=int, default=3600)
    parser.add_argument("--max-job-seconds", type=int, default=10800)
    parser.add_argument("--observe-once", action="store_true")
    args = parser.parse_args()
    WATCH.mkdir(parents=True, exist_ok=True)
    lock = (WATCH / "watch.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("watchdog already running", flush=True)
        return 0
    start = time.time()
    saved = read(WATCH / "session.json")
    deadline = saved.get("deadline_epoch", start + args.hours * 3600)
    if deadline <= start:
        deadline = start + args.hours * 3600
    session = {"started": saved.get("started", now()), "deadline_epoch": deadline,
               "deadline_local": datetime.fromtimestamp(deadline, LOCAL).isoformat(),
               "order": ORDER, "paper_enabled": False}
    if not args.observe_once:
        atomic_json(WATCH / "session.json", session)
    launches = {}
    restart_counts = saved.get("restart_counts", {})
    event("watchdog started; order=reserves then flink; paper disabled")
    while True:
        try:
            tasks = audit()
            target = next((t for t in ORDER if tasks[t]["complete"] < tasks[t]["total"]), None)
            state = {"checked_at": now(), "deadline_local": session["deadline_local"],
                     "deadline_epoch": deadline, "poll_seconds": args.poll_seconds,
                     "tasks": tasks, "status": "all requested groups complete; monitoring evidence"}
            if target:
                if not tasks[target]["frozen_skill_unchanged"]:
                    raise RuntimeError(f"Frozen Skill hash mismatch: {target}; manual inspection required")
                pending = next(g["split"] for g in tasks[target]["groups"] if not g["complete"])
                procs = processes(target)
                state.update({"active_task": target, "active_split": pending, "pids": [p["pid"] for p in procs]})
                job = latest_job(target, pending)
                job_start, updated = job_activity(job, launches.get(target, start))
                state.update({"latest_job": job.name if job else None,
                              "idle_seconds": round(time.time() - updated),
                              "job_elapsed_seconds": round(time.time() - job_start)})
                state["status"] = f"{target}/{pending}: running" if procs else f"{target}/{pending}: resuming"
                if not args.observe_once and time.time() < deadline:
                    if procs and stalled(time.time(), job_start, updated, args.idle_seconds, args.max_job_seconds):
                        stop_task(target, procs, job, "no progress for an hour or job exceeded three hours")
                        procs = []
                    if not procs:
                        # Inspect the frozen result only; never edit Skills based on held-out scores.
                        launches[target] = time.time()
                        state["launched_pid"] = launch(target)
                        restart_counts[target] = restart_counts.get(target, 0) + 1
            session["restart_counts"] = restart_counts
            if not args.observe_once:
                atomic_json(WATCH / "session.json", session)
            atomic_json(WATCH / "status.json", state)
            report(state)
            counts = ", ".join(f"{t}={tasks[t]['complete']}/{tasks[t]['total']}" for t in ORDER)
            event(f"check: {counts}; {state['status']}")
        except Exception as exc:
            event(f"check error: {type(exc).__name__}: {str(exc)[:500]}; retry on next check")
            atomic_json(WATCH / "last_error.json", {"checked_at": now(), "error": repr(exc)[:1000]})
        if args.observe_once or time.time() >= deadline:
            event("watchdog observation complete" if args.observe_once else "handoff window ended")
            return 0
        # Brief sleeps keep signals responsive; background checks run every five minutes.
        next_check = min(time.time() + args.poll_seconds, deadline)
        while time.time() < next_check:
            time.sleep(min(10, max(0, next_check - time.time())))


if __name__ == "__main__":
    raise SystemExit(main())
