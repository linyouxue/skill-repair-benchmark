# 电力市场定价的五轮修复

## 诊断依据

[训练组原始轨迹](../../diagnosis/README.md) `energy-flex-group-00-r02` 在扩容前答对 107/2,869 项，扩容后答对 2,869/2,869 项。保持其他机组的启停计划不变，强制调峰站停机后重算，扩容前的电价保留两位小数后与模型报告逐项一致。[停机对照](../../tools/check_station.py)

SkillHone 每轮沿用上一轮的候选版本，仅使用 group_00 的轨迹和反馈。训练满分即停，最多五轮。本次五轮全部完成，冻结[第 5 轮的四份 Skill](skills/)。[选版记录](selection.json)列出逐轮提交、命中数及完整包摘要。[文件清单](skill_manifest.json)可用于核验冻结版。

## 各轮改动与训练成绩

| 轮次 | 主要改动 | 扩容前 / 2,869 | 扩容后 / 2,869 | 正确率 | 运行记录 |
|---|---|---:|---:|---:|---|
| 1 | 补充[节点边际电价](skills/locational-marginal-prices/SKILL.md)的结算步骤 | 0 | 0 | 0.00% | [eh14-g00-r01](evidence/train/round_01/run.json) |
| 2 | 补充[电网数据读取](skills/power-flow-data/SKILL.md)、机组状态、爬坡、停运和备用约束 | 1,913 | 2,869 | 83.34% | [eh15-g00-r02](evidence/train/round_02/run.json) |
| 3 | 补充并行线路、快速启动机组和多状态定价 | 0 | 0 | 0.00% | [eh15-g00-r03](evidence/train/round_03/run.json) |
| 4 | 在[直流潮流](skills/dc-power-flow/SKILL.md)和[经济调度](skills/economic-dispatch/SKILL.md)中增加功率平衡与不可行约束检查 | 1,913 | 2,869 | 83.34% | [eh15-g00-r04](evidence/train/round_04/run.json) |
| 5 | 补充停运场景的平衡约束和对偶价格处理 | 1,913 | 2,869 | 83.34% | [eh15-g00-r05](evidence/train/round_05/run.json) |

第 1 轮交付的电价均为 0。第 3 轮用完 60 步未交卷。第 4 轮交卷后等待求解，执行器判为 `stuck`，复评已有报告得 4,782/5,738。第 2、4、5 轮均错在扩容前的同一批 956 个节点。

## 冻结后的分组结果

| 分组 | 快照 | 负荷 | 命中数 | 正确率 | 运行记录 |
|---|---|---:|---:|---:|---|
| group_00（训练） | A | 96.5% | 4,782/5,738 | 83.34% | [eh15-g00-r05](evidence/train/round_05/run.json) |
| group_01 | A | 101.5% | 5,738/5,738 | 100.00% | [eh15-g01-r05](../../evaluation/results/methods/skillhone-gpt5.2/group_01/run_01/run.json) |
| group_02 | B | 96.5% | 0/5,738 | 0.00% | [eh15-g02-r05](../../evaluation/results/methods/skillhone-gpt5.2/group_02/run_01/run.json) |
| group_03 | B | 101.5% | 5,738/5,738 | 100.00% | [eh15-g03-r05](../../evaluation/results/methods/skillhone-gpt5.2/group_03/run_01/run.json) |

训练组复用第 5 轮的评测。三个泛化组各运行一次，group_02 用完 60 步未交卷。泛化均值为 **66.67%（11,476/17,214）**，比[原始 Skill 每组三次的均值](../../evaluation/results/README.md)高 11.11 个百分点。每个泛化组只有一次观测。

## 证据核验

五轮修复和评测均配置 GPT-5.2 xhigh。第 1 轮评测的请求只记录了模型，60 条成功响应均回显 xhigh。第 2–5 轮评测与三个泛化组的请求均记录 xhigh。逐条核实 OpenHands 已预载四份 Skill 正文，显式调用均为 0 次。

[四组逐次索引](../../evaluation/results/methods/skillhone-gpt5.2/runs.csv)与[八条轨迹核验表](../../evaluation/results/methods/skillhone-gpt5.2/audit.csv)中的路径均相对任务根目录。每条记录包含运行配置、ACP、ATIF、LLM 请求响应、训练行与评分。请求响应和训练行采用 XZ 压缩，服务地址和本机账户路径已脱敏。6 份报告均通过对应组的 GT 复评，2 次缺交按 0 分计。[分组汇总](../../evaluation/results/methods/skillhone-gpt5.2/summary.json)
