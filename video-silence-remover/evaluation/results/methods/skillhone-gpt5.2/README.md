# SkillHone 冻结后的泛化测试

[第 3 轮冻结版](../../../../result/skillhone-gpt5.2/README.md)在三个泛化组各评测 3 题，每题 3 次，共 27 个题次。按同组三题合并计算每次正确率，再对三次取均值。三组等权平均为 **28.10%**。训练组 9 个题次另列。

[四组成绩对照](../../README.md) · [逐次索引](runs.csv) · [汇总 JSON](summary.json) · [证据核验明细](audit.csv)

## 证据与计分

- 配置为 Tatu GPT-5.2 xhigh、OpenHands、最多 60 次父迭代、一次纯文本续答。按成功响应回显记录推理强度。泛化组 565 次请求均无推理强度字段，552 次成功响应全部回显 xhigh。
- 36 个题次均核实有 8 份 Skill 正文进入上下文。35 条可核查记录的显式 Skill 调用数均为 0，另 1 条中断，调用数未知。
- 每条分数以 `run.json` 和 `verifier/intervals.json` 为准。评分器超时后优先对原交付补验，原执行器记录可能含当时的零分或缺失值。保留 6 次完全缺交和 1 次只交视频的零分。
- 表中含停滞和中断记录，保留其分数供复核。group_01 的 case_03 第 3 次、group_02 的 case_02 第 2 次和 group_03 的 case_01 第 1 次从原容器补验，依次为 5/16、0/17、7/23。第二条缺少报告且视频在末次事件后仍有写入，第三条缺少完整结束记录。
- 索引路径相对任务根目录。轨迹归档范围、结束原因、评分来源和缺失项见核验明细。未完成或有异常的执行不作为正常训练样本发布。LLM 轨迹以 XZ 压缩，公开前移除本地路径、私有服务地址和凭据。

## group_01 · MIT 约 10 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vhr3d15-g01-c01-r01-retry2](group_01/case_01/run_01/run.json) | 9 | 3 | 5 | 9/17（52.94%） |
| case_01 | 2 | [vhr3d15-g01-c01-r02-retry3](group_01/case_01/run_02/run.json) | 0 | 12 | 0 | 0/12（0.00%） |
| case_01 | 3 | [vhr3d15-g01-c01-r03-retry2](group_01/case_01/run_03/run.json) | 6 | 6 | 21 | 6/33（18.18%） |
| case_02 | 1 | [vhr3d15-g01-c02-r01-retry1](group_01/case_02/run_01/run.json) | 3 | 0 | 16 | 3/19（15.79%） |
| case_02 | 2 | [vhr3d15-g01-c02-r02-retry2](group_01/case_02/run_02/run.json) | 3 | 0 | 16 | 3/19（15.79%） |
| case_02 | 3 | [vhr3d15-g01-c02-r03-retry1](group_01/case_02/run_03/run.json) | 3 | 0 | 4 | 3/7（42.86%） |
| case_03 | 1 | [vhr3d15-g01-c03-r01-retry3](group_01/case_03/run_01/run.json) | 2 | 6 | 3 | 2/11（18.18%） |
| case_03 | 2 | [vhr3d15-g01-c03-r02-retry3](group_01/case_03/run_02/run.json) | 0 | 8 | 0 | 0/8（0.00%） |
| case_03 | 3 | [vhr3d15-g01-c03-r03-retry2](group_01/case_03/run_03/run.json)（容器补验） | 5 | 3 | 8 | 5/16（31.25%） |

## group_02 · 东京大学约 20 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vhr3d15-g02-c01-r01-retry1](group_02/case_01/run_01/run.json) | 7 | 7 | 20 | 7/34（20.59%） |
| case_01 | 2 | [vhr3d15-g02-c01-r02-retry3](group_02/case_01/run_02/run.json) | 9 | 5 | 4 | 9/18（50.00%） |
| case_01 | 3 | [vhr3d15-g02-c01-r03-retry1](group_02/case_01/run_03/run.json) | 0 | 14 | 0 | 0/14（0.00%） |
| case_02 | 1 | [vhr3d15-g02-c02-r01-retry3](group_02/case_02/run_01/run.json)（停滞） | 5 | 12 | 4 | 5/21（23.81%） |
| case_02 | 2 | [vhr3d15-g02-c02-r02-retry2](group_02/case_02/run_02/run.json)（容器补验） | 0 | 17 | 0 | 0/17（0.00%） |
| case_02 | 3 | [vhr3d15-g02-c02-r03](group_02/case_02/run_03/run.json) | 5 | 12 | 4 | 5/21（23.81%） |
| case_03 | 1 | [vhr3d15-g02-c03-r01-retry1](group_02/case_03/run_01/run.json) | 9 | 8 | 3 | 9/20（45.00%） |
| case_03 | 2 | [vhr3d15-g02-c03-r02-retry1](group_02/case_03/run_02/run.json) | 12 | 5 | 4 | 12/21（57.14%） |
| case_03 | 3 | [vhr3d15-g02-c03-r03](group_02/case_03/run_03/run.json) | 12 | 5 | 4 | 12/21（57.14%） |

## group_03 · MIT 约 20 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vhr3d15-g03-c01-r01-retry2](group_03/case_01/run_01/run.json)（容器补验） | 7 | 7 | 9 | 7/23（30.43%） |
| case_01 | 2 | [vhr3d15-g03-c01-r02-retry1](group_03/case_01/run_02/run.json)（停滞） | 8 | 6 | 28 | 8/42（19.05%） |
| case_01 | 3 | [vhr3d15-g03-c01-r03-retry2](group_03/case_01/run_03/run.json) | 0 | 14 | 0 | 0/14（0.00%） |
| case_02 | 1 | [vhr3d15-g03-c02-r01-retry2](group_03/case_02/run_01/run.json) | 0 | 24 | 0 | 0/24（0.00%） |
| case_02 | 2 | [vhr3d15-g03-c02-r02-retry1](group_03/case_02/run_02/run.json) | 20 | 4 | 13 | 20/37（54.05%） |
| case_02 | 3 | [vhr3d15-g03-c02-r03-retry1](group_03/case_02/run_03/run.json) | 20 | 4 | 13 | 20/37（54.05%） |
| case_03 | 1 | [vhr3d15-g03-c03-r01-retry1](group_03/case_03/run_01/run.json) | 8 | 9 | 6 | 8/23（34.78%） |
| case_03 | 2 | [vhr3d15-g03-c03-r02-retry1](group_03/case_03/run_02/run.json) | 8 | 9 | 6 | 8/23（34.78%） |
| case_03 | 3 | [vhr3d15-g03-c03-r03-retry1](group_03/case_03/run_03/run.json) | 8 | 9 | 6 | 8/23（34.78%） |
