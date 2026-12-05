# 回流焊合规分析评测

基于 SkillsBench 原题 `manufacturing-equipment-maintenance`。给定工艺手册、批次日志和热电偶测温表，Agent 判断每批板的预热升温速率和液相线以上停留时间是否合规。原题含五问，泛化测试使用其中的 Q1 和 Q2。

| 入口 | 内容 |
|---|---|
| [训练题](task.md) · [环境和原 Skill](environment/) | 原题五问、原始测温记录和手册 |
| [diagnosis](diagnosis/README.md) | GPT‑5.2 原 Skill 失败轨迹、当时的输入和允许反馈 |
| [evaluation](evaluation/README.md) | 四组受控测温数据与独立导出入口 |
| [verifier](verifier/) | 原题训练测试和泛化组逐字段评分程序 |
| [result](result/README.md) · [测试结果](evaluation/results/README.md) | 历史训练证据和四组测试状态 |
| [source](source/README.md) · [tools](tools/) | 上游版本、曲线生成和独立复算 |

## 训练与泛化测试

| 数据组 | 数据来源或变化 | 每批探头数 | 每探头采样点 | 测温表行数 | 评分 |
|---|---|---:|---:|---:|---|
| train | SkillsBench 原始输入 | 6 | 随批次和探头变化 | 18,835 | 原题五问，二值 reward |
| group_00 | 合成曲线基准 | 8 | 40 | 19,200 | 360 项 |
| group_01 | 增加探头 | 12 | 40 | 28,800 | 360 项 |
| group_02 | 加密采样 | 8 | 60 | 28,800 | 360 项 |
| group_03 | 同时增加探头、加密采样 | 12 | 60 | 43,200 | 360 项 |

四组都沿用原题八列长表，共用 60 个批次和同一套底层曲线。增加探头时保留原八个探头的每条观测；加密采样时保留原 40 个时刻，再增加 20 个。两个中间组同为 28,800 行，可以在相同输入规模下比较两种取样方式。

## 同学接入

使用 `train` 和诊断材料进行修复及选版。冻结一份完整 Skill 后，组织者分别导出四组数据。传给 BenchmarkExecutor 的任务 ID 沿用 `manufacturing-equipment-maintenance`，`tasks_root` 指向导出任务的父目录。

```bash
python reflow-soldering/evaluation/prepare_task.py --split group_00 --output /tmp/reflow-g00/tasks/manufacturing-equipment-maintenance
```

## 评分

每批有六项 GT。Q1 评最快升温探头、速率和是否超限；Q2 评最短液相线停留探头、时长和是否合规。**泛化正确率 = 答对的字段数 ÷ 360**。四组共 1,440 项，已使用独立实现从 CSV 复算。
