# Linux 设备接口描述

每组是一道完整任务，包含三种设备。修复使用 `group_00` 的实时时钟、USB 设备文件系统和光驱三份作答记录，合起来诊断一次。修复后固定同一份 Skill，依次评测三个泛化组。[整组修复材料](diagnosis/README.md) · [评测结果](evaluation/results/README.md)

| 数据组 | 用途 | 每设备接口数 | 每次任务的设备数 | 单设备原始基线合计 |
|---|---|---:|---:|---:|
| group_00 | 整组用于修复 | 16 | 3 | 55/105 |
| group_01 | A 套同设备扩容 | 20 | 3 | 113/129 |
| group_02 | B 套同规模换设备 | 16 | 3 | 99/105 |
| group_03 | B 套换设备并扩容 | 20 | 3 | 88/129 |

两套设备均评 amd64 和 386。A 套为实时时钟、USB 设备文件系统和光驱，B 套为软驱、视频采集和伪终端。group_01 在训练组的 48 个接口之外新增 12 个接口。group_02 与 group_03 共享 B 套设备，每题前 16 个接口相同。

## 三设备联跑 Baseline

四组各三次独立联跑，共 **12/12 次有效运行**。三次正确数为：`group_00` 84、104、104（92.70%）；`group_01` 128、108、125（93.28%）；`group_02` 105、0、105（66.67%）；`group_03` 95、0、129（57.88%）。泛化合计 **795/1089（73.00%）**，等权 **72.61%**。`group_02` 第 2 次与 `group_03` 第 2 次为正常预算耗尽的缺交零分，按规则保留并计入分母。详见 [三设备联跑 Baseline](evaluation/results/joint/README.md)、[逐次索引](evaluation/results/joint/runs.csv) 与 [汇总](evaluation/results/joint/summary.json)。

## SkillHone 冻结版（2026-12-21）

五轮原生修复训练均为 84/105，冻结最早第 1 轮提交。冻结版四组各三次联跑共 **12/12 次有效**；三个泛化组等权平均 **75.16%**，Baseline 为 **72.61%**，平均增益 **+2.55 个百分点**；三组并计 **813/1089（74.66%）**，Baseline 为 795/1089（73.00%）。详见 [SkillHone 冻结版](result/skillhone-gpt5.2/README.md)、[五轮修复证据](result/skillhone-gpt5.2/evidence/repair/README.md)、[泛化测试](evaluation/results/methods/skillhone-gpt5.2/README.md) 与 [异常隔离档案](result/skillhone-gpt5.2/evidence/isolated_attempts/README.md)。

## MMG2Skill 冻结版（2026-12-21）

五轮原生 MMG2Skill Analyzer/Refiner 修复训练正确数为 102、38、0、101、0 / 105，冻结最早第 1 轮提交。冻结版四组各三次联跑共 **12/12 次有效**；三个泛化组等权平均 **50.04%**，Baseline 为 **72.61%**，平均增益 **-22.57 个百分点**；三组并计 **557/1089（51.15%）**，Baseline 为 795/1089（73.00%）；提高的组为 `group_03`（1/3）。详见 [MMG2Skill 冻结版](result/mmg2skill-gpt5.2/README.md)、[五轮修复证据](result/mmg2skill-gpt5.2/evidence/repair/README.md) 与 [泛化测试](evaluation/results/methods/mmg2skill-gpt5.2/README.md)。

## Manual R5 开发复测

用户指定冻结 R5，四组各三次联合运行，共 **12/12 次有效**。三个开发组等权均值 **99.12%**，Baseline 72.61%，差 **+26.51 个百分点**。三个开发组并计 **1079/1089（99.08%）**。开发组曾参与 Skill 调整和选版，结果按开发复测报告。 [Manual R5 记录](evaluation/results/methods/manual/README.md)

## WML 与 SkillTTA

[WML](evaluation/results/methods/wml-gpt5.2/README.md) 与 [SkillTTA](evaluation/results/methods/skilltta-gpt5.2/README.md) 各有 12/12 次有效评测。三个泛化组的平均正确率分别为 **94.97%** 和 **19.41%**，相对原始 Skill（72.61%）分别变化 **+22.36** 和 **−53.20** 个百分点。

## 数据与评分

[诊断索引](diagnosis/index.json)列出三种设备各自的题面、轨迹正文摘录和交付清单。[划分清单](evaluation/splits.json)固定训练组、三条修复记录及测试顺序。[导出说明](evaluation/README.md)给出整组修复材料和整组题单的入口。[来源说明](source/README.md)记录 Linux 资料和上游参考值。`task.md`、`environment/` 和根目录 `verifier/` 保存 SkillsBench 并口来源题及其环境说明。

每个接口的参数方向和类型同时正确得 1 项。两架构编号相同，均答对得 1 项；编号不同，每个架构各计 1 项。缺交保留整题分母。单设备原始基线在三个测试组上合计 300/363（82.64%）。新实验每组独立联跑三次，每次在一个会话内完成三种设备并给出一次整组成绩。同规模跨设备比较看 group_02。[评分复验](evaluation/results/verifier_checks.json)
