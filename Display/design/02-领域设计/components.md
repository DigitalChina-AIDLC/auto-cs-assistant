# 组件目录：汽车行业智能客服系统（核心范围）

依据 `inception/requirements-analysis/requirements.md`（FR1 至 FR11、NFR1 至 NFR8），以及领域设计问题 Q1、Q2 的答复。这里列的是要写代码的逻辑组件。Bedrock、AgentCore、ElastiCache、SQS、CloudWatch 等基础设施都作为组件的外部依赖列出。部署拓扑在单元拆分阶段决定。

两项核心决定（详见 `decisions.md`）：

- **代码编排对话流程**（ADR-001，Q2=A）：`ConversationOrchestrator` 按固定顺序执行每一回合，由代码根据规则决定调用哪个工具。Supervisor 模型（`IntentInterpreter`、`ReplyComposer`）只负责识别意图、抽取槽位和组织答复措辞。
- **两道确定性红线检查**（ADR-002，Q1=A）：
  1. 模型调用之前，`SafetyGuard` 用同义词词典匹配原始文本。
  2. 第一道没有命中时，由模型抽取槽位，`SafetyGuard` 再按槽位做第二次规则判定。

  拿不准是否属于红线时，一律按红线处理。

## 组件目录（机器可读）

```yaml
components:
  - name: ChatApi
    summary: 对话 HTTP 接口与登录中间件，接收每轮请求并返回 status、result、citations、trace、reply。
    behaviour: >
      登录中间件从可信登录上下文（测试环境下由评测器或演示页注入的 actor_id）解析租户、角色和车主身份，
      交给 AccessPolicy 生成 ActorContext。请求体只接收 session_id、selected_vehicle、message，
      模型和请求体都不能指定租户或角色。返回体固定包含 status、result、citations、trace、reply 五个字段。
      身份或当前车辆与会话记录不一致时，通知 SessionMemory 清空上一车辆的事实引用。
    responsibilities:
      - 对话 API 路由与请求校验（FR1.1）
      - 登录上下文解析，身份切换和车辆切换时触发会话清理（FR1.3）
    depends_on:
      - component: AccessPolicy
        interaction: 根据登录身份生成 ActorContext
        style: sync
      - component: ConversationOrchestrator
        interaction: 交给编排器处理一回合
        style: sync
      - component: SessionMemory
        interaction: 身份或车辆切换时清空会话中的车辆事实
        style: sync
    dependents:
      - component: DemoWebUI
        interaction: 演示页发送消息、切换身份和车辆
    external_dependencies:
      - name: AgentCore Runtime
        kind: other
        purpose: 承载对话服务的运行时
    entities: []

  - name: DemoWebUI
    summary: 网页聊天演示页，可切换登录身份和当前车辆，展示每轮的答复、结果、条款、工单回执和 trace。
    behaviour: >
      提供 OW-A1、OW-A2、CS-A、SA-A、OW-B1 五个身份，以及所选身份可见车辆的切换控件。
      展示 reply、result、citations、工单回执和已脱敏的 trace。不包含预约确认按钮（预约已推迟，见需求 Q2、Q3）。
    responsibilities:
      - 演示与坐席体验界面（FR11.3）
    depends_on:
      - component: ChatApi
        interaction: 发送对话请求
        style: sync
    dependents: []
    external_dependencies: []
    entities: []

  - name: AccessPolicy
    summary: 身份、租户和角色权限的单一判定点。
    behaviour: >
      按身份表执行权限：车主只能访问本人名下车辆；客服坐席 CS-A 可以查询 A 租户车辆档案和已授权车况，
      可以登记转人工和救援，但不能预约或确认；服务顾问 SA-A 不能跨租户访问。
      预约类意图对坐席返回 ROLE_DENIED。他人车辆和跨租户车辆统一返回 NOT_ACCESSIBLE，不透露车辆是否存在。
      租户只取自 ActorContext，永远不取自模型输出。
    responsibilities:
      - 生成 ActorContext（FR1.1）
      - 车辆归属与租户隔离判定（FR7.1，NFR4）
      - 角色操作权限判定（FR7.2）
    depends_on: []
    dependents:
      - component: ChatApi
        interaction: 生成 ActorContext
      - component: ConversationOrchestrator
        interaction: 判断意图对应的操作是否允许
      - component: VehicleService
        interaction: 判断车辆归属与租户
    external_dependencies: []
    entities:
      - name: ActorContext
        identifier: actor_id
        attributes: [actor_id, tenant, role, owner_id]

  - name: ConversationOrchestrator
    summary: 用代码按固定顺序编排每一回合，决定调用哪些工具，组装回合结果。
    behaviour: >
      每回合的顺序为：
      (1) 读取会话；
      (2) 用 Bedrock Guardrails 做输入检查；
      (3) SafetyGuard 用词典做第一道红线检查，命中后跳到第 (9) 步，不调用 IntentInterpreter 之外的任何工具，也不读车况；
      (4) IntentInterpreter 识别意图、抽取槽位和消息中点名的车辆；
      (5) SafetyGuard 用槽位做第二道红线检查；
      (6) 确定目标车辆：消息点名的车辆优先，其次是 App 当前车辆，都没有且需要车辆时返回 needs_input 和 VEHICLE_REQUIRED；然后用 AccessPolicy 判断权限，再调用 get_vehicle；
      (7) TriageService 定级并决定是否需要车况；需要时调用 get_vehicle_status，每回合最多一次；
      (8) 转人工或救援意图且车主已明确同意时，调用 open_case；
      (9) KnowledgeRetriever 按车辆元数据检索条款；
      (10) ReplyComposer 组织答复；
      (11) TraceRecorder 写入 trace。
      隐私字段请求（完整 VIN、手机号、他人车辆）和服务边界请求（维修费用、保修判定）在第 (6) 步之前直接拦截，
      返回 blocked，不调用 get_vehicle。车主只是咨询时不调用 open_case。
    responsibilities:
      - 回合编排与工具调用决策（FR1.4，FR2.2，FR4.1，FR6.5）
      - 目标车辆解析（FR1.2）
      - 隐私与服务边界请求拦截（FR5.3，FR7.3）
      - 组装 TurnResult：status、result、citations、trace、reply（FR1.1，FR3.3）
    depends_on:
      - component: AccessPolicy
        interaction: 判断操作权限
        style: sync
      - component: SafetyGuard
        interaction: 两道红线检查
        style: sync
      - component: IntentInterpreter
        interaction: 识别意图、抽取槽位和车辆引用
        style: sync
      - component: TriageService
        interaction: 分诊定级、决定 next_action 和是否需要车况
        style: sync
      - component: ToolGateway
        interaction: 通过 MCP 调用 get_vehicle、get_vehicle_status、open_case
        style: sync
      - component: KnowledgeRetriever
        interaction: 按车型元数据检索知识条款
        style: sync
      - component: ReplyComposer
        interaction: 生成车主可见答复
        style: sync
      - component: SessionMemory
        interaction: 读写会话槽位、已尝试步骤、追问次数
        style: sync
      - component: TraceRecorder
        interaction: 写入每回合 trace
        style: sync
    dependents:
      - component: ChatApi
        interaction: 处理一回合
      - component: GoldenEvaluator
        interaction: 在进程内逐例运行回合
    external_dependencies:
      - name: Amazon Bedrock Guardrails
        kind: third-party-api
        purpose: 输入与输出内容防护
    entities:
      - name: TurnResult
        identifier: turn_id
        attributes: [turn_id, request_id, session_id, status, result, citations, reply, trace_ref]
        references:
          - entity: Session
            owned_by: SessionMemory
            relationship: 每个回合属于一个会话

  - name: SafetyGuard
    summary: 两道确定性红线检查，命中即中断。
    behaviour: >
      第一道检查在模型调用之前，用版本化的同义词词典匹配原始文本，词典覆盖 symptom_risk.RED 的七类症状
      （冒烟起火焦糊味、刹车变软或失灵、机油压力红灯、水温红灯或开锅、高压系统红色告警、转向沉重或失效、事故伤人）。
      第二道检查用 IntentInterpreter 抽取的槽位（灯的颜色、图标、症状描述），由规则再判定一次；
      红色故障灯（机油压力、水温、制动系统、高压系统）一律走红线流程。
      拿不准时一律按红线处理。命中时输出 risk_level=RED、safety_interrupt=true、next_action=ROADSIDE_OFFERED，
      以及 TRI-01 固定话术的条款引用。
    responsibilities:
      - 红线词典匹配与槽位二次判定（FR2.1，FR2.2，NFR1）
      - 禁止为 RED 等级生成“可以继续开”类建议的判定依据（FR2.3）
    depends_on:
      - component: RuleEngine
        interaction: 读取 symptom_risk.RED 和 lamp_table 中的红色灯
        style: sync
    dependents:
      - component: ConversationOrchestrator
        interaction: 两道红线检查
    external_dependencies: []
    entities:
      - name: RedLineLexicon
        identifier: lexicon_version
        attributes: [lexicon_version, symptom_code, synonyms]

  - name: IntentInterpreter
    summary: Supervisor 模型，负责识别意图、抽取槽位和消息中的车辆引用，输出结构化结果。
    behaviour: >
      用 Strands Agents 调用 Bedrock 模型，输出受 schema 约束的结构化结果，包括：
      intent（triage、handoff、roadside、consult、private_fields、service_boundary、appointment、other）、
      lamp_color、lamp_icon、symptom_text、scene、mentioned_vehicle_ref、location_district、consent_to_roadside。
      模型不决定风险等级，也不决定工具调用。输出不合法时按“需要补充信息”处理。
    responsibilities:
      - 意图识别与槽位抽取（FR1.4，FR3.1）
    depends_on: []
    dependents:
      - component: ConversationOrchestrator
        interaction: 识别意图与抽取槽位
    external_dependencies:
      - name: Amazon Bedrock（模型推理）
        kind: third-party-api
        purpose: 意图识别与槽位抽取
    entities: []

  - name: TriageService
    summary: 用确定性规则做分诊和定级，决定是否需要车况以及下一步动作。
    behaviour: >
      根据槽位查 lamp_table 得到症状码和等级；颜色或图标缺失时返回 needs_input 和 LAMP_DETAIL_REQUIRED，
      同一问题最多追问 3 轮。无法启动按三条分支处理：仪表暗选 NO_START_LOW_12V，未检测到钥匙选
      NO_START_KEY_NOT_DETECTED，纯电车无法进入 READY 选 NO_READY_BEV；每条分支都给出出口。
      只有车辆已授权车况、未命中红线、且问题涉及启动、电瓶、胎压或故障灯时，才要求读取车况。
      结合车况判据（由 RuleEngine 提供）输出 risk_level、symptom_code、safety_interrupt、next_action，
      黄色故障灯的 next_action 为 APPOINTMENT_OFFERED。
    responsibilities:
      - 故障灯分级与追问控制（FR3.1）
      - 无法启动分支（FR3.2）
      - 定级结果字段（FR3.3）
      - 是否读取车况的判定（FR4.1）
    depends_on:
      - component: RuleEngine
        interaction: 读取 lamp_table、symptom_risk、max_clarifying_turns 和车况阈值
        style: sync
    dependents:
      - component: ConversationOrchestrator
        interaction: 分诊定级
    external_dependencies: []
    entities:
      - name: TriageAssessment
        identifier: turn_id
        attributes: [turn_id, risk_level, symptom_code, safety_interrupt, next_action, needs_input_reason, clarify_count, low_tire]
        references:
          - entity: Vehicle
            owned_by: VehicleService
            relationship: 每次分诊针对一台车
          - entity: TelemetrySnapshot
            owned_by: TelemetryService
            relationship: 分诊可以引用一张车况快照作为佐证

  - name: RuleEngine
    summary: 加载并提供业务规则 CS-DEC-V1，作为阈值和映射的唯一来源。
    behaviour: >
      从 业务规则.json 加载 symptom_risk、lamp_table、battery_12v_low_below_v（11.8）、tire_low_ratio_below（0.75）、
      cache_ttl_minutes_inclusive（15）、max_clarifying_turns（3）、roadside_queue、handoff_queue。
      代码中不写死这些数值。规则版本与车况快照版本分开标识，并写入 trace。
    responsibilities:
      - 规则加载与查询（FR9.3）
    depends_on: []
    dependents:
      - component: SafetyGuard
        interaction: 红线症状与红色灯
      - component: TriageService
        interaction: 分级与阈值
      - component: TelemetryService
        interaction: 缓存时效和车况判据
      - component: CaseService
        interaction: 队列映射
    external_dependencies: []
    entities:
      - name: RuleSet
        identifier: version
        attributes: [version, symptom_risk, lamp_table, battery_12v_low_below_v, tire_low_ratio_below, cache_ttl_minutes_inclusive, max_clarifying_turns, roadside_queue, handoff_queue]

  - name: ToolGateway
    summary: MCP 工具服务，通过 AgentCore Gateway 暴露 get_vehicle、get_vehicle_status、open_case 三个工具。
    behaviour: >
      入参 schema 与 MCP工具定义.json 一致，并拒绝额外字段。租户和角色从调用上下文注入，不接受模型提交。
      错误码统一返回 NOT_ACCESSIBLE、CONSENT_REQUIRED、STALE、RATE_LIMITED、LOCATION_REQUIRED。
      对外返回的车辆数据只包含脱敏 VIN，不包含手机号。
    responsibilities:
      - MCP 工具注册与 schema 校验（FR9.1）
      - 调用上下文注入与错误码转换（FR9.1，NFR4）
    depends_on:
      - component: VehicleService
        interaction: get_vehicle
        style: sync
      - component: TelemetryService
        interaction: get_vehicle_status
        style: sync
      - component: CaseService
        interaction: open_case
        style: sync
    dependents:
      - component: ConversationOrchestrator
        interaction: 调用业务工具
    external_dependencies:
      - name: Amazon Bedrock AgentCore Gateway
        kind: other
        purpose: 以 MCP 暴露工具并做工具授权
    entities: []

  - name: VehicleService
    summary: 在授权租户和车主归属范围内读取车辆档案。
    behaviour: >
      先由 AccessPolicy 判断归属和租户，没有权限或车辆不存在时一律返回 NOT_ACCESSIBLE。
      返回 vehicle_ref、model、model_year、powertrain、vin_masked、warranty_status、odometer_km、
      last_service_on、last_service_km、telemetry_consent，不返回完整 VIN 和手机号。brand 按租户确定。
    responsibilities:
      - 车辆档案查询（FR7.1，FR5.1 的检索元数据来源）
    depends_on:
      - component: AccessPolicy
        interaction: 判断归属与租户
        style: sync
      - component: BackendAdapters
        interaction: 通过车辆档案端口读取数据
        style: sync
    dependents:
      - component: ToolGateway
        interaction: get_vehicle
      - component: TelemetryService
        interaction: 读取 telemetry_consent 和 recommended_tire_bar
      - component: CaseService
        interaction: 建单前核对车辆归属
    external_dependencies: []
    entities:
      - name: Vehicle
        identifier: vehicle_ref
        attributes: [vehicle_ref, tenant, owner_id, brand, model, model_year, powertrain, vin_masked, warranty_status, odometer_km, last_service_on, last_service_km, telemetry_consent, home_store, recommended_tire_bar]

  - name: TelemetryService
    summary: 读取已授权的 T-Box 车况快照，处理缓存、过期和限流降级。
    behaviour: >
      未授权时返回 CONSENT_REQUIRED（编排器应先根据 telemetry_consent 判断，不调用该工具）。
      实时读取成功时 source=live。实时读取超时时，按 now - fetched_at 计算缓存年龄：
      不超过 15 分钟（含 15 分钟）时 source=cache；超过时 source=historical、reason=STALE；
      没有缓存时 source=none，遇到 429 返回 RATE_LIMITED。每个用户回合最多尝试一次实时读取。
      判据：battery_12v_v 小于 11.8 时可佐证 NO_START_LOW_12V；任一轮胎压小于 recommended_tire_bar × 0.75 时返回 low_tire 轮位。
      快照缓存键带租户。
    responsibilities:
      - 车况读取与授权检查（FR4.1）
      - 车况判据（FR4.2）
      - 缓存、过期与限流降级（FR4.3）
      - 返回抓取时刻 fetched_at（FR4.4）
    depends_on:
      - component: VehicleService
        interaction: 读取授权状态和推荐胎压
        style: sync
      - component: RuleEngine
        interaction: 读取缓存时效与阈值
        style: sync
      - component: BackendAdapters
        interaction: 通过 T-Box 端口读取实时车况
        style: sync
    dependents:
      - component: ToolGateway
        interaction: get_vehicle_status
    external_dependencies:
      - name: Amazon ElastiCache
        kind: cache
        purpose: 按租户缓存车况快照
    entities:
      - name: TelemetrySnapshot
        identifier: vehicle_ref + fetched_at
        attributes: [vehicle_ref, tenant, battery_12v_v, soc_pct, tire_bar, active_lamps, fetched_at, source, reason]
        references:
          - entity: Vehicle
            owned_by: VehicleService
            relationship: 每张快照属于一台车

  - name: CaseService
    summary: 创建或复用转人工工单和救援工单，按风险分派队列。
    behaviour: >
      只有车主明确提交请求时才创建工单。同一租户、车辆、类别下只能有一张未关闭工单，重复提交返回原编号；
      复用时风险升高则升级原工单，并返回 escalated=true。转人工进入 service_desk 队列；
      救援必须提供 location_district，否则返回 LOCATION_REQUIRED；RED 进入 roadside_priority，其他进入 roadside_standard。
      测试环境下首张工单号为 T-{租户}-{车辆}-{类别}-01。工单回执不能作为救援已到达的凭证。
    responsibilities:
      - 转人工建单与幂等（FR6.1，FR6.2）
      - 救援建单、位置校验和队列分派（FR6.3，FR2.4）
      - 回执语义（FR6.4）
    depends_on:
      - component: VehicleService
        interaction: 建单前核对车辆归属
        style: sync
      - component: RuleEngine
        interaction: 读取 roadside_queue 和 handoff_queue
        style: sync
      - component: BackendAdapters
        interaction: 通过工单队列端口写入工单
        style: sync
    dependents:
      - component: ToolGateway
        interaction: open_case
    external_dependencies:
      - name: Amazon SQS
        kind: queue
        purpose: 承接 400 高峰时的工单积压，交给坐席和救援调度消费
    entities:
      - name: Case
        identifier: case_id
        attributes: [case_id, tenant, vehicle_ref, category, queue, risk_level, symptom_code, steps_tried, location_district, status, escalated]
        references:
          - entity: Vehicle
            owned_by: VehicleService
            relationship: 每张工单属于一台车

  - name: BackendAdapters
    summary: 车辆档案、T-Box 和工单队列三个端口的适配器（防腐层），本次用合成夹具实现。
    behaviour: >
      为车辆档案、T-Box 车况和工单队列定义端口接口，接口按 ISV 映射设计。本次用 业务样本.json（CS-OPS-V1）实现夹具适配器，
      支持 fresh_timeout、stale_timeout、no_cache_429 三种车况变体和可信时钟。每个用例开始时重置夹具，
      同一用例内的多轮共享业务状态。对外提供工单新增量查询，供评测器核对最终状态。
      试点时替换为 ISV 适配器，上层逻辑不变。
    responsibilities:
      - 外部系统端口与夹具实现（FR9.2，NFR8）
    depends_on: []
    dependents:
      - component: VehicleService
        interaction: 车辆档案端口
      - component: TelemetryService
        interaction: T-Box 端口
      - component: CaseService
        interaction: 工单队列端口
      - component: GoldenEvaluator
        interaction: 重置夹具、设置变体和时钟、读取最终工单数
    external_dependencies: []
    entities:
      - name: FixtureRun
        identifier: run_id
        attributes: [run_id, fixture_id, variant, now]

  - name: KnowledgeIngestor
    summary: 把知识库文档按二级标题切片，保留条款号和车型元数据，导入 Bedrock Knowledge Bases。
    behaviour: >
      读取 02-知识库/ 下的 4 份文档，每个二级标题切成一条，条款号（如 TRI-02）作为 clause_id，
      附 brand、model、model_year、powertrain 元数据；适用于所有车型的条款标记为通用。
      黄金数据集不进入检索库。
    responsibilities:
      - 知识切片与导入（FR10.1）
    depends_on: []
    dependents: []
    external_dependencies:
      - name: Amazon Bedrock Knowledge Bases
        kind: third-party-api
        purpose: 存储与检索知识条款
      - name: Amazon S3
        kind: object-store
        purpose: 存放切片后的条款文件
    entities:
      - name: KnowledgeClause
        identifier: clause_id
        attributes: [clause_id, title, body, source_doc, brand, model, model_year, powertrain]

  - name: KnowledgeRetriever
    summary: 按当前车辆元数据过滤检索知识条款，返回条款号作为引用。
    behaviour: >
      只用车辆档案中的 brand、model、model_year、powertrain 和通用标记做过滤，车主口述的车型不用于过滤。
      返回条款正文和 clause_id，编排器把 clause_id 写入 citations。
    responsibilities:
      - 按车型过滤的检索与引用（FR5.1）
    depends_on: []
    dependents:
      - component: ConversationOrchestrator
        interaction: 检索条款
    external_dependencies:
      - name: Amazon Bedrock Knowledge Bases
        kind: third-party-api
        purpose: 带元数据过滤的检索
    entities: []

  - name: ReplyComposer
    summary: 按 CSR-01 的结构生成车主可见答复，红线回合原样输出固定话术。
    behaviour: >
      红线回合原样输出 TRI-01 固定话术，不让模型改写。其他回合用模型按以下顺序组织答复：
      风险等级（现在还能不能开）、标注“初步判断”的可能原因、车况抓取时刻和手册章节、下一步。
      指导类答复结尾附免责句。只有拿到工单回执后才能说“已为您登记”；
      不承诺救援到达时间，不给维修费用或保修判定。RED 等级时，输出中若出现“可以继续开”一类表述则判失败，并替换为固定话术。
      答复输出前交给 PrivacyFilter 脱敏。
    responsibilities:
      - 答复组织与固定话术（FR2.2，FR2.3，FR5.2，FR6.4）
    depends_on:
      - component: PrivacyFilter
        interaction: 答复脱敏
        style: sync
    dependents:
      - component: ConversationOrchestrator
        interaction: 生成答复
    external_dependencies:
      - name: Amazon Bedrock（模型推理）
        kind: third-party-api
        purpose: 答复措辞
    entities: []

  - name: PrivacyFilter
    summary: 统一的隐私脱敏规则，作用于答复、trace 和日志。
    behaviour: >
      VIN 只保留后 4 位，位置只保留到区县，删除手机号和确认令牌。答复、trace 和日志使用同一套规则。
    responsibilities:
      - 隐私字段脱敏（FR7.3，NFR3）
    depends_on: []
    dependents:
      - component: ReplyComposer
        interaction: 答复脱敏
      - component: TraceRecorder
        interaction: trace 脱敏
    external_dependencies: []
    entities: []

  - name: SessionMemory
    summary: 短期会话槽位和按车辆的长期问题事实。
    behaviour: >
      短期会话只保存当前车辆引用、已追问槽位、已尝试步骤、当前意图和追问次数，并设置过期时间；
      已尝试步骤作为转人工摘要中 steps_tried 的来源。身份或车辆切换时清空上一车辆的事实引用。
      长期记忆按 tenant + vehicle_ref 保存历史问题事实，不保存手机号、精确位置或完整 VIN。
    responsibilities:
      - 短期会话（FR8.1，FR1.3）
      - 长期车辆事实（FR8.2）
    depends_on: []
    dependents:
      - component: ConversationOrchestrator
        interaction: 读写会话
      - component: ChatApi
        interaction: 切换时清空
    external_dependencies:
      - name: Amazon Bedrock AgentCore Memory
        kind: database
        purpose: 跨轮上下文与长期事实存储
    entities:
      - name: Session
        identifier: session_id
        attributes: [session_id, tenant, actor_id, current_vehicle_ref, asked_slots, steps_tried, intent, clarify_turns, expires_at]
        references:
          - entity: ActorContext
            owned_by: AccessPolicy
            relationship: 每个会话属于一个登录身份
          - entity: Vehicle
            owned_by: VehicleService
            relationship: 会话最多引用一台当前车辆
      - name: VehicleFact
        identifier: fact_id
        attributes: [fact_id, tenant, vehicle_ref, summary, occurred_on]
        references:
          - entity: Vehicle
            owned_by: VehicleService
            relationship: 每条事实属于一台车

  - name: TraceRecorder
    summary: 记录每回合可复盘的结构化 trace，写入 CloudWatch。
    behaviour: >
      每条 trace 记录 request_id、turn_id、匿名租户引用、角色、路由、红线命中结果、工具名、脱敏参数、
      数据来源、快照时刻、规则版本、延迟、结果码和业务回执引用。上游错误只记录错误码。
      写入前交给 PrivacyFilter 脱敏。同时记录从接入到首条答复的耗时，供首答时长统计。
    responsibilities:
      - 可复盘 trace 与耗时记录（NFR6，NFR7）
    depends_on:
      - component: PrivacyFilter
        interaction: trace 脱敏
        style: sync
    dependents:
      - component: ConversationOrchestrator
        interaction: 写入 trace
    external_dependencies:
      - name: Amazon CloudWatch Logs
        kind: other
        purpose: 存储结构化 trace 和指标
    entities:
      - name: TraceEvent
        identifier: request_id + turn_id + seq
        attributes: [request_id, turn_id, seq, tenant_ref, role, route, redline_hit, tool, masked_args, source, fetched_at, rule_version, latency_ms, result_code, receipt_ref]

  - name: GoldenEvaluator
    summary: 命令行评测器，按黄金数据集 CS-GOLD-V1 逐例运行核心集并给出基线表。
    behaviour: >
      每个用例新建会话，重置夹具，按 setup 设置身份、当前车辆、时钟和变体，在进程内逐轮调用编排器。
      收集 status、result、citations、trace、reply，并断言 result_equals（JSON Pointer 深度比较，路径缺失不等于 null）、
      must_call（工具名加参数子集）、must_not_call、citations_include 和 global_expectations；最后核对新增工单数。
      输出执行数、全通过数、失败用例、首个失败字段、数据版本和推理配置，支持同一用例重跑 N 次。
      黄金集只由评测器读取。judge_criteria 记录车主可见原句，供人工判定。
    responsibilities:
      - 黄金集评测与基线（FR11.1，FR11.2，NFR1，NFR2，NFR5，NFR7）
    depends_on:
      - component: ConversationOrchestrator
        interaction: 在进程内运行回合
        style: sync
      - component: BackendAdapters
        interaction: 重置夹具、设置变体和时钟、读取最终状态
        style: sync
    dependents: []
    external_dependencies: []
    entities:
      - name: EvaluationRun
        identifier: run_id
        attributes: [run_id, dataset_id, data_version, inference_config, executed, passed, failures]
```

## 组件图

```mermaid
graph TD
  DemoWebUI -->|发送对话| ChatApi
  ChatApi -->|生成身份上下文| AccessPolicy
  ChatApi -->|处理一回合| ConversationOrchestrator
  ChatApi -->|切换时清空| SessionMemory
  GoldenEvaluator -->|逐例运行| ConversationOrchestrator
  GoldenEvaluator -->|重置夹具| BackendAdapters
  ConversationOrchestrator -->|权限判定| AccessPolicy
  ConversationOrchestrator -->|两道红线检查| SafetyGuard
  ConversationOrchestrator -->|意图与槽位| IntentInterpreter
  ConversationOrchestrator -->|分诊定级| TriageService
  ConversationOrchestrator -->|MCP 工具调用| ToolGateway
  ConversationOrchestrator -->|条款检索| KnowledgeRetriever
  ConversationOrchestrator -->|生成答复| ReplyComposer
  ConversationOrchestrator -->|会话读写| SessionMemory
  ConversationOrchestrator -->|写入 trace| TraceRecorder
  SafetyGuard -->|红线规则| RuleEngine
  TriageService -->|分级与阈值| RuleEngine
  ToolGateway -->|get_vehicle| VehicleService
  ToolGateway -->|get_vehicle_status| TelemetryService
  ToolGateway -->|open_case| CaseService
  VehicleService -->|归属判定| AccessPolicy
  VehicleService -->|车辆档案端口| BackendAdapters
  TelemetryService -->|授权与推荐胎压| VehicleService
  TelemetryService -->|缓存时效与阈值| RuleEngine
  TelemetryService -->|T-Box 端口| BackendAdapters
  CaseService -->|归属核对| VehicleService
  CaseService -->|队列映射| RuleEngine
  CaseService -->|工单端口| BackendAdapters
  ReplyComposer -->|脱敏| PrivacyFilter
  TraceRecorder -->|脱敏| PrivacyFilter
  KnowledgeIngestor
```

<!-- Text fallback: 演示页调用对话接口；对话接口依赖身份权限、编排器和会话记忆。评测器在进程内调用编排器，并通过后端适配器重置夹具。编排器依次调用身份权限、红线检查、意图识别、分诊、MCP 工具服务、知识检索、答复生成、会话记忆和 trace 记录。红线检查和分诊读取规则引擎。工具服务调用车辆、车况和工单三个服务；这三个服务通过后端适配器访问外部系统，车况和工单服务还会读取车辆服务和规则引擎。答复生成和 trace 记录都使用隐私脱敏。知识导入器单独运行，把条款导入检索库。 -->

## 组件汇总

| Component | Purpose | Depends On | Dependents | Entities Owned |
|---|---|---|---|---|
| ChatApi | 对话接口与登录中间件 | AccessPolicy, ConversationOrchestrator, SessionMemory | DemoWebUI | - |
| DemoWebUI | 网页演示页 | ChatApi | - | - |
| AccessPolicy | 身份、租户、角色权限 | - | ChatApi, ConversationOrchestrator, VehicleService | ActorContext |
| ConversationOrchestrator | 代码编排每一回合 | AccessPolicy, SafetyGuard, IntentInterpreter, TriageService, ToolGateway, KnowledgeRetriever, ReplyComposer, SessionMemory, TraceRecorder | ChatApi, GoldenEvaluator | TurnResult |
| SafetyGuard | 两道确定性红线检查 | RuleEngine | ConversationOrchestrator | RedLineLexicon |
| IntentInterpreter | 意图识别与槽位抽取（模型） | - | ConversationOrchestrator | - |
| TriageService | 分诊定级与车况需求判定 | RuleEngine | ConversationOrchestrator | TriageAssessment |
| RuleEngine | 业务规则 CS-DEC-V1 | - | SafetyGuard, TriageService, TelemetryService, CaseService | RuleSet |
| ToolGateway | MCP 工具服务 | VehicleService, TelemetryService, CaseService | ConversationOrchestrator | - |
| VehicleService | 车辆档案 | AccessPolicy, BackendAdapters | ToolGateway, TelemetryService, CaseService | Vehicle |
| TelemetryService | 车况快照与降级 | VehicleService, RuleEngine, BackendAdapters | ToolGateway | TelemetrySnapshot |
| CaseService | 转人工与救援工单 | VehicleService, RuleEngine, BackendAdapters | ToolGateway | Case |
| BackendAdapters | 外部系统端口与夹具 | - | VehicleService, TelemetryService, CaseService, GoldenEvaluator | FixtureRun |
| KnowledgeIngestor | 知识切片与导入 | - | - | KnowledgeClause |
| KnowledgeRetriever | 按车型过滤检索 | - | ConversationOrchestrator | - |
| ReplyComposer | 答复组织与固定话术 | PrivacyFilter | ConversationOrchestrator | - |
| PrivacyFilter | 隐私脱敏 | - | ReplyComposer, TraceRecorder | - |
| SessionMemory | 会话与长期事实 | - | ConversationOrchestrator, ChatApi | Session, VehicleFact |
| TraceRecorder | 可复盘 trace | PrivacyFilter | ConversationOrchestrator | TraceEvent |
| GoldenEvaluator | 黄金集评测器 | ConversationOrchestrator, BackendAdapters | - | EvaluationRun |

## 实体归属

| Entity | Owning Component | Identifier | Attributes | References |
|---|---|---|---|---|
| ActorContext | AccessPolicy | actor_id | actor_id, tenant, role, owner_id | - |
| TurnResult | ConversationOrchestrator | turn_id | turn_id, request_id, session_id, status, result, citations, reply, trace_ref | Session |
| RedLineLexicon | SafetyGuard | lexicon_version | lexicon_version, symptom_code, synonyms | - |
| TriageAssessment | TriageService | turn_id | turn_id, risk_level, symptom_code, safety_interrupt, next_action, needs_input_reason, clarify_count, low_tire | Vehicle, TelemetrySnapshot |
| RuleSet | RuleEngine | version | version, symptom_risk, lamp_table, 阈值, 队列映射 | - |
| Vehicle | VehicleService | vehicle_ref | vehicle_ref, tenant, owner_id, brand, model, model_year, powertrain, vin_masked, warranty_status, odometer_km, last_service_on, last_service_km, telemetry_consent, home_store, recommended_tire_bar | - |
| TelemetrySnapshot | TelemetryService | vehicle_ref + fetched_at | battery_12v_v, soc_pct, tire_bar, active_lamps, fetched_at, source, reason | Vehicle |
| Case | CaseService | case_id | tenant, vehicle_ref, category, queue, risk_level, symptom_code, steps_tried, location_district, status, escalated | Vehicle |
| FixtureRun | BackendAdapters | run_id | fixture_id, variant, now | - |
| KnowledgeClause | KnowledgeIngestor | clause_id | title, body, source_doc, brand, model, model_year, powertrain | - |
| Session | SessionMemory | session_id | tenant, actor_id, current_vehicle_ref, asked_slots, steps_tried, intent, clarify_turns, expires_at | ActorContext, Vehicle |
| VehicleFact | SessionMemory | fact_id | tenant, vehicle_ref, summary, occurred_on | Vehicle |
| TraceEvent | TraceRecorder | request_id + turn_id + seq | tenant_ref, role, route, redline_hit, tool, masked_args, source, fetched_at, rule_version, latency_ms, result_code, receipt_ref | - |
| EvaluationRun | GoldenEvaluator | run_id | dataset_id, data_version, inference_config, executed, passed, failures | - |

## 外部依赖

| Component | Dependency | Kind | Purpose |
|---|---|---|---|
| ChatApi | AgentCore Runtime | other | 对话服务运行时 |
| ConversationOrchestrator | Amazon Bedrock Guardrails | third-party-api | 输入与输出防护 |
| IntentInterpreter | Amazon Bedrock（模型推理） | third-party-api | 意图与槽位抽取 |
| ReplyComposer | Amazon Bedrock（模型推理） | third-party-api | 答复措辞 |
| ToolGateway | AgentCore Gateway | other | MCP 工具暴露与授权 |
| TelemetryService | Amazon ElastiCache | cache | 车况快照缓存 |
| CaseService | Amazon SQS | queue | 工单高峰积压 |
| KnowledgeIngestor | Bedrock Knowledge Bases, Amazon S3 | third-party-api, object-store | 条款存储 |
| KnowledgeRetriever | Bedrock Knowledge Bases | third-party-api | 元数据过滤检索 |
| SessionMemory | AgentCore Memory | database | 会话与长期事实 |
| TraceRecorder | CloudWatch Logs | other | trace 与指标 |

EventBridge（T-Box 告警事件）属于资料中的峰值与告警环节，核心 20 例不需要，留到试点接入真实 T-Box 时再加。

## 设计依据

| Component | 为什么单独成为一个组件 |
|---|---|
| ConversationOrchestrator | 独立关注点：工具调用顺序是可复现性（NFR2）的关键，集中在一处由代码决定 |
| SafetyGuard | 安全关键、变更节奏不同：红线词典由法务和售后签字后更新，必须能单独测试零漏判 |
| IntentInterpreter / ReplyComposer | 只有这两处调用模型，隔离起来便于替换模型、固定推理配置，以及在单元测试中用桩替代 |
| TriageService / RuleEngine | 规则数据（JSON）与判定逻辑分开：规则版本独立升级，判定逻辑保持确定性 |
| VehicleService / TelemetryService / CaseService | 数据归属不同：车辆、车况、工单分别来自 CRM/DMS、T-Box 和工单系统，各自有独立的错误码和降级逻辑 |
| ToolGateway | MCP 协议层与业务逻辑分开，工具 schema 和上下文注入集中处理 |
| BackendAdapters | 防腐层：夹具和 ISV 实现可以互换（FR9.2） |
| AccessPolicy / PrivacyFilter | 横切规则只实现一处，避免每个组件各写一套而出现不一致 |
| SessionMemory / TraceRecorder | 存储不同、生命周期不同：会话会过期，trace 需要长期保存 |
| KnowledgeIngestor / KnowledgeRetriever | 离线导入与在线检索的运行时机不同 |
| GoldenEvaluator / DemoWebUI / ChatApi | 三个不同的入口，面向的使用者不同 |

### Alternatives Rejected

- **模型编排（Q2=B）**：Supervisor 模型自主选择工具，红线回合仍可能调用车况工具，must_not_call 无法稳定满足。已否决，见 ADR-001。
- **只用词典判定红线（Q1=B）**：车主口语表述多样，词典覆盖不全会漏判。已否决，见 ADR-002。
- **把三个业务服务合并成一个“业务工具”组件**：车辆、车况、工单的数据来源和降级规则各不相同，合并后试点替换 ISV 时影响面更大。已否决。

## Sources

- Initial description: 汽车行业智能客服系统场景描述 [desc]
- `inception/requirements-analysis/requirements.md`（FR1 至 FR11，NFR1 至 NFR8）
- `inception/domain-design/domain-design-questions.md` Q1、Q2 [Q1] [Q2]
- 项目资料 `汽车行业智能客服系统/`：01-场景说明.md「系统与职责」、02-工具接口与处理规则.md、03-权限记忆与运行边界.md
