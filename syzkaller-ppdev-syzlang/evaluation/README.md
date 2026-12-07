# 四组受控泛化测试

每组下的 `inputs/` 保存三道设备题单，`verifier/expected_output.json` 保存三题的逐项 GT。用并口原题修复并冻结 Skill 后，为每台设备单独导出一个任务。每次导出只向私有 verifier 提供当前题目的 GT。每次交 `dev_<设备>.txt` 和 `dev_<设备>.txt.const`，后者覆盖 amd64 和 386。[设备配对、接口数和各组分母](../README.md#训练与泛化测试)

| 数据组 | 可导出的设备 | 每道题的接口数 | 三题合计分母 |
|---|---|---:|---:|
| `group_00` | rtc、usbfs、cdrom | 16 | 105 |
| `group_01` | rtc、usbfs、cdrom | 20 | 129 |
| `group_02` | floppy、video4linux、ptmx | 16 | 105 |
| `group_03` | floppy、video4linux、ptmx | 20 | 129 |

导出时将路径指向新目录，将该目录的父目录作为执行器的 `tasks_root`。不同组各用独立运行目录。以下命令导出 B 套的 16 接口视频采集题。

```bash
python syzkaller-ppdev-syzlang/evaluation/prepare_task.py --split group_02 --device video4linux --output runs/group_02/tasks/linux-interface-video4linux
```

单题评分写入 `reward.txt`、`accuracy.json` 和 `items.json`。整组先合计命中项，再除以三题的总分母。参考答案、等价写法和单项错误已通过[评分器校验](results/README.md)。
