# 技术选型：U2 u2-business-tools

依据：`inception/requirements-analysis/requirements.md`（约束 Python、us-east-1）、`inception/units-generation/unit-of-work.md`（U2 是 MCP 服务器，经 AgentCore Gateway 暴露）、`construction/u2-business-tools/functional-design/functional-spec.md`、`construction/u2-business-tools/functional-design/rules.md`。

| 项目 | 选择 | 理由 |
|---|---|---|
| 语言与包 | Python 3.12，包名 `autocs_tools`，与 U1、U3 共用 `pyproject.toml` | 统一构建与测试 |
| MCP 服务器 | 官方 Python MCP SDK（`mcp` 包），部署模式用 streamable HTTP 传输 | AgentCore Gateway 支持 MCP 服务器作为目标 |
| 进程内调用 | 不走网络，`InProcessToolClient` 直接调用工具处理函数；ToolContext 放在请求的 `_meta` 中传入 | 评测时可以重置夹具和注入时钟（ADR-003） |
| 令牌 | PyJWT（HS256） | 实现 ActorContext 传递契约 |
| 缓存 | 端口加两种实现：内存（进程内）和 Redis 客户端（部署时连接 ElastiCache） | NFR8；租户隔离的缓存键 |
| 队列 | 端口加两种实现：内存和 boto3 SQS | BR4.7 |
| 数据模型 | pydantic v2 | 与 U1 一致 |
| 依赖分组 | `mcp`、`pyjwt` 放主依赖；`redis`、`boto3` 放可选依赖 `aws` | 本地开发只需主依赖 |
| 测试 | pytest | 与 U1、U3 一致 |

## 不采用的方案

- **用 Lambda 作为 Gateway 目标**：可以少维护一个服务，但三个工具共享夹具和缓存，放在一个 MCP 服务里更简单，进程内模式也更容易保持一致。
- **使用 moto 模拟 AWS**：会额外引入依赖，而单元测试只需要端口桩。

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`construction/u2-business-tools/functional-design/functional-spec.md`、`construction/u2-business-tools/functional-design/rules.md`
