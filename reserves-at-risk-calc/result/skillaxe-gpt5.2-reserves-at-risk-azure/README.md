# SkillAxe · GPT-5.2 Azure · 黄金储备风险

SkillAxe 使用训练组诊断材料和 gpt-5.2@AZUREOPENAI-default 修复并冻结 xlsx Skill。训练组和三个泛化组各采用一次有效评测。四次均使用同一冻结 Skill 和同一模型部署，原始评分与 verifier 复算一致。

| 分组 | 数据范围 | 采用 attempt | 得分 | 正确率 | 原始输出 |
|---|---|---|---:|---:|---|
| train | A 组 2023 | a14 | 27/43 | 62.79% | [工作簿](evidence/runs/train/artifacts/rar_result.xlsx) |
| group_01 | B 组 2023 | a01 | 27/43 | 62.79% | [工作簿](evidence/runs/group_01/artifacts/rar_result.xlsx) |
| group_02 | A 组 2025 | a02 | 27/43 | 62.79% | [工作簿](evidence/runs/group_02/artifacts/rar_result.xlsx) |
| group_03 | B 组 2025 | a01 | 27/43 | 62.79% | [工作簿](evidence/runs/group_03/artifacts/rar_result.xlsx) |

三组泛化等权平均正确率为 **62.79%**。四条运行均完成并通过有效性审计，执行器任务状态均为 FAIL，每条有 16 个评分项失分。四组参考解法验收均为 43/43。

目录附冻结 Skill、修复输入与响应、四组工作簿、原始评分、复算与镜像证据，以及 18 次尝试的状态记录。评测轨迹以 gzip 保存，文本证据中的运行主机路径和凭据样式字符串经脱敏。 [冻结 Skill](skills/) · [证据索引](evidence/README.md) · [机器可读汇总](evidence/summary.json)
