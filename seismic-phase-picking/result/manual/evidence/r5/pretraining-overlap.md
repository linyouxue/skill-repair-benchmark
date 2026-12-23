# EQTransformer 预训练数据与泛化组的时间核查

R5 加载的第二个模型是 SeisBench EQTransformer SCEDC v2。实际运行前校验的本地权重 SHA-256 为 `c4b5b346ebdb630fcc92b3469613185e4c9e1d5e3bf304665dd09d126ab80b75`，配套 JSON 为 `813cbf44b1dd10561b31aca9bec17264d099e3f8c1f44cfccd59739e44045621`。权重说明明确训练档案为 SCEDC，100 epochs，模型版本 2。

[SeisBench SCEDC 数据集文档](https://seisbench.readthedocs.io/en/main/pages/data/benchmark_datasets.html#scedc)把该基准档案的采集时间列为 2000–2020 年。[Which Picker Fits My Data?（2022）](https://doi.org/10.1029/2021JB023499)说明 EQTransformer 在其中的训练子集上训练，并通过 SeisBench 发布预训练权重。[预印本](https://arxiv.org/abs/2110.13671)于 2021 年公开。

SeisBench 在 2023 年 3 月 30 日完成 EQTransformer 等模型的幅值归一化修订及相关权重更新，配套版本要求与本地 JSON 中的 `seisbench_requirement=0.3.2` 一致。[上游 PR #188](https://github.com/seisbench/seisbench/pull/188)

核查 GitHub main 提交 `834519e16faac300822f66435384ffdcb3cffff0` 的 `seismic-phase-picking/source/provenance.csv`。400 行与本地冻结的来源表逐行相同，事件 ID 共 400 个，四组每组独立 100 个事件。

| 数据组 | 来源 | 事件日期范围 | 事件数 | 2000–2020 年事件数 |
| --- | --- | --- | ---: | ---: |
| group_00 | NCEDC | 2024-01-01 至 2024-02-25 | 100 | 0 |
| group_01 | SCEDC | 2024-01-02 至 2024-02-12 | 100 | 0 |
| group_02 | NCEDC | 2024-01-01 至 2024-02-24 | 100 | 0 |
| group_03 | SCEDC | 2024-01-01 至 2024-02-12 | 100 | 0 |

**结论**　四组事件均晚于 EQTransformer 的训练档案截止时间及相关研究发表时间。即使南加州两组来自相同档案，也不存在相同地震事件或该事件对应波形进入此模型预训练数据的时间可能性。此结论针对四组测试集。原题 train 含更早的事件，是否与模型训练数据重叠未逐事件核查。R5 继承了曾参考历史测试误差的 R2 修复方向，发布时保留此实验过程说明。

复现需提供同一 EQTransformer SCEDC v2 权重和 JSON，并置于 `SEISBENCH_CACHE_ROOT/models/v3/eqtransformer/`。四组正式运行在原镜像上临时注入此预缓存，作答环境断网。

可以在有网络的环境准备 SeisBench 0.10.2 的权重缓存，随后校验上述两个文件摘要，再将缓存目录复制到测试容器的 `/opt/seisbench-cache/models/v3/eqtransformer/`。

```python
from seisbench.models import EQTransformer
EQTransformer.from_pretrained("scedc", version_str="2")
```
