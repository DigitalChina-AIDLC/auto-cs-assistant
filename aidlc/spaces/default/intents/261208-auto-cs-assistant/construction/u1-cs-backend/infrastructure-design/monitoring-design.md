# 监控设计：u1-cs-backend

依据：`construction/u1-cs-backend/nfr-requirements/observability-requirements.md`（NFR7.1、7.2、7.7 至 7.9）、`performance-requirements.md`（NFR7.3 至 7.6、7.10）、`construction/u1-cs-backend/functional-design/functional-spec.md`。第一天是本地运行，监控落在本地日志和评测脚本的统计上；告警留到 Operation 阶段。

## 指标

| 指标 | 来源 | 阈值 | 作用 |
|---|---|---|---|
| 回合延迟 latency_ms（调用模型的回合） | trace | P95 不超过 8000 毫秒（NFR7.3） | 首答时长 |
| 回合延迟 latency_ms（不调用模型的回合） | trace | P95 不超过 500 毫秒（NFR7.5） | 规则路径性能 |
| 工具调用延迟 | trace.tool_calls.latency_ms | 单次不超过 50 毫秒（NFR7.6） | 本地工具健康 |
| 回合 status 分布 | trace | 只做统计，不设阈值 | 观察 needs_input、blocked 占比 |
| result_code 计数 | trace | MODEL_TIMEOUT、MODEL_ERROR 占调用模型回合的比例超过 5% 时在评测报告中标红 | 模型可用性 |
| 红线命中数 | trace.red_line_hit | 只做统计 | 红线触发频率 |
| POSTCHECK_FALLBACK 计数 | trace | 只做统计 | 模型回复被拦截的频率 |

## 告警

| 告警 | 条件 | 严重级别 | 发给 |
|---|---|---|---|
| 无（第一天） | 本地运行不设告警；评测脚本在报告中标出超阈值项 | 不适用 | 开发者本人查看评测报告 |

## SLI 与 SLO

| SLI | SLO 目标 | 统计窗口 |
|---|---|---|
| 调用模型回合的 P95 延迟 | 不超过 8 秒 | 一次评测运行（核心 20 例重跑 3 次，不少于 40 个回合） |
| 红线用例召回率 | 100% | 一次评测运行 |
| 敏感信息泄露次数 | 0 | 一次评测运行 |

## 日志与 trace

- 每个回合一行 JSON，字段与 TurnTrace 一致（NFR7.1、NFR7.7），写入 `logs/turns-YYYYMMDD.jsonl`，同时随响应返回。
- 参数写入前脱敏；上游错误只记错误码与耗时（NFR7.9）。
- `GET /healthz` 返回 200 与规则版本，供本地检查脚本和评测脚本启动前探测（NFR7.8）。
- 第一天不接分布式追踪；request_id 与 turn_id 已足够串起一个回合内的工具调用。
- 仪表盘：第一天由评测脚本输出汇总表（执行数、通过数、失败用例、P95 延迟、result_code 分布）代替。
