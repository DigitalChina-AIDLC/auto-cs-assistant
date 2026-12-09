# 可扩展性需求：U4 u4-conversation

依据：`inception/requirements-analysis/requirements.md`（NFR4、约束）、`inception/units-generation/unit-of-work.md`（U4 部署到 AgentCore Runtime）、`construction/u4-conversation/functional-design/functional-spec.md`。

| 编号 | 需求 | 来源 | 验证方式 |
|---|---|---|---|
| NFR4.5 | 对话服务无状态：会话和长期事实放在 AgentCore Memory，trace 写 CloudWatch Logs；进程内的内存实现只用于本地和评测。AgentCore Memory 不开启自动抽取长期记忆的策略：会话状态以带 expires_at 的事件保存，读取时由代码判断 30 分钟过期；长期事实由代码在建单后写入已脱敏的摘要，“90 天内同类问题”由代码按 occurred_on 过滤 | NFR4，BR7.1，BR7.2，NFR3 | 设计审查；单元测试测内存实现的过期和过滤逻辑 |
| NFR4.6 | AgentCore Runtime 按会话隔离运行；同一 session_id 的请求路由到同一 Runtime 会话（runtimeSessionId 取 session_id） | NFR4，NFR2.5 | 部署后检查 |
| NFR4.7 | 试点负载假设：两个租户合计峰值 5 个并发会话、每秒 2 个回合；每回合 2 次模型调用。超出时由 Bedrock 限流，返回 unavailable，不排队 | NFR4 | 部署后做冒烟压测，记录实际数据 |
| NFR4.8 | 多租户扩展：新增租户只需在 ActorContext 来源（身份表或 Cognito）和车辆数据中增加数据，不修改编排代码 | NFR4 | 设计审查 |

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`construction/u4-conversation/functional-design/functional-spec.md`
