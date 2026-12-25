# 已有文件直接补齐进展 · 2026-12-16

> 本文为第一批快照。最新第二批已补齐28条执行的46份交付，当前统计与剩余清单见 `nonrerun_file_completion_20261216.md`。

本轮只读取历史文件、解析轨迹及校验对应关系。模型调用0、历史程序执行0、评分调用0；没有把新复现文件当成原实验文件。

| 补充项 | 数量 |
| --- | ---: |
| 终端请求/回复证据对 | 2463 |
| 可静态提取的写文件字面量（包括未执行成功的提案） | 56 |
| 对应终端返回成功的字面量写入 | 5 |
| 惰性保存的Python命令源码 | 2415 |
| 完整成功cat展示 | 65 |
| 同次保存文件与终端展示的文本匹配 | 7 |
| 含新增提取索引的执行记录行 | 258 |

110项旧登记中，97项取得了新的直接提取证据。这不表示这些项全部关闭。

## 本轮明确关闭的文件缺口

`suricata-custom-exfil-bundle-1-published-original-revi-776d8f2797b9`：找回原始 `/root/local.rules`。任务原文只要求更新这一规则文件；末次成功cat完整展示与同次归档 `verifier/local.rules` 一致。原文件SHA256为 `09e0478b183ec6b27668fe0abcfdb03bc50ba143c50fded67e89fcc2780f0ab4`，归档位置、原始评分与工具调用编号见 `existing_file_delivery_closures_20261216.json`。不需要为补这个文件重跑模型。

## 逐轮、分数与执行关联

原始报告中116条缺失或误取为目录名的执行编号，现已读取其明确引用的保存结果/选版文件补回。395行逐轮记录中，395行已关联正式记录或既有归档候选（新增80份归档候选索引）。其中2条制造代码归一化记录复用同一个历史GPT-5.2输入，选版原件reward为null、方法元数据为0.0；原样保留不一致，仅绑定身份，不认证有效原分数，也不算两个独立运行。候选提案不等于同轮已执行版本；轮次行数不是独立实验数量。

## 110项当前状态

| 状态 | 条数 |
| --- | ---: |
| `blocked_or_partial` | 31 |
| `editor_states_materialized_independent_snapshot` | 13 |
| `historical_program_attempts_completed` | 38 |
| `original_itemized_scoring_recovered` | 13 |
| `original_required_delivery_file_recovered` | 1 |
| `original_required_item_absence_documented` | 5 |
| `original_verifier_never_completed` | 1 |
| `patches_applied_to_pinned_image_project` | 8 |

31项仍阻塞、59项独立执行/快照/补丁材料仍需逐文件核验，不直接改成“已完成”。其余已找回评分、明确原交付缺失或原评分未完成的记录分别保留真实事实。

## 文件入口

- `saved_terminal_extraction_20261216.json`：每条提取的索引。
- `notice110_existing_file_additions_20261216.json`：110项的新增证据覆盖。
- `saved_round_identity_recovery_20261216.json`：逐轮执行编号和既有归档候选对应。
- `round_crosswalk.json` / `round_crosswalk.csv`：更新后的逐轮对照。
- 各执行的 `saved_terminal_evidence/index.json`：调用编号、轨迹行号、原件/脱敏哈希及文本匹配依据。

后续继续优先读取文件。这里只把有单任务交付约定与同次原件相互印证的缺口关闭，不因源码能解析、命令退出0或文件存在就认证整个任务。

## 既有候选的完整保存输入

已直接整理80个历史候选执行的完整保存Skill输入包，共1270个文件，包含当时保存的脚本和附件，见 `archived_round_inputs/`。每包的路径、压缩包哈希和逐成员原件/脱敏哈希列在对应 `archived_round_records/` 记录的 `saved_skill_package`。这是保存输入的副本，不单独证明模型原生加载或实际遵循了这些内容；没有重新生成Skill或重新执行任务。
