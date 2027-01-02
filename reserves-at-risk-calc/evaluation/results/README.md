# 黄金储备风险评测结果

本轮以 A 组 2023 年为训练集。下表为各次 43 项正确数，括号为组内算术均值。所有执行使用 Tatu GPT-5.2 xhigh、OpenHands 和每个 Step 最多 60 次父迭代。Skill 正文通过 AgentContext 预载，下表 48 条汇总运行的显式 Skill 工具调用数均为 0。

| 数据集 | 原 Skill Baseline | SkillHone（第 5 轮冻结版） | 人工修复 | MMG2Skill（第 5 轮冻结版） |
|---|---:|---:|---:|---:|
| `train` · A 组 2023 | 24/43、23/43、0/43（36.43%） | 43/43、43/43、43/43（100.00%） | 43/43、43/43、43/43（100.00%） | 24/43、24/43、24/43（55.81%） |
| `group_01` · B 组 2023 | 23/43、23/43、16/43（48.06%） | 43/43、43/43、43/43（100.00%） | 43/43、43/43、43/43（100.00%） | 17/43、24/43、24/43（50.39%） |
| `group_02` · A 组 2025 | 16/43、23/43、23/43（48.06%） | 43/43、43/43、43/43（100.00%） | 43/43、43/43、43/43（100.00%） | 24/43、24/43、24/43（55.81%） |
| `group_03` · B 组 2025 | 23/43、23/43、16/43（48.06%） | 43/43、17/43、43/43（79.84%） | 43/43、43/43、43/43（100.00%） | 24/43、24/43、24/43（55.81%） |
| 三组测试均值 | **48.06%** | **93.28%** | **100.00%** | **54.01%** |

- [原 Skill Baseline](baseline/) 有三组各三次正式测试。训练证据与原 Skill 入口见[训练 Baseline](../../result/baseline/README.md)。逐次索引和目录使用上表的分组。A 组 2025 年三次采用已有离线复评分，运行目录同时保留原评分。
- [SkillHone 测试](methods/skillhone-gpt5.2/README.md)三组各 3 次，合计 **361/387**。[第 5 轮冻结 Skill 和三次训练](../../result/skillhone-gpt5.2/README.md)。
- [人工修复测试](manual/README.md)有三组各三次正式测试。[冻结 Skill、修复说明和三次训练](../../result/manual/README.md)。
- [MMG2Skill 测试](methods/mmg2skill-gpt5.2/README.md)三组各 3 次，合计 **209/387**。[第 5 轮冻结 Skill、五轮修复和三次训练](../../result/mmg2skill-gpt5.2/README.md)。
- [WML（GPT-5.2 AIHUBMIX，xhigh）](methods/wml-gpt5.2-aihubmix-xhigh/README.md)四组各采用 3 次独立运行，三组泛化合计 **276/387（71.32%）**。

SkillHone 和 MMG2Skill 的训练成绩各含第 5 轮选版评测与两次独立复跑。三个泛化组均独立运行，每组正确率按 129 项计算，三组测试均值按 387 项计算。MMG2Skill 训练第 3 次的中断和续跑合计 1 次。

[逐次索引 CSV](runs.csv)记录分组、运行编号和证据路径，[汇总 JSON](summary.json)记录逐次正确数和均值。每次保留实际输出 Excel、评分、执行器记录、ACP、ATIF 与完整 LLM 请求响应。LLM 使用无损 XZ 压缩。

<!-- skillopt-xhigh-20261219:reserves-at-risk-calc -->
## SkillOpt GPT-5.2 xhigh（三组各3次）

[完整结果与运行索引](methods/skillopt-gpt5.2-xhigh/README.md)。历史 high 训练选版，新增九次 xhigh 冻结 Skill 泛化测试，完整轨迹、评分及实际输出均随包提供。

## SkillRevise GPT-5.2 xhigh (PR130)

[Run index and evidence](methods/skillrevise-gpt5.2-xhigh/README.md) · [frozen Skill and training receipt](../../result/skillrevise-gpt5.2-xhigh/README.md).
Three held-out repeats per group; training is separate (previously selected frozen bundle, no explicit training effort). Gateway-configured xhigh, upstream actual effort unverified. All nine passed native trajectory validator.

| Group | Scores | Mean ± sample SD |
|---|---|---|
| group_01 | 55.81%, 53.49%, 100.00% | 69.77% ± 26.21% |
| group_02 | 100.00%, 100.00%, 0.00% | 66.67% ± 57.74% |
| group_03 | 53.49%, 0.00%, 100.00% | 51.16% ± 50.04% |

Equal-weight held-out mean: 62.53%.

**Effort verification caveat:** All 18 original LLM trajectories report `response.body.reasoning.effort = high` for every serialized provider response. The batch requested xhigh in the LiteLLM deployment, but the outbound upstream request effort was not captured. Therefore these are historical scored runs with xhigh requested and high response echo, NOT confirmed xhigh measurements; exclude from verified-xhigh comparisons pending independent confirmation. No paid replay was performed.

## SkillRevise verified xhigh training retests

train: 100.00%, 0.00%, 0.00% (mean ± sample SD: 33.33% ± 57.74%). [Six-batch training evidence for this task](../../result/skillrevise-gpt5.2-xhigh/evidence/verified-xhigh-train-retests/README.md). Held-out results remain unverified xhigh, with high response echo.
