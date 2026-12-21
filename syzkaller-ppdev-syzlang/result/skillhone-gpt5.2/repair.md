# syzkaller 设备接口的五轮修复

## 诊断依据

使用 [group_00 的公开诊断材料](../../diagnosis/README.md)（实时时钟、USB 设备文件系统、光驱三份历史记录），由 Tatu GPT-5.2 xhigh 执行原生 SkillHone 修复。每轮沿用上一轮候选，仅在训练组 `group_00` 联跑一次，满分 105/105 才早停，最多五轮。五轮均未满分，按训练正确数最高、同分取最早轮冻结[第 1 轮的三份 Skill](skills/)。

[选版记录](selection.json) 列出逐轮提交、命中数、结束情况与完整包摘要；[文件清单](skill_manifest.json) 可用于核验冻结版。

## 各轮改动与训练成绩

| 轮次 | 主要改动 | 正确数 / 总项 | 正确率 | 结束情况 | 运行记录 |
|---:|---|---:|---:|---|---|
| 1 | 重写三份 Skill，集中说明 syzlang 声明、ioctl 编解码与常量提取流程 | 84/105 | 80.00% | `end_turn`；提交六份文件 | [记录](evidence/train/run_01/run.json) |
| 2 | 把架构顺序调整为 `amd64, 386`，并澄清 ioctl 方向与 C 原始参数类型 | 84/105 | 80.00% | `end_turn`；提交六份文件 | [记录](evidence/train/round_02/run.json) |
| 3 | 同步提取脚本中的架构顺序，区分按值参数的 `int32` 与 `intptr` 建模 | 84/105 | 80.00% | `end_turn`；提交六份文件 | [记录](evidence/train/round_03/run.json) |
| 4 | 调整多架构常量的逗号后空格，并补充 compat 32 位与按值参数易错点 | 84/105 | 80.00% | `end_turn`；提交六份文件；`structured_finish=false`（纯文本续答保护耗尽） | [记录](evidence/train/round_04/run.json) |
| 5 | 恢复逗号后空格的常量格式，补充指针与 `unsigned long` 的说明 | 84/105 | 80.00% | `end_turn`；提交六份文件 | [记录](evidence/train/round_05/run.json) |

五轮正确数相同，按最早轮规则冻结第 1 轮。第 4 轮模型以普通文本结束（`structured_finish=false`，纯文本续答保护耗尽），但已交齐六份答案并按官方评分器得 84/105；按同一规则保留为有效记录并注明。

冻结版的全部成绩不复用其余修复轮次。第 1 轮训练记录同时用作冻结版 `group_00` 第 1 次；未选中的第 2–5 轮记录只用于展示修复过程。

## 冻结后的结果

冻结版在四组各独立联跑 3 次，其中训练组 `group_00` 三次为 84、84、83（均值 79.68%，样本标准差 0.55 个百分点）。三个泛化组等权平均 **75.16%**，原始 Skill Baseline 为 61.58%，平均增益 **+13.58 个百分点**；三组并计 **813/1089（74.66%）**，Baseline 为 667/1089（61.25%）。[训练组汇总](README.md) · [逐次泛化结果](../../evaluation/results/methods/skillhone-gpt5.2/README.md)

## 证据核验

五轮训练与冻结版 12 次联合评测共 16 条独立轨迹（训练第 1 轮即冻结版 `group_00` 第 1 次），均为 Tatu GPT-5.2 xhigh、OpenHands、每步最多 60 次父迭代和一次纯文本续答保护。冻结版 12 次的 635 次请求均显式指定 xhigh，623 次成功响应回显 xhigh；每次预载 3 份 Skill 正文，显式调用均为 0 次。每次运行保留实际提交答案、官方评分、执行器记录、ATIF、ACP 和完整 LLM 请求响应；LLM 轨迹使用无损 XZ 压缩，并已移除私有服务地址与本地账户路径。

[逐次索引](../../evaluation/results/methods/skillhone-gpt5.2/runs.csv) · [轨迹核验表](../../evaluation/results/methods/skillhone-gpt5.2/audit.csv) · [汇总 JSON](../../evaluation/results/methods/skillhone-gpt5.2/summary.json)
