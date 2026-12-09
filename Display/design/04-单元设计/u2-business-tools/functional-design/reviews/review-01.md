## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T06:12:57Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/functional-design/functional-spec.md > 对外接口 > open_case 行与 risk_hint 说明；rules.md > BR1.2、BR4.5 | open_case 新增了 MCP 定义之外的 risk_hint 字段，但 BR1.2 规定按 MCP工具定义.json 严格校验并拒绝额外字段（该定义的 open_case 为 additionalProperties: false），FR9.1 也要求入参 schema 与定义一致。按 BR1.2 实现，带 risk_hint 的请求会被 INVALID_ARGUMENT 拒绝，BR4.5 的红线兜底永远生效不了；按 risk_hint 实现，又违反 BR1.2 和 FR9.1。另外说明里引用的“R-01 风险”在本单元文档和传入的共享契约里都找不到出处，risk_hint 也没有出现在 entities.md 的任何实体里。 | 二选一并写清楚：要么把 risk_hint 写进本单元对外的 schema（明确它是对 MCP工具定义.json 的扩展，BR1.2 改为按扩展后的 schema 校验，并在 entities.md 中给出 open_case 入参的定义），要么去掉 risk_hint，改由 U4 在红线回合传入明确的红线症状码。同时补上 R-01 的出处，或改成直接描述要解决的问题（红线命中但症状码为 OTHER 时会进入普通队列）。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/functional-design/rules.md > BR3.2；functional-spec.md > WF2 流程图节点 D、E | 每回合一次实时读取按 (tenant, turn_id) 计数，同一回合第二次调用“直接返回第一次的结果”。如果同一回合里查询了两台车（例如消息中点名的车辆和当前车辆不同，FR1.2 和 FR1.3 允许这种情况），第二台车会拿到第一台车的车况快照，这是错误数据，也违背 FR1.3“不沿用上一台车的事实”。 | 把复用结果的键改为 (tenant, turn_id, vehicle_ref)；同一回合内对另一台车的调用不再访问 T-Box（NFR5 每回合最多 1 次），而是走缓存降级路径（cache、historical 或 none），并在规则和流程图中写明。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/functional-design/rules.md > BR3.3、BR3.4；entities.md > SnapshotCacheEntry.cached_at | 缓存年龄用 now 减 cached_at 计算，降级时把 fetched_at 设为 cached_at。但 FR4.3 规定年龄按 now 减快照的抓取时刻计算，FR4.4 和 BR3.6 规定 fetched_at 必须是抓取时刻。BR3.3 写缓存时没有说明 cached_at 取什么值：如果取写入时刻（例如 live 快照 08:28 抓取、08:30 写入），年龄会少算，fetched_at 也会被改成写入时刻。夹具里 cached_at 正好等于抓取时刻，所以 CORE-14、CORE-15 能通过，部署模式下的行为却不对。 | 年龄和返回值都改用缓存中快照自身的 fetched_at（snapshot.fetched_at），cached_at 只作为记录；或者明确规定 cached_at 一律等于快照的 fetched_at，并在 BR3.3 中写明写入缓存时的取值。 | New |
| R-04 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/functional-design/rules.md > BR4.7 violation | SQS 发送失败时“工单仍保存，并返回 error”，但 ToolError 的错误码列表里没有对应的码，调用方无法区分。而且 BR4.7 只在“新建或升级工单”时发送消息：车主重试时 BR4.2 会复用原工单（reused=true，不升级），消息不会重发，这张工单坐席永远收不到，转人工实际上失败了（FR6.1）。 | 在 ToolError 中定义发送失败的错误码；规定补发机制，例如先在工单上记录“待分发”，复用该工单或后台重试时补发，并沿用 case_id 加事件类型的去重键，保证消息最终送达且只处理一次。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/functional-design/rules.md > BR5.1；entities.md > FixtureRun.now、ToolContext.now | 可信时钟有两个来源：reset(variant, now) 设置的 FixtureRun.now 和每次调用 ToolContext 里的 now，没有说明冲突时以哪个为准。BR5.1 也没有说明 fresh_timeout 和 stale_timeout 的缓存快照内容从哪里来；CORE-14 期望 battery_12v_v=11.1，也就是样本中的 status，fetched_at 取 cached_at。 | 写明时钟的优先级（例如 ToolContext.now 优先，没有时用 FixtureRun.now），并在 BR5.1 中写明变体的缓存快照取样本中的 status，fetched_at 设为变体的 cached_at。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/functional-design/entities.md > TelemetrySnapshot；rules.md > BR3.4 | FR4.3 要求遇到 429 时记录 RATE_LIMITED 和退避提示，但 TelemetrySnapshot 只有 reason，没有退避提示字段。ToolError 的码列表里有 STALE 和 RATE_LIMITED，但按 BR3.4，这两种情况都以成功快照的 source 和 reason 返回，从不作为错误返回，两处说法不一致。 | 给 TelemetrySnapshot 增加退避提示字段（例如 retry_after_seconds）；从 ToolError 中删去 STALE 和 RATE_LIMITED，或注明它们只出现在 reason 字段中。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/functional-design/rules.md > BR1.1 violation | ActorContext 传递契约要求在 trace 中记录 CONTEXT_INVALID，但 U2 返回给调用方的只有 NOT_ACCESSIBLE，trace 由 U4 的 TraceRecorder 记录。设计没有说明这个结果码怎样传到 trace，U4 无法区分上下文无效和车辆不可访问。 | 写明传递方式，例如在 MCP 响应的 _meta 中返回内部结果码，供 U4 写入 trace，且不出现在车主可见的内容里；或者由 U2 自己写日志，并按 request_id 关联。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| linter / type-check | 未运行 | 这些工具只检查 TypeScript 和 JavaScript 片段，本次文档中没有。 |
| 人工核对 src/autocs_rules/__init__.py | 通过 | 设计引用的 check_vehicle_access、mask_location、RuleSet、ActorContext 都在 U1 的公开接口中。 |
| 人工核对黄金数据集 CORE-06、CORE-14 至 CORE-19 | 通过，附带说明 | 设计中的验证示例与期望的 case_id、queue、risk_level、source、reason、fetched_at 一致；CORE-14 依赖上面 Minor 所述的缓存快照来源。 |
| 人工核对 traceability.json | 通过 | 13 个上游 FR 都有覆盖，目标 BR 在 rules.md 中都存在。 |

### Summary

核心 20 例需要的工具行为大体正确，与 U1 的集成点也都存在。主要问题有四个：risk_hint 与严格 schema 校验相互矛盾；每回合读取一次的结果按回合而不是按车辆复用，会返回另一台车的数据；缓存年龄和 fetched_at 用的是写入时刻，不是抓取时刻；SQS 发送失败后工单的消息不会补发。
