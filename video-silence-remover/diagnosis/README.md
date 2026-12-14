# 东京大学课堂训练失败诊断

固定使用训练组 `group_00/case_03` 第 3 次有效运行 `vf-g00-c03-r03-retry1`。模型为 Tatu GPT-5.2 xhigh，原始 Skill 通过 AgentContext 预载，显式 Skill 调用 0 次。运行在第 42 轮正常结束，交付了视频和剪辑清单。

| 材料 | 文件 |
|---|---|
| 训练题面与输入 | [题面](task_prompt.md)、[输入视频](inputs/data/input_video.mp4)、[Dockerfile](inputs/Dockerfile) |
| 原 Skill | [7 份完整 Skill 及脚本](../environment/skills/) |
| 完整失败轨迹 | [ATIF](records/atif.json)、[ACP](records/acp_trajectory.jsonl)、[LLM](records/llm_trajectory.jsonl) |
| 允许反馈 | [逐项对错](outputs/allowed_feedback.json) |
| 实际交付 | [成片](outputs/compressed_video.mp4)、[剪辑清单](outputs/compression_report.json) |
| 运行索引 | [index.json](index.json)、[case_03 第 3 次训练记录](../result/baseline/evidence/train/case_03/run_03/run.json) |

该次报告共列 18 段。评分器判定命中 8 段、漏删 3 段、多删 10 段，得分 **8/21（38.10%）**。允许反馈由同一份交付重放生成，仅标明匿名参考项对错和未匹配的提交序号，不提供参考时间戳。

诊断仅使用上表材料。修复效果验证和选版使用 group_00 全部三题。测试视频、测试评分及其他基线轨迹不进入诊断上下文。
