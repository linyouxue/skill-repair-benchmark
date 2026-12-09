# SkillTTA 论文匿名化 · GPT-5.2 AIHUBMIX

在训练组的两轮 SkillTTA 候选中按训练正确率选版。四个泛化组使用同一份冻结 Skill。

合成、诊断、两轮修复及采用的下游评测均使用 Tatu `gpt-5.2@AIHUBMIX-default` 和 `xhigh`。
修复请求因网关超时或模型生成截断多次重试。后续按文件提交模型生成的行号编辑，保留原始请求、响应及回执。
训练组选版首跑缺少网关配置证据并已归档。修正执行器路由后使用新 attempt，逐次核对网关记录。

选版结果为 `round-1`。

| 数据组 | 参考验收 | 第一次 | 第二次 | 第三次 | 平均 |
|---|---:|---:|---:|---:|---:|
| train | 67/67 | 65/67 | 67/67 | 65/67 | 98.01% |
| group_01 | 134/134 | 131/134 | 128/134 | 129/134 | 96.52% |
| group_02 | 72/72 | 71/72 | 71/72 | 72/72 | 99.07% |
| group_03 | 144/144 | 136/144 | 143/144 | 125/144 | 93.52% |
| group_04 | 67/67 | 67/67 | 67/67 | 67/67 | 100.00% |

四组泛化等权平均正确率为 **97.28%**。采纳 15 次评测，保留 18 次独立尝试。

Group 3 第 2 次的首个 attempt 用完轮次预算时未生成要求的 PDF，verifier 给出 0/144。保留首跑，采用相同配置的次个 attempt，官方复核为 143/144。15 次采纳结果中有 5 次触及轮次预算，均留下所需 PDF、已闭合的工具调用和一致的 verifier 重放成绩。Group 1 第 3 次结束前仍在检查脚本，Group 3 第 1 次结束前最后修改了脚本，评分对应当次实际生成的 PDF。采纳结果中记录了 21 次同请求重试成功。

历史原 Skill 轨迹来自官方诊断材料，使用 OpenRouter GPT-5.2。它用于诊断和 before 轨迹，未计入 15 次正式测量。

- [冻结 Skill](frozen-skills/) · [训练与修复记录](training/)
- [成绩汇总](summary.json) · [逐次结果](audit/progress.json) · [选版依据](audit/selection.json) · [参考验收](audit/environment/)
- [原始运行与匿名化 PDF](rollouts/) · [Markdown 轨迹索引](trajectory_timelines/trajectory_timeline_index.json)
- [校验清单](SHA256SUMS)
