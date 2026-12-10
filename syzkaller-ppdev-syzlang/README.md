# Linux 设备接口描述

训练组为 `group_00`。指定诊断材料为光驱（cdrom）的一次真实运行，包含模型的公开消息、工具调用与观察。训练包只提供作答过程，评测结果单独存放。[训练轨迹](diagnosis/README.md) · [评测结果](evaluation/results/README.md)

| 数据组 | 用途 | 每题接口数 | 设备题数 | 官方 Skill 基线 |
|---|---|---:|---:|---:|
| group_00 | 训练与选版，选 cdrom 一条轨迹 | 16 | 3 | 55/105 |
| group_01 | A 套同设备扩容 | 20 | 3 | 113/129 |
| group_02 | B 套同规模换设备 | 16 | 3 | 99/105 |
| group_03 | B 套换设备并扩容 | 20 | 3 | 88/129 |

两套设备均评 amd64 和 386。A 套为实时时钟、USB 设备文件系统和光驱，B 套为软驱、视频采集和伪终端。group_01 在训练组的 48 个接口之外新增 12 个接口。group_02 与 group_03 共享 B 套设备，每题前 16 个接口相同。

## 数据与评分

[诊断索引](diagnosis/index.json)给出所选运行的题面、轨迹正文摘录和文件清单。[划分清单](evaluation/splits.json)固定训练组、诊断样本及测试顺序。[导出说明](evaluation/README.md)区分单条离线诊断材料与设备题。[来源说明](source/README.md)记录 Linux 资料和上游参考值。`task.md`、`environment/` 和根目录 `verifier/` 保存 SkillsBench 并口来源题及其历史环境说明。

每个接口的参数方向和类型同时正确得 1 项。两架构编号相同，均答对得 1 项；编号不同，每个架构各计 1 项。缺交保留整题分母。三个测试组合计 300/363（82.64%）。同规模跨设备比较看 group_02。[评分复验](evaluation/results/verifier_checks.json)
