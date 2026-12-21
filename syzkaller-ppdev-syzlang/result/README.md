# 运行记录

group_00 整组用于修复。历史分设备基线为时钟 26/38、USB 设备文件系统 0/35、光驱 29/32，合计 55/105。[三设备训练材料](../diagnosis/README.md) · [历史泛化基线](../evaluation/results/README.md)

## SkillHone 冻结版（2026-12-21）

使用 group_00 公开诊断记录完成五轮原生 SkillHone 修复，每轮训练均为 84/105，按同分取最早轮冻结第 1 轮提交 `67b5ee1e3b287f2204778100628fb7d956087d0b` 的完整三份 Skill。冻结版四组各三次联跑共 12/12 次有效；三个泛化组等权平均 **75.16%**，正式修订 Baseline **72.61%**，正式平均增益 **+2.55 个百分点**；并计 **813/1089（74.66%）**。历史 2026-12-10 对照（Baseline 61.58%、SkillHone 75.16%、差值 +13.58 pp）继续保留作历史对照。

五轮候选 Skill 快照、逐轮 diff、诊断输入、修复记录、逐请求审计与原始 harness 会话事件见 [repair 证据](skillhone-gpt5.2/evidence/repair/README.md)；两条原始异常尝试的原身份、轨迹与 0 分原件见 [隔离档案](skillhone-gpt5.2/evidence/isolated_attempts/README.md)。

[冻结 Skill、选版记录与训练证据](skillhone-gpt5.2/README.md) · [五轮修复记录](skillhone-gpt5.2/repair.md) · [冻结后泛化测试](../evaluation/results/methods/skillhone-gpt5.2/README.md) · [正式修订 Baseline](../evaluation/results/joint/corrected-20261221/README.md)

SkillsBench 并口来源题的历史运行沿用代表运行归档，7 项检查通过 6 项，整题 reward 为 0。[来源题历史记录](https://github.com/linyouxue/skill-repair-benchmark/tree/92d3fe4822d3a420dd43594d121809d506ba9d3e/evaluation/results/GPT52-AllTasks-RepresentativeRuns-20260916/tasks/syzkaller-ppdev-syzlang)
