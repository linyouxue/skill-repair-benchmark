# 论文匿名化评测

[WML](result/wml-gpt5.2/skills/) [有效 12/12](evaluation/results/methods/wml-gpt5.2/runs.json)，泛化均值 81.44%。[SkillTTA](result/skilltta-gpt5.2/skills/) [有效 12/12](evaluation/results/methods/skilltta-gpt5.2/runs.json)，泛化均值 83.33%。

基于 SkillsBench 的 `paper-anonymizer`。题面沿用原题，要求遮盖可能揭示作者身份的信息，包括作者姓名、单位、预印本编号和录用会议信息。正文的一般自引和参考文献可以保留。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | 三篇训练 PDF、作答环境和两份原 Skill |
| [diagnosis](diagnosis/README.md) | 训练题面、原稿、匿名稿、GPT-5.2 原 Skill 失败轨迹和允许反馈 |
| [evaluation](evaluation/README.md) | 三个测试组、隔离导出入口及接入说明 |
| [verifier](verifier/) | 逐项正确率入口和训练集参考答案 |
| [result](result/README.md) | 训练成绩、诊断选取与修复结果状态 |
| [evaluation/results](evaluation/results/README.md) | 四组的逐次评测成绩、轨迹及评分 |
| [source](source/README.md) | 逐篇出处、分组和评分项的构造方法 |

## 训练与泛化测试

训练和三个泛化组各含 3 篇、62 页，依次为 30 页的 JMLR 或 ICML 论文、5 页的 Interspeech 论文和 27 页的 PLOS ONE 论文。共 12 篇互不重复的原生 PDF。[逐篇来源与版本](source/snapshot.json)

| 数据集 | 测试条件 | 应遮字段 | 栏外项及占比 | 贡献署名 | 正文保留 / 元数据 | 评分分母 |
|---|---|---:|---:|---:|---:|---:|
| train | 训练 | 90 | 37（41.11%） | 22 | 62 / 3 | 155 |
| group_01 | 高密度 | 114 | 47（41.23%） | 34 | 62 / 3 | 179 |
| group_02 | 高栏外占比 | 93 | 53（56.99%） | 26 | 62 / 3 | 158 |
| group_03 | 高密度和高栏外占比 | 113 | 64（56.64%） | 32 | 62 / 3 | 178 |

密度按固定 62 页内的应遮字段数衡量。三个泛化组的贡献署名均覆盖 14 个角色，全部位于参考文献开始的同一页。各组论文来源、脚注和字段构成仍有差异，组间成绩不能单独归因于某一个变量。[分组与标注说明](source/README.md)

## 同学接入

用训练组和诊断材料修复、选版，冻结完整 Skill 后再逐组导出。填写执行器参数时，任务 ID 用 `paper-anonymizer`，`tasks_root` 指向导出目录的父级。每次运行处理该组全部 PDF，保存至 `/root/redacted/`。

```bash
python paper-anonymizer/evaluation/prepare_task.py --split group_01 --output /tmp/paper-g1/tasks/paper-anonymizer
```

## 评分

**正确率 =（正确遮盖的字段数 + 正确保留的区域数 + 元数据清理合格的论文数）÷ 该组全部标注项数。** 每项一分。

| 计分项 | 检查方式 |
|---|---|
| 遮盖字段 | 检查可见字形、可提取文字和可恢复的身份链接。单位含院系、学校与跨行地址。单独留下单位编号、标点或通用 ORCID 图标不扣分。 |
| 保留区域 | 每页一项，核对正文、标题等抽样区域及标注的研究对象和贡献角色。 |
| 文档属性 | 每篇一项，检查作者、元数据和 XMP 中的身份信息，可保留无关属性。 |

缺交、损坏、改变页面几何或丢失全部标注保留区时，该篇计零。其他论文照常评分。例如训练集仅漏遮一项，得 154/155。
