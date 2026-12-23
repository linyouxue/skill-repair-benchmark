# GPT-5.2 MAIN31：Druid / Syzkaller 原始修复链恢复补充

从原 Ubuntu VM `skillgrad-new` 的两题实验目录只读导出，共 **8轮、1,731个文件、242,540,312字节**。虚拟机源文件导出前后SHA256及元数据一致；每个导出文件均匹配源SHA256。

| 任务 | canonical结果 | 轮次 | 原始路径 |
|---|---|---:|---|
| fix-druid-loophole-cve | FAIL @ S5，reward 0.0 | 5 | `/home/skillgrad/experiments/fix-druid-loophole-cve/` |
| syzkaller-ppdev-syzlang | PASS @ S3，reward 1.0 | 3 | `/home/skillgrad/experiments/syzkaller-ppdev-syzlang/` |

## 保留内容与身份

完整保留两题实验目录中的源S0及引用、各轮输入和候选Skill、原有D/M/P日志及文本、正式请求/结果/ACP/LLM、原始评分、训练记录、已有diff/patch和留存重试。没有生成替代历史调用或改写原文件。每个源文件的绝对路径、相对恢复路径、大小、mode、mtime和SHA256见[file_manifest.json](file_manifest.json)；纯逐文件校验表见[SOURCE_SHA256SUMS](SOURCE_SHA256SUMS)。

两个终态的8份请求/结果/评分/ACP文件和32份最终Skill文件均与既有正式发布副本字节一致。选择依据为原`final/final_summary.json`的`canonical_formals`，没有重新选最高分。Druid的S1 canonical为`infra_retries/retry_001`；Syzkaller的S1 canonical为`infra_retries/retry_008`。两题留存的9个retry目录全部保留，不能将它们全称为无效重试；已留存结果的选择状态见[retained_attempts.json](retained_attempts.json)；全部9个retry目录（含缺失结果文件的目录）见[retained_retry_directories.json](retained_retry_directories.json)。未选中的尝试不计入8个canonical修复轮次，也不自动视作健康训练数据。

[逐轮索引](rounds.json)列出8轮和24份D/M/P JSONL，均通过非空/JSON解析检查；[逐题终态关联](tasks.json)保留原模型、reward、run及Skill哈希。原记录中的状态与审计标签原样保存，本次只核对身份和文件关系，不重新认证所有历史权限、模型输入或实验语义。

## 下载、校验与恢复

两组ZIP按内容对象去重并分成不超过4MiB的文件。ZIP里的`objects/<SHA256>`不是工作树；使用恢复脚本才会重建原路径：

```bash
python restore.py /path/to/new-directory --fetch-missing
python restore.py /path/to/unused-directory --verify-only --fetch-missing
```

也可用`--task fix-druid-loophole-cve`或`--task syzkaller-ppdev-syzlang`只恢复一题。恢复结果位于`<新目录>/home/skillgrad/experiments/<task>/...`；不会写回原虚拟机路径，不执行封存代码。源权限和mtime作为元数据保留，不承诺在Windows恢复Linux权限。

归档及分片摘要见[archive_index.json](archive_index.json)，发布文件摘要见[SHA256SUMS](SHA256SUMS)，校验记录见[VALIDATION.json](VALIDATION.json)与[SOURCE_PRESERVATION.json](SOURCE_PRESERVATION.json)。[REDACTIONS.json](REDACTIONS.json)记录本次未进行字节遮蔽；高置信凭证模式扫描无命中。

## 本次关闭和保留的缺口

此前“Windows Druid仅S0”和“旧Syzkaller仅S2”的范围描述保留为旧主机清单的历史事实。当前S5/S3原始修复链已由原VM材料补齐；旧S2参考继续独立保留，不替换S3。本补充不包括Opus47 Seismic、不混入Opus All29，也不包含另外发现的D/M/P方法源码。

独立任务代码/输出仅按实际留存内容封存；不能把Skill修复链存在等同于全部任务交付齐全。其他四题S1 Patcher日志缺口及历史可观测性限制仍保留。模型调用、任务/Verifier执行、容器创建和评分修改均为0。
