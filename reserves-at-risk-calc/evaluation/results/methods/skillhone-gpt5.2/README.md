# SkillHone 泛化测试

三个泛化组使用[第 5 轮冻结的完整 Skill](../../../../result/skillhone-gpt5.2/skills/xlsx/)，每组独立运行 3 次，合计 **361/387（93.28%）**。每次按 43 项计分。点击分数查看该次运行记录。

| 数据集 | 第 1 次 | 第 2 次 | 第 3 次 | 正确率 |
|---|---:|---:|---:|---:|
| group_01 | [43/43](group_01/run_01/run.json) | [43/43](group_01/run_02/run.json) | [43/43](group_01/run_03/run.json) | 100.00% |
| group_02 | [43/43](group_02/run_01/run.json) | [43/43](group_02/run_02/run.json) | [43/43](group_02/run_03/run.json) | 100.00% |
| group_03 | [43/43](group_03/run_01/run.json) | [17/43](group_03/run_02/run.json) | [43/43](group_03/run_03/run.json) | 79.84% |

第 3 组第 2 次用完 60 步，已生成可评分工作簿，17/43 计入均值。

[训练记录](../../../../result/skillhone-gpt5.2/README.md) · [评测汇总](../../README.md)
