# Linux 三设备联跑 · 官方 Skill Baseline（2026-12-10 历史原件）

> **历史档案（永久保留，不覆盖）**：本目录及其 `summary.json`、`runs.csv`、12 个运行目录是 2026-12-10 发布的原始记录。审计发现其中 `group_00-r01` 与 `group_01-r01` 为异常提前结束（非正常预算耗尽）；`group_02-r02` 与 `group_03-r02` 是有效的预算耗尽零分，必须保留。正式修订索引见 [corrected-20261221/README.md](corrected-20261221/README.md)。历史等权分数 61.58%、历史并计 667/1089（61.25%）仅作历史对照，不直接覆盖本目录原件。

2026-12-10 在北大服务器上完成的 4 组 × 3 次独立联跑。每次是一个全新的 OpenHands 会话，首轮同时拿到该组三台设备的题面、设备说明和实现材料，一次交付六份文件。全部使用任务自带的官方 Skill（`original-skill`），模型为 Tatu GPT-5.2、xhigh，每个 Step 最多 60 次父迭代，沙箱无外网。

| 组 | 设备 | 三次正确数（历史原件） | 合计 | 正确率 |
|---|---|---:|---:|---:|
| `group_00` · A 套设备 · 每设备 16 个接口（训练组） | rtc / usbfs / cdrom | 0、104、104 | 208/315 | 66.03% |
| `group_01` · A 套设备 · 每设备 20 个接口 | rtc / usbfs / cdrom | 0、108、125 | 233/387 | 60.21% |
| `group_02` · B 套设备 · 每设备 16 个接口 | floppy / video4linux / ptmx | 105、0、105 | 210/315 | 66.67% |
| `group_03` · B 套设备 · 每设备 20 个接口 | floppy / video4linux / ptmx | 95、0、129 | 224/387 | 57.88% |
| 泛化合计（group_01–03） | | | **667/1089** | **61.25%** |

group_00 为训练组，不进入泛化合计。12 次历史运行中 9 次 `end_turn`、3 次 `max_iterations`；4 次得分为 0，其中 `group_02-r02` 与 `group_03-r02` 是正常预算耗尽零分（保留），`group_00-r01` 与 `group_01-r01` 是异常提前结束（不进入正式修订统计，但原件永久保留）。所有旧 ID、0 分原件、异常记录与原始轨迹均不覆盖。

每个运行目录保留实际提交文件、官方评分、执行器记录、ATIF、ACP 和完整 LLM 请求响应（LLM 使用无损 XZ 压缩）；`run.json` 记录会话 ID、真实执行目录、分数和 Skill 暴露核验。多次尝试的槽位保留最终被采纳的那次会话。

[逐次索引](runs.csv) · [历史汇总](summary.json) · [历史审计 remediation/old_baseline_audit.json](remediation/old_baseline_audit.json) · [正式修订 corrected-20261221](corrected-20261221/README.md)
