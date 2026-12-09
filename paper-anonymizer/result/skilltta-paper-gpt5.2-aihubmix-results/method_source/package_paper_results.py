"""Verify and index the synced paper-anonymizer experiment."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPLITS = {"train": 67, "group_01": 134, "group_02": 72, "group_03": 144, "group_04": 67}

def load(path):
    return json.loads(path.read_text())

def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            value.update(block)
    return value.hexdigest()

def main():
    audit = ROOT / "audit"
    summary = load(audit / "campaign-summary.json")
    if summary["planned"] != 15 or summary["valid"] != 15 or summary["missing"]:
        raise RuntimeError("Campaign is missing accepted measurements")
    progress = load(audit / "progress.json")
    expected_slots = {f"{split}-r{number:02d}" for split in SPLITS for number in (1, 2, 3)}
    assert {name for name in progress if not name.startswith("select-")} == expected_slots
    reference = load(audit / "environment/oracle.json")
    selection = load(audit / "selection.json")
    acceptance = load(audit / "environment/oracle-command.json")
    assert acceptance["exit_code"] == 0
    assert digest(audit / "environment/oracle.log") == acceptance["log_sha256"]
    assert digest(audit / "environment/oracle.json") == acceptance["result_sha256"]
    subprocess.run([sys.executable, str(ROOT / "method_source/index_adapter_attempts.py")], check=True)
    receipts = load(audit / "adapter-attempt-index.json")["records"]
    adapter_artifacts = [
        path for path in (ROOT / "training").glob("skilltta-adapter-*/adapter_audit.json")
        if (audit / (path.parent.name.removeprefix("skilltta-") + ".exit")).read_text().strip() == "0"
    ]
    assert len(adapter_artifacts) == 1, adapter_artifacts
    adapter = adapter_artifacts[0].parent
    route = "gpt-5.2@AIHUBMIX-default"
    method = load(adapter / "adapter_audit.json")
    assert method["model"] == route and method["reasoning_effort"] == "xhigh"
    assert method["base_url"] == "https://maas.tatucloud.com/deployer/coding_tatu/v1"
    assert method["holdout_splits_read"] == [] and not method["gold_read"] and not method["verifier_read"]
    evidence = adapter / "method_evidence"
    calls = ["synthesis-r0", "diagnosis-r0"]
    assert load(evidence / "synthesis.json") and load(evidence / "diagnosis.json")
    for number in (1, 2):
        repair = load(evidence / f"repair_round_{number}.json")
        file_responses = repair.get("file_responses")
        if file_responses is None:
            calls.append(f"repair-r{number}")
        else:
            assert sorted(file_responses) == load(evidence / "repair_input_paths.json")
            calls.extend(f"repair-r{number}-file{index}" for index in range(1, len(file_responses) + 1))
    assert len(calls) == method["model_calls"]
    for call in calls:
        successful = [
            row for row in receipts if row["adapter_attempt"] == adapter.name and row["call_id"] == call
            and row["http_status"] == "200" and row["finish_reason"] == "stop" and row["response_sha256"]
        ]
        assert len(successful) == 1, (adapter.name, call)
        receipt = ROOT / successful[0]["receipt"]
        assert load(receipt)["response_model"] == method["delivered_model"]
        raw = receipt.with_name("response.raw.json")
        if raw.is_file():
            assert load(raw) == load(receipt.with_name("response.json"))
    expected_exports = load(audit / "environment/expected-export-hashes.json")["splits"]
    frozen = ROOT / "frozen-skills"
    hashes = {str(path.relative_to(frozen)): digest(path) for path in frozen.rglob("*") if path.is_file()}
    assert hashes == load(audit / "frozen-skills.sha256.json") and hashes
    assert selection["selected_candidate"] in {"round-1", "round-2"}
    candidate = ROOT / "training/round-1-skill" if selection["selected_candidate"] == "round-1" else adapter / "repaired_skill"
    assert {str(path.relative_to(candidate)): digest(path) for path in candidate.rglob("*") if path.is_file()} == hashes
    assert selection["selected_train_run"] == progress["train-r01"]["selected"]["attempt"]
    lines = [
        "# SkillTTA 论文匿名化 · GPT-5.2 AIHUBMIX",
        "",
        "在训练组的两轮 SkillTTA 候选中按训练正确率选版。四个泛化组使用同一份冻结 Skill。",
        "",
        "合成、诊断、两轮修复及采用的下游评测均使用 Tatu `gpt-5.2@AIHUBMIX-default` 和 `xhigh`。",
        "修复请求因网关超时或模型生成截断多次重试。后续按文件提交模型生成的行号编辑，保留原始请求、响应及回执。",
        "训练组选版首跑缺少网关配置证据并已归档。修正执行器路由后使用新 attempt，逐次核对网关记录。",
        "",
        f"选版结果为 `{selection['selected_candidate']}`。",
        "",
        "| 数据组 | 参考验收 | 第一次 | 第二次 | 第三次 | 平均 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    means = {}
    measurements = {}
    all_attempts = set()
    for slot in progress.values():
        for attempt in slot["attempts"]:
            name = attempt["attempt"]
            all_attempts.add(name)
            attempt_dir = audit / "attempts" / name
            assert attempt == load(attempt_dir / "review.json")
            assert digest(attempt_dir / "run.log") == attempt["log_sha256"]
    actual_attempts = {
        path.parent.name for path in (ROOT / "rollouts").glob("*/jobs/skilltta/*/executor_request.json")
    }
    assert actual_attempts == all_attempts, actual_attempts ^ all_attempts
    for split, total in SPLITS.items():
        assert reference[split]["oracle"]["correct"] == reference[split]["oracle"]["total"] == total
        exported_task = ROOT / "exports" / split / "tasks/paper-anonymizer"
        for name, expected in expected_exports[split]["byte_identical_exports"].items():
            assert digest(exported_task / name) == expected, (split, name)
        images = load(audit / "environment" / split / "images.json")["images"]
        accepted = [progress[f"{split}-r{i:02d}"]["selected"] for i in range(1, 4)]
        measurements[split] = []
        for run in accepted:
            assert not run["issues"] and run["total"] == total
            directory = ROOT / run["run"]
            result = load(directory / "benchmark_result.json")
            assert result["reward"] == run["reward"]
            assert result["model"] == "vllm/gpt-5.2@AIHUBMIX-default"
            assert result["reasoning_effort"] == "xhigh" and result["provider_base_url"] == method["base_url"]
            assert {role: image["id"] for role, image in run["attempt_images"].items()} == {
                role: image["id"] for role, image in images.items()
            }
            staged_skills = directory / "inputs/skills"
            assert {str(path.relative_to(staged_skills)): digest(path)
                    for path in staged_skills.rglob("*") if path.is_file()} == hashes
            attempt_evidence = audit / "attempts" / run["attempt"]
            replay = load(attempt_evidence / "replay/accuracy.json")
            assert replay == load(directory / "verifier/accuracy.json")
            assert replay["correct"] == run["correct"] and replay["total"] == total
            assert load(attempt_evidence / "verifier-replay-command.json")["exit_code"] == 0
            required = {path.name for path in (exported_task / "environment").glob("paper*.pdf")}
            assert set(run["pdfs"]) == required
            for name, details in (run["pdfs"] | run.get("additional_pdfs", {})).items():
                assert digest(directory / "artifacts/redacted" / name) == details["sha256"]
            for name in ("acp_trajectory.jsonl", "llm_trajectory.jsonl"):
                assert (directory / "trajectory" / name).stat().st_size > 0
            measurements[split].append({
                "attempt": run["attempt"],
                "correct": run["correct"],
                "total": total,
                "accuracy": run["reward"],
                "task_passed": result["task_passed"],
                "termination_reason": result["termination_reason"],
                "run": run["run"],
                "review": str((attempt_evidence / "review.json").relative_to(ROOT)),
            })
        means[split] = sum(run["reward"] for run in accepted) / 3
        cells = " | ".join(f"{run['correct']}/{run['total']}" for run in accepted)
        lines.append(f"| {split} | {total}/{total} | {cells} | {means[split]:.2%} |")
    holdout = [mean for split, mean in means.items() if split != "train"]
    lines.extend([
        "", f"四组泛化等权平均正确率为 **{sum(holdout)/len(holdout):.2%}**。"
        f"采纳 15 次评测，保留 {len(all_attempts)} 次独立尝试。",
        "",
        "- [冻结 Skill](frozen-skills/) · [训练与修复记录](training/)",
        "- [成绩汇总](summary.json) · [逐次结果](audit/progress.json) · [选版依据](audit/selection.json) · [参考验收](audit/environment/)",
        "- [原始运行与匿名化 PDF](rollouts/) · [Markdown 轨迹索引](trajectory_timelines/trajectory_timeline_index.json)",
        "- [校验清单](SHA256SUMS)",
    ])
    subprocess.run([sys.executable, str(ROOT / "method_source/export_trajectory.py"), "--root", str(ROOT)], check=True)
    (ROOT / "summary.json").write_text(json.dumps({
        "model": route,
        "reasoning_effort": method["reasoning_effort"],
        "accepted_measurements": summary["valid"],
        "recorded_attempts": len(all_attempts),
        "selected_candidate": selection["selected_candidate"],
        "split_mean_accuracy": means,
        "holdout_macro_accuracy": sum(holdout) / len(holdout),
        "measurements": measurements,
    }, ensure_ascii=False, indent=2) + "\n")
    (ROOT / "README.md").write_text("\n".join(lines) + "\n")
    files = sorted(path for path in ROOT.rglob("*") if path.is_file() and path.name != "SHA256SUMS"
                   and "__pycache__" not in path.parts)
    (ROOT / "SHA256SUMS").write_text("".join(f"{digest(path)}  {path.relative_to(ROOT)}\n" for path in files))

if __name__ == "__main__":
    main()
