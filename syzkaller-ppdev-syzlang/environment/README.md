# 修复题环境

并口修复题沿用 SkillsBench 固定提交中的原始环境和三份 Skill。本目录按引用保存环境，文件列表和 Git 对象编号见[修复来源清单](../source/repair.json)。导出 `train` 时，导出器从 `--skillsbench` 指定的本地 Git 仓库读取这四个文件，并逐一核对原始内容。导出的任务根目录包含题面、完整训练环境和原 verifier。[导出方法](../README.md#导出修复题和泛化题)

四组泛化题使用独立的静态文档环境。作答端只收到题单、公开头文件和该设备的说明。[测试环境](../evaluation/shared/)
