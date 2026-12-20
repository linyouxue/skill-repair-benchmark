import hashlib
import json
import lzma
import re
from collections import Counter
from pathlib import Path
from statistics import mean, stdev
from zipfile import ZipFile
import xml.etree.ElementTree as ET

source = Path(__file__).resolve().parent
workspace = source.parents[1]
delivery = workspace / "outputs/wml-rar-aihubmix-xhigh-github"
task_name = "reserves-at-risk-calc"
method = "wml-gpt5.2-aihubmix-xhigh"
model = "gpt-5.2@AIHUBMIX-default"
splits = ("train", "group_01", "group_02", "group_03")
audit = source / "audit"
skill_hash = "sha256:0c121dd51be6d62c435bd1334eec3aab4bebb4176ef95a062aa7830fb325fa2b"
secret = re.compile(rb"(?i)(?<![\w-])(?:sk-(?:proj-)?[\w-]{20,}|gh[pousr]_[a-z0-9]{20,})(?![\w-])|Bearer\s+[\w.-]{20,}|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def copy(path, target, compress=False):
    data = path.read_bytes()
    assert not secret.search(data), f"Credential-like data in {path}"
    payload = lzma.compress(data, preset=4) if compress else data
    assert len(payload) < 100_000_000, path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    if compress:
        assert lzma.decompress(target.read_bytes()) == data
    return sha(target.read_bytes())


def copy_tree(folder, target):
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            copy(path, target / path.relative_to(folder))


def load_records():
    rows = []
    for review in sorted(audit.glob("review/*-xhigh-*/review.json")):
        row = read(review)
        attempt = row["rollout_id"]
        job = source / row["path"]
        assert job.is_dir() and job.name == attempt
        assert (audit / (attempt + ".exit")).is_file()
        raw = job / "result.json"
        row["accepted"] = False
        row["started_at"] = read(raw).get("started_at") if raw.is_file() else None
        if row["status"] == "infrastructure_invalid" and raw.is_file():
            row["execution_error"] = read(raw).get("error")
        if row["status"] == "requires_review":
            diagnose(row, job)
        rows.append(row)
    return rows


def diagnose(row, job):
    trajectory = job / "trajectory/acp_trajectory.jsonl"
    if not trajectory.is_file():
        return
    events = [json.loads(line) for line in trajectory.read_text().splitlines()]
    tail = next((e for e in reversed(events) if e.get("type") == "agent_message"), {})
    text = tail.get("text", "")
    has_workbook = bool(row.get("workbook_sha256"))
    if row["reason"] == "Missing workbook or textual tool call at end":
        row["status"] = "abnormal_trajectory"
        row["reason"] = ("The workbook exists, but the final message contains an unexecuted textual tool call."
                         if has_workbook else
                         "The final message promises a workbook inspection and prints a command without executing it. The required workbook is absent.")
        row["trajectory_evidence"] = {
            "path": "trajectory/acp_trajectory.jsonl.xz",
            "message_line": next((i for i, event in enumerate(events, 1) if event is tail), None),
            "message": text[:1800],
            "stop_reason": events[-1].get("stop_reason"),
            "workbook_present": has_workbook,
        }


def verify_score(row):
    job = source / row["path"]
    work = job / "artifacts/task-output/rar_result.xlsx"
    assert sha(work.read_bytes()) == row["workbook_sha256"]
    with ZipFile(work) as group:
        assert group.testzip() is None
        book = ET.fromstring(group.read("xl/workbook.xml"))
        tabs = book.findall(".//{*}sheet")
        assert tabs
        sheets = [name for name in group.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)]
        assert len(sheets) == len(tabs)
        for name in sheets:
            assert ET.fromstring(group.read(name)).find(".//{*}c") is not None
        row["workbook_sheets"] = [tab.attrib["name"] for tab in tabs]
    assert row["model"] == "vllm/" + model
    assert row["reasoning_effort"] == "xhigh" and row["provider_reported_efforts"] == ["xhigh"]
    assert row["skill_sha256"] == skill_hash and row["requested_models"] == [model]
    assert row["http"] == {"200": row["requests"]} and row["requests"] > 0
    assert row["exit_code"] == 0 and row["total"] == 43
    raw = read(job / "result.json")
    assert raw["rollout_name"] == row["rollout_id"]
    review = audit / "review" / row["rollout_id"]
    assert read(job / "verifier/accuracy.json") == read(review / "rescore/accuracy.json")
    assert not read(review / "tool-results.json")["unresolved_calls"]
    assert row["termination"] in {"end_turn", "max_iterations"}
    events = [json.loads(line) for line in (job / "trajectory/acp_trajectory.jsonl").read_text().splitlines()]
    message_index = max(index for index, event in enumerate(events) if event.get("type") == "agent_message")
    message = events[message_index].get("text", "")
    after = events[message_index + 1:]
    pending_followup = bool(re.match(r"(?:Next )?I[’']ll ", message) and not any(
        item.get("type") == "tool_call" for item in after
    ))
    row["tail_review"] = {
        "message_line": message_index + 1,
        "stop_reason": events[-1].get("stop_reason"),
        "promised_agent_followup_without_tool_result": pending_followup,
        "rationale": ("The workbook was already written. The official verifier independently recalculates it "
                      "and returns item-level scores. The promised additional agent verification did not run.")
                     if pending_followup else
                     "The final tool calls have terminal results or the ACP finish summary acknowledges completion.",
    }
    attempt = row["rollout_id"]
    snapshots = [audit / f"{attempt}-{role}-1-image-details.json" for role in ("main", "verifier")]
    row["runtime_images_captured"] = (audit / (attempt + "-images.txt")).is_file()
    row["runtime_image_details"] = [path.name for path in snapshots if path.is_file()]
    for snapshot in snapshots:
        if snapshot.is_file():
            image = read(snapshot)
            assert (image["Os"], image["Architecture"]) == ("linux", "amd64")
    reference = audit / "xhigh-runtime-reference" / attempt
    row["runtime_verifier_reference"] = "unavailable"
    if (reference / "SHA256SUMS").is_file():
        for line in (reference / "SHA256SUMS").read_text().splitlines():
            expected, name = line.split(maxsplit=1)
            assert sha((reference / name).read_bytes()) == expected
        assert int((reference / "exit-code.txt").read_text()) == 0
        assert read(reference / "accuracy.json") == read(source / "reference" / row["split"] / "accuracy.json")
        row["runtime_verifier_reference"] = "43/43"


def archive_run(row, task, training, evaluation):
    attempt = row["rollout_id"]
    split = row["split"]
    record = training / "evidence/train" / attempt if split == "train" else evaluation / split / attempt
    job = source / row["path"]
    files = {}
    for path in sorted(job.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(job)
        if path.name in {"config.json", "executor_request.json"}:
            continue
        if relative.parts[0] == "inputs" and relative.parts[1] != "skills":
            continue
        compressed = path.suffix == ".jsonl" or path.name == "atif.json"
        name = relative.as_posix() + (".xz" if compressed else "")
        files[name] = copy(path, record / name, compressed)
    review = audit / "review" / attempt
    for item in sorted(review.rglob("*")):
        if item.is_file():
            name = "audit/" + item.relative_to(review).as_posix()
            files[name] = copy(item, record / name)
    for suffix in (".exit", ".log", "-link.txt", "-images.txt", "-main-1-image-details.json", "-verifier-1-image-details.json"):
        path = audit / (attempt + suffix)
        if path.is_file():
            name = "audit/" + path.name
            files[name] = copy(path, record / name)
            if suffix == "-link.txt":
                row["retry"] = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
    reference = audit / "xhigh-runtime-reference" / attempt
    if reference.is_dir():
        for item in sorted(reference.iterdir()):
            if item.is_file():
                name = "audit/runtime-reference/" + item.name
                files[name] = copy(item, record / name)
    row["files"] = files
    row["index_path"] = (record.relative_to(task) / "run.json").as_posix()
    write(record / "run.json", row)
    for name, expected in files.items():
        assert sha((record / name).read_bytes()) == expected


def main():
    rows = load_records()
    adopted = {}
    for split in splits:
        scored = [row for row in rows if row["split"] == split and row["status"] == "scored"]
        for row in scored:
            verify_score(row)
        assert len(scored) >= 3 and all(row["started_at"] for row in scored), (split, len(scored))
        adopted[split] = sorted(scored, key=lambda row: row["started_at"])[:3]
        for row in adopted[split]:
            row["accepted"] = True
        assert len({row["settings"]["task_digest"] for row in adopted[split]}) == 1
    assert len({row["rollout_id"] for row in rows}) == len(rows)
    assert len({row["started_at"] for group in adopted.values() for row in group}) == 12
    for key in ("endpoint", "protocol", "agent", "agent_commit", "agent_sdk", "iteration_limit"):
        assert len({row["settings"][key] for group in adopted.values() for row in group}) == 1, key
    staging = delivery.with_name(delivery.name + ".staging")
    assert not staging.exists() and not delivery.exists()
    task = staging / task_name
    training = task / "result" / method
    evaluation = task / "evaluation/results/methods" / method

    for folder, target in (("frozen-skills", "skills"), ("candidate", "repair"), ("reference", "audit/reference")):
        copy_tree(source / folder, training / target)
    for name in ("benchmark-commit", "executor-commit", "frozen-skills.sha256"):
        copy(source / name, training / name)
    for line in (training / "frozen-skills.sha256").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        assert sha((training / "skills" / name).read_bytes()) == expected
    for name in ("review.py", "validate_run_artifacts.py", "verifier-image.txt", "verifier-build.log",
                 "source-tree.tsv", "xhigh-runtime.diff", "xhigh-repeat.log", "xhigh-repeat.exit",
                 "xhigh-group03-ahead.log", "xhigh-group03-ahead.exit"):
        path = audit / name
        if path.is_file():
            copy(path, training / "audit" / name)
    copy(Path(__file__), training / "audit/package-xhigh.py")
    for row in rows:
        archive_run(row, task, training, evaluation)
    write(evaluation / "runs.json", rows)

    group_summary = {}
    for split, runs in adopted.items():
        scores = [row["correct"] / 43 for row in runs]
        group_summary[split] = {
            "runs": [{key: row[key] for key in ("rollout_id", "correct", "total", "index_path")} for row in runs],
            "correct": sum(row["correct"] for row in runs), "total": 129,
            "accuracy": mean(scores), "sample_sd": stdev(scores),
        }
    total_correct = sum(group_summary[split]["correct"] for split in splits[1:])
    counts = Counter(row["status"] for row in rows)
    summary = {
        "model": model, "reasoning_effort": "xhigh", "skill_bundle_sha256": skill_hash,
        "groups": group_summary, "held_out": {"correct": total_correct, "total": 387, "accuracy": total_correct / 387},
        "attempts": len(rows), "adopted": 12, "statuses": counts,
    }
    write(evaluation / "summary.json", summary)
    write_reports(training, evaluation, rows, summary)
    for base in (training, evaluation):
        for path in base.glob("*.md"):
            for link in re.findall(r"\]\(([^ )]+)\)", path.read_text()):
                if not link.startswith("https://"):
                    assert (path.parent / link).exists(), (path, link)
    for row in rows:
        assert read(task / row["index_path"]) == row
    staging.rename(delivery)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


def write_reports(training, evaluation, rows, summary):
    import os
    results_link = os.path.relpath(evaluation, training)
    training_link = os.path.relpath(training, evaluation)
    historical = "https://github.com/linyouxue/skill-repair-benchmark/tree/main/reserves-at-risk-calc/result/wml-gpt5.2-azure"
    (training / "README.md").write_text(
        "# WML 黄金储备风险计算\n\n"
        "用 WML 已冻结的 Skill 评估 GPT‑5.2，推理强度设为 `xhigh`。"
        "四个数据组各采用三次独立运行。这里保存冻结 Skill、修复记录、训练组尝试和环境参考验收。\n\n"
        f"[成绩与运行记录]({results_link}/README.md) · [历史 Azure 记录]({historical})\n"
    )
    table = ["| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 均值 |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for split, group in summary["groups"].items():
        cells = [f'{r["correct"]}/43' for r in group["runs"]]
        table.append("| " + " | ".join([split, *cells, f'{group["accuracy"]:.2%}']) + " |")
    held_out = summary["held_out"]
    (evaluation / "README.md").write_text(
        "# WML 黄金储备风险计算结果\n\n"
        "`gpt-5.2@AIHUBMIX-default`，推理强度 `xhigh`。\n\n"
        + "\n".join(table) + "\n\n"
        + f'三个留出组共 {held_out["correct"]}/387，正确率 **{held_out["accuracy"]:.2%}**。\n\n'
        + f"[逐次索引](runs.json) · [汇总 JSON](summary.json) · [审计](AUDIT.md) · [冻结 Skill 和训练证据]({training_link}/README.md)\n"
    )
    lines = [
        "# 黄金储备风险计算审计",
        "",
        "四组官方参考工作簿各通过 43/43。复评在断网 Docker 容器中执行，挂载原工作簿为只读。"
        "采用记录的官方逐项评分与离线复评分一致。工作簿 ZIP 校验和内部 XML 解析均通过。",
        "",
        f"[参考验收日志与哈希]({training_link}/audit/reference/) · [审计脚本]({training_link}/audit/review.py)",
        "",
        "各组按启动顺序采用前三条有效记录。每条记录有独立 rollout ID。"
        "历史 Azure 路由的运行使用另一套模型配置，保存在历史交付中。",
        "",
        "执行器配置记录 `xhigh`，Responses 响应中的 `reasoning.effort` 也报告 `xhigh`。"
        "LiteLLM 的标准化请求记录缺少强度字段，服务端返回值是实际强度的核验依据。",
        "",
        "参考验收镜像和运行镜像有各自的 ID。部分初期尝试缺少容器镜像快照。"
        "逐次索引记录可核验的快照和任务摘要。"
        f'采用记录中有 {sum(row.get("runtime_verifier_reference") == "43/43" and row["accepted"] for row in rows)} 条保存了对应 verifier 镜像的参考验收。审计由 Codex 辅助执行。',
        "",
        f'本批次共 {len(rows)} 次尝试，采用 12 条评分。通过以满分为准。'
        f'采用结果中满分 {sum(row["accepted"] and row.get("correct") == 43 for row in rows)} 条。'
        '逐项评分文件记录工作簿内容的扣分位置。四组都已达到三次有效运行。',
        "",
        f'采用记录中有 {sum(row["accepted"] and row.get("tail_review", {}).get("promised_agent_followup_without_tool_result", False) for row in rows)} 条在写入工作簿后承诺额外重算或检查，随后直接结束。'
        "这些工作簿已经保存并可打开，官方 verifier 会自行重算，生成可复核的逐项评分。逐次索引保留了模型承诺与终止所在的轨迹行。",
        "",
        "| 尝试 | 状态 | 分数 | 终止状态 | 采用情况与依据 |",
        "| --- | --- | ---: | --- | --- |",
    ]
    task = training.parents[1]
    for row in rows:
        link = os.path.relpath(task / row["index_path"], evaluation)
        score = f'{row["correct"]}/{row["total"]}' if "correct" in row else str(row.get("reward"))
        reason = row.get("reason", "")
        if row["accepted"]:
            failures = ", ".join(f"{key} 错 {value} 项" for key, value in sorted(row["failed_by_step"].items()))
            reason = "采用" + ("，工作簿计算结果 " + failures if failures else "")
        elif row["status"] == "scored":
            reason = "额外有效记录，已达到本组所需次数"
        lines.append(f'| [{row["rollout_id"]}]({link}) | {row["status"]} | {score} | '
                     f'{row.get("termination", "—")} | {reason} |')
    (evaluation / "AUDIT.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
