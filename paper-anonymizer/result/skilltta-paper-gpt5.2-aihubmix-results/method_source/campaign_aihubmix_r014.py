import fcntl
import json
import os
import shutil
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

from run_skilltta_paper import BASE_URL, MODEL, file_map, sha256
from run_skilltta_controlled import apply_updates, read_env

ROOT = Path(__file__).resolve().parent.parent
CLOUD = ROOT.parent.parent
AUDIT = ROOT / "audit"
ENVIRONMENT = AUDIT / "environment"
ADAPTER = ROOT / "training/skilltta-adapter-r014"
TOTALS = {"train": 67, "group_01": 134, "group_02": 72, "group_03": 144, "group_04": 67}
DOCKER = ["sudo", "-n", "docker"]
PROGRESS_LOCK = Lock()


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    temp.replace(path)


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def export(split):
    return ROOT / "exports" / split / "tasks/paper-anonymizer"


def verify_environments():
    official = read(ENVIRONMENT / "expected-export-hashes.json")["splits"]
    reference = read(ENVIRONMENT / "oracle.json")
    for split, total in TOTALS.items():
        for name, expected in official[split]["byte_identical_exports"].items():
            assert sha256(export(split) / name) == expected, (split, name)
        assert reference[split]["oracle"]["correct"] == reference[split]["oracle"]["total"] == total
        accepted = read(ENVIRONMENT / split / "images.json")["images"]
        for image in accepted.values():
            actual = subprocess.check_output(
                DOCKER + ["image", "inspect", "--format", "{{.Id}} {{.Os}}/{{.Architecture}}", image["tag"]],
                text=True,
            ).strip()
            assert actual == image["id"] + " " + image["platform"], (split, actual)


def candidates():
    evidence = ADAPTER / "method_evidence"
    round_one = ROOT / "training/round-1-skill"
    frozen_candidate = ADAPTER / "repaired_skill"
    if not round_one.exists():
        shutil.copytree(ROOT / "training/inputs/original_skills", round_one)
        guidance = round_one / "skilltta-task-guidance"
        guidance.mkdir()
        (guidance / "SKILL.md").write_text(read(evidence / "synthesis.json")["skill_markdown"].rstrip() + "\n")
        applied = apply_updates(round_one, read(evidence / "repair_round_1.json")["updates"])
        assert applied == read(evidence / "repair_round_1.json")["applied_updates"]
    with __import__("tempfile").TemporaryDirectory(dir=ROOT / "training") as folder:
        check = Path(folder) / "skills"
        shutil.copytree(round_one, check)
        apply_updates(check, read(evidence / "repair_round_2.json")["updates"])
        assert file_map(check) == read(ADAPTER / "candidate_sha256.json") == file_map(frozen_candidate)
    return {"round-1": round_one, "round-2": frozen_candidate}


def audit_attempt(split, run, bundle, evidence, images, wire):
    result = read(run / "benchmark_result.json")
    request = read(run / "executor_request.json")
    raw = read(run / "result.json")
    issues = []

    def check(condition, issue):
        if not condition:
            issues.append(issue)

    check(all(result.get(key) is True for key in (
        "execution_ok", "trajectory_complete", "iteration_accounting_complete",
        "skill_exposure_verified", "protocol_evidence_valid")), "Incomplete executor evidence")
    check(not any(result.get(key) for key in ("error", "export_error", "verifier_error")), "Executor error")
    check(result["model"] == "vllm/" + MODEL and result["provider_base_url"] == BASE_URL
          and result["reasoning_effort"] == "xhigh" and read(run / "config.json")["agent"] == "openhands",
          "Model route, reasoning or agent mismatch")
    check(raw["executor"]["max_parent_iterations_per_step"] == 60
          and request["completion_guard"]["text_only_retry_limit_per_step"] == 3
          and request["condition"] == "method-skill", "Budget or condition mismatch")
    check(file_map(run / "inputs/skills") == file_map(bundle), "Staged Skill hash mismatch")
    actual_images = read(evidence / "actual-images.json")
    check({role: img["id"] for role, img in actual_images.items()} ==
          {role: img["id"] for role, img in images.items()}, "Image mismatch")
    acp = rows(run / "trajectory/acp_trajectory.jsonl")
    llm = rows(run / "trajectory/llm_trajectory.jsonl")
    calls = {event["tool_call_id"]: event for event in acp if event.get("tool_call_id")}
    check(bool(acp) and bool(llm), "Missing trajectory")
    check(all(event.get("status") in ("completed", "failed", "cancelled", "canceled")
              for event in calls.values()), "Unclosed ACP tool call")
    sent = rows(wire.with_suffix(".started.jsonl"))
    received = rows(wire)
    key = lambda row: (row["timestamp"], row["body_sha256"])
    check(bool(received) and Counter(map(key, sent)) == Counter(map(key, received)), "Incomplete gateway log")
    recovered = []
    successes = {}
    for number, entry in reversed(list(enumerate(received, 1))):
        check(entry["model"] == MODEL and entry["reasoning_effort"] == "xhigh"
              and entry["endpoint"] == BASE_URL + "/chat/completions", "Unexpected wire route")
        digest = entry["body_sha256"]
        if entry.get("status_code") == 200:
            successes[digest] = number
        elif digest in successes:
            recovered.append({"failure": number, "success": successes[digest], "request_sha256": digest})
        else:
            check(False, "Unrecovered gateway request " + str(number))
    score = read(run / "verifier/accuracy.json")
    tests = read(run / "verifier/ctrf.json")["results"]
    check(score["split"] == split and score["total"] == TOTALS[split]
          and score["accuracy"] == score["correct"] / score["total"]
          and result["reward"] == score["accuracy"]
          and float((run / "verifier/reward.txt").read_text()) == score["accuracy"]
          and len(tests["tests"]) == score["total"] and tests["summary"]["passed"] == score["correct"],
          "Formal scoring evidence disagrees")
    output = run / "artifacts/redacted"
    expected = {p.name for p in (export(split) / "environment").glob("paper*.pdf")}
    pdfs = {p.name: {"bytes": p.stat().st_size, "sha256": sha256(p)}
            for p in output.glob("*.pdf") if p.is_file() and p.stat().st_size}
    check(expected <= pdfs.keys(), "Missing required PDF artifacts")
    check(set(score["papers"]) == expected and all(item["status"] == "graded" for item in score["papers"].values()),
          "Formal verifier identified an unusable PDF")
    command = DOCKER + ["run", "--rm", "--network", "none",
        "--user", f"{os.getuid()}:{os.getgid()}", "-v", f"{export(split)}:/task:ro",
        "-v", f"{output}:/actual:ro", "-v", f"{evidence}:/evidence", images["verifier"]["id"],
        "python", "/task/verifier/score_accuracy.py", "--source-dir", "/task/environment",
        "--actual", "/actual", "--log-dir", "/evidence/replay"]
    with (evidence / "verifier-replay.log").open("x") as stream:
        code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT).returncode
    write(evidence / "verifier-replay-command.json", {"command": command, "exit_code": code})
    check(code == 0 and read(evidence / "replay/accuracy.json") == score, "Independent verifier replay disagrees")
    return {"issues": sorted(set(issues)), "correct": score["correct"], "total": score["total"],
            "reward": score["accuracy"], "by_type": score["by_type"],
            "pdfs": {name: pdfs[name] for name in sorted(expected & pdfs.keys())},
            "additional_pdfs": {name: pdfs[name] for name in sorted(pdfs.keys() - expected)},
            "attempt_images": actual_images, "recovered_gateway_exchanges": recovered,
            "acp_stop_reason": raw.get("agent_result", {}).get("acp_stop_reason"),
            "last_acp_events": [{"index": i, "type": a["type"], "status": a.get("status"),
                                 "text": a.get("text", a.get("title", ""))[-1000:]}
                                for i, a in list(enumerate(acp, 1))[-6:]],
            "llm_requests": len(llm), "wire_requests": len(received)}


def attempt(split, name, bundle, previous):
    evidence = AUDIT / "attempts" / name
    evidence.mkdir(parents=True, exist_ok=True)
    record = evidence / "review.json"
    rechecked = evidence / "review-rechecked.json"
    if rechecked.is_file():
        return read(rechecked)
    if record.exists():
        return read(record)
    images_path = ENVIRONMENT / split / "images.json"
    images = read(images_path)["images"]
    overlay = evidence / "compose.yaml"
    overlay.write_text(f"""services:
  main:
    image: {images['main']['tag']}
    pull_policy: never
    build: !reset null
    volumes:
      - {bundle}:/skills:ro
  verifier:
    image: {images['verifier']['tag']}
    pull_policy: never
    build: !reset null
""")
    token = read_env(Path(os.environ["WML_GPT52_ENV_FILE"]))["WML_API_KEY"]
    env = dict(os.environ, BENCHFLOW_PROVIDER_API_KEY=token, OPENAI_API_KEY=token,
               BENCHFLOW_PROVIDER_BASE_URL=BASE_URL, BENCHMARK_MODEL="vllm/" + MODEL,
               BENCHMARK_REASONING_PROFILE="xhigh", SKILLTTA_REASONING_EFFORT="xhigh",
               PYTHONPATH=str(ROOT / "runtime"), PAPER_IMAGE_MANIFEST=str(images_path),
               PAPER_COMPOSE_OVERRIDE=str(overlay), PAPER_ATTEMPT_IMAGES=str(evidence / "actual-images.json"),
               GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url.git://host.docker.internal:9418/extensions-git.insteadOf",
               GIT_CONFIG_VALUE_0="https://github.com/OpenHands/extensions")
    env["PATH"] = f"{ROOT / 'pinned-bin'}:{CLOUD / 'WML/method/runtime-bin'}:{env['PATH']}"
    wire = evidence / "wire.jsonl"
    env["SKILLTTA_WIRE_AUDIT"] = str(wire)
    jobs = ROOT / "rollouts" / split / "jobs"
    run = jobs / "skilltta" / name
    print(f"Starting {name}", flush=True)
    with (evidence / "run.log").open("x") as log:
        code = subprocess.run([str(CLOUD / "shared/.venv/bin/python"), str(ROOT / "method_source/run_paper_rollout.py"),
                               "--split", split, "--rollout-id", name, "--tasks-root", str(export(split).parent),
                               "--jobs-root", str(jobs), "--skill-bundle", str(bundle)],
                              env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    try:
        result = audit_attempt(split, run, bundle, evidence, images, wire)
    except (OSError, ValueError, TypeError, KeyError) as error:
        result = {"issues": [str(error)]}
    if code:
        result["issues"].append(f"Launcher exit {code}")
    result.update(attempt=name, split=split, previous_attempt=previous, execution_exit=code,
                  run=str(run.relative_to(ROOT)), log_sha256=sha256(evidence / "run.log"))
    result["provider_denied"] = wire.exists() and any(
        row.get("status_code") in (401, 403) for row in rows(wire))
    write(record, result)
    print(name, result.get("reward"), result["issues"], flush=True)
    return result


def measure(slot, split, bundle, progress):
    previous = None
    attempts = []
    for number in (1, 2, 3):
        name = f"skilltta-paper-aihubmix-{slot}-a{number:02d}"
        result = attempt(split, name, bundle, previous)
        attempts.append(result)
        with PROGRESS_LOCK:
            progress[slot] = {"attempts": list(attempts), "selected": result if not result["issues"] else None}
            write(AUDIT / "progress.json", progress)
        if not result["issues"]:
            return result
        if result["provider_denied"]:
            raise RuntimeError("Provider authorization denied")
        previous = name
    return None


def main():
    for receipt in (AUDIT / "adapter-r014.exit", ENVIRONMENT / "oracle.exit"):
        while not receipt.is_file():
            time.sleep(10)
        if receipt.read_text().strip() != "0":
            raise RuntimeError(f"Prerequisite failed: {receipt.relative_to(ROOT)}")
    verify_environments()
    progress = {}
    bundles = candidates()
    selected = []
    for round_name, bundle in bundles.items():
        result = measure(f"select-{round_name}", "train", bundle, progress)
        if result:
            selected.append((result["reward"], round_name, result))
    if not selected:
        raise RuntimeError("No admissible training candidate")
    _, round_name, training = max(selected, key=lambda row: (row[0], row[1]))
    frozen = ROOT / "frozen-skills"
    if not frozen.exists():
        shutil.copytree(bundles[round_name], frozen)
    hashes = file_map(frozen)
    assert hashes == file_map(bundles[round_name])
    write(AUDIT / "frozen-skills.sha256.json", hashes)
    write(AUDIT / "selection.json", {"selected_candidate": round_name,
          "rule": "Best admissible train score, with ties selecting the later repair round",
          "train_scores": {name: score for score, name, _ in selected},
          "selected_train_run": training["attempt"]})
    progress["train-r01"] = {"attempts": [training], "selected": training, "reused_selection": True}
    for number in (2, 3):
        measure(f"train-r{number:02d}", "train", frozen, progress)
    holdout_slots = [(f"{split}-r{number:02d}", split)
                     for split in TOTALS if split != "train" for number in (1, 2, 3)]
    with ThreadPoolExecutor(max_workers=2) as workers:
        for offset in range(0, len(holdout_slots), 2):
            assert file_map(frozen) == hashes
            pending = [workers.submit(measure, slot, split, frozen, progress)
                       for slot, split in holdout_slots[offset:offset + 2]]
            for result in pending:
                result.result()
    missing = [slot for slot, entry in progress.items() if not slot.startswith("select") and not entry["selected"]]
    write(AUDIT / "campaign-summary.json", {"planned": 15, "valid": 15-len(missing), "missing": missing})
    return bool(missing)


if __name__ == "__main__":
    with (AUDIT / "campaign.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raise SystemExit(main())
