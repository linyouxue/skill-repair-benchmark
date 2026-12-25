# SkillAxe · 黄金储备风险 · GPT-5.2 AIHUBMIX xhigh

训练组和三个泛化组各独立评测三次。12 次评测均使用 gpt-5.2@AIHUBMIX-default、xhigh 和同一冻结 Skill。冻结 Skill 沿用先前使用 GPT-5.2 Azure 完成的修复。 [冻结 Skill](skills/) · [修复记录](evidence/repair/)

| 数据组 | 第 1 次 | 第 2 次 | 第 3 次 | 平均正确率 |
|---|---:|---:|---:|---:|
| train（A 组 2023） | [23/43](evidence/runs/train-r01/audit/review.json) | [23/43](evidence/runs/train-r02/audit/review.json) | [23/43](evidence/runs/train-r03/audit/review.json) | 53.49% |
| group_01（B 组 2023） | [23/43](evidence/runs/group_01-r01/audit/review.json) | [23/43](evidence/runs/group_01-r02/audit/review.json) | [24/43](evidence/runs/group_01-r03/audit/review.json) | 54.26% |
| group_02（A 组 2025） | [23/43](evidence/runs/group_02-r01/audit/review.json) | [23/43](evidence/runs/group_02-r02/audit/review.json) | [23/43](evidence/runs/group_02-r03/audit/review.json) | 53.49% |
| group_03（B 组 2025） | [23/43](evidence/runs/group_03-r01/audit/review.json) | [24/43](evidence/runs/group_03-r02/audit/review.json) | [23/43](evidence/runs/group_03-r03/audit/review.json) | 54.26% |

三个泛化组合计 **209/387（54.01%）**。含训练组合计 **278/516（53.88%）**。12 次均达到 60 次父级迭代上限，生成了可评分的原始工作簿，评分均与官方 verifier 的离线复算一致。 [逐次汇总](evidence/summary.json) · [原始工作簿和复算](evidence/runs/) · [尝试索引](evidence/attempts/)

轨迹和请求审计以 gzip 保存。凭据样式字符串和运行主机路径已脱敏。 [文件校验](evidence/SHA256SUMS)
