# MMG2Skill 第 5 轮冻结 Skill

用 [group_00 的原始诊断轨迹](../../diagnosis/README.md)（`energy-flex-group-00-r02`，2,976/5,738）修复。原生 Analyzer 和 Refiner 每轮沿用新候选，仅在训练组评测，满分早停，最多五轮。按训练正确率最高、同分取最早轮选版。

| 修复轮次 | 第 1 轮 | 第 2 轮 | 第 3 轮 | 第 4 轮 | 第 5 轮 |
|---|---:|---:|---:|---:|---:|
| 命中数 / 评分项数 | 0/5,738 | 42/5,738 | 39/5,738 | 0/5,738 | **43/5,738** |
| 训练正确率 | 0.00% | 0.73% | 0.68% | 0.00% | **0.75%** |

第 5 轮最高，冻结本轮[全部 4 份 Skill 和原附件](skills/)。[选版记录](selection.json) · [文件清单](skill_manifest.json) · [修复依据和五轮轨迹](repair.md)

## 训练组

| 次数 | 运行编号 | 扩容前 | 扩容后 | 节点电价正确率 | 结束情况 |
|---:|---|---:|---:|---:|---|
| 1 | [emmg-train-r05](evidence/train/run_01/run.json) | 22/2,869 | 21/2,869 | 43/5,738（0.75%） | 提交报告 |
| 2 | [emmg-g00-r02-a02](evidence/train/run_02/run.json) | 0/2,869 | 0/2,869 | 0/5,738（0.00%） | 用满 60 步未提交 |
| 3 | [emmg-g00-r03-a03](evidence/train/run_03/run.json) | 2,869/2,869 | 2,869/2,869 | 5,738/5,738（100.00%） | 提交报告 |

第 1 次复用第 5 轮选版轨迹，只归档和计分一次。三次均值为 **33.58%**，样本标准差为 **57.52 个百分点**。训练成绩单独列出。

[各组对照](../../evaluation/results/README.md) · [逐次索引](../../evaluation/results/methods/mmg2skill-gpt5.2/runs.csv) · [泛化记录](../../evaluation/results/methods/mmg2skill-gpt5.2/README.md)
