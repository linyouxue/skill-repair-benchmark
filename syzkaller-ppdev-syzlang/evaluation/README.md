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
