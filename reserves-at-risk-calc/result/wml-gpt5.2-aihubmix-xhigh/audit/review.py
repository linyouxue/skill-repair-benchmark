import collections
import hashlib
import json
import subprocess
from pathlib import Path

root = Path.cwd()
model = "gpt-5.2@AIHUBMIX-default"
endpoint = "https://maas.tatucloud.com/deployer/coding_tatu/v1"
skill_hash = "sha256:0c121dd51be6d62c435bd1334eec3aab4bebb4176ef95a062aa7830fb325fa2b"
reasoning_effort = "xhigh"
image = (root / "audit/verifier-image.txt").read_text().split()[0]
splits = ("train", "group_01", "group_02", "group_03")


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def skill_files(directory):
    return {str(p.relative_to(directory)): digest(p) for p in directory.rglob("*") if p.is_file()}


def audit_tool_results(acp, llm):
    acp_calls = {
        item["tool_call_id"]: item for item in acp
        if item.get("type") == "tool_call" and item.get("tool_call_id")
    }
    messages = [item.get("text", "") for item in acp if item.get("type") == "agent_message"]
    issues = []
    finish = None
    for index, entry in enumerate(llm):
        response = entry.get("response") or {}
        body = response.get("body") or {}
        for item in body.get("output") or []:
            if item.get("type") != "function_call":
                continue
            call_id = item.get("call_id")
            event = dict(call_id=call_id, name=item.get("name"), timestamp=response.get("timestamp"))
            result = acp_calls.get(call_id)
            if result and result.get("status") in ("completed", "failed") and result.get("content"):
                continue
            if (
                item.get("name") == "finish" and index == len(llm) - 1
                and acp and acp[-1].get("stop_reason") == "end_turn"
                and messages and messages[-1].startswith("Summary:")
            ):
                finish = event
                continue
            issues.append(dict(event, acp_status=result.get("status") if result else None))
    return dict(unresolved_calls=issues, finish_call=finish, acp_tool_calls=len(acp_calls))


skills = skill_files(root / "frozen-skills")
assert skills and skills == skill_files(root / "candidate/skills")
rows = []
for split in splits:
    reference = root / "reference" / split
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=reference, check=True)
    assert read(reference / "accuracy.json")["correct_items"] == 43
    for job in sorted((root / "jobs" / split / "wml").glob("*")):
        exit_file = root / "audit" / f"{job.name}.exit"
        if not exit_file.is_file():
            continue
        out = root / "audit" / "review" / job.name
        out.mkdir(parents=True, exist_ok=True)
        exit_code = int(exit_file.read_text())
        (out / "execution-exit.txt").write_text(f"{exit_code}\n")
        if not (job / "benchmark_result.json").is_file():
            log = root / "audit" / f"{job.name}.log"
            if log.is_file():
                (out / "execution.log").write_bytes(log.read_bytes())
            row = dict(
                split=split, rollout_id=job.name, path=str(job.relative_to(root)),
                reward=None, status="infrastructure_invalid",
                reason="Executor exited without producing benchmark_result.json",
                exit_code=exit_code, settings_verified=False,
            )
            rows.append(row)
            (out / "review.json").write_text(json.dumps(row, indent=2) + "\n")
            continue
        b = read(job / "benchmark_result.json")
        raw = read(job / "result.json")
        assert b["method_id"] == "wml" and b["stage"] == split
        executor = raw.get("executor") or {}
        settings = dict(
            endpoint=b.get("provider_base_url"), protocol=b.get("provider_protocol"),
            agent=executor.get("agent"), agent_commit=executor.get("openhands_cli_commit"),
            agent_sdk=executor.get("openhands_sdk_version"),
            iteration_limit=executor.get("max_parent_iterations_per_step"),
            task_digest=raw.get("task_digest"),
        )
        gate = subprocess.run(["python3", "audit/validate_run_artifacts.py", str(job), "--json"], capture_output=True)
        (out / "trajectory-gate.json").write_bytes(gate.stdout)
        acp, llm = [
            [json.loads(line) for line in p.read_text().splitlines() if line.strip()] if p.is_file() else []
            for p in (job / "trajectory/acp_trajectory.jsonl", job / "trajectory/llm_trajectory.jsonl")
        ]
        codes = collections.Counter(str((r.get("response") or {}).get("status_code")) for r in llm)
        configured = [r["request"]["body"].get("model") for r in llm]
        efforts = [r["request"]["body"].get("reasoning_effort") for r in llm]
        reported_efforts = [
            ((r.get("response") or {}).get("body") or {}).get("reasoning") or {}
            for r in llm
        ]
        reported_efforts = sorted({entry.get("effort") for entry in reported_efforts}, key=str)
        messages = [x.get("text", "") for x in acp if x.get("type") == "agent_message"]
        last_message = messages[-1] if messages else ""
        actual = job / "artifacts/task-output/rar_result.xlsx"
        trace_audit = audit_tool_results(acp, llm)
        (out / "tool-results.json").write_text(json.dumps(trace_audit, indent=2) + "\n")
        row = dict(split=split, rollout_id=job.name, path=str(job.relative_to(root)), reward=b["reward"],
                   exit_code=exit_code,
                   model=b["model"], reasoning_effort=b["reasoning_effort"], requests=b["provider_requests"],
                   termination=b["termination_reason"], http=dict(codes), input_image_reference=image,
                   skill_sha256=executor.get("skill_bundle_sha256"), settings=settings,
                   workbook_sha256=digest(actual) if actual.is_file() else None,
                   requested_models=sorted(set(configured)), requested_efforts=sorted(set(efforts), key=str),
                   provider_reported_efforts=reported_efforts)
        if exit_code or b.get("error_category") or b.get("verifier_error") or b.get("export_error") or set(codes) - {"200"}:
            row.update(status="infrastructure_invalid", reason=b.get("error_category") or b.get("verifier_error_category") or "API, verifier or export error")
        elif b.get("model") != "vllm/" + model or set(configured) != {model} or reported_efforts != [reasoning_effort]:
            row.update(status="configuration_mismatch", reason="Run did not use AIHUBMIX with xhigh")
        elif (
            settings["endpoint"] != endpoint or settings["protocol"] != "openai-completions"
            or settings["agent"] != "openhands" or settings["iteration_limit"] != 60
            or not settings["agent_commit"] or not settings["agent_sdk"] or not settings["task_digest"]
            or row["skill_sha256"] != skill_hash or b.get("reasoning_effort") != reasoning_effort
        ):
            row.update(status="requires_review", reason="Experiment configuration could not be verified")
        elif not actual.is_file() or "recipient" in last_message and "functions." in last_message:
            row.update(status="requires_review", reason="Missing workbook or textual tool call at end")
        elif trace_audit["unresolved_calls"]:
            row.update(status="requires_review", reason="Model tool calls without terminal ACP evidence")
        elif gate.returncode or not all(b[k] for k in ("execution_ok", "trajectory_complete", "iteration_accounting_complete", "skill_exposure_verified", "protocol_evidence_valid")):
            row.update(status="requires_review", reason="Trace or execution gate failed")
        else:
            assert skill_files(job / "inputs/skills") == skills
            assert acp[-1].get("stop_reason") == b["termination_reason"]
            task = root / "exports" / split / "tasks/reserves-at-risk-calc"
            logs = out / "rescore"
            logs.mkdir(exist_ok=True)
            cmd = ["sudo", "-n", "docker", "run", "--rm", "--network", "none",
                   "-v", f"{actual}:/root/output/rar_result.xlsx:ro",
                   "-v", f"{task / 'verifier'}:/verifier:ro", "-v", f"{logs}:/logs/verifier",
                   image, "bash", "/verifier/test.sh"]
            (out / "command.json").write_text(json.dumps(cmd) + "\n")
            with (out / "rescore.log").open("wb") as log:
                subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
            grade = read(job / "verifier/accuracy.json")
            assert grade == read(logs / "accuracy.json") and grade["input_status"] == "ok"
            assert grade["total_items"] == 43 and grade["correct_items"] / 43 == b["reward"]
            row.update(status="scored", correct=grade["correct_items"], total=43,
                       failed_by_step=dict(collections.Counter(x["section"] for x in grade["item_feedback"] if not x["correct"])),
                       last_agent_message=last_message[:1500])
        rows.append(row)
        (out / "review.json").write_text(json.dumps(row, indent=2) + "\n")
print([(row["rollout_id"], row["status"], row["reward"]) for row in rows])
