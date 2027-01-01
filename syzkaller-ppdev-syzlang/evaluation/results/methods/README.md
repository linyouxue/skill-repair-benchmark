# 评测方法

- [SkillHone GPT-5.2 xhigh](skillhone-gpt5.2/README.md)：冻结第 1 轮 Skill，四组各 3 次联合运行，共 12/12 次有效；三个泛化组等权平均正确率 **75.16%**（Baseline 72.61%，**+2.55 个百分点**；并计 813/1089，74.66%）。[冻结 Skill 与五轮训练](../../../result/skillhone-gpt5.2/README.md) · [五轮修复证据](../../../result/skillhone-gpt5.2/evidence/repair/README.md)
- [MMG2Skill GPT-5.2 xhigh](mmg2skill-gpt5.2/README.md)：冻结第 1 轮 Skill，四组各 3 次联合运行，共 12/12 次有效；三个泛化组等权平均正确率 **50.04%**（Baseline 72.61%，**-22.57 个百分点**；并计 557/1089，51.15%）。[冻结 Skill 与五轮训练](../../../result/mmg2skill-gpt5.2/README.md) · [五轮修复证据](../../../result/mmg2skill-gpt5.2/evidence/repair/README.md)
- [Manual R5 开发复测](manual/README.md)　用户指定冻结 R5，四组各三次联合运行，共 **12/12 次有效**。三个开发组等权均值 **99.12%**，Baseline 72.61%，差 **+26.51 个百分点**。三个开发组并计 **1079/1089（99.08%）**。开发组曾参与 Skill 调整和选版，结果按开发复测报告。
- [WML](wml-gpt5.2/README.md) 与 [SkillTTA](skilltta-gpt5.2/README.md) 各有 12/12 次有效评测。三个泛化组的平均正确率分别为 **94.97%** 和 **19.41%**，相对原始 Skill（72.61%）分别变化 **+22.36** 和 **−53.20** 个百分点。
