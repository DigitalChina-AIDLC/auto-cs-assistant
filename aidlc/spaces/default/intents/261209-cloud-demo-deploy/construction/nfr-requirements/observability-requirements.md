# 可观测性需求：云端演示

依据：`inception/requirements-analysis/requirements.md` 的 FR11、FR12、NFR4.2；`nfr-requirements-questions.md` 的 Q2（本文档里的"本阶段 Q"指它；日志保留 3 天）。上一项工作的 `operation/observability-setup/` 定义了本机的观测手段，这里只定云上需要什么。

规模前提：演示、几个人、环境只开几天、没有人值守，所以只要日志，没有仪表盘、告警、追踪和服务水平目标。

## 需求

| ID | 需求 | 验证方式 | 出处 |
|---|---|---|---|
| NFR4.6 | 应用的标准输出日志（含 FR12 加入的每回合一行 JSON 记录）送到云端日志服务；保留期 3 天；日志随环境删除而删除，不留下仍在计费的日志存储 | 发一个演示回合后在云端日志里能按该回合的 `trace_id` 找到；日志的保留期设置为 3 天；删除环境后日志组不存在 | 本阶段 Q2；FR11；FR12；NFR4.2 |
| NFR4.7 | 日志里不含用户消息正文和回复正文，也不含 AWS 凭证。例外：回合记录里的 `session_id` 会进入日志，它同时是 `/api/turn` 的会话凭据；接受理由见 `security-requirements.md` 的威胁表 | 对云端日志里的一个回合记录核对字段：只有 `trace` 的字段，没有 `reply` 或消息文本，也没有 `AKIA` 开头的字符串 | 上一项工作的 NFR7.9；NFR1.6 |

## 沿用的结构化记录

每个回合一行 JSON，字段与后端的 `TurnTrace` 一致（`trace_id`、`request_id`、`turn_id`、`session_id`、`route`、`status`、`result_code`、`latency_ms`、`tool_calls` 等，参数已脱敏）。这是后端已有的格式，云上不改字段。

## 没有的东西

- 没有仪表盘、告警、分布式追踪、异常检测：几个人用几天，没有人值守，做了也没人看。
- 没有服务水平目标：见 `performance-requirements.md` 的 NFR3.1（P95 目标不作云上通过条件）。
- 没有云端费用的监控和告警：`requirements.md` 的 NFR4.1（人定决定）。
- 看日志的方式：在云端日志服务里按 `trace_id` 或 `result_code` 查，查询由你临时写，不预置。
