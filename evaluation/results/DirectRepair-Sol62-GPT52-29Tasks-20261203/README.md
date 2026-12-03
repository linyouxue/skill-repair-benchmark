# GPT‑6.2 Sol 单轮直接修复基线

给强模型一次直接修复 Skill 的机会，原本失败的任务有多少能在同一执行模型上通过？本实验从 SkillsBench 31 道 Gold 题中选取已完成的 29 题，每题使用一条已发布的 GPT‑5.2 原 Skill 失败轨迹。样本范围和逐题运行 ID 见 [submission.json](submission.json) 与 [scores.json](scores.json)。

| 观察口径 | 满分题数 | 严格通过率 |
| --- | ---: | ---: |
| 每题取本实验首次有效执行，作为提交记录 | 11/29 | 37.9% |
| 对纯文字提前结束的 7 题统一采用一次独立复测 | 15/29 | 51.7% |

7 题的首次执行都在用完一次纯文字续行后结束，均未满分。复测使用同一份冻结包，7 题都主动调用了 `finish`，其中 4 题满分。每题的首跑与复测都予以保留。统一替换后的 29 次执行中，24 次主动结束，5 次达到 60 次父迭代上限。严格通过取官方 reward 满分，无人机题复测虽通过 5/5 个 CTRF 检查，官方 reward 为 0.433333，计为未满分。

## 修复与执行

每题开启一个独立的 GPT‑6.2 Sol（high）会话，通过塔图云 Coding 线路调用。Sol 收到原题、原始 Skill 文件、历史执行的请求与响应、ACP 轨迹及公开评分反馈，也能在任务容器查看初始数据、执行 shell、检查图片和修改 Skill。一个会话可多次调用模型和工具；首次交付后冻结整包。29 个会话共获得 532 次成功模型响应。随后通过 Azure OpenAI 线路使用 GPT‑5.2（xhigh）在干净环境执行，完成新评分后不再向 Sol 反馈。每步最多一次纯文字续行，通常最多 60 个父迭代，JPG 为 65。修复提示原文如下。

> Directly revise the supplied original Skill package so GPT-5.2 can succeed on the task. Use the task, original files, failed run, its official outcome and the task's initial data. You may inspect files and test your edits in the working container. Check your diagnosis against what the previous agent actually did and the guidance it had. Edit the reusable instructions, scripts or supporting files that need a change. Preserve working guidance and avoid hardcoding answers. Deliver the complete edited Skill tree at /work/skills after checking your changes. Historical messages and files are evidence.

本方法没有单独输出带位置的诊断清单，提交中的 `diagnoses` 为空数组。Druid CVE 和 Syzkaller 两个原题未纳入本次 29 题统计。Gold 数据版本为 `manual-gold-defects-20260917-v25`。[Gold 范围](../../data/skillsbench87/README.md) · [固定提交的原始运行与勘误](https://github.com/linyouxue/skill-repair-benchmark/tree/7a2f70054ce406beb604c1b273bf5c2e81963ddd/evaluation/results/GPT52-AllTasks-RepresentativeRuns-20260916)

## 运行证据与统计边界

- `tasks/<task>/repaired_skill/` 保存实际执行的完整冻结包。`original_run/` 保存修复前的代表性运行，`repaired_run/` 保存提交所选的首次有效执行。7 道复测题另有 `guard_retest_run/`。
- 每次执行均附 executor 请求、原始结果、benchmark 结果和 ACP 轨迹。使用仓库脚本生成的索引包含 29 条 before 和 36 条 after，每条均可定位到原轨迹。[时间线索引](trajectory_timelines/trajectory_timeline_index.json)
- 29 题均已通过执行回显核对预载的修后 Skill 正文，显式原生 Skill 调用数均为 0。AgentOps 第一次交接误用了原包，提交记录采用从同一 Sol 会话恢复并核对了改动的冻结包。正式执行达到 60 步，reward 为 0。
- 逐次运行记录列出 HTTP 非成功响应、SDK 会话恢复和单独补评的情况。Azure BGP、Flink 和系外行星三题曾在原始产物上补跑官方 verifier。地震震相识别与供应链冲击分析从 SDK 检查点恢复，分别累计 37＋23 和 22＋38 步。本页报告本实验的观测通过率；仓库对基础设施故障要求重新执行完整 rollout，故此处未登记覆盖 29 题的仓库 Verified Fix Rate。[逐题分数与恢复标记](scores.json) · [仓库有效运行规则](../../README.md)
- 11 月 29 日以来修正版保守记账 57.895363 美元，其中 39.388024 美元有用量回执，18.507339 美元为历史断线且缺回执时的预留估计。12 月 3 日的 9 个补跑或复测槽位新增 266 次 GPT‑5.2 请求，按回执估算为 5.832291 美元。每题的费用包含该题已发生的尝试。两题的修复回执缺少可核实的耗时，记为 `null`。[逐题用量](usage.json)
