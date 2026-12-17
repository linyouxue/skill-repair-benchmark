# 论文匿名化训练结果

## 原 Skill Baseline · GPT‑5.2

训练组三次得分为 232/247、191/247、217/247，合计 **640/741（86.37%）**。第 3 次覆盖 25 个重复失分项中的 24 个，选作修复输入。三次成绩均计入基线。

[逐次成绩与轨迹](../evaluation/results/baseline/README.md) · [诊断材料](../diagnosis/README.md) · [原 Skill](../environment/skills/)

## SkillHone · GPT‑5.2

以 `paper-sem1213-train-r03-a02` 为诊断样本，适配器向修复模型提供同次运行的原稿和匿名稿。逐轮沿用上一轮候选，每轮评一次 train，满分早停。五轮依次为 193、0、201、240、216 项，分母均为 247。按最高训练分冻结第 4 轮（240/247），泛化成绩未参与选版。

train 第 1 次复用第 4 轮的 240/247，后两次分别为 83/247 和 224/247。三次均正常计分，合计 **547/741（73.82%）**，较原 Skill 低 12.55 个百分点。四组泛化均值为 **83.47%**。

[选版记录与运行编号](skillhone-gpt5.2/selection.json) · [冻结 Skill](skillhone-gpt5.2/skills/) · [逐次成绩与轨迹](../evaluation/results/methods/skillhone-gpt5.2/README.md)

旧版论文、题面和标注均有变化，旧版修复成绩与冻结 Skill 仅保留在 Git 历史中。
