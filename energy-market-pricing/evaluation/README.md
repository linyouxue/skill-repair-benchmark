# 训练组与三组受控泛化测试

[WML](../result/wml-gpt5.2/skills/) [有效 12/12](results/methods/wml-gpt5.2/runs.json)，泛化均值 11.11%。[SkillTTA](../result/skilltta-gpt5.2/skills/) [有效 12/12](results/methods/skilltta-gpt5.2/runs.json)，泛化均值 33.54%。

用 group_00 验证修复效果和选版。冻结 Skill 后，在 group_01–03 各测试一题。每组的 `inputs/network.json` 为唯一公开输入，`verifier/reference.json` 为本题私有 GT。各组共用[市场规则](public_rules.md)、原始 Skill 和评分器。[分组清单](manifest.json)

| 划分 | 电网快照与目标线路 | 负荷水平 | 题数 |
|---|---|---:|---:|
| [group_00](group_00/)（train） | A · 64–1501 | 96.5% | 1 |
| group_01 | A · 64–1501 | 101.5% | 1 |
| group_02 | B · 2478–1989 | 96.5% | 1 |
| group_03 | B · 2478–1989 | 101.5% | 1 |

`--split train` 和 `--split group_00` 导出同一训练题，元数据中的 `split` 均为 `train`。训练与测试均从 `/root/network.json` 读取输入，向 `/app/output/report.json` 提交。每次指定一个新目录，父级作为 `tasks_root`。运行时沿用预装求解器的环境需由执行侧提供镜像。

```bash
python -B energy-market-pricing/evaluation/prepare_task.py --split train --output export/train/energy-market-pricing
python -B energy-market-pricing/evaluation/prepare_task.py --split group_02 --output export/group_02/energy-market-pricing
```

主环境仅包含当组输入、运行配置和原始 Skill。独立、断网的 verifier 只读挂载提交目录。只将当组 GT、[评分脚本](../verifier/score.py)和入口脚本放入导出任务的 `verifier/`。不要把组织者目录挂载给解题模型。

## 给一份提交评分

把 `report.json` 放在 `answers` 目录。按实际分组选择参考答案。返回命中项数、固定总项数和正确率。

```bash
python -B energy-market-pricing/verifier/score.py --reference energy-market-pricing/evaluation/group_02/verifier/reference.json --answers answers
```

## 核验与重建

本次重建使用 Python 3.13.5、NumPy 2.1.3 和 SciPy 1.15.3。以下前三条命令依次检查导出和计分、在 Docker 中加验四组入口、复现固定机组计划下的调峰站停机对照。容器验算使用 `python:3.12-slim`。最后一条命令从包内来源重建四组公开输入、GT、计划与电价证书、清单，写入新的 `rebuilt` 目录，保留已发布数据。运行检查时请保留 Python 断言。

```bash
python -B energy-market-pricing/tools/check_groups.py
python -B energy-market-pricing/tools/check_groups.py --docker
python -B energy-market-pricing/tools/check_station.py
python -B energy-market-pricing/tools/build_groups.py --output rebuilt --workers 2
```

每组的 `inputs/network.json` 为公开输入，`verifier/reference.json` 为按场景和节点索引的 GT，`verifier/uniqueness.json` 为求解计划及复核记录。后者仅供组织者核查。[验算记录](results/README.md)
