# 异常检测（workshop 演示）

依据：`operation/observability-setup/observability-setup-questions.md`“方案变更记录”。

## 结论

不配置异常检测。演示环境没有持续流量，也没有指标数据，异常检测模型无法建立正常范围。

## 正式试点时建议的检测项

| 指标 | 用途 |
|---|---|
| 回合数（5 分钟合计） | 发现入口故障导致的流量骤降，或异常骤增 |
| 首答时长 p95 | 发现模型延迟逐渐变慢 |
| 红线命中数（1 小时合计） | 发现词典误判或真实事件集中出现 |
| 跨租户被拒次数（1 小时合计） | 发现枚举他人车辆的尝试 |

需要至少两周左右的连续数据后再启用。

## Sources

- `operation/observability-setup/observability-setup-questions.md`
