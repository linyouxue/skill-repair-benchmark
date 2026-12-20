# 论文匿名化训练结果

## 原 Skill Baseline · GPT‑5.2

训练组三次得分为 136/155、132/155、135/155，合计 **403/465（86.67%）**。三次均交齐 PDF。使用新版评分器重评全部原稿件，选第 2 次 `paper-nb1217-train-r02-a01` 作为诊断样本。

[逐次成绩与轨迹](../evaluation/results/baseline/README.md) · [诊断材料](../diagnosis/README.md) · [原 Skill](../environment/skills/)

## SkillHone · GPT‑5.2

以 `paper-nb1217-train-r02-a01` 为诊断样本，修复端使用同次原稿及匿名稿的 PDF 证据。每轮评一次 train，逐轮沿用候选，满分早停，最多五轮。五轮得分依次为 145、143、121、144、126 / 155。按训练最高分冻结第 1 轮（**145/155，93.55%**），同分取最早轮。

93.55% 为选版时的单次训练得分。五轮训练评分沿用原始匿名稿离线补评。泛化组三次重复共九次，三组等权正确率为 **82.09%**，比原版 Skill 提高 5.25 个百分点。本次没有安排冻结后的额外训练组复测。

[选版记录](skillhone-gpt5.2/selection.json) · [冻结 Skill](skillhone-gpt5.2/skills/) · [逐次成绩与轨迹](../evaluation/results/methods/skillhone-gpt5.2/README.md)

旧版论文、题面和标注均有变化，旧版修复成绩与冻结 Skill 仅保留在 Git 历史中。
