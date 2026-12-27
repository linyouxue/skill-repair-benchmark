# Controlled22 · Full Gold Data-to-D3 负责人交接

任务槽位 `full-gold-data-to-d3`，官方任务 `data-to-d3`，条件 `full_gold`。正式历史包含 **6 次尝试（001–006）**。槽位仍缺有效原生判决，Attempt 007 未启动。

| Attempt | 分类 | 开始时间（北京时间） | 原生 reward | 原始证据结论 |
| --- | --- | --- | ---: | --- |
| 001 | INFRA_INVALID | 2026-11-24T00:11:34.611+08:00 | — | ACP -32603 Internal error。由历史索引和 provenance 证实，捕获 1 条模型轨迹。 |
| 002 | INFRA_INVALID | 2026-11-25T00:39:07.253+08:00 | — | install_agent → setup_sandbox_user → Docker Compose exec 达到 120 秒超时。ACP 为空，无桩位判决。 |
| 003 | EVALUATOR_INVALID | 2026-11-28T12:50:27.374+08:00 | 0.0 | 原版 pytest 14/15。SVG 图例文本读取抛出异常，行业名称断言未执行。 |
| 004 | INFRA_INVALID | 2026-12-06T13:43:13.317+08:00 | — | ACP session_new 在首个 prompt 前超时。原生 iterations 空值，运行取证确认实际 0 次。 |
| 005 | INFRA_INVALID | 2026-12-06T21:03:38.919+08:00 | — | 第 6 次模型请求约 600.042 秒超时。5 条成功共 67,042 Token。保存 52 个文件和 2,713,830 字节，无 HTML。 |
| 006 | INFRA_INVALID | 2026-12-07T23:00:22.138+08:00 | — | 一次握手失败后握手成功。第 1 次模型请求约 600.249 秒超时，后 2 条成功共 40,021 Token。正式输出 0 文件。 |

003 的 pytest 原始输出、15 项 CTRF 结果、四张原始截图、ACP/LLM 及容器取证均已归档。完整 `/root/output` 未恢复。004 的生命周期最小修复通过隔离验收。005、006 的真实上游部署方与超时根因尚待核实。

环境基础为 BenchFlow 0.6.7、OpenHands CLI `2df8a2835d3f1bd2f2eadf5a7a2e1ad0dfb0d271`、SDK/tools 1.28.1、`vllm/gpt-5.2`、60 iterations。包内有历史工作树、启动器、Docker 材料、冻结输入与运行证据。精确复现需要获授权的原镜像、原项目配置、受限 Prepared 资产以及合法凭据。

正式尝试已知费用 **$0.49409360**。至少 3 笔请求费用 unknown。002、004 的供应商请求总数未得到独立证实。资格和诊断探针分别计账。[费用汇总](05_cost_and_provenance/COST_SUMMARY.csv)

从[负责人指南](OWNER_HANDOFF_GUIDE.md)开始。包中含 organizer/evaluator 专用 Verifier 及原始轨迹的交接副本，保存在授权访问范围内。[完整性清单](MANIFEST/SHA256SUMS)
