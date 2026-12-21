# 整组修复与泛化测试

每组是一道任务，三种设备共用一次作答机会。修复者使用 group_00 三种设备的材料修复一次，然后固定这份 Skill 评测 group_01、02、03。

| 组别 | 用途 | 设备 | 每设备接口数 | 整组分母 |
|---|---|---|---:|---:|
| group_00 | 修复 | rtc、usbfs、cdrom | 16 | 105 |
| group_01 | 同设备扩容 | rtc、usbfs、cdrom | 20 | 129 |
| group_02 | 同规模换设备 | floppy、video4linux、ptmx | 16 | 105 |
| group_03 | 换设备并扩容 | floppy、video4linux、ptmx | 20 | 129 |

从任务根目录运行 `python evaluation/prepare_task.py --split train --output <新目录>` 导出三份历史轨迹及题单，`repair` 是同义入口。把 split 换成某个组名可导出一份整组题单索引及三台设备的输入名单。`--device` 在分组导出时供查阅单设备历史题使用。

每次联跑使用独立会话，按三个设备的命中项之和除以整组分母。每组安排三次，四组共十二次。历史归档由独立设备会话产生，单列为对照。group_01 沿用 group_00 的 48 个接口，新增 12 个；group_02 和 group_03 也共享每设备前 16 个接口。[划分](splits.json) · [历史基线](results/baseline/review.md)

## 三设备联跑与整改后的正式索引

- 正式修订 Baseline：10 次历史有效原件 + 2 次替换异常早停槽位的重跑，泛化并计 **795/1089（73.00%）**、等权 **72.61%**。[正式修订索引](results/joint/corrected-20261221/README.md) · [替换映射](results/joint/corrected-20261221/replacements.json)
- 2026-12-10 历史原件（含旧 ID、0 分原件与两条异常记录）永久保留：[历史档案](results/joint/README.md) · [完整审计](results/joint/remediation/old_baseline_audit.json)
- SkillHone 冻结版：四组 12/12 次有效，三个泛化组等权 **75.16%**，正式修订 Baseline 72.61%，正式增益 **+2.55 个百分点**；历史对照 61.58% / 75.16% / +13.58 pp 保留。[SkillHone 测试](results/methods/skillhone-gpt5.2/README.md) · [五轮修复证据](../result/skillhone-gpt5.2/evidence/repair/README.md)
