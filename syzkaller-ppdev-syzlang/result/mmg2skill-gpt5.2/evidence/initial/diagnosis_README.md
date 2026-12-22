# group_00 三设备修复材料

一次修复同时读取以下三份记录。历史基线为每个设备单独启动过一次会话，因此这里保留三个原始运行标识。缺交设备也纳入修复。分组、重复次数与成绩在评测目录中记录。

| 设备 | 实际题面 | 按步记录 | ATIF 步骤 / ACP 事件 / LLM 请求 | 已交文件 |
|---|---|---|---:|---:|
| 实时时钟 rtc | [题面](../../../../diagnosis/devices/rtc/task_prompt.md) | [轨迹](../../../../diagnosis/devices/rtc/records/transcript.md) | 35 / 37 / 33 | 2 |
| USB 设备文件系统 usbfs | [题面](../../../../diagnosis/devices/usbfs/task_prompt.md) | [轨迹](../../../../diagnosis/devices/usbfs/records/transcript.md) | 6 / 8 / 4 | 0 |
| 光驱 cdrom | [题面](../../../../diagnosis/devices/cdrom/task_prompt.md) | [轨迹](../../../../diagnosis/devices/cdrom/records/transcript.md) | 39 / 43 / 28 | 2 |

每台设备的目录还含三种机器可读的完整轨迹和交付文件清单。原有事件顺序保持原样，轨迹未删节：按步记录保留完整消息、工具调用、工具返回和模型内部推理，机器可读记录与北大服务器上的运行产物逐字节一致（ATIF、ACP、LLM 三份）。训练材料只收录评分前的公开信息。[整组索引](../../../../diagnosis/index.json)
