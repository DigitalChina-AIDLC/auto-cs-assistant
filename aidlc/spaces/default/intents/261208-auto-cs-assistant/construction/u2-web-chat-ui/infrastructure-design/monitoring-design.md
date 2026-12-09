# 监控设计：u2-web-chat-ui

依据：`construction/u2-web-chat-ui/nfr-requirements/performance-requirements.md`（NFR7.1 至 NFR7.5）、`security-requirements.md`、`construction/u2-web-chat-ui/functional-design/functional-spec.md`（"不展示 trace"一条假设）。

U2 是本机演示页面，没有自己的指标、日志或告警系统。回合的延迟、结果码和 trace 由 U1 记录和保存（U1 的监控设计），页面不上报任何数据。本阶段没有向你提问。

## Metrics & KPIs

| Metric | Source | Threshold | Why it matters |
|---|---|---|---|
| 页面是否可交互 | 人工在浏览器中打开 `/` | 2 秒内可选择身份（NFR7.4） | 第一天演示时第一眼可用 |
| 回合等待是否超时 | 人工验证：停掉后端响应 | 30 秒内回到可输入状态（NFR7.1） | 页面不能一直卡在发送中 |
| 浏览器控制台错误数 | 浏览器开发者工具的控制台 | 正常操作下为 0 | 脚本错误会让页面不可用 |

## Alerts

| Alert | Condition | Severity | Routes to |
|---|---|---|---|
| 无 | 不设告警；演示时由操作的人在浏览器里直接看到错误提示（页面的系统提示和 `DEMO_UNAVAILABLE` 状态） | 不适用 | 不适用 |

## SLIs / SLOs

| SLI | SLO target | Measurement window |
|---|---|---|
| 无 | 不设服务水平目标。后端回合延迟的目标在 U1 的 NFR 里 | 不适用 |

## Logs & Tracing

- 页面不写日志文件，不上报日志。错误只显示在页面上；开发时可在浏览器控制台查看。
- 页面不显示 `trace`，也不在前端保存它。回合的 `trace_id` 对照复盘，使用 U1 的本地 trace 日志。
- 不做仪表盘。
