# SkillAxe · GPT-5.2 Azure · 论文匿名化

训练集和四个泛化组各使用 gpt-5.2@AZUREOPENAI-default 独立评测三次。15 条采用结果均通过有效性审计，verifier 复算均一致。执行器将 15 条均标为 FAIL，表中给出逐项评分。

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 算术均值 |
|---|---:|---:|---:|---:|
| train | 63/67 | 64/67 | 64/67 | 95.02% |
| group_01 | 101/134 | 130/134 | 127/134 | 89.05% |
| group_02 | 68/72 | 65/72 | 70/72 | 93.98% |
| group_03 | 138/144 | 141/144 | 139/144 | 96.76% |
| group_04 | 59/67 | 62/67 | 64/67 | 92.04% |
| 四组泛化等权均值 | | | | **92.96%** |

SkillAxe 使用 gpt-5.2@AIHUBMIX-default 修复训练 Skill。15 次正式评测均采用该冻结 Skill，使用 OpenHands、BenchFlow v0.6.7 和每步 60 次父级迭代上限。 [冻结 Skill](skills/) · [修复记录](evidence/repair/) · [逐次成绩](evidence/summary.json) · [证据索引](evidence/README.md)
