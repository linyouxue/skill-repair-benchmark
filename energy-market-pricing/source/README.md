# 电网与 GT 来源

快照 A 来自 SkillsBench 的 `energy-market-pricing`。原始题面、环境、网络、四份 Skill、参考程序与官方 verifier 都按固定提交保留。原题面、网络、Dockerfile 和官方 verifier 仅在 [upstream](upstream/) 保留作来源复核。训练组使用 group_00 的电网与新版统一规则。对应的 Git blob 记录在清单里。[SkillsBench 原题](https://github.com/benchflow-ai/skillsbench/tree/b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af/tasks/energy-market-pricing) · [来源清单](snapshot.json)

快照 B 来自 IEEE PES PGLib-OPF v23.07 的 PEGASE 2869 节点典型工况。该算例是模拟电网，使用独立的原生节点编号。按原作者要求引用 S. Fliscounakis、P. Panciatici、F. Capitanescu 和 L. Wehenkel（2013）。原 MATPOWER 文件保留作者署名、说明和 CC BY 4.0 许可。[固定版本](https://github.com/power-grid-lib/pglib-opf/blob/dc6be4b2f85ca0e776952ec22cbd4c22396ea5a3/pglib_opf_case2869_pegase.m) · [论文](https://doi.org/10.1109/TPWRS.2013.2251015) · [原件](pglib/pglib_opf_case2869_pegase.m) · [许可](pglib/LICENSE)

转换 B 时保留其母线、支路、机组和报价表。为沿用训练题的备用约束，按两个快照共有的 510 个互不重复的机组线性报价一一匹配原题备用上限，并沿用系统备用需求 5,923.5 MW。A、B 的原生净负荷分别为 144,839.06 和 132,437.35 MW。各自按比例归一到 A 的系统总量，再施加两档负荷。每组只在反事实出清时给指定支路的 RATE_A 乘以 1.2。[转换脚本](../tools/snapshots.py)

## 机组和市场规则

[12 台机组的启停参数](ucjl_units.json)来自 [UnitCommitment.jl 的 2017-01-01 日算例](https://axavier.org/UnitCommitment.jl/0.4/instances/matpower/case2869pegase/2017-01-01.json.gz)。来源与引用见[实例说明](https://axavier.org/UnitCommitment.jl/0.4/instances/README.md)、[UnitCommitment.jl](https://doi.org/10.5281/zenodo.4269874)、[MATPOWER](https://doi.org/10.1109/TPWRS.2010.2051168) 和 [PEGASE 算例](https://arxiv.org/abs/1603.01533)。

[转换程序](../tools/offers.py)通过报价将同一组机组映射到两份快照。按额定容量缩放出力限制及启动费，取缩放后启动费的 35% 计入 2.5 小时的实验窗口。沿用原始最短开机时间、启动延迟分档，假定初始停机时间等于最短停机时间。每小时空载费取额定 MW 乘以 1.5 美元，7 台最短开机时间为 1 小时的机组可按快速启动规则结算。

三时段负荷倍率、爬坡与储能参数、停运清单、每段启动上限、调峰电站和共享燃料账单是实验设定。站址随快照确定，小、中、大三档合同和共用燃料规则在四组中固定。选择相关参数时已用离线参考求解检查过扩容能否影响启停与电价，所有参数均在[公开规则](../evaluation/public_rules.md)和各组输入中给出。未按模型得分调整某一组的 GT。

## 参考答案和唯一性

GT 来自对公开规则的数值求解，未使用人工标注或历史模型输出。每个场景先用[混合整数优化](../tools/dispatch.py)和[共享燃料约束](../tools/flex.py)联合确定物理计划。排除整套已选启停及档位方案后再次求解，比较备选方案的成本下界与已选成本。随后固定启停计划，更新快速启动机组和调峰站报价，联合优化三个时段的结算。取中间半小时负荷平衡的边际值，并按时长换算成美元/MWh，保留八位小数。

[第二套结算实现](../tools/crosscheck.py)直接按逐份燃料计算可避免费用，使用[各拓扑独立的相角方程](../tools/explicit_lp.py)复算。两种实现共用同一物理计划及 HiGHS 求解器。另在目标线路首端对中间时段负荷做正负小扰动，核对两侧成本差分与该节点电价。

[电价唯一性检查](../tools/certificate.py)根据数值解识别达到边界的约束，在素数域检查电价差方程的秩。8 个场景的矩阵均达到 34,428 阶满秩。该判定依赖数值识别的约束集合，所检验的是节点电价，未要求每台机组的备用分配也唯一。[构建程序](../tools/build_groups.py) · [首组证书](../evaluation/group_00/verifier/uniqueness.json)
