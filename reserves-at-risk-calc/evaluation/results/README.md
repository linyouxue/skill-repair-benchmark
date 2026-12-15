# 黄金储备风险评测结果

本轮以 A 组 2023 年为训练集。下表为各次 43 项正确数，括号为组内算术均值。下表各次执行使用 Tatu GPT-5.2 xhigh、OpenHands 和每个 Step 最多 60 次父迭代。Skill 正文通过 AgentContext 预载，下表 48 条汇总运行的显式 Skill 工具调用数均为 0。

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

SkillHone 和 MMG2Skill 的训练成绩各含第 5 轮选版评测与两次独立复跑。三个泛化组均独立运行，每组正确率按 129 项计算，三组测试均值按 387 项计算。MMG2Skill 训练第 3 次的中断和续跑合计 1 次。

[逐次索引 CSV](runs.csv)记录分组、运行编号和证据路径，[汇总 JSON](summary.json)记录逐次正确数和均值。每次保留实际输出 Excel、评分、执行器记录、ACP、ATIF 与完整 LLM 请求响应。LLM 使用无损 XZ 压缩。

## SkillOpt · GPT-5.2 high

[冻结 Skill 与选版](../../result/skillopt-gpt5.2/README.md) · [逐次测试记录](methods/skillopt-gpt5.2/README.md)

本批每组计入一次，与上方的三次重复测量分开统计。SkillOpt 退回第 1 轮候选，采用第 2 轮的 `xlsx/SKILL.md` 改写。三个泛化组使用同一份完整冻结包。

| 数据集 | 正确数 | 正确率 |
|---|---:|---:|
| [`train`](../../result/skillopt-gpt5.2/evidence/train/run_01/run.json) | 43/43 | 100.00% |
| [`group_01`](methods/skillopt-gpt5.2/group_01/run_01/run.json) | 43/43 | 100.00% |
| [`group_02`](methods/skillopt-gpt5.2/group_02/run_01/run.json) | 43/43 | 100.00% |
| [`group_03`](methods/skillopt-gpt5.2/group_03/run_01/run.json) | 36/43 | 83.72% |
| **三组均值** | 122/129 | **94.57%** |

第 1 组仅计工具链修复后首次有效运行的 43/43，原运行的 23/43 仅供追溯。
