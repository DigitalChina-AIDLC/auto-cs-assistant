# 追踪配置（本机）

依据：U1 `monitoring-design.md`（"第一天不接分布式追踪"）、U1 NFR7.1、NFR7.7、NFR7.9。

## 现状

- 不使用 X-Ray 或 OpenTelemetry：系统是单进程，回合内的工具调用在同一进程里，没有跨服务调用要串。
- 每个回合产生一个 `trace_id` 和 `request_id`，每个回合内有 `turn_id`；工具调用记录在 `tool_calls`（工具名、脱敏参数、结果码、耗时）。
- `trace` 随接口响应返回，同时写入 `backend/logs/turns-YYYYMMDD.jsonl`。
- 页面不显示也不保存 `trace`；复盘用 `trace_id` 对照日志（`log-queries.md` 查询 4）。
- 评测结果文件里每个回合带完整 `trace`，所以评测里的任何一次失败都能在后端日志里找到同一回合。
- 日志参数写入前已脱敏；上游错误只记错误码和耗时，不记正文（NFR7.9）。

## 追踪字段

| 字段 | 用途 |
|---|---|
| `trace_id` | 一个回合的唯一标识，跨接口响应、日志、评测结果 |
| `request_id`、`turn_id`、`session_id` | 串起同一会话的多个回合 |
| `route` | 回合走的路径：triage、clarify、guard_blocked、handoff、red_line、roadside |
| `rule_version` | 规则版本、模型标识、温度，格式 `CS-DEC-V1\|<模型>\|temperature=0` |
| `tool_calls[]` | 本回合的工具调用 |

## 局限

- 模型调用本身没有单独的延迟字段，只有整个回合的 `latency_ms`，要分开看模型耗时要靠比较 `route` 与 `result_code`。
- `trace` 不含回复正文，回复内容问题只能从评测结果文件或接口响应看。

## 云端演示的新工作要决定的事

是否接 X-Ray 或 OpenTelemetry；`trace_id` 是否传入云端日志；回复正文是否进日志（隐私与合规要先定）。
