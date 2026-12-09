# 功能规格：U1 u1-domain-rules

依据：`inception/units-generation/unit-of-work.md`（U1）、`inception/units-generation/unit-of-work-story-map.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`。实体以 `entities.md` 为准，规则以 `rules.md` 为准。

U1 是一个无状态的 Python 库。它不调用模型、不访问网络、不做持久化。U2 和 U4 都调用它。本单元覆盖的需求为 FR1.1、FR1.4、FR2.1、FR2.2、FR3.1、FR3.2、FR3.3、FR4.1、FR7.1、FR7.2、FR7.3、FR9.3。

## 对外接口（接口层示意）

```text
load_rules(path) -> RuleSet                                       # BR1.1
build_actor_context(login) -> ActorContext                        # BR2.1
check_vehicle_access(actor, vehicle_tenant, vehicle_owner) -> AccessDecision   # BR2.2, BR2.3
check_operation(actor, intent) -> AccessDecision                  # BR2.4
mask_text(text) -> text ; mask_location(address) -> district      # BR3.1 至 BR3.3
detect_private_request(text) -> bool                              # BR3.4
lexicon_check(text) -> SafetyVerdict                              # BR4.1, BR4.2, BR4.4
slot_check(slots) -> SafetyVerdict                                # BR4.3, BR4.4
triage(slots, vehicle_facts, evidence, clarify_turns) -> TriageAssessment   # BR5.x
route_outcome(route) -> RouteOutcome                              # BR6.1, BR6.2
```

## 工作流

### WF1 启动加载

1. 读取 `业务规则.json` 和红线词典文件。
2. 按 BR1.1 校验。失败时抛出致命错误，进程不启动。
3. 生成只读的 RuleSet 和 RedLineLexicon，供本进程的所有回合共用。

### WF2 第一道红线检查（模型调用之前）

1. U4 传入原始消息文本。
2. 按 BR4.1 归一化文本并匹配词典，否定词按 BR4.2 处理。
3. 命中时，按 BR4.4 返回 SafetyVerdict：hit=true、RED、safety_interrupt=true、ROADSIDE_OFFERED、TRI-01。U4 必须跳过意图识别之后的车辆、车况和检索步骤，直接按固定话术答复。
4. 未命中时返回 hit=false，U4 继续调用意图识别。

示例：
- CORE-04“红色的、像油壶一样的灯”：命中 OIL_PRESSURE_RED 的组合描述（红 + 油壶）。
- CORE-05“刹车感觉特别软，要踩到底”：命中 BRAKE_SOFT。
- CORE-06“冒烟，焦糊味”：命中 SMOKE_FIRE。

### WF3 第二道红线检查（槽位）

1. U4 传入意图识别抽取的 SafetySlots。
2. 按 BR4.3 判定，命中时返回结果同 WF2 第 3 步，pass=slots。
3. 未命中时，U4 进入分诊。

### WF4 分诊

1. 输入：SafetySlots、车辆档案（动力类型、telemetry_consent、recommended_tire_bar）、可选的 TelemetryEvidence，以及 Session.clarify_turns。
2. 按 BR5.4 计算 telemetry_required，如果 consent=false 则按 BR5.5 处理。U4 先拿到这个结果，再决定是否调用车况工具。
3. U4 拿到车况后，再次调用 triage 传入 TelemetryEvidence，按 BR5.6 和 BR5.7 计算。
4. 按 BR5.1、BR5.2 或 BR5.3 确定症状码，按 BR5.8 确定下一步动作。
5. 按 BR6.1 的对照表补齐 status、reason 和 citations。

```mermaid
stateDiagram-v2
  [*] --> Lexicon
  Lexicon --> RedLine: 词典命中
  Lexicon --> Slots: 未命中
  Slots --> RedLine: 槽位命中
  Slots --> NeedTelemetry: 未命中
  NeedTelemetry --> ConsentRequired: 未授权
  NeedTelemetry --> Graded: 不需要车况
  NeedTelemetry --> AwaitTelemetry: 需要车况
  AwaitTelemetry --> Graded: 车况可用
  AwaitTelemetry --> Unavailable: 历史快照或无缓存
  Graded --> LampDetail: 灯况不清且未超过追问上限
  Graded --> [*]
  LampDetail --> [*]
  ConsentRequired --> [*]
  Unavailable --> [*]
  RedLine --> [*]
```

<!-- Text fallback: 先做词典检查，命中即进入红线结束；未命中做槽位检查，命中同样进入红线；再判断是否需要车况。未授权进入“需授权”结束；不需要车况直接定级；需要车况则等待车况，可用时定级，历史或无缓存时进入“不可用”结束。定级后如果灯况不清且未超过追问上限，进入“追问灯况”结束，否则结束。 -->

### WF5 权限判定

1. U4 的对话接口调用 build_actor_context，生成 ActorContext（BR2.1）。
2. U4 确定意图后调用 check_operation（BR2.4）；坐席的预约意图返回 ROLE_DENIED（CORE-20）。
3. U2 读取车辆之前调用 check_vehicle_access（BR2.2、BR2.3）；他人车辆和跨租户车辆返回 NOT_ACCESSIBLE（CORE-09、CORE-10）。

### WF6 隐私

1. U4 在意图识别之前调用 detect_private_request（BR3.4）；命中则路由为 private_fields，返回 blocked 和 PRIVATE_FIELDS，不调用 get_vehicle（CORE-12）。
2. U4 在答复输出前、trace 写入前、会话写入前调用 mask_text 和 mask_location（BR3.1 至 BR3.3）。例如 CORE-06 中“上海市浦东新区沪南公路边上”写入时变成“上海市浦东新区”。

## 实体关系（由 entities.md 派生）

```mermaid
erDiagram
  RuleSet ||--o{ LampEntry : contains
  RedLineLexicon ||--o{ LexiconEntry : contains
  TriageAssessment }o--o| TelemetryEvidence : uses
  SafetyVerdict }o--|| RedLineLexicon : versioned_by
  AccessDecision }o--|| ActorContext : evaluates
```

<!-- Text fallback: RuleSet 包含多个 LampEntry；RedLineLexicon 包含多个 LexiconEntry；TriageAssessment 可以引用一个 TelemetryEvidence；SafetyVerdict 标明所用的词典版本；AccessDecision 针对一个 ActorContext 做出。 -->

## 规则汇总（由 rules.md 派生）

| 规则组 | 要点 |
|---|---|
| BR1 | 规则启动时校验，校验失败不启动；版本随判定一起输出 |
| BR2 | 身份只来自登录上下文；越权统一返回 NOT_ACCESSIBLE；坐席预约返回 ROLE_DENIED |
| BR3 | VIN 只保留后 4 位，位置只到区县，删除手机号；识别隐私字段请求 |
| BR4 | 两道红线检查；拿不准时按红线处理；命中后中断，不读车况 |
| BR5 | 故障灯分级、追问上限 3 轮、无法启动分支、车况需求、车况判据、车况不可用时的状态 |
| BR6 | 路由结果对照表，由代码给出必需条款号 |

## 边界情况

- 同一条消息同时命中多个红线症状：按 symptom_risk.RED 的列表顺序取第一个（BR4.1）。
- 车主说“没有冒烟”：仍判为红线（BR4.2）。这会接受一定的误报，以换取零漏判。
- 车况 active_lamps 中有红色灯，但车主没有描述：转交 BR4.3，按红线处理。
- 多个轮胎同时欠压：low_tire 取数值最低的一个，答复中列出全部欠压轮（BR5.6）。
- 灯况追问到第 3 轮仍不清楚：改为提供转人工（BR5.2）。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-story-map.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`
- 项目资料：TRI-01 至 TRI-03、CSR-02 至 CSR-04、APT-01、`业务规则.json`
