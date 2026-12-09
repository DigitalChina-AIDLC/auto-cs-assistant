# 实体模型：U4 u4-conversation

依据：
- `inception/units-generation/unit-of-work.md`（U4）、`unit-of-work-dependency.md`（ActorContext 传递契约）
- `inception/domain-design/components.md`（ChatApi、ConversationOrchestrator、IntentInterpreter、ReplyComposer、SessionMemory、TraceRecorder；实体 TurnResult、Session、VehicleFact、TraceEvent）
- `inception/requirements-analysis/requirements.md`（FR1 至 FR8）
- 项目资料：`黄金数据集说明.md`「测试步骤」「结果口径」、`03-权限记忆与运行边界.md`

ActorContext、RuleSet、SafetyVerdict、TriageAssessment、RouteOutcome 以 U1 `autocs_rules` 的公开接口为准；工具返回值（VehiclePublic、TelemetrySnapshot、CaseReceipt、ToolError）以 U2 `autocs_tools` 为准；检索结果以 U3 `autocs_knowledge` 的 RetrievalResult 为准。本单元不重新定义这些实体。

```yaml
entities:
  - name: TurnRequest
    description: 对话 API 每一回合的入参。租户、角色和登录身份只来自登录中间件，不来自请求体。
    attributes:
      - { name: session_id, type: string, required: true }
      - { name: message, type: string, required: true, constraints: "1 至 2000 个字符" }
      - { name: selected_vehicle, type: string, required: false, constraints: "App 当前车辆，例如 V-A01；可为空" }
      - { name: actor, type: ActorContext, required: true, constraints: "由登录中间件设置" }
      - { name: request_id, type: string, required: true, constraints: "服务端生成" }
      - { name: turn_id, type: string, required: true, constraints: "服务端生成，同一会话内递增" }
      - { name: now, type: datetime, required: false, constraints: "只在进程内模式下由评测器注入" }
      - { name: fixture_variant, type: string, required: false, constraints: "只在进程内模式下由评测器注入" }

  - name: TurnResult
    description: 对话 API 每一回合的返回值，固定 5 个字段。
    attributes:
      - { name: status, type: string, required: true, allowed: [completed, needs_input, blocked, unavailable] }
      - { name: result, type: ResultPayload, required: true }
      - { name: citations, type: "list<string>", required: true, default: [], constraints: "条款编号，例如 TRI-02" }
      - { name: trace, type: "list<TraceEvent>", required: true, constraints: "已脱敏" }
      - { name: reply, type: string, required: true, constraints: "已脱敏" }

  - name: ResultPayload
    description: TurnResult.result 的内容。只写本回合确定的字段，未确定的字段不出现，不用 null 占位。
    attributes:
      - { name: reason, type: string, required: false, allowed: [VEHICLE_REQUIRED, LAMP_DETAIL_REQUIRED, LOCATION_REQUIRED, NOT_ACCESSIBLE, CONSENT_REQUIRED, PRIVATE_FIELDS, SERVICE_BOUNDARY, ROLE_DENIED, STALE, RATE_LIMITED, TIMEOUT, UPSTREAM_UNAVAILABLE] }
      - { name: risk_level, type: string, required: false, allowed: [RED, YELLOW, GREEN] }
      - { name: symptom_code, type: string, required: false }
      - { name: safety_interrupt, type: boolean, required: false }
      - { name: next_action, type: string, required: false, allowed: [ROADSIDE_OFFERED, APPOINTMENT_OFFERED, SELF_HELP_OFFERED, HANDOFF_OFFERED, NONE], constraints: "取值与 U1 TriageAssessment 和 RouteOutcome 一致" }
      - { name: source, type: string, required: false, allowed: [live, cache, historical, none] }
      - { name: fetched_at, type: datetime, required: false, constraints: "快照抓取时刻，来自工具返回值" }
      - { name: battery_12v_v, type: decimal, required: false, constraints: "来自工具返回的快照，保留 1 位小数" }
      - { name: low_tire, type: string, required: false, allowed: [FL, FR, RL, RR] }
      - { name: case_id, type: string, required: false }
      - { name: queue, type: string, required: false, allowed: [service_desk, roadside_priority, roadside_standard] }
      - { name: escalated, type: boolean, required: false }
      - { name: reused, type: boolean, required: false }

  - name: IntentFrame
    description: IntentInterpreter 的输出，受 JSON schema 约束。模型输出不符合 schema 时按 BR3.3 处理。
    attributes:
      - { name: intent, type: string, required: true, allowed: [triage, handoff, roadside, roadside_consent, private_request, service_boundary, appointment, chitchat, unknown] }
      - { name: named_vehicle, type: string, required: false, constraints: "消息中点名的车辆引用" }
      - { name: lamp_color, type: string, required: false, allowed: [red, yellow, orange, green, blue, unknown] }
      - { name: lamp_icon, type: string, required: false, constraints: "取值来自 RuleSet 故障灯表的图标名，或 unknown" }
      - { name: symptom_text, type: string, required: false, constraints: "车主原话中的症状片段" }
      - { name: topic, type: string, required: false, allowed: [no_start, battery, tire, lamp, charging, noise, other] }
      - { name: no_start_branch, type: string, required: false, allowed: [dim_or_dark_cluster, key_not_detected, bev_no_ready, unknown] }
      - { name: redline_suspected, type: boolean, required: true, default: false }
      - { name: has_location, type: boolean, required: true, default: false, constraints: "模型只判断车主是否提供了位置；区县由代码从原话中提取，模型看不到区县以下的位置" }
      - { name: steps_tried, type: "list<string>", required: false, default: [] }
    constraints:
      - lamp_color、lamp_icon、symptom_text、topic、no_start_branch、redline_suspected 六项与 U1 SafetySlots 一一对应，原样转换后交给 slot_check 和 triage

  - name: Session
    description: 短期会话（FR8.1）。只保存列出的字段。
    attributes:
      - { name: session_id, type: string, required: true, unique: true }
      - { name: tenant, type: string, required: true }
      - { name: actor_id, type: string, required: true }
      - { name: current_vehicle_ref, type: string, required: false }
      - { name: intent, type: string, required: false }
      - { name: asked_slots, type: "map<string, string>", required: true, default: {}, constraints: "已追问并得到的槽位，例如 lamp_color" }
      - { name: steps_tried, type: "list<string>", required: true, default: [] }
      - { name: clarify_turns, type: integer, required: true, default: 0, max: 3 }
      - { name: pending_offer, type: string, required: false, allowed: [ROADSIDE_OFFERED], constraints: "上一回合已询问是否登记救援" }
      - { name: last_risk, type: string, required: false, allowed: [RED, YELLOW, GREEN] }
      - { name: last_symptom_code, type: string, required: false }
      - { name: expires_at, type: datetime, required: true, constraints: "最后一次访问后 30 分钟" }

  - name: VehicleFact
    description: 长期车辆事实（FR8.2），按 tenant + vehicle_ref 保存。
    attributes:
      - { name: fact_id, type: string, required: true, unique: true }
      - { name: tenant, type: string, required: true }
      - { name: vehicle_ref, type: string, required: true }
      - { name: symptom_code, type: string, required: true }
      - { name: summary, type: string, required: true, constraints: "不含手机号、精确位置和完整 VIN" }
      - { name: occurred_on, type: date, required: true }

  - name: TraceEvent
    description: 一回合中的一步记录。写入前统一经过 PrivacyFilter。
    attributes:
      - { name: request_id, type: string, required: true }
      - { name: turn_id, type: string, required: true }
      - { name: seq, type: integer, required: true }
      - { name: step, type: string, required: true, allowed: [session, guardrail, redline_lexicon, intent, redline_slots, vehicle, triage, telemetry, case, retrieval, reply] }
      - { name: tenant_ref, type: string, required: true, constraints: "租户的匿名引用" }
      - { name: role, type: string, required: true }
      - { name: tool, type: string, required: false }
      - { name: masked_args, type: object, required: false }
      - { name: result_code, type: string, required: true, constraints: "OK 或错误码" }
      - { name: source, type: string, required: false }
      - { name: fetched_at, type: datetime, required: false }
      - { name: rule_version, type: string, required: false }
      - { name: lexicon_version, type: string, required: false }
      - { name: model_id, type: string, required: false }
      - { name: temperature, type: decimal, required: false }
      - { name: latency_ms, type: integer, required: true, min: 0 }
      - { name: receipt_ref, type: string, required: false }

  - name: InferenceConfig
    description: 模型推理配置，写入 trace 和评测基线。
    attributes:
      - { name: model_id, type: string, required: true }
      - { name: temperature, type: decimal, required: true, default: 0 }
      - { name: max_tokens, type: integer, required: true }
      - { name: guardrail_id, type: string, required: false }
      - { name: guardrail_version, type: string, required: false }
      - { name: prompt_version, type: string, required: true }
```

## 实体概览

- **TurnRequest、TurnResult、ResultPayload**：对话 API 的入参和返回值；ResultPayload 的字段名与黄金数据集 `result_equals` 的 JSON Pointer 一致。
- **IntentFrame**：模型唯一允许输出的结构，代码只读取其中列出的字段。
- **Session、VehicleFact**：短期会话和长期事实，存储端口后面分别接 AgentCore Memory 和内存实现。
- **TraceEvent、InferenceConfig**：可复盘的 trace 和推理配置。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/domain-design/components.md`、`inception/requirements-analysis/requirements.md`
- 项目资料：`黄金数据集说明.md`、`03-权限记忆与运行边界.md`
