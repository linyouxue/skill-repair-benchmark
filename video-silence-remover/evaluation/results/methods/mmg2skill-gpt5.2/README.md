# MMG2Skill 第 3 轮泛化结果

三组等权泛化均值为 **29.54%**。训练组 9 个题次另列，三个泛化组共 27 个有效题次。

[四组成绩对照](../../README.md) · [逐次索引](runs.csv) · [汇总 JSON](summary.json) · [证据核验明细](audit.csv)

## 证据与计分

- GPT-5.2 xhigh，最多 60 次父迭代，允许一次纯文本续答。全部 36 个题次共 1,810 次实际请求均明确 xhigh，1,797 次成功响应回显 xhigh。
- 36 个题次均验证预载 7 份 Skill 正文，原生调用数为 0。26 次结构化结束，10 次用满预算。
- 31 个题次交齐视频和报告，2 个正常预算耗尽缺交，3 个未完整交付。按原评分器计分。
- 完整轨迹通过逐次索引定位。LLM 与结果轨迹以 XZ 压缩，公开前移除私有地址和凭据。

## group_01 · MIT 约 10 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vmm21-final-g01-c01-r01-a02](group_01/case_01/run_01/run.json) | 9 | 3 | 5 | 9/17（52.94%） |
| case_01 | 2 | [vmm21-final-g01-c01-r02-a02](group_01/case_01/run_02/run.json) | 9 | 3 | 3 | 9/15（60.00%） |
| case_01 | 3 | [vmm21-final-g01-c01-r03-a03](group_01/case_01/run_03/run.json) | 9 | 3 | 4 | 9/16（56.25%） |
| case_02 | 1 | [vmm21-final-g01-c02-r01-a03](group_01/case_02/run_01/run.json) | 1 | 2 | 2 | 1/5（20.00%） |
| case_02 | 2 | [vmm21-final-g01-c02-r02-a08](group_01/case_02/run_02/run.json) | 0 | 3 | 0 | 0/3（0.00%） |
| case_02 | 3 | [vmm21-final-g01-c02-r03-a02](group_01/case_02/run_03/run.json) | 0 | 3 | 0 | 0/3（0.00%） |
| case_03 | 1 | [vmm21-final-g01-c03-r01-a04](group_01/case_03/run_01/run.json) | 2 | 6 | 2 | 2/10（20.00%） |
| case_03 | 2 | [vmm21-final-g01-c03-r02-a02](group_01/case_03/run_02/run.json) | 0 | 8 | 8 | 0/16（0.00%） |
| case_03 | 3 | [vmm21-final-g01-c03-r03-a02](group_01/case_03/run_03/run.json) | 2 | 6 | 2 | 2/10（20.00%） |

## group_02 · 东京大学约 20 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vmm21-final-g02-c01-r01-a04](group_02/case_01/run_01/run.json) | 3 | 11 | 4 | 3/18（16.67%） |
| case_01 | 2 | [vmm21-final-g02-c01-r02-a02](group_02/case_01/run_02/run.json) | 3 | 11 | 4 | 3/18（16.67%） |
| case_01 | 3 | [vmm21-final-g02-c01-r03-a03](group_02/case_01/run_03/run.json) | 0 | 14 | 0 | 0/14（0.00%） |
| case_02 | 1 | [vmm21-final-g02-c02-r01-a02](group_02/case_02/run_01/run.json) | 12 | 5 | 3 | 12/20（60.00%） |
| case_02 | 2 | [vmm21-final-g02-c02-r02-a08](group_02/case_02/run_02/run.json) | 5 | 12 | 4 | 5/21（23.81%） |
| case_02 | 3 | [vmm21-final-g02-c02-r03-a02](group_02/case_02/run_03/run.json) | 4 | 13 | 4 | 4/21（19.05%） |
| case_03 | 1 | [vmm21-final-g02-c03-r01-a08](group_02/case_03/run_01/run.json) | 12 | 5 | 2 | 12/19（63.16%） |
| case_03 | 2 | [vmm21-final-g02-c03-r02-a02](group_02/case_03/run_02/run.json) | 14 | 3 | 2 | 14/19（73.68%） |
| case_03 | 3 | [vmm21-final-g02-c03-r03-a03](group_02/case_03/run_03/run.json) | 7 | 10 | 4 | 7/21（33.33%） |

## group_03 · MIT 约 20 分钟

| 题号 | 次数 | 运行编号 | 命中 | 漏删 | 多删 | 区间正确率 |
|---|---:|---|---:|---:|---:|---:|
| case_01 | 1 | [vmm21-final-g03-c01-r01-a03](group_03/case_01/run_01/run.json) | 6 | 8 | 1 | 6/15（40.00%） |
| case_01 | 2 | [vmm21-final-g03-c01-r02-a02](group_03/case_01/run_02/run.json) | 9 | 5 | 28 | 9/42（21.43%） |
| case_01 | 3 | [vmm21-final-g03-c01-r03-a08](group_03/case_01/run_03/run.json) | 7 | 7 | 4 | 7/18（38.89%） |
| case_02 | 1 | [vmm21-final-g03-c02-r01-a02](group_03/case_02/run_01/run.json) | 6 | 18 | 3 | 6/27（22.22%） |
| case_02 | 2 | [vmm21-final-g03-c02-r02-a09](group_03/case_02/run_02/run.json) | 11 | 13 | 5 | 11/29（37.93%） |
| case_02 | 3 | [vmm21-final-g03-c02-r03-a03](group_03/case_02/run_03/run.json) | 0 | 24 | 0 | 0/24（0.00%） |
| case_03 | 1 | [vmm21-final-g03-c03-r01-a02](group_03/case_03/run_01/run.json) | 0 | 17 | 0 | 0/17（0.00%） |
| case_03 | 2 | [vmm21-final-g03-c03-r02-a02](group_03/case_03/run_02/run.json) | 0 | 17 | 3 | 0/20（0.00%） |
| case_03 | 3 | [vmm21-final-g03-c03-r03-a09](group_03/case_03/run_03/run.json) | 3 | 14 | 1 | 3/18（16.67%） |
