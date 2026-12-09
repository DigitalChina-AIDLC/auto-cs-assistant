## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T06:17:05Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/nfr-requirements/security-requirements.md > NFR5.1 | NFR5.1 把实时读取计数键改为 (tenant, turn_id, vehicle_ref)，同一回合读两台车会实时读取两次。这与 requirements.md 的 NFR5（“每回合车况读取最多 1 次”，对应黄金数据集 global_expectations）和 FR4.3（“每个用户回合最多尝试一次实时读取”）直接冲突，也与 rules.md BR3.2 的 (tenant, turn_id) 计数不一致。按 NFR5.1 实现，评测器的每回合读取上限可能被突破 | 二选一并写清楚：保持每回合最多 1 次（计数键回到 (tenant, turn_id)，同回合第二台车返回明确的“本回合已读取”结果而不是第一台车的数据）；或者确有每车一次的需要时，先修改 inception 的 NFR5 和 FR4.3，再同步 BR3.2，并把验收用例改为与之一致 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/nfr-requirements/security-requirements.md > NFR1.1 | NFR1.1 改为通过调用上下文里的 risk_floor=RED 传入红线判定，但 unit-of-work-dependency.md 的“ActorContext 传递契约”字段列表（actor_id、tenant、role、owner_id、request_id、turn_id、fixture_variant、now）中没有 risk_floor；functional-spec.md 的 open_case 入参和 rules.md BR4.5 仍写着请求入参 risk_hint。开发者面对三处不同说法，U4 也不知道要在令牌声明或 _meta 中签入这个字段。另外 risk_floor 是按回合变化的值，放进 60 秒令牌意味着 U4 每回合重签令牌，这一点也没有写明 | 把 risk_floor 加入共享的 ActorContext 传递契约（部署模式的令牌声明和进程内模式的 _meta 都要列出），并说明由 U4 在红线回合写入；同时更新 functional-spec.md 的 open_case 入参表和 BR4.5，删去 risk_hint | New |
| R-03 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/nfr-requirements/scalability-requirements.md > NFR4.3；reliability-requirements.md > NFR2.2 | NFR4.3 声明服务无状态、可水平扩展，外部存储只有 ElastiCache、SQS 和 ISV 系统。NFR2.2 要求同一 (tenant, vehicle_ref, category) 重复提交返回原工单号，但部署模式下没有任何可做原子条件写入的工单存储：SQS 不能查询未关闭工单，ISV 系统的接口也未定义。两个实例并发处理同一车辆的 open_case 时，幂等无法保证；每回合读取计数在部署模式存放在哪里也没有写 | 写明部署模式下未关闭工单唯一键和回合读取计数的存储与原子操作方式（例如 ElastiCache 的 SET NX 加过期时间，或带条件写入的表），以及该存储不可用时的行为；对应的 NFR2.2 验收增加并发提交用例 | New |
| R-04 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/nfr-requirements/reliability-requirements.md > NFR2.3 | NFR2.3 称工单消息“至少送达一次”，但补发只在同一工单下一次被复用或升级时触发。车主不再提交时，消息永远不会发出，坐席和救援调度看不到工单，红线救援工单尤其危险。新增的错误码 CASE_NOTIFY_PENDING 也不在 FR9.1 的错误码列表和 unit-of-work-dependency.md 中 U2 到 U4 的接口错误码里，U4 不知道如何处理，也不清楚此时是否仍返回回执 | 增加不依赖下一次提交的补发机制（例如后台定时扫描 notify_pending 的工单，或先写本地发件表再异步发送），并给出补发时限；把 CASE_NOTIFY_PENDING 写入 U2 到 U4 的接口契约，说明它与 CaseReceipt 是否同时返回，以及 U4 对车主的答复方式；或者改称“尽力送达”并说明风险 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/nfr-requirements/observability-requirements.md > NFR6.1 | NFR6 要求 trace 记录规则版本，components.md 的 TraceEvent 也有 rule_version 字段；open_case 的风险等级和车况判据都取自 U1 RuleSet，但 NFR6.1 的调用记录字段里没有 rule_version，U4 无从得知本次工具结果所用的规则版本 | 在 NFR6.1 调用记录中加入 rule_version，或注明由 U4 自行填写且与 U2 使用同一版本 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u2-business-tools/nfr-requirements/security-requirements.md > NFR4.2 | NFR4.2 选用 HS256 共享密钥，而 unit-of-work-dependency.md 要求 Gateway 先校验入站令牌。Gateway 的入站 JWT 校验通常基于发现地址和公钥，未必能用对称密钥校验；本次评审未核实。若不能，Gateway 一侧的校验落空，只剩 U2 的二次校验 | 在基础设施设计前确认 AgentCore Gateway 入站授权支持的签名方式；如不支持 HS256，改用非对称签名（如 RS256 或 ES256）并更新 tech-stack-decisions.md 的令牌一行 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| linter | 不适用 | 制品中没有 TypeScript 或 JavaScript 代码片段 |
| type-check | 不适用 | 同上 |

### Summary

traceability.json 覆盖了 NFR1 至 NFR8，各项目标大多可测。主要问题是两处修订与共享契约或 inception 需求冲突（NFR5.1 的每回合读取上限、NFR1.1 的 risk_floor 不在 ActorContext 契约中），另外部署模式下工单幂等缺少原子存储，NFR2.3 的“至少一次”也无法兑现。按规则有 4 个 Major，判为 NOT-READY。本次为建议性评审，结论供审批时参考。
