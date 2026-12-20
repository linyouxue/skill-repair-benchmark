# 修复诊断用哪条轨迹

选用 `group_00/case_07`（纽约上午、取车题）。官方 Skill 在训练组的 10 次运行中有 8 次满分，1 次缺交。第 7 题是唯一交了完整报告且被扣分的运行，有可重放的路线。20 个站点净调拨量全部正确，总成本项未得分，合计 **20/21**。四份官方 Skill 正文均已预载，显式 Skill 工具调用为 0。

| 材料 | 文件 |
|---|---|
| 当时的题面与输入 | [题面](task_prompt.md)、[站点输入](inputs/data.json) |
| 官方 Skill | [四份 Skill](../environment/skills/) |
| 实际作答轨迹 | [ACP](records/acp_trajectory.jsonl)、[LLM](records/llm_trajectory.jsonl) |
| 实际提交与反馈 | [report.json](outputs/report.json)、[逐项对错](outputs/allowed_feedback.json) |
| 运行与文件索引 | [index.json](index.json) |

修复和选版使用纽约上午的 10 题，诊断材料只收录这一条轨迹。冻结 Skill 后，另用纽约午间、芝加哥上午和芝加哥午间共 30 题评估泛化。
