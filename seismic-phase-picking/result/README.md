# 训练运行证据

[SkillOpt · GPT-5.2 xhigh](skillopt-gpt5.2-xhigh/README.md) 使用训练集第 1 轮通过验收的[冻结包](skillopt-gpt5.2-xhigh/skills/)。原始基线超时，无法估算训练提升。[四组测试](../evaluation/results/methods/skillopt-gpt5.2-xhigh/README.md) · [本次发布文件校验](skillopt-gpt5.2-xhigh/checksums.json)

冻结包中 licenses/seisbench.LICENSE 沿用原任务的空文件，不能作为授权证明。选版清单中的原始运行路径及散列用于追溯本地记录，公开归档以方法 README 中的相对链接为准。

[WML](wml-gpt5.2/skills/) [有效 15/15](../evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 69.92%。[SkillTTA](skilltta-gpt5.2/skills/) [有效 15/15](../evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 70.33%。

原题 GPT-5.2 原 Skill 运行见[历史诊断](../diagnosis/README.md)。原题 P、S 两项 F1 测试均失败，binary reward 为 0。三种修复方法均已完成冻结版四组 CEED 测试。[测试结果](../evaluation/results/README.md)

## 修复组记录与冻结 Skill

| 方法 | 训练和修复证据 | 泛化测试 |
|---|---|---|
| Manual | [R5 冻结 Skill](manual/skills/r5/) · [原题三次训练及选版](manual/evidence/r5/) | [十二次运行](../evaluation/results/manual/r5/) |
| SkillHone | [冻结 Skill](skillhone-gpt5.2/skills/) · [五轮修复、训练与选版](skillhone-gpt5.2/evidence/) · [冻结版三次 train](skillhone-gpt5.2/evidence/frozen-train/summary.json) | [十二次运行](../evaluation/results/methods/skillhone-gpt5.2/) |
| MMG2Skill | [冻结 Skill](mmg2skill-gpt5.2/skills/) · [五轮修复、训练与选版](mmg2skill-gpt5.2/evidence/) · [冻结版三次 train](mmg2skill-gpt5.2/evidence/frozen-train/summary.json) | [十二次运行](../evaluation/results/methods/mmg2skill-gpt5.2/) |

Manual R5 三次原题 F1 测试均通过，reward 均为 1。SkillHone、MMG2Skill 各五轮原题 reward 均为 0，按最高分且同分取最早轮的规则冻结第 1 轮。冻结版 train 同一候选共评 3 次，采用首轮原题评分与补充的两次独立复测。两种方法的逐次成绩、运行编号及实际请求核验见表内冻结版 train 索引。SkillHone 第 1 轮训练使用原提交补评分，原生评分故障及补评证据均保留。单次运行目录采用 baseline 相同布局，提供原始执行器文件、压缩轨迹、实际提交与评分。R5 的第二模型为 EQTransformer SCEDC v2，须离线提供权重。其预训练档案截止 2020 年，四组测试事件均发生于 2024 年，时间范围无交集。详见 [模型与数据核查](manual/evidence/r5/pretraining-overlap.md)。R5 曾参考历史测试误差且额外使用 EQTransformer 权重，严格独立泛化归因需保留这一限制。
