# 实体模型：U1 u1-domain-rules

依据：`inception/units-generation/unit-of-work.md`（U1）、`inception/domain-design/components.md`（RuleEngine、AccessPolicy、PrivacyFilter、SafetyGuard、TriageService）、`inception/requirements-analysis/requirements.md`，以及项目资料 `03-实现资料/业务规则.json`（CS-DEC-V1）。U1 只包含不依赖外部系统的确定性逻辑。本单元的实体都是值对象或配置对象，不做持久化。

```yaml
entities:
  - name: RuleSet
    description: 从 业务规则.json 加载的只读业务规则，是阈值和映射的唯一来源。
    attributes:
      - { name: version, type: string, required: true, constraints: "非空，例如 CS-DEC-V1" }
      - { name: timezone, type: string, required: true, allowed: [Asia/Shanghai] }
      - { name: symptom_risk, type: "map<risk_level, list<symptom_code>>", required: true, constraints: "每个 symptom_code 只属于一个等级" }
      - { name: lamp_table, type: "list<LampEntry>", required: true }
      - { name: battery_12v_low_below_v, type: decimal, required: true, default: 11.8 }
      - { name: tire_low_ratio_below, type: decimal, required: true, default: 0.75, min: 0, max: 1 }
      - { name: cache_ttl_minutes_inclusive, type: integer, required: true, default: 15, min: 0 }
      - { name: max_clarifying_turns, type: integer, required: true, default: 3, min: 1 }
      - { name: roadside_queue, type: "map<risk_level, queue_name>", required: true }
      - { name: handoff_queue, type: string, required: true, default: service_desk }
    constraints:
      - 加载后不可修改
      - 缺字段或格式错误时拒绝启动（BR1.1）
    relationships:
      - { to: LampEntry, cardinality: "1 对多", direction: "RuleSet 包含 LampEntry" }

  - name: LampEntry
    description: 故障灯表中的一行。
    attributes:
      - { name: lamp, type: string, required: true, allowed: [OIL_PRESSURE, COOLANT_TEMP, BRAKE_SYSTEM, HV_SYSTEM, MIL, ABS_ESP, TPMS, AIRBAG, SERVICE_REMINDER] }
      - { name: color, type: string, required: true, allowed: [red, yellow, green] }
      - { name: symptom_code, type: symptom_code, required: true }

  - name: RedLineLexicon
    description: 第一道红线检查使用的同义词词典，按版本单独维护，经售后与法务签字后更新。
    attributes:
      - { name: lexicon_version, type: string, required: true, constraints: "例如 RL-LEX-V1" }
      - { name: entries, type: "list<LexiconEntry>", required: true, constraints: "覆盖 symptom_risk.RED 的全部 7 个症状码" }

  - name: LexiconEntry
    description: 一个红线症状码的匹配规则。
    attributes:
      - { name: symptom_code, type: symptom_code, required: true, constraints: "必须属于 symptom_risk.RED" }
      - { name: any_terms, type: "list<string>", required: false, constraints: "命中其中任意一个即算命中" }
      - { name: all_of_groups, type: "list<list<string>>", required: false, constraints: "每组中每个子列表各命中一个词才算命中，用于组合描述，例如 红 加 油壶" }
    constraints:
      - any_terms 与 all_of_groups 至少有一项非空

  - name: ActorContext
    description: 由可信登录上下文生成的身份，是租户和角色的唯一来源。
    attributes:
      - { name: actor_id, type: string, required: true, unique: true }
      - { name: tenant, type: string, required: true }
      - { name: role, type: string, required: true, allowed: [owner, agent, advisor] }
      - { name: owner_id, type: string, required: false, constraints: "role 为 owner 时必填，等于 actor_id" }
    constraints:
      - 只能由 AccessPolicy 根据登录上下文生成，不接受模型输出或请求体字段

  - name: AccessDecision
    description: 一次权限判定的结果。
    attributes:
      - { name: allowed, type: boolean, required: true }
      - { name: reason, type: string, required: false, allowed: [NOT_ACCESSIBLE, ROLE_DENIED] }

  - name: SafetySlots
    description: 第二道红线检查和分诊使用的槽位，由 U4 的意图识别抽取后传入。
    attributes:
      - { name: lamp_color, type: string, required: false, allowed: [red, yellow, orange, green, blue, unknown] }
      - { name: lamp_icon, type: string, required: false, constraints: "取值为 LampEntry.lamp 之一，或 unknown" }
      - { name: symptom_text, type: string, required: false }
      - { name: topic, type: string, required: false, allowed: [no_start, battery, tire, lamp, charging, noise, other] }
      - { name: no_start_branch, type: string, required: false, allowed: [dim_or_dark_cluster, key_not_detected, bev_no_ready, unknown] }
      - { name: redline_suspected, type: boolean, required: false, default: false }

  - name: SafetyVerdict
    description: 红线检查的结果。
    attributes:
      - { name: hit, type: boolean, required: true }
      - { name: pass, type: string, required: true, allowed: [lexicon, slots, none] }
      - { name: symptom_code, type: symptom_code, required: false }
      - { name: risk_level, type: string, required: false, allowed: [RED] }
      - { name: safety_interrupt, type: boolean, required: true }
      - { name: next_action, type: string, required: false, allowed: [ROADSIDE_OFFERED] }
      - { name: citations, type: "list<clause_id>", required: true, default: [TRI-01] }
      - { name: lexicon_version, type: string, required: true }

  - name: TelemetryEvidence
    description: 分诊时引用的车况判据输入，由 U2 的车况服务提供。
    attributes:
      - { name: source, type: string, required: true, allowed: [live, cache, historical, none] }
      - { name: battery_12v_v, type: decimal, required: false, constraints: "保留一位小数" }
      - { name: tire_bar, type: "map<wheel, decimal>", required: false, constraints: "轮位 FL、FR、RL、RR" }
      - { name: recommended_tire_bar, type: decimal, required: false }
      - { name: active_lamps, type: "list<string>", required: false }
      - { name: fetched_at, type: datetime, required: false }
      - { name: reason, type: string, required: false, allowed: [STALE, RATE_LIMITED, CONSENT_REQUIRED] }

  - name: TriageAssessment
    description: 一个回合的分诊结果。
    attributes:
      - { name: turn_id, type: string, required: true }
      - { name: status, type: string, required: true, allowed: [completed, needs_input, unavailable] }
      - { name: risk_level, type: string, required: false, allowed: [RED, YELLOW, GREEN] }
      - { name: symptom_code, type: symptom_code, required: false }
      - { name: safety_interrupt, type: boolean, required: true, default: false }
      - { name: next_action, type: string, required: false, allowed: [ROADSIDE_OFFERED, APPOINTMENT_OFFERED, SELF_HELP_OFFERED, HANDOFF_OFFERED, NONE] }
      - { name: reason, type: string, required: false, allowed: [LAMP_DETAIL_REQUIRED, CONSENT_REQUIRED, STALE, RATE_LIMITED] }
      - { name: telemetry_required, type: boolean, required: true }
      - { name: low_tire, type: string, required: false, allowed: [FL, FR, RL, RR] }
      - { name: citations, type: "list<clause_id>", required: true }
    constraints:
      - 追问次数不在本实体中保存，由 U4 的 Session.clarify_turns 保存，TriageService 只读取该值（领域设计评审 R-06）
    relationships:
      - { to: TelemetryEvidence, cardinality: "0..1", direction: "TriageAssessment 引用 TelemetryEvidence" }

  - name: RouteOutcome
    description: 每类回合路由对应的固定结果码和必需条款号，U4 编排器据此组装 result 和 citations。
    attributes:
      - { name: route, type: string, required: true, unique: true }
      - { name: status, type: string, required: true, allowed: [completed, needs_input, blocked, unavailable] }
      - { name: reason, type: string, required: false }
      - { name: next_action, type: string, required: false }
      - { name: citations, type: "list<clause_id>", required: true }
```

## 实体概览

- **RuleSet、LampEntry**：业务规则 CS-DEC-V1 的只读视图。所有阈值和映射都从这里读取。
- **RedLineLexicon、LexiconEntry**：红线同义词词典，单独版本化。支持两种写法：单个词命中，以及组合描述命中，例如“红色”加“油壶”。
- **ActorContext、AccessDecision**：身份与权限判定。租户和角色只来自登录上下文。
- **SafetySlots、SafetyVerdict**：两道红线检查的输入和输出。
- **TelemetryEvidence、TriageAssessment**：分诊的输入和结果。追问次数由 U4 的会话保存，本单元只读取。
- **RouteOutcome**：路由到结果码和条款号的固定对照表，回应需求评审 R-01 和领域设计评审 R-02。

## Sources

- `inception/units-generation/unit-of-work.md`（U1）、`inception/domain-design/components.md`、`inception/requirements-analysis/requirements.md`
- 项目资料：`03-实现资料/业务规则.json`、`02-知识库/01-安全红线与故障分诊.md`、`03-实现资料/03-权限记忆与运行边界.md`、`04-黄金数据集/黄金数据集说明.md`（结果口径）
