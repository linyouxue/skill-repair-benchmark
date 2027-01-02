# 三组受控泛化测试

[WML](../result/wml-gpt5.2/skills/) [有效 40/40](results/methods/wml-gpt5.2/runs.json)，泛化均值 89.37%。[SkillTTA](../result/skilltta-gpt5.2/skills/) [有效 40/40](results/methods/skilltta-gpt5.2/runs.json)，泛化均值 96.51%。

冻结 Skill 后，每组独立运行 10 题。`group_01` 只换需求时段，`group_02` 只换地区站网，`group_03` 同时换两者。每组的 `inputs/case_01/` 至 `inputs/case_10/` 存题目输入，`verifier/reference.json` 存评分端使用的逐题 GT。

根目录可以直接运行纽约上午的训练题 `case_07`。导出其余训练题时指定题号，省略训练题号时默认使用 `case_07`。

```bash
python bike-rebalance/evaluation/prepare_task.py --split train --case case_07 --output /tmp/bike-train/tasks/bike-rebalance
python bike-rebalance/evaluation/prepare_task.py --split group_02 --case case_01 --output /tmp/bike-g02-c01/tasks/bike-rebalance
```

作答环境仅包含当题输入和官方 Skill，评分参考单独放在导出的 `verifier/`。每题使用独立的 `tasks_root` 和 rollout ID。评分器读取 `/root/report.json`，在 `/logs/verifier/` 写入 `accuracy.json` 和 `reward.txt`。

收齐后，将每组的提交分别放到 `answers/case_01/report.json` 至 `answers/case_10/report.json` 再汇总。每组满分 210 项，缺交一题计 0/21。三个测试组合计 630 项，训练组 210 项单列。[官方 Skill 的逐组成绩](results/README.md)

```bash
python bike-rebalance/verifier/score.py --group bike-rebalance/evaluation/group_02 --answers answers
```
