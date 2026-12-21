# syzkaller 设备接口的五轮修复

## 诊断依据

使用 [group_00 的公开诊断材料](../../diagnosis/README.md)（实时时钟、USB 设备文件系统、光驱三份历史记录），由 Tatu GPT-5.2 xhigh 执行原生 SkillHone 修复。每轮沿用上一轮候选，仅在训练组 `group_00` 联跑一次，满分 105/105 才早停，最多五轮。五轮均未满分，按训练正确数最高、同分取最早轮冻结[第 1 轮的三份 Skill](skills/)。

[选版记录](selection.json) 列出逐轮提交、命中数、结束情况与完整包摘要；[文件清单](skill_manifest.json) 可用于核验冻结版；五轮完整原件与核验说明见 [evidence/repair/README.md](evidence/repair/README.md)。

## 各轮改动与训练成绩

| 轮次 | 主要改动 | 正确数 / 总项 | 正确率 | 结束情况 | 运行记录与修复证据 |
|---:|---|---:|---:|---|---|
| 1 | 重写三份 Skill，集中说明 syzlang 声明、ioctl 编解码与常量提取流程 | 84/105 | 80.00% | `end_turn`；提交六份文件 | [记录](evidence/train/run_01/run.json) · [证据](evidence/repair/round_01/) |
| 2 | 把架构顺序调整为 `amd64, 386`，并澄清 ioctl 方向与 C 原始参数类型 | 84/105 | 80.00% | `end_turn`；提交六份文件 | [记录](evidence/train/round_02/run.json) · [证据](evidence/repair/round_02/) |
| 3 | 同步提取脚本中的架构顺序，区分按值参数的 `int32` 与 `intptr` 建模 | 84/105 | 80.00% | `end_turn`；提交六份文件 | [记录](evidence/train/round_03/run.json) · [证据](evidence/repair/round_03/) |
| 4 | 调整多架构常量的逗号后空格，并补充 compat 32 位与按值参数易错点 | 84/105 | 80.00% | `end_turn`；提交六份文件；`structured_finish=false`（纯文本续答保护耗尽） | [记录](evidence/train/round_04/run.json) · [证据](evidence/repair/round_04/) |
| 5 | 恢复逗号后空格的常量格式，补充指针与 `unsigned long` 的说明 | 84/105 | 80.00% | `end_turn`；提交六份文件 | [记录](evidence/train/round_05/run.json) · [证据](evidence/repair/round_05/) |

五轮正确数相同，按最早轮规则冻结第 1 轮。第 4 轮模型以普通文本结束（`structured_finish=false`，纯文本续答保护耗尽），但已交齐六份答案并按官方评分器得 84/105；按同一规则保留为有效记录并注明。

冻结版的全部成绩不复用其余修复轮次。第 1 轮训练记录同时用作冻结版 `group_00` 第 1 次；未选中的第 2–5 轮记录只用于展示修复过程，其原生 `results.jsonl.xz` 均已归档。

## 五轮修复证据与模型/推理强度

| 轮次 | Git commit | 候选 Skill 包摘要 | 请求 | HTTP 响应 | 终态响应 | 原始证据 |
|---:|---|---|---:|---:|---:|---|
| 1 | `67b5ee1e3b287f2204778100628fb7d956087d0b` | `sha256:f20a22be4aa7922fd94f669f3794e012446c58746cc2c69de5c49110019abc54` | 60 | 60 | 60 | [manifest](evidence/repair/round_01/candidate_manifest.json) · [diff](evidence/repair/round_01/diff-from-previous.patch) · [audit](evidence/repair/round_01/request-audit.jsonl) · [session](evidence/repair/round_01/session-events.jsonl.xz) |
| 2 | `2f0f34291448741fb42969aa736d4d041b673a58` | `sha256:f787f85448cd6ba138df128f85062cdd502eaba38fa819ad3f84bcb4e94e5655` | 92 | 87 | 86 | [manifest](evidence/repair/round_02/candidate_manifest.json) · [diff](evidence/repair/round_02/diff-from-previous.patch) · [audit](evidence/repair/round_02/request-audit.jsonl) · [session](evidence/repair/round_02/session-events.jsonl.xz) |
| 3 | `5667e4c6191ee345806ad656e338d67c930de7a9` | `sha256:132ea2e108768b3aef472f90d76c922626fc0c8144332efc1ccac7050cabee8f` | 58 | 57 | 57 | [manifest](evidence/repair/round_03/candidate_manifest.json) · [diff](evidence/repair/round_03/diff-from-previous.patch) · [audit](evidence/repair/round_03/request-audit.jsonl) · [session](evidence/repair/round_03/session-events.jsonl.xz) |
| 4 | `ba1c9ef3c0f7702c37d5b1bcea687fc8f41cbd53` | `sha256:b12bcf9b623dc1236b38691ef73446648204130c8f82ff4f87c7b7fe08c4158b` | 110 | 106 | 105 | [manifest](evidence/repair/round_04/candidate_manifest.json) · [diff](evidence/repair/round_04/diff-from-previous.patch) · [audit](evidence/repair/round_04/request-audit.jsonl) · [session](evidence/repair/round_04/session-events.jsonl.xz) |
| 5 | `455069e6791b3999dc0b7af6c6dc5977a3dd535c` | `sha256:64e89b263179d23508cd7721c1490aa446b0803a0efa747b5862ffd1f6e65755` | 109 | 109 | 109 | [manifest](evidence/repair/round_05/candidate_manifest.json) · [diff](evidence/repair/round_05/diff-from-previous.patch) · [audit](evidence/repair/round_05/request-audit.jsonl) · [session](evidence/repair/round_05/session-events.jsonl.xz) |

- `round_01/`–`round_05/` 均包含完整三份 Skill 候选快照 `skills/`、逐文件哈希清单、与上一轮及种子的精确 diff、诊断输入 `input.json`、修复记录 `repair.json`、逐请求审计 `request-audit.jsonl` 和原始 harness 会话事件 `session-events.jsonl.xz`。
- 全部五轮请求审计条目均为 `gpt-5.2` / `xhigh`；每轮会话 `request/header` 的配置均为 `provider=tatu, model=gpt-5.2, maxTokens=16384, reasoningEffort=xhigh`。`repair-repo.bundle` 保留五轮原始 git 历史与分支，已通过 `git bundle verify`，round 2–5 的 seed commit 与上一轮 commit 线性连续。
- **真实缺口**：原始上游 HTTP 请求/响应 JSON body 未被 SkillHone 修复 harness 留存；已保留原始 harness 会话事件、逐请求审计元数据、输入、候选快照、提交与 diff，未伪造补写。
- 旧的两条异常尝试已在 [evidence/isolated_attempts/](evidence/isolated_attempts/README.md) 单独隔离并保留原身份、轨迹与 0 分原件，不进入正式统计。

## 冻结后的正式结果

冻结版在四组各独立联跑 3 次，其中训练组 `group_00` 三次为 84、84、83（均值 79.68%，样本标准差 0.55 个百分点）。三个泛化组等权平均 **75.16%**，正式修订 Baseline 为 72.61%，平均增益 **+2.55 个百分点**；三组并计 **813/1089（74.66%）**，正式 Baseline 为 795/1089（73.00%）。

历史 2026-12-10 原始 Baseline 等权 61.58%、SkillHone 历史 75.16%、差值 +13.58 pp 仅保留作历史对照；正式增益从修订后的原始分数重新计算，见 [corrected baseline](../../evaluation/results/joint/corrected-20261221/README.md)。[训练组汇总](README.md) · [逐次泛化结果](../../evaluation/results/methods/skillhone-gpt5.2/README.md)

## 证据核验

五轮训练与冻结版 12 次联合评测共 16 条独立原生 `results.jsonl`（训练第 1 轮即冻结版 `group_00` 第 1 次），均为 Tatu GPT-5.2 xhigh、OpenHands、每步最多 60 次父迭代和一次纯文本续答保护。冻结版 12 次的 635 次请求均显式指定 xhigh，623 次成功响应回显 xhigh；每次预载 3 份 Skill 正文，显式调用均为 0 次。每次运行保留实际提交答案、官方评分、执行器记录、ATIF、ACP 和完整 LLM 请求响应；LLM 轨迹与 `results.jsonl` 使用无损 XZ 压缩，并已移除私有服务地址与本地账户路径。

[逐次索引](../../evaluation/results/methods/skillhone-gpt5.2/runs.csv) · [轨迹核验表](../../evaluation/results/methods/skillhone-gpt5.2/audit.csv) · [汇总 JSON](../../evaluation/results/methods/skillhone-gpt5.2/summary.json)
