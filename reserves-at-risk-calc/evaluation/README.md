# 三组受控泛化测试

冻结 Skill 后分别导出 `group_01`、`group_02` 和 `group_03`。三组分别只换国家、只换年份、同时换国家和年份。每个导出任务包含当组题面、两份 Excel 输入、原 Skill 和隔离的评分侧参考值。

```bash
python reserves-at-risk-calc/evaluation/prepare_task.py --split group_01 --output /tmp/rar-g1/tasks/reserves-at-risk-calc
```

执行侧将 `tasks_root` 设为该次导出的 `tasks` 目录，继续使用相同的任务 ID、方法 adapter 和 BenchmarkExecutor API。每组使用独立的工作目录和 rollout ID。输出路径为 `/root/output/rar_result.xlsx`。

训练可以直接使用任务包根目录，也可以用 `--split train` 隔离导出。四组均使用同一个 43 项 scorer。需要免费重放评分时，把真实 Excel 放到容器输出路径，评分端运行 `bash /verifier/test.sh`，读取 `/logs/verifier/accuracy.json`、`ctrf.json` 和 `reward.txt`。

本轮以 A 组 2023 年训练，`group_01` 为 B 组 2023 年，`group_02` 为 A 组 2025 年，`group_03` 为 B 组 2025 年。[各方法的成绩与运行证据](results/README.md)。

<!-- skillopt-xhigh-20261219:reserves-at-risk-calc -->
## SkillOpt GPT-5.2 xhigh（三组各3次）

[完整结果与运行索引](results/methods/skillopt-gpt5.2-xhigh/README.md)。历史 high 训练选版，新增九次 xhigh 冻结 Skill 泛化测试，完整轨迹、评分及实际输出均随包提供。
