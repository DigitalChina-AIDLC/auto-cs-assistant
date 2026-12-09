# 监控设计：u3-evaluator

依据：`construction/u3-evaluator/nfr-requirements/observability-requirements.md`（NFR7.11 至 NFR7.16）、`performance-requirements.md`（NFR7.1 至 NFR7.7）、`reliability-requirements.md`、`construction/u3-evaluator/functional-design/functional-spec.md`（输出格式、退出码）。

U3 是一次性运行的脚本，没有常驻进程，所以没有监控系统、告警和仪表盘。它自己的"监控"就是每次运行的输出和结果文件；它同时是 U1 的观测手段。本阶段没有向你提问。

## Metrics & KPIs

| Metric | Source | Threshold | Why it matters |
|---|---|---|---|
| 执行数与全通过数 | 控制台汇总（BR6.2）和结果文件 | 第二天目标：核心 20 例全部通过；这里不设自动阈值，由退出码 0 或 1 表示 | 黄金数据集通过情况是 U1 是否达标的直接依据 |
| 每例耗时（毫秒） | 控制台和结果文件（NFR7.1） | 完整运行一次不超过 5 分钟（NFR7.6，第二天实测） | 发现评测或后端明显变慢 |
| 每个路由的回合数、P50、P95 | 延迟统计段（NFR7.3、NFR7.4） | 与 U1 的 NFR7.3（调用模型的回合 P95 不超过 8 秒）、U1 的 NFR7.5（不调用模型的回合 P95 不超过 500 毫秒）对照，由人看，评测不判定 | 核对 U1 的延迟目标 |
| 不稳定用例数 | 重复运行的"不稳定"标记（NFR2.1） | 0 | 同一用例重复运行结果应一致（上游 NFR2） |
| 失败项的首个失败字段 | 控制台和结果文件（NFR7.12） | 不适用 | 复盘用 |

## Alerts

| Alert | Condition | Severity | Routes to |
|---|---|---|---|
| 无 | 不设告警。评测失败由退出码（1 或 2）和控制台输出直接告诉运行的人；没有人值守的场景不在第一天范围内 | 不适用 | 不适用 |

## SLIs / SLOs

| SLI | SLO target | Measurement window |
|---|---|---|
| 无 | 不设服务水平目标。后端回合延迟的目标在 U1 的 NFR 里，U3 只统计并输出 | 不适用 |

## Logs & Tracing

- 控制台只输出进度行（每个用例结束一行）和最终汇总（NFR7.16、NFR7.11）；不写日志文件。
- 结果文件（`--output`，可选）是唯一持久输出，含配置版本、每个回合的实际响应、失败项、`trace_id`（NFR7.13、NFR7.14）。把 `trace_id` 对照 U1 的本地 trace 日志，就能查到同一回合在后端内部的处理。
- 不做仪表盘。
- 基线与复测的对照：每次运行保存各自的结果文件，文件名由使用者决定；在资料包的"成绩记录"表里手填根因与变更（NFR7.15）。
