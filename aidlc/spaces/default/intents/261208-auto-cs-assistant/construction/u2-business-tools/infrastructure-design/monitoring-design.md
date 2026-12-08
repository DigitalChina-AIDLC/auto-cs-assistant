# 监控设计：U2 u2-business-tools

依据：
- `construction/u2-business-tools/nfr-requirements/observability-requirements.md`（NFR6.1 至 NFR6.3）
- `construction/u2-business-tools/nfr-requirements/performance-requirements.md`（NFR7.1 至 NFR7.3）
- `construction/u2-business-tools/nfr-requirements/reliability-requirements.md`
- `inception/domain-design/components.md`

## 指标

| 指标 | 来源 | 阈值 | 作用 |
|---|---|---|---|
| `ToolCalls`（按 tool、result_code 区分） | 嵌入式指标格式（EMF），写入 CloudWatch | 无 | 观察调用量和错误码分布 |
| `ToolLatencyMs` 的 P95（按 tool 区分） | EMF | 不超过 20 毫秒，不含 T-Box | NFR7.1 |
| `TelemetrySource`（按 source 区分） | EMF | historical 加 none 的占比低于 20% | 车况降级比例 |
| `NotAccessibleCount` | EMF | 无 | 发现越权或枚举车辆的尝试 |
| `ContextInvalidCount` | EMF | 大于 0 时告警 | 令牌或上下文校验失败 |
| `CaseNotifyPending` | EMF | 无 | 消息补发的积压情况 |
| SQS `ApproximateAgeOfOldestMessage` | SQS 自带指标 | 超过 300 秒 | 坐席消费积压 |
| 死信队列 `ApproximateNumberOfMessagesVisible` | SQS 自带指标 | 大于 0 | 有消息最终没有发出 |

## 告警

| 告警 | 条件 | 严重程度 | 通知对象 |
|---|---|---|---|
| 工单消息进入死信队列 | 死信队列中可见消息数大于 0，持续 1 分钟 | P1 | 值班 SNS 主题，再转给运维团队 |
| 上下文校验失败 | `ContextInvalidCount` 在 5 分钟内大于 0 | P2 | 值班 SNS 主题 |
| 坐席消费积压 | 最早消息的等待时间超过 300 秒 | P2 | 值班 SNS 主题，同时通知客服主管 |
| 工具错误率 | 5 分钟内 result_code 不为 OK 的比例超过 20% | P2 | 值班 SNS 主题 |

## SLI 与 SLO

| SLI | SLO 目标 | 统计窗口 |
|---|---|---|
| 工具调用成功率（不含业务错误码） | 试点阶段暂不设定，W10 时按灰度数据确定 | 30 天滚动 |
| 工具层耗时 P95 | 不超过 20 毫秒 | 1 天 |

## 日志与链路

- 每次调用写一条 JSON 结构化日志，字段见 NFR6.1，内容已经过脱敏，`tenant_ref` 是哈希后的租户标识。
- 每条日志都带 request_id 和 turn_id，与 U4 的 trace 关联。
- 仪表盘 `autocs-tools-{env}`：展示调用量、错误码分布、耗时 P95、车况来源分布、SQS 积压。

## Sources

- `construction/u2-business-tools/nfr-requirements/observability-requirements.md`、`performance-requirements.md`、`reliability-requirements.md`、`inception/domain-design/components.md`
