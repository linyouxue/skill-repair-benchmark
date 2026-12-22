# 人工修复冻结 Skill

基于 [训练组原 Skill 失败证据](../../diagnosis/README.md)，修正参考文献起始页的边界处理，补充跨行身份字段、作者贡献署名定位与角色保留、身份链接和逐页复查，并加入通用匿名化脚本。冻结实际用于训练及三组测试的完整六文件 bundle。

三次独立训练均为 155/155（100.00%），使用 Tatu GPT-5.2 xhigh，60 父迭代。三次原提交与离线复评一致。完整出站记录、两份 Skill 正文预载及显式 Skill 调用 0 均已核实。

| 训练次数 | 运行编号与成绩 |
|---|---|
| 1 | [paper-mr11221-train-r01-a01 · 155/155](evidence/train/run_01/run.json) |
| 2 | [paper-mr11221-train-r02-a01 · 155/155](evidence/train/run_02/run.json) |
| 3 | [paper-mr11221-train-r03-a01 · 155/155](evidence/train/run_03/run.json) |

[完整 Skill](skills/) · [训练证据](evidence/train/) · [三组测试](../../evaluation/results/manual/README.md)
