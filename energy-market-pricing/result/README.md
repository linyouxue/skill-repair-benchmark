# 结果交付

[WML](wml-gpt5.2/skills/) [有效 12/12](../evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 11.11%。[SkillTTA](skilltta-gpt5.2/skills/) [有效 12/12](../evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 33.54%。

每种方法提交一份完整冻结的 `skills/`、修复依据、选版说明和训练运行证据。每次保留 rollout ID、轨迹、实际交付与评分。只用 group_00 修复和选版，冻结后在 group_01–03 的三道测试题上使用同一版本。

| 方法 | Skill 和训练证据 | 留出测试 |
|---|---|---|
| 原 Skill Baseline | [原始 Skill 和三次训练记录](baseline/README.md) | [逐次记录](../evaluation/results/baseline/) |
| MMG2Skill · GPT-5.2 | [第 5 轮冻结 Skill、五轮选版与三次训练记录](mmg2skill-gpt5.2/README.md) | [三个泛化组的 9 次记录](../evaluation/results/methods/mmg2skill-gpt5.2/README.md) |
| SkillHone · GPT-5.2 | [第 2 轮冻结 Skill、五轮选版与三次训练记录](skillhone-gpt5.2/README.md) | [三个泛化组的 9 次记录](../evaluation/results/methods/skillhone-gpt5.2/README.md) |
| 人工修复 R1 | [冻结 Skill、修复依据与三次训练记录](manual/README.md) | [三个泛化组的 9 次记录](../evaluation/results/methods/manual/README.md) |

[成绩和运行索引](../evaluation/results/README.md)
