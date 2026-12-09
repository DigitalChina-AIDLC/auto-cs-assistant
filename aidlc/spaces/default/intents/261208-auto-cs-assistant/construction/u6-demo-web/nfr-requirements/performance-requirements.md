# 性能需求：U6 u6-demo-web

依据：`inception/requirements-analysis/requirements.md`（NFR7、NFR8）、`construction/u6-demo-web/functional-design/functional-spec.md`。

演示页只在本地使用，目标是流畅和离线可用，没有对外的容量或时长承诺。首答时长的度量属于 U4 和 U5，页面只显示后端返回的 latency_ms。

| 编号 | 需求 | 来源 | 验证方式 |
|---|---|---|---|
| NFR7.1 | 页面不增加首答时长：收到响应后立即渲染，不做额外的网络请求；发送期间显示“处理中”，发送按钮禁用，防止重复提交 | NFR7，BR2.2 | 单元测试：用 `fetch` 桩计数，一次发送恰好调用一次；发送期间状态为“处理中”且第二次发送被忽略 |
| NFR7.2 | 页面总大小（HTML、CSS、JS）合计不超过 200 KB，不加载外部脚本、字体和图片 | NFR7，NFR8 | 测试：统计静态目录文件大小；字符串扫描没有 `http://`、`https://` 开头的外部资源引用 |
| NFR7.3 | 显示 trace 和 result 时不阻塞输入：聊天记录达到 200 条时，渲染一次新响应只新增该响应对应的节点，不重绘已有记录；用 document 桩计数，写入次数不超过 `50 + 新响应的字段数` | NFR7 | 单元测试：先放入 200 条记录，再渲染一次响应，统计 document 桩的写入次数 |
| NFR8.1 | 页面离线可用：只依赖本地进程的 `/chat`，不依赖任何外部网络资源 | NFR8 | 测试：静态文件中没有外部地址；Starlette TestClient 挂载冒烟 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u6-demo-web/functional-design/functional-spec.md`
