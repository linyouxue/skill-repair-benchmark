# 地震波相位拾取评测结果

[SkillOpt · GPT-5.2 xhigh](methods/skillopt-gpt5.2-xhigh/README.md) 共 12 次有效测试，P 波 1037/1200，S 波 750/1200，总准确率 74.46%。另存 1 次未获评分的网络中断记录，未计入均值。[逐次成绩](methods/skillopt-gpt5.2-xhigh/runs.csv) · [训练与选版](../../result/skillopt-gpt5.2-xhigh/README.md)

[WML](../../result/wml-gpt5.2/skills/) [有效 15/15](methods/wml-gpt5.2/runs.json)，泛化均值 69.92%。[SkillTTA](../../result/skilltta-gpt5.2/skills/) [有效 15/15](methods/skilltta-gpt5.2/runs.json)，泛化均值 70.33%。 分组统计和逐次轨迹见[汇总](summary.json)。

四组均配置为 Tatu GPT-5.2 xhigh，使用 OpenHands 和原版 Skill，每次最多 60 个父迭代。12 条现行运行均确认预载了原版 Skill，显式 Skill 调用数为 0。历史实际请求缺少 effort 字段，393 条成功响应回显 xhigh，10 条 HTTP 500，保留强度证据限制。

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 平均正确率 |
|---|---:|---:|---:|---:|
| `group_00` | 167/200 | 167/200 | 169/200 | 83.83% |
| `group_01` | 0/200 | 128/200 | 132/200 | 43.33% |
| `group_02` | 175/200 | 176/200 | 166/200 | 86.17% |
| `group_03` | 136/200 | 0/200 | 109/200 | 40.83% |

总正确率为 **1525/2400（63.54%）**。`group_01` 第 1 次使用 2026-12-08 的重跑结果。原始轮次也已归档，在索引中标为被替换。

[逐次运行索引](runs.json) · [汇总 JSON](summary.json) · [评分器离线验收](../../tools/validation.json) · [历史原题诊断](../../diagnosis/README.md)

## 修复方法冻结版

Tatu GPT-5.2 xhigh，四组每组各 3 次，60 父迭代、guard 1。三种方法均有 12 条验收记录。Manual R5 三次训练满分，15 次训练及泛化轨迹均结构化 finish。SkillHone 和 MMG2Skill 保留正常零分，MMG2Skill group_01 第 3 次的 a01、a02 因异常缺交早停排除，采用 [a03 补跑](methods/mmg2skill-gpt5.2/group_01/seismmg-group_01-r03-a03/run.json)，第 28 步 end_turn，提交 200 行 CSV，原评分及独立复评均为 128/200。实际请求 28 次均为 GPT-5.2 xhigh。这次没有结构化 finish，按实际提交与评分有效的既定口径计入。其余正常零分保留。[废弃 attempt 索引](../../result/mmg2skill-gpt5.2/evidence/discarded-attempts.json)。SkillHone 的历史泛化请求缺少 effort 字段，424 条成功响应均回显 xhigh。

| 数据组 | Manual R5 | SkillHone | MMG2Skill |
|---|---:|---:|---:|
| group_00 | 169/200、169/200、169/200（84.50%） | 120/200、167/200、142/200（71.50%） | 170/200、171/200、167/200（84.67%） |
| group_01 | 134/200、134/200、134/200（67.00%） | 69/200、128/200、130/200（54.50%） | 0/200、128/200、128/200（42.67%） |
| group_02 | 173/200、173/200、173/200（86.50%） | 171/200、117/200、173/200（76.83%） | 0/200、0/200、167/200（27.83%） |
| group_03 | 139/200、139/200、139/200（69.50%） | 0/200、138/200、144/200（47.00%） | 0/200、137/200、0/200（22.83%） |
| **合计** | **1845/2400（76.88%）** | **1499/2400（62.46%）** | **1068/2400（44.50%）** |

Manual R5 的双模型权重在启动前离线校验，测试组原始输入、评分和断网配置保持原版本。四组事件均为 2024 年，EQTransformer 的 SCEDC 预训练档案为 2000–2020 年，事件时间无交集。相对原版 Skill，R5 四组平均提升 13.33 个百分点。R5 曾参考历史测试误差并使用额外模型权重，保留人工参考成绩的限制。所有已选测试记录均进入方法各自汇总，正常零分保留。

[Manual 轨迹](manual/r5/) · [SkillHone 轨迹](methods/skillhone-gpt5.2/) · [MMG2Skill 轨迹](methods/mmg2skill-gpt5.2/) · [修复和冻结 Skill](../../result/README.md)
