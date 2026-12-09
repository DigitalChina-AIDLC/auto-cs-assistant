# 可靠性需求：U2 u2-business-tools

依据：`inception/requirements-analysis/requirements.md`（NFR2）、`construction/u2-business-tools/functional-design/rules.md`、`construction/u2-business-tools/functional-design/functional-spec.md`。

| ID | 需求 | 来源 | 验收方式 |
|---|---|---|---|
| NFR2.1 | 结果确定：同一夹具、变体和时钟下，车况来源、工单号、队列和风险等级每次都相同。时钟优先使用 ToolContext.now；没有时用 FixtureRun.now；部署模式下用系统时钟 | NFR2，BR5.1 | 单元测试：同一用例重复运行 3 次，结果一致 |
| NFR2.2 | 工单写入是幂等的：同一 (tenant, vehicle_ref, category) 重复提交，返回原工单号，新增工单数不增加 | NFR2，BR4.2 | 单元测试：CORE-17 两次提交 |
| NFR2.3 | 工单消息至少送达一次。SQS 发送失败时，工单仍然保存，并标记 `notify_pending=true`，返回错误码 `CASE_NOTIFY_PENDING`。同一工单下一次被复用或升级时，会重新发送未送达的消息。这条修订针对功能设计评审中提出的“消息丢失后不再补发”问题 | NFR2，BR4.7 | 单元测试：第一次发送失败，第二次提交时补发成功 |
| NFR2.4 | 降级路径：车况读取失败时按 BR3.4 降级，不抛出异常，由 U4 继续按手册分诊 | NFR2，BR3.4 | 单元测试：fresh_timeout、stale_timeout、no_cache_429 三个变体 |

## 可用性目标

试点阶段不设 SLA。可用性目标将在试点评审（W10）时按灰度数据确定。

## Sources

- `inception/requirements-analysis/requirements.md`、`construction/u2-business-tools/functional-design/rules.md`、`construction/u2-business-tools/functional-design/functional-spec.md`
