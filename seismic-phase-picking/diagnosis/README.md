# 历史失败诊断材料

这条 GPT-5.2 原 Skill 轨迹来自 `GPT52-AllTasks-RepresentativeRuns-20260916` 的 `seismic-phase-picking` 原题选定运行。Agent 正常结束，生成并检查了 `results.csv` 的结构。原题 verifier 的 P、S 两项 F1 测试均失败，原题 reward 为 0。四份原 Skill 正文已预载，显式 Skill 调用数为 0。

| 材料 | 位置 |
|---|---|
| 当时的题面、原输入与原 Skill | [实际题面](task_prompt.md)、[原始波形和 Dockerfile](inputs/)、[Skill bundle](../environment/skills/) |
| 完整失败轨迹 | [ATIF](records/atif.json)、[ACP](records/acp_trajectory.jsonl)、[LLM](records/llm_trajectory.jsonl) |
| 允许反馈 | [官方测试名称和对错](outputs/allowed_feedback.json) |
| 原运行索引 | [index.json](index.json) |

这条历史运行的归档缺少最终提交的 `results.csv` 文件。可用题面、原输入、轨迹及官方测试状态做训练诊断。[原运行归档](../../evaluation/results/GPT52-AllTasks-RepresentativeRuns-20260916/tasks/seismic-phase-picking/)
