# 原题失败诊断

31 题历史归档选中的 `bike-rebalance` 运行使用 OpenHands 和 GPT-5.2，完整预载了四份原 Skill，显式 Skill 工具调用为 0。原题 verifier 通过 **19/20**，唯一失败项是优化目标的质量检查，原题 reward 为 **0**。这条轨迹含正常作答和评分，适合诊断原题上的求解与提交。用它归因时，原 Skill 已提供给 Agent，是否采纳某条具体指导需要结合轨迹判断。[历史选择记录](../../evaluation/results/GPT52-AllTasks-RepresentativeRuns-20260916/tasks/bike-rebalance/run_selection.json)

| 材料 | 文件 |
|---|---|
| 当时的题面与输入 | [题面](task_prompt.md)、[站点输入](inputs/data.json)、[Dockerfile](inputs/Dockerfile) |
| 原 Skill | [四份原 Skill](../environment/skills/) |
| 完整失败轨迹 | [ATIF](records/atif.json)、[ACP](records/acp_trajectory.jsonl)、[LLM](records/llm_trajectory.jsonl) |
| 允许反馈 | [官方测试名称和对错](outputs/allowed_feedback.json) |
| 运行索引 | [index.json](index.json) |

原归档没有独立导出的 `report.json`。诊断使用当时的轨迹与官方对错记录。新四组测试输入和答案由评测侧用于冻结 Skill 之后的测试。
