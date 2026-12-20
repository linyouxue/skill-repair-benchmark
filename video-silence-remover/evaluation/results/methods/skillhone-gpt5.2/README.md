# SkillHone 冻结后的泛化测试

[第 3 轮冻结版](../../../../result/skillhone-gpt5.2/README.md)在三个泛化组各评测 3 题，每题 3 次，共 27 个题次。按同组三题合并计算每次正确率，再对三次取均值。三组等权平均为 **35.60%**。训练组 9 个题次另列。

[四组成绩对照](../../README.md) · [逐次索引](runs.csv) · [汇总 JSON](summary.json) · [证据核验明细](audit.csv)

## 证据与计分

- 采用 Tatu GPT-5.2 xhigh 和 OpenHands，最多 60 次父迭代，允许一次纯文本续答。泛化组 784 次请求均未记录推理强度，766 次成功响应全部回显 xhigh。本批按回显记录强度。
- 36 个题次均核实有 8 份 Skill 正文进入上下文，显式 Skill 调用数均为 0。35 次以结构化 `finish` 结束，group_01 的 case_03 第 1 次用满 60 步并交齐文件。
- 每次均交齐视频和剪辑清单。计分以 `run.json` 和 `verifier/intervals.json` 为准。原执行器的历史分数可能未包含复评，详见[核验明细](audit.csv)。
- 按[逐次索引](runs.csv)的 `path` 进入对应目录，在 `trajectory/` 查看轨迹。路径相对任务根目录。LLM 轨迹以 XZ 压缩，公开前移除本地路径、私有服务地址和凭据。

## group_01 · MIT 约 10 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vhr3d15-g01-c01-r01-retry2](group_01/case_01/run_01/run.json) | 9 | 3 | 5 | 9/17（52.94%） |
| case_01 | 2 | [vh16-g01-c01-r02-a002](group_01/case_01/run_02/run.json) | 10 | 2 | 9 | 10/21（47.62%） |
| case_01 | 3 | [vhr3d15-g01-c01-r03-retry2](group_01/case_01/run_03/run.json) | 6 | 6 | 21 | 6/33（18.18%） |
| case_02 | 1 | [vhr3d15-g01-c02-r01-retry1](group_01/case_02/run_01/run.json) | 3 | 0 | 16 | 3/19（15.79%） |
| case_02 | 2 | [vhr3d15-g01-c02-r02-retry2](group_01/case_02/run_02/run.json) | 3 | 0 | 16 | 3/19（15.79%） |
| case_02 | 3 | [vhr3d15-g01-c02-r03-retry1](group_01/case_02/run_03/run.json) | 3 | 0 | 4 | 3/7（42.86%） |
| case_03 | 1 | [vhr3d15-g01-c03-r01-retry3](group_01/case_03/run_01/run.json) | 2 | 6 | 3 | 2/11（18.18%） |
| case_03 | 2 | [vh16-g01-c03-r02-a001](group_01/case_03/run_02/run.json) | 4 | 4 | 6 | 4/14（28.57%） |
| case_03 | 3 | [vh16-g01-c03-r03-a001](group_01/case_03/run_03/run.json) | 5 | 3 | 8 | 5/16（31.25%） |

## group_02 · 东京大学约 20 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vhr3d15-g02-c01-r01-retry1](group_02/case_01/run_01/run.json) | 7 | 7 | 20 | 7/34（20.59%） |
| case_01 | 2 | [vhr3d15-g02-c01-r02-retry3](group_02/case_01/run_02/run.json) | 9 | 5 | 4 | 9/18（50.00%） |
| case_01 | 3 | [vh16-g02-c01-r03-a001](group_02/case_01/run_03/run.json) | 7 | 7 | 20 | 7/34（20.59%） |
| case_02 | 1 | [vh16-g02-c02-r01-a001](group_02/case_02/run_01/run.json) | 9 | 8 | 10 | 9/27（33.33%） |
| case_02 | 2 | [vh16-g02-c02-r02-a002](group_02/case_02/run_02/run.json) | 15 | 2 | 3 | 15/20（75.00%） |
| case_02 | 3 | [vhr3d15-g02-c02-r03](group_02/case_02/run_03/run.json) | 5 | 12 | 4 | 5/21（23.81%） |
| case_03 | 1 | [vhr3d15-g02-c03-r01-retry1](group_02/case_03/run_01/run.json) | 9 | 8 | 3 | 9/20（45.00%） |
| case_03 | 2 | [vhr3d15-g02-c03-r02-retry1](group_02/case_03/run_02/run.json) | 12 | 5 | 4 | 12/21（57.14%） |
| case_03 | 3 | [vhr3d15-g02-c03-r03](group_02/case_03/run_03/run.json) | 12 | 5 | 4 | 12/21（57.14%） |

## group_03 · MIT 约 20 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vh16-g03-c01-r01-a001](group_03/case_01/run_01/run.json) | 8 | 6 | 28 | 8/42（19.05%） |
| case_01 | 2 | [vh16-g03-c01-r02-a001](group_03/case_01/run_02/run.json) | 7 | 7 | 10 | 7/24（29.17%） |
| case_01 | 3 | [vh16-g03-c01-r03-a001](group_03/case_01/run_03/run.json) | 8 | 6 | 28 | 8/42（19.05%） |
| case_02 | 1 | [vh16-g03-c02-r01-a003](group_03/case_02/run_01/run.json) | 17 | 7 | 9 | 17/33（51.52%） |
| case_02 | 2 | [vhr3d15-g03-c02-r02-retry1](group_03/case_02/run_02/run.json) | 20 | 4 | 13 | 20/37（54.05%） |
| case_02 | 3 | [vhr3d15-g03-c02-r03-retry1](group_03/case_02/run_03/run.json) | 20 | 4 | 13 | 20/37（54.05%） |
| case_03 | 1 | [vhr3d15-g03-c03-r01-retry1](group_03/case_03/run_01/run.json) | 8 | 9 | 6 | 8/23（34.78%） |
| case_03 | 2 | [vh16-g03-c03-r02-a002](group_03/case_03/run_02/run.json) | 8 | 9 | 6 | 8/23（34.78%） |
| case_03 | 3 | [vhr3d15-g03-c03-r03-retry1](group_03/case_03/run_03/run.json) | 8 | 9 | 6 | 8/23（34.78%） |
