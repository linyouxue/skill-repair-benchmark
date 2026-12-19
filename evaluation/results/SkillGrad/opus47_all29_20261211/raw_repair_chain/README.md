# Opus 新增14题：43轮完整修复过程

本包补充 PR #115 的中间过程。覆盖封存 evidence_copy 的全部 10858 个文件，包括43个正式计轮、所有保留的中断／恢复／未采用尝试、运行源码和上下文。原始文件未改写。发布副本仅遮蔽凭据，逐文件原始/发布 SHA256 见 file_manifest.json，遮蔽明细见 REDACTIONS.json。

ZIP 内路径保持封存相对路径。分卷是 ZIP 的连续字节切片，先按 .part001、.part002 顺序拼接，再按 archive_index.json 校验完整 ZIP SHA256。每轮 diff 是本次根据封存输入/输出生成的辅助对比，不冒充当时生成的原始记录。可运行 `python restore.py <新目录>`，自动重组、校验并恢复全部文件。

原始 D/M/P 日志按实际留存上传；完整序列化模型输入和全过程权限观测仍有既有审计缺口，详见 prior-audit。43轮有效，11条基础设施无效登记不消耗轮次；不按 rollout ID 简单去重，不把中断尝试计为有效失败。

## 逐轮入口

|任务|阶段|原始过程 ZIP|候选与 D/M/P 路径|diff|原始评分|reward|
|---|---|---|---|---|---|---|
|adaptive-cruise-control|S1|[ZIP1](archives__rounds__adaptive-cruise-control__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__adaptive-cruise-control__S1__skill_changes.diff)|[score](rounds__adaptive-cruise-control__S1__benchmark_result.json)|0.0|
|adaptive-cruise-control|S2|[ZIP1](archives__rounds__adaptive-cruise-control__r01_s1_to_s2.zip)|[精确成员路径](rounds.json)|[diff](rounds__adaptive-cruise-control__S2__skill_changes.diff)|[score](rounds__adaptive-cruise-control__S2__benchmark_result.json)|0.0|
|adaptive-cruise-control|S3|[ZIP1](archives__rounds__adaptive-cruise-control__r02_s2_to_s3.zip)|[精确成员路径](rounds.json)|[diff](rounds__adaptive-cruise-control__S3__skill_changes.diff)|[score](rounds__adaptive-cruise-control__S3__benchmark_result.json)|0.0|
|adaptive-cruise-control|S4|[ZIP1](archives__rounds__adaptive-cruise-control__r03_s3_to_s4.zip)|[精确成员路径](rounds.json)|[diff](rounds__adaptive-cruise-control__S4__skill_changes.diff)|[score](rounds__adaptive-cruise-control__S4__benchmark_result.json)|0.0|
|adaptive-cruise-control|S5|[ZIP1](archives__rounds__adaptive-cruise-control__r04_s4_to_s5.zip)|[精确成员路径](rounds.json)|[diff](rounds__adaptive-cruise-control__S5__skill_changes.diff)|[score](rounds__adaptive-cruise-control__S5__benchmark_result.json)|0.0|
|debug-trl-grpo|S1|[ZIP1](archives__rounds__debug-trl-grpo__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__debug-trl-grpo__S1__skill_changes.diff)|[score](rounds__debug-trl-grpo__S1__benchmark_result.json)|1.0|
|energy-ac-optimal-power-flow|S1|[ZIP1](archives__rounds__energy-ac-optimal-power-flow__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__energy-ac-optimal-power-flow__S1__skill_changes.diff)|[score](rounds__energy-ac-optimal-power-flow__S1__benchmark_result.json)|1.0|
|fix-visual-stability|S1|[ZIP1](archives__rounds__fix-visual-stability__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__fix-visual-stability__S1__skill_changes.diff)|[score](rounds__fix-visual-stability__S1__benchmark_result.json)|0.0|
|fix-visual-stability|S2|[ZIP1](archives__rounds__fix-visual-stability__r01_s1_to_s2.zip)|[精确成员路径](rounds.json)|[diff](rounds__fix-visual-stability__S2__skill_changes.diff)|[score](rounds__fix-visual-stability__S2__benchmark_result.json)|0.0|
|fix-visual-stability|S3|[ZIP1](archives__rounds__fix-visual-stability__r02_s2_to_s3.zip)|[精确成员路径](rounds.json)|[diff](rounds__fix-visual-stability__S3__skill_changes.diff)|[score](rounds__fix-visual-stability__S3__benchmark_result.json)|0.0|
|fix-visual-stability|S4|[ZIP1](archives__rounds__fix-visual-stability__r03_s3_to_s4.zip)|[精确成员路径](rounds.json)|[diff](rounds__fix-visual-stability__S4__skill_changes.diff)|[score](rounds__fix-visual-stability__S4__benchmark_result.json)|0.0|
|fix-visual-stability|S5|[ZIP1](archives__rounds__fix-visual-stability__r04_s4_to_s5.zip)|[精确成员路径](rounds.json)|[diff](rounds__fix-visual-stability__S5__skill_changes.diff)|[score](rounds__fix-visual-stability__S5__benchmark_result.json)|0.0|
|hvac-control|S1|[ZIP1](archives__rounds__hvac-control__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__hvac-control__S1__skill_changes.diff)|[score](rounds__hvac-control__S1__benchmark_result.json)|0.0|
|hvac-control|S2|[ZIP1](archives__rounds__hvac-control__r01_s1_to_s2.zip)|[精确成员路径](rounds.json)|[diff](rounds__hvac-control__S2__skill_changes.diff)|[score](rounds__hvac-control__S2__benchmark_result.json)|0.0|
|hvac-control|S3|[ZIP1](archives__rounds__hvac-control__r02_s2_to_s3.zip)|[精确成员路径](rounds.json)|[diff](rounds__hvac-control__S3__skill_changes.diff)|[score](rounds__hvac-control__S3__benchmark_result.json)|0.0|
|hvac-control|S4|[ZIP1](archives__rounds__hvac-control__r03_s3_to_s4.zip)|[精确成员路径](rounds.json)|[diff](rounds__hvac-control__S4__skill_changes.diff)|[score](rounds__hvac-control__S4__benchmark_result.json)|0.0|
|hvac-control|S5|[ZIP1](archives__rounds__hvac-control__r04_s4_to_s5.zip)|[精确成员路径](rounds.json)|[diff](rounds__hvac-control__S5__skill_changes.diff)|[score](rounds__hvac-control__S5__benchmark_result.json)|0.0|
|latex-formula-extraction|S1|[ZIP1](archives__rounds__latex-formula-extraction__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__latex-formula-extraction__S1__skill_changes.diff)|[score](rounds__latex-formula-extraction__S1__benchmark_result.json)|0.0|
|latex-formula-extraction|S2|[ZIP1](archives__rounds__latex-formula-extraction__r01_s1_to_s2.zip)|[精确成员路径](rounds.json)|[diff](rounds__latex-formula-extraction__S2__skill_changes.diff)|[score](rounds__latex-formula-extraction__S2__benchmark_result.json)|0.0|
|latex-formula-extraction|S3|[ZIP1](archives__rounds__latex-formula-extraction__r02_s2_to_s3.zip)|[精确成员路径](rounds.json)|[diff](rounds__latex-formula-extraction__S3__skill_changes.diff)|[score](rounds__latex-formula-extraction__S3__benchmark_result.json)|0.0|
|latex-formula-extraction|S4|[ZIP1](archives__rounds__latex-formula-extraction__r03_s3_to_s4.zip)|[精确成员路径](rounds.json)|[diff](rounds__latex-formula-extraction__S4__skill_changes.diff)|[score](rounds__latex-formula-extraction__S4__benchmark_result.json)|0.0|
|latex-formula-extraction|S5|[ZIP1](archives__rounds__latex-formula-extraction__r04_s4_to_s5.zip)|[精确成员路径](rounds.json)|[diff](rounds__latex-formula-extraction__S5__skill_changes.diff)|[score](rounds__latex-formula-extraction__S5__benchmark_result.json)|0.0|
|manufacturing-fjsp-optimization|S1|[ZIP1](archives__rounds__manufacturing-fjsp-optimization__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__manufacturing-fjsp-optimization__S1__skill_changes.diff)|[score](rounds__manufacturing-fjsp-optimization__S1__benchmark_result.json)|0.0|
|manufacturing-fjsp-optimization|S2|[ZIP1](archives__rounds__manufacturing-fjsp-optimization__r01_s1_to_s2.zip)|[精确成员路径](rounds.json)|[diff](rounds__manufacturing-fjsp-optimization__S2__skill_changes.diff)|[score](rounds__manufacturing-fjsp-optimization__S2__benchmark_result.json)|0.0|
|manufacturing-fjsp-optimization|S3|[ZIP1](archives__rounds__manufacturing-fjsp-optimization__r02_s2_to_s3.zip)|[精确成员路径](rounds.json)|[diff](rounds__manufacturing-fjsp-optimization__S3__skill_changes.diff)|[score](rounds__manufacturing-fjsp-optimization__S3__benchmark_result.json)|0.0|
|manufacturing-fjsp-optimization|S4|[ZIP1](archives__rounds__manufacturing-fjsp-optimization__r03_s3_to_s4.zip)|[精确成员路径](rounds.json)|[diff](rounds__manufacturing-fjsp-optimization__S4__skill_changes.diff)|[score](rounds__manufacturing-fjsp-optimization__S4__benchmark_result.json)|0.0|
|manufacturing-fjsp-optimization|S5|[ZIP1](archives__rounds__manufacturing-fjsp-optimization__r04_s4_to_s5.zip)|[精确成员路径](rounds.json)|[diff](rounds__manufacturing-fjsp-optimization__S5__skill_changes.diff)|[score](rounds__manufacturing-fjsp-optimization__S5__benchmark_result.json)|0.0|
|paratransit-routing|S1|[ZIP1](archives__rounds__paratransit-routing__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__paratransit-routing__S1__skill_changes.diff)|[score](rounds__paratransit-routing__S1__benchmark_result.json)|1.0|
|pptx-reference-formatting|S1|[ZIP1](archives__rounds__pptx-reference-formatting__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__pptx-reference-formatting__S1__skill_changes.diff)|[score](rounds__pptx-reference-formatting__S1__benchmark_result.json)|1.0|
|r2r-mpc-control|S1|[ZIP1](archives__rounds__r2r-mpc-control__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__r2r-mpc-control__S1__skill_changes.diff)|[score](rounds__r2r-mpc-control__S1__benchmark_result.json)|1.0|
|suricata-custom-exfil|S1|[ZIP1](archives__rounds__suricata-custom-exfil__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__suricata-custom-exfil__S1__skill_changes.diff)|[score](rounds__suricata-custom-exfil__S1__benchmark_result.json)|0.0|
|suricata-custom-exfil|S2|[ZIP1](archives__rounds__suricata-custom-exfil__r01_s1_to_s2.zip)|[精确成员路径](rounds.json)|[diff](rounds__suricata-custom-exfil__S2__skill_changes.diff)|[score](rounds__suricata-custom-exfil__S2__benchmark_result.json)|0.0|
|suricata-custom-exfil|S3|[ZIP1](archives__rounds__suricata-custom-exfil__r02_s2_to_s3.zip)|[精确成员路径](rounds.json)|[diff](rounds__suricata-custom-exfil__S3__skill_changes.diff)|[score](rounds__suricata-custom-exfil__S3__benchmark_result.json)|0.0|
|suricata-custom-exfil|S4|[ZIP1](archives__rounds__suricata-custom-exfil__r03_s3_to_s4.zip)|[精确成员路径](rounds.json)|[diff](rounds__suricata-custom-exfil__S4__skill_changes.diff)|[score](rounds__suricata-custom-exfil__S4__benchmark_result.json)|0.0|
|suricata-custom-exfil|S5|[ZIP1](archives__rounds__suricata-custom-exfil__r04_s4_to_s5.zip)|[精确成员路径](rounds.json)|[diff](rounds__suricata-custom-exfil__S5__skill_changes.diff)|[score](rounds__suricata-custom-exfil__S5__benchmark_result.json)|0.0|
|threejs-to-obj|S1|[ZIP1](archives__rounds__threejs-to-obj__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__threejs-to-obj__S1__skill_changes.diff)|[score](rounds__threejs-to-obj__S1__benchmark_result.json)|1.0|
|tictoc-unnecessary-abort-detection|S1|[ZIP1](archives__rounds__tictoc-unnecessary-abort-detection__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__tictoc-unnecessary-abort-detection__S1__skill_changes.diff)|[score](rounds__tictoc-unnecessary-abort-detection__S1__benchmark_result.json)|0.1|
|tictoc-unnecessary-abort-detection|S2|[ZIP1](archives__rounds__tictoc-unnecessary-abort-detection__r01_s1_to_s2.zip)|[精确成员路径](rounds.json)|[diff](rounds__tictoc-unnecessary-abort-detection__S2__skill_changes.diff)|[score](rounds__tictoc-unnecessary-abort-detection__S2__benchmark_result.json)|1.0|
|travel-planning|S1|[ZIP1](archives__rounds__travel-planning__r00_s0_to_s1.zip)|[精确成员路径](rounds.json)|[diff](rounds__travel-planning__S1__skill_changes.diff)|[score](rounds__travel-planning__S1__benchmark_result.json)|0.0|
|travel-planning|S2|[ZIP1](archives__rounds__travel-planning__r01_s1_to_s2.zip)|[精确成员路径](rounds.json)|[diff](rounds__travel-planning__S2__skill_changes.diff)|[score](rounds__travel-planning__S2__benchmark_result.json)|0.0|
|travel-planning|S3|[ZIP1](archives__rounds__travel-planning__r02_s2_to_s3.zip)|[精确成员路径](rounds.json)|[diff](rounds__travel-planning__S3__skill_changes.diff)|[score](rounds__travel-planning__S3__benchmark_result.json)|0.0|
|travel-planning|S4|[ZIP1](archives__rounds__travel-planning__r03_s3_to_s4.zip)|[精确成员路径](rounds.json)|[diff](rounds__travel-planning__S4__skill_changes.diff)|[score](rounds__travel-planning__S4__benchmark_result.json)|0.0|
|travel-planning|S5|[ZIP1](archives__rounds__travel-planning__r04_s4_to_s5.zip)|[精确成员路径](rounds.json)|[diff](rounds__travel-planning__S5__skill_changes.diff)|[score](rounds__travel-planning__S5__benchmark_result.json)|0.0|

## 中断、未采用轮次和上下文

[11条原始无效尝试登记](sealed-records__infrastructure_invalid_attempts.json)。所有 prior-round、infra-attempts、retry、dispatch、原始 round_result、provider_requests 及恢复前记录均保留在对应任务 ZIP 内；正式 canonical 路径由 rounds.json 单独指定。

[所有任务上下文及共享证据 ZIP](archive_index.json) · [完整逐文件清单](file_manifest.json) · [逐轮机器索引](rounds.json) · [凭据遮蔽记录](REDACTIONS.json)

实验统计保持新增14题7 PASS/7 FAIL、原29题10 PASS/19 FAIL。本次未调用模型、重跑实验或重新评分。
