# Baseline 整改审计

本目录保留 [old_baseline_audit.json](old_baseline_audit.json)：逐槽位复核 2026-12-10 原始三设备联跑 12 次的请求/响应 effort 证据、结束状态与提交情况。

- 合计 556 次请求、540 次成功响应、16 次失败；556 次请求体均未显式记录 effort 字段，540 次成功响应均回显 `xhigh`。
- 异常早停槽位：`group_00-r01`（4 步、0/105）、`group_01-r01`（9 步、0/129）。
- 正常预算耗尽零分：`group_02-r02`、`group_03-r02`，按规则保留，不按低分替换。
- 处置后的正式索引：[../corrected-20261221/README.md](../corrected-20261221/README.md)；替换映射：[../corrected-20261221/replacements.json](../corrected-20261221/replacements.json)；替换审计：[../corrected-20261221/replacement_audit.json](../corrected-20261221/replacement_audit.json)。
- 历史原件（含旧 ID、0 分与异常记录）永久保留在 [../README.md](../README.md)、[../summary.json](../summary.json)、[../runs.csv](../runs.csv) 与 `../group_XX-rNN/`。
