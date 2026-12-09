# 技术选型：u1-cs-backend

依据：`inception/requirements-analysis/requirements.md`（约束：Python、模型走 Bedrock、业务工具本地实现）、`inception/domain-design/decisions.md`（ADR-001 至 ADR-007）、`inception/units-generation/unit-of-work.md`（单个 Python 进程），以及本阶段问题文件 [Q1]、[Q3]。

| 类别 | 选择 | 理由 |
|---|---|---|
| 语言 | Python 3.11 及以上 | 需求约束；类型标注与标准库 zoneinfo 可用 |
| Web 框架 | FastAPI + Uvicorn [Q1] | 请求与响应用 Pydantic 模型校验，能直接表达 FR6.1 的响应结构；静态文件托管内置 |
| 数据校验 | Pydantic v2 | 统一校验 HTTP 输入、模型结构化输出、工具参数 |
| 模型调用 | boto3 调用 Bedrock Converse API，不引入 Agent 框架 [Q1] | 回合由代码编排（ADR-001），只需要两次固定调用；少一层抽象，超时和错误可控 |
| 默认区域与模型 | **第一天开发默认值，待环境负责人确认**：us-east-1，Claude 3.5 Haiku，模型标识 `anthropic.claude-3-5-haiku-20241022-v1:0`；该区域需按需调用不可用时改用跨区域推理配置文件 `us.anthropic.claude-3-5-haiku-20241022-v1:0`。均通过环境变量配置 [Q3] | 抽取任务对速度敏感。requirements.md 开放问题仍未关闭：部署区域与模型由环境负责人确认，客户资料举例北京区域。换区域或模型后 NFR7.3 要重新测量 |
| 并发模型 | 回合接口写成同步 `def`，由 FastAPI 线程池执行；boto3 客户端设置连接与读取超时 | boto3 是同步阻塞调用，写在 async 接口里会阻塞事件循环，让并发会话排队（NFR5.4） |
| 启动自检 | 提供冒烟脚本：用配置的区域与模型标识发起一次最小 Converse 调用，失败时输出明确错误（区域、模型标识、错误码） | 在课前验证账号与模型可调用（NFR6.3） |
| Guardrails | 可选：配置了 Guardrail 标识时在 Converse 调用中附带，未配置时不用 | 需求假设：不阻塞第一天 |
| 会话与工单存储 | 进程内实现，带接口抽象 | 第一天单进程；NFR5.2 保证可替换 |
| 知识检索 | 本地实现：按条款编号切分 Markdown，按编号取条款 | 需求假设；之后可换 Bedrock Knowledge Bases |
| 规则配置 | 仓库内 JSON 文件（业务规则、红线规则表、图标别名表、拦截规则、上海 16 区区划表） | 版本化、可评审（ADR-002） |
| 测试 | pytest；FastAPI TestClient 做接口测试；模型调用用可替换的桩 | 单元测试不依赖 AWS |
| 代码规范 | Ruff（lint 与格式化） | org 规则：采用项目配置的格式化与 lint 工具 |

## 备选与否决

| 备选 | 否决理由 |
|---|---|
| Strands Agents | 编排由代码掌控，Agent 框架的工具决策能力用不上，反而增加一层不确定性 |
| Flask | 需要额外引入校验库；FastAPI 的 Pydantic 集成更贴合固定响应结构 |
| Claude Sonnet 4 作为默认模型 | 延迟更高，难以满足 P95 8 秒；可通过配置切换做对比 |

## 与可替换性的关系

工具接口与 MCP 工具定义一致（NFR5.1），存储经接口访问（NFR5.2），之后迁到 AgentCore Gateway、DynamoDB、Bedrock Knowledge Bases 时只换适配器。
