# 黄金储备风险实验轨迹

点击每次的分数可打开对应运行目录，查看模型轨迹、实际提交的 Excel、逐项评分和运行编号。[逐次索引](../runs.csv)和[分组汇总](../summary.json)列出完整成绩。

## 第 5 轮冻结版

两种方法均有 12 次有效运行。训练第 1 次是第 5 轮选版评测，后两次是独立复跑。三个泛化组各独立运行 3 次，每组分母为 129。泛化均值只统计这 9 次运行。

| 方法 | 数据集 | 第 1 次 | 第 2 次 | 第 3 次 | 正确率 |
|---|---|---:|---:|---:|---:|
| SkillHone | train | [43/43](../../../result/skillhone-gpt5.2/evidence/train/run_01/) | [43/43](../../../result/skillhone-gpt5.2/evidence/train/run_02/) | [43/43](../../../result/skillhone-gpt5.2/evidence/train/run_03/) | 100.00% |
| SkillHone | group_01 | [43/43](skillhone-gpt5.2/group_01/run_01/) | [43/43](skillhone-gpt5.2/group_01/run_02/) | [43/43](skillhone-gpt5.2/group_01/run_03/) | 100.00% |
| SkillHone | group_02 | [43/43](skillhone-gpt5.2/group_02/run_01/) | [43/43](skillhone-gpt5.2/group_02/run_02/) | [43/43](skillhone-gpt5.2/group_02/run_03/) | 100.00% |
| SkillHone | group_03 | [43/43](skillhone-gpt5.2/group_03/run_01/) | [17/43](skillhone-gpt5.2/group_03/run_02/) | [43/43](skillhone-gpt5.2/group_03/run_03/) | 79.84% |
| MMG2Skill | train | [24/43](../../../result/mmg2skill-gpt5.2/evidence/train/run_01/) | [24/43](../../../result/mmg2skill-gpt5.2/evidence/train/run_02/) | [24/43](../../../result/mmg2skill-gpt5.2/evidence/train/run_03/) | 55.81% |
| MMG2Skill | group_01 | [17/43](mmg2skill-gpt5.2/group_01/run_01/) | [24/43](mmg2skill-gpt5.2/group_01/run_02/) | [24/43](mmg2skill-gpt5.2/group_01/run_03/) | 50.39% |
| MMG2Skill | group_02 | [24/43](mmg2skill-gpt5.2/group_02/run_01/) | [24/43](mmg2skill-gpt5.2/group_02/run_02/) | [24/43](mmg2skill-gpt5.2/group_02/run_03/) | 55.81% |
| MMG2Skill | group_03 | [24/43](mmg2skill-gpt5.2/group_03/run_01/) | [24/43](mmg2skill-gpt5.2/group_03/run_02/) | [24/43](mmg2skill-gpt5.2/group_03/run_03/) | 55.81% |

**泛化均值**为 SkillHone 361/387（93.28%），MMG2Skill 209/387（54.01%）。

- SkillHone 补齐训练第 3 次和三个泛化组的第 2、3 次，共 7 次。[第 3 组第 2 次](skillhone-gpt5.2/group_03/run_02/run.json)用完 60 步，工作簿有效，17/43 计入均值。
- MMG2Skill 补齐四组的第 2、3 次，共 8 次。训练第 3 次有[中断前的轨迹](../../../result/mmg2skill-gpt5.2/evidence/train/run_03/before_checkpoint/trajectory/)和[续跑轨迹](../../../result/mmg2skill-gpt5.2/evidence/train/run_03/trajectory/)，按最终工作簿计 1 次。

24 份工作簿重新评分后，1,032 项对错判断均与原记录一致。各次均预加载了 Skill 正文，显式 Skill 工具调用次数均为 0。

[SkillHone 冻结版](../../../result/skillhone-gpt5.2/skills/) · [MMG2Skill 冻结版](../../../result/mmg2skill-gpt5.2/skills/) · [WML 结果](wml-gpt5.2-azure/README.md)

<!-- skillopt-xhigh-20261219:reserves-at-risk-calc -->
## SkillOpt GPT-5.2 xhigh（三组各3次）

[完整结果与运行索引](skillopt-gpt5.2-xhigh/README.md)。历史 high 训练选版，新增九次 xhigh 冻结 Skill 泛化测试，完整轨迹、评分及实际输出均随包提供。

- [SkillRevise GPT-5.2 xhigh](skillrevise-gpt5.2-xhigh/README.md)
