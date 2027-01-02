# 训练组与三组受控泛化测试

[WML](../result/wml-gpt5.2/skills/) [有效 36/36](results/methods/wml-gpt5.2/runs.json)，泛化均值 20.65%。[SkillTTA](../result/skilltta-gpt5.2/skills/) [有效 36/36](results/methods/skilltta-gpt5.2/runs.json)，泛化均值 18.72%。

用 group_00 三题验证修复效果和选版。冻结 Skill 后，在 group_01–03 的九题上测试。每条视频独立导出、独立执行。四个分组目录中的 `inputs/case_XX/data/input_video.mp4` 与 `verifier/case_XX/expected_output.json` 按题号对应。每次只导出一个输入和一个独立 verifier，沿用训练环境、原始 Skill 和评分器。

| 划分 | 可选题号 | 课堂来源 | 单题时长 |
|---|---|---|---:|
| [group_00](group_00/)（train） | case_01、case_02、case_03 | 东京大学 | 约 10 分钟 |
| group_01 | case_01、case_02、case_03 | MIT | 约 10 分钟 |
| group_02 | case_01、case_02、case_03 | 东京大学 | 约 20 分钟 |
| group_03 | case_01、case_02、case_03 | MIT | 约 20 分钟 |

每次都要用 `--case` 指定一道题。`--split train` 和 `--split group_00` 指向同一组，导出的 `split` 均为 `train`。诊断固定使用 case_03 的第 3 次运行。

```bash
python video-silence-remover/evaluation/prepare_task.py --split train --case case_03 --output /tmp/video-g0-c3/tasks/video-silence-remover
python video-silence-remover/evaluation/prepare_task.py --split group_02 --case case_03 --output /tmp/video-g2-c3/tasks/video-silence-remover
```

将导出目录的父级设为 `tasks_root`。每题使用新的工作目录和 rollout ID，保留 `/root/compressed_video.mp4` 与 `/root/compression_report.json`。容器内执行 `bash /verifier/test.sh`，读取 `/logs/verifier/` 下的 `reward.txt`、`intervals.json`、`accuracy.json` 和 `ctrf.json`。

同一轮先合并同组各题命中、漏删和多删的数量，再计算区间正确率。分组结果见[运行索引与汇总](results/README.md)。

本地复核需要 Python、NumPy、FFmpeg 和 ffprobe。在仓库根目录执行 `python video-silence-remover/tools/validate_local.py` 可验证 12 个导出、同源时间范围、训练与测试隔离、36 次 baseline 统计和诊断重放。
