# SkillHone 冻结 Skill

使用 [group_00 的公开诊断记录](../../diagnosis/README.md) 起步，由 Tatu GPT-5.2 xhigh 原生执行五轮 SkillHone 修复。每轮沿用上一轮候选，仅在训练组 `group_00` 联跑一次；训练满分 105/105 才早停，最多五轮。五轮训练均为 **84/105（80.00%）**，按“训练正确数最高、同分取最早轮”的规则冻结第 1 轮提交 `67b5ee1e3b287f2204778100628fb7d956087d0b` 的[完整 3 份 Skill](skills/)。

[选版记录](selection.json) · [文件清单](skill_manifest.json) · [修复依据与五轮记录](repair.md) · [冻结后的泛化测试](../../evaluation/results/methods/skillhone-gpt5.2/README.md)

## 训练组

| 次数 | 运行编号 | 正确数 / 总项 | 正确率 | 结束情况 |
|---:|---|---:|---:|---|
| 1 | [syzsh20-g00-rep01](evidence/train/run_01/run.json) | 84/105 | 80.00% | 提交 6 份文件；复用第 1 轮选版训练轨迹 |
| 2 | [syzsh20-g00-rep02](evidence/train/run_02/run.json) | 84/105 | 80.00% | 提交 6 份文件；独立复跑 |
| 3 | [syzsh20-g00-rep03](evidence/train/run_03/run.json) | 83/105 | 79.05% | 提交 6 份文件；独立复跑 |

第 1 次复用第 1 轮选版训练轨迹，属同一会话；训练成绩只计一次，不重复计入泛化均值。第 2、3 次为冻结版在训练组的独立复跑。三次均值为 **79.68%**，样本标准差为 **0.55 个百分点**。

[四组成绩对照](../../evaluation/results/README.md) · [逐次索引](../../evaluation/results/methods/skillhone-gpt5.2/runs.csv) · [轨迹核验表](../../evaluation/results/methods/skillhone-gpt5.2/audit.csv)
