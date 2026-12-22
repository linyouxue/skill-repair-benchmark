# MMG2Skill 冻结 Skill

使用 [group_00 的公开诊断记录](../../diagnosis/README.md) 起步，由 Tatu GPT-5.2 xhigh 原生执行五轮 MMG2Skill（Analyzer / Refiner）修复。每轮沿用上一轮候选，仅在训练组 `group_00` 联跑一次并立即生成下一轮候选；满分 105/105 才早停，最多五轮。五轮训练正确数为 **102、38、0、101、0 / 105**，按“训练正确数最高、同分取最早轮”的规则冻结第 1 轮 `sha256:fd7cedfb34e2f5ea2bc51a92db0c9b314d1644c31b9505019c77983894241310` 的[完整 3 份 Skill](skills/)。

[选版记录](selection.json) · [文件清单](skill_manifest.json) · [修复依据与五轮记录](repair.md) · [五轮原始证据与候选快照](evidence/repair/README.md) · [冻结后的泛化测试](../../evaluation/results/methods/mmg2skill-gpt5.2/README.md)

## 训练组

| 次数 | 运行编号 | 正确数 / 总项 | 正确率 | 结束情况 |
|---:|---|---:|---:|---|
| 1 | [syzmm21-g00-rep01](evidence/train/run_01/run.json) | 102/105 | 97.14% | 提交 6 份文件；复用第 1 轮选版训练轨迹（仅计一次） |
| 2 | [syzmm21-g00-rep02](evidence/train/run_02/run.json) | 102/105 | 97.14% | 提交 6 份文件；冻结第 1 轮独立复跑 |
| 3 | [syzmm21-g00-rep03](evidence/train/run_03/run.json) | 101/105 | 96.19% | 提交 6 份文件；冻结第 1 轮独立复跑 |

第 1 次复用第 1 轮选版训练轨迹，只归档和计分一次；第 2、3 次为冻结版在训练组的独立复跑。三次均值为 **96.83%**，样本标准差为 **0.55 个百分点**。训练成绩不计入泛化均值。

## 修复证据

- 五轮修复保留完整候选 Skill 快照、逐轮 diff、诊断输入、修复记录、逐请求审计和原始原生会话事件（含完整请求/响应 JSON body）：[repair 证据说明](evidence/repair/README.md)、[manifest](evidence/repair/manifest.json)、[连续性记录](evidence/repair/continuity.json)。全部修复请求审计均为 `gpt-5.2` / `xhigh` / 128000 输出上限，响应模型为 `gpt-5.2-2025-12-11`、`finish_reason=stop`。MMG2Skill 原生管线不基于 git，因此无 git bundle；轮间连续性由哈希链、候选快照与 diff 证明。原始 HTTP 传输状态行/响应头未留存，作为真实缺口如实说明。
- 五轮训练与冻结终评共 16 条独立原生 `results.jsonl`（训练第 1 轮即冻结版 `group_00` 第 1 次，只计一次）均已补齐并无损 XZ 压缩；12 次冻结终评 + 4 条未入选训练轮的 `results.jsonl.xz` 与原始轨迹、答案、官方评分一并保留。训练证据目录另含 3 份冻结重复副本，共 19 个归档副本。
- 三个原异常早停槽位已按新 attempt 重跑并直接替换，未保留旧异常轨迹；12 次冻结终评均为各槽位有效结果，缺交零分属于 `execution_ok=true` 的正常成绩。

## 冻结后的正式结果

冻结版四组各三次联跑共 **12/12 次有效**。三个泛化组等权平均 **50.04%**；Baseline 为 **72.61%**，平均增益 **-22.57 pp**。三组并计 **557/1089（51.15%）**，Baseline 为 795/1089（73.00%），并计增益 **-21.85 pp**；提高的组为 group_03（1/3）。

[四组成绩对照](../../evaluation/results/README.md) · [Baseline](../../evaluation/results/joint/README.md) · [逐次索引](../../evaluation/results/methods/mmg2skill-gpt5.2/runs.csv) · [轨迹核验表](../../evaluation/results/methods/mmg2skill-gpt5.2/audit.csv)
