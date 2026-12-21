# 电力市场定价的五轮 MMG2Skill 修复

## 诊断与选版

从 [group_00 原始 Skill 失败轨迹](../../diagnosis/README.md)（`energy-flex-group-00-r02`，2,976/5,738）起步。该次扩容前答对 107/2,869 项，扩容后全部答对。每轮使用上一轮候选、训练轨迹以及允许的逐项评分反馈，调用原生 Analyzer 和 Refiner 更新 Skill。五轮均只使用训练题，未达到满分。按训练正确率最高、同分取最早轮冻结第 5 轮。原始 Skill 中的脚本和参考文档逐字节保留。

## 各轮修复与训练成绩

| 轮次 | 改写的 Skill 正文数量 | 扩容前 / 2,869 | 扩容后 / 2,869 | 正确率 | 运行记录 |
|---|---:|---:|---:|---:|---|
| [第 1 轮](evidence/repair/round-01/round.json) | 4 | 0 | 0 | 0.00% | [emmg-train-r01](evidence/train/round_01/run.json) |
| [第 2 轮](evidence/repair/round-02/round.json) | 4 | 21 | 21 | 0.73% | [emmg-train-r02-a01](evidence/train/round_02/run.json) |
| [第 3 轮](evidence/repair/round-03/round.json) | 2 | 20 | 19 | 0.68% | [emmg-train-r03](evidence/train/round_03/run.json) |
| [第 4 轮](evidence/repair/round-04/round.json) | 4 | 0 | 0 | 0.00% | [emmg-train-r04-a05](evidence/train/round_04/run.json) |
| [第 5 轮](evidence/repair/round-05/round.json) | 4 | 22 | 21 | **0.75%** | [emmg-train-r05](evidence/train/run_01/run.json) |

每轮保留根因分析、实际改写文件、完整候选、成功的模型请求和响应，以及训练运行原件。原生 MMG2Skill 源码版本为 `c12d8b1e8998ed76bad2ab85425959f44ca085b8`。修复使用 GPT-5.2 xhigh，每次请求输出上限为 128,000 token。25 次成功响应均正常结束，合计 3,083,797 token。[修复请求核验](evidence/repair/request-audit.json) · [选版记录](selection.json) · [第 5 轮完整冻结 Skill](skills/)

## 冻结后评测

每组运行三次，训练第 1 次使用第 5 轮选版评测，其余 11 次独立执行。训练均值 33.58%，三个泛化组均值分别为 33.33%、33.33%、0.00%，等权平均 22.22%。所有 12 次均经对应组 GT 复评。4 次提交报告，8 次正常结束但未提交，计 0 分。

冻结后的 654 次模型请求均显式使用 GPT-5.2 xhigh，653 次成功响应均回显 xhigh。每次预载四份 Skill 正文，显式调用均为 0。

[逐次成绩](../../evaluation/results/methods/mmg2skill-gpt5.2/runs.csv) · [轨迹核验](../../evaluation/results/methods/mmg2skill-gpt5.2/audit.csv) · [各组结果](../../evaluation/results/methods/mmg2skill-gpt5.2/summary.json)
