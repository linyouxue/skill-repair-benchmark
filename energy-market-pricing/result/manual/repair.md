# 电力市场定价人工 Skill 第 1 版

## 训练轨迹中的错误

指定 [诊断轨迹](https://github.com/linyouxue/skill-repair-benchmark/tree/8aa698b6535ae4503fcfa235d6c7fe29a8aa166e/energy-market-pricing/diagnosis) 为 `energy-flex-group-00-r02`。按 ATIF 的 step_id，第 24、38 步求解物理调度时两次触及 300 秒时限。第 40 步把相对间隙容差放宽到 0.03%，并允许未证明最优时继续使用当前可行解。第 45 步求解器报告扩容前目标上界 6,234,138.11644 美元、下界 6,232,859.38439 美元，仍相差约 1,278.73 美元。该次已满足放宽后的停止条件，无法据此确认物理启停计划最优。

[允许反馈](https://github.com/linyouxue/skill-repair-benchmark/blob/8aa698b6535ae4503fcfa235d6c7fe29a8aa166e/energy-market-pricing/diagnosis/outputs/allowed_feedback.json)显示，扩容前命中 107/2,869，扩容后命中 2,869/2,869。物理计划一旦有差异，结算可用的资源和报价都可能改变。因此，诊断优先检查整数调度精度。仅凭这次上下界差值，不能认定具体哪台机组或哪一档必然选错。

## 从原版修改的位置

| 文件 | 变化 |
|---|---|
| [economic-dispatch](skills/economic-dispatch/SKILL.md) | 在 Solver Selection 补入连续开机区间建模、共享燃料、绝对金额差和物理计划冻结条件。 |
| [dc-power-flow](skills/dc-power-flow/SKILL.md) | 增加按需加入输电约束的用法。调用方负责按公开市场规则建模。 |
| [security_dc.py](skills/dc-power-flow/scripts/security_dc.py) | 对连通的无损直流网络按拓扑做稀疏分解，逐轮检查所有时段和状态，添加越限及临界线路的约束。求解后报告绝对间隙和最大越限量。 |
| [locational-marginal-prices](skills/locational-marginal-prices/SKILL.md) | 说明按小时和功率单位换算对偶值，跨网络状态汇总结算价格，再用小负荷扰动检验符号和量级。该项是修正原文示例，指定轨迹已采用跨状态求和。 |

保留原始 power-flow-data、其他脚本及参考文件。修复不包含固定机组决策、目标节点、参考价格、答案或评分脚本，未修改题面、数据、GT 或 verifier。[逐文件差异](skill.diff)

## 验证范围

先在含平行支路和单线停运的小网络上验证拥塞、启停和半小时价格，并以负荷扰动复算。随后使用训练输入校验 4 种网络状态下 3 个时段的节点功率平衡和线路灵敏度。以上仅验证通用计算模块。

正式实验仅用 `group_00`。同一份人工 Skill 在北大服务器并行运行 3 次，使用 Tatu GPT-5.2 xhigh 与 OpenHands，每次最多 60 步、允许一次纯文本续答。每次的分母均为 5,738。正常零分计入均值。基础设施故障和无效提前结束按项目规则处理。三次全部命中才算本次训练实验达到目标。结果不代表未测泛化组的表现。
