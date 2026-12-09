# 监控设计：U4 u4-conversation

依据：`construction/u4-conversation/nfr-requirements/observability-requirements.md`、`performance-requirements.md`、`security-requirements.md`；`construction/u4-conversation/infrastructure-design/infrastructure-specification.md`。

## 指标（CloudWatch，命名空间 `AutoCS/Conversation`，维度 env）

| 指标 | 来源 | 说明 |
|---|---|---|
| Turns | EMF | 回合数，另按 status、route 两个维度分别统计 |
| RedlineHits | EMF | 红线命中数，按 symptom_code 统计 |
| RedPhraseBlocked | EMF | 答复中出现禁用短语、被替换为模板的次数（NFR1.2） |
| FirstReplyLatencyMs | EMF | 首答时长，统计 p50 和 p95（NFR7.1） |
| ModelErrors | EMF | 模型调用失败或超时次数 |
| IntentSchemaInvalid | EMF | 意图识别输出不符合 schema 的次数 |
| GuardrailUnavailable | EMF | Guardrails 不可用的次数 |
| ToolUnavailable | EMF | 工具服务不可用（UPSTREAM_UNAVAILABLE）的次数 |
| CaseNotifyPending | EMF | 工单回执带 notify_error 的次数 |

## 告警

| 告警 | 条件 | 处理 |
|---|---|---|
| 禁用短语出现 | RedPhraseBlocked 在 5 分钟内大于 0 | 通知值班；说明模型措辞偏离，检查提示词和模型版本 |
| 首答时长退化 | FirstReplyLatencyMs p95 连续 3 个 5 分钟周期超过 8000 毫秒 | 通知值班 |
| 模型不可用 | ModelErrors 占 Turns 的比例 5 分钟内超过 10% | 通知值班；检查 Bedrock 配额和区域状态 |
| 工具服务不可用 | ToolUnavailable 5 分钟内大于 5 | 通知值班；同时查看 U2 的告警 |
| 工单待补发 | CaseNotifyPending 5 分钟内大于 0 | 通知坐席主管人工跟进 |
| 运行时错误 | Runtime 的 5xx 比例 5 分钟内超过 5% | 通知值班；按 cicd-pipeline.md 回滚 |

告警通过 SNS 主题 `autocs-alerts-{env}` 发送，订阅人由客户提供。

## 日志

- 日志组 `/autocs/{env}/conversation`，每回合一条 JSON（TraceEvent 列表加推理配置），已脱敏；保留 30 天。
- 常用 Logs Insights 查询：按 request_id 复盘一回合；按 route 统计 status；列出 RedPhraseBlocked 的回合。
- 日志中不出现原始租户代码（只有 tenant_ref）、手机号、完整 VIN、区县以下位置（NFR3.2、NFR6.2）。

## 仪表盘

`AutoCS-Conversation-{env}`：回合数和 status 分布、红线命中、首答时长 p50 和 p95、模型和工具错误、Guardrails 状态。

## Sources

- `construction/u4-conversation/nfr-requirements/observability-requirements.md`、`performance-requirements.md`、`security-requirements.md`
- `construction/u4-conversation/infrastructure-design/infrastructure-specification.md`
