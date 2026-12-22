# MMG2Skill 冻结后的泛化测试

[第 1 轮冻结版](../../../../result/mmg2skill-gpt5.2/README.md) 在四个组各独立联跑 3 次，共 **12/12 次有效运行**。每次一个全新会话同时完成三台设备并交付答案文件；缺交保留整组分母。训练组 `group_00` 另列，不进入泛化均值。Baseline 对照采用 [三设备联跑 Baseline](../../joint/README.md)。

| 组 | 三次正确数 | 均值 ± 样本标准差 | Baseline | 增益 | 提高 |
|---|---|---:|---:|---:|---:|
| `group_00` | 102、102、101 | 96.83% ± 0.55 pp | 92.70% | +4.13 pp | 是 |
| `group_01` | 89、125、0 | 55.30% ± 49.88 pp | 93.28% | -37.98 pp | 否 |
| `group_02` | 0、0、105 | 33.33% ± 57.74 pp | 66.67% | -33.33 pp | 否 |
| `group_03` | 109、0、129 | 61.50% ± 53.82 pp | 57.88% | +3.62 pp | 是 |

## 泛化汇总（group_01–03）

- **等权平均正确率：50.04%**；Baseline **72.61%**；平均增益 **-22.57 pp**。
- **并计正确率：557/1089（51.15%）**；Baseline 795/1089（73.00%）；并计增益 **-21.85 pp**。
- 提高的组：group_03，共 **1/3** 组；有效泛化槽位 **9/9**。
- 等权平均按三个测试组各自三次的组内均值等权计算；并计正确率按三组合计正确数除以合计分母计算。
- 训练组 `group_00` 第 1 次复用第 1 轮选框训练记录，只归档计分一次；第 2、3 次为冻结版独立复跑。

[四组成绩对照](../../README.md) · [逐次索引](runs.csv) · [汇总 JSON](summary.json) · [轨迹核验表](audit.csv) · [修复证据](../../../../result/mmg2skill-gpt5.2/evidence/repair/README.md)

## group_00 · A 套设备 · 每设备 16 个接口（训练组）

设备：rtc / usbfs / cdrom。三次正确数为 102、102、101，均值 **96.83% ± 0.55 个百分点**（样本标准差）；Baseline 为 92.70%（+4.13 pp）。三次均使用冻结第 1 轮 Skill；提交文件数依次为 6、6、6。

| 次数 | 运行编号 | 正确数 / 总项 | 正确率 | 结束情况 |
|---:|---|---:|---:|---|
| 1 | [syzmm21-g00-rep01](group_00/run_01/run.json) | 102/105 | 97.14% | 提交 6 份文件；复用第 1 轮选框训练记录（只计一次）；模型正常结束（`end_turn`） |
| 2 | [syzmm21-g00-rep02](group_00/run_02/run.json) | 102/105 | 97.14% | 提交 6 份文件；模型正常结束（`end_turn`） |
| 3 | [syzmm21-g00-rep03](group_00/run_03/run.json) | 101/105 | 96.19% | 提交 6 份文件；模型正常结束（`end_turn`） |

## group_01 · A 套设备 · 每设备 20 个接口

设备：rtc / usbfs / cdrom。三次正确数为 89、125、0，均值 **55.30% ± 49.88 个百分点**（样本标准差）；Baseline 为 93.28%（-37.98 pp）。三次均使用冻结第 1 轮 Skill；提交文件数依次为 4、6、0。

| 次数 | 运行编号 | 正确数 / 总项 | 正确率 | 结束情况 |
|---:|---|---:|---:|---|
| 1 | [syzmm21-g01-rep01](group_01/run_01/run.json) | 89/129 | 68.99% | 提交 4 份文件；用满 60 步（`max_iterations`）；`structured_finish=false` |
| 2 | [syzmm21-g01-rep02](group_01/run_02/run.json) | 125/129 | 96.90% | 提交 6 份文件；用满 60 步（`max_iterations`）；`structured_finish=false` |
| 3 | [syzmm21-g01-rep03](group_01/run_03/run.json) | 0/129 | 0.00% | 未提交任何文件；用满 60 步（`max_iterations`）；`structured_finish=false` |

## group_02 · B 套设备 · 每设备 16 个接口

设备：floppy / video4linux / ptmx。三次正确数为 0、0、105，均值 **33.33% ± 57.74 个百分点**（样本标准差）；Baseline 为 66.67%（-33.33 pp）。三次均使用冻结第 1 轮 Skill；提交文件数依次为 0、0、6。

| 次数 | 运行编号 | 正确数 / 总项 | 正确率 | 结束情况 |
|---:|---|---:|---:|---|
| 1 | [syzmm21-g02-rep01](group_02/run_01/run.json) | 0/105 | 0.00% | 未提交任何文件；用满 60 步（`max_iterations`）；`structured_finish=false` |
| 2 | [syzmm21-g02-rep02](group_02/run_02/run.json) | 0/105 | 0.00% | 未提交任何文件；用满 60 步（`max_iterations`）；`structured_finish=false` |
| 3 | [syzmm21-g02-rep03](group_02/run_03/run.json) | 105/105 | 100.00% | 提交 6 份文件；模型正常结束（`end_turn`） |

## group_03 · B 套设备 · 每设备 20 个接口

设备：floppy / video4linux / ptmx。三次正确数为 109、0、129，均值 **61.50% ± 53.82 个百分点**（样本标准差）；Baseline 为 57.88%（+3.62 pp）。三次均使用冻结第 1 轮 Skill；提交文件数依次为 5、0、6。

| 次数 | 运行编号 | 正确数 / 总项 | 正确率 | 结束情况 |
|---:|---|---:|---:|---|
| 1 | [syzmm21-g03-rep01](group_03/run_01/run.json) | 109/129 | 84.50% | 提交 5 份文件；用满 60 步（`max_iterations`）；`structured_finish=false` |
| 2 | [syzmm21-g03-rep02](group_03/run_02/run.json) | 0/129 | 0.00% | 未提交任何文件；用满 60 步（`max_iterations`）；`structured_finish=false` |
| 3 | [syzmm21-g03-rep03](group_03/run_03/run.json) | 129/129 | 100.00% | 提交 6 份文件；用满 60 步（`max_iterations`）；`structured_finish=false` |

## 证据与计分

- Tatu GPT-5.2 xhigh 和 OpenHands，每题最多 60 次父迭代；12 次终评共 **700 次请求**，均显式指定 `xhigh`；**692 次成功响应**按协议回显 `xhigh`。失败请求计入实际请求数。
- 每次运行均预载 3 份冻结 Skill 正文，显式 Skill 调用均为 0 次。终评估计成本 $15.41509865。
- 12 次运行均通过轨迹与评分复验：`execution_ok=true`、`accepted=true`、`trajectory_validated=true`、`replay_verified=true`；以官方 `score.py` 整组模式从归档答案重放，得分与执行器记录一致。答案文件保留原字节；每条运行均补齐原生 `results.jsonl.xz`（无损 XZ）并可由 [`audit.csv`](audit.csv) 的哈希核验；所有新上传材料已移除私有服务地址与本地账户路径。
- 正常结束或预算耗尽却未提交文件的运行（`group_01` 第 3 次、`group_02` 第 1 次、`group_02` 第 2 次、`group_03` 第 2 次）均为 `execution_ok=true` 的缺交零分，按协议保留 0 分并计入分母，不属于异常早停。
- 三个原异常早停槽位已按新 attempt 重跑并直接替换，未保留旧异常轨迹；最终 12 条均为各槽位有效成绩。
- 五轮 MMG2Skill 候选快照、diff、原生请求/响应与逐请求审计见 [repair 证据](../../../../result/mmg2skill-gpt5.2/evidence/repair/README.md)；训练 5 轮与冻结终评共 16 条独立原生 `results.jsonl`（训练第 1 轮与冻结终评 `group_00` 第 1 次只计一次；训练证据目录另含 3 份额冻结重复副本，共 19 个归档副本）均已补齐。
- 正式 Baseline 四组三次正确数、合计与泛化指标见 [joint Baseline](../../joint/README.md) / [summary.json](../../joint/summary.json)。

