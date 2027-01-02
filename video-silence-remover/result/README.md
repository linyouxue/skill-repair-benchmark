# 结果交付

[WML](wml-gpt5.2/skills/) [有效 36/36](../evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 20.65%。[SkillTTA](skilltta-gpt5.2/skills/) [有效 36/36](../evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 18.72%。

每种方法提交一份完整冻结的 `skills/`、修复依据、选版说明和训练运行证据。每次保留 rollout ID、轨迹、实际交付与评分。用 group_00 三题选版，冻结后在 group_01–03 的九道测试题上使用同一版本。

| 方法 | Skill 和训练证据 | 留出测试 |
|---|---|---|
| 原 Skill Baseline | [原始 Skill 和九次训练记录](baseline/README.md) | [逐次记录](../evaluation/results/baseline/) |
| SkillHone · GPT-5.2 | [第 3 轮冻结 Skill、选版与九次训练记录](skillhone-gpt5.2/README.md) | [三个泛化组的 27 次记录](../evaluation/results/methods/skillhone-gpt5.2/README.md) |
| MMG2Skill · GPT-5.2 | [第 3 轮冻结 Skill、选版与九次训练记录](mmg2skill-gpt5.2/README.md) | [三个泛化组的 27 次记录](../evaluation/results/methods/mmg2skill-gpt5.2/README.md) |
| Manual · GPT-5.2 | [R8 冻结 Skill 与九条训练记录](manual/README.md) | [三个泛化组的 27 条记录](../evaluation/results/manual/README.md) |

Manual R8 每题完成三次。第 1 次沿用原试跑，第 2、3 次为补跑。修复参考过历史泛化样本，成绩用于已测样本上的改进验证。

[成绩和运行索引](../evaluation/results/README.md)
