# 基础设施规格：u2-web-chat-ui

依据：`inception/units-generation/unit-of-work.md`（U2 由 U1 托管，嵌入式部署）、`inception/domain-design/components.md`（WebChatUI 只依赖 ChatGateway）、`construction/u2-web-chat-ui/functional-design/functional-spec.md`（静态文件布局）、`construction/u2-web-chat-ui/nfr-requirements/tech-stack-decisions.md` 与 `performance-requirements.md`、`security-requirements.md`。

U2 是 U1 托管的一组静态文件，没有自己的进程、数据存储或云资源。本单元没有向你提问，所有选择都由上面的依据决定，下面只记录。

## Deployment

| Facet | Choice | Rationale |
|---|---|---|
| 计算模型 | 无。静态文件由 U1 的 Python 进程提供：`/` 返回 `web/index.html`，`/static/` 下提供 `web/` 中的其他文件 | `unit-of-work.md` 规定 U2 嵌入 U1 托管，不单独部署 |
| 网络 | 与 U1 同源同端口。浏览器只访问该进程；页面只请求 `/api/demo/identities`、`/api/demo/login`、`/api/turn` | 同源不需要跨域配置（NFR3.3） |
| 存储 | 无。仓库 `web/` 目录里的三个文件：`index.html`、`app.js`、`style.css`；浏览器端不使用任何存储 | NFR3.1 |
| 环境 | 只有本机一个环境。演示用 `APP_MODE=demo`，评测用 `APP_MODE=test`；`APP_MODE` 为生产值时没有演示登录接口，页面显示"演示登录未开启" | 第一天只做本机演示，生产登录不在范围内 |
| IaC | 不需要 | 没有云资源 |
| 资源规格 | 三个静态文件合计不超过 100 KB，不需要缓存或压缩设置 | NFR7.4 页面 2 秒内可交互 |
| 云依赖 | 无。页面不调用 AWS，也不加载外部资源 | NFR6.1、NFR3.3 |

## Infrastructure Services

| Service | Role | Configuration | Notes |
|---|---|---|---|
| 无 | 不需要数据库、缓存、队列、搜索、CDN、DNS 或负载均衡 | 不适用 | 一个本机演示页面，不需要这些服务 |

## Shared Infrastructure

| Shared Resource | Owner Unit | Consumer Units | Access Boundary |
|---|---|---|---|
| 静态文件托管路径（`/` 与 `/static/`） | U1（u1-cs-backend） | U2（u2-web-chat-ui） | U1 只读 `web/` 目录，拒绝目录外路径；U2 只写 `web/` 目录里的文件 |

## 对 U1 的要求

这些要求在 U1 的实现里已经存在，U2 的代码生成和检查依赖它们：

- `/` 在 `web/index.html` 存在时返回它，不存在时返回占位提示。
- `/static/{path}` 只返回 `web/` 目录内的文件，目录外路径返回 404。
- 演示模式和测试模式都关闭时，`/api/demo/*` 返回 404（页面据此进入"演示登录未开启"状态）。
