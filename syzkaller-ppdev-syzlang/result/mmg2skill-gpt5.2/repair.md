# syzkaller 设备接口的五轮 MMG2Skill 修复

## 诊断依据

使用 [group_00 的公开诊断材料](../../diagnosis/README.md)，由 Tatu GPT-5.2 xhigh 原生执行 MMG2Skill Analyzer / Refiner 修复。每轮沿用上一轮候选，仅在训练组 `group_00` 联跑一次，满分 105/105 才早停，最多五轮；五轮均未满分，按训练正确数最高、同分取最早轮冻结[第 1 轮的三份 Skill](skills/)。

[选版记录](selection.json) 列出逐轮提交、命中数、结束情况与完整包摘要；[文件清单](skill_manifest.json) 可用于核验冻结版；五轮完整原件与核验说明见 [evidence/repair/README.md](evidence/repair/README.md)。

## 各轮改动与训练成绩

| 轮次 | 主要改动 | 正确数 / 总项 | 正确率 | 结束情况 | 运行记录与修复证据 |
|---:|---|---:|---:|---|---|
| 1 | 将三份 Skill 从冗长说明重写为短步骤指南（+46/-261），强调从 `question.json` 列出接口、用预计算架构表确定请求号、解析双架构常量，并逐设备产出 `.txt`/`.const` 后运行 `make descriptions` | 102/105 | 97.14% | 提交六份文件；`end_turn` | [记录](evidence/train/run_01/run.json) · [证据](evidence/repair/round_01/) |
| 2 | 补充原始数字宏 `#define` 与 `_IO*` 宏的区分；收紧构建循环的接口计数与完成前检查，并细化 ioctl 方向/类型说明 | 38/105 | 36.19% | 仅提交 rtc 两份文件；用满 60 步（`max_iterations`） | [记录](evidence/train/round_02/run.json) · [证据](evidence/repair/round_02/) |
| 3 | 常量提取改为从 `dev_<device>.txt` 的 `const[...]` 引用出发；构建循环要求先按题单生成 stub 再逐 ioctl 填实，删除不可靠路径提示 | 0/105 | 0.00% | 未提交任何文件；用满 60 步（`max_iterations`） | [记录](evidence/train/round_03/run.json) · [证据](evidence/repair/round_03/) |
| 4 | 调整常量查找顺序，优先使用预计算架构表、仅在缺失时回退 UAPI 宏计算；构建流程改为逐设备运行检查与验证 | 101/105 | 96.19% | 提交六份文件；`end_turn` | [记录](evidence/train/round_04/run.json) · [证据](evidence/repair/round_04/) |
| 5 | 常量检查不再依赖 `make`，改为检查 `const[...]` 引用覆盖并优先用本地 `syz-fmt`；构建循环强调重新核对被反馈不一致的 ioctl 声明并使用可用本地语法检查 | 0/105 | 0.00% | 未提交任何文件；用满 60 步（`max_iterations`） | [记录](evidence/train/round_05/run.json) · [证据](evidence/repair/round_05/) |

第 1 轮得分最高，冻结第 1 轮。第 2 轮仅提交 rtc 文件但仍按官方评分器得 38/105；第 3、5 轮预算耗尽未提交，均按协议保留为有效成绩并计入训练历史。

冻结版的全部成绩不复用其余修复轮次。第 1 轮训练记录同时用作冻结版 `group_00` 第 1 次；未选中的第 2–5 轮记录只用于展示修复过程，其原生 `results.jsonl.xz` 均已归档。

## 五轮修复证据与模型/推理强度

| 轮次 | 原生管线 | 基础包摘要 | 候选 Skill 包摘要 | Analyzer 请求 | Refiner 请求 | 原始证据 |
|---:|---|---|---|---:|---:|---|
| 1 | MMG2Skill Analyzer/Refiner | `sha256:6e275da53d800a7da5d2373e642cdbaa6cffcd3d8a8ff48ba6947af54626b734` | `sha256:fd7cedfb34e2f5ea2bc51a92db0c9b314d1644c31b9505019c77983894241310` | 5 | 1 | [manifest](evidence/repair/round_01/candidate_manifest.json) · [diff](evidence/repair/round_01/diff-from-previous.patch) · [audit](evidence/repair/round_01/request-audit.jsonl) · [session](evidence/repair/round_01/session-events.jsonl.xz) |
| 2 | MMG2Skill Analyzer/Refiner | `sha256:fd7cedfb34e2f5ea2bc51a92db0c9b314d1644c31b9505019c77983894241310` | `sha256:f7de23150cb7086f69197200bb5c98d1cc0fd86622c2aa0f4bb94743ff12b82e` | 4 | 1 | [manifest](evidence/repair/round_02/candidate_manifest.json) · [diff](evidence/repair/round_02/diff-from-previous.patch) · [audit](evidence/repair/round_02/request-audit.jsonl) · [session](evidence/repair/round_02/session-events.jsonl.xz) |
| 3 | MMG2Skill Analyzer/Refiner | `sha256:f7de23150cb7086f69197200bb5c98d1cc0fd86622c2aa0f4bb94743ff12b82e` | `sha256:b63902397dd6fd144f3038c06b2534a03bdf5b77b97e86b627c8fcd4ffde7497` | 4 | 1 | [manifest](evidence/repair/round_03/candidate_manifest.json) · [diff](evidence/repair/round_03/diff-from-previous.patch) · [audit](evidence/repair/round_03/request-audit.jsonl) · [session](evidence/repair/round_03/session-events.jsonl.xz) |
| 4 | MMG2Skill Analyzer/Refiner | `sha256:b63902397dd6fd144f3038c06b2534a03bdf5b77b97e86b627c8fcd4ffde7497` | `sha256:f5a4bc531a37cddb995fe6a7123be61e5b82fea3584027a3b3a3925ba3568a2f` | 4 | 1 | [manifest](evidence/repair/round_04/candidate_manifest.json) · [diff](evidence/repair/round_04/diff-from-previous.patch) · [audit](evidence/repair/round_04/request-audit.jsonl) · [session](evidence/repair/round_04/session-events.jsonl.xz) |
| 5 | MMG2Skill Analyzer/Refiner | `sha256:f5a4bc531a37cddb995fe6a7123be61e5b82fea3584027a3b3a3925ba3568a2f` | `sha256:39a25913d37a1446addcad615746981a4ce8572bd761937bb9226ac38d3fbe54` | 4 | 1 | [manifest](evidence/repair/round_05/candidate_manifest.json) · [diff](evidence/repair/round_05/diff-from-previous.patch) · [audit](evidence/repair/round_05/request-audit.jsonl) · [session](evidence/repair/round_05/session-events.jsonl.xz) |

- `round_01/`–`round_05/` 均包含完整三份 Skill 候选快照 `skills/`、逐文件哈希清单、与上一轮及种子的精确 diff、诊断输入 `input.json`、修复记录 `repair.json`、逐请求审计 `request-audit.jsonl` 和原始原生会话事件 `session-events.jsonl.xz`。
- 五轮共 26 次模型调用（Analyzer 21 次、Refiner 5 次）。全部请求审计条目均为 `gpt-5.2` / `xhigh`，`max_completion_tokens=128000`；所有响应模型为 `gpt-5.2-2025-12-11`、`finish_reason=stop`。
- 轮间连续性：第 1 轮基础包即原始 Skill 包 `sha256:6e275da53d800a7da5d2373e642cdbaa6cffcd3d8a8ff48ba6947af54626b734`；每轮基础包摘要等于上一轮候选包摘要，五轮候选快照均与 `candidate_manifest.json` 一致，详见 [continuity.json](evidence/repair/continuity.json)。MMG2Skill 原生管线不使用 git，因此不提供 git bundle。
- **真实缺口**：原生请求/响应 JSON body 已保留在 `session-events.jsonl.xz`，但底层 HTTP 状态行与响应头未留存；`request-audit.jsonl` 记录 `sent={"dispatched":true}` 与响应元数据，未伪造补写。

## 冻结后的正式结果

冻结版在四组各独立联跑 3 次，其中训练组 `group_00` 三次为 102、102、101（均值 96.83%，样本标准差 0.55 个百分点）。三个泛化组等权平均 **50.04%**，Baseline 为 72.61%，平均增益 **-22.57 pp**；三组并计 **557/1089（51.15%）**，Baseline 为 795/1089（73.00%）。[训练组汇总](README.md) · [逐次泛化结果](../../evaluation/results/methods/mmg2skill-gpt5.2/README.md)

## 证据核验

五轮训练与冻结版 12 次联合评测共 16 条独立原生 `results.jsonl`（训练第 1 轮即冻结版 `group_00` 第 1 次；训练证据目录另含 3 份冻结重复副本，共 19 个归档副本），均为 Tatu GPT-5.2 xhigh、OpenHands、每步最多 60 次父迭代。冻结版 12 次的 700 次请求均显式指定 xhigh，692 次成功响应按协议回显 xhigh；每次预载 3 份 Skill 正文，显式调用均为 0 次。每次运行保留实际提交答案、官方评分、执行器记录、ATIF、ACP 和完整 LLM 请求响应；LLM 轨迹与 `results.jsonl` 使用无损 XZ 压缩，并已移除私有服务地址与本地账户路径。

[逐次索引](../../evaluation/results/methods/mmg2skill-gpt5.2/runs.csv) · [轨迹核验表](../../evaluation/results/methods/mmg2skill-gpt5.2/audit.csv) · [汇总 JSON](../../evaluation/results/methods/mmg2skill-gpt5.2/summary.json)
