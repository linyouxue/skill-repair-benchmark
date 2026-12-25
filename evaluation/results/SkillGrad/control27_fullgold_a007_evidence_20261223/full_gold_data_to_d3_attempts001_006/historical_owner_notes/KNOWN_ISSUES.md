# 已知问题

- 003 的 `test_legend_completeness` 在 `legend.first.inner_text().lower()` 抛出 `Node is not an HTMLElement`。14 项通过，原生 reward 0.0，正式分类 `EVALUATOR_INVALID`。截图可见图例，但完整 HTML、JS、CSS、数据及 D3 库没有可验证输出树。`text_content()` 草案只归档，没有复跑。
- 004 的隔离正式路径验收为 Warm 3/3、Cold 1/1，使用 Docker exec 和 agent UID 1001。生命周期最小修复 `9f7b132c980d62d0ce240945db00285b1c5e3577fca1cb871a022e135af7c2c1` 验证了进程匹配和退出回收。该结果不覆盖 005/006 的模型读取超时。
- 005/006 的超时直接证据属于客户端或网关。006 gateway stderr 显示 aiohttp `SocketTimeoutError`，本地访问日志报 408。缺上游关联 ID、完整 wire 请求体及部署方归属。CODING_TATU 号池异常尚未证实。
- 精确路由 `AIHUBMIX-default`、`AZUREOPENAI-default` 的两个独立文本探针返回 200，实际部署方未独立验证。供应商用量查询返回 403，长请求、流式、工具、多轮及 OpenHands 消费均未验收。
