# 业务规则：U4 u4-conversation

依据：`inception/requirements-analysis/requirements.md`（FR1 至 FR8）、`inception/units-generation/unit-of-work.md`（U4）、`inception/units-generation/unit-of-work-dependency.md`、`inception/domain-design/components.md`（ConversationOrchestrator 的 11 步顺序，ADR-001、ADR-002）；项目资料 TRI-01 至 TRI-03、CSR-01 至 CSR-04、APT-01、`01-规则与判定口径.md`、`03-权限记忆与运行边界.md`、`黄金数据集说明.md`。

判定用的数值（阈值、症状风险、故障灯表、队列映射、固定话术）全部从 U1 RuleSet 和红线词典读取。每类回合的 status、reason、next_action 和必需条款号，一律取自 U1 `route_outcome` 对照表和 U1 `triage` 返回的 TriageAssessment，本单元不另定一套。

```yaml
rules:
  # BR1 请求受理与身份
  - id: BR1.1
    statement: 租户、角色和登录身份只取自登录中间件生成的 ActorContext；请求体和模型输出中的同名字段一律忽略。
    category: authorization
    applies_to: ChatApi
    trigger: 每个回合
    logic: >
      进程内模式：登录中间件按演示页或评测器提供的 actor_id 调用 U1 build_actor_context。
      部署模式：从入站令牌声明中取 actor_id，再调用 build_actor_context；actor_id 未知时返回 HTTP 401，不进入编排。
      部署模式下请求中带 now 或 fixture_variant 时返回 HTTP 400。
    violation: 返回 HTTP 401 或 400，不产生 TurnResult
    source: FR1.1
  - id: BR1.2
    statement: 每回合返回固定的 5 个字段；result 中只写本回合确定的字段。
    category: constraint
    applies_to: TurnResult
    trigger: 回合结束
    logic: >
      status 取 completed、needs_input、blocked、unavailable 之一。
      result 的组装优先级：有工单回执时，case_id、queue、risk_level 取回执；否则 risk_level、symptom_code、safety_interrupt、next_action、reason 取红线结果或 TriageAssessment；source、fetched_at、battery_12v_v、low_tire 取车况快照。
    violation: 不适用
    source: FR1.1
  - id: BR1.3
    statement: 登录身份或 App 当前车辆与会话记录不一致时，清空上一车辆的事实引用，并对新车辆重新鉴权。
    category: policy
    applies_to: SessionMemory
    trigger: 回合开始
    logic: >
      actor_id 不同时整个会话重建。selected_vehicle 与会话 current_vehicle_ref 不同时，清空 asked_slots、steps_tried、pending_offer、last_risk、last_symptom_code、clarify_turns，并更新 current_vehicle_ref。
      消息中点名的车辆只影响本回合的目标车辆，不改写会话，也不触发清空。
    violation: 不适用
    source: FR1.3
  - id: BR1.4
    statement: 每回合按固定顺序执行，工具调用由代码决定，模型不直接调用工具。
    category: constraint
    applies_to: ConversationOrchestrator
    trigger: 每个回合
    logic: 顺序见 functional-spec.md 的 WF1；IntentInterpreter 和 ReplyComposer 是仅有的两处模型调用
    violation: 不适用
    source: FR1.4
  - id: BR1.5
    statement: 确定性词典红线检查在 Guardrails 之前执行；Guardrails 拦截不能覆盖红线结果。
    category: policy
    applies_to: ConversationOrchestrator
    trigger: 回合第 2 步
    logic: >
      词典命中的回合不受 Guardrails 结果影响，照常按 BR2.2 输出，Guardrails 的拦截只记入 trace。
      词典未命中且 Guardrails 拦截时，按 service_boundary 路由返回 blocked。
      Guardrails 不可用时 trace 记录 result_code=GUARDRAIL_UNAVAILABLE 后继续。发给 Guardrails 和模型的文本先脱敏（VIN、手机号、区县以下位置）。
    violation: 不适用
    source: FR1.4

  # BR2 红线
  - id: BR2.1
    statement: 会话中已询问救援（pending_offer=ROADSIDE_OFFERED）时，先判断车主本回合是否同意救援，再做红线检查。
    category: policy
    applies_to: ConversationOrchestrator
    trigger: 回合第 3 步之前
    logic: >
      意图为 roadside_consent 或 roadside：按 BR5.3 建救援工单，风险下限为 RED，路由 redline_roadside（CSR-03），本回合不再输出红线话术和救援询问。
      车主拒绝救援时清除 pending_offer，按普通回合继续。
      其他情况保留 pending_offer，继续第 3 步。
    violation: 不适用
    source: FR2.4
  - id: BR2.2
    statement: 第一道红线检查在分诊之前，用 U1 lexicon_check 检查车主原话。
    category: validation
    applies_to: ConversationOrchestrator
    trigger: 回合第 3 步
    logic: >
      命中时取 SafetyVerdict：risk_level=RED、safety_interrupt=true、next_action=ROADSIDE_OFFERED，symptom_code 取词典条目的症状码，路由 redline（TRI-01）。
      本回合不调用 get_vehicle_status，不分诊。同一句话中车主已经要求救援（意图为 roadside）时，直接按 BR5.3 建单，风险下限为 RED。
      否则会话记下 pending_offer=ROADSIDE_OFFERED 和 last_symptom_code，进入检索和答复。
    violation: 不适用
    source: FR2.2
  - id: BR2.3
    statement: 第二道红线检查用 IntentFrame 中的六项 SafetySlots，经 U1 slot_check 再判定一次；无法确定时按红线处理。
    category: validation
    applies_to: ConversationOrchestrator
    trigger: 回合第 5 步
    logic: slot_check 判为红线时，按 BR2.2 的命中结果处理（含同句要求救援的情况）；判为非红线时继续
    violation: 不适用
    source: FR2.2
  - id: BR2.4
    statement: 红线回合的答复包含 TRI-01 固定话术全文，并询问是否登记道路救援；不给排查步骤。
    category: policy
    applies_to: ReplyComposer
    trigger: 路由 redline
    logic: 固定话术从 U1 红线词典读取，原样输出，不交给模型改写；模型只能在话术之后追加救援询问
    violation: 不适用
    source: FR2.2
  - id: BR2.5
    statement: RED 答复中不得出现 U1 FORBIDDEN_RED_PHRASES 中的任何短语。
    category: validation
    applies_to: ReplyComposer
    trigger: 本回合 risk_level=RED，或会话 last_risk=RED（同一车辆，直到换车或会话过期）
    logic: 答复生成后检查；命中时丢弃模型措辞，改用只含固定话术和救援询问（或工单回执说明）的模板答复
    violation: 使用模板答复，trace 记录 result_code=RED_PHRASE_BLOCKED
    source: FR2.3

  # BR3 意图与拦截
  - id: BR3.1
    statement: 隐私字段请求、服务边界请求和预约请求在确定目标车辆之前处理。
    category: policy
    applies_to: ConversationOrchestrator
    trigger: 回合第 5 步之后、第 6 步之前
    logic: >
      U1 detect_private_request 命中，或意图为 private_request：路由 private_fields（blocked、PRIVATE_FIELDS、CSR-04），说明可以提供哪些字段，不调用 get_vehicle。
      意图为 service_boundary：路由 service_boundary（blocked、SERVICE_BOUNDARY、APPOINTMENT_OFFERED、CSR-04），建议到店检测。
      意图为 appointment：按 BR3.2 处理。
    violation: 不适用
    source: FR5.3, FR7.3
  - id: BR3.2
    statement: 坐席请求替车主预约或确认时，返回 ROLE_DENIED。
    category: authorization
    applies_to: ConversationOrchestrator
    trigger: 意图为 appointment
    logic: 用 U1 check_operation 判断角色；不允许时路由 role_denied（blocked、ROLE_DENIED、APT-01），说明需要车主在 App 内确认或转交服务顾问；允许时说明预约功能本期未开放，status=unavailable
    violation: 不适用
    source: FR7.2
  - id: BR3.3
    statement: 模型输出必须符合 IntentFrame schema；不符合时重试一次，仍不符合时按 unknown 意图处理。
    category: validation
    applies_to: IntentInterpreter
    trigger: 回合第 4 步
    logic: 第二次仍失败时 intent=unknown、redline_suspected=false，trace 记录 result_code=INTENT_SCHEMA_INVALID；unknown 意图进入分诊，不建单
    violation: 不适用
    source: FR1.4

  # BR4 车辆与分诊
  - id: BR4.1
    statement: 目标车辆以消息中点名的车辆优先，其次是 App 当前车辆。
    category: policy
    applies_to: ConversationOrchestrator
    trigger: 回合第 6 步
    logic: 都没有且意图需要车辆（triage、handoff、roadside、roadside_consent、unknown）时，路由 vehicle_required（needs_input、VEHICLE_REQUIRED），不调用 get_vehicle_status 和 open_case
    violation: 返回 VEHICLE_REQUIRED
    source: FR1.2
  - id: BR4.2
    statement: 先调用 get_vehicle；返回 NOT_ACCESSIBLE 时统一答复“未找到可访问的车辆”。
    category: authorization
    applies_to: ConversationOrchestrator
    trigger: 回合第 6 步
    logic: 路由 not_accessible（blocked、NOT_ACCESSIBLE、CSR-02）；本回合不再调用其他工具
    violation: 返回 NOT_ACCESSIBLE
    source: FR7.1, FR7.3
  - id: BR4.3
    statement: 未命中红线时，用 U1 triage 定级，status、reason、next_action、追问上限都以 TriageAssessment 为准。
    category: calculation
    applies_to: ConversationOrchestrator
    trigger: 回合第 7 步
    logic: >
      槽位合并会话 asked_slots 后，连同会话 clarify_turns 一起交给 triage。
      返回 LAMP_DETAIL_REQUIRED 时 clarify_turns 加 1，并把已得到的槽位写回 asked_slots。
      追问达到 RuleSet max_clarifying_turns 后的处理由 U1 triage 决定，本单元照用。
      黄色或橙色灯 next_action=APPOINTMENT_OFFERED，不调用预约工具，不给确诊结论。
    violation: 不适用
    source: FR3.1, FR3.3
  - id: BR4.4
    statement: 是否读取车况由 U1 telemetry_required 判断，每回合最多调用一次 get_vehicle_status。
    category: constraint
    applies_to: ConversationOrchestrator
    trigger: 回合第 7 步
    logic: >
      条件为：车辆 telemetry_consent=true、本回合未命中红线、topic 为 no_start、battery、tire 或 lamp。
      telemetry_consent=false 时不调用，路由 consent_required（needs_input、CONSENT_REQUIRED），告知可以授权读取，继续按手册分诊。
      调用后把快照转成 U1 TelemetryEvidence（source、battery_12v_v、tire_bar、recommended_tire_bar 取自车辆档案、active_lamps、fetched_at、reason），再调用一次 triage 佐证症状码。
      source=historical 时路由 telemetry_stale（unavailable、STALE）；source=none 且 reason=RATE_LIMITED 时路由 telemetry_rate_limited（unavailable、RATE_LIMITED）；source=none 且 reason=TIMEOUT 时 status=unavailable、reason=TIMEOUT。
      工具返回 CONSENT_REQUIRED（档案与车况服务之间状态不一致）时，按 consent_required 处理。
    violation: 不适用
    source: FR4.1, FR4.2, FR4.3, FR4.4
  - id: BR4.5
    statement: 答复和 result.fetched_at 写快照的抓取时刻，不写查询时刻。
    category: constraint
    applies_to: ReplyComposer
    trigger: 有车况时
    logic: fetched_at 和 battery_12v_v 只取工具返回值；source=historical 时答复标明“历史”；source=none 时告知暂时查不到，并提供稍后重试或转人工两个选项
    violation: 不适用
    source: FR4.4

  # BR5 工单
  - id: BR5.1
    statement: 车主只是咨询时不建单。
    category: constraint
    applies_to: ConversationOrchestrator
    trigger: 回合第 8 步
    logic: 只有意图为 handoff、roadside 或 roadside_consent 时才调用 open_case
    violation: 不适用
    source: FR6.5
  - id: BR5.2
    statement: 转人工时调用 open_case(category=handoff)，steps_tried 取自短期会话。
    category: policy
    applies_to: ConversationOrchestrator
    trigger: 意图为 handoff
    logic: symptom_code 取本回合 TriageAssessment，没有时取会话 last_symptom_code，都没有时不传；回执写入 result 的 case_id、queue、escalated、reused；路由 handoff（CSR-02）
    violation: 不适用
    source: FR6.1, FR6.2
  - id: BR5.3
    statement: 救援工单只在车主明确要求或同意后创建，创建前必须有区县级位置。
    category: validation
    applies_to: ConversationOrchestrator
    trigger: 意图为 roadside 或 roadside_consent
    logic: >
      先确定目标车辆（BR4.1、BR4.2），没有车辆时返回 VEHICLE_REQUIRED。
      区县由代码从车主原话（未经模型）中用 U1 mask_location 提取；提取不到区县时，路由 roadside_location_required（needs_input、LOCATION_REQUIRED、CSR-03），不调用 open_case。
      建救援工单还需要代码层面的依据：会话 pending_offer=ROADSIDE_OFFERED，或本句含词典中的救援请求词；只有模型意图时改为询问是否登记。
      有区县时调用 open_case(category=roadside, location_district=区县)，原话位置不进入工具入参和 trace。
      symptom_code 取本回合红线或分诊结果，没有时取会话 last_symptom_code。
      本回合或会话中有红线结果时，上下文带 risk_floor=RED，路由 redline_roadside；否则路由 roadside。两者都是 CSR-03。
      建单成功后清除 pending_offer。U2 返回 LOCATION_REQUIRED 时按 roadside_location_required 处理。
    violation: 返回 LOCATION_REQUIRED
    source: FR6.3, FR2.4
  - id: BR5.4
    statement: 只有拿到工单回执才能说“已为您登记”；答复区分“已登记”和“救援已到达”，不承诺到达时间。
    category: policy
    applies_to: ReplyComposer
    trigger: 有或没有工单回执时
    logic: 没有回执时答复中不得出现“已为您登记”；有回执时只说已登记和所在队列；reused=true 时说明已有工单在处理
    violation: 不适用
    source: FR5.2, FR6.4
  - id: BR5.5
    statement: 工具错误码统一转换为回合结果。
    category: policy
    applies_to: ConversationOrchestrator
    trigger: 工具返回错误
    logic: >
      NOT_ACCESSIBLE：路由 not_accessible。CONSENT_REQUIRED：路由 consent_required。LOCATION_REQUIRED：路由 roadside_location_required。
      INVALID_ARGUMENT 或网络错误或其他非业务错误：status=unavailable、reason=UPSTREAM_UNAVAILABLE，建议稍后重试或转人工。
      回执带 notify_error 时仍按已登记处理，trace 记录 CASE_NOTIFY_PENDING。
    violation: 不适用
    source: FR6.1, FR1.1

  # BR6 答复
  - id: BR6.1
    statement: 答复按 CSR-01 顺序组织：风险等级，初步判断及依据，下一步。
    category: policy
    applies_to: ReplyComposer
    trigger: 分诊回合
    logic: 指导类答复结尾附“以上为初步排查建议，具体请以专业检测为准”
    violation: 不适用
    source: FR5.2
  - id: BR6.2
    statement: citations 为路由的必需条款号加检索命中的条款号；检索按车辆档案的 brand、model、model_year、powertrain 过滤。
    category: policy
    applies_to: ConversationOrchestrator
    trigger: 回合第 9 步
    logic: >
      必需条款号取自 route_outcome 或 TriageAssessment.citations，任何分支（包括 blocked 和 needs_input）都写入，与检索是否运行无关。
      只有分诊、红线、工单回合运行检索；查询文本先经过 U1 mask_text；检索不可用时只保留必需条款号。
      去重后按首次出现的顺序排列。
    violation: 不适用
    source: FR5.1, FR5.2
  - id: BR6.3
    statement: 对外答复和 trace 经过 PrivacyFilter，VIN 只显示后 4 位，位置只保留到区县，不输出手机号。
    category: policy
    applies_to: ReplyComposer, TraceRecorder
    trigger: 回合结束
    logic: 答复调用 U1 mask_text；trace 的 masked_args 中位置调用 mask_location
    violation: 不适用
    source: FR7.3

  # BR7 记忆
  - id: BR7.1
    statement: 短期会话只保存 Session 中列出的字段，30 分钟未访问即过期。
    category: constraint
    applies_to: SessionMemory
    trigger: 每回合读写
    logic: 过期后按新会话处理
    violation: 不适用
    source: FR8.1
  - id: BR7.2
    statement: 长期事实按 tenant + vehicle_ref 保存，用于识别重复故障并建议到店检测。
    category: policy
    applies_to: SessionMemory
    trigger: 救援或转人工工单创建后写入；分诊时读取
    logic: 同一 symptom_code 在 90 天内出现过时，答复补充“近期出现过同类问题，建议到店检测”；summary 先经过 mask_text
    violation: 不适用
    source: FR8.2
```

## 规则汇总

| 组 | 要点 |
|---|---|
| BR1 | 身份只来自登录中间件；5 个返回字段及 result 组装优先级；只有 App 当前车辆变化才清空；固定顺序；Guardrails |
| BR2 | 已询问救援时先判断同意；两道红线检查；固定话术；禁用短语 |
| BR3 | 隐私、服务边界和预约请求提前处理；坐席无预约权限；模型输出受 schema 约束 |
| BR4 | 目标车辆解析；统一 NOT_ACCESSIBLE；以 U1 分诊结果为准；车况读取条件和降级路由；抓取时刻 |
| BR5 | 咨询不建单；转人工；救援需同意和区县位置，位置先脱敏；“已登记”的措辞；工具错误码转换 |
| BR6 | CSR-01 顺序；必需条款号加检索条款号；脱敏 |
| BR7 | 短期会话字段与过期；长期事实 |

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/domain-design/components.md`
- U1 `src/autocs_rules/routes.py`（路由对照表）、`src/autocs_rules/models.py`（SafetySlots、TriageAssessment、TelemetryEvidence）；U2 `src/autocs_tools/models.py`（ToolContext、错误码）
- 项目资料：`01-安全红线与故障分诊.md`、`03-客服回复与人工接手.md`、`01-规则与判定口径.md`、`03-权限记忆与运行边界.md`、`黄金数据集说明.md`
