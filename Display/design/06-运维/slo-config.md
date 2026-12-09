# SLO 配置（workshop 演示）

依据：`operation/observability-setup/observability-setup-questions.md`（Q2 C：试点阶段不设 SLO；“方案变更记录”）；U2 `monitoring-design.md`“SLI 与 SLO”。

## 结论

不配置 SLO、错误预算或燃烧率告警。演示环境是单台实例，数据在内存中，没有可用性目标。

## 正式试点时要跟踪的 SLI

| SLI | 计算方法 | 建议统计窗口 |
|---|---|---|
| 对话请求成功率 | 非 5xx、非 upstream_unavailable 的回合占比 | 30 天滚动 |
| 首答时长 | p50、p95 | 1 天 |
| 工具调用成功率（不含业务错误码） | 非 INVALID_ARGUMENT、非不可用的调用占比 | 30 天滚动 |
| 红线召回 | 黄金数据集在线评测 | 每次发布 |

红线召回（100%）和红线禁用短语（0）是硬约束，不按 SLO 管理。目标值在 W10 试点评审时按灰度数据确定。

## Sources

- `operation/observability-setup/observability-setup-questions.md`
- `construction/u2-business-tools/infrastructure-design/monitoring-design.md`
- `construction/u4-conversation/infrastructure-design/monitoring-design.md`
