# 训练诊断与三组泛化测试

`group_00` 是训练组。诊断仅使用 cdrom 的一次归档运行。用 `prepare_task.py --split train --output <新目录>` 导出自包含的离线诊断包，`repair` 是同义入口。从导出目录的 `index.json` 开始查看。训练组各题的公开输入仍在 `group_00/inputs/`。

| 测试组（报告顺序） | 设备 | 每题接口数 | 三题合计分母 |
|---|---|---:|---:|
| group_01 | rtc、usbfs、cdrom | 20 | 129 |
| group_02 | floppy、video4linux、ptmx | 16 | 105 |
| group_03 | floppy、video4linux、ptmx | 20 | 129 |

每道设备题从对应组的 `inputs/` 取题单，评分时仅提供当前设备的私有 GT。设备题沿用分组和设备参数导出，每组单独使用一个目录。每组正确率按三题的命中项相加，再除以该组分母。group_01 在训练组 48 个接口的基础上新增 12 个；group_03 和 group_02 测试 B 套设备，两者之间也有重叠。[划分清单](splits.json) · [逐设备成绩](results/baseline/review.md)
