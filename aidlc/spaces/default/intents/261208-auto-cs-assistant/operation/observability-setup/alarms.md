# 告警（workshop 演示）

依据：`operation/observability-setup/observability-setup-questions.md`“方案变更记录”；U2、U4 的 `monitoring-design.md`“告警”。

## 结论

不配置 CloudWatch 告警和 SNS 主题。曾创建的 11 个告警和主题 `autocs-alerts-dev` 已随 `AutocsObservability-dev` 删除。演示期间由操作者在现场观察。

## 演示环境的健康检查

| 检查 | 方法 | 期望 |
|---|---|---|
| 服务存活 | `infra/scripts/smoke_demo.py http://<公网 IP>:8000` | 5/5 通过 |
| 进程 | SSM 登录后执行 `systemctl is-active autocs` | active |
| 进程崩溃 | systemd 配置了 `Restart=always`，3 秒后自动重启 | 重启后内存数据清空 |

## 正式试点时需要恢复的告警

按设计恢复以下告警，告警阈值要低于目标值，并配置订阅人和升级路径：

| 告警 | 级别 |
|---|---|
| 答复出现红线禁用短语 | P1 |
| 对话服务系统错误率超过 5% | P1 |
| 工单消息进入死信队列 | P1 |
| 首答时长 P95 连续 15 分钟超过 8 秒 | P2 |
| 模型错误率超过 10% | P2 |
| 工具服务不可用、工具错误率、上下文校验失败 | P2 |
| 坐席队列积压超过 300 秒 | P2 |

## Sources

- `operation/observability-setup/observability-setup-questions.md`
- `construction/u2-business-tools/infrastructure-design/monitoring-design.md`
- `construction/u4-conversation/infrastructure-design/monitoring-design.md`
