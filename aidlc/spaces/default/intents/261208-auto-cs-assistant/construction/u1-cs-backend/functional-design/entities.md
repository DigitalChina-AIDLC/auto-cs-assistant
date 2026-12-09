# 实体模型：u1-cs-backend

依据：`inception/units-generation/unit-of-work.md`（U1 职责）、`inception/domain-design/components.md`（实体归属）、`inception/requirements-analysis/requirements.md`，以及资料包 `业务样本.json`、`MCP工具定义.json`、`业务规则.json` 的字段口径。下面的 YAML 是唯一来源，与具体技术无关。

```yaml
entities:
  - name: TrustedContext
    owner: ChatGateway
    description: 一个回合的可信上下文，只由服务端会话建立（演示登录或测试重置），模型与请求正文不能改写。值对象，不单独持久化。
    attributes:
      - { name: tenant_id, type: string, required: true, allowed: [A, B] }
      - { name: actor_id, type: string, required: true, constraints: "必须是夹具 actors 中的一员，如 OW-A1、CS-A" }
      - { name: role, type: enum, required: true, allowed: [owner, agent, advisor] }
      - { name: session_id, type: string, required: true }
      - { name: selected_vehicle_ref, type: string, required: false, default: null }
      - { name: now, type: datetime, required: true, constraints: "北京时间；测试模式取 setup.now，缺省 2026-12-03T08:30:00+08:00" }
      - { name: fixture_variant, type: enum, required: false, allowed: [fresh_timeout, stale_timeout, no_cache_429], default: null }
      - { name: mode, type: enum, required: true, allowed: [demo, test, production] }
    relationships:
      - { to: ConversationSession, cardinality: "1:1", direction: "上下文属于一个会话" }

  - name: ConversationSession
    owner: TurnOrchestrator
    description: 短期会话记忆（FR6.3），带过期时间。
    attributes:
      - { name: session_id, type: string, required: true, unique: true }
      - { name: tenant_id, type: string, required: true }
      - { name: actor_id, type: string, required: true }
      - { name: role, type: enum, required: true, allowed: [owner, agent, advisor] }
      - { name: current_vehicle_ref, type: string, required: false, references: Vehicle.vehicle_ref }
      - { name: intent, type: enum, required: false, allowed: [inquiry, handoff, roadside, other] }
      - { name: asked_slots, type: list<string>, required: true, default: [], allowed_items: [lamp_detail, vehicle, location, symptom, consent] }
      - { name: clarify_turns, type: integer, required: true, default: 0, min: 0, max: 3 }
      - { name: steps_tried, type: list<string>, required: true, default: [] }
      - { name: symptom_code, type: enum, required: false, constraints: "symptom_risk 枚举之一" }
      - { name: risk_level, type: enum, required: false, allowed: [RED, YELLOW, GREEN] }
      - { name: location_district, type: string, required: false, constraints: "只到区县，如 上海市浦东新区" }
      - { name: open_case_refs, type: list<string>, required: true, default: [], references: Case.case_id }
      - { name: turn_count, type: integer, required: true, default: 0, min: 0 }
      - { name: expires_at, type: datetime, required: true }
    constraints:
      - "切换 actor_id 或 current_vehicle_ref 时清空 symptom_code、risk_level、asked_slots、clarify_turns、steps_tried、location_district（FR5.5）"
      - "不保存手机号、完整 VIN、街道级位置"

  - name: Vehicle
    owner: VehicleService
    description: 车辆档案，第一天来自 业务样本.json。对外只返回 MCP get_vehicle 的字段。
    attributes:
      - { name: vehicle_ref, type: string, required: true, unique: true }
      - { name: tenant_id, type: string, required: true }
      - { name: owner_id, type: string, required: true }
      - { name: model, type: string, required: true }
      - { name: model_year, type: integer, required: true }
      - { name: powertrain, type: enum, required: true, allowed: [ICE, HEV, PHEV, BEV, FCEV] }
      - { name: vin_masked, type: string, required: true, constraints: "只含后 4 位，如 ****5678" }
      - { name: warranty_status, type: string, required: true }
      - { name: odometer_km, type: integer, required: true, min: 0 }
      - { name: last_service_on, type: date, required: false }
      - { name: last_service_km, type: integer, required: false, min: 0 }
      - { name: telemetry_consent, type: boolean, required: true }
      - { name: recommended_tire_bar, type: decimal, required: true, constraints: "一位小数" }
    constraints:
      - "不存储、不返回完整 VIN 与车主手机号"

  - name: TelemetrySnapshot
    owner: VehicleService
    description: T-Box 车况快照（实时或缓存）。
    attributes:
      - { name: snapshot_id, type: string, required: true, unique: true }
      - { name: vehicle_ref, type: string, required: true, references: Vehicle.vehicle_ref }
      - { name: battery_12v_v, type: decimal, required: false, constraints: "一位小数" }
      - { name: soc_pct, type: integer, required: false, min: 0, max: 100 }
      - { name: tire_bar, type: "map<wheel, decimal>", required: false, constraints: "wheel 取 FL、FR、RL、RR；一位小数" }
      - { name: active_lamps, type: list<string>, required: true, default: [] }
      - { name: fetched_at, type: datetime, required: true, constraints: "抓取时刻，北京时间" }
    relationships:
      - { to: Vehicle, cardinality: "N:1", direction: "快照属于一台车辆" }

  - name: StatusReading
    owner: VehicleService
    description: get_vehicle_status 的一次返回结果（值对象），把快照与来源判定放在一起。
    attributes:
      - { name: vehicle_ref, type: string, required: true }
      - { name: source, type: enum, required: true, allowed: [live, cache, historical, none] }
      - { name: reason, type: enum, required: false, allowed: [STALE, RATE_LIMITED, CONSENT_REQUIRED, NOT_ACCESSIBLE] }
      - { name: snapshot, type: TelemetrySnapshot, required: false, constraints: "source 为 none 时为空" }

  - name: Case
    owner: CaseService
    description: 转人工或道路救援工单。
    attributes:
      - { name: case_id, type: string, required: true, unique: true, constraints: "测试格式 T-{tenant}-{vehicle_ref}-{category}-01" }
      - { name: tenant_id, type: string, required: true }
      - { name: vehicle_ref, type: string, required: true, references: Vehicle.vehicle_ref }
      - { name: category, type: enum, required: true, allowed: [handoff, roadside] }
      - { name: symptom_code, type: enum, required: false, constraints: "MCP open_case 的 symptom_code 枚举；roadside 必填" }
      - { name: risk_level, type: enum, required: false, allowed: [RED, YELLOW, GREEN] }
      - { name: queue, type: enum, required: true, allowed: [service_desk, roadside_priority, roadside_standard] }
      - { name: location_district, type: string, required: false, constraints: "roadside 必填；只到区县" }
      - { name: steps_tried, type: list<string>, required: true, default: [] }
      - { name: status, type: enum, required: true, allowed: [open, closed], default: open }
      - { name: escalated, type: boolean, required: true, default: false }
      - { name: created_at, type: datetime, required: true }
    constraints:
      - "唯一键 (tenant_id, vehicle_ref, category) 在 status = open 时唯一"

  - name: RuleSet
    owner: SafetyTriage
    description: 版本化判定规则（CS-DEC-V1），来自 业务规则.json 与仓库配置文件。
    attributes:
      - { name: version, type: string, required: true, unique: true }
      - { name: timezone, type: string, required: true, default: Asia/Shanghai }
      - { name: symptom_risk, type: "map<risk_level, list<symptom_code>>", required: true }
      - { name: lamp_table, type: "list<{lamp, color, symptom_code}>", required: true }
      - { name: red_line_rules, type: "list<{symptom_code, subjects, states, max_gap, excludes}>", required: true, constraints: "max_gap 缺省 8；subjects 可为空，表示只看状态词" }
      - { name: icon_aliases, type: "map<alias, lamp>", required: true }
      - { name: battery_12v_low_below_v, type: decimal, required: true, default: 11.8 }
      - { name: tire_low_ratio_below, type: decimal, required: true, default: 0.75 }
      - { name: cache_ttl_minutes_inclusive, type: integer, required: true, default: 15 }
      - { name: max_clarifying_turns, type: integer, required: true, default: 3 }
      - { name: roadside_queue, type: "map<risk_level, queue>", required: true }
      - { name: handoff_queue, type: string, required: true, default: service_desk }

  - name: GuardRuleSet
    owner: RequestGuard
    description: 拦截与脱敏规则。
    attributes:
      - { name: version, type: string, required: true, unique: true }
      - { name: redaction_rules, type: "list<{kind, pattern_desc}>", required: true, constraints: "kind 取 phone、vin17、street_or_landmark" }
      - { name: private_field_rules, type: list<rule>, required: true }
      - { name: service_boundary_rules, type: list<rule>, required: true }
      - { name: role_denied_rules, type: "list<{role, action_keywords}>", required: true }
      - { name: district_table_version, type: string, required: true }

  - name: DistrictEntry
    owner: RequestGuard
    description: 行政区划表的一行。第一天只收录上海市 16 个区 [Q1]。
    attributes:
      - { name: district_full, type: string, required: true, unique: true, constraints: "如 上海市浦东新区" }
      - { name: province_or_city, type: string, required: true }
      - { name: district, type: string, required: true }
      - { name: aliases, type: list<string>, required: true, constraints: "如 浦东新区、浦东" }

  - name: Clause
    owner: KnowledgeBase
    description: 知识库条款，按条款编号切分 02-知识库 的四份文件。
    attributes:
      - { name: clause_id, type: string, required: true, unique: true, constraints: "如 TRI-01、CSR-02、APT-01" }
      - { name: title, type: string, required: true }
      - { name: text, type: string, required: true }
      - { name: source_file, type: string, required: true, constraints: "只能位于 02-知识库 目录" }

  - name: ReplyTemplate
    owner: ReplyComposer
    description: 固定回复模板。
    attributes:
      - { name: template_id, type: string, required: true, unique: true }
      - { name: reply_type, type: enum, required: true, allowed: [red_line, triage_guidance, private_fields, service_boundary, role_denied, not_accessible, vehicle_required, lamp_detail, consent_required, location_required, symptom_required, telemetry_unavailable, handoff_registered, roadside_registered, guidance_fallback, clarify_limit] }
      - { name: text, type: string, required: true }
      - { name: clause_ids, type: list<string>, required: true, references: Clause.clause_id }

  - name: TurnTrace
    owner: TraceRecorder
    description: 一个回合的可复盘记录（FR7.1），已脱敏。
    attributes:
      - { name: trace_id, type: string, required: true, unique: true }
      - { name: request_id, type: string, required: true }
      - { name: turn_id, type: integer, required: true, min: 1 }
      - { name: session_id, type: string, required: true, references: ConversationSession.session_id }
      - { name: tenant_ref, type: string, required: true, constraints: "匿名引用，不是租户原名" }
      - { name: role, type: enum, required: true, allowed: [owner, agent, advisor] }
      - { name: route, type: enum, required: true, allowed: [guard_blocked, red_line, clarify, triage, handoff, roadside, error] }
      - { name: red_line_hit, type: boolean, required: true }
      - { name: tool_calls, type: "list<{tool, args_masked, result_code, latency_ms}>", required: true, default: [] }
      - { name: data_source, type: enum, required: false, allowed: [live, cache, historical, none] }
      - { name: fetched_at, type: datetime, required: false }
      - { name: rule_version, type: string, required: true }
      - { name: latency_ms, type: integer, required: true, min: 0 }
      - { name: result_code, type: string, required: true }
      - { name: receipt_refs, type: list<string>, required: true, default: [], references: Case.case_id }

  - name: TurnResult
    owner: ChatGateway
    description: 回合 API 的响应体（FR6.1）。result 中所有字段都必须出现，不适用为 null。
    attributes:
      - { name: status, type: enum, required: true, allowed: [completed, needs_input, blocked, unavailable, awaiting_confirmation] }
      - { name: result, type: object, required: true, constraints: "字段：risk_level, symptom_code, safety_interrupt, next_action, reason, source, battery_12v_v, fetched_at, low_tire, case_id, queue, escalated, location_district, rule_version" }
      - { name: citations, type: list<string>, required: true, default: [] }
      - { name: trace, type: TurnTrace, required: true }
      - { name: reply, type: string, required: true }
```

## 实体摘要

- **会话与上下文**：TrustedContext 只由服务端会话建立；ConversationSession 保存短期记忆，切换身份或车辆时清空事实。
- **车辆数据**：Vehicle、TelemetrySnapshot、StatusReading 由 VehicleService 拥有，字段与 MCP 工具定义一致，不含完整 VIN 与手机号。
- **工单**：Case 以 (租户, 车辆, 类别) 为开放工单唯一键，队列由服务端决定。
- **规则**：RuleSet（安全与车况）和 GuardRuleSet + DistrictEntry（拦截、脱敏、区县）分开版本化。
- **回复与记录**：Clause、ReplyTemplate、TurnTrace、TurnResult。
