# 技术选型：U4 u4-conversation

依据：`inception/requirements-analysis/requirements.md`（约束：Python、Strands Agents、boto3、AgentCore Runtime、us-east-1）、`inception/units-generation/unit-of-work.md`（U4）、`construction/u4-conversation/functional-design/functional-spec.md`。

| 项目 | 选择 | 理由 |
|---|---|---|
| 语言与包 | Python 3.12，包名 `autocs_conversation`，与 U1、U2、U3 共用 `pyproject.toml` | 统一构建与测试 |
| Agent 框架 | Strands Agents SDK（`strands-agents`），BedrockModel，temperature=0；Agent 不注册工具，只用结构化输出（pydantic 模型 IntentFrame） | 约束要求；代码编排（ADR-001） |
| 模型 | 模型标识由配置 `AUTOCS_MODEL_ID` 给出，默认取 us-east-1 可用的 Claude 系列跨区推理配置；最终型号在基础设施设计阶段确认 | 需求“待定问题” |
| Guardrails | boto3 `bedrock-runtime.apply_guardrail`，Guardrail ID 和版本由配置给出 | FR1.4 |
| HTTP 接口 | Starlette 加 uvicorn；部署模式实现 AgentCore Runtime 的 HTTP 约定（`POST /invocations`、`GET /ping`，端口 8080）；本地 `local_app` 提供 `POST /chat` 并可挂载静态目录 | 轻量，可同时满足 Runtime 和本地演示 |
| MCP 客户端 | 官方 `mcp` 包（版本上限与 U2 一致 `<2`），streamable HTTP 传输 | 与 U2 一致 |
| 令牌 | PyJWT（HS256） | 与 U2 契约一致 |
| 会话与记忆 | 端口加两种实现：内存（进程内）和 AgentCore Memory（boto3 `bedrock-agentcore`） | NFR4.5 |
| trace | 端口加两种实现：JSON Lines 文件和 CloudWatch Logs（EMF） | NFR6.4，NFR6.5 |
| 数据模型 | pydantic v2 | 与其他单元一致 |
| 依赖分组 | `strands-agents`、`starlette`、`uvicorn` 放主依赖；`boto3` 已在可选依赖 `aws` 中 | 本地开发和离线测试只需主依赖 |
| 测试 | pytest；模型、Guardrails、工具、检索都用桩 | NFR8.1 |

## 不采用的方案

- **让 Strands Agent 直接调用 MCP 工具**：写法更简单，但工具调用顺序由模型决定，无法保证红线回合不读车况和每回合调用次数（ADR-001、NFR5.1）。
- **用 FastAPI**：功能更多，但本单元只有两个接口，Starlette 已够用，依赖更少。
- **会话放 DynamoDB**：资料允许“AgentCore Memory 或带过期时间的会话表”。AgentCore Memory 同时提供短期会话和长期记忆，少维护一张表。

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`construction/u4-conversation/functional-design/functional-spec.md`
