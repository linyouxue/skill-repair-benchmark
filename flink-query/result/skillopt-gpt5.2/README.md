# Flink 查询 · SkillOpt 选版

基线与第 2 轮的正确数相同，SkillOpt 退回了两轮候选。三个泛化组实际使用的是原始 Skill，不能将其成绩归因于候选改写。

[实际使用的完整 Skill](skills/) · [两轮诊断与改写](evidence/optimization/) · [泛化测试](../../evaluation/results/methods/skillopt-gpt5.2/README.md)

| 修复组 | 运行编号 | 正确数 | 得分 | 选版 |
|---|---|---:|---:|---|
| 基线 | [`flink-query-original-20261212T093143Z`](evidence/repair/flink-query-original-20261212T093143Z/run.json) | 1268/1324 | 95.77% | 保留原版 |
| 第 1 轮 | [`flink-query-skillopt-20261212T105346Z`](evidence/repair/flink-query-skillopt-20261212T105346Z/run.json) | 无逐项计数 | 0.00% | 退回 |
| 第 2 轮 | [`flink-query-skillopt-20261212T124753Z`](evidence/repair/flink-query-skillopt-20261212T124753Z/run.json) | 1268/1324 | 95.77% | 退回 |

第 1 轮的官方分数为 0，来源没有逐项计数或输出文本。基线和第 2 轮均有 `verifier/actual-flink.txt`。

[选版记录](selection.json)列出三次运行与冻结文件的对应关系。泛化成绩仅统计测试组，每组一次，三组等权均值为 **72.46%**。

数据来自 [SkillOpt 的原始记录](https://github.com/linyouxue/skill-repair-benchmark/tree/028beb6b5988478c0dbbbb1f6ee48dc8ad9d2cdd/evaluation/results/SkillOpt/generalization/gpt52-generalization-20261211/methods/skillopt/flink-query/)。本次仅整理归档，未重新运行或评分。
