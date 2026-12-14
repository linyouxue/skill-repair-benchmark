#!/usr/bin/env python3
"""Read-only GPT-5.2 process supplement; no model calls or score changes."""
from __future__ import annotations

import csv
import difflib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "main-upload-worktree/evaluation/results/SkillOpt-GPT52-31-EvidenceFix-20261018"
REPOSITORY = "https://github.com/linyouxue/skill-repair-benchmark"
REF = "73769f72a0ab5e65e61218b1277f6fee1387bf59"
BASELINE_REF = "fdedc4277a67d460db5ef4cf4a82e47b91f3058a"
PKG = "evaluation/results/SkillOpt-GPT52-31-EvidenceFix-20261018"
BASELINE = "evaluation/results/GPT52-AllTasks-RepresentativeRuns-20260916"
SKILL = ROOT / "skill-repair-benchmark/.agents/skills/benchflow-experiment-review"
PRIORITY = {"azure-bgp-oscillation-route-leak", "data-to-d3", "dialogue-parser", "exceltable-in-ppt",
            "exoplanet-detection-period", "manufacturing-equipment-maintenance", "python-scala-translation",
            "sec-financial-report", "software-dependency-audit"}


def load(path: Path) -> dict:
    return json.loads(path.read_text()) if path.is_file() else {}


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


VALIDATOR = module("process_review_validator", SKILL / "scripts/validate_run_artifacts.py")
CATALOG = module("process_skill_catalog", SKILL / "scripts/extract_harness_skills.py")


def link(path: str, ref: str = REF, line: int | None = None) -> dict:
    value = {"repository_path": path, "source_commit": ref,
             "url": f"{REPOSITORY}/blob/{ref}/{path}"}
    if line:
        value.update(line=line, url=value["url"] + f"#L{line}")
    return value


def archive_link(path: Path) -> dict | None:
    if not path.exists():
        return None
    return link(PKG + "/" + path.relative_to(ARCHIVE).as_posix())


def local_job_link(job: Path, source_run: str, task: str, baseline: bool) -> dict:
    if baseline:
        return link(f"{BASELINE}/tasks/{task}/selected_run", BASELINE_REF)
    return link(f"{PKG}/runs/{source_run}/jobs/skillopt/{job.name}")


def file_manifest(root: Path) -> list[dict]:
    if not root.is_dir():
        return []
    return [{"file": p.relative_to(root).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
             "bytes": p.stat().st_size} for p in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()) if p.is_file() and not p.is_symlink()]


def digest_bundle(root: Path) -> str | None:
    files = file_manifest(root)
    if not files:
        return None
    h = hashlib.sha256()
    for f in files:
        name = f["file"].encode(); body = (root / f["file"]).read_bytes()
        h.update(len(name).to_bytes(8, "big")); h.update(name)
        h.update(len(body).to_bytes(8, "big")); h.update(body)
    return "sha256:" + h.hexdigest()


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        return value.replace(str(ROOT) + "/", "source-workspace://")
    return value


def loading(job: Path, fallback_bundle: Path, job_ref: dict) -> dict:
    request = load(job / "executor_request.json"); config = load(job / "config.json"); result = load(job / "result.json")
    executor = result.get("executor", {})
    expected = (request.get("skill_bundle_manifest") or {}).get("skill_bundle_sha256") or config.get("executor", {}).get("skill_bundle_sha256")
    observed = executor.get("observed_skill_bundle_sha256")
    if not observed:
        shas = {p.get("skill_bundle_sha256") for p in executor.get("prompt_runs", []) if p.get("skill_bundle_sha256")}
        if len(shas) == 1:
            observed = shas.pop()
    snapshot = job / "inputs/skills"
    if not snapshot.is_dir():
        snapshot = fallback_bundle
        snapshot_origin = ("linked_original_bundle; baseline job omitted duplicate inputs"
                           if request.get("condition") == "original-skill"
                           else "candidate_reference_only; runtime_snapshot_missing; not proof of actual loading")
    else:
        snapshot_origin = "exact runtime inputs/skills snapshot"
    computed = digest_bundle(snapshot)
    expected_names = []
    for skill_file in snapshot.rglob("SKILL.md") if snapshot.is_dir() else []:
        match = re.search(r"(?m)^name:\s*(.+)$", skill_file.read_text())
        expected_names.append(match.group(1).strip().strip('\"\'') if match else skill_file.parent.name)
    expected_names.sort()
    catalog = {}
    trajectory = job / "trajectory/llm_trajectory.jsonl"
    if trajectory.is_file():
        first = []
        with trajectory.open() as stream:
            for _, line in zip(range(4), stream):
                if line.strip():
                    first.append(json.loads(line))
        bodies = [(i, rp, b, "llm") for i, rp, b in CATALOG.request_bodies(first)]
        acp = job / "trajectory/acp_trajectory.jsonl"
        if acp.is_file():
            with acp.open() as stream:
                for i, line in zip(range(6), stream):
                    event = json.loads(line)
                    text = event.get("text", "")
                    if "<SKILLS>" in text or "<SKILL_FILE" in text:
                        bodies.append((i, "ACP captured system prompt", {"system": text}, "acp"))
        for index, request_path, body, source_kind in bodies:
            extracted = CATALOG.extract_openhands(body)
            if extracted is not None:
                names = sorted({s["name"] for s in extracted["skills"]})
                text = extracted.get("_source_text", "")
                startup_text = CATALOG.first_text_block(body)
                preloaded = []
                for skill_path, content in re.findall(r'<SKILL_FILE path="([^\"]+)">\n?(.*?)</SKILL_FILE>', startup_text, re.S):
                    match = re.search(r"(?m)^name:\s*(.+)$", content)
                    name = match.group(1).strip().strip('\"\'') if match else Path(skill_path).parent.name
                    local = snapshot / skill_path
                    preloaded.append({"name": name, "skill_path": skill_path,
                                      "injected_content_sha256": hashlib.sha256(content.encode()).hexdigest(),
                                      "matches_snapshot_file": local.is_file() and content.encode() == local.read_bytes()})
                loaded_names = set(names) | {p["name"] for p in preloaded if p["matches_snapshot_file"]}
                catalog = {"source": "request.body startup native catalog and explicit SKILL_FILE injection" if source_kind == "llm" else "ACP captured startup system prompt; LLM proxy record omitted system context",
                           "trajectory_kind": source_kind, "trajectory_line": index + 1,
                           "trajectory_source": link(job_ref["repository_path"] + "/trajectory/" + source_kind + "_trajectory.jsonl", job_ref["source_commit"], index + 1),
                           "request_path": request_path, "catalog_sha256": hashlib.sha256(text.encode()).hexdigest(),
                           "all_catalog_skill_count": len(names), "expected_task_skills": expected_names,
                           "native_catalog_task_skills_found": [n for n in expected_names if n in names],
                           "preloaded_skill_files": preloaded,
                           "task_skills_found": [n for n in expected_names if n in loaded_names],
                           "all_expected_task_skills_found": all(n in loaded_names for n in expected_names),
                           "task_skills_loading": int(bool(expected_names) and all(n in loaded_names for n in expected_names))}
                break
    return {"run": job_ref, "condition": request.get("condition"),
            "config": link(job_ref["repository_path"] + "/config.json", job_ref["source_commit"]),
            "executor_request": link(job_ref["repository_path"] + "/executor_request.json", job_ref["source_commit"]),
            "recorded_expected_bundle_sha256": expected, "recorded_observed_bundle_sha256": observed,
            "bundle_file_origin": snapshot_origin, "computed_bundle_sha256": computed,
            "computed_matches_expected_and_observed": bool(computed and computed == expected == observed),
            "file_manifest": file_manifest(snapshot), "startup_catalog": catalog}


def patch(before: Path, after: Path) -> tuple[str, list[dict]]:
    b = {x["file"]: x for x in file_manifest(before)}; a = {x["file"]: x for x in file_manifest(after)}
    changes = []; text = []
    for name in sorted(set(b) | set(a)):
        old = (before / name).read_bytes() if name in b else b""
        new = (after / name).read_bytes() if name in a else b""
        if old == new:
            continue
        changes.append({"file": name, "before_sha256": b.get(name, {}).get("sha256"), "after_sha256": a.get(name, {}).get("sha256")})
        try:
            text.extend(difflib.unified_diff(old.decode().splitlines(keepends=True), new.decode().splitlines(keepends=True), fromfile="before/" + name, tofile="candidate/" + name))
        except UnicodeDecodeError:
            text.append(f"Binary file changed: {name}\n")
    return "".join(text), changes


def trace_steps(job: Path, job_ref: dict) -> list[dict]:
    trajectory = job / "trajectory/acp_trajectory.jsonl"
    if not trajectory.is_file():
        return []
    out = []
    with trajectory.open() as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            e = json.loads(line)
            if e.get("type") != "tool_call":
                continue
            title = str(e.get("title", ""))
            content = json.dumps(e.get("content", ""), ensure_ascii=False)
            if e.get("kind") in ("edit", "write", "create") or re.search(r"write_text|write_bytes|cat\s*>|cat\s+<<|open\([^\n]{0,100}['\"]w|str_replace|apply_patch|Create .*\.(?:py|js|ts|sh|cpp|java)", title + content, re.I):
                out.append({"acp_line": number, "tool_call_id": e.get("tool_call_id"), "kind": e.get("kind"),
                            "title": title[:700], "status": e.get("status"),
                            "event_sha256": hashlib.sha256(line.encode()).hexdigest(),
                            "source": link(job_ref["repository_path"] + "/trajectory/acp_trajectory.jsonl", job_ref["source_commit"], number),
                            "evidence_kind": "original_tool_event_reference; not a recovered final workspace file"})
    return out


def files_in_verifier(job: Path, job_ref: dict) -> list[dict]:
    score_files = {"reward.txt", "reward.json", "test-stdout.txt", "ctrf.json", "pytest_output.txt", "test_output.log", "output.log", "failed_reasons.txt"}
    out = []
    for p in sorted((job / "verifier").rglob("*")):
        if p.is_file() and p.name not in score_files:
            out.append({"file": p.relative_to(job).as_posix(), "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                        "bytes": p.stat().st_size, "source": link(job_ref["repository_path"] + "/" + p.relative_to(job).as_posix(), job_ref["source_commit"]),
                        "classification": "verifier-retained artifact; may be a graded deliverable, render, input or diagnostic"})
    return out


def baseline_public_join() -> dict:
    raw = subprocess.check_output(["git", "-C", str(ROOT / "eval/skill-repair-benchmark"),
                                   "ls-tree", "-r", "-z", BASELINE_REF, "--", BASELINE])
    tree = {}
    for item in raw.split(b"\0"):
        if item:
            head, name = item.split(b"\t", 1)
            tree[name.decode()] = head.split()[2].decode()
    rows = []
    for task in load(ARCHIVE / "submission/run_status.json")["tasks"]:
        b = load(ARCHIVE / "runs" / task["source_run_id"] / "baseline/original-skill" / task["task_id"] / "benchmark_result.json")
        job = Path(b["rollout_dir"])
        files = []
        for name in ("executor_request.json", "config.json", "result.json", "trajectory/acp_trajectory.jsonl", "trajectory/llm_trajectory.jsonl"):
            body = (job / name).read_bytes()
            digest = hashlib.sha1(b"blob " + str(len(body)).encode() + b"\0" + body).hexdigest()
            target = f"{BASELINE}/tasks/{task['task_id']}/selected_run/{name}"
            files.append({"file": name, "source_rollout_id": b["rollout_id"],
                          "local_original_git_blob_sha1": digest, "public_git_blob_sha1": tree.get(target),
                          "same_bytes": digest == tree.get(target), "public_source": link(target, BASELINE_REF)})
        rows.append({"task_id": task["task_id"], "selected_original_after_revert": task["selected_original_baseline_after_revert"],
                     "source_rollout_id": b["rollout_id"], "all_core_files_identical": all(f["same_bytes"] for f in files), "files": files})
    return {"policy": "Join public baseline by exact original run and Git blob identity; task name alone is insufficient.",
            "tasks": rows, "task_count": len(rows), "all_core_files_identical": all(r["all_core_files_identical"] for r in rows)}


def main() -> None:
    baseline_join = baseline_public_join()
    write(OUT / "baseline_public_join.json", baseline_join)
    assert baseline_join["all_core_files_identical"], "Do not publish mismatched baseline source links"
    status = load(ARCHIVE / "submission/run_status.json")
    official = {r["task_id"]: r for r in status["tasks"]}
    evidences = {r["task_id"]: r for r in load(ARCHIVE / "submission/evidence_index.json")["tasks"]}
    tasks = []; selected_gate = []; rounds_flat = []; missing = []; scores = []
    for task, row in official.items():
        source_run = row["source_run_id"]
        method = ARCHIVE / "runs" / source_run / "methods/skillopt" / task
        before = method / "before_skill"
        result = load(method / "method_result.json")
        baseline_result = load(ARCHIVE / "runs" / source_run / "baseline/original-skill" / task / "benchmark_result.json")
        baseline_job = Path(baseline_result.get("rollout_dir", ""))
        if not baseline_job.is_dir():
            baseline_job = ROOT / "experiments" / source_run / "jobs/baseline-original-skill" / baseline_result["rollout_id"]
        chosen_original = row["selected_original_baseline_after_revert"]
        selected_job = baseline_job if chosen_original else ARCHIVE / "runs" / source_run / "jobs/skillopt" / row["rollout_id"]
        selected_ref = local_job_link(selected_job, source_run, task, chosen_original)
        loaded = loading(selected_job, before, selected_ref)
        jobcheck = clean(VALIDATOR.validate_rollout(selected_job))
        jobcheck["task_id"] = task
        jobcheck["run"] = selected_ref
        selected_gate.append(jobcheck)
        directory = OUT / "tasks" / task
        write(directory / "loaded_skill.json", loaded)
        steps = trace_steps(selected_job, selected_ref)
        write(directory / "program_steps.json", {"run": selected_ref, "extraction_policy": "Index original ACP tool events only; do not reconstruct or claim final program files.", "steps": steps})
        retained = files_in_verifier(selected_job, selected_ref)
        actual_exports = [p for sub in ("artifacts", "outputs", "task_workspace", "workspace") for p in (selected_job / sub).rglob("*") if p.is_file()]
        output_status = "workspace_files_exported" if actual_exports else "final_workspace_not_exported"
        missing.append({"task_id": task, "selected_rollout_id": row["rollout_id"], "status": output_status,
                        "verifier_retained_artifact_count": len(retained), "program_write_events_indexed": len(steps),
                        "note": "Existing verifier-retained files and tool events are linked; a complete final workspace is not inferred from them."})
        rounds = []; histories = []
        for run in sorted((ARCHIVE / "runs").iterdir()):
            m = run / "methods/skillopt" / task
            if not m.is_dir():
                continue
            loop = load(m / "workspace/repair_loop.json")
            current = m / "before_skill"
            history = {"source_run_id": run.name, "is_selected_composite_source": run.name == source_run,
                       "method_result": archive_link(m / "method_result.json"), "rounds": []}
            # A failed method can still have gate results without a finished loop.
            by_round = {int(x["round"]): x for x in loop.get("rounds", [])}
            round_dirs = sorted((m / "workspace").glob("round_*"), key=lambda p: int(p.name.split("_")[-1]))
            for rd in round_dirs:
                n = int(rd.name.split("_")[-1]); dec = load(rd / "decision.json") or by_round.get(n, {})
                candidate = rd / "candidate_skill"
                gate = load(rd / "gate_result.json")
                if not candidate.is_dir() and gate.get("rollout_id"):
                    candidate = run / "jobs/skillopt" / gate["rollout_id"] / "inputs/skills"
                attempts = []
                for a in sorted((rd / "gate_attempts").glob("*.json")):
                    ar = load(a); rid = ar.get("rollout_id")
                    arjob = run / "jobs/skillopt" / rid if rid else None
                    attempt_ref = archive_link(arjob) if arjob else None
                    al = loading(arjob, candidate, attempt_ref) if arjob and arjob.is_dir() and attempt_ref else None
                    attempt = {"record": archive_link(a), "rollout_id": rid, "run": attempt_ref,
                               "reward": ar.get("reward"), "task_passed": ar.get("task_passed"),
                               "execution_ok": ar.get("execution_ok"), "comparable": ar.get("comparable"),
                               "error_category": ar.get("error_category"), "termination_reason": ar.get("termination_reason"),
                               "loaded_skill": al,
                               "verifier": link(attempt_ref["repository_path"] + "/verifier", attempt_ref["source_commit"]) if attempt_ref and any(p.is_file() for p in (arjob / "verifier").rglob("*")) else None,
                               "verifier_artifact_status": "present" if arjob and any(p.is_file() for p in (arjob / "verifier").rglob("*")) else "missing_for_this_attempt; preserve its original execution error, no fabricated score"}
                    attempts.append(attempt)
                patch_rel = None; changes = []
                if current.is_dir() and candidate.is_dir():
                    diff, changes = patch(current, candidate)
                    patch_rel = f"tasks/{task}/histories/{run.name}/round-{n}/diff.patch"
                    write(OUT / patch_rel, diff or "# No byte changes between start bundle and candidate.\n")
                record = {"round": n, "candidate": archive_link(candidate), "diagnosis": archive_link(rd / "diagnosis.json"),
                          "diagnosis_raw": archive_link(rd / "diagnosis_raw.json"),
                          "diagnosis_samples": [archive_link(p) for p in sorted((rd / "diagnosis_samples").glob("sample_*.json"))],
                          "optimization_manifest": archive_link(rd / "optimization_manifest.json"),
                          "decision_record": archive_link(rd / "decision.json"), "decision": dec.get("decision"),
                          "reason": dec.get("reason"), "reward": gate.get("reward"), "task_passed": gate.get("task_passed"),
                          "attempts": attempts, "diff_patch": patch_rel, "changed_files": changes,
                          "score_policy": "Only actual recorded gate attempts are scored; no score is invented for an unevaluated candidate."}
                history["rounds"].append(record)
                rounds_flat.append({"task_id": task, "source_run_id": run.name, "round": n,
                                    "selected_source": run.name == source_run, "decision": dec.get("decision"),
                                    "reward": gate.get("reward"), "rollout_id": gate.get("rollout_id"),
                                    "attempt_count": len(attempts), "diff_patch": patch_rel})
                if dec.get("decision") == "keep" and candidate.is_dir():
                    current = candidate
            histories.append(history)
            if run.name == source_run:
                rounds = history["rounds"]
        chosen_round = next((r["round"] for r in result.get("repair_loop", []) if r.get("rollout_id") == row["rollout_id"]), None)
        selection = {"task_id": task, "source_run_id": source_run, "rollout_id": row["rollout_id"],
                     "selected_round": None if chosen_original else chosen_round,
                     "executed_repair_rounds": len(rounds), "kept_original": chosen_original,
                     "original_first_run_passed": baseline_result.get("task_passed") is True,
                     "candidate_rounds_if_original_first_pass": 0 if baseline_result.get("task_passed") is True else None,
                     "reason": "All evaluated candidates reverted; retain the historical original baseline result." if chosen_original else "Selected by the recorded same-task keep/revert gate.",
                     "reward": row["reward"], "task_passed": row["task_passed"],
                     "method_result": archive_link(method / "method_result.json"),
                     "loop": archive_link(method / "workspace/repair_loop.json"), "selected_run": selected_ref}
        write(directory / "selection.json", selection)
        write(directory / "rounds.json", {"task_id": task, "histories": histories})
        write(directory / "outputs.json", {"task_id": task, "selected_run": selected_ref, "workspace_status": output_status,
                                           "verifier_retained_artifacts": retained, "program_steps": "program_steps.json",
                                           "complete_final_delivery_recovered": False})
        record = {"task_id": task, "priority_in_notification": task in PRIORITY,
                  "source_run_id": source_run, "selected_rollout_id": row["rollout_id"], "reward": row["reward"],
                  "task_passed": row["task_passed"], "kept_original": chosen_original,
                  "original_first_run_passed": baseline_result.get("task_passed") is True,
                  "repair_rounds_in_selected_source": len(rounds), "history_count": len(histories),
                  "original_bundle": archive_link(before), "selected_bundle": archive_link(method / "best_skill"),
                  "selected_run": selected_ref, "selected_score": link(selected_ref["repository_path"] + "/benchmark_result.json", selected_ref["source_commit"]),
                  "baseline_score_metadata": archive_link(ARCHIVE / "runs" / source_run / "baseline/original-skill" / task / "benchmark_result.json"),
                  "baseline_run": local_job_link(baseline_job, source_run, task, True),
                  "selection": f"tasks/{task}/selection.json", "rounds": f"tasks/{task}/rounds.json",
                  "loaded_skill": f"tasks/{task}/loaded_skill.json", "outputs": f"tasks/{task}/outputs.json",
                  "program_steps": f"tasks/{task}/program_steps.json", "final_workspace_status": output_status,
                  "bundle_hash_evidence_matches": loaded["computed_matches_expected_and_observed"],
                  "selected_bundle_matches_actual_run": digest_bundle(method / "best_skill") == loaded["computed_bundle_sha256"],
                  "hard_artifact_gate_healthy": jobcheck["healthy"]}
        tasks.append(record)
        scores.append({k: record[k] for k in ("task_id", "priority_in_notification", "source_run_id", "selected_rollout_id", "reward", "task_passed", "kept_original", "repair_rounds_in_selected_source", "history_count", "bundle_hash_evidence_matches", "hard_artifact_gate_healthy", "final_workspace_status")})
        print(task, "original" if chosen_original else "candidate", "artifact_gate", jobcheck["healthy"], "bundle", loaded["computed_matches_expected_and_observed"], flush=True)
    write(OUT / "task_process_index.json", {"source_commit": REF, "published_archive_tree_sha": "7b79c14be7e8d4ac8958e7fa2d9e6916e96ba9f8", "tasks": tasks})
    for name, rows in (("task_process_index.csv", scores), ("round_scores.csv", rounds_flat)):
        buf = io.StringIO(); writer = csv.DictWriter(buf, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows); write(OUT / name, buf.getvalue())
    write(OUT / "missing_deliverables.json", {"policy": "Do not fabricate sandbox deliverables or reconstruct scored programs as original outputs.", "tasks": missing})
    write(OUT / "artifact_gate.json", {"validator": "benchflow-experiment-review/scripts/validate_run_artifacts.py",
          "validator_source_sha256": hashlib.sha256((SKILL / "scripts/validate_run_artifacts.py").read_bytes()).hexdigest(), "runs": selected_gate,
          "healthy": sum(x["healthy"] for x in selected_gate), "unhealthy": sum(not x["healthy"] for x in selected_gate),
          "historical_scores_changed": False})
    legacy = {"archive": link("evaluation/results/SkillOpt-adapted-gpt52-n3L4R2-v25/PACKAGING.json"),
              "declared_optimizer_model": "tatu/gpt-5.5@CODING_TATU", "declared_executor_model": "tatu/gpt-5.5@CODING_TATU",
              "source_run_id": "skillsbench87-gpt52-skillopt-n3L4R2-20260920T130308Z",
              "scope": "Historical adapted experiment; directory spelling includes GPT52 but recorded optimizer and executor are GPT5.5.",
              "same_task_does_not_imply_same_rollout": True,
              "policy": "Do not substitute the current 31-task GPT5.2 runs for this archive. It is not included in the current score table. Preserve source references and model-label difference until exact original-run evidence is joined."}
    write(OUT / "legacy_model_provenance.json", legacy)
    validation = {"tasks": len(tasks), "priority_tasks": len(PRIORITY), "selected_original_after_revert": sum(x["kept_original"] for x in tasks),
                  "baseline_first_passed": sum(x["original_first_run_passed"] for x in tasks),
                  "task_bundle_hash_matches": sum(x["bundle_hash_evidence_matches"] for x in tasks),
                  "selected_bundle_matches_actual_run": sum(x["selected_bundle_matches_actual_run"] for x in tasks),
                  "public_baseline_same_run_core_files_matched": sum(f["same_bytes"] for t in baseline_join["tasks"] for f in t["files"]),
                  "startup_task_skill_loading_verified": sum(load(OUT / x["loaded_skill"])["startup_catalog"].get("all_expected_task_skills_found", False) for x in tasks),
                  "selected_artifact_gate_healthy": sum(x["healthy"] for x in selected_gate),
                  "round_records_across_published_histories": len(rounds_flat),
                  "complete_final_workspaces_recovered": 0,
                  "new_model_calls": 0, "scores_modified": False,
                  "verdict": "publishable_with_quarantines: source-scored histories retained; missing final workspaces explicitly marked; artifact-gate results attached"}
    assert len(tasks) == 31 and len([x for x in tasks if x["task_passed"]]) == 10
    write(OUT / "validation.json", validation)
    table = "\n".join(f"| {x['task_id']} | {x['reward']} | {'原包回退' if x['kept_original'] else '修复候选'} | {x['repair_rounds_in_selected_source']} | [选版]({x['selection']}) | [实际加载]({x['loaded_skill']}) | [交付/程序线索]({x['outputs']}) |" for x in tasks)
    write(OUT / "README.md", f"""# GPT‑5.2 31 题基础实验：中间过程补档索引

本补档把已公布的同次运行串联为：原包 → 每轮候选/诊断/差异 → 实际加载清单 → 完整轨迹/原始评分 → 最终选版。只新增索引和由原件计算的 diff，不调用模型、不重跑、不改分。正式原始包固定到 commit `{REF}`；其目录树为 `7b79c14be7e8d4ac8958e7fa2d9e6916e96ba9f8`。

## 从哪里开始

- [31 题机器索引](task_process_index.json) / [CSV](task_process_index.csv)。
- [全部已发布历史轮次分数](round_scores.csv)：包含本轮选定来源及已被取代的早期来源，不把后者重复计作新的31题成绩。
- 每题 `selection.json` 区分保留候选和退回原包；`rounds.json` 列出每个真实 gate attempt 的原始分数与诊断位置；每轮 diff.patch 由起始包与保存的候选逐字节比较生成。
- `loaded_skill.json` 记录请求/配置/观察到的 bundle SHA、逐文件 SHA‑256，以及启动原生 Skill catalog / 显式 SKILL_FILE 注入的原始行号和内容哈希。Excel 的两个 Skill 以完整正文预载，逐字节核对预载正文与运行快照；不能只因原生 catalog 不列它们就判为未加载。旧基线的代理 LLM 请求未保存系统上下文时，回溯同次 ACP 的启动 System Prompt，而非据此判为没加载。原始基线未重复上传 inputs 时，使用正式 before_skill 与记录的预期/观察哈希对齐，不声称拥有缺失的原始输入快照。
- [原始基线与公开归档的同次运行核对](baseline_public_join.json)：逐题比较请求、配置、结果、ACP 和 LLM 原件的 Git blob 哈希，不仅按题名拼接。
- [执行证据门控](artifact_gate.json) 使用仓库 benchflow-experiment-review 的原 validator；严格门控不通过的记录单列，不因此重写历史成绩。

## 当前结论及缺口

31 题原成绩仍为 10 通过、21 未通过。21 题最终采用修复候选，10 题两轮回退后采用原始基线；本表没有“原包首跑通过、0轮候选”的题。所选运行硬门控通过 {validation['selected_artifact_gate_healthy']}/31；实际用包哈希对应通过 {validation['task_bundle_hash_matches']}/31；启动任务 Skill 正文/目录对应通过 {validation['startup_task_skill_loading_verified']}/31，最终 best_skill 与真正选定运行用包对应31/31。原始基线31题的5类核心文件与公开同次运行逐字节核对155/155一致。

这31个所选运行均没有留存完整的最终 /app 工作区导出。`outputs.json` 明确列出评分器留存的文件，例如 PPTX、XLSX、截图或诊断；这些文件的身份按原始位置标注，不把截图当完整网页程序。`program_steps.json` 只指向真实 ACP 工具调用的行号和事件哈希；它不是重新生成的交付文件。[缺失清单](missing_deliverables.json) 保留各题最终工作区缺口，不能据此宣称全部最终交付已补齐。

通知优先的九题均在下表中标识于 JSON/CSV 的 priority_in_notification 字段。无需复制正式包已公开的原件；链接统一携带固定 commit 和同一 run ID。

| 任务 | 选定结果分数 | 最终选用 | 实际修复轮数 | 选版 | 加载证据 | 交付/程序 |
|---|---:|---|---:|---|---|---|
{table}

## 历史同名批次的边界

[legacy_model_provenance.json](legacy_model_provenance.json) 单独登记旧 `SkillOpt-adapted-gpt52-n3L4R2-v25`：元数据实际为 GPT‑5.5 修复和执行，run ID 为 `skillsbench87-gpt52-skillopt-n3L4R2-20260920T130308Z`。它不加入当前31题，也不因题名相同就套用20261017批次的运行、交付或用包证据。
""")
    print(json.dumps(validation, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
