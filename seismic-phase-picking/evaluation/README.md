# 四组受控泛化测试

[WML](../result/wml-gpt5.2/skills/) [有效 15/15](results/methods/wml-gpt5.2/runs.json)，泛化均值 69.92%。[SkillTTA](../result/skilltta-gpt5.2/skills/) [有效 15/15](results/methods/skilltta-gpt5.2/runs.json)，泛化均值 70.33%。

每组 `inputs/data/` 存放 100 条三分量 NPZ 波形，`verifier/labels.csv` 存放 200 项人工 P、S 索引。组别、地区、采样率和去重范围见[分组表](../README.md#训练与泛化测试)。四组均使用 120 秒窗口。

```bash
python seismic-phase-picking/evaluation/prepare_task.py --split group_02 --output /tmp/seismic-g2/tasks/seismic-phase-picking
```

用 `--split train` 可导出原题训练组。冻结 Skill 后，为每个测试组使用独立导出目录和 rollout ID。Agent 从 `/root/data/` 读取波形，向 `/root/results.csv` 写 `file_name,phase,pick_idx` 三列。每个索引从零开始，按这一组波形中的采样点编号填写。正确率写入 `/logs/verifier/reward.txt`，逐项状态写入 `/logs/verifier/accuracy.json`。

测试标签的 `pick_idx` 始终使用 CEED 发布时的 100 Hz 采样网格。对 50 Hz 组，评分器把预测索引换算到同一时间基准再比较，因而保留人工标注的时间精度。

本机复算示例，以 50 Hz 的 `group_02` 为例。

```bash
python seismic-phase-picking/verifier/score_accuracy.py --labels seismic-phase-picking/evaluation/group_02/verifier/labels.csv --predictions /path/to/results.csv --sample-rate-hz 50
```
