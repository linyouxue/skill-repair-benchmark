# 论文匿名化评测

基于 SkillsBench 的 `paper-anonymizer`。题面沿用原题，要求遮盖可能揭示作者身份的信息，包括作者姓名、单位、预印本编号和录用会议信息。正文的一般自引和参考文献可以保留。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | 三篇训练 PDF、作答环境和两份原 Skill |
| [diagnosis](diagnosis/README.md) | 训练题面、原稿、匿名稿、GPT-5.2 原 Skill 失败轨迹和允许反馈 |
| [evaluation](evaluation/README.md) | 四个测试组、隔离导出入口及接入说明 |
| [verifier](verifier/) | 逐项正确率入口和训练集参考答案 |
| [result](result/README.md) | 训练成绩、诊断选取与修复结果状态 |
| [evaluation/results](evaluation/results/README.md) | 五组的逐次评测成绩、轨迹及评分 |
| [source](source/README.md) | 逐篇出处、分组和评分项的构造方法 |

## 训练与泛化测试

每三篇依次为 30、5、27 页。前四组来自 JMLR、Interspeech 和 PLOS ONE。group_04 的第一篇换用 ICML 论文，作者单位分布在脚注中。五组共 21 篇互不重复的原生 PDF。[逐篇来源与版本](source/snapshot.json)

| 数据集 | 论文数 / 总页数 | 每三篇应遮字段 | 全组应遮字段（栏外） | 正文保留 / 元数据 | 评分分母 |
|---|---:|---:|---:|---:|---:|
| train | 3 / 62 | 90 | 90（37） | 62 / 3 | 155 |
| group_01 | 6 / 124 | 89.5 | 179（71） | 124 / 6 | 309 |
| group_02 | 3 / 62 | 114 | 114（47） | 62 / 3 | 179 |
| group_03 | 6 / 124 | 112 | 224（94） | 124 / 6 | 354 |
| group_04 | 3 / 62 | 93 | 93（53） | 62 / 3 | 158 |

比较 train 与 group_01 可观察论文数量翻倍的影响。group_02 增加每三篇的应遮字段数，group_03 同时增加论文数和字段数。六篇组按全组数量折半计算每三篇字段数。

train 和前三个测试组的栏外占比分别为 41.11%、39.66%、41.23%、41.96%。group_04 的栏外占比升至 56.99%，应遮项也从 90 增至 93，论文来源和字段类型分布有所变化。组间差异无法完全归因于栏外占比。[分组与标注说明](source/README.md)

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
