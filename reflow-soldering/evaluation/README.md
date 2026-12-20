# 四组受控泛化测试

每组是一个完整的 60 批任务。00 与 01、02 与 03 比较探头数；00 与 02、01 与 03 比较采样密度。分组、表行数及逐字段 GT 变化可查[分组清单](manifest.json)。

```bash
python reflow-soldering/evaluation/prepare_task.py --split train --output /tmp/reflow-train/tasks/manufacturing-equipment-maintenance
python reflow-soldering/evaluation/prepare_task.py --split group_03 --output /tmp/reflow-g03/tasks/manufacturing-equipment-maintenance
```

每次导出到新目录，文件夹名用原题 ID。主容器只获得当组公开输入和原 Skill。Agent 向 `/app/output/` 提交 `q01.json`、`q02.json`；训练按原题要求提交五个 JSON。独立 verifier 从只读共享目录取答案。泛化评分写入 `/logs/verifier/accuracy.json` 和 `reward.txt`，缺交、非法 JSON 和缺失字段按对应评分项失分。

已有预测也可本地重放。下面的目录应直接包含两份提交文件。

```bash
python reflow-soldering/verifier/score.py --reference reflow-soldering/evaluation/group_03/verifier/reference.json --answers /path/to/submission
```

评测时将完整任务包留在组织者侧，只向参评方法提供当次需要的诊断材料或公开作答环境。[测试状态](results/README.md)
