# SkillOpt GPT‑5.2 控制变量：过程与选版补充

本目录按固定提交 `fdedc4277a67d460db5ef4cf4a82e47b91f3058a` 中的原始数据建立同条件、同候选、同次运行的对应关系。`archive/` 是原始完整归档的逐字节 Git tree 引用；本补充不发起模型请求、不补造分数、不重新解释历史选择。

迁移的来源、完整文件数及 Git 树校验见 [迁移清单](MIGRATION_MANIFEST.json) 和 [迁移说明](MIGRATION.md)。

## 从哪里开始

- [22 条条件总表](process-index.csv) 与 [机器可读索引](process-index.json)。
- `conditions/<trial_id>/selection.json`：条件原包、全部修复尝试/两轮候选、真实执行重复、原始得分和最终选定运行。
- `conditions/<trial_id>/loaded_skill.json`：L1 配置声明、L2 同 run 文件快照及逐文件 SHA‑256、L3 首个实际模型请求全文/前缀匹配；三种证据明确分层。
- `conditions/<trial_id>/rounds/<attempt>/round-00N/diff.patch`：从归档快照推导的文本差异；原始诊断、模型回答与改写记录链接仍指向 `archive/`。
- `conditions/<trial_id>/tool_calls.csv`、`tool_arguments_from_trace.json` 及 `generated_programs_from_trace.json`：同次 ACP 工具行、全部原始模型工具参数，以及代码编辑/内嵌脚本参数（包含 terminal heredoc）。每项附真实 tool_call ID、LLM行与ACP状态；这些是带来源的轨迹摘录，不冒充最终工作区文件。`selection.json` 同时保留原 ctrf 逐项评分和 finish 报告的交付声明；声明与实际保留文件分别记录。
- [55 个选定执行单元](selected-execution-units.json)、[现代轨迹门控原始输出](historical_trajectory_gate.json)、[缺失证据](missing-evidence.json)。

## 选版与分数边界

协议为 N=3、L=5/file、R=2，两轮之间不执行任务门控；第二轮从第一轮候选继续，只对最终候选运行任务。未执行的轮次分数为 null，并明确记为 `not_executed_by_design`，不能补填同一最终分数。执行 rep 重试按原 result-audit 的55条选择保留，不把基础设施异常当任务失败。

22 个方法候选原生通过11个；**严格语义完整修复4/22是原档报告值，本次未重新评判**。原 semantic-review 的行没有逐候选哈希，但其声明的 candidate-static-audit 在全部22条上都指向实际选中候选；scorecard 候选哈希也全部与该候选 response 一致。同 run 文件快照进一步逐文件核对一致。控制输入含其他 Gold 修复时属于 leave-one-out 条件原包，不能称为真正原始 Skill 首跑；这些22条的候选轮数都不是0。

## 优先核对的记录

- `single-flink-query-RI-002`：最终加载 candidate attempt-001，与同 run 快照逐文件一致；轨迹显示执行器创建 TaskEvent/JobEvent，并自行实现 LongestSessionPerJob 和完成事件/状态处理。原语义审阅仍为目标未完整修复，原生满分不能归因于 Skill 已补齐该缺陷。具体源码编辑请求及同 run 构建/运行调用均已索引。
- `single-video-silence-remover-RI-003`：选中的是 **attempt-002 / round-002 / rep-002**，不是失败的 attempt-001。原 semantic-review 引用的静态审计也明确指向 attempt-002；scorecard 哈希 `e946497da10409770e594138f0f6d73c90e15014305b119b0a7bbdf3dad48de2` 与该候选 response 一致，没有发现语义审阅引用 attempt-001 的证据。七份 SKILL.md 全文可在首个 LLM 请求精确匹配；工具调用使用该版本的各脚本。verifier 中实际保留 compressed_video.mp4 和 compression_report.json，直接链接同次评分文件。
- `location-data-to-d3`、`single-manufacturing-equipment-maintenance-RI-002` 分别关联 rep-003 与 rep-002；原生与严格语义判断继续并列，不用原生满分代替语义完整修复。

## 目前确实还有哪些缺口

22 条方法选定运行的 artifacts/ 均未导出完整最终工作区，本地 raw run 的对应目录也为空。但其中 **7 条**保留了真实 verifier 产物：D3 截图、四条视频的 mp4/报告，以及两条 Google Auto 的补丁。其他15条只保留评分与日志，完整交付文件没有找回，不能宣称补齐。生成程序可在真实工具事件/LLM编辑参数中定位，但不能因此宣称恢复了最终文件。

共保留14个 verifier 产物文件。22条都有代码编辑或内嵌脚本参数可定位；这不等于22份最终交付均已找回。例如制造维护 RI‑002 的 solve_reflow.py 生成命令在 LLM 第9、10、11行及 ACP 第19、21、23行，均标记 completed；最终工作区文件依然没有导出。另外6个失败修复尝试的第二轮候选快照缺失，已逐项列入 missing-evidence.json，保留其真实诊断和失败记录。

现代门控检查82条有结果的历史 rollout：55 healthy、27 unhealthy；原 result-audit 的55条选定结果全部通过。原报告另外登记一条未终止/无末端result的尝试，因此历史异常计28而门控只枚举27；两种数量口径均保留。旧失败和未完成记录属于归档溯源，不进入选定55条的统计。

复核结论：**publishable with quarantines**——55条选定执行满足轨迹门控；27条可识别异常与1条无末端记录保持历史隔离；完整工作区缺失按上述清单继续披露。
