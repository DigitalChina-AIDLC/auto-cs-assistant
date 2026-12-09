# 技术选型：U6 u6-demo-web

依据：`inception/requirements-analysis/requirements.md`（约束）、`inception/units-generation/unit-of-work.md`（U6 只交付静态文件）、`construction/u6-demo-web/functional-design/functional-spec.md`。

| 项目 | 选择 | 理由 |
|---|---|---|
| 页面技术 | 原生 HTML、CSS 和 JavaScript（ES2020，不用模块打包），文件为 `index.html`、`app.css`、`app.js`、`catalog.js` | 资料只要求网页聊天演示；没有构建工具就没有依赖，也能离线使用 |
| 静态文件位置 | `web/demo/`（仓库根目录下，U6 的代码生成时新建），由 U4 的 `local_app --static web/demo` 挂载，路径相对于仓库根目录运行；只放 `.html`、`.css`、`.js` 文件 | 与 Python 包分开，不进入 wheel 和 U4 镜像（`pyproject.toml` 的包列表只含 `src` 下的包，U4 的 Dockerfile 只复制 `src`）；U4 已有挂载入口 |
| 请求方式 | 浏览器 `fetch`，同源相对路径 `/chat`，请求头 `X-Autocs-Actor` | 与 U4 现有接口一致 |
| 渲染 | 只用 DOM API（`createElement`、`textContent`） | 防止注入（NFR3.2） |
| 页面逻辑的可测试结构 | 纯逻辑函数（构造请求、长度检查、错误文案、响应整理成展示数据）放在 `app.js` 前半部分，并在末尾以 `if (typeof module !== "undefined") module.exports = {...}` 导出，供 `node --test` 引入；浏览器里的 DOM 绑定放在后半部分 | 不引入框架也能单独测试逻辑 |
| 测试 | Python：pytest 加 Starlette TestClient（挂载冒烟、静态文件扫描、catalog 与夹具一致性）；JavaScript：Node 内置 `node --test`，最低 Node 18，用最小的 document 桩和 fetch 桩，不引入 jsdom。Node 不是运行项目的必需环境，但是页面逻辑测试的必需环境：本地没有 Node 时，pytest 把 JavaScript 测试标为跳过并在输出中写明“页面逻辑未验证”；流水线的页面测试阶段必须安装 Node 18 或更高版本，缺少时该阶段失败，不允许跳过 | 不新增第三方依赖；避免“跳过”被当作通过 |
| 样式 | 单个 CSS 文件，系统字体，不引用外部字体和图标 | 离线可用 |

## 不采用的方案

- **React、Vue 等框架和构建工具**：这是一个只有一个页面、几个组件的演示页，框架会带来 Node 构建链和依赖，超出本期范围。
- **Streamlit 或 Gradio**：需要额外的 Python 服务和依赖，也无法按要求挂载在 U4 的本地入口上。
- **Playwright 等浏览器自动化测试**：需要下载浏览器，离线环境不可用；本期用 `node --test` 加字符串扫描加挂载冒烟替代，真实浏览器的交互由使用者手动演示验证。

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`construction/u6-demo-web/functional-design/functional-spec.md`
