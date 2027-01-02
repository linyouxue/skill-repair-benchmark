# 论文匿名化 · SkillTTA 修复与选版

[冻结 Skill](skills/) 用于 12/12 次计分评测。泛化等权均值为 **83.33%**。

训练选版得分为第 1 轮 147/155、第 2 轮 153/155，采用第 2 轮。复用入选候选的首次训练结果。 [另一轮候选及训练轨迹](evidence/training/round-1/)仅用于选版。

[选版记录](selection.json) · [冻结文件哈希](skills-manifest.json) · [修复请求及响应](evidence/repair/calls/) · [早期尝试](evidence/repair/earlier-attempts.json) · [逐次评测及例外](../../evaluation/results/methods/skilltta-gpt5.2/README.md)

本次成功修复调用共 6 次。回执保留源请求和原始响应的 SHA-256。公开请求及解析后响应的 SHA-256 按脱敏副本计算。
