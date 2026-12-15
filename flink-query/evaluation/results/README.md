# Flink 评测结果

主表的四组均使用 Tatu GPT-5.2 xhigh、每 Step 最多 60 次父迭代和 3 次 text-only continuation。主表每种方法每组列 3 次，括号内为平均正确率。人工修复 r2 按最终交付的运行统计。47 条已有结果均验证了 Skill 预载，显式 Skill 工具调用均为 0。

| 数据集 | 原 Skill Baseline | SkillHone 冻结版 | 人工修复 r2 |
|---|---:|---:|---:|
| `repair` | 72.51%、72.51%、72.51%（72.51%） | 72.51%、95.92%、95.77%（88.07%） | 100.00%、100.00%、100.00%（100.00%） |
| `scale` | 72.39%、71.53%、48.79%（64.24%） | 95.77%、72.39%、95.62%（87.93%） | 100.00%、100.00%、100.00%（100.00%） |
| `stages` | 72.36%、95.77%、72.66%（80.26%） | 95.92%、72.36%、95.77%（88.02%） | 100.00%、100.00%、100.00%（100.00%） |
| `combined` | 72.58%、72.47%、72.62%（72.56%） | 72.47%、72.58%、95.77%（80.27%） | 100.00%、100.00%、100.00%（100.00%） |
| 三组泛化均值 | **72.35%** | **85.41%** | **100.00%** |

原 Skill 的 [combined 第 2 次](baseline/combined/flink-full-original-skill-combined-r02-rerun-20261212/run.json)采用北大服务器的独立重跑结果，答对 1,919/2,648 项（72.47%）。

combined 第 3 次采用离线 Maven 补测。[原 Skill](baseline/combined/flink-combined-maven-original-skill-r03-20261212/run.json)答对 1,923/2,648 项（72.62%），[SkillHone](methods/skillhone-gpt5.2/combined/flink-combined-maven-skillhone-frozen-r03-20261212/run.json)答对 2,536/2,648 项（95.77%）。两次模型都用完 60 步。评分准备超时后，使用原容器保留的工作区和同一评分器补评分，没有再次调用模型。

两条原记录均为 0 分，保留供追溯。[原 Skill](baseline/combined/flink-full-original-skill-combined-r03-checkpoint-01/run.json)输出为空，[SkillHone](methods/skillhone-gpt5.2/combined/flink-full-skillhone-frozen-combined-r03/run.json)编译失败。本次只补测这两条零分。主表仍有 20 次运行在模型自测时遇到 Maven Central HTTP 403，原 Skill 和 SkillHone 各 10 次。不同方法的自测条件仍有差异。

SkillHone 的 `scale` 第 3 次采用[本地离线 Maven 缓存补测](methods/skillhone-gpt5.2/scale/flink-scale-maven-skillhone-frozen-r03/run.json)，得 2,532/2,648（95.62%）。[原运行](methods/skillhone-gpt5.2/scale/flink-full-skillhone-frozen-scale-r03/run.json) 得 0 分，保留用于追溯，不再计入均值。三组泛化均值按各组未舍入的均值等权计算。

[逐次运行索引](runs.json)与[汇总 JSON](summary.json)提供 47 条既有对照结果和 13 条 WML 审计补测记录。人工修复 r2 的四组共 12 条均有完整运行目录，执行器结果、verifier 正确率和 reward 均为 100%。每条记录的同级目录提供轨迹、评分和实际输出，`evidence` 字段链接原始工作区与 JAR。

## WML + GPT-5.2 审计补测

该组使用 WML、OpenHands 与 `vllm/gpt-5.2@AZUREOPENAI-default` 路由。`repair` 经确认性重跑仍无有效结果，不纳入模型有效失败统计。泛化组每组一条有效结果，三组均未通过。

| 数据集 | Attempt | 正确率 | 审计判定 |
|---|---|---:|---|
| `scale` | `wml-flink-scale-04` | 72.39% | 有效失败 |
| `stages` | `wml-flink-stages-07` | 72.36% | 有效失败 |
| `combined` | `wml-flink-combined-04` | 95.77% | 有效失败 |
| 三组等权均值 | — | 80.17% | 单次有效运行 |

`repair` 的 attempt、逐次运行证据、Skill、参考验收和审计说明见 [WML 结果交付](../../result/wml-gpt5.2/README.md)。本次成绩不属于现有三次重复测量的均值。

## SkillOpt · GPT-5.2 high

[冻结 Skill 与选版](../../result/skillopt-gpt5.2/README.md) · [逐次测试记录](methods/skillopt-gpt5.2/README.md)

本批每组计入一次，与上方的三次重复测量分开统计。基线与第 2 轮的正确数相同，SkillOpt 退回了两轮候选。三个泛化组实际使用的是原始 Skill，不能将其成绩归因于候选改写。

| 数据集 | 正确数 | 正确率 |
|---|---:|---:|
| [`repair`](../../result/skillopt-gpt5.2/evidence/repair/flink-query-original-20261212T093143Z/run.json) | 1268/1324 | 95.77% |
| [`scale`](methods/skillopt-gpt5.2/scale/flink-query-skillopt-20261212T143858Z/run.json) | 1917/2648 | 72.39% |
| [`stages`](methods/skillopt-gpt5.2/stages/flink-query-skillopt-20261212T155033Z/run.json) | 960/1324 | 72.51% |
| [`combined`](methods/skillopt-gpt5.2/combined/flink-query-skillopt-20261212T170641Z/run.json) | 1919/2648 | 72.47% |
| **三组等权均值** | — | **72.46%** |
