# 地震波相位拾取评测

[SkillOpt · GPT-5.2 xhigh](result/skillopt-gpt5.2-xhigh/README.md) 完成四组各三次测试，[总准确率 74.46%（1787/2400）](evaluation/results/methods/skillopt-gpt5.2-xhigh/README.md)。

[WML](result/wml-gpt5.2/skills/) [有效 15/15](evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 69.92%。[SkillTTA](result/skilltta-gpt5.2/skills/) [有效 15/15](evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 70.33%。

基于 SkillsBench 的 `seismic-phase-picking`。任务要求从三分量地震波形中定位 P 波和 S 波首次到时，提交每条波形的采样索引。任务包包含原题训练集、四个 CEED 测试组和历史原 Skill 失败诊断材料。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | 原题、100 条冻结训练波形、作答环境与完整原 Skill |
| [diagnosis](diagnosis/README.md) | 原题输入、GPT-5.2 原 Skill 运行轨迹和允许反馈 |
| [evaluation](evaluation/README.md) | 四组测试、逐组导出入口和接入说明 |
| [verifier](verifier/) | 原题评分材料和测试组逐项正确率实现 |
| [result](result/README.md) | 修复组运行证据与冻结 Skill |
| [evaluation/results](evaluation/results/README.md) | 四组逐次轨迹及 Baseline、Manual、SkillHone、MMG2Skill 成绩 |
| [source](source/README.md) | CEED 冻结版本、逐条来源和人工标注说明 |

## 训练与泛化测试

| 数据集 | 档案和事件批次 | 采样率 | 窗口 | 波形数 | GT 项数 |
|---|---|---:|---:|---:|---:|
| `train` | SkillsBench 原题 | 100 Hz | 120 秒 | 100 | 200 |
| `group_00` | CEED 北加州 NCEDC，第一批 | 100 Hz | 120 秒 | 100 | 200 |
| `group_01` | CEED 南加州 SCEDC，第一批 | 100 Hz | 120 秒 | 100 | 200 |
| `group_02` | CEED 北加州 NCEDC，第二批新事件 | 50 Hz | 120 秒 | 100 | 200 |
| `group_03` | CEED 南加州 SCEDC，第二批新事件 | 50 Hz | 120 秒 | 100 | 200 |

四组共 400 个不同地震事件。北加州组之间和南加州组之间分别使用同一档案的新事件，第二批保留原定的 50 Hz。若要比较地区，在 100 Hz 下比较 `group_00/01`，在 50 Hz 下比较 `group_02/03`。同地区第一、第二批之间同时改变了事件和采样率，组间差异反映两者共同作用。四组的距离和信噪比分层配额一致。[分组与数据版本](source/snapshot.json)

## 同学接入

先用训练集和历史诊断材料修复、选版，再冻结同一份完整 Skill 分别评测四组。任务 ID 使用 `seismic-phase-picking`，`tasks_root` 为导出目录的父目录。每次运行处理该组全部 100 条波形，作答保存至 `/root/results.csv`。

```bash
python seismic-phase-picking/evaluation/prepare_task.py --split group_02 --output /tmp/seismic-g2/tasks/seismic-phase-picking
```

## 评分

**测试组正确率 = 正确的 P、S 拾取项数 ÷ 200。** 每条波形评一个 P 项和一个 S 项。预测索引按该组采样率换算为时间，和 CEED 原始人工到时比较，时间误差不超过 0.1 秒得 1 分。漏报、同相位多报、越界和超过容差各按该项记 0 分。训练沿用 SkillsBench 原始 verifier 和 P/S F1 判定。[离线验收](tools/validation.json)
