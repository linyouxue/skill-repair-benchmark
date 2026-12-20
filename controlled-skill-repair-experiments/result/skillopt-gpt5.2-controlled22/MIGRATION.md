# 控制变量实验迁移说明

目标：`controlled-skill-repair-experiments/result/skillopt-gpt5.2-controlled22/`。

原始归档以 `archive/` 保存。它直接引用固定提交 `fdedc4277a67d460db5ef4cf4a82e47b91f3058a` 中 `evaluation/results/SkillOpt-GPT52-ControlledLocationSingle-R2L5-20261101` 的 Git 树对象 `6d33c316b8bd9f70c4cd15434439fefc4b3faea3`，包含 4,197 个原始文件。迁移不重新序列化原始 JSON，也不重新计算历史分数。

原目录的输入、候选、逐轮修复日志、22 条条件、55 个选定执行单元、对照运行、已归档的失败/重试和汇总均保留。旧归档省略的 prepared/ 是可重建的执行输入，不能据此声称归档保存了所有原沙盒工作区。

新增的逐条件过程索引放在 archive/ 外面，使用相对路径指向同次运行的实际材料。实际加载证据按强度区分配置路径、同次快照哈希和轨迹中观察到的加载，不把请求路径单独当作完整加载证明。

当前 reported 结果保持：原生任务满分 11/22；严格语义完整修复 4/22。二者用途不同。历史无效尝试不进入这两个计数。

迁移完成后，基础实验 README 指向统一 controlled 目录；原分支和固定提交继续作为溯源入口，不再是负责人寻找结果的唯一入口。
