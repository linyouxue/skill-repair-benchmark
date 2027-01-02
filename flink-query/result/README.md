# 结果交付

[WML](wml-gpt5.2/skills/) [有效 12/12](../evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 69.96%。每组保留原有 1 次并补齐 2 次，四组均为 3/3。修复组第 1 次采用 [wml-flink-repair-12](wml-gpt5.2/evidence/repair/wml-flink-repair-12/run.json)，stages 第 3 次采用 `fwml0102-stages-r03-a02`。 以下单次成绩和缺项说明仅记录早期归档状态。

这里提供修复组的运行记录和实际使用的冻结 Skill。三组泛化成绩按同一运行标识查阅。

| 方法 | Skill 与修复组证据 | 三组测试 |
|---|---|---|
| 原 Skill Baseline | [原 Skill](../environment/skills/) · [修复组记录](baseline/evidence/repair/) | [测试记录](../evaluation/results/baseline/) |
| WML + GPT-5.2 | [冻结 Skill 与 repair 审计](wml-gpt5.2/) · [三组泛化运行](../evaluation/results/methods/wml-gpt5.2/) | [成绩与 attempt 索引](../evaluation/results/methods/wml-gpt5.2/README.md) |
| SkillHone | [冻结 Skill](skillhone-gpt5.2/skills/) · [开发与修复组记录](skillhone-gpt5.2/evidence/) | [测试及 Maven 补测](../evaluation/results/methods/skillhone-gpt5.2/) |
| 人工修复 | [r1 Skill](manual/skills/r1/) · [r2 Skill](manual/skills/r2/) · [修复组记录](manual/evidence/) | [测试及补测](../evaluation/results/manual/) |

SkillHone 在 `repair` 上执行五轮开发评分，冻结第 3 轮候选。人工修复 r1 是早期试跑，r2 用于四组正式对照。逐次记录中可查看模型请求数、显式 Skill 调用次数和现存的 verifier 汇总。

[完整成绩和运行索引](../evaluation/results/README.md)

每条 `run.json` 所在目录附有执行器原始结果、评分、实际输出，以及 XZ 压缩的 ACP、LLM 和 ATIF 轨迹。`run.json` 的 `evidence` 字段索引这些文件。SkillHone 的五轮原生修复记录位于 `skillhone-gpt5.2/evidence/repair/`。实际 Java 工作区与 JAR 存放在 [工作区归档](https://github.com/linyouxue/skill-repair-benchmark/releases/tag/flink-v2-evidence-20261118)，按原始运行 ID 查找。

## WML + GPT-5.2 早期记录

[冻结 Skill、repair 组 attempt、环境参考验收和审计报告](wml-gpt5.2/README.md)。repair 组无有效结果，三组泛化测试各有一条审计有效失败。

<!-- skillopt-xhigh-20261220:flink-query -->
## SkillOpt GPT‑5.2 xhigh

保留历史 GPT‑5.2 high 修复选版及冻结包，三组各有 3 次经独立验收的 GPT‑5.2 xhigh 泛化结果。三个组等权平均正确率为 **64.38%**。原 9 条提前结束的记录、分数及索引均留档，未计入本次均值。Chat 对照未计入。

[逐次成绩及新旧轨迹](../evaluation/results/methods/skillopt-gpt5.2-xhigh/README.md) · [修复选版](skillopt-gpt5.2-xhigh/README.md)
