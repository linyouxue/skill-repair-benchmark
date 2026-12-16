# SkillHone 第 3 轮冻结 Skill

使用 [group_00 的 case_03 第 3 次基线轨迹](../../diagnosis/README.md)（`vf-g00-c03-r03-retry1`，8/21）诊断。以东京大学约 10 分钟的三道训练题验证每轮候选。修复最多 5 轮，满分早停，每轮继续使用新候选，最终按训练正确率最高、同分取最早轮选版。泛化成绩不参与选版。

| 修复轮次 | 第 1 轮 | 第 2 轮 | 第 3 轮 | 第 4 轮 | 第 5 轮 |
|---|---:|---:|---:|---:|---:|
| 训练成绩 | 6/23 | 4/23 | **13/26** | 14/35 | 10/23 |

冻结第 3 轮原生提交 `a9c97f6c00be4c9e7903c2cea6fd789b9ce4d68a` 的[全部 8 份 Skill](skills/)。[选版记录](selection.json)包含每轮分数和冻结包摘要。[修复依据与改动](repair.md)对照原始版本说明本轮改动。

## 训练组

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vh14-c01-r03](evidence/train/case_01/run_01/run.json) | 4 | 2 | 3 | 4/9（44.44%） |
| case_01 | 2 | [vhr3d15-g00-c01-r02-retry2](evidence/train/case_01/run_02/run.json) | 6 | 0 | 8 | 6/14（42.86%） |
| case_01 | 3 | [vhr3d15-g00-c01-r03-retry2](evidence/train/case_01/run_03/run.json) | 0 | 6 | 0 | 0/6（0.00%） |
| case_02 | 1 | [vh14-c02-r03](evidence/train/case_02/run_01/run.json) | 2 | 2 | 0 | 2/4（50.00%） |
| case_02 | 2 | [vhr3d15-g00-c02-r02-retry2](evidence/train/case_02/run_02/run.json) | 3 | 1 | 0 | 3/4（75.00%） |
| case_02 | 3 | [vhr3d15-g00-c02-r03-retry1](evidence/train/case_02/run_03/run.json)（停滞） | 3 | 1 | 0 | 3/4（75.00%） |
| case_03 | 1 | [vh14-c03-r03](evidence/train/case_03/run_01/run.json) | 7 | 4 | 2 | 7/13（53.85%） |
| case_03 | 2 | [vhr3d15-g00-c03-r02-retry1](evidence/train/case_03/run_02/run.json) | 7 | 4 | 11 | 7/22（31.82%） |
| case_03 | 3 | [vhr3d15-g00-c03-r03-retry2](evidence/train/case_03/run_03/run.json) | 7 | 4 | 3 | 7/14（50.00%） |

第 1 次复用第 3 轮的三条选版轨迹，其余两次独立复测。三次合计分别为 13/26、16/40、10/24，平均 **43.89%**。第 3 次 case_01 缺交，case_02 执行停滞，按实际评分记录。核验口径与[泛化组](../../evaluation/results/methods/skillhone-gpt5.2/README.md)一致。

[各组对照](../../evaluation/results/README.md) · [逐次索引](../../evaluation/results/methods/skillhone-gpt5.2/runs.csv)
