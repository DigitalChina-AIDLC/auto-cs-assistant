# 仪表盘（workshop 演示）

依据：`operation/observability-setup/observability-setup-questions.md`“方案变更记录”；U2、U4 的 `monitoring-design.md`“仪表盘”。

## 结论

不配置 CloudWatch 仪表盘。你要求 workshop 演示不要可观测性栈；曾创建的仪表盘 `AutoCS-dev` 已随 `AutocsObservability-dev` 删除。

## 演示时怎么看运行情况

| 要看什么 | 方法 |
|---|---|
| 每回合的风险等级、工具调用和 trace | 演示页右侧的详情面板（每回合返回的 trace 字段） |
| 服务是否在运行 | 用 SSM 登录实例，执行 `systemctl status autocs` |
| 请求日志 | `journalctl -u autocs -f` |

## 正式试点时

按 U2、U4 的 monitoring-design.md 恢复仪表盘：对话回合数、红线命中、首答时长 p50 和 p95、模型和工具错误、工单队列。

## Sources

- `operation/observability-setup/observability-setup-questions.md`
- `construction/u2-business-tools/infrastructure-design/monitoring-design.md`
- `construction/u4-conversation/infrastructure-design/monitoring-design.md`
