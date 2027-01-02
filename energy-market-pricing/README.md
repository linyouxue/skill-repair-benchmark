# 电力市场定价

[WML](result/wml-gpt5.2/skills/) [有效 12/12](evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 11.11%。[SkillTTA](result/skilltta-gpt5.2/skills/) [有效 12/12](evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 33.54%。

基于 SkillsBench 的 `energy-market-pricing`。指定线路扩容 20% 前后，分别安排三个时段的机组启停、调峰站档位和储能，按共享启动燃料和结算规则计算中间半小时的节点电价。每题提交一份 `report.json`。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | 训练题面、4 份原始 Skill 和 group_00 的电网输入 |
| [diagnosis](diagnosis/README.md) | group_00 第 1 次有效运行的题面、输入、三种轨迹、实际报告和允许反馈 |
| [evaluation](evaluation/README.md) | [group_00 训练组](evaluation/group_00/)、三道受控泛化题和单题导出入口 |
| [verifier](verifier/) | 节点电价评分器和训练题的参考电价 |
| [result](result/README.md) | 原始 Skill、训练运行证据和修复结果提交方式 |
| [evaluation/results](evaluation/results/README.md) | 各次成绩、轨迹和运行索引 |
| [source](source/README.md) | 两份电网、机组参数、市场规则和 GT 的来源 |

## 训练与泛化测试

| 数据集 | 快照与线路两端节点 | 负荷水平 | 净负荷（MW） | 线路容量（MW） | GT 项数 | 相对训练组的变化 |
|---|---|---:|---:|---:|---:|---|
| group_00（train） | A · 64–1501 | 96.5% | 139,769.6929 | 312 → 374.4 | 5,738 | 修复和选版 |
| group_01 | A · 64–1501 | 101.5% | 147,011.6459 | 312 → 374.4 | 5,738 | 只提高负荷 |
| group_02 | B · 2478–1989 | 96.5% | 139,769.6929 | 219 → 262.8 | 5,738 | 只换快照及其目标线路 |
| group_03 | B · 2478–1989 | 101.5% | 147,011.6459 | 219 → 262.8 | 5,738 | 同时改变两项 |

- **用电负荷**比较 00 与 01、02 与 03。两份快照都以 144,839.06 MW 为基准。高低档相差 7,241.953 MW。同一快照内仅按比例改变母线有符号有功负荷，节点分布不变。
- **电网快照及其目标线路**比较 00 与 02、01 与 03。固定总负荷，更换网络、目标线路、停运清单、储能与调峰站位置及关联机组参数。它们共同构成快照因素。两份快照使用各自的原生编号，跨快照按组比较正确率。
- 四组均有 2,869 个节点、4,582 条支路、510 台原有机组、8 套储能和 1 座可停机或选择三档之一的调峰站。12 台原有机组参与启停决策。三个时段共用 14 份启动燃料，每个时段最多启动 3 台。每一时段的调度必须同时满足完整电网和三张单线停运图的约束。调峰站档位和燃料用量由求解决定。

四题共 22,952 项，训练 5,738 项，泛化测试 17,214 项。诊断仅使用 group_00 第 1 次有效运行 `energy-flex-group-00-r02`，得分 **2,976/5,738（51.86%）**。这条记录在查看 baseline 后选定，来自第二次试跑，已计入三次训练运行。泛化均值仅统计 group_01–03。

[MMG2Skill 第 5 轮冻结版](result/mmg2skill-gpt5.2/README.md)每组各 3 次，训练均值 **33.58%**，泛化均值 **22.22%**，较原始 Skill 下降 33.33 个百分点。[评测结果](evaluation/results/methods/mmg2skill-gpt5.2/README.md)

## 同学接入

先用[指定轨迹](diagnosis/README.md)诊断，仅在 group_00 验证修复和选版。冻结完整 Skill 后由评测侧分别导出三道测试题。以导出目录的父级作为 `tasks_root`，仅向模型提供当题题面和环境。GT、其他轨迹和测试反馈由评测侧保管。

```bash
python energy-market-pricing/evaluation/prepare_task.py --split train --output /tmp/energy-g0/tasks/energy-market-pricing
python energy-market-pricing/evaluation/prepare_task.py --split group_01 --output /tmp/energy-g1/tasks/energy-market-pricing
```

## 评分

**每组正确率 = 命中项数 ÷ 5,738。** 扩容前、后各 2,869 项，四组合计 22,952 项。按场景和原生节点编号匹配，价格绝对误差不超过 0.01 美元/MWh 得 1 分。漏报、重复和无效值只影响该场景的对应节点。成本、拥塞等字段仍需提交，最终得分只计节点电价。

原始 Skill 和 [SkillHone 第 2 轮冻结版](result/skillhone-gpt5.2/README.md)均为每组 1 题、每题 3 次。训练组平均正确率从 **83.95%** 提高至 **94.45%**。三个泛化组等权平均均为 **55.56%**，只提高负荷和只换快照两组的变化幅度相同、方向相反。[各组成绩](evaluation/results/README.md)

[人工修复 R1](result/manual/README.md)正式评测中训练组与三个泛化组各三次，均为 5,738/5,738，泛化均值 **100.00%**，较原始 Skill 提高 44.44 个百分点。[详细结果](evaluation/results/methods/manual/README.md)
