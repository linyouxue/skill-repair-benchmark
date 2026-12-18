# Flink 查询 · SkillOpt 泛化测试

使用[同一份冻结 Skill](../../../../result/skillopt-gpt5.2/README.md)，每组计入一次，三组等权均值为 **72.46%**。修复组成绩不计入泛化均值。

| 分组 | 运行编号 | 正确数 | 正确率 | 父迭代 | 模型请求 |
|---|---|---:|---:|---:|---:|
| `scale` | [`flink-query-skillopt-20261212T143858Z`](scale/flink-query-skillopt-20261212T143858Z/run.json) | 1917/2648 | 72.39% | 30 | 30 |
| `stages` | [`flink-query-skillopt-20261212T155033Z`](stages/flink-query-skillopt-20261212T155033Z/run.json) | 960/1324 | 72.51% | 49 | 53 |
| `combined` | [`flink-query-skillopt-20261212T170641Z`](combined/flink-query-skillopt-20261212T170641Z/run.json) | 1919/2648 | 72.47% | 50 | 54 |

三个测试组的分母不同。先分别计算各组正确率，再对三个百分比取算术均值。每组的实际输出见 `verifier/actual-flink.txt`，来源未附 Java 工作区或 JAR。

运行记录标注 `ai360/gpt-5.2`，请求体的 `reasoning_effort` 为 `high`。每个 Step 最多 60 次父迭代。三组均通过 Skill 预载检查，显式 Skill 工具调用次数均为 0。

每个 `run.json` 索引执行器记录、轨迹和评分摘要。评分文件保留分数、计数及测试名称和状态，省略详细判题消息。[原始批次](https://github.com/linyouxue/skill-repair-benchmark/tree/028beb6b5988478c0dbbbb1f6ee48dc8ad9d2cdd/evaluation/results/SkillOpt/generalization/gpt52-generalization-20261211/generalization/flink-query/)固定于提交 `028beb6b59`。
