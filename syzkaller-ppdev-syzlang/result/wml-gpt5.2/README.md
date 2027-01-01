# WML · Linux 设备接口描述修复与选版

修复仅使用 `group_00` 的公开诊断材料。每版独立训练 3 次，按训练总正确数选版，同分取最早轮。入选版的训练成绩直接计入四组矩阵。WML 先诊断再修订，生成一版。第 1 轮训练共 186/315，保留唯一候选。

四组各 3 次，共 **12/12 次有效**。三个泛化组等权平均正确率 **94.97%**，原始 Skill 为 72.61%，相差 **+22.36 个百分点**。3/3 个泛化组有所提升，按项目合并为 1035/1089（95.04%）。

修复和评测使用 Tatu GPT-5.2 xhigh。修复请求使用 `gpt-5.2@AIHUBMIX-default`，生成上限为 128,000 token。评测使用 OpenHands，父迭代上限为 60 次，最多续答 1 次。各次预载 3 份 Skill 正文，显式调用均为 0。

[冻结 Skill](skills/) · [文件指纹](skill_manifest.json) · [选版记录](selection.json) · [修复请求与响应](evidence/repair/index.json) · [逐次评测](../../evaluation/results/methods/wml-gpt5.2/README.md)
