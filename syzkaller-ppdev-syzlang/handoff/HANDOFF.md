2026-12-10 19:30（北京时间）

# 北大服务器实验交接 · Linux 三设备整组，每组独立重复三次

[下载完整交接包（ZIP）](linux-three-device-joint-handoff-20261210.zip) · [查看离线计分脚本](score_joint_archives.py) · [训练材料](../diagnosis/README.md)

本文记录写作时已核对的状态。接手时先确认服务器的数据集版本、已有任务和实际归档，再计算缺少的场次。用户在 2026 年 12 月 10 日确认，每个组要有三次独立的三设备联跑，修复时使用整个 group_00，取消选版。

## 一次实验怎么数

一次联跑在一个新会话内同时给出本组全部三台设备的题单，得到一个整组成绩。一组重复三次，四组共十二次。每台设备各有独立的交付文件，三台合计最多六份。新会话从头开始，上次的回答和另两次的轨迹均不进入本次输入。

| 组 | 三种设备 | 每设备接口 | 每次整组分母 | 三次合计分母 |
|---|---|---:|---:|---:|
| group_00 · 修复组 | rtc、usbfs、cdrom | 16 | 105 | 315 |
| group_01 · 只增接口 | rtc、usbfs、cdrom | 20 | 129 | 387 |
| group_02 · 只换设备 | floppy、video4linux、ptmx | 16 | 105 | 315 |
| group_03 · 两者都换 | floppy、video4linux、ptmx | 20 | 129 | 387 |

本次十二个槽位是同一实验条件下的一轮。沿用当前研究目标，条件记为官方 Skill 基线；修复后的 Skill 有独立的条件标识和结果目录。group_00 的三种设备共同供一次修复，泛化组的轨迹和成绩留在评测侧。每个条件各自使用一份固定版本的 Skill。若后续收集了三次真的联合训练轨迹，保留三个运行 ID 和全部结果，避免按得分挑轨迹。

## 接手时先核对什么

1. 解压本交接包。`groups/group_XX/index.json` 及同目录下的三份题单可用来核对一次会话的输入设备。`train/index.json` 是完整训练材料入口。它收录此前独立运行的三份真实记录，USB 缺交那份也在内。
2. 清点服务器上标为联跑的已有记录。逐次查原始执行器日志，确认首轮输入同时包含三份题单、三台设备共享同一会话 ID、结束状态和交付清单可核实。通过的记录按组占用一个重复槽位，每组剩余数为 3 减去已核实的联跑数。已核验的历史基线是十二个单设备会话，能抵扣的联跑数为零。
3. 四组各用 `rep_01`、`rep_02`、`rep_03` 三个槽位。归档实际会话 ID、初始输入、模型和 Skill 版本、停止原因及原始文件。模型正常结束但某台设备缺交，保留该次及完整分母。基础设施中断另记原因，恢复后仍归原槽位。多次尝试须保存真实执行标识。
4. 整组题单导出提供数据和索引。该包可直接做归档核对与离线计分。原官方 Skill 涉及为真实 Linux 设备生成内核模糊测试目标，因此这里提供的可执行命令仅覆盖静态题单核对和对已产生的答卷评分。没有在服务器上启动模型或核实新的联合会话。

## 服务器上的目录与命令

在解压目录运行以下命令。将路径替换成服务器上的实际位置。`DATASET` 指向含 `evaluation/verifier/score.py` 的任务目录。`RUNS` 指向本轮同一条件下的联合运行归档。Python 3 使用标准库即可。

```sh
export DATASET=/path/to/skill-repair-benchmark/syzkaller-ppdev-syzlang
export RUNS=/path/to/joint-run-archives
python3 -m json.tool groups/group_00/index.json
python3 -m json.tool train/index.json
```

在 `$RUNS/<group>/rep_XX/` 下保存 `session.json` 和 `answers/`。从执行器实际记录填入以下字段，确保可追溯到首轮题面和相同会话的终止记录。

| session.json 字段 | 取值 |
|---|---|
| group、repeat | 组名，以及整数 1、2 或 3 |
| session_id | 执行器产生的真实会话 ID，所有槽位互不重复 |
| condition | 本轮统一的模型 / Skill 条件标识 |
| execution_unit、status | 经原始日志核对后分别记作 `joint_session` 和 `finished` |
| initial_devices | 首轮输入中实际出现的三台设备，按字符串数组保存 |

评分目录为 `answers/<设备名>/`，里面放这次会话实际提交的两份原文件。缺交设备留空。整次正常结束且全部缺交时，保留空的 `answers/` 和真实终止记录。归档漏拷时先找回原件。评分程序只能检查元数据一致性；它无法从最后六个文件推断作答过程是否在同一个会话中。

先复算一轮，再汇总整个条件。第一条命令给出这一轮的整组成绩，第二条逐轮调用同一评分器，核对十二个唯一会话 ID、每轮三台设备及分母，输出逐次、逐组和三个泛化组合计。

```sh
python3 -B "$DATASET/evaluation/verifier/score.py" --group group_00 --answers "$RUNS/group_00/rep_01/answers"
python3 -B score_joint_archives.py --dataset "$DATASET" --runs "$RUNS" > joint-summary.json.tmp && mv joint-summary.json.tmp joint-summary.json
```

每次正确率取三种设备命中项之和除以整组分母。每组最终正确率取三次命中项之和除以三次总分母。泛化总分只汇总 group_01、02、03，完成后分母应为 **1089**。汇报时保留各组的三个原始整组成绩。历史分设备对照 55/105、113/129、99/105、88/129 另列；当前交接包没有联跑实测分数。

## 相关材料与建议技能

本地汇报为项目目录的 `泛化性实验更新说明2.md`，见 Linux 章节。仓库内的 `evaluation/splits.json` 固定划分；历史证据入口为 `evaluation/results/baseline/review.md`。随包的训练索引和四组题单对应本次发布的数据集。[分组清单](../evaluation/splits.json) · [历史分设备成绩](../evaluation/results/baseline/review.md)

接手时先用 `self-improving-for-codex` 加载项目约定；再次交接时用 `mattpocock-skills:handoff` 记录已核实的真实槽位与剩余数。
