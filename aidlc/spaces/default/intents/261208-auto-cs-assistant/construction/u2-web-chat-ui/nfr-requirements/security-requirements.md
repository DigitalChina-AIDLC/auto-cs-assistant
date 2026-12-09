# 安全要求：U2 u2-web-chat-ui

依据：`construction/u2-web-chat-ui/functional-design/functional-spec.md`（隐私与安全约束一节）、`inception/requirements-analysis/requirements.md`（NFR1、NFR3、NFR4、NFR6）、`inception/units-generation/unit-of-work-dependency.md`（U1 与 U2 的集成点）。

U2 没有登录认证和授权逻辑：身份由 U1 的演示登录接口在服务端建立，授权与拦截全部在 U1。U2 的安全职责是不泄露、不篡改、不越界调用。

| ID | 要求 | 来源 | 验证方式 |
|---|---|---|---|
| NFR3.1 | 页面不把完整 VIN、手机号或任何回合内容写入 `localStorage`、`sessionStorage`、Cookie 或 URL；`session_id` 只放在页面内存里，刷新页面即丢失 | NFR3；功能设计"隐私与安全约束" | 静态检查 `web/` 中没有这些存储 API 的使用；人工验证刷新后需要重新开始会话 |
| NFR3.2 | 回复、原因码、引用、工单号一律以文本节点插入页面，不使用 `innerHTML` 或其他会解析 HTML 的方式，防止回复内容被当作脚本执行 | NFR3；功能设计"回合结果展示" | 静态检查 `web/` 中没有 `innerHTML`、`outerHTML`、`insertAdjacentHTML`、`document.write`、`eval` |
| NFR3.3 | 页面只请求同源的 `/api/demo/identities`、`/api/demo/login`、`/api/turn`，不请求 `/api/test/*`，不加载外部脚本、字体或样式 | NFR3；`unit-of-work.md` 的 U2 边界 | 静态检查 `web/` 中没有 `/api/test` 字符串，也没有作为 `src`、`href`、`fetch` 目标或 `@import`、`url()` 参数的外部地址（XML 或 SVG 命名空间和注释除外，规则见 Infrastructure Design 的 `cicd-pipeline.md`） |
| NFR3.4 | 回合请求正文只含 `session_id` 与 `message`，不携带身份、租户、角色或车辆；身份与车辆只通过登录接口传一次 | NFR3；FR5.1 | 人工验证：浏览器网络面板中回合请求的正文只有两个字段 |
| NFR3.5 | 身份与车辆列表只显示 U1 返回的 `vehicle_ref`、车型、动力类型，不请求也不显示其他车辆字段 | NFR3；FR5.3 | 人工验证 |
| NFR1.1 | 界面不修改、不隐藏、不改写 U1 返回的 `reply`、`risk_level`、`safety_interrupt`：红色等级时按"高风险"红色醒目显示，`safety_interrupt` 为 `true` 时在气泡顶部显示安全提示 | NFR1 | 人工验证：用 CORE-04 一类的红线输入核对 |
| NFR4.1 | 车况时间 `fetched_at` 按 U1 返回的字符串原样显示，界面不按浏览器所在时区转换 | NFR4 | 人工验证 |
| NFR6.1 | 前端代码和仓库中的 `web/` 目录不出现任何 AWS 密钥或其他凭证；页面不直接调用 Bedrock | NFR6 | U2 自己的静态检查扫描 `web/` 中的密钥模式（U1 的密钥扫描脚本只扫 `backend/`，覆盖不到 `web/`） |

## 威胁说明

- **跨站脚本**：回复内容来自模型和模板，可能含特殊字符。NFR3.2 的文本节点插入是主要防线。
- **会话劫持**：`session_id` 不入存储、不入 URL，降低泄露面。演示接口只在演示或测试模式开启，生产登录不在第一天范围内。
- **误用测试接口**：NFR3.3 保证页面本身不会调用测试控制接口。后端是否在生产模式关闭这些接口属于 U1。
