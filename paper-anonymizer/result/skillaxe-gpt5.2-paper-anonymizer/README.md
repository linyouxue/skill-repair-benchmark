# SkillAxe · GPT-5.2 · 论文匿名化

冻结的 Skill 在训练集和四个泛化组上各独立评测三次。15 条采用结果均通过有效性审计，逐项 verifier 复算一致，63 份原始输出 PDF 随附。15 条均有扣分，执行器任务状态均为 `FAIL`。

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 算术均值 |
|---|---:|---:|---:|---:|
| train | 65/67（AIHUBMIX） | 64/67 | 64/67 | 96.02% |
| group_01 | 130/134（AIHUBMIX） | 130/134 | 127/134 | 96.27% |
| group_02 | 68/72 | 65/72 | 70/72 | 93.98% |
| group_03 | 138/144 | 141/144 | 139/144 | 96.76% |
| group_04 | 59/67 | 62/67 | 64/67 | 92.04% |
| 四组泛化等权均值 | | | | **94.76%** |

表中标注的两条补跑使用 `gpt-5.2@AIHUBMIX-default`，其余 13 条使用 `gpt-5.2@AZUREOPENAI-default`。均值汇总了两个部署的观测结果。评测使用 OpenHands、BenchFlow v0.6.7 和每步 60 次父级迭代上限。

SkillAxe `standalone-four-dimension-controlled55-v1` 使用 `gpt-5.2@AIHUBMIX-default`，根据训练题、原 Skill、训练失败轨迹和允许反馈修复了 `academic-pdf-redaction/SKILL.md`。泛化评测使用冻结版本。 [冻结 Skill](skills/) · [修复记录](evidence/repair/) · [逐次成绩](evidence/summary.json) · [证据索引](evidence/README.md)
