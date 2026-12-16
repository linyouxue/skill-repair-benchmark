# 第 3 轮的修复依据与证据范围

## 诊断起点

[基线诊断题](../../diagnosis/README.md)是东京大学短视频 `group_00/case_03` 的第 3 次运行。应删 11 段，提交 18 段，命中 8 段，漏删 3 段，多删 10 段，得分为 **8/21**。这条记录既有漏删也有误删。基线材料给出了实际视频和提交清单，可据此检查候选停顿与真实教学活动的差别。

修复模型为 Tatu GPT-5.2。根据[五轮训练记录](selection.json)，第 3 轮在训练组三题中合计 13/26，得分最高。第 5 轮为 10/23。评测固定使用第 3 轮完整目录，[文件清单](skill_manifest.json)记录了相对于 `skills/` 的每个文件的 SHA-256。

## 与原始 Skill 的差异

- [lecture-trimmer](skills/lecture-trimmer/SKILL.md) 是新增的统一入口。它调用片头识别、停顿检测、片段合并、视频处理和报告生成脚本，使两份交付采用同一清单。
- [pause-detector](skills/pause-detector/SKILL.md) 提供 FFmpeg 和音频能量两种候选检测方式。[画面变化过滤脚本](skills/pause-detector/scripts/filter_segments_by_scene.py)可排除与课件切换等画面变化重叠的候选。该选项需要主动启用，低音量本身不能证明课堂活动中断。
- [segment-combiner](skills/segment-combiner/SKILL.md)、[video-processor](skills/video-processor/SKILL.md) 和 [report-generator](skills/report-generator/SKILL.md) 分别处理候选区间、按保留区间剪辑和生成报告。

这些是冻结文件与[原版](../../environment/skills/)的可核查差异。正文进入上下文只能证明模型看到了说明，单个脚本对成绩的贡献仍需单独实验。

## 如何复核

[逐次索引](../../evaluation/results/methods/skillhone-gpt5.2/runs.csv)覆盖训练 9 个题次和泛化 27 个题次。按 `path` 进入每条记录，使用 `run.json`、`verifier/intervals.json` 和 `verifier/accuracy.json` 复算。每个题次只记一次，每个分组先合并同次三道题的数量，之后再平均三次正确率。三个泛化组等权平均。

[审核明细](../../evaluation/results/methods/skillhone-gpt5.2/audit.csv)分开记录原始校验、结束方式、评分来源和发布范围。下表统计四组的全部题次。

| 评分来源 | 题次 | 复核依据 |
|---|---:|---|
| `original` | 20 | 原交付和当次评分 |
| `original_delivery_recheck` | 3 | 原评分超时，使用同一交付重验 |
| `archive_recheck` | 10 | 从原工作区归档恢复交付状态，用原输入、原镜像与原评分器补验 |
| `sandbox_diagnostic` | 3 | 原归档不完整，按留存文件补验，仅作诊断 |

**评分与轨迹分开核查。** 对原始运行执行仓库的 `validate_run_artifacts.py`，23 条通过，10 条缺少执行器评分，2 条存在基础设施错误且缺少评分，1 条中断缺原始结果。再按终止事件排除 5 次执行停滞、1 次中断、5 次纯文本伪工具调用和 2 次仅陈述后续计划。保留这些题次的得分、来源和缺失说明，以便复算原批次，不发布其异常轨迹或残缺交付。

**归档的 23 条与原始校验通过的 23 条是不同集合。** 22 条有结构化完成信号，1 条用满 60 步且交齐文件。其中 17 条通过原始校验，另 6 条正常完成但原执行器缺少评分，已通过原归档补验。可在 `run.json` 检查 `executor_reward` 和 `scoring`。已补验的题次以 `verifier/` 中的复评为准。

每个归档目录包括实际视频、剪辑清单、ACP、ATIF、压缩的 LLM 轨迹和原始执行器元数据。归档已移除机器标识、地址、敏感头和供应商的不透明加密字段。`trajectory/results.jsonl.xz` 保留执行当时的训练行，可能含旧分数或缺失分数。这里发布的是评测证据，不能直接用这些历史行训练或统计当前成绩。执行器配置中的 `xhigh`、请求中未记录强度与成功响应的回显分别保留。

[训练组三次记录](README.md) · [各组对照](../../evaluation/results/README.md) · [测试逐次记录](../../evaluation/results/methods/skillhone-gpt5.2/README.md)
