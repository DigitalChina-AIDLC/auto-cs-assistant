# 工作单元拆分 - 澄清问题

依据 `inception/domain-design/components.md` 的 12 个组件和 `decisions.md` 的 7 条 ADR。下面两个问题决定把组件分成几个可独立构建、测试的单元，以及它们如何部署。

## Q1. [架构师] 单元粒度

12 个组件按什么粒度分成工作单元？每个单元在构建阶段会各自做一遍功能设计、代码生成和测试。

A. 中等粒度，6 个单元：判定规则（RequestGuard + SafetyTriage）、业务工具（VehicleService + CaseService）、知识与回复（KnowledgeBase + ReplyComposer + ModelAdapter）、对话服务（ChatGateway + TurnOrchestrator + TraceRecorder）、网页界面（WebChatUI）、评测脚本（Evaluator）
B. 粗粒度，3 个单元：后端（全部后端组件）、网页界面、评测脚本
C. 细粒度，每个组件一个单元，共 12 个
X. Other (please specify)

[Answer]: B

## Q2. [开发] 部署形态

第一天在本地运行，之后可能迁到 AgentCore Runtime。后端怎么部署？

A. 一个 Python 进程（模块化单体）：同时提供回合 API、测试控制接口和网页界面的静态页面；评测脚本单独运行，经 HTTP 调用
B. 后端 API 与网页界面分成两个进程（界面单独起一个静态服务器或前端开发服务器）；评测脚本单独运行
X. Other (please specify)

[Answer]: A
