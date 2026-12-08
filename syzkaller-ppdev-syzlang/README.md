# Linux 设备接口描述

修复时使用 SkillsBench 并口原题。泛化题要求阅读 Linux 设备文档，沿用原题的两份文件。`dev_<设备>.txt` 写参数方向和类型，`dev_<设备>.txt.const` 写 amd64、386 的请求号。A 套是实时时钟、USB 设备文件系统和光驱，B 套是软驱、视频采集和伪终端。每次只发一道设备题。

| 目录 | 内容 |
|---|---|
| [task.md](task.md) 和 [environment](environment/) | 并口原题及固定版本的环境、三份原 Skill 的来源 |
| [diagnosis](diagnosis/README.md) | GPT‑5.2 原题失败轨迹的归档索引、逐步记录索引及官方检查反馈 |
| [evaluation](evaluation/README.md) | 四组题单、各组 GT 和隔离导出入口 |
| [verifier](verifier/) | 并口修复题的原始评分程序 |
| [result](result/README.md) | 原题历史基线与当前收录的运行证据 |
| [evaluation/results](evaluation/results/README.md) | 四组评分器校验和官方 Skill 基线，12 道题合计 245/468（52.35%） |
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

修复题从固定 SkillsBench 提交导出，逐个核对原题的 7 个文件。泛化题按设备单独导出，00、01 组使用 rtc、usbfs、cdrom，02、03 组使用 floppy、video4linux、ptmx。每套三台设备按 6、3、0 个双架构编号不同的接口配对，全部放在前 16 项中。使用同一冻结 Skill 作答。题面和公开资料在作答环境中，当前题目的 GT 单独部署到 verifier。

## 评分

泛化题按两份提交文件逐项计分。每个接口的参数方向和类型同时正确得 1 项。请求号在两种架构上相同，两边都填对得 1 项；请求号不同，两边各算 1 项。缺交保留分母。整组用三题答对项之和除以总项数。泛化成绩表示接口文档解读正确率。[题面](evaluation/shared/task.md) · [评分程序](evaluation/verifier/)

单题在 `/opt/syzkaller/sys/linux/` 提交描述文件和常量文件，执行 sh /verifier/test.sh 后可在 /logs/verifier/ 读取 reward.txt、accuracy.json 和 items.json。整组汇总时，将各题的两份文件放在 `answers/<设备名>/` 下。缺交的设备按零分纳入整组。

```bash
python syzkaller-ppdev-syzlang/evaluation/verifier/score.py --group group_02 --answers answers --details items.json
```

## 数据来源与复验

参数依据来自 Linux 6.12 的公开头文件、设备文档或实现。每个接口附有具体出处。两个架构的请求号与公开定义逐项交叉核对。 [资料来源](source/provenance.json) · [接口核对表](source/interfaces.tsv)

下列命令离线复验修复包和 12 个泛化包。将 `--upstream-texts` 指向[固定版本](source/replay.json)的上游 `sys/linux/` 目录，脚本按 Git 文件摘要核对参考文本。Windows 可用 `--shell` 指定 Git Bash。[评分器实测记录](evaluation/results/verifier_checks.json)

```bash
python -B syzkaller-ppdev-syzlang/tools/check.py --skillsbench /path/to/skillsbench --upstream-texts /path/to/syzkaller/sys/linux
```
