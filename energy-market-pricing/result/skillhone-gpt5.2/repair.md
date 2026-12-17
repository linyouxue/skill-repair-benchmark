# 电力市场定价的五轮修复

## 诊断依据

[训练组原始轨迹](../../diagnosis/README.md) `energy-flex-group-00-r02` 在扩容前答对 107/2,869 项，扩容后答对 2,869/2,869 项。保持其他机组的启停计划不变，强制调峰站停机后重算，扩容前的电价保留两位小数后与模型报告逐项一致。[停机对照](../../tools/check_station.py)

SkillHone 每轮沿用上一轮的候选版本，仅使用 group_00 的轨迹和反馈。训练满分即停，最多五轮。本次五轮全部完成，按训练正确率最高、同分取最早轮的规则冻结[第 2 轮的四份 Skill](skills/)。[选版记录](selection.json)列出逐轮提交、命中数及完整包摘要。[文件清单](skill_manifest.json)可用于核验冻结版。

## 各轮改动与训练成绩

| 轮次 | 主要改动 | 扩容前 / 2,869 | 扩容后 / 2,869 | 正确率 | 运行记录 |
|---|---|---:|---:|---:|---|
| 1 | 补充[节点边际电价](skills/locational-marginal-prices/SKILL.md)的结算步骤 | 0 | 0 | 0.00% | [eh14-g00-r01](evidence/train/round_01/run.json) |
| 2 | 补充[电网数据读取](skills/power-flow-data/SKILL.md)、机组状态、爬坡、停运和备用约束 | 1,913 | 2,869 | 83.34% | [eh15-g00-r02](evidence/train/run_01/run.json) |
| 3 | 补充并行线路、快速启动机组和多状态定价 | 0 | 0 | 0.00% | [eh15-g00-r03](evidence/train/round_03/run.json) |
| 4 | 在直流潮流和经济调度两份 Skill 中增加功率平衡与不可行约束检查 | 1,913 | 2,869 | 83.34% | [eh15-g00-r04](evidence/train/round_04/run.json) |
| 5 | 补充停运场景的平衡约束和对偶价格处理 | 1,913 | 2,869 | 83.34% | [eh15-g00-r05](evidence/train/round_05/run.json) |

第 1 轮交付的电价均为 0。第 3 轮用完 60 步未交卷。第 4 轮交卷后等待求解，执行器判为 `stuck`，复评已有报告得 4,782/5,738。第 2、4、5 轮均错在扩容前的同一批 956 个节点。

## 冻结后的分组结果

第 2 轮增加了处理初始机组状态、爬坡和启停约束的说明。第 3 至 5 轮的改动只用于记录修复过程，未纳入冻结包。

[训练组](README.md)第 1 次复用第 2 轮选版记录，其余两次和[三组泛化测试](../../evaluation/results/methods/skillhone-gpt5.2/README.md)均独立运行。训练均值为 **94.45%**，比原始 Skill 高 10.49 个百分点。三个泛化组均值分别为 **100.00%、0.00%、66.67%**，等权平均 **55.56%**，与原始 Skill 持平。[四组对照](../../evaluation/results/README.md)

## 证据核验

五轮修复和评测均配置 GPT-5.2 xhigh。第 1 轮训练评测的请求只记录了模型，60 条成功响应均回显 xhigh。该轮仅用于展示修复过程。第 2 至 5 轮训练评测的请求均记录 xhigh。

五轮训练和冻结版 12 次评测共用一条记录，共 16 条独立轨迹。冻结版的 594 次请求均显式指定 GPT-5.2 xhigh。每次预载四份 Skill 正文，显式调用均为 0 次。冻结版 8 份报告逐份通过 GT 复评，其余 4 次用完 60 步未交卷，记 0 分。

[逐次成绩](../../evaluation/results/methods/skillhone-gpt5.2/runs.csv)与[轨迹核验表](../../evaluation/results/methods/skillhone-gpt5.2/audit.csv)只统计冻结版 12 次，路径相对任务根目录。[分组汇总](../../evaluation/results/methods/skillhone-gpt5.2/summary.json)
