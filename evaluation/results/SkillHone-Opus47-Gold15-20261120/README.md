# SkillHone · Claude Opus 4.7 · 29 题

## 29 题结果

原 15 题有 6 题满分，新增 14 题有 12 题满分。合计 **18/29 题满分**，官方分数总和为 18，平均分为 0.6207。

新增 14 题共 27 轮，每题最多 5 轮，满分即停。每轮沿用上一轮候选，没有外层 20 分钟修复时限。原批使用 Paratera，初始输出上限 16,384，部分续修为 32,768。新批使用 Tatu `claude-opus-4-7`，修复输出上限 128,000，未显式指定推理强度。评测日志未逐条记录输出上限。合计仅描述两批历史结果。

[29 题索引](results-29.json) · [29 题提交](submission-29.json) · [新增轨迹索引](trajectory_timelines/trajectory_timeline_index-14.json) · [逐轮原生修复记录](repair_logs/)

新增题沿用 [Opus 4.7 原始 79 题](../Opus47-OriginalSkill-79Tasks-20260920/) 的失败轨迹和完整输入。最终评测为每步最多 60 次父迭代，纯文本续跑最多 1 次。电力题第 3 轮原会话续跑后 ACP 不完整，制造调度题第 1 轮迭代核算标志不完整。两轮保留原分和限制，不作为完整训练轨迹。27 轮均为 0 次显式调用，正文预载证据另列。

### 新增 14 题执行分数

| 任务 | 基线 | 最终分 | 修复轮数 |
| --- | ---: | ---: | ---: |
| [adaptive-cruise-control](tasks/adaptive-cruise-control/) | 0 | 1 | 1 |
| [debug-trl-grpo](tasks/debug-trl-grpo/) | 0.6 | 1 | 1 |
| [energy-ac-optimal-power-flow](tasks/energy-ac-optimal-power-flow/) | 0 | 0 | 5 |
| [fix-visual-stability](tasks/fix-visual-stability/) | 0 | 1 | 1 |
| [hvac-control](tasks/hvac-control/) | 0 | 1 | 1 |
| [latex-formula-extraction](tasks/latex-formula-extraction/) | 0 | 0 | 5 |
| [manufacturing-fjsp-optimization](tasks/manufacturing-fjsp-optimization/) | 0 | 1 | 2 |
| [paratransit-routing](tasks/paratransit-routing/) | 0 | 1 | 2 |
| [pptx-reference-formatting](tasks/pptx-reference-formatting/) | 0 | 1 | 1 |
| [r2r-mpc-control](tasks/r2r-mpc-control/) | 0 | 1 | 2 |
| [suricata-custom-exfil](tasks/suricata-custom-exfil/) | 0 | 1 | 1 |
| [threejs-to-obj](tasks/threejs-to-obj/) | 0 | 1 | 1 |
| [tictoc-unnecessary-abort-detection](tasks/tictoc-unnecessary-abort-detection/) | 0.85 | 1 | 3 |
| [travel-planning](tasks/travel-planning/) | 0 | 1 | 1 |

历史 `submission.json` 及原 15 题报告沿用原范围。公开日志省略凭据、内部推理和隐藏评分内容。新增题仅报告执行分数。

## 原 15 题历史记录

11 月 19 日在服务器启动，11 月 20 日完成。15 个独立 worker 处理与 CausalFlow Opus 4.7 Gold15 相同的题目。首轮使用固定 commit 的 Original-Skill 归档轨迹。修复和 OpenHands 执行均使用 Paratera 的 Claude Opus 4.7，沿用已固定的 OpenHands CLI 和 SDK。每题最多修复 5 轮，满分即结束，取消 SkillHone 外层 20 分钟限制。基线使用 OpenRouter 的 Claude Opus 4.7。[Gold15 清单](../CausalFlow-Skill-Opus47-Gold15-20260922/gold.subset.json) · [固定的基线归档](https://github.com/linyouxue/skill-repair-benchmark/tree/745816c178cb1bb5c0f0e9900baaf9b698b36c49/evaluation/results/Opus47-OriginalSkill-79Tasks-20260920)

15 题全部取得有效最终评分。6 题满分，9 题完成第 5 轮后得 0 分。56 轮有效评分中，50 轮为原生 `end_turn`，6 轮达到预设步数上限。56 轮均校验了 Skill 预载，实际记录 1 次原生 Skill 调用。[逐轮评分](scores.json)

首批 21 轮的执行请求记录为 verifier 代理关闭，余下 35 轮使用显式代理。18 轮在原 verifier 故障后，复用导出的同一工作区和两份模型轨迹补评，补评产生零模型请求。逐轮清单记录原始代理模式及补评来源。6 次修复触及输出上限后在原会话内从 16,384 提升至 32,768 tokens。视频静音移除第 5 轮复用已完成的 Skills 修改，剔除了模型额外生成的 `.gitignore`。

| Artifact | Contents |
| --- | --- |
| [`submission.json`](submission.json) | 15 题及最终完整 Skill 路径 |
| [`scores.json`](scores.json) | 15 份最终分、56 轮评分及恢复来源 |
| [`tasks/`](tasks/) | 每题原始与最终执行的 ACP 轨迹、评分元数据及最终完整 Skill |
| [`trajectory_timelines/`](trajectory_timelines/) | 仓库脚本生成的 15 条 before、15 条 after 时间线及索引 |

服务器侧的 56 轮均通过仓库的 BenchFlow 产物校验，含 ACP、LLM 请求响应轨迹与 rollout 级 `results.jsonl`。本目录沿用既有 SkillHone 提交范围，保存初始与最终的 ACP 轨迹和评分元数据。原始供应商轨迹、训练行和中间轮工作区保留在服务器。

## 修复日志

[逐轮索引](repair_logs/index.csv)按题名、修复轮次和执行编号关联 [56 轮评分](scores.json) 与 56 个原生会话，共 14,235 个事件。最终结果仍为 6/15 满分。

每轮的 `repair_logs/<task_id>/round-<n>/` 包含修复输入 `input.json`、修复结果 `repair.json`、按原顺序导出的会话事件 `session.jsonl`、原生运行日志 `run.log` 和请求审计 `request-audit.jsonl`。会话首行是会话信息，不计入事件数。原会话内的续修保留在同一轮。请求审计中的请求和响应分行记录，行数不代表调用次数。

公开副本省略凭据、私有环境信息、内部推理和隐藏评分内容。执行轨迹和候选保持原样。

## Final scores

| Task | Baseline | Final | Rounds | Final verifier |
| --- | ---: | ---: | ---: | --- |
| [azure-bgp-oscillation-route-leak](tasks/azure-bgp-oscillation-route-leak/) | 0 | 0 | 5 | initial verifier |
| [data-to-d3](tasks/data-to-d3/) | 0 | 1 | 1 | same-workspace replay |
| [dynamic-object-aware-egomotion](tasks/dynamic-object-aware-egomotion/) | 0 | 0 | 5 | initial verifier |
| [enterprise-information-search](tasks/enterprise-information-search/) | 0 | 0 | 5 | initial verifier |
| [fix-build-agentops](tasks/fix-build-agentops/) | 0 | 0 | 5 | initial verifier |
| [flink-query](tasks/flink-query/) | 0 | 1 | 1 | same-workspace replay |
| [jpg-ocr-stat](tasks/jpg-ocr-stat/) | 0 | 1 | 1 | same-workspace replay |
| [manufacturing-equipment-maintenance](tasks/manufacturing-equipment-maintenance/) | 0 | 1 | 3 | initial verifier |
| [paper-anonymizer](tasks/paper-anonymizer/) | 0 | 0 | 5 | initial verifier |
| [pddl-airport-planning](tasks/pddl-airport-planning/) | 0 | 1 | 4 | initial verifier |
| [python-scala-translation](tasks/python-scala-translation/) | 0 | 0 | 5 | initial verifier |
| [reserves-at-risk-calc](tasks/reserves-at-risk-calc/) | 0 | 0 | 5 | initial verifier |
| [seismic-phase-picking](tasks/seismic-phase-picking/) | 0 | 1 | 1 | same-workspace replay |
| [shock-analysis-supply](tasks/shock-analysis-supply/) | 0 | 0 | 5 | initial verifier |
| [video-silence-remover](tasks/video-silence-remover/) | 0 | 0 | 5 | initial verifier |
