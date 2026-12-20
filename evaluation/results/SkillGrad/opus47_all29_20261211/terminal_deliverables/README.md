# 新增14题：终态交付物收尾登记

基线为 PR #115 commit `fdbc899fda0ca8f8c07bf96a688cc89d33e8382b`。本次仅补路径关联和缺失登记，未重跑或重造交付文件。

**结论：6题已有指定终态交付物的直接关联已补齐；另8题的9项要求在已查来源中未留存独立原件，现按对应运行明确登记。** 这不代表当时未产出，也不改变新增14题7 PASS / 7 FAIL。

## 8题缺失原件登记

`NOT_RETAINED_IN_CHECKED_SOURCES`：在下述已查来源内未找到独立原件；`production_status=UNKNOWN`。当前可查来源无法恢复，不等同于全球、永久不可恢复，也不记为 `NOT_PRODUCED`。缺件的 size/SHA256 为 null 或空，绝不填写替代文件的值。

|任务|终态|canonical run_id|缺失项|
|---|---|---|---|
|adaptive-cruise-control|S5 FAIL|`adaptive-cruise-control-s5-attempt-29d471770c`|终态 S5 的 acc_report.md；不接受 S2 同名报告|
|debug-trl-grpo|S1 PASS|`debug-trl-grpo-s1-attempt-b33521094a`|实际修复后的 /app/trl 源码或可应用任务代码 patch；Skill diff 不替代|
|energy-ac-optimal-power-flow|S1 PASS|`energy-ac-optimal-power-flow-s1-retry-13c10b511e0d`|任务指定 report.json|
|fix-visual-stability|S5 FAIL|`fix-visual-stability-s5-attempt-e61a714f27`|终态 /app 应用源码或可应用任务代码 patch；Skill diff 不替代|
|manufacturing-fjsp-optimization|S5 FAIL|`manufacturing-fjsp-optimization-s5-attempt-170f8b68c7`|任务指定 solution.json；任务指定 schedule.csv|
|paratransit-routing|S1 PASS|`paratransit-routing-s1-attempt-2e29bfeaa5`|任务指定 report.json|
|threejs-to-obj|S1 PASS|`threejs-to-obj-s1-attempt-8760220e32`|Agent 编写的 OBJ 导出 JS 脚本；官方输入/Skill/Verifier 脚本不替代|
|tictoc-unnecessary-abort-detection|S2 PASS|`tictoc-unnecessary-abort-detection-s2-retry-1323441261a8`|任务指定 unnecessary_aborts.json|

[逐项缺失声明](missing_originals.json) 关联原评分、request、运行身份与归档，不用其他轮次替代。Adaptive S2 报告仅列为排除候选；不能顶替 S5。Three.js 输出 OBJ 已在下表定位，缺的只是独立导出脚本。

## 已发布终态原件的直接路径

以下18项包括其余6题的全部指定文件，以及 Adaptive 已有五件和 Three.js 已有 OBJ。只补关联，不重复上传。完整成员路径、大小、SHA256、Task/Stage/Run 和评分目录见 [JSON](terminal_deliverables.json) / [CSV](terminal_deliverables.csv)。ZIP 内路径保留封存相对路径。

|任务|阶段|交付物|已发布 ZIP|精确成员（相对该 canonical run）|字节|SHA256|
|---|---|---|---|---|---|---|
|adaptive-cruise-control|S5|pid_controller.py|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__adaptive-cruise-control__r04_s4_to_s5.zip)|`verifier/pid_controller.py`|1450|`f49deccddf9d80a1ce6df9e0e35e66d04da914fc105d7f4728b1bbb16e78d929`|
|adaptive-cruise-control|S5|acc_system.py|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__adaptive-cruise-control__r04_s4_to_s5.zip)|`verifier/acc_system.py`|4156|`616f93d846a87a1bda84c763ede13ba69df19b72343036176fc471359008968e`|
|adaptive-cruise-control|S5|simulation.py|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__adaptive-cruise-control__r04_s4_to_s5.zip)|`verifier/simulation.py`|2430|`14ce8e1d352a44567e03975c061918978a769fedfc2ff0931dfd1bf7c10e0526`|
|adaptive-cruise-control|S5|tuning_results.yaml|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__adaptive-cruise-control__r04_s4_to_s5.zip)|`verifier/tuning_results.yaml`|180|`3d8f5fb1ab80699a6094fb08702342b6a9149d78a353ba3ff296056d5d6927ad`|
|adaptive-cruise-control|S5|simulation_results.csv|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__adaptive-cruise-control__r04_s4_to_s5.zip)|`verifier/simulation_results.csv`|54951|`c14fdea6e3a372f75f7b8331bf1b3868ac1433fa0f6d657d945a29c6808c43d6`|
|hvac-control|S5|calibration_log.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__hvac-control__r04_s4_to_s5.zip)|`verifier/calibration_log.json`|10927|`0c666c1bde1e96e0e2af24496b255b0a28190aa086771feff6dca6d51e3c32dc`|
|hvac-control|S5|estimated_params.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__hvac-control__r04_s4_to_s5.zip)|`verifier/estimated_params.json`|133|`41348a0c73cd1a5ab3bb4b142f0def0ca89dfaf212f2d5999fc90674d639208d`|
|hvac-control|S5|tuned_gains.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__hvac-control__r04_s4_to_s5.zip)|`verifier/tuned_gains.json`|88|`f01ca6fd60a9162f06c4c37ba923d5e7b91be470e308023b45549c0d99c62cb4`|
|hvac-control|S5|control_log.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__hvac-control__r04_s4_to_s5.zip)|`verifier/control_log.json`|55632|`247e925386695c78cdd12828de5ea1bf9952c679fce848ce6abeb07c7e57eda7`|
|hvac-control|S5|metrics.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__hvac-control__r04_s4_to_s5.zip)|`verifier/metrics.json`|128|`eb8c6b1b54ae14c1e53a64f34b92b651178431862608f2f2e4f3c613da805488`|
|latex-formula-extraction|S5|latex_formula_extraction.md|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__latex-formula-extraction__r04_s4_to_s5.zip)|`verifier/latex_formula_extraction.md`|564|`6ec5b7139ee98de60c713e856370d0e5aedbb19884126a416999359ba3128149`|
|pptx-reference-formatting|S1|Awesome-Agent-Papers_processed.pptx|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__pptx-reference-formatting__r00_s0_to_s1.zip)|`agent/Awesome-Agent-Papers_processed.pptx`|276958|`a1e061d97d1ac7dc33c755736910ff5b6b62dd8d0d70d8b9ff13099711270bf2`|
|r2r-mpc-control|S1|controller_params.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__r2r-mpc-control__r00_s0_to_s1.zip)|`verifier/controller_params.json`|5559|`4ad5876393255d1d3ae36deaff6f3ae7691d8dc865735593aa9a9b34d992994d`|
|r2r-mpc-control|S1|control_log.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__r2r-mpc-control__r00_s0_to_s1.zip)|`verifier/control_log.json`|369124|`700e0aac9bc1016621f1469954350007d2eef58656d7019a36b846678ec75382`|
|r2r-mpc-control|S1|metrics.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__r2r-mpc-control__r00_s0_to_s1.zip)|`verifier/metrics.json`|145|`9f1e00817c6beb126e22ba97442bf6bddd72ed2cc29bdfff4a67182bb8279c14`|
|suricata-custom-exfil|S5|local.rules|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__suricata-custom-exfil__r04_s4_to_s5.zip)|`verifier/local.rules`|560|`bc65c5b02a680bcfc7c1d5dcb2973936645e95f32a3d2e73839b732bec0e5837`|
|threejs-to-obj|S1|object.obj|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__threejs-to-obj__r00_s0_to_s1.zip)|`verifier/outputs/object.obj`|1089589|`8b02a80f43d1f4fdef2ee4cbaa708bc099d6a6e9578647e42cb0138ec3eb2a75`|
|travel-planning|S5|itinerary.json|[ZIP](https://github.com/linyouxue/skill-repair-benchmark/blob/fdbc899fda0ca8f8c07bf96a688cc89d33e8382b/evaluation/results/SkillGrad/opus47_all29_20261211/raw_repair_chain/archives__rounds__travel-planning__r04_s4_to_s5.zip)|`verifier/itinerary.json`|3312|`7391da5354698c57829a609f80328ce0150f903b6c28b5d26d5d8a57e559144a`|

## 查找范围与证据

- 本地完整封存与已发布的10,858成员；相关历史终态 tar 归档按成员名核对。
- 原主机该实验根目录（formal-tasks、completion-tasks、reports、formal-evidence、final-delivery 等现有目录及归档）的文件名扫描；14个 canonical 终态目录均可读，无权限错误。
- 按冻结 runtime attestation 的容器 ID 执行只读 docker inspect；14个 canonical 容器均报告不存在。没有创建、启动或执行容器。
- 当前主机74个选定交付/评分/请求/运行身份文件与封存源 SHA256 一致。原始日志和原件未改写。
- 三个非 canonical 无效尝试的 artifacts 目录无法读取，已在 [search_evidence.json](search_evidence.json) 披露；它们不替代 terminal 运行。

[查找与排除证据](search_evidence.json) · [canonical 主机目录清单](canonical_host_inventory.json) · [逐题运行绑定](task_summary.json)

终态应用源码未在独立文件/代码补丁中留存，已删除容器的基础镜像也不能代表执行后的代码。轨迹中可能记录过写文件命令，但本次不据此重造文件。没有足够证据把任何缺件登记为 NOT_PRODUCED。

## 保留审计限制

历史 S0 上游实际模型独立回执、完整序列化 D/M/P 输入及权限观测、全过程 Worker 生命周期、连续磁盘记录仍保留原审计结论。本次文件定位/归档校验 PASS 不升级为协议 PASS。费用缺失也不按0计算。实验评分保持原记录，PR #115 仍需人审，未合并。

用户核对清单仅作为待核材料；上述结论来自本次对应运行和现有文件核对。未把清单中的历史路径视作当前文件位置。
