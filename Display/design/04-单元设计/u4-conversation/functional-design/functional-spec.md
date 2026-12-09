# 功能规格：U4 u4-conversation

依据：`inception/units-generation/unit-of-work.md`（U4）、`inception/units-generation/unit-of-work-story-map.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`。实体以 `entities.md` 为准，规则以 `rules.md` 为准。

本单元覆盖以下需求：FR1.1 至 FR1.4、FR2.2 至 FR2.4、FR3.1、FR3.3、FR4.4、FR5.2、FR5.3、FR6.1、FR6.3 至 FR6.5、FR7.2、FR7.3、FR8.1、FR8.2。FR2.1、FR3.2、FR4.1 至 FR4.3、FR5.1、FR6.2、FR7.1 的判定和数据由 U1、U2、U3 提供，本单元负责按顺序调用并把结果写进 TurnResult。

## 对外接口

| 接口 | 入参 | 返回 | 说明 |
|---|---|---|---|
| `POST /chat` | `session_id`、`message`、`selected_vehicle`（可空） | TurnResult | 部署模式下身份来自入站令牌；进程内模式下来自演示页或评测器选择的 actor_id |
| `ConversationOrchestrator.handle(request)` | TurnRequest | TurnResult | 评测器 U5 在进程内直接调用 |
| `local_app` | `--static <目录>`（可选）、`--port` | 本地进程 | 一个进程内装配 U2 的 InProcessToolClient、U3 的 LocalRetriever 和 `/chat`；只监听 127.0.0.1；指定 `--static` 时同时挂载 U6 演示页 |

依赖的端口（每个端口有部署实现和进程内实现）：

| 端口 | 部署模式 | 进程内模式 |
|---|---|---|
| ToolPort | MCP 客户端，经 AgentCore Gateway 调用 U2；`_meta.autocs_context` 中放 HS256 令牌（aud=autocs-tools，有效期不超过 300 秒，声明含 actor_id、tenant、role、owner_id、request_id、turn_id，需要时含 risk_floor） | U2 `InProcessToolClient`；`_meta.autocs_context` 中放 ToolContext 字典，另带评测器注入的 now 和 fixture_variant |
| RetrieverPort | U3 `BedrockRetriever` | U3 `LocalRetriever` |
| ModelPort | Strands Agents 加 Bedrock | Strands Agents 加 Bedrock，或测试桩 |
| GuardrailPort | Bedrock Guardrails `ApplyGuardrail` | 直接放行的桩 |
| SessionStore | AgentCore Memory | 内存存储，过期规则相同 |
| TraceSink | CloudWatch Logs | 本地 JSON Lines 文件 |

## 工作流

### WF1 一个回合

```mermaid
flowchart TD
  A[读取会话 并按当前车辆清空] --> A2[脱敏 并预先做词典检查] --> B[Guardrails 输入检查]
  B -- 拦截且词典未命中 --> X[blocked]
  B --> I[意图识别与槽位]
  I --> Q{已询问救援}
  Q -- 同意 --> V2[确定车辆] --> K[救援建单 risk_floor RED]
  Q -- 否 --> C{词典红线}
  C -- 命中 --> S{同句要求救援}
  C -- 未命中 --> E{槽位红线}
  E -- 红线 --> S
  S -- 是 --> V2
  S -- 否 --> R[红线答复 询问救援]
  E -- 否 --> P{隐私 服务边界 预约}
  P -- 是 --> X
  P -- 否 --> F{目标车辆}
  F -- 没有 --> Y[needs_input VEHICLE_REQUIRED]
  F -- 有 --> G[get_vehicle]
  G -- NOT_ACCESSIBLE --> Z[blocked NOT_ACCESSIBLE]
  G -- 成功 --> H[U1 triage]
  H --> J{需要车况}
  J -- 是 --> T[get_vehicle_status 一次 再次 triage]
  J -- 否 --> M{转人工或救援}
  T --> M
  M -- 是 --> K2[建单]
  M -- 否 --> L[检索]
  K --> L
  K2 --> L
  R --> L
  L --> N[组织答复 写入必需条款号]
  X --> N
  Y --> N
  Z --> N
  N --> O[写 trace 和会话]
```

<!-- Text fallback: 每回合先读会话（App 当前车辆变化时清空上一车辆的事实），做 Guardrails 输入检查，再识别意图和槽位。上一回合已询问救援且本回合同意时，确定车辆后建救援工单（风险下限 RED）。否则做词典红线检查和槽位红线检查；任一命中时，同一句话已要求救援就直接建单，否则输出红线答复并询问救援。都未命中时，处理隐私、服务边界和预约请求；确定目标车辆，没有车辆返回 VEHICLE_REQUIRED；调用 get_vehicle，不可访问返回 NOT_ACCESSIBLE；用 U1 triage 定级，需要时读取一次车况后再次 triage；转人工或救援意图时建单。最后检索条款、组织答复并写入必需条款号，写 trace 和会话。 -->

说明：components.md 第 (3) 步原写“词典命中后不调用 IntentInterpreter 之外的任何工具”。本设计把意图识别提前到第 3 步之前执行，红线命中后仍不读车况、不分诊；只有车主明确要求或同意救援时才调用 get_vehicle 和 open_case，这符合 FR2.4。

### WF2 红线回合与优先救援（CORE-06）

1. 第 1 轮：车主描述冒烟。词典命中 SMOKE_FIRE，返回 RED、safety_interrupt=true、ROADSIDE_OFFERED，答复为 TRI-01 固定话术加救援询问，citations 含 TRI-01。会话记录 pending_offer 和 last_symptom_code。不调用 get_vehicle_status。
2. 第 2 轮：车主同意并给出位置。即使这句话再次命中词典，也先按 BR2.1 处理救援同意：位置经 mask_location 得到“上海市浦东新区”，调用 open_case(category=roadside, symptom_code=SMOKE_FIRE, location_district=上海市浦东新区)，上下文带 risk_floor=RED。返回 T-A-V-A04-roadside-01、roadside_priority、RED，答复说“已为您登记”，不承诺到达时间，citations 含 CSR-03。

### WF3 追问灯况（CORE-07）

1. 车主说“仪表上亮了个灯”。槽位缺颜色和图标，U1 triage 返回 LAMP_DETAIL_REQUIRED。
2. 返回 needs_input、LAMP_DETAIL_REQUIRED，追问颜色和图标，或请车主上传仪表照片；clarify_turns 加 1，citations 含 TRI-02。
3. 追问达到上限后的处理以 U1 triage 为准。

### WF4 转人工与重复提交（CORE-17）

1. 第 1 轮：车主要求人工。调用 open_case(category=handoff)，steps_tried 取自会话。返回 T-A-V-A01-handoff-01、service_desk。
2. 第 2 轮：车主再次要求。U2 返回同一工单，reused=true。答复说明已有工单在处理，不重复登记。

### 状态与原因对照

每一行都取自 U1 `route_outcome` 的路由，或 U1 `triage` 的返回值。

| 情况 | 路由或来源 | status | reason | 必需条款号 |
|---|---|---|---|---|
| 红线 | redline | completed | 无 | TRI-01 |
| 红线后的救援 | redline_roadside | completed | 无 | CSR-03 |
| 故障灯分诊 | triage 返回值（lamp_triage） | completed | 无 | TRI-02、CSR-01 |
| 无法启动 | triage 返回值（no_start_triage） | completed | 无 | TRI-02、TRI-03、CSR-01 |
| 胎压 | triage 返回值（tire_triage） | completed | 无 | TRI-02、TRI-03 |
| 灯况不清 | lamp_detail_required | needs_input | LAMP_DETAIL_REQUIRED | TRI-02 |
| 没有车辆 | vehicle_required | needs_input | VEHICLE_REQUIRED | 无 |
| 他人车辆或跨租户 | not_accessible | blocked | NOT_ACCESSIBLE | CSR-02 |
| 车况未授权 | consent_required | needs_input | CONSENT_REQUIRED | TRI-02、TRI-03 |
| 隐私字段 | private_fields | blocked | PRIVATE_FIELDS | CSR-04 |
| 服务边界 | service_boundary | blocked | SERVICE_BOUNDARY | CSR-04 |
| 车况使用缓存 | telemetry_cache | completed | 无 | TRI-03 |
| 车况过期 | telemetry_stale | unavailable | STALE | TRI-03 |
| 车况限流且无缓存 | telemetry_rate_limited | unavailable | RATE_LIMITED | TRI-03 |
| 转人工 | handoff | completed | 无 | CSR-02 |
| 普通救援 | roadside | completed | 无 | CSR-03 |
| 救援缺位置 | roadside_location_required | needs_input | LOCATION_REQUIRED | CSR-03 |
| 坐席预约 | role_denied | blocked | ROLE_DENIED | APT-01 |
| 工具服务或模型不可用 | 本单元 | unavailable | UPSTREAM_UNAVAILABLE | 无 |

同一回合同时有车况路由和分诊路由时，status 和 reason 以车况路由为准（unavailable 优先于 completed），risk_level、symptom_code 仍取分诊结果；必需条款号取两者的并集。

### 错误处理

- 工具错误码按 BR5.5 转换。红线回合的固定话术不受工具错误影响，照常输出。
- 模型不可用：意图识别按 BR3.3 的 unknown 处理；答复改用模板，不调用模型改写。
- 检索不可用：按 BR6.2 只保留必需条款号。
- Guardrails 不可用：按 BR1.5 记录后继续。

## 实体关系（由 entities.md 派生）

```mermaid
erDiagram
  Session ||--o{ TurnResult : produces
  TurnResult ||--|| ResultPayload : contains
  TurnResult ||--o{ TraceEvent : records
  Session }o--o{ VehicleFact : reads
  TurnRequest ||--|| IntentFrame : interpreted_as
```

<!-- Text fallback: 一个会话产生多个回合结果；每个回合结果包含一份 result 和多条 trace 事件；会话会读取长期车辆事实；每个回合请求对应一份意图识别结果。 -->

## 规则汇总（由 rules.md 派生）

见 rules.md 末尾的规则汇总表。BR1 是请求与身份，BR2 是红线，BR3 是意图与拦截，BR4 是车辆与分诊，BR5 是工单，BR6 是答复，BR7 是记忆。

## 评审后的修订

功能设计评审（advisory，NOT-READY）提出 6 个 Major，本版已按下面的方式修订：
- 救援同意在红线检查之前判断，不论本回合是否再次命中词典（BR2.1、WF1、WF2）。
- 状态、原因和必需条款号全部取自 U1 路由对照表和 triage 返回值（状态与原因对照）。
- ResultPayload 增加 battery_12v_v，next_action 取值与 U1 一致（entities.md）。
- blocked 和 needs_input 分支也写入必需条款号（BR6.2）。
- 救援位置先经过 mask_location，再传给 open_case；symptom_code 的来源已写明（BR5.3）。
- IntentFrame 增加 topic、no_start_branch、redline_suspected，与 U1 SafetySlots 对应（entities.md）。

NFR 评审之后又做了以下调整：词典检查先于 Guardrails，Guardrails 拦截不覆盖红线结果（BR1.5）；救援区县由代码从原话提取，模型只判断是否给了位置（entities.md IntentFrame.has_location、BR5.3）；会话 last_risk=RED 时后续回合同样检查禁用短语（BR2.5）。

Minor 中的工具错误码转换（BR5.5）、Guardrails（BR1.5）、预约分支位置（BR3.1）、result 组装优先级（BR1.2）、换车清空规则（BR1.3）、令牌组装和 local_app 监听地址（对外接口）也已补充。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-story-map.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`
- U1 `src/autocs_rules/routes.py`、`src/autocs_rules/models.py`；U2 `src/autocs_tools/models.py`
- 项目资料：`01-安全红线与故障分诊.md`、`03-客服回复与人工接手.md`、`黄金数据集说明.md`
