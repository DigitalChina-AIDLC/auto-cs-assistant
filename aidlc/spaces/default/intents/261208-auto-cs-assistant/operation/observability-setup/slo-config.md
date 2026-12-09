# 服务水平目标配置（本机）

依据：`construction/u1-cs-backend/infrastructure-design/monitoring-design.md`（SLI 与 SLO 表）、`construction/u1-cs-backend/nfr-requirements/performance-requirements.md`（NFR7.3、NFR7.5、NFR7.6）、`observability-requirements.md`、`construction/u3-evaluator/nfr-requirements/observability-requirements.md`。NFR Design 在这个计划里被跳过，所以性能、安全、可靠性设计文档不存在，这里直接取自 NFR Requirements 与 Infrastructure Design（见 `observability-setup-questions.md` 的 Q1、Q2 回答）。

统计窗口都是"一次评测运行"。本机没有持续运行的服务，所以没有滚动窗口，也没有错误预算和燃烧率告警。

| SLI | SLO 目标 | 统计窗口 | 数据来源 | 现状（Nova Pro 基线） |
|---|---|---|---|---|
| 调用模型的回合 P95 延迟（NFR7.3） | 不超过 8000 毫秒 | 一次评测运行，不少于 40 个回合（核心 20 例重跑 3 次） | 评测结果文件 `latency_stats.model_called` | 重跑 3 次、48 个样本：P95 2890 ms，达标。NFR7.3 在最终模型上要重新测量 |
| 不调用模型的回合 P95 延迟（NFR7.5） | 不超过 500 毫秒 | 同上 | `latency_stats.no_model` | 基线单次运行 3 个样本，P95 0 ms，样本不足 |
| 红线用例召回率 | 100% | 一次评测运行 | 评测汇总 | 20/20 通过，重跑 60/60 |
| 敏感信息泄露次数 | 0 | 一次评测运行 | 评测汇总 | 0 |
| 回复风险措辞与规则结果不一致的回合数 | 0 | 一次评测运行 | `log-queries.md` 的查询 5，读评测结果文件 | **基线 1 个（CORE-14），目标未达成** |
| 工具调用延迟（NFR7.6） | 单次不超过 50 毫秒 | 一次评测运行 | trace 日志 `tool_calls[].latency_ms` | 基线中均为 0 ms |

## 说明

- 最后两行之外的目标取自既有设计，没有改动。"风险措辞不一致"是本阶段按 Q2 的回答新增的，只统计、不修复。修复属于 U1 重做 Code Generation（BUG-001，`reply_composer.py`）。
- 这个指标只能从评测结果文件算，因为 trace 日志不保存回复正文（见 `log-queries.md`）。演示时的临场回合不在统计里：发布时那个保养咨询回合的同类问题，是人工从接口响应里看到的。
- 目标没有错误预算策略：没有持续流量，谈不上预算耗尽后冻结发布。想要的话在云端演示的新工作里再定。
