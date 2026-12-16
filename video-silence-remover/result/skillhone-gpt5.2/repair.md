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
| `original` | 28 | 采用当次执行器的评分 |
| `original_delivery_recheck` | 2 | 评分超时后，使用同一交付复评 |
| `archive_recheck` | 6 | 从原归档恢复交付状态，用相同输入、镜像和评分器复评 |

**轨迹选择。** 23 个原题次正常结束或用满预算，保留原记录。其余 13 个位置包括 5 次停滞、1 次中断和 7 次仅以文字结束。使用相同输入与冻结包补跑 18 次，其中 3 次仍以纯文本结束、2 次停滞。这 5 次继续在原位置补跑。每个位置取第一次正常结束且通过核验的结果，正常零分同样保留。训练和三个泛化组依次替换 2、3、3、5 个位置。只有最终计分的 36 次进入归档。

**证据核验。** 35 次以结构化 `finish` 结束，另 1 次用满 60 步。全部 36 次交齐视频和剪辑清单。30 次通过原始 `validate_run_artifacts.py` 校验，其中 2 次对原交付复评。其余 6 次在执行器中缺少评分，已基于原归档复评。以 `run.json` 的 `scoring` 和 `verifier/` 下的逐项记录核对最终成绩。

每个归档目录包括实际视频、剪辑清单、ACP、ATIF、压缩的 LLM 轨迹和原始执行器元数据。归档已移除机器标识、地址、敏感头和供应商的不透明加密字段。`trajectory/results.jsonl.xz` 保留执行当时的训练行，可能含旧分数或缺失分数。这里发布的是评测证据，不能直接用这些历史行训练或统计当前成绩。执行器配置中的 `xhigh`、请求中未记录强度与成功响应的回显分别保留。

[训练组三次记录](README.md) · [各组对照](../../evaluation/results/README.md) · [测试逐次记录](../../evaluation/results/methods/skillhone-gpt5.2/README.md)
