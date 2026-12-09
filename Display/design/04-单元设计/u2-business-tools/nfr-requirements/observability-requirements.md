# 可观测性需求：U2 u2-business-tools

依据：`inception/requirements-analysis/requirements.md`（NFR6）、`construction/u2-business-tools/functional-design/rules.md`、`construction/u2-business-tools/functional-design/functional-spec.md`；资料 `03-权限记忆与运行边界.md`「一条可复盘的 trace」。

| ID | 需求 | 来源 | 验收方式 |
|---|---|---|---|
| NFR6.1 | 每次工具调用都返回一条结构化的调用记录，由 U4 写入 trace。记录包括：tool、脱敏后的入参、result_code（OK 或错误码，包括 CONTEXT_INVALID）、source、fetched_at、latency_ms、receipt_ref（工单号）、tenant_ref（租户的匿名引用） | NFR6 | 单元测试：检查调用记录的字段 |
| NFR6.2 | 上游错误只记录错误码，不记录上游返回的原文 | NFR6 | 单元测试 |
| NFR6.3 | 部署模式下，按工具名和结果码输出 CloudWatch 指标：调用次数、错误次数和耗时 | NFR6 | 部署后在 CloudWatch 中检查 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u2-business-tools/functional-design/rules.md`、`construction/u2-business-tools/functional-design/functional-spec.md`
