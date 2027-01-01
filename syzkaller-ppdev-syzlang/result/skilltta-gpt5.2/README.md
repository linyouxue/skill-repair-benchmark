# SkillTTA · Linux 设备接口描述修复与选版

修复仅使用 `group_00` 的公开诊断材料。每版独立训练 3 次，按训练总正确数选版，同分取最早轮。入选版的训练成绩直接计入四组矩阵。SkillTTA 先合成指导并诊断，再连续修订两轮。训练得分依次为 54/315 和 45/315，冻结第 1 轮。第 2 轮的 3 次训练只用于选版。

四组各 3 次，共 **12/12 次有效**。三个泛化组等权平均正确率 **19.41%**，原始 Skill 为 72.61%，相差 **-53.20 个百分点**。0/3 个泛化组有所提升，按项目合并为 213/1089（19.56%）。

修复和评测使用 Tatu GPT-5.2 xhigh。修复请求使用 `gpt-5.2@AIHUBMIX-default`，生成上限为 128,000 token。评测使用 OpenHands，父迭代上限为 60 次，最多续答 3 次。各次预载 4 份 Skill 正文，显式调用均为 0。

[冻结 Skill](skills/) · [文件指纹](skill_manifest.json) · [选版记录](selection.json) · [修复请求与响应](evidence/repair/index.json) · [逐次评测](../../evaluation/results/methods/skilltta-gpt5.2/README.md)

[未入选候选的训练记录](evidence/training/round-2/runs.csv) · [第 2 轮 Skill](evidence/training/round-2/skills/)
