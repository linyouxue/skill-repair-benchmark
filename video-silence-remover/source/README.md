# 数据来源与使用范围

[snapshot.json](snapshot.json) 列出每题的原课链接、起止秒数、实际时长、分组、视频路径和参考区间路径。六讲共取 12 个不重叠的连续片段。概略时长用于分组，计分使用实际时间轴。

| 课堂 | 题号 | 约 10 分钟的原课时间 | 约 20 分钟的原课时间 |
|---|---|---|---|
| 东京大学 [政治思想史与现代社会](https://ch.u-tokyo.ac.jp/content/?id=R8WuV84xb4Rr) | 01 | 21:00–31:00（train） | 00:10–20:10 |
| 东京大学 [现代日本的保守主义](https://ch.u-tokyo.ac.jp/content/?id=ivCS2qddRR89) | 02 | 00:40–10:40（train） | 11:20–31:20 |
| 东京大学 [3·11 以后的民主主义论](https://ch.u-tokyo.ac.jp/content/?id=i8A5r4ORzOFh) | 03 | 39:20–49:20（train） | 50:00–70:00 |
| MIT [利用矩阵消元](https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/resources/lecture-2-elimination-with-matrices/) | 01 | 35:00–45:00 | 14:10–34:10 |
| MIT [转置、置换和向量空间](https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/resources/lecture-5-transposes-permutations-spaces-r-n/) | 02 | 00:40–10:40 | 11:35–31:35 |
| MIT [什么是计算](https://ocw.mit.edu/courses/6-0001-introduction-to-computer-science-and-programming-in-python-fall-2016/resources/lecture-1-what-is-computation/) | 03 | 32:30–42:30 | 11:55–31:55 |

## 标注与复核

输入规格统一为 640 × 360、20 fps、24 kHz 单声道。使用 [Silero VAD](https://github.com/snakers4/silero-vad) 6.3 初筛超过 2 秒的停顿，结合课堂转写或字幕、声音和多帧画面判断。保留学生答话、书写、教学指示及演示。每个应删的连续区间计一个 GT。

初版标注经复听后取消 6 段、缩短 5 段，最终为 147 段。尚未经过独立双人标注。[判定记录](decisions/)使用原课毫秒，[评分参考](../verifier/expected_output.json)使用片段内秒数。[原 12 题参考成片验证](reference_validation.json)沿用原题号。group_00 三题均用于训练，只有 case_03 的第 3 次运行用于诊断。

## 署名与许可

- [SkillsBench 原任务](https://github.com/benchflow-ai/skillsbench/tree/b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af/tasks/video-silence-remover)由 Ze Ma 提供。保留原环境及技能脚本，本任务调整了输入、题面和评分方式。见 [SkillsBench 许可证](LICENSE-SkillsBench.txt)。
- 东京大学课程署名为 The University of Tokyo / UTokyo OCW The Global Focus on Knowledge Lecture Series, Copyright 2015, Shigeki Uno，以及 UTokyo Online Education 学術俯瞰講義 2016 宇野重規。请遵守 [UTokyo Channel 使用条件](https://ch.u-tokyo.ac.jp/privacy-policy/#section-terms)和各讲片头声明。2016 年课程标明教育用途及 [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/)。该许可不授予传播改编作品的权利。涉及其他用途或改编传播时需另行取得相应授权。
- 东京大学时间标注参考 [JLecSponSpeech](https://sites.google.com/g.ecc.u-tokyo.ac.jp/yuta-matsunaga/publications/spon_utokyo_lecture)，Matsunaga、Saeki、Takamichi、Saruwatari，APSIPA ASC 2022，1898–1903 页。未附完整转写。
- MIT 课程署名为 Gilbert Strang, 18.06 Linear Algebra, Spring 2010 和 Ana Bell, 6.0001 Introduction to Computer Science and Programming in Python, Fall 2016, Massachusetts Institute of Technology, MIT OpenCourseWare。按 [MIT OCW 条款](https://ocw.mit.edu/pages/privacy-and-terms-of-use/)及 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)使用，另有标示的第三方素材除外。输入经过截取和转码，成片进一步按相应清单剪辑。适用 CC BY-NC-SA 4.0 的改编内容沿用该许可。

课堂素材的权利归各自权利人所有，代码许可不覆盖课堂录像或第三方素材。
