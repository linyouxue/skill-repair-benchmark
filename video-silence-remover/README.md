# 教学视频去静音

[WML](result/wml-gpt5.2/skills/) [有效 36/36](evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 20.65%。[SkillTTA](result/skilltta-gpt5.2/skills/) [有效 36/36](evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 18.72%。

基于 SkillsBench 的 `video-silence-remover`。任务要求剪掉课堂中没有教学活动的长停顿，保留学生回答、板书、课件更新和操作演示。每题交付一份视频和一份按输入时间轴记录的剪辑清单。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | 共用题面、7 份原始 Skill 和诊断题 case_03 的输入视频 |
| [diagnosis](diagnosis/README.md) | case_03 第 3 次运行的题面、输入、三种轨迹、实际成片、剪辑清单和允许反馈 |
| [evaluation](evaluation/README.md) | [group_00 训练组](evaluation/group_00/)的 3 道题、9 道受控泛化题及单题导出入口 |
| [verifier](verifier/) | 区间正确率评分器和诊断题 case_03 的参考区间 |
| [result](result/README.md) | 原始 Skill、训练运行证据和修复结果提交方式 |
| [evaluation/results](evaluation/results/README.md) | 各次成绩、轨迹和运行索引 |
| [source](source/README.md) | 课堂出处、原课时间范围、标注依据和使用条件 |

## 训练与泛化测试

| 数据集 | 课堂来源 | 单题时长 | 题号 | 题数 | 应删区间数 | 相对训练组的变化 |
|---|---|---:|---|---:|---:|---|
| group_00（train） | 东京大学 | 约 10 分钟 | 01、02、03 | 3 | 6 + 4 + 11 = 21 | 修复和选版 |
| group_01 | MIT | 约 10 分钟 | 01、02、03 | 3 | 12 + 3 + 8 = 23 | 改变课堂来源 |
| group_02 | 东京大学 | 约 20 分钟 | 01、02、03 | 3 | 14 + 17 + 17 = 48 | 延长单题时长 |
| group_03 | MIT | 约 20 分钟 | 01、02、03 | 3 | 14 + 24 + 17 = 55 | 同时改变来源和时长 |

两校各选 3 讲，每讲分别截取两段互不重叠的连续录像。12 题共 147 个应删区间，其中训练 21 个，泛化测试 126 个。各题按实际内容标注，不配平应删段数。更换课堂来源也会改变语言、授课风格和画面。相同时长下的不同片段仍可能有不同的停顿密度。

训练使用 group_00 的全部三题。诊断只使用 case_03 第 3 次运行 `vf-g00-c03-r03-retry1`，原始 Skill 得分 **8/21（38.10%）**。这条运行在查看 baseline 后选定。这次运行已包含在 9 次训练记录中，只计一次。泛化均值仅统计 group_01–03。

## 同学接入

先用[指定轨迹](diagnosis/README.md)诊断，再用训练组三题验证修复效果和选版，再冻结一份完整 Skill，由评测侧为每道测试题单独导出任务。任务 ID 保持 `video-silence-remover`，导出目录的父级作为 `tasks_root`。运行时仅向模型提供该题题面和环境。测试 GT、其他运行证据和评分反馈由评测侧保管。

```bash
for case_id in case_01 case_02 case_03; do
  python video-silence-remover/evaluation/prepare_task.py --split train --case "$case_id" --output "/tmp/video-train/$case_id/tasks/video-silence-remover"
done
python video-silence-remover/evaluation/prepare_task.py --split group_01 --case case_01 --output /tmp/video-g1-c1/tasks/video-silence-remover
```

## 评分

**区间正确率 = 命中数 ÷（命中数 + 漏删数 + 多删数）**。每个应删区间最多匹配一次，起点、终点各允许 0.35 秒误差。评分器校验剪辑清单、成片长度和实际保留的音画时间轴。缺交或校验失败时，整题计为漏删。

每次先汇总同一组所有题的区间数，再计算正确率。对三次正确率取算术均值。详见[逐次结果](evaluation/results/README.md)。
