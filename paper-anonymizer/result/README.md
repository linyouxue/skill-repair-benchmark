# 论文匿名化训练结果

[WML](wml-gpt5.2/skills/) [有效 12/12](../evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 81.44%。[SkillTTA](skilltta-gpt5.2/skills/) [有效 12/12](../evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 83.33%。

## 原 Skill Baseline · GPT‑5.2

训练组三次得分为 136/155、132/155、135/155，合计 **403/465（86.67%）**。三次均交齐 PDF。使用新版评分器重评全部原稿件，选第 2 次 `paper-nb1217-train-r02-a01` 作为诊断样本。

[逐次成绩与轨迹](../evaluation/results/baseline/README.md) · [诊断材料](../diagnosis/README.md) · [原 Skill](../environment/skills/)

## SkillHone · GPT‑5.2

以 `paper-nb1217-train-r02-a01` 为诊断样本，修复端使用同次原稿及匿名稿的 PDF 证据。每轮评一次 train，逐轮沿用候选，满分早停，最多五轮。五轮得分依次为 145、143、121、144、126 / 155。按训练最高分冻结第 1 轮（**145/155，93.55%**），同分取最早轮。

93.55% 为选版时的单次训练得分。五轮训练评分沿用原始匿名稿离线补评。泛化组三次重复共九次，三组等权正确率为 **82.09%**，比原版 Skill 提高 5.25 个百分点。冻结后另完成两次独立 train 评测，三次成绩为 145/155、145/155、149/155，均值 **94.41%**（样本标准差 1.49 个百分点）。

[选版记录](skillhone-gpt5.2/selection.json) · [冻结 Skill](skillhone-gpt5.2/skills/) · [逐次成绩与轨迹](../evaluation/results/methods/skillhone-gpt5.2/README.md)

## 人工修复 · GPT‑5.2

冻结人工第 1 版，三次独立训练均为 155/155（100.00%），三组泛化等权正确率为 **96.04%**。

[完整 Skill、修复说明和训练证据](manual/README.md) · [三组测试](../evaluation/results/manual/README.md)

## MMG2Skill · GPT‑5.2

五轮训练得分依次为 143、151、147、148、147 / 155，按训练最高分冻结第 2 轮（151/155，97.42%，选版成绩）。冻结后两次独立 train 复测与选版成绩合计 151/155、152/155、150/155，均值 **97.42%**（样本标准差 0.65 个百分点）。三组泛化等权正确率为 **83.70%**。

[完整 Skill、五轮修复和训练证据](mmg2skill-gpt5.2/README.md) · [三组测试](../evaluation/results/methods/mmg2skill-gpt5.2/README.md)

旧版论文、题面和标注均有变化，旧版修复成绩与冻结 Skill 仅保留在 Git 历史中。
