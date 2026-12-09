# 可扩展性需求：u1-cs-backend

依据：`inception/requirements-analysis/requirements.md`（NFR5）、`inception/domain-design/decisions.md`（ADR-003）、`inception/units-generation/unit-of-work.md`（单个 Python 进程）。第一天是本地单进程演示与评测，不做水平扩展；这里只定让以后能扩展的约束。

| ID | 需求 | 验证方式 |
|---|---|---|
| NFR5.1 | 业务工具接口（名称、参数、返回字段）与 `MCP工具定义.json` 一致，第一天的夹具适配器可以换成 AgentCore Gateway 后端而不改编排代码 | 契约测试：按 MCP inputSchema 校验工具调用参数 |
| NFR5.2 | 会话存储与工单存储通过接口访问，第一天用进程内实现，之后可换成外部存储（如 DynamoDB）而不改编排代码 | 代码评审：编排器只依赖存储接口 |
| NFR5.3 | 回合处理不依赖进程内全局可变状态（会话、工单都经存储接口），以便将来多实例部署 | 代码评审 |
| NFR5.4 | 第一天并发目标：同时 5 个会话（评测脚本串行加演示界面）时功能正确、无会话串号，单回合耗时仍满足 NFR7.3 | 接口测试：并发 5 个会话各跑一例，断言结果正确、调用模型的回合 P95 不超过 8 秒（模型桩模拟 2 秒延迟） |
