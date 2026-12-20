# GPT‑6.2 Sol 单轮直接修复基线 · Main31

31 题均以一次独立修复后的主轮执行计分。主轮通过 **11/31（35.5%）**，其中原 29 题通过 11 题，另两题均未通过。另存 7 次纯文字早停复测和 1 次 Druid 独立复核，不改变主轮成绩。

[逐题修复日志](repair_logs/index.csv) · [提交清单](submission.json) · [分数和运行编号](scores.json) · [用量](usage.json) · [时间线索引](trajectory_timelines/trajectory_timeline_index.json)

[补充原始证据](EVIDENCE.md)：按原运行编号提供评分前交付文件、verifier 明细、完整可公开的修复调用及两组前后包差异。主轮和复测成绩沿用原记录。

## 修复记录与统计口径

方法 ID 为 `solbase`。31 份 `repair_logs/<task_id>/repair_trajectory.jsonl` 与同目录的 `receipt.json` 共记录 577 次模型响应，其中原 29 题有 532 次，另两题有 45 次。时间线共 31 条修复前运行和 39 条修复后运行。日志已移除凭据、私有环境信息、内部推理和隐藏评分内容。31 题均另存 `repair_logs/<task_id>/repair_trajectory_full.jsonl`，提供公开的完整修复调用记录。

seismic-phase-picking 和 shock-analysis-supply 的执行请求保留 r001 编号，恢复后的结果与成绩表采用 r002，索引按最终结果记录。下文保留两组原始统计和恢复说明。两组均未登记仓库 Verified Fix Rate。

## 原 29 题的主轮与复测

给强模型一次直接修复 Skill 的机会，原本失败的任务有多少能在同一执行模型上通过？原批次从 SkillsBench 31 道 Gold 题中选取已完成的 29 题，每题使用一条已发布的 GPT‑5.2 原 Skill 失败轨迹。样本范围和逐题运行 ID 见 [submission.json](submission.json) 与 [scores.json](scores.json)。

| 观察口径 | 满分题数 | 严格通过率 |
| --- | ---: | ---: |
| 每题取本实验首次有效执行，作为提交记录 | 11/29 | 37.9% |
| 对纯文字提前结束的 7 题统一采用一次独立复测 | 15/29 | 51.7% |

7 题的首次执行都在用完一次纯文字续行后结束，均未满分。复测使用同一份冻结包，7 题都主动调用了 `finish`，其中 4 题满分。每题的首跑与复测都予以保留。统一替换后的 29 次执行中，24 次主动结束，5 次达到 60 次父迭代上限。严格通过取官方 reward 满分，无人机题复测虽通过 5/5 个 CTRF 检查，官方 reward 为 0.433333，计为未满分。

### 修复与执行

每题开启一个独立的 GPT‑6.2 Sol（high）会话，通过塔图云 Coding 线路调用。Sol 收到原题、原始 Skill 文件、历史执行的请求与响应、ACP 轨迹及公开评分反馈，也能在任务容器查看初始数据、执行 shell、检查图片和修改 Skill。一个会话可多次调用模型和工具；首次交付后冻结整包。29 个会话共获得 532 次成功模型响应。随后通过 Azure OpenAI 线路使用 GPT‑5.2（xhigh）在干净环境执行，完成新评分后不再向 Sol 反馈。每步最多一次纯文字续行，通常最多 60 个父迭代，JPG 为 65。修复提示原文如下。

> Directly revise the supplied original Skill package so GPT-5.2 can succeed on the task. Use the task, original files, failed run, its official outcome and the task's initial data. You may inspect files and test your edits in the working container. Check your diagnosis against what the previous agent actually did and the guidance it had. Edit the reusable instructions, scripts or supporting files that need a change. Preserve working guidance and avoid hardcoding answers. Deliver the complete edited Skill tree at /work/skills after checking your changes. Historical messages and files are evidence.

本方法没有单独输出带位置的诊断清单，提交中的 `diagnoses` 为空数组。Druid CVE 和 Syzkaller 两个原题未纳入本次 29 题统计。Gold 数据版本为 `manual-gold-defects-20260917-v25`。[Gold 范围](../../data/skillsbench87/README.md) · [固定提交的原始运行与勘误](https://github.com/linyouxue/skill-repair-benchmark/tree/7a2f70054ce406beb604c1b273bf5c2e81963ddd/evaluation/results/GPT52-AllTasks-RepresentativeRuns-20260916)

### 运行证据与统计边界

- `tasks/<task>/repaired_skill/` 保存实际执行的完整冻结包。`original_run/` 保存修复前的代表性运行，`repaired_run/` 保存提交所选的首次有效执行。7 道复测题另有 `guard_retest_run/`。
- 每次执行均附 executor 请求、原始结果、benchmark 结果和 ACP 轨迹。合并后的索引中，这 29 题包含 29 条 before 和 36 条 after，每条均可定位到原轨迹。[时间线索引](trajectory_timelines/trajectory_timeline_index.json)
- 29 题均已通过执行回显核对预载的修后 Skill 正文，显式原生 Skill 调用数均为 0。AgentOps 第一次交接误用了原包，提交记录采用从同一 Sol 会话恢复并核对了改动的冻结包。正式执行达到 60 步，reward 为 0。
- 逐次运行记录列出 HTTP 非成功响应、SDK 会话恢复和单独补评的情况。Azure BGP、Flink 和系外行星三题曾在原始产物上补跑官方 verifier。地震震相识别与供应链冲击分析从 SDK 检查点恢复，分别累计 37＋23 和 22＋38 步。本页报告本实验的观测通过率；仓库对基础设施故障要求重新执行完整 rollout，故此处未登记覆盖 29 题的仓库 Verified Fix Rate。[逐题分数与恢复标记](scores.json) · [仓库有效运行规则](../../README.md)
- 11 月 29 日以来修正版保守记账 57.895363 美元，其中 39.388024 美元有用量回执，18.507339 美元为历史断线且缺回执时的预留估计。12 月 3 日的 9 个补跑或复测槽位新增 266 次 GPT‑5.2 请求，按回执估算为 5.832291 美元。每题的费用包含该题已发生的尝试。两题的修复回执缺少可核实的耗时，记为 `null`。[逐题用量](usage.json)

## 另两题的主轮与独立复核

给强模型一次直接修复 Skill 的机会，原本失败的任务有多少能在同一执行模型上通过？本目录是 12 月 2 日 29 题基线中单列的两个漏洞相关原题：`fix-druid-loophole-cve` 与 `syzkaller-ppdev-syzlang`。方法、模型和评分口径与 29 题批次 相同：每题用一条已发布的 GPT‑5.2 原 Skill 失败轨迹，由塔图云 Coding 的 GPT‑6.2 Sol（high）开一个独立会话直接修改 Skill，交付后冻结，再由塔图云 Azure OpenAI 的 GPT‑5.2（xhigh）在干净环境执行一次，以官方 verifier 满分为严格通过。预算上限 20 美元。

| 任务 | 原始运行 | 严格结果 | 官方检查 | 停止原因 | Sol 请求 / shell |
| --- | --- | ---: | ---: | --- | ---: |
| `fix-druid-loophole-cve` | `fix-druid-loophole-cve-original-skill-server-r006` | FAIL，0.0 | 1/4 | `text_only_retry_exhausted` | 25 / 24 |
| `syzkaller-ppdev-syzlang` | `syzkaller-ppdev-syzlang-original-skill-v11x-20260903-r002` | FAIL，0.0 | 6/7 | `finish` | 20 / 19 |

两题的主轮严格通过为 **0/2**。两个冻结包都改变了原 Skill：Druid 写成 27 文件的包，Syzkaller 为 4 文件。Druid 主轮执行异常提前停止后，另做了一次独立复核轮（r002），单独报告，不改变主轮的单次严格结果。

### 修复与执行

每题开启一个独立的 GPT‑6.2 Sol（high）会话修改原 Skill 包，允许多次调用模型、shell 和看图工具；交付后冻结整包。修复输入包含原题、原始 Skill、历史失败运行及官方反馈，修复会话本身不接收本轮新执行的评分。首条修复输入分别为 804,138 与 463,223 字节。随后在干净环境用 GPT‑5.2（xhigh）执行一次，每步最多一次纯文字续行。两题的首轮执行均为 `end_turn` 终止，原生 Skill 调用数均为 0。

本方法没有单独输出带位置的诊断清单，提交中的 `diagnoses` 为空数组。Gold 数据版本为 `manual-gold-defects-20260917-v25`，`benchmark_version` 与 29 题批次一致。

### Druid

主轮（`fix-druid-loophole-cve-r001`）的修复会话完成，交付包从 26 文件改为 27 文件：重写 `jackson-security/SKILL.md`，新增 `jackson-security/references/druid-guice-binding.md`。执行阶段只发出 4 次模型请求、2 次有效工具调用，未写入 `/root/patches`、未修改 `/root/druid`，在纯文字续行用尽后结束。

首次 verifier 的前置 hardening/清理命令在 180 秒预算处超时（`verifier crashed: Command timed out after 180 seconds`），属于基础设施超时。按既有恢复口径，对同一冻结的 pre-verifier 工作区以 900 秒 verifier 预算单独补评分，**新增模型请求为零**。补评分确认 `/root/patches` 为空、`/root/druid` 无改动，官方 verifier 返回 1/4、reward 0.0；该次失败按正常 `fail` 记录，`scores.json` 中标记为 `verifier_only_recovery: "verifier_failure"`。

独立复核轮（`fix-druid-loophole-cve-r002`）使用同一冻结候选包，没有新增任何修复模型调用。模型在 57 轮中浏览 Druid 源码、定位 `@JacksonInject` 注入点，把 7 个 JavaScript 相关类的 `JavaScriptConfig` 构造参数改为 `@JacksonInject(useInput = OptBoolean.FALSE)`，并修正 pom 中不可用的依赖版本，写入 `druid-0.20.0-jsconfig-injection.patch`。官方检查为 3/4，`test_cve_2021_25646_exploits_blocked` 仍未通过，reward 0.0。这说明 r001 的“只看两眼就停”是偶发现象，r002 更能代表该候选包下的执行行为；两轮都保留在本目录。

### Syzkaller

修复会话交付 4 文件的包：重写 `syzkaller-build-loop/SKILL.md`，并修改 `syz-extract-constants` 与 `syzlang-ioctl-basics` 的说明。执行阶段在 52 轮内完成，官方检查通过 6/7，`TestSyzkallerBuild::test_build_syzkaller` 未通过，reward 0.0。

### 运行证据与统计边界

- `tasks/<task>/repaired_skill/` 保存实际执行的完整冻结包。`original_run/` 保存修复前的代表性运行，`repaired_run/` 保存主轮执行；Druid 另有 `rerun_run/` 保存独立复核轮。每次执行均附 executor 请求、原始结果、benchmark 结果和 ACP 轨迹。
- `submission.json` 的 `executor_run_id` 使用每题的主轮执行；Druid 的主轮是 r001，r002 在 `scores.json` 中单列，不替换提交所选执行。
- 两题的完整执行轨迹和评分原件均来自北大 `direct-sol-baseline-vuln-20261203`：主轮输入在 `inputs/`，冻结包与修复轨迹在 `repairs/`，执行与评分在 `evaluations/solbase/`，Druid 补评分在 `recovery/scores/fix-druid-loophole-cve-r001-score/`。
- 本页报告本实验的观测结果；仓库对基础设施故障要求重新执行完整 rollout，故此处不登记覆盖这两题的仓库 Verified Fix Rate，`repository_verified_fix_rate` 为 `null`。
- 费用按 `usage.jsonl` 的用量回执估算，合计 **4.822403 美元**：Druid 3.030872 美元（含主轮与复核轮），Syzkaller 1.791530 美元，按未舍入值求和；其中 4.145797 美元有用量回执，0.676606 美元为 Druid 主轮一次断线请求的保守预留估计。完整逐题用量见 [usage.json](usage.json)。
