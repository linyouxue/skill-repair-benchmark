# 三组受控泛化测试

[WML](../result/wml-gpt5.2/skills/) [有效 12/12](results/methods/wml-gpt5.2/runs.json)，泛化均值 69.96%。每组保留原有 1 次并补齐 2 次，四组均为 3/3。修复组第 1 次采用 [wml-flink-repair-12](../result/wml-gpt5.2/evidence/repair/wml-flink-repair-12/run.json)，stages 第 3 次采用 `fwml0102-stages-r03-a02`。

冻结 Skill 后分别导出 `scale`、`stages`、`combined`。三组依次增加作业规模、增加双阶段作业、同时改变两项。各组目录提供独立冻结输入和评分侧数据。题面、Java 骨架、原 Skill、Docker 环境和评分程序复用修复组。

```bash
python flink-query/evaluation/prepare_task.py --split scale --output /tmp/flink-scale/tasks/flink-query
```

在仓库根目录执行。导出路径须是新目录，将其父目录传给 BenchmarkExecutor 的 `tasks_root`。用 `--split repair` 同样可导出修复组。任务 ID 为 `flink-query`，四组均使用题面约定的输入和输出路径。评分端执行 `bash /verifier/test.sh`，从 `/logs/verifier/` 读取 `reward.txt`、`accuracy.json` 和 `stage_feedback.json`。

[各方法成绩和逐次索引](results/README.md)

<!-- skillopt-xhigh-20261220:flink-query -->
## SkillOpt GPT‑5.2 xhigh

保留历史 GPT‑5.2 high 修复选版及冻结包，三组各有 3 次经独立验收的 GPT‑5.2 xhigh 泛化结果。三个组等权平均正确率为 **64.38%**。原 9 条提前结束的记录、分数及索引均留档，未计入本次均值。Chat 对照未计入。

[逐次成绩及新旧轨迹](results/methods/skillopt-gpt5.2-xhigh/README.md) · [修复选版](../result/skillopt-gpt5.2-xhigh/README.md)
