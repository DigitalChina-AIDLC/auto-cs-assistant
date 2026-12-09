# 监控设计：云端演示

依据：`construction/nfr-design/observability-design.md`、`reliability-design.md`；`infrastructure-specification.md`。

规模：几个人、几天、没有人值守。只做日志和部署时的检查，不建仪表盘、告警、追踪、费用监控（NFR Design 已定）。

## Metrics & KPIs

| Metric | Source | Threshold | Why it matters |
|---|---|---|---|
| 健康检查状态 | ALB 目标组对 `/healthz` 的检查 | 健康目标数为 1 | 部署等待（最多 10 分钟）与自动重启都靠它（NFR2.2、NFR3.3） |
| 回合结果码分布 | 日志里的每回合 JSON（`result_code`） | 只在排查时看，不设阈值 | 看上游错误（`UPSTREAM_*`）是否异常 |
| 冒烟回合耗时 | 冒烟检查时的一个回合的 `latency_ms` | 记录，不判定（NFR3.1） | 与本机基线对照 |

## Alerts

| Alert | Condition | Severity | Routes to |
|---|---|---|---|
| 无 | 不建任何告警：没有值守，告警发不给任何人；费用告警也按你的决定不建（NFR4.3）。Express Mode 会自动创建一个"部署失败"的指标告警，它属于 Express Mode 的部署机制，不是费用告警，也不限制使用；保持它的默认、不加通知目标，随服务一起删除 | 不适用 | 不适用 |

## SLIs / SLOs

| SLI | SLO target | Measurement window |
|---|---|---|
| 无 | 不设服务水平目标（NFR3.1 不作云上通过条件） | 不适用 |

## Logs & Tracing

| 项 | 设计 |
|---|---|
| 日志组 | 堆栈显式创建一个日志组，保留 3 天，删除策略 `DESTROY`，带统一标签；Express Mode 的 `awsLogsConfiguration` 指向它 |
| 内容 | 应用的标准输出：启动日志、模式警告，以及 FR12 加入的每回合一行 JSON（`trace_id`、`result_code`、`latency_ms` 等，不含消息与回复正文） |
| 查询 | 在 CloudWatch Logs Insights 里按 `trace_id` 或 `result_code` 临时查，不预置查询 |
| ALB 访问日志 | 不开：要建存储桶，而且会记录请求信息；排查用不上 |
| 追踪 | 不接 X-Ray；单进程，`trace_id` 足够 |
| 仪表盘 | 不建 |
| 凭证不进日志 | 应用日志里没有 AWS 凭证；Cognito 登录在 Cognito 托管页完成，ALB 认证 Cookie 和用户密码都不经过应用日志 |
