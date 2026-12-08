# 可观测性需求：U4 u4-conversation

依据：`inception/requirements-analysis/requirements.md`（NFR6、NFR7）、`inception/domain-design/components.md`（TraceEvent）、`construction/u4-conversation/functional-design/entities.md`。

| 编号 | 需求 | 来源 | 验证方式 |
|---|---|---|---|
| NFR6.1 | 每回合按 turn_id 记录 TraceEvent 列表，字段包括 request_id、tenant_ref、role、路由（route）、红线命中结果（redline_hit 和 pass）、工具名、脱敏参数、source、fetched_at、rule_version、lexicon_version、latency_ms、result_code、receipt_ref | NFR6 | 单元测试：检查一次红线回合和一次分诊回合的 trace 字段 |
| NFR6.2 | tenant_ref 是租户的匿名引用：HMAC-SHA256(租户, trace 盐) 的前 12 位；盐从 Secrets Manager 读取，进程内模式用固定测试盐 | NFR6，NFR3 | 单元测试：trace 中不出现原始租户代码 |
| NFR6.3 | 上游错误只记录错误码，不记录上游返回的原文或异常文本 | NFR6 | 单元测试：工具桩抛出带敏感文本的异常，trace 中只有错误码 |
| NFR6.4 | 部署模式下 trace 写入 CloudWatch Logs 日志组 `/autocs/{env}/conversation`，每回合一条 JSON；进程内模式写本地 JSON Lines 文件，脱敏规则相同 | NFR6 | 单元测试测本地实现；部署后检查日志组 |
| NFR6.5 | 部署模式下输出 CloudWatch 指标（EMF 格式）：回合数、按 status 和 route 分的计数、红线命中数、首答时长、模型调用失败数 | NFR6，NFR7 | 部署后检查指标 |
| NFR6.6 | TurnResult.trace 返回给调用方的内容与写入日志的内容相同，都已脱敏 | NFR6，FR1.1 | 单元测试 |
| NFR6.7 | 每回合 trace 中记录推理配置（model_id、temperature、prompt_version）和 Guardrails 结果（通过、拦截、不可用） | NFR6，NFR2 | 单元测试 |

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`、`construction/u4-conversation/functional-design/entities.md`
