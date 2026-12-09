# 日志查询（workshop 演示）

依据：`operation/observability-setup/observability-setup-questions.md`“方案变更记录”；U4 `monitoring-design.md`“日志”。

## 结论

不配置 CloudWatch Logs 和 Logs Insights 保存查询。演示服务的日志只在实例本机的 systemd journal 中，实例删除后日志也随之删除。

## 常用命令（SSM 登录实例后执行）

| 用途 | 命令 |
|---|---|
| 实时查看请求 | `journalctl -u autocs -f` |
| 最近 100 行 | `journalctl -u autocs -n 100 --no-pager` |
| 查看启动和安装过程 | `tail -n 50 /var/log/cloud-init-output.log` |

登录方法：`aws ssm start-session --target <实例 ID>`（本机需要安装 Session Manager 插件）。

## 脱敏

`local_app` 默认把 trace 放在内存里，不写文件。回合的 trace 只在 /chat 的响应中返回给演示页，内容已按 U4 的规则脱敏（手机号、完整 VIN、区县以下位置不出现）。

## 之前发现、仍未处理的问题

- 工具服务调用日志里的租户字段是原始租户代码，不是 U2 NFR6.1 要求的 tenant_ref。演示模式不输出这条日志，但部署模式的代码仍有这个问题。

## Sources

- `operation/observability-setup/observability-setup-questions.md`
- `construction/u4-conversation/infrastructure-design/monitoring-design.md`
