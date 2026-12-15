# 黄金储备风险计算 · SkillOpt 泛化测试

使用[同一份冻结 Skill](../../../../result/skillopt-gpt5.2/README.md)，每组计入一次，三组均值为 **94.57%**。训练集成绩不计入泛化均值。

| 分组 | 运行编号 | 正确数 | 正确率 | 父迭代 | 模型请求 |
|---|---|---:|---:|---:|---:|
| `group_01` | [`reserves-at-risk-calc-skillopt-20261213T131054Z`](group_01/run_01/run.json) | 43/43 | 100.00% | 30 | 30 |
| `group_02` | [`reserves-at-risk-calc-skillopt-20261212T141648Z`](group_02/run_01/run.json) | 43/43 | 100.00% | 56 | 56 |
| `group_03` | [`reserves-at-risk-calc-skillopt-20261212T144201Z`](group_03/run_01/run.json) | 36/43 | 83.72% | 59 | 60 |

三组共答对 122/129 项。第 1 组原运行 `reserves-at-risk-calc-skillopt-20261212T134356Z` 得到 23/43。工具链修复了 Excel 命名样式引用和统计函数名的写入方式，采用修复后首次有效运行的 43/43。原运行仅在[重跑记录](group_01/rerun_manifest.json)中列明，不计入均值。第 3 组保留原评分 36/43。每个运行目录都附有 `rar_result.xlsx`。

运行记录标注 `ai360/gpt-5.2`，请求体的 `reasoning_effort` 为 `high`。每个 Step 最多 60 次父迭代。三组均通过 Skill 预载检查，显式 Skill 工具调用次数均为 0。

每个 `run.json` 索引执行器记录、轨迹和评分摘要。评分文件保留分数、计数及测试名称和状态，省略详细判题消息。[原始批次](https://github.com/linyouxue/skill-repair-benchmark/tree/028beb6b5988478c0dbbbb1f6ee48dc8ad9d2cdd/evaluation/results/SkillOpt/generalization/gpt52-generalization-20261211/generalization/reserves-at-risk-calc/)固定于提交 `028beb6b59`。
