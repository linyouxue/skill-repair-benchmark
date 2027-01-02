# 结果交付

每种方法提交一份冻结的完整 `skills/` bundle、修复依据和选版说明，并保留训练运行的原始 Excel、轨迹、评分和 rollout ID。三组测试使用同一冻结版本，每次保留实际输出和 43 项正确率。

| 方法 | Skill 与训练证据 | 三组测试 |
|---|---|---|
| 原 Skill Baseline | [原 Skill 和训练证据](baseline/README.md) | [测试原件](../evaluation/results/baseline/) |
| SkillHone | [冻结 Skill、修复会话和训练证据](skillhone-gpt5.2/README.md) | [测试原件](../evaluation/results/methods/skillhone-gpt5.2/README.md) |
| MMG2Skill | [第 5 轮冻结 Skill、五轮修复和训练证据](mmg2skill-gpt5.2/README.md) | [测试原件](../evaluation/results/methods/mmg2skill-gpt5.2/README.md) |
| 人工修复 | [冻结 Skill、修复说明和训练证据](manual/README.md) | [测试原件](../evaluation/results/manual/README.md) |
| WML（GPT-5.2 Azure 默认配置） | [冻结 Skill、修复与训练证据](wml-gpt5.2-azure/README.md) | [三组测试与审计](../evaluation/results/methods/wml-gpt5.2-azure/README.md) |
| WML（GPT-5.2 AIHUBMIX，xhigh） | [冻结 Skill、修复与训练证据](wml-gpt5.2-aihubmix-xhigh/README.md) | [三组测试与审计](../evaluation/results/methods/wml-gpt5.2-aihubmix-xhigh/README.md) |

[完整成绩与运行索引](../evaluation/results/README.md)

<!-- skillopt-xhigh-20261219:reserves-at-risk-calc -->
## SkillOpt GPT-5.2 xhigh（三组各3次）

[完整结果与运行索引](skillopt-gpt5.2-xhigh/README.md)。历史 high 训练选版，新增九次 xhigh 冻结 Skill 泛化测试，完整轨迹、评分及实际输出均随包提供。

- [SkillRevise frozen Skill and verified xhigh retests](skillrevise-gpt5.2-xhigh/README.md)
