# 四组受控泛化测试

每组 `inputs/case_01/` 到 `inputs/case_10/` 各放一道题，`verifier/reference.json` 放该组 GT。四组题面、环境和评分程序共用。各组按同一批日期配对，城市和时段见[分组表](../README.md#训练与泛化测试)。

```bash
python bike-rebalance/evaluation/prepare_task.py --split train --output /tmp/bike-train/tasks/bike-rebalance
python bike-rebalance/evaluation/prepare_task.py --split group_02 --case case_01 --output /tmp/bike-g02-c01/tasks/bike-rebalance
```

泛化时同一份冻结 Skill 分别跑 40 次，每次使用独立目录和 rollout ID。导出器只把该题 `data.json` 放入作答环境，评分参考放在该次的 `verifier/`。Agent 交 `/root/report.json`，评分器在 `/logs/verifier/` 保存 `accuracy.json` 和 `reward.txt`。

收齐后将该组的提交分别放在 `answers/case_01/report.json` 到 `answers/case_10/report.json`，用下列命令汇总。少交的题仍保留 16 个评分项。

```bash
python bike-rebalance/evaluation/score.py --group bike-rebalance/evaluation/group_02 --answers answers
```
