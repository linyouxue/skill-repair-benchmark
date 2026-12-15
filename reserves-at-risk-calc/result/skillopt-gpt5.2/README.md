# 黄金储备风险计算 · SkillOpt 选版

SkillOpt 退回第 1 轮候选，采用第 2 轮的 `xlsx/SKILL.md` 改写。三个泛化组使用同一份完整冻结包。

[实际使用的完整 Skill](skills/) · [两轮诊断与改写](evidence/optimization/) · [泛化测试](../../evaluation/results/methods/skillopt-gpt5.2/README.md)

| 训练集 | 运行编号 | 正确数 | 得分 | 选版 |
|---|---|---:|---:|---|
| 基线 | [`reserves-at-risk-calc-original-20261211T075759Z`](evidence/train/baseline/run.json) | 9/43 | 20.93% | 起始版本 |
| 第 1 轮 | [`reserves-at-risk-calc-skillopt-20261212T093201Z`](evidence/train/round_1/run.json) | 0/43 | 0.00% | 退回 |
| 第 2 轮 | [`reserves-at-risk-calc-skillopt-20261212T124658Z`](evidence/train/run_01/run.json) | 43/43 | 100.00% | 采用 |

每次运行的目录均包含实际提交的 `rar_result.xlsx`。第 2 轮同时作为训练集选版记录，汇总只计一次。

[选版记录](selection.json)列出三次运行与冻结文件的对应关系。泛化成绩仅统计测试组，每组一次，三组均值为 **94.57%**。

数据来自 [SkillOpt 的原始记录](https://github.com/linyouxue/skill-repair-benchmark/tree/028beb6b5988478c0dbbbb1f6ee48dc8ad9d2cdd/evaluation/results/SkillOpt/generalization/gpt52-generalization-20261211/methods/skillopt/reserves-at-risk-calc/)。本次仅整理归档，未重新运行或评分。
