#!/usr/bin/env python3
"""Rerun group_01 after a generic runtime fix; keep the original result."""
from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from adapters.common.executor_api import run_method_skill, write_json  # noqa: E402
from scripts.run_generalization_pipeline import RUN_ROOT, configure_env, healthy, skill_hash  # noqa: E402

RERUN = RUN_ROOT / "reruns" / "reserves-group01-toolchain-20261213"


def stamp() -> str:
    return datetime.now(UTC).isoformat()


def log(message: str) -> None:
    print(f"[{stamp()}] {message}", flush=True)


def check_invariants(manifest: dict) -> None:
    bundle = RUN_ROOT / "methods" / "skillopt" / "reserves-at-risk-calc" / "best_skill"
    if skill_hash(bundle) != manifest["frozen_skill_sha256"]:
        raise RuntimeError("Frozen Skill changed; refusing to rerun")
    runtime = RERUN / "runtime_tasks" / "reserves-at-risk-calc"
    for relative, expected in manifest["unchanged_task_and_verifier_sha256"].items():
        if hashlib.sha256((runtime / relative).read_bytes()).hexdigest() != expected:
            raise RuntimeError(f"Task or verifier changed: {relative}")


def main() -> int:
    configure_env()
    os.environ.pop("DOCKER_DEFAULT_PLATFORM", None)
    manifest_path = RERUN / "rerun_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    check_invariants(manifest)
    validation = json.loads((RERUN / "runtime_validation.json").read_text())
    if not validation["control_reproduced_failures"] or not validation["fixed_environment_passed"]:
        raise RuntimeError("Runtime fix has not passed the generic control test")
    final_path = RERUN / "result.json"
    if final_path.is_file() and healthy(json.loads(final_path.read_text())):
        log("Rerun already has a valid result; no additional model calls")
        return 0
    canonical = RUN_ROOT / "generalization" / "reserves-at-risk-calc" / "group_01" / "result.json"
    original = RERUN / "original_result.json"
    if not original.exists():
        shutil.copy2(canonical, original)
    write_json(canonical.with_name("runtime_fix_rerun_pending.json"), {
        "started_at": stamp(), "original_result": str(original),
        "reason": "original run affected by named-style read failures and future-function serialization",
        "rerun_manifest": str(manifest_path), "old_score_is_superseded_after_valid_rerun": True,
    })
    manifest.update({"status": "running", "started_at": stamp(),
                     "selection_rule": "first comparable corrected-runtime attempt regardless of score",
                     "manual_changes_to_answers": False})
    write_json(manifest_path, manifest)
    runtime = RERUN / "runtime_tasks" / "reserves-at-risk-calc"
    bundle = RUN_ROOT / "methods" / "skillopt" / "reserves-at-risk-calc" / "best_skill"
    attempts = RERUN / "attempts"
    attempts.mkdir(exist_ok=True)
    first_number = max([0] + [int(p.stem.split("_")[-1]) for p in attempts.glob("attempt_*.json")]) + 1
    for attempt in range(first_number, first_number + 3):
        check_invariants(manifest)
        log(f"starting corrected-runtime group_01 attempt={attempt}; GPT-5.2; unchanged frozen Skill; max_iterations=60")
        write_json(RERUN / "status.json", {"status": "running", "updated_at": stamp(), "attempt": attempt})
        try:
            result = run_method_skill(
                task_id="reserves-at-risk-calc", method_id="skillopt",
                run_id=RUN_ROOT.name, skill_bundle=bundle, task_root_override=runtime,
                stage=f"frozen-group_01-toolchain-fixed-attempt-{attempt}",
                persist_method_result=False,
            )
        except Exception as exc:
            result = {"execution_ok": False, "comparable": False,
                      "error": repr(exc), "traceback": traceback.format_exc(),
                      "error_category": "rerun_infrastructure_exception"}
        write_json(attempts / f"attempt_{attempt}.json", result)
        check_invariants(manifest)
        log(f"attempt={attempt}; comparable={healthy(result)}; reward={result.get('reward')}; termination={result.get('termination_reason')}")
        if not healthy(result):
            continue
        result["rerun_provenance"] = {
            "type": "corrected_runtime", "original_result": str(original),
            "runtime_validation": str(RERUN / "runtime_validation.json"),
            "manifest": str(manifest_path), "frozen_skill_unchanged": True,
            "inputs_prompt_verifier_and_iteration_limit_unchanged": True,
            "selected_without_score_threshold": True,
        }
        write_json(final_path, result)
        backup = canonical.with_name("result.original-toolchain.json")
        if not backup.exists():
            shutil.copy2(original, backup)
        write_json(canonical, result)
        pending = canonical.with_name("runtime_fix_rerun_pending.json")
        if pending.exists():
            shutil.move(str(pending), str(RERUN / "completed_rerun_request.json"))
        manifest.update({"status": "complete", "completed_at": stamp(),
                         "reward": result.get("reward"), "rollout_id": result.get("rollout_id"),
                         "result": str(final_path), "original_result_preserved": str(backup)})
        write_json(manifest_path, manifest)
        write_json(RERUN / "status.json", {"status": "complete", "updated_at": stamp(),
                   "reward": result.get("reward"), "rollout_id": result.get("rollout_id")})
        from scripts.watch_generalization_handoff import audit, report, WATCH
        if WATCH.exists():
            state = json.loads((WATCH / "status.json").read_text())
            state.update({"checked_at": stamp(), "tasks": audit(),
                          "status": "all groups complete; reserves group_01 superseded by corrected-runtime rerun",
                          "runtime_fix_rerun": str(manifest_path)})
            write_json(WATCH / "status.json", state)
            report(state)
        log("completed; original result retained; corrected-runtime result promoted with provenance")
        return 0
    write_json(RERUN / "status.json", {"status": "retry_required", "updated_at": stamp(),
               "reason": "all three attempts had infrastructure errors; no scored result replaced"})
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
