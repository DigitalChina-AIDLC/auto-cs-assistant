# 单元拆分 - 澄清问题

依据：`inception/domain-design/components.md`（20 个组件）、`inception/domain-design/decisions.md`（ADR-001 至 ADR-005）、`inception/requirements-analysis/requirements.md`。本方案不做走通骨架（walking skeleton），各单元按依赖关系构建。

拆分思路是按职责和部署目标分组。分组如下：
- 确定性规则类组件（规则、权限、脱敏、红线、分诊）合成一个不依赖 AWS 的库；
- 车辆、车况、工单三个服务和适配器、MCP 工具层合成工具服务；
- 知识导入与检索单独成为一个单元；
- 编排器、两个模型组件、会话、trace 和对话接口合成对话服务；
- 评测器和演示页各自独立成为一个单元。

请在 `[Answer]:` 后填写选项字母；选 X 时请写明您的说法。

## Q1. [架构] 对话服务和工具服务怎么部署？

资料要求工具通过 AgentCore Gateway 以 MCP 提供；评审意见也指出，评测器要在进程内重置夹具和设置时钟（FR9.2，NFR8）。部署方式决定单元的边界和本地运行方式。

A. 两个可部署单元：对话服务部署到 AgentCore Runtime，工具服务作为 MCP 服务器部署，由 AgentCore Gateway 对外暴露。本地评测和演示时，两者在同一个 Python 进程内运行，工具调用走进程内 MCP 客户端，便于重置夹具和注入时钟
B. 一个可部署单元：对话服务和工具服务打包在一起，部署到 AgentCore Runtime；工具不经过 Gateway，直接在进程内调用
C. 每个业务服务（车辆、车况、工单）各自独立部署，再由 Gateway 聚合
X. Other (please specify)

[Answer]: A

## Plan Approval

拆分方案：

| Unit | 类型 | 包含组件 | 依赖 |
|---|---|---|---|
| U1 u1-domain-rules | library | RuleEngine, AccessPolicy, PrivacyFilter, SafetyGuard, TriageService | 无 |
| U2 u2-business-tools | service | BackendAdapters, VehicleService, TelemetryService, CaseService, ToolGateway | U1 |
| U3 u3-knowledge | library | KnowledgeIngestor, KnowledgeRetriever | 无 |
| U4 u4-conversation | service | ConversationOrchestrator, IntentInterpreter, ReplyComposer, SessionMemory, TraceRecorder, ChatApi | U1, U2, U3 |
| U5 u5-golden-evaluator | library | GoldenEvaluator | U2, U4 |
| U6 u6-demo-web | ui | DemoWebUI | U4 |

U1 与 U3 之间没有依赖，可以同时构建；U5 与 U6 之间也没有依赖，同样可以同时构建。

A. Approve Plan
B. Revise Plan
X. Other (please specify)

[Answer]: A
