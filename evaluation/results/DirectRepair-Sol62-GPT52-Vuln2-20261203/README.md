# GPT‑6.2 Sol 单轮直接修复 · Druid 与 Syzkaller 单列批次

给强模型一次直接修复 Skill 的机会，原本失败的任务有多少能在同一执行模型上通过？本目录是 12 月 2 日 29 题基线中单列的两个漏洞相关原题：`fix-druid-loophole-cve` 与 `syzkaller-ppdev-syzlang`。方法、模型和评分口径与 [29 题批次](../DirectRepair-Sol62-GPT52-29Tasks-20261203/README.md) 相同：每题用一条已发布的 GPT‑5.2 原 Skill 失败轨迹，由塔图云 Coding 的 GPT‑6.2 Sol（high）开一个独立会话直接修改 Skill，交付后冻结，再由塔图云 Azure OpenAI 的 GPT‑5.2（xhigh）在干净环境执行一次，以官方 verifier 满分为严格通过。预算上限 20 美元。

| 任务 | 原始运行 | 严格结果 | 官方检查 | 停止原因 | Sol 请求 / shell |
| --- | --- | ---: | ---: | --- | ---: |
| `fix-druid-loophole-cve` | `fix-druid-loophole-cve-original-skill-server-r006` | FAIL，0.0 | 1/4 | `text_only_retry_exhausted` | 25 / 24 |
| `syzkaller-ppdev-syzlang` | `syzkaller-ppdev-syzlang-original-skill-v11x-20260903-r002` | FAIL，0.0 | 6/7 | `finish` | 20 / 19 |

两题的主轮严格通过为 **0/2**。两个冻结包都改变了原 Skill：Druid 写成 27 文件的包，Syzkaller 为 4 文件。Druid 主轮执行异常提前停止后，另做了一次独立复核轮（r002），单独报告，不改变主轮的单次严格结果。

## 修复与执行

每题开启一个独立的 GPT‑6.2 Sol（high）会话修改原 Skill 包，允许多次调用模型、shell 和看图工具；交付后冻结整包。修复输入包含原题、原始 Skill、历史失败运行及官方反馈，修复会话本身不接收本轮新执行的评分。首条修复输入分别为 804,138 与 463,223 字节。随后在干净环境用 GPT‑5.2（xhigh）执行一次，每步最多一次纯文字续行。两题的首轮执行均为 `end_turn` 终止，原生 Skill 调用数均为 0。

本方法没有单独输出带位置的诊断清单，提交中的 `diagnoses` 为空数组。Gold 数据版本为 `manual-gold-defects-20260917-v25`，`benchmark_version` 与 29 题批次一致。

### Druid

主轮（`fix-druid-loophole-cve-r001`）的修复会话完成，交付包从 26 文件改为 27 文件：重写 `jackson-security/SKILL.md`，新增 `jackson-security/references/druid-guice-binding.md`。执行阶段只发出 4 次模型请求、2 次有效工具调用，未写入 `/root/patches`、未修改 `/root/druid`，在纯文字续行用尽后结束。

首次 verifier 的前置 hardening/清理命令在 180 秒预算处超时（`verifier crashed: Command timed out after 180 seconds`），属于基础设施超时。按既有恢复口径，对同一冻结的 pre-verifier 工作区以 900 秒 verifier 预算单独补评分，**新增模型请求为零**。补评分确认 `/root/patches` 为空、`/root/druid` 无改动，官方 verifier 返回 1/4、reward 0.0；该次失败按正常 `fail` 记录，`scores.json` 中标记为 `verifier_only_recovery: "verifier_failure"`。

独立复核轮（`fix-druid-loophole-cve-r002`）使用同一冻结候选包，没有新增任何修复模型调用。模型在 57 轮中浏览 Druid 源码、定位 `@JacksonInject` 注入点，把 7 个 JavaScript 相关类的 `JavaScriptConfig` 构造参数改为 `@JacksonInject(useInput = OptBoolean.FALSE)`，并修正 pom 中不可用的依赖版本，写入 `druid-0.20.0-jsconfig-injection.patch`。官方检查为 3/4，`test_cve_2021_25646_exploits_blocked` 仍未通过，reward 0.0。这说明 r001 的“只看两眼就停”是偶发现象，r002 更能代表该候选包下的执行行为；两轮都保留在本目录。

### Syzkaller

修复会话交付 4 文件的包：重写 `syzkaller-build-loop/SKILL.md`，并修改 `syz-extract-constants` 与 `syzlang-ioctl-basics` 的说明。执行阶段在 52 轮内完成，官方检查通过 6/7，`TestSyzkallerBuild::test_build_syzkaller` 未通过，reward 0.0。

## 运行证据与统计边界

- `tasks/<task>/repaired_skill/` 保存实际执行的完整冻结包。`original_run/` 保存修复前的代表性运行，`repaired_run/` 保存主轮执行；Druid 另有 `rerun_run/` 保存独立复核轮。每次执行均附 executor 请求、原始结果、benchmark 结果和 ACP 轨迹。
- `submission.json` 的 `executor_run_id` 使用每题的主轮执行；Druid 的主轮是 r001，r002 在 `scores.json` 中单列，不替换提交所选执行。
- 两题的完整执行轨迹和评分原件均来自北大 `/data1/linyuanjing/direct-sol-baseline-vuln-20261203`：主轮输入在 `inputs/`，冻结包与修复轨迹在 `repairs/`，执行与评分在 `evaluations/solbase/`，Druid 补评分在 `recovery/scores/fix-druid-loophole-cve-r001-score/`。
- 本页报告本实验的观测结果；仓库对基础设施故障要求重新执行完整 rollout，故此处不登记覆盖这两题的仓库 Verified Fix Rate，`repository_verified_fix_rate` 为 `null`。
- 费用按 `usage.jsonl` 的用量回执估算，合计 **4.822403 美元**：Druid 3.030872 美元（含主轮与复核轮），Syzkaller 1.791530 美元，按未舍入值求和；其中 4.145797 美元有用量回执，0.676606 美元为 Druid 主轮一次断线请求的保守预留估计。完整逐题用量见 [usage.json](usage.json)。

[29 题主批次](../DirectRepair-Sol62-GPT52-29Tasks-20261203/README.md)
