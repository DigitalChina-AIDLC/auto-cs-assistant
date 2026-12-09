# 可观测性需求：u1-cs-backend

依据：`inception/requirements-analysis/requirements.md`（NFR7、FR7.1）、`construction/u1-cs-backend/functional-design/rules.md`（BR7.1）。

| ID | 需求 | 验证方式 |
|---|---|---|
| NFR7.1 | 每个回合输出一条 trace，含 request_id、turn_id、匿名租户引用、角色、路由、红线命中、工具名与脱敏参数、数据来源、快照时刻、规则版本、延迟（毫秒）、结果码、业务回执引用 | 单元测试检查字段齐全 |
| NFR7.2 | trace 随回合响应返回，并以一行一条 JSON 写入本地日志文件；日志级别可配置 | 接口测试 |
| NFR7.7 | 结构化日志字段名与 trace 一致，便于之后接入 CloudWatch Logs Insights 查询 | 代码评审 |
| NFR7.8 | 记录健康指标：每回合延迟；每回合 status（completed、needs_input、blocked、unavailable、awaiting_confirmation）；每回合 result_code。result_code 枚举：OK、GUARD_BLOCKED、RED_LINE、CLARIFY、POSTCHECK_FALLBACK、MODEL_TIMEOUT、MODEL_ERROR、MODEL_PARSE_ERROR、UPSTREAM_TIMEOUT、UPSTREAM_RATE_LIMITED、INTERNAL_ERROR。进程提供 `GET /healthz` 返回 200 | 接口测试；单元测试覆盖每个 result_code 的产生条件 |
| NFR7.9 | 模型调用错误、上游工具错误只记错误码和耗时，不记原始请求或响应内容 | 单元测试 |

第一天不设告警；告警阈值与仪表盘在 Operation 阶段定。
