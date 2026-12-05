# Linux 设备接口描述

修复时使用 SkillsBench 的并口原题。冻结修好的 Skill 后，在两套互不重叠的设备上评测。A 套是实时时钟、虚拟输入和光驱，B 套是视频采集、块设备和伪终端。每组均填 amd64、386 两列请求号。一次只发一道设备题。Agent 根据题单、Linux 头文件和设备手册，提交接口声明 `dev_<设备>.txt` 和请求号表 `dev_<设备>.txt.const`。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | 并口原题及固定版本的环境、三份原 Skill 的来源 |
| [diagnosis](diagnosis/README.md) | GPT‑5.2 原题失败轨迹的归档索引、逐步记录索引及官方检查反馈 |
| [evaluation](evaluation/README.md) | 四组题单、各组 GT 和隔离导出入口 |
| [verifier](verifier/) | 并口修复题的原始评分程序 |
| [result](result/README.md) | 原题历史基线与当前收录的运行证据 |
| [evaluation/results](evaluation/results/README.md) | 四组逐项评分器校验结果，模型泛化成绩待测 |
| [source](source/README.md) | 固定来源、GT 筛选和两个架构数值的交叉核对 |

## 训练与泛化测试

| 数据组 | 用途 | 每题接口数 | 需填写请求号的架构 | 题数 | GT 项数 |
|---|---|---:|---|---:|---:|
| `repair` | 原题修复与选版 | 23 | amd64、386 | 1 | 原题 verifier |
| `group_00` | A 套设备，泛化基准 | 16 | amd64、386 | 3 | 105 |
| `group_01` | A 套设备，只加接口 | 20 | amd64、386 | 3 | 129 |
| `group_02` | B 套设备，只换设备 | 16 | amd64、386 | 3 | 105 |
| `group_03` | B 套设备，换设备并加接口 | 20 | amd64、386 | 3 | 129 |

## 导出修复题和泛化题

在包含本目录的工作区运行以下命令。每次指定一个新目录，导出后包含 `task.md`、`environment/` 和私有的 `verifier/`。将导出目录的父目录作为 `tasks_root`。同一设备在不同组中使用相同任务 ID，每组单独运行。

```bash
python syzkaller-ppdev-syzlang/evaluation/prepare_task.py --split train --skillsbench /path/to/skillsbench --output runs/repair/tasks/syzkaller-ppdev-syzlang
python syzkaller-ppdev-syzlang/evaluation/prepare_task.py --split group_00 --device rtc --output runs/group_00/tasks/linux-interface-rtc
```

修复题复用本地 SkillsBench Git 仓库的固定提交，其他电脑可把 `--skillsbench` 改为自己的仓库路径。根目录保存原题面和原评分器，导出时从该提交读取原环境和三份 Skill 并逐个核对文件。修复仅使用这个并口任务。泛化题自带输入和评分程序，00、01 组选用 `rtc`、`uinput`、`cdrom`，02、03 组选用 `video4linux`、`block`、`ptmx`。每台设备各导出一次。每套设备的前 16 项包含全部 9 个双架构编号不同的接口，增加的 4 项均共用编号。使用项目执行器的 `method-skill` 和同一个 `--skills-dir` 注入已冻结的完整 Skill。Agent 看到题面和 `environment/data/`，评分端单独部署 `verifier/`。[修复来源清单](source/repair.json) · [四组题单与导出器](evaluation/)

## 评分

泛化题沿用原题的两个提交文件名和目录，评分器直接读取文本。每个接口的参数方向和类型同时正确得 1 项。请求号在两个架构上相同，合计 1 项，两边都填对才得分。请求号不同，两边各算 1 项。缺交保留分母。整组把三题答对的项数相加，再除以该组 GT 总项数。修复原题另外检查完整声明和编译，泛化分数衡量题单内的声明和请求号。[泛化题面](evaluation/shared/task.md) · [GT 和评分程序](evaluation/verifier/)

单题环境下执行 `sh /verifier/test.sh`，从 `/logs/verifier/` 读取 `reward.txt`、`accuracy.json` 和逐项的 `items.json`。如需在评测端汇总整组，把各题交出的两份文件放入 `answers/<设备名>/`，例如 02 组使用 `answers/video4linux/`、`answers/block/`、`answers/ptmx/`，再运行以下命令。缺某台设备的提交时，该设备按零分纳入整组。

```bash
python syzkaller-ppdev-syzlang/evaluation/verifier/score.py --group group_02 --answers answers --details items.json
```

## 数据来源与复验

接口答案取自固定版本的 syzkaller 上游设备声明和常量表。原始文件版本、摘要、声明行号和常量行号均可追溯。120 个不同设备接口的 240 个架构数值还与 linux-raw-sys 架构绑定或 Linux 公开头文件交叉核对。[来源](source/provenance.json) · [数值交叉核对](source/numeric_crosscheck.json)

下列命令复验修复包、12 个泛化包、等价写法和单项错误，并输出 JSON。默认下载十二份指定版本的上游文本作对照。如果本地已有这十二份文件，可以加 `--upstream-texts <目录>` 离线复验。Windows 下可用 `--shell` 指定 Git Bash。[评分器实测记录](evaluation/results/verifier_checks.json)

```bash
python -B syzkaller-ppdev-syzlang/tools/check.py --skillsbench /path/to/skillsbench
```
