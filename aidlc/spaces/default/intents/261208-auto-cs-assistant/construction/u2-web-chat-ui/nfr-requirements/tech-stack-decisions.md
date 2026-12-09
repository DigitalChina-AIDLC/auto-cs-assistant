# 技术栈决定：U2 u2-web-chat-ui

依据：`inception/units-generation/unit-of-work.md`（U2 的实现说明与约束）、`construction/u2-web-chat-ui/functional-design/frontend-components.md`（文件布局）、`inception/requirements-analysis/requirements.md`（NFR3、NFR6）。这些选择在前面的阶段已经定下，这里只记录并给出理由。

| 项目 | 选择 | 理由 | 对应要求 |
|---|---|---|---|
| 页面技术 | 静态 HTML、浏览器原生 JavaScript、CSS | `unit-of-work.md` 规定不引入前端构建工具链，保持为可直接由 U1 托管的静态文件 | NFR7.4 |
| 前端框架 | 不使用 | 页面只有身份选择、消息列表、输入区三块，状态由一个页面对象持有，框架带来的依赖和构建步骤超过收益 | NFR7.4 |
| 第三方库与外部资源 | 不引入，不加载外部脚本、字体、样式 | 减少供应链与外部请求风险 | NFR3.3 |
| 托管方式 | U1 在 `/` 提供 `web/index.html`，在 `/static/` 下提供 `app.js`、`style.css` | 与 U1 同源，不需要跨域配置，也不需要单独部署 | NFR3.3 |
| 与后端通信 | 浏览器原生 `fetch`，同源相对路径，JSON | 不需要额外 HTTP 库；超时用 `AbortController` 实现 | NFR7.1、NFR7.2 |
| 文本渲染 | 只用文本节点（`textContent`、`createTextNode`） | 防止回复内容被当作脚本执行 | NFR3.2 |
| 会话保存 | 只在页面内存，不使用任何浏览器存储 | 不留存车辆与回合内容 | NFR3.1 |
| 浏览器范围 | 近两年发布的桌面版 Chrome、Edge、Firefox、Safari | 第一天只做本机演示；`fetch` 与 `AbortController` 在这些版本中都支持 | NFR7.4 |
| 测试方式 | 不引入前端测试框架；`web/` 的静态检查（NFR3.1 至 NFR3.3、NFR6.1 中列出的字符串）由 U1 仓库中的检查脚本或测试执行，其余按人工验证清单核对 | 与 Minimal 测试策略一致：一条要求一个可验证的检查 | 全部 |

## 未选择的方案

- **React 或 Vue**：需要构建步骤，与 `unit-of-work.md` 的约束冲突。
- **服务端渲染页面**：会把界面逻辑放进 U1，违反 U1 与 U2 的边界。
