# 电力市场定价训练失败诊断

固定使用训练组 `group_00` 第 1 次有效运行 `energy-flex-group-00-r02`。模型为 Tatu GPT-5.2 xhigh，预载 4 份原始 Skill，显式 Skill 调用 0 次。第 55 轮正常结束，交齐 5,738 个节点电价。

| 材料 | 文件 |
|---|---|
| 训练题面与输入 | [题面](task_prompt.md)、[电网](inputs/network.json)、[Dockerfile](inputs/Dockerfile) |
| 原 Skill | [4 份完整 Skill 及脚本](../environment/skills/) |
| 完整失败轨迹 | [ATIF](records/atif.json)、[ACP](records/acp_trajectory.jsonl)、[LLM](records/llm_trajectory.jsonl) |
| 允许反馈 | [逐项对错](outputs/allowed_feedback.json) |
| 实际交付 | [报告](outputs/report.json) |
| 运行索引 | [index.json](index.json)、[训练第 1 次记录](../result/baseline/evidence/train/run_01/run.json) |

扩容前命中 107/2,869，扩容后命中 2,869/2,869，总计 **2,976/5,738（51.86%）**。允许反馈由原始提交重放生成，仅标记各场景每个节点的对错，不提供正确电价或参考计划。

诊断限用训练题面、输入、原 Skill、该次轨迹、实际交付和允许反馈。其他运行、测试数据和组织者分析不进入诊断上下文。
