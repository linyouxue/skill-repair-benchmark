# 运行记录

group_00 整组用于修复。单设备原始基线为时钟 26/38、USB 设备文件系统 0/35、光驱 29/32，合计 55/105。[三设备训练材料](../diagnosis/README.md) · [Baseline 与评测结果](../evaluation/results/README.md)

## SkillHone 冻结版（2026-12-21）

使用 group_00 公开诊断记录完成五轮原生 SkillHone 修复，每轮训练均为 84/105，按同分取最早轮冻结第 1 轮提交 `67b5ee1e3b287f2204778100628fb7d956087d0b` 的完整三份 Skill。冻结版四组各三次联跑共 12/12 次有效；三个泛化组等权平均 **75.16%**，Baseline **72.61%**，平均增益 **+2.55 个百分点**；并计 **813/1089（74.66%）**。

五轮候选 Skill 快照、逐轮 diff、诊断输入、修复记录、逐请求审计与原始 harness 会话事件见 [repair 证据](skillhone-gpt5.2/evidence/repair/README.md)；两条原始异常尝试的原身份、轨迹与 0 分原件见 [隔离档案](skillhone-gpt5.2/evidence/isolated_attempts/README.md)。

[冻结 Skill、选版记录与训练证据](skillhone-gpt5.2/README.md) · [五轮修复记录](skillhone-gpt5.2/repair.md) · [冻结后泛化测试](../evaluation/results/methods/skillhone-gpt5.2/README.md) · [三设备联跑 Baseline](../evaluation/results/joint/README.md)

## MMG2Skill 冻结版（2026-12-21）

使用 group_00 公开诊断记录完成五轮原生 MMG2Skill Analyzer/Refiner 修复，训练正确数为 102、38、0、101、0 / 105，按最高分同分取最早轮冻结第 1 轮三份 Skill。冻结版四组各三次联跑共 12/12 次有效；三个泛化组等权平均 **50.04%**，Baseline **72.61%**，平均增益 **-22.57 个百分点**；并计 **557/1089（51.15%）**。

五轮候选 Skill 快照、逐轮 diff、诊断输入、修复记录、逐请求审计与原始原生会话事件见 [repair 证据](mmg2skill-gpt5.2/evidence/repair/README.md)。

[冻结 Skill、选版记录与训练证据](mmg2skill-gpt5.2/README.md) · [五轮修复记录](mmg2skill-gpt5.2/repair.md) · [冻结后泛化测试](../evaluation/results/methods/mmg2skill-gpt5.2/README.md)

## Manual R5 开发复测

用户指定冻结 R5，四组各三次联合运行，共 **12/12 次有效**。三个开发组等权均值 **99.12%**，Baseline 72.61%，差 **+26.51 个百分点**。三个开发组并计 **1079/1089（99.08%）**。开发组曾参与 Skill 调整和选版，结果按开发复测报告。 [Manual R5 记录](manual/README.md)

## WML 与 SkillTTA

[WML](../evaluation/results/methods/wml-gpt5.2/README.md) 与 [SkillTTA](../evaluation/results/methods/skilltta-gpt5.2/README.md) 各有 12/12 次有效评测。三个泛化组的平均正确率分别为 **94.97%** 和 **19.41%**，相对原始 Skill（72.61%）分别变化 **+22.36** 和 **−53.20** 个百分点。

SkillsBench 并口来源题的历史运行沿用代表运行归档，7 项检查通过 6 项，整题 reward 为 0。[来源题历史记录](https://github.com/linyouxue/skill-repair-benchmark/tree/92d3fe4822d3a420dd43594d121809d506ba9d3e/evaluation/results/GPT52-AllTasks-RepresentativeRuns-20260916/tasks/syzkaller-ppdev-syzlang)
