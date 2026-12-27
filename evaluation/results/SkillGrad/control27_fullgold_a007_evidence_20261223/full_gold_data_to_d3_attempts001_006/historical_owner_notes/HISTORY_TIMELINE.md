# 历史时间线

| Attempt | 分类 | 开始时间（北京时间） | 原生 reward | 原始证据 |
| --- | --- | --- | ---: | --- |
| 001 | INFRA_INVALID | 2026-11-24T00:11:34.611+08:00 | — | ACP -32603 Internal error。由历史索引和 provenance 证实，捕获 1 条模型轨迹。 |
| 002 | INFRA_INVALID | 2026-11-25T00:39:07.253+08:00 | — | install_agent → setup_sandbox_user → Docker Compose exec 达到 120 秒超时。ACP 为空，无桩位判决。 |
| 003 | EVALUATOR_INVALID | 2026-11-28T12:50:27.374+08:00 | 0.0 | 原版 pytest 14/15。SVG 图例文本读取抛出异常，行业名称断言未执行。 |
| 004 | INFRA_INVALID | 2026-12-06T13:43:13.317+08:00 | — | ACP session_new 在首个 prompt 前超时。原生 iterations 空值，运行取证确认实际 0 次。 |
| 005 | INFRA_INVALID | 2026-12-06T21:03:38.919+08:00 | — | 第 6 次模型请求约 600.042 秒超时。5 条成功共 67,042 Token。保存 52 个文件和 2,713,830 字节，无 HTML。 |
| 006 | INFRA_INVALID | 2026-12-07T23:00:22.138+08:00 | — | 一次握手失败后握手成功。第 1 次模型请求约 600.249 秒超时，后 2 条成功共 40,021 Token。正式输出 0 文件。 |

历史索引曾记录 003 的原生 FAIL 表述。后续复核及发布槽位表明确 `EVALUATOR_INVALID`，有效成员表无此槽位。资格先验与正式尝试分列。
