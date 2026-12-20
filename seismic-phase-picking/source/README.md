# 地震波形和人工标注来源

训练组沿用 SkillsBench 原题提交 `b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af`。四个测试组来自 CEED 的 2024 年 NCEDC 和 SCEDC 数据，固定发布版本 `3676395a1aea2ba454c44af00e11704cdc557564`。[SkillsBench 原题](https://github.com/benchflow-ai/skillsbench/tree/b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af/tasks/seismic-phase-picking) · [CEED 数据集](https://huggingface.co/datasets/AI4EPS/CEED/tree/3676395a1aea2ba454c44af00e11704cdc557564)

两个档案各选 200 个地震事件，每个事件取一条三分量齐全的台站波形，台站距离为 5–80 km、信噪比至少 3、记录覆盖率至少 99%。先按事件 ID 核对档案内重复，再按发震时间差不超过 60 秒且震中距离不超过 30 km 排除跨档案疑似重复。四组联合匹配台站距离和信噪比分层。

各组截取前 120 秒。北加州和南加州的第一批以 100 Hz 导出，第二批以抗混叠滤波后 50 Hz 导出。波形数值统一从 µm/s 换为 m/s。两种采样率都以 CEED 标为 `manual` 的 P、S 到时为参考，原始索引和 UTC 时间保存在追溯表中。[分组、版本与源分片摘要](snapshot.json) · [逐条记录](provenance.csv)

波形和标注的上游出处为 [Zhu 等，California Earthquake Dataset for Machine Learning and Cloud Computing](https://arxiv.org/abs/2502.11500)、[Northern California Earthquake Data Center](https://doi.org/10.7932/NCEDC) 和 [Southern California Earthquake Data Center](https://doi.org/10.7909/C3WD3xH1)。CEED 发布页面标注 MIT 许可。

在任务包根目录可用 `python tools/check_groups.py` 复核固定分组和评分器。重新构建需 NumPy、SciPy、PyArrow 和 huggingface_hub。

```bash
python tools/build_groups.py --cache /path/to/ceed-cache --training . --output evaluation
```
