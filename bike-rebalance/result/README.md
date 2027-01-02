# 训练组官方 Skill 基线

[WML](wml-gpt5.2/skills/) [有效 40/40](../evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 89.37%。[SkillTTA](skilltta-gpt5.2/skills/) [有效 40/40](../evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 96.51%。

GPT-5.2 在纽约上午训练组得到 **209/210（99.52%）**。用于修复诊断的 `case_07` 得到 **20/21**，其中逐站净调拨量 20/20、最优成本 0/1。[本次诊断材料](../diagnosis/README.md)

原训练第 8 题在最后一步未实际发出工具调用，且缺交报告，按补跑规则取得首份正常交付后得 21/21，训练总分由 188/210 更新为 209/210。第 7 题继续使用原始诊断记录。

[训练组逐题得分](baseline/results.json) · [三个泛化组成绩](../evaluation/results/README.md) · [补跑规则与验收](../evaluation/results/replacements.md)

## 方法修复与训练

| 方法 | 各轮训练得分（每轮 210） | 实际冻结版 | 冻结训练得分 | 记录 |
|---|---|---|---:|---|
| Manual | 210 | R1 | 210/210 | [完整 Skill 与训练](manual/README.md) |
| SkillHone | 189、210 | 第 2 轮 | 210/210 | [完整 Skill 与训练](skillhone-gpt5.2/README.md) |
| MMG2Skill | 210、189、189、196、210 | 第 1 轮 | 210/210 | [完整 Skill 与训练](mmg2skill-gpt5.2/README.md) |

MMG2Skill 首轮评测结束时的选版依据为 168、126、105、112、147 分，补跑只替换已有候选的评测结果。重新计算后第 1、5 轮并列满分，按同分取最早轮仍选第 1 轮。
