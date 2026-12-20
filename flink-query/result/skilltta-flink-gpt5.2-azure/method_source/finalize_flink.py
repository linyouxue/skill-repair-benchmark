"""Re-audit closed Flink runs and write a reproducible measurement index."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from audit_rollout import ROOT, audit
from run_flink_matrix import SPLITS, atomic_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", action="store_true")
    options = parser.parse_args()
    evidence = ROOT / "audit"
    matrix_path = evidence / "matrix.json"
    matrix = json.loads(matrix_path.read_text()) if matrix_path.is_file() else {}
    checked_at = datetime.now(timezone.utc).isoformat()
    slots = {}
    markdown = [
        "# SkillTTA Flink · GPT-5.2 AzureOpenAI",
        "",
        "Tatu `gpt-5.2@AZUREOPENAI-default`，`xhigh`，OpenHands 每步最多 60 次父迭代和 3 次纯文本续行。每条运行使用 2 vCPU 和 4 GiB 内存。",
        "",
        "27 个冻结 Skill 文件来自同一路由完成的诊断和两轮迭代修复。四组官方参考解法均获得 100% 准确率。",
        "",
        "| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 有效结果均值 |",
        "|---|---:|---:|---:|---:|",
    ]
    for split in SPLITS:
        scores = []
        cells = []
        for repetition in range(1, 4):
            slot = f"{split}-{repetition:02d}"
            entry = matrix.get(slot)
            selected = None
            reviews = []
            if entry:
                for attempt in [*entry.get("prior_attempts", []), entry["attempt"]]:
                    row = audit(split, attempt)
                    reviews.append(row)
                    if selected is None and row["status"] == "artifact_checks_passed":
                        selected = row
            slots[slot] = {"selected_attempt": selected, "attempts": reviews}
            if selected:
                scores.append(selected["reward"])
                cells.append(f'{selected["reward"]:.2%}')
            else:
                cells.append("待补测" if entry else "待运行")
        mean = f"{sum(scores)/len(scores):.2%}（{len(scores)} 次）" if scores else "—"
        markdown.append(f"| `{split}` | {' | '.join(cells)} | {mean} |")
    completed = [s["selected_attempt"] for s in slots.values() if s["selected_attempt"]]
    atomic_json(evidence / "measurement-index.json", {
        "model": "gpt-5.2@AZUREOPENAI-default",
        "checked_at": checked_at,
        "planned_slots": len(slots),
        "attempted_slots": sum(bool(slot["attempts"]) for slot in slots.values()),
        "invalid_attempts": sum(
            row["status"] != "artifact_checks_passed"
            for slot in slots.values() for row in slot["attempts"]
        ),
        "valid_failures": sum(not row["strict_pass"] for row in completed),
        "valid_slots": len(completed),
        "strict_passes": sum(row["strict_pass"] for row in completed),
        "slots": slots,
    })
    markdown.extend([
        "",
        f"共 {len(slots)} 个测量槽位，当前采纳 {len(completed)} 条。记录时间为 {checked_at}（UTC）。",
        "逐次记录含 verifier 复算、ACP 停止原因、工具事件尾部及网关故障的同请求重试记录。",
        "",
        "- [逐次测量索引](audit/measurement-index.json)",
        "- [冻结 Skill](frozen_skill/flink-query/)",
        "- [诊断与迭代修复](training/)",
        "- [原始评测与轨迹](rollouts/)",
        "- [环境、配置和请求证据](audit/)",
    ])
    path = ROOT / ("MEASUREMENTS.md" if options.snapshot else "README.md")
    path.write_text("\n".join(markdown) + "\n")
    print(f"{len(completed)}/{len(slots)} adopted measurement slots")


if __name__ == "__main__":
    main()
