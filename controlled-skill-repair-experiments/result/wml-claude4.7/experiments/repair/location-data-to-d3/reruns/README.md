# 交互气泡图两次重跑

任务为 `location-data-to-d3`，使用原 WML 冻结 Skill、OpenHands 和 Paratera Claude Opus 4.7。两次运行使用独立的 Docker 任务实例。题面、数据、Skill 和 verifier 测试源码的字节与历史配置核对一致。云端复用了预装运行时的 Linux/amd64 镜像，保留了镜像 ID。启动阶段曾因 Skill 文件权限使沙箱用户无法读取文件，相关尝试保存在云端，修复后开始正式运行。

| 运行 | 开始测试前的端口状态 | 测试时实际监听 | 点击气泡 → 表格 | 点击表格 → 气泡 | 离线 verifier |
| --- | --- | --- | --- | --- | --- |
| [第 1 次](rerun-01/run-summary.json) | 18765 无监听 | 127.0.0.1:18765，HTTP 200 | 点击 AAPL 气泡，高亮 AAPL 行 | 点击 MSFT 行，高亮 MSFT 气泡 | 15/15 |
| [第 2 次](rerun-02/run-summary.json) | 18766 无监听 | 127.0.0.1:18766，HTTP 200 | 点击 AAPL 气泡，高亮 AAPL 行 | 点击 MSFT 行，高亮 MSFT 气泡 | 15/15 |

两次都用 Chromium 对最终网页执行真实鼠标点击，每次测试重新加载页面，核对对应行或气泡的选中样式。第二次的初版检测曾错把共享 SVG 容器的首个标签当成目标气泡的 ticker。修正检测按 D3 数据绑定匹配 ticker 后，对两个原网页重新测试，结果保存在 `final-clicks/`。初版记录保留在尝试目录顶层。

第 1 次模型还在任务容器里执行了 `python3 -m http.server 8899`，容器轮询确认了 8899 监听。第 2 次没有观察到模型启动网页服务，18766 是交付验证时实际启动的预览端口。两个回环预览服务在检查结束后已关闭，可解压网页 ZIP 后运行 `python3 -m http.server 18765 --bind 127.0.0.1`，在浏览器打开 `http://127.0.0.1:18765/index.html`。

两次原始 verifier 都因云端镜像缺少 `pytest` 写入了 0 分。保留原日志及奖励，并在原任务镜像中挂载已有 pytest 依赖、以只读方式挂载模型导出的网页，重新运行原始 `test_outputs.py`。两次均为 15 项通过。网页未在复核过程中修改。

| 材料 | 第 1 次 | 第 2 次 |
| --- | --- | --- |
| 最终网页 ZIP | [下载](rerun-01/website.zip) | [下载](rerun-02/website.zip) |
| 端口占用记录 | [启动前](rerun-01/final-clicks/preview-port-before.log) | [启动前](rerun-02/final-clicks/preview-port-before.log) |
| 启动命令 | [命令](rerun-01/final-clicks/preview-command.txt) | [命令](rerun-02/final-clicks/preview-command.txt) |
| 实际监听端口 | [监听与 HTTP 响应](rerun-01/final-clicks/preview-listener.log) | [监听与 HTTP 响应](rerun-02/final-clicks/preview-listener.log) |
| 点击测试 | [结果](rerun-01/final-clicks/click-tests.json) · [气泡](rerun-01/final-clicks/bubble-to-table.png) · [表格](rerun-01/final-clicks/table-to-bubble.png) | [结果](rerun-02/final-clicks/click-tests.json) · [气泡](rerun-02/final-clicks/bubble-to-table.png) · [表格](rerun-02/final-clicks/table-to-bubble.png) |
| 原 verifier 与离线复核 | [原日志](rerun-01/native-verifier.log) · [复核日志](rerun-01/offline-verifier/pytest.log) | [原日志](rerun-02/native-verifier.log) · [复核日志](rerun-02/offline-verifier/pytest.log) |
