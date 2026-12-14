# 论文来源与标注

[逐篇快照](snapshot.json)记录来源类别、文件名、出版记录或固定版本的 arXiv 链接、页数及栏内标注编号。训练组三篇为 30 页 arXiv 预印本、5 页 Interspeech 2024 论文和 27 页 ICML 工作坊论文。四个泛化组另选 18 篇原生 PDF，按 30、5、27 页配组，27 页论文放宽至其他来源。论文著作权归各自权利人所有。[SkillsBench 原题](https://github.com/benchflow-ai/skillsbench/tree/b63b7b2850226b6aa4fb5929a8c1ac7bc4d9a6af/tasks/paper-anonymizer)

通过规则提取和人工核查标出署名、单位、出版标记、致谢、贡献人、明确自指、正文自引与参考文献中的署名作者等。每页抽查一处保留区域，每篇检查一次元数据。标注未经过独立双人复标，可能遗漏姓名变体或隐式自指。[逐项定位](line_labels.json)

首页标题后集中排版的署名、单位和联系方式归为栏内，首页脚注、页眉、正文、参考文献、后续页面和补充材料均归为栏外。栏外占比的分母只计应遮项。长文的主题、作者出现次数和引文风格有差异。

每组的 `expected_output.json` 按文件和字段保存标注。页码从 1 开始，矩形使用 PyMuPDF 页面坐标。跨行的同一姓名按一次出现计分，连续跨页的致谢合为一项。渲染与文字检查使用同一版本的 PyMuPDF。

在任务包根目录运行 `python tools/build_references.py` 可用冻结 PDF 和标注复核五组参考答案。运行 `python tools/validate_local.py` 可导出五组并重放参考提交和负例。
