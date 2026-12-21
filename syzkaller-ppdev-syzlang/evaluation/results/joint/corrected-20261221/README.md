# Linux 三设备联跑 · 正式修订 Baseline（2026-12-21）

本目录是完成 Baseline 处置后的**正式三设备联跑原始 Skill 对照索引**。2026-12-10 的[历史原件](../README.md)保持不变，旧 ID、0 分原件和异常记录均永久保留来源；本索引只对两个已确认异常提前结束的槽位替换为有效重跑，其余十个原始有效槽位（含两个正常预算耗尽零分）原样保留。

- 历史原件：[joint 历史索引](../README.md) · [历史汇总](../summary.json) · [历史逐次索引](../runs.csv) · [完整审计](../remediation/old_baseline_audit.json)
- 正式修订：[汇总](summary.json) · [逐次索引](runs.csv) · [替换映射与来源](replacements.json) · [替换审计](replacement_audit.json)

## 正式组成与成绩

正式 Baseline 共 12 次：10 次沿用历史有效原件，2 次为 `group_00` 第 1 次（旧 4 步提前结束、0/105）和 `group_01` 第 1 次（旧 9 步提前结束、0/129）的修订重跑。旧 `group_02` 第 2 次与旧 `group_03` 第 2 次是有效预算耗尽零分，按规则**不替换**。历史 `group_00` 第 1 次与 `group_01` 第 1 次仍完整保留在历史目录并可审计。

| 组 | 三次正确数 | 合计 | 正确率 |
|---|---|---:|---:|
| `group_00` | 84、104、104 | 292/315 | 92.70% |
| `group_01` | 128、108、125 | 361/387 | 93.28% |
| `group_02` | 105、0、105 | 210/315 | 66.67% |
| `group_03` | 95、0、129 | 224/387 | 57.88% |

泛化合计（group_01–03）：**795/1089（73.00%）**；等权平均 **72.61%**（三组组内正确率等权平均）。历史原件的并计/等权成绩为 667/1089（61.25%）/61.58%，仅作历史对照保留。

## 逐槽位来源

| 槽位 | 实际运行 ID | 正确数 / 总项 | 结束 | 迭代 | 来源 | 记录 |
|---|---|---:|---|---:|---|---|
| `group_00-r01` | linux-iface-corrected-joint-group_00-rep01 | 84/105 | max_iterations | 60 | 替换旧早停（旧记录 `linux-iface-official-joint-group_00-rep01`） | [运行记录](group_00-r01/run.json) |
| `group_00-r02` | linux-iface-official-joint-group_00-rep02 | 104/105 | end_turn | 53 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_00-r02/run.json) |
| `group_00-r03` | linux-iface-official-joint-group_00-rep03 | 104/105 | max_iterations | 60 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_00-r03/run.json) |
| `group_01-r01` | linux-iface-corrected-joint-group_01-rep01 | 128/129 | end_turn | 51 | 替换旧早停（旧记录 `linux-iface-official-joint-group_01-rep01`） | [运行记录](group_01-r01/run.json) |
| `group_01-r02` | linux-iface-official-joint-group_01-rep02 | 108/129 | end_turn | 50 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_01-r02/run.json) |
| `group_01-r03` | linux-iface-official-joint-group_01-rep03 | 125/129 | end_turn | 46 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_01-r03/run.json) |
| `group_02-r01` | linux-iface-official-joint-group_02-rep01 | 105/105 | end_turn | 47 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_02-r01/run.json) |
| `group_02-r02` | linux-iface-official-joint-group_02-rep02 | 0/105 | max_iterations | 60 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_02-r02/run.json) |
| `group_02-r03` | linux-iface-official-joint-group_02-rep03 | 105/105 | end_turn | 56 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_02-r03/run.json) |
| `group_03-r01` | linux-iface-official-joint-group_03-rep01 | 95/129 | end_turn | 38 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_03-r01/run.json) |
| `group_03-r02` | linux-iface-official-joint-group_03-rep02 | 0/129 | max_iterations | 60 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_03-r02/run.json) |
| `group_03-r03` | linux-iface-official-joint-group_03-rep03 | 129/129 | end_turn | 57 | 保留 2026-12-10 原始有效记录 | [历史原件](../group_03-r03/run.json) |

## 轨迹与模型/推理强度证据

- 两次修订重跑均使用 `tatu/gpt-5.2`、`xhigh`、OpenHands、每步最多 60 次父迭代、无外网。两次重跑的每一条归档请求体都显式记录 `reasoning_effort=xhigh`，每个成功响应都回显 `reasoning.effort=xhigh`；每次预载 3 份官方 Skill 正文，显式 Skill 调用均为 0 次。详见各替换目录的 `validator.json`/`receipt.json` 与 `trajectory/`。
- 历史十个保留槽位的审计显示：全部 556 次历史请求体都缺少显式 effort 字段，但 540 次成功响应全部回显 `xhigh`，16 次请求失败（上游错误/连接失败）；这是已记录的真实缺口，不修改历史原件。历史 `group_00-r01` 与 `group_01-r01` 被判定为异常早停并有完整隔离来源；两个预算耗尽零分是正常结束，保留在正式分母内。
- 两个替换目录包含原生 `results.jsonl.xz`（无损 XZ）、答案与清单、官方评分、ATIF/ACP/完整 LLM 轨迹、执行器记录、收据与验证器输出。历史十个槽位保留在 `evaluation/results/joint/group_XX-rNN/`，未改动。
- 旧记录与新记录通过 [replacements.json](replacements.json) 显式关联；正式统计使用 `summary.json` 的修订后分数，历史等权 61.58%、SkillHone 历史 75.16% 与历史差值 +13.58 pp 仅在历史对照中保留。
