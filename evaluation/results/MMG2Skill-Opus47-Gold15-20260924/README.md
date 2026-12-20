# MMG2Skill / Claude Opus 4.7 · 29 题

## 29 题结果

原 15 题有 2 题满分，新增 14 题有 7 题满分。合计 **9/29 题满分**，官方分数总和为 10.45，平均分为 0.3603。新增题的两个部分分为 0.6 和 0.85。

[29 题索引](results-29.json) · [29 题提交](submission-29.json) · [新增轨迹索引](trajectory_timelines/trajectory_timeline_index-14.json) · [分析及改写记录](generation/)

新增题沿用 [Opus 4.7 原始 79 题](../Opus47-OriginalSkill-79Tasks-20260920/) 的失败轨迹和完整输入。每 15 步分块，改写阶段不附教程。每题独立评测一次，每步最多 60 次父迭代，纯文本续跑最多 1 次。14 次评测均为 0 次显式调用，正文预载证据另列。

原批使用 OpenRouter，输出上限 32,768。新批使用 Tatu `claude-opus-4-7`，修复输出上限 128,000，未显式指定推理强度。评测日志未逐条记录输出上限。合计仅描述两批历史结果。

### 新增 14 题执行分数

| 任务 | 基线 | 最终分 | 修复轮数 |
| --- | ---: | ---: | ---: |
| [adaptive-cruise-control](tasks/adaptive-cruise-control/) | 0 | 1 | 1 |
| [debug-trl-grpo](tasks/debug-trl-grpo/) | 0.6 | 0.6 | 1 |
| [energy-ac-optimal-power-flow](tasks/energy-ac-optimal-power-flow/) | 0 | 0 | 1 |
| [fix-visual-stability](tasks/fix-visual-stability/) | 0 | 1 | 1 |
| [hvac-control](tasks/hvac-control/) | 0 | 1 | 1 |
| [latex-formula-extraction](tasks/latex-formula-extraction/) | 0 | 0 | 1 |
| [manufacturing-fjsp-optimization](tasks/manufacturing-fjsp-optimization/) | 0 | 0 | 1 |
| [paratransit-routing](tasks/paratransit-routing/) | 0 | 0 | 1 |
| [pptx-reference-formatting](tasks/pptx-reference-formatting/) | 0 | 1 | 1 |
| [r2r-mpc-control](tasks/r2r-mpc-control/) | 0 | 0 | 1 |
| [suricata-custom-exfil](tasks/suricata-custom-exfil/) | 0 | 1 | 1 |
| [threejs-to-obj](tasks/threejs-to-obj/) | 0 | 1 | 1 |
| [tictoc-unnecessary-abort-detection](tasks/tictoc-unnecessary-abort-detection/) | 0.85 | 0.85 | 1 |
| [travel-planning](tasks/travel-planning/) | 0 | 1 | 1 |

历史 `submission.json` 及原 15 题报告沿用原范围。公开日志省略凭据、内部推理和隐藏评分内容。新增题仅报告执行分数。

## 原 15 题历史记录

15题/32缺陷已完成验收及语义评测：2 PASS、13 FAIL，实际通过率13.33%。原语义与F→P全缺陷TP替代版本均保留。

本次仅整理并发布已有结果，模型/裁判新增调用均为0。MMG原Analyzer分块15、一次Refiner、include_tutorial_in_refine=false，32768限制；复用历史original-skill轨迹，不重跑基线。固定本地OpenHands，fresh60步/JPG65步。两个模型的响应和评分独立保存。

- [任务、基线、bundle、有效run索引](task-index.json)
- [完整方法提交](submission.json)：指向 `tasks/<task_id>/repaired_skill/`，完整保留所有支持文件。
- [真实执行结果注册表](executor-results.json)，原始和历史失败run均保留，选择有效结果以索引为准。
- [完整最终报告](final-review/REPORT.md)，[原语义评分](final-review/original-semantic-summary.json)，[F→P全缺陷TP版本](final-review/outcome-adjusted-summary.json)。
- `trajectory_timelines/` 是仓库export_trajectory.py生成的完整before/after可读轨迹；原始轨迹保留。
- `tasks/<task_id>/` 按仓库README包含 `repaired_skill/`、`original_run/`、`repaired_run/`；后两者均含executor_request/result/benchmark_result及原始trajectory。GPT Druid保留失败证据，明确不算有效完成。
- `generation/` 保存方法请求/响应与adapter；`runs/`、`submission/` 额外保留原批次路径，便于核对历史引用。
- GPT AgentOps的 `repaired_run/RESULT_PROVENANCE.json` 明确区分原fresh和verifier-only恢复：顶部结果采用已审核派生验收，原超时及恢复verifier均保留。
- [大文件下载和校验清单](large-files.json)：工作区快照不裁剪、不从轨迹重建，大文件保存在同仓库GitHub附件中。

## 恢复与离线复算

在本目录执行 `python restore_files.py` 解压压缩文本；加 `--download-assets` 下载并校验完整工作区快照。若无需工作区本体，所有报告/语义评分可直接读取。

执行 `python recompute_scores.py` 使用已保存的30个裁判响应重新计算原语义评分和F→P替代指标，无API调用。

## 协议偏离和证据限制

- AgentOps按用户授权修正为py38–py312矩阵，原断言/依赖pins保持。GPT选用真实snapshot的verifier-only派生验收结果，原超时r001保留；不能据raw r001覆盖有效派生结果。Claude为有效timestamp断言失败。
- GPT manufacturing允许且仅执行过一次额外Analyzer重试，旧不完整响应及授权记录保留；此例外未套用Claude。
- Druid远端GPT首请求被OpenRouter地区访问门限403拒绝，无成功模型响应或正式verifier；`remote-evidence/`保留真实失败，不能算有效模型FAIL。
- Shock题面的Excel/Playwright/Solver能力与基础harness不完全匹配；结构健康不等于环境完全满足要求。
- Claude Python→Scala原轨迹输入采用已授权重建副本，误脱敏/重建限制在独立审计中保留；Flink/PDDL等其他限制见完整报告。
- n_skill_invocations与正文预加载证据分别保留在真实result和审计中。fresh通过不等于语义Gold内容修复成功。

`history/`为原本地配置/脚本快照，保留历史绝对路径；直接复算请用本目录便携入口，不执行旧launch脚本。

大附件的 `also_restore_to` 给出标准 `tasks/*/repaired_run` 路径；恢复脚本会同时恢复原历史路径与这些标准路径。可读轨迹索引由原始唯一rollout导出，未手工修改；标准目录是相同证据的字节一致副本。
