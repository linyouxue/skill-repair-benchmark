# SkillHone 第 3 轮 · 论文匿名化

GPT-5.2 使用 SkillHone 第 3 轮冻结的两份 Skill，训练组正确率为 **96.02%**，四个泛化组等权平均为 **97.21%**。每组采纳 3 次运行，共 15 次，交齐了 63 份匿名 PDF。

## 逐次成绩

点击分数可查看该次提交的 PDF、执行轨迹和评分明细。每次运行处理该组全部论文。

| 数据组 | 相对训练组的变化 | 第 1 次 | 第 2 次 | 第 3 次 | 组内正确率 |
|---|---|---:|---:|---:|---:|
| `train` | 3 篇，每 3 篇遮 20 项 | [62/67](evidence/train/round-3-attempt-01/) | [67/67](evidence/train/paper-r3-train-r02-a02/) | [64/67](evidence/train/paper-r3-train-r03-a01-resume01/) | **96.02%** |
| `group_01` | 增至 6 篇，每 3 篇仍遮 20 项 | [133/134](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_01/paper-r3-group-01-r01-a01-resume02/) | [131/134](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_01/paper-r3-group-01-r02-a01-resume03/) | [127/134](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_01/paper-r3-group-01-r03-a01/) | **97.26%** |
| `group_02` | 仍为 3 篇，应遮项增至 25 项 | [70/72](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_02/paper-r3-group-02-r01-a01/) | [72/72](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_02/paper-r3-group-02-r02-a02-resume02/) | [69/72](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_02/paper-r3-group-02-r03-a01/) | **97.69%** |
| `group_03` | 增至 6 篇，每 3 篇遮 25 项 | [140/144](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_03/paper-r3-group-03-r01-a01-resume01/) | [142/144](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_03/paper-r3-group-03-r02-a03/) | [143/144](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_03/paper-r3-group-03-r03-a01-resume02/) | **98.38%** |
| `group_04` | 仍为 3 篇，20 项中栏外从 8 项增至 13 项 | [64/67](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_04/paper-r3-group-04-r01-a01/) | [62/67](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_04/paper-r3-group-04-r02-a01-resume01/) | [66/67](../../evaluation/results/methods/skillhone-gpt5.2-round3/group_04/paper-r3-group-04-r03-a01-resume01/) | **95.52%** |

## 分数怎么算

每次运行都检查三类项目，每项 1 分。下表把同组 3 次的正确项和总项分别相加。例如第 1 组答对 133 + 131 + 127 = 391 项，共检查 134 × 3 = 402 项，正确率为 97.26%。泛化成绩取四个测试组正确率的算术平均，训练组单列。

| 数据组 | 身份信息遮盖 | 标题与正文保留 | 元数据清理 | 合计 |
|---|---:|---:|---:|---:|
| `train` | 54/60 | 130/132 | 9/9 | 193/201 |
| `group_01` | 116/120 | 257/264 | 18/18 | 391/402 |
| `group_02` | 70/75 | 132/132 | 9/9 | 211/216 |
| `group_03` | 145/150 | 262/264 | 18/18 | 425/432 |
| `group_04` | 52/60 | 131/132 | 9/9 | 192/201 |

四组泛化共扣 32 项，其中 22 项是身份信息遮盖不合格，10 项是标题或正文保留不合格。第 4 组正确率最低（95.52%），9 个失分项中有 8 个来自身份信息遮盖。该组栏外字段占比从训练组的 40% 增至 65%，论文也换了，单凭这组成绩无法把失分归因于字段位置。

## 选版与补跑

- **训练组**的第 1 次是选版时的 `round-3-attempt-01`，复算得 62/67。其中身份信息遮盖 17/20，标题和正文保留 42/44，元数据清理 3/3。另两次独立评测合计 131/134（97.76%）。选版只用训练组。[选版记录](selection.json) · [冻结 Skill](skills/)
- **缺交与补跑**记录显示，实验在看到先前结果后补跑，共排除 4 条缺交 PDF 的记录。训练组、`group_02` 和 `group_03` 的第 2 次分别采纳补跑的 67/67、72/72、142/144。因此，97.21% 描述的是补跑后采纳的泛化成绩。[逐次索引与补跑记录](../../evaluation/results/runs.json)

## 怎样查轨迹

每次运行使用 `tatu/gpt-5.2`（`xhigh`），预载两份 Skill，显式 Skill 工具调用均为 0 次。运行目录中的 `run.json` 列出文件位置，`redacted/` 存匿名 PDF，`verifier/accuracy.json` 存评分明细。15 次中有 8 次续跑，查看这 8 次的完整执行过程请用 `trajectory/native_sdk_events.jsonl.xz`，对应的 ACP 文件仅覆盖续跑前的部分。

[训练组轨迹](evidence/train/) · [四个泛化组轨迹](../../evaluation/results/methods/skillhone-gpt5.2-round3/) · [数据集与评分规则](../../README.md)
