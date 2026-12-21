# SkillHone 冻结 Skill

使用 [group_00 的公开诊断记录](../../diagnosis/README.md) 起步，由 Tatu GPT-5.2 xhigh 原生执行五轮 SkillHone 修复。每轮沿用上一轮候选，仅在训练组 `group_00` 联跑一次；训练满分 105/105 才早停，最多五轮。五轮训练均为 **84/105（80.00%）**，按“训练正确数最高、同分取最早轮”的规则冻结第 1 轮提交 `67b5ee1e3b287f2204778100628fb7d956087d0b` 的[完整 3 份 Skill](skills/)。

[选版记录](selection.json) · [文件清单](skill_manifest.json) · [修复依据与五轮记录](repair.md) · [五轮原始证据与候选快照](evidence/repair/README.md) · [冻结后的泛化测试](../../evaluation/results/methods/skillhone-gpt5.2/README.md)

## 训练组

| 次数 | 运行编号 | 正确数 / 总项 | 正确率 | 结束情况 |
|---:|---|---:|---:|---|
| 1 | [syzsh20-g00-rep01](evidence/train/run_01/run.json) | 84/105 | 80.00% | 提交 6 份文件；复用第 1 轮选版训练轨迹（仅计一次） |
| 2 | [syzsh20-g00-rep02](evidence/train/run_02/run.json) | 84/105 | 80.00% | 提交 6 份文件；冻结第 1 轮独立复跑 |
| 3 | [syzsh20-g00-rep03](evidence/train/run_03/run.json) | 83/105 | 79.05% | 提交 6 份文件；冻结第 1 轮独立复跑 |

第 1 次复用第 1 轮选版训练轨迹，只归档和计分一次；第 2、3 次为冻结版在训练组的独立复跑。三次均值为 **79.68%**，样本标准差为 **0.55 个百分点**。训练成绩不计入泛化均值。

## 修复证据与异常隔离

- 五轮修复保留完整候选 Skill 快照、逐轮 diff、诊断输入、修复记录、逐请求审计和原始 harness 会话事件（含 `request/header` 配置）：[repair 证据说明](evidence/repair/README.md)、[manifest](evidence/repair/manifest.json)、[连续性记录](evidence/repair/continuity.json)、[git bundle](evidence/repair/repair-repo.bundle)。全部修复请求审计均为 `gpt-5.2` / `xhigh`；原始上游 HTTP 请求/响应 body 未被 harness 留存，作为真实缺口如实说明。
- 两条原始异常尝试（原 `group_01` 第 2 次只预告下一步后结束、原 `group_03` 第 2 次输出纯文本工具调用后结束）已单独归档，保留原身份、轨迹、0 分原件、隔离原因与替换映射，不计入最终 12 次统计：[隔离证据](evidence/isolated_attempts/README.md)、[机读索引](evidence/isolated_attempts/index.json)。
- 五轮训练与冻结终评共 16 条独立原生 `results.jsonl`（训练第 1 轮即冻结版 `group_00` 第 1 次，只计一次）均已补齐并无损 XZ 压缩；12 次冻结终评 + 4 条未入选训练轮的 `results.jsonl.xz` 与原始轨迹、答案、官方评分一并保留。

## 冻结后的正式结果（相对修订 Baseline）

冻结版四组各三次联跑共 **12/12 次有效**。三个泛化组等权平均 **75.16%**；正式修订 Baseline 为 **72.61%**，平均增益 **+2.55 个百分点**。三组并计 **813/1089（74.66%）**，正式 Baseline 为 795/1089（73.00%），并计增益 **+1.65 个百分点**。

> 历史对照：2026-12-10 历史 Baseline 的等权分数 61.58%、SkillHone 历史结果 75.16% 与差值 +13.58 pp 仅保留作历史对照；正式增益以修订后的 [Baseline 索引](../../evaluation/results/joint/corrected-20261221/README.md) 重新计算。历史原件与旧 ID、0 分记录永久保留在 [joint 历史档案](../../evaluation/results/joint/README.md)。

[四组成绩对照](../../evaluation/results/README.md) · [逐次索引](../../evaluation/results/methods/skillhone-gpt5.2/runs.csv) · [轨迹核验表](../../evaluation/results/methods/skillhone-gpt5.2/audit.csv)
