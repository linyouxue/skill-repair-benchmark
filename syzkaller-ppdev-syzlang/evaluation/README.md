# 整组修复与泛化测试

每组是一道任务，三种设备共用一次作答机会。修复者使用 group_00 三种设备的材料修复一次，然后固定这份 Skill 评测 group_01、02、03。

| 组别 | 用途 | 设备 | 每设备接口数 | 整组分母 |
|---|---|---|---:|---:|
| group_00 | 修复 | rtc、usbfs、cdrom | 16 | 105 |
| group_01 | 同设备扩容 | rtc、usbfs、cdrom | 20 | 129 |
| group_02 | 同规模换设备 | floppy、video4linux、ptmx | 16 | 105 |
| group_03 | 换设备并扩容 | floppy、video4linux、ptmx | 20 | 129 |

从任务根目录运行 `python evaluation/prepare_task.py --split train --output <新目录>` 导出三份设备轨迹及题单，`repair` 是同义入口。把 split 换成某个组名可导出一份整组题单索引及三台设备的输入名单。`--device` 在分组导出时供查阅单设备题使用。

每次联跑使用独立会话，按三个设备的命中项之和除以整组分母。每组安排三次，四组共十二次。单设备原始基线由独立设备会话产生，单独列示。group_01 沿用 group_00 的 48 个接口，新增 12 个；group_02 和 group_03 也共享每设备前 16 个接口。[划分](splits.json) · [三设备联跑 Baseline](results/joint/README.md)

## 三设备联跑与修复方法索引

- 三设备联跑 Baseline：四组各三次共 12/12 次有效运行，泛化并计 **795/1089（73.00%）**、等权 **72.61%**。[Baseline 索引](results/joint/README.md) · [逐次索引](results/joint/runs.csv)
- SkillHone 冻结版：四组 12/12 次有效，三个泛化组等权 **75.16%**，Baseline 72.61%，平均增益 **+2.55 个百分点**；三组并计 **813/1089（74.66%）**。[SkillHone 测试](results/methods/skillhone-gpt5.2/README.md) · [五轮修复证据](../result/skillhone-gpt5.2/evidence/repair/README.md)
- MMG2Skill 冻结版：四组 12/12 次有效，三个泛化组等权 **38.93%**，Baseline 72.61%，平均增益 **-33.68 个百分点**；三组并计 **452/1089（41.51%）**。[MMG2Skill 测试](results/methods/mmg2skill-gpt5.2/README.md) · [五轮修复证据](../result/mmg2skill-gpt5.2/evidence/repair/README.md)
