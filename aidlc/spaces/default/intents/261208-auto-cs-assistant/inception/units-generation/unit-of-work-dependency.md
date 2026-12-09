# 工作单元依赖图

依据 `inception/units-generation/unit-of-work.md`、`inception/domain-design/components.md` 的组件依赖，以及 `inception/requirements-analysis/requirements.md`。本文件只描述依赖拓扑，不给出构建顺序（构建顺序由 Delivery Planning 决定）。

## 依赖关系

- **U2 u2-web-chat-ui 依赖 U1 u1-cs-backend**：界面调用 U1 的回合 API，并由 U1 托管；端到端验证需要 U1 运行。
- **U3 u3-evaluator 依赖 U1 u1-cs-backend**：评测脚本经 HTTP 调用 U1 的回合 API 和测试控制接口；跑黄金数据集需要 U1 运行。
- **U1 不依赖其他单元。**
- U2 与 U3 之间没有依赖。

```mermaid
graph TD
  U2[u2-web-chat-ui] -->|回合 API| U1[u1-cs-backend]
  U3[u3-evaluator] -->|回合 API 与测试控制接口| U1
```

<!-- Text fallback: U2 和 U3 都依赖 U1，U1 不依赖任何单元，U2 与 U3 之间没有依赖，图无环。 -->

## 集成点

| 提供方 | 使用方 | 集成方式 | 内容 |
|---|---|---|---|
| U1 | U2 | 同步 HTTP（JSON），仅演示模式或测试模式 | 演示登录 / 身份选择契约：`GET /api/demo/identities` 返回可选登录身份及每个身份名下可选的车辆（来自夹具，只含 vehicle_ref、车型、动力类型，不含完整 VIN 与手机号）；`POST /api/demo/login`（actor_id、selected_vehicle，可为空）由 U1 在服务端建立会话与可信上下文，返回 session_id。之后的回合请求只带 session_id，身份与当前车辆从服务端会话读取，不从请求正文读取（FR5.1）。切换身份或车辆时重新调用登录，得到新会话（FR5.5）。演示模式与测试模式都关闭时这两个接口不存在 |
| U1 | U2 | 同步 HTTP（JSON） | 回合 API：请求含 session_id 与消息；响应含 `status`、`result`、`citations`、`trace`、`reply`（FR6.1） |
| U1 | U2 | 静态文件托管 | U2 的产出放在仓库 `web/` 目录；U1 在根路径 `/` 提供 `web/index.html`，在 `/static/` 下提供 `web/` 中的其他文件 |
| U1 | U3 | 同步 HTTP（JSON） | 回合 API，与 U2 相同 |
| U1 | U3 | 同步 HTTP（JSON），仅测试模式 | 测试控制接口（ADR-005）：`POST /api/test/reset` 重置夹具、会话与工单存储，并按用例 `setup` 设置身份（actor_id）、当前车辆（selected_vehicle，可为空）、时钟（now）和夹具变体（fixture_variant），在服务端建立会话与可信上下文后返回新的 session_id；之后 U3 的回合请求与 U2 一样只带 session_id。`GET /api/test/counters` 返回工单与预约新增量（第一天预约固定为 0）。不再使用请求头注入身份：可信上下文只来自服务端会话（演示登录或测试重置），这一点取代 `components.md` 中 ChatGateway"测试模式下的请求头"的写法 |

单元之间不共享数据存储，也不共享代码。

## 可并行开发的单元

- U2 与 U3 之间没有依赖。只要 U1 的回合 API 和测试控制接口可用，两者就可以分别在各自的项目副本里同时构建。
- 合法的拓扑顺序有两种：U1 → U2 → U3，或 U1 → U3 → U2。

## 机器可读依赖块

```yaml
units:
  - name: u1-cs-backend
    kind: service
    depends_on: []
  - name: u2-web-chat-ui
    kind: ui
    depends_on: [u1-cs-backend]
  - name: u3-evaluator
    kind: service
    depends_on: [u1-cs-backend]
```
