# 数据与参考规则的来源

[上游快照](snapshot.json) 固定 SkillsBench 提交、任务路径和原始文件的 Git blob。原始手册、MES 日志、缺陷表和测温记录保存在 [environment/data](../environment/data/)。历史题面、原 verifier 源码和启动脚本另存于 [upstream](upstream/)。

四个测试组使用自主合成的温度曲线。复用原题的 60 个批次及工艺条件，生成各探头从预热到冷却的分段曲线，再输出长表。基准采样在第 0、9、…、351 秒取值，加密时增加第 4、22、…、346 秒的取值。生成器从最终导出的 CSV 调用原作者的 Q1、Q2 参考函数计算 GT；独立检查脚本从原始相邻测量点重算。合成曲线及其判定是可复算的模拟观测。

在安装 Python、numpy、pandas 和 pytest 的环境中，从仓库根目录运行：

```bash
python reflow-soldering/tools/build_groups.py
python reflow-soldering/tools/check_groups.py
```

第一条命令会重建四组输入、GT 和清单；只需核验已有数据时运行第二条。
