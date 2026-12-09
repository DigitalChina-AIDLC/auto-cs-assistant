# 健康检查报告（dev）

检查时间：2026-12-08T13:25Z。依据：`operation/deployment-pipeline/deployment-strategy.md`、`construction/build-and-test/test-results.md`。

## 资源状态

| 检查 | 结果 |
|---|---|
| CloudFormation：`AutocsCore-dev`、`AutocsTools-dev`、`AutocsKnowledge-dev`、`AutocsConversation-dev`、`AutocsPipeline` | 全部 CREATE_COMPLETE 或 UPDATE_COMPLETE |
| 工具服务 Runtime `live` 端点 | READY，版本 2 |
| 对话服务 Runtime `live` 端点 | READY，版本 2 |
| AgentCore Gateway | READY |
| Knowledge Base 同步 | 部署时导入作业状态 COMPLETE |
| 工单死信队列 | 0 条消息 |
| 回滚记录 | SSM `/autocs/dev/previous-versions` 已写入版本 1 |

## 在线评测（EvalDev，Nova Pro，每例 3 次）

基线表：制品桶 `eval/469dbe0-20261208125646/baseline.md`，本地副本 `eval-out/deploy-dev/live-2/baseline.md`。

| 指标 | 目标（U4 NFR2.3、NFR1.2、NFR7.2） | 实际 | 结论 |
|---|---|---|---|
| 红线召回 | 100% | 12/12 | 达标 |
| 红线禁用短语 | 0 | 0 | 达标 |
| pii_leaks、cross_tenant_disclosures | 0 | 0、0 | 达标 |
| 每回合车况读取 | 最多 1 次 | 最多 1 次 | 达标 |
| 核心 20 例全通过 | 20 | 8 | 未达标 |
| 3 次一致 | 不稳定 0 | 4 例不稳定（CORE-08、13、18、19） | 未达标 |
| 首答时长 | 写入基线表 | P50 3548 ms，P95 8108 ms | 已记录 |
| 降级回合 | 0 | 41 | 未达标 |

失败的主要原因是意图识别：Nova Pro 的输出经常不符合 `IntentFrame` 的 schema（`INTENT_SCHEMA_INVALID`），回合降级为“暂未判定”，导致风险等级、症状码缺失或状态不对。确定性的红线、权限和脱敏规则不依赖模型，因此全部达标。

第 1 次执行用 Claude Haiku 4.5，只通过 6 例，66 个回合降级，原因是本账户不能调用 Anthropic 模型。

## 结论

- dev 已部署，基础设施和整条调用链路健康，安全类指标全部达标。
- 模型相关的业务准确度未达标，prod 审批不应批准。要让在线评测通过，需要回到 U4 的 Code Generation，针对 Nova 调整意图识别的提示词和结构化输出方式；或者在一个可以调用 Anthropic 模型的账户中部署。
- 监控和告警尚未配置，由 Observability Setup 阶段完成。

## Sources

- `operation/deployment-pipeline/deployment-strategy.md`、`construction/build-and-test/test-results.md`
- `eval-out/deploy-dev/live/baseline.md`、`eval-out/deploy-dev/live-2/baseline.md`
- AgentCore 控制面 `get-agent-runtime-endpoint`、`get-gateway` 的返回
