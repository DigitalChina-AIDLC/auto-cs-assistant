# 性能需求：U2 u2-business-tools

依据：`inception/requirements-analysis/requirements.md`（NFR7）、`construction/u2-business-tools/functional-design/functional-spec.md`、`construction/u2-business-tools/functional-design/rules.md`。

NFR7 规定首答时长要统计中位数和 P95，但阈值由客户在开工时确定。下面是本单元为首答时长预留的工具层预算。客户给出阈值后，再按实际值校准。

| ID | 需求 | 来源 | 验收方式 |
|---|---|---|---|
| NFR7.1 | 工具层自身耗时（不含 T-Box 和外部系统）：进程内模式下每次调用的 P95 不超过 20 毫秒 | NFR7 | 单元测试：用夹具调用 100 次，统计 P95 |
| NFR7.2 | T-Box 实时读取超时为 2 秒，超时后马上按缓存降级（BR3.4），不重试 | NFR7，BR3.2 | 单元测试：用桩模拟超时，降级结果在 2.1 秒内返回 |
| NFR7.3 | 每次工具调用都返回 `latency_ms`，供 U4 写入 trace 并统计首答时长 | NFR7，NFR6 | 单元测试 |

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u2-business-tools/functional-design/functional-spec.md`、`construction/u2-business-tools/functional-design/rules.md`
