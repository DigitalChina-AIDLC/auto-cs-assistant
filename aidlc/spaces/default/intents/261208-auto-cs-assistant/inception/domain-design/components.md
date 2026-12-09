# 组件目录：汽车行业智能客服系统（fde-day1）

本文件依据 `inception/requirements-analysis/requirements.md`（FR1 至 FR7、NFR1 至 NFR7）和本阶段问题文件中的两个决定拆分组件：每个回合由代码掌控流程，模型只做抽取与组织回复 [Q1]；评测脚本走 HTTP API [Q2]。

下面的 YAML 是组件目录的唯一来源，后面的图和表都由它整理而来。数据库、缓存、Bedrock 等是组件的外部依赖，不是组件。部署形态（单体还是多服务）留给 Units Generation 决定。

```yaml
components:
  - name: ChatGateway
    summary: 对外的 HTTP 入口，按回合接收消息并返回 status / result / citations / trace / reply。
    behaviour: >
      登录中间件从服务端会话建立可信上下文（会话由演示登录接口或测试模式的重置接口创建，不从请求头注入身份）：
      tenant、role、actor_id、session_id、当前车辆、当前时间、夹具变体。模型和请求正文都不能改写这些字段。
      响应的 result 顶层固定包含 FR6.1 列出的全部字段，不适用时为 null。
      测试控制接口（重置夹具与会话、读取工单与预约新增量、设置时钟与夹具变体）只在测试模式开关打开时注册，
      默认关闭；关闭时这些路径返回 404。
      第一天没有预约工具，预约新增量由 ChatGateway 固定返回 0，并在响应中标注"第一天无预约写入"；
      预约功能上线后改为读取预约服务的计数。
    responsibilities:
      - 回合 API：校验请求、建立可信上下文、调用回合编排器、序列化响应
      - 测试控制接口：重置夹具与会话、读取工单与预约新增量、注入时钟与夹具变体（仅测试模式）
      - 为网页聊天界面提供静态页面
    depends_on:
      - component: TurnOrchestrator
        interaction: 每个回合交给编排器处理；测试模式下清空会话存储
        style: sync
      - component: VehicleService
        interaction: 测试模式下重置车辆与车况夹具、设置夹具变体
        style: sync
      - component: CaseService
        interaction: 测试模式下重置工单存储、读取工单新增量
        style: sync
    dependents:
      - component: WebChatUI
        interaction: 浏览器发送回合消息
      - component: Evaluator
        interaction: 逐例发送回合消息并调用测试控制接口
    external_dependencies: []
    entities: []

  - name: TurnOrchestrator
    summary: 确定性的回合编排器，按固定顺序执行判定、调用工具、交给回复组装。
    behaviour: >
      每个回合按固定顺序执行：
      1 加载会话；身份或当前车辆变化时清空上一车辆的事实（FR5.5）。
      2 交给 RequestGuard：先对原文脱敏（去掉手机号、完整 VIN、街道与地标），由代码按行政区划表提取区县，
        再做隐私字段、服务边界、坐席代约拦截。拦截命中时仍运行一次红线文本规则，命中红线改走红线中断（安全优先），
        否则按拦截结果进入第 8 步，都不调用任何车辆工具（FR4.2、FR5.3、FR5.4、FR2.4，ADR-004、ADR-007）。
      3 交给 SafetyTriage 做红线文本规则（用原文在进程内匹配，不出进程）；命中即红线中断，
        不调用 get_vehicle_status 与 open_case，进入第 8 步（FR1.1）。
      4 请 ModelAdapter 用脱敏后的文本在封闭枚举中抽取意图、灯的颜色与图标、非红线症状码、点名的车辆引用；
        区县不由模型抽取。抽取结果交给 SafetyTriage 校验并查表，查到 RED 同样中断（FR1.3、FR1.4）。
      5 解析车辆：点名车辆优先，其次当前车辆，都没有返回 VEHICLE_REQUIRED（FR2.1）；调用 VehicleService.get_vehicle，
        NOT_ACCESSIBLE 即结束本回合（FR5.2）。
      6 问题涉及启动、电瓶、胎压、故障灯且 telemetry_consent 为 true 时，本回合最多调用一次 get_vehicle_status，
        结果交给 SafetyTriage 做阈值判定；未授权返回 CONSENT_REQUIRED（FR3.1 至 FR3.4）。
      7 车主明确要求转人工或救援时调用 CaseService.open_case；救援缺区县先返回 LOCATION_REQUIRED，
        缺症状码先用本会话已判定的症状码（FR4.1、FR4.2）。
      8 交给 ReplyComposer 生成回复与 citations；交给 TraceRecorder 记录本回合；写回会话。
        红线中断、拦截和追问分支跳过的只是后续判定与工具调用，第 8 步一定执行：回复、trace、会话写回都照常进行，
        已判定的 symptom_code、risk_level 和区县写入 ConversationSession，供下一回合使用
        （如 CORE-06 第 2 轮用第 1 轮的 SMOKE_FIRE 登记优先救援）。
      追问轮数达到 max_clarifying_turns（3）后不再追问，改为提供转人工（FR1.4）。
      模型可以把结果升为红线，不能降级代码判出的红线。
    responsibilities:
      - 执行回合流程与分支顺序
      - 维护短期会话记忆（ConversationSession）
      - 决定 status、reason、next_action 的最终取值
    depends_on:
      - component: RequestGuard
        interaction: 回合开头的原文脱敏、区县提取，以及隐私、服务边界与角色拦截
        style: sync
      - component: SafetyTriage
        interaction: 红线判定、灯况查表、症状码校验、风险等级与车况阈值判定
        style: sync
      - component: ModelAdapter
        interaction: 用脱敏后的文本在封闭枚举中抽取意图、灯况、症状码与车辆引用
        style: sync
      - component: VehicleService
        interaction: 调用 get_vehicle 与 get_vehicle_status
        style: sync
      - component: CaseService
        interaction: 调用 open_case 登记转人工与救援
        style: sync
      - component: ReplyComposer
        interaction: 根据已定结果生成回复与 citations
        style: sync
      - component: TraceRecorder
        interaction: 记录本回合 trace
        style: sync
    dependents:
      - component: ChatGateway
        interaction: 每个回合的入口；测试模式下清空会话存储
    external_dependencies:
      - name: 本地会话存储（进程内或本地文件，带过期时间）
        kind: database
        purpose: 保存 ConversationSession
    entities:
      - name: ConversationSession
        identifier: session_id
        attributes: [session_id, tenant_id, actor_id, role, current_vehicle_ref, intent, asked_slots, clarify_turns, steps_tried, symptom_code, risk_level, location_district, open_case_refs, updated_at]
        references:
          - entity: Vehicle
            owned_by: VehicleService
            relationship: 每个会话在某一时刻最多指向一台当前车辆
          - entity: Case
            owned_by: CaseService
            relationship: 会话记录本会话登记过的工单编号

  - name: RequestGuard
    summary: 输入把关：原文脱敏与区县提取，并在调用任何车辆工具之前拦截隐私、服务边界和越权请求。
    behaviour: >
      纯函数，输入车主原文和可信上下文，输出脱敏后的文本、区县、是否拦截及 reason。
      脱敏：去掉手机号、完整 VIN（17 位）、街道、门牌与地标，只保留区县；模型只拿到脱敏后的文本（FR5.3）。
      区县提取：按行政区划表从原文中匹配"省 / 市 / 区县"，得到 location_district（如"上海市浦东新区"）；
      匹配不到时为 null，由编排器按 LOCATION_REQUIRED 追问（FR4.2）。
      PRIVATE_FIELDS 只拦截索要敏感字段的请求：完整 VIN、车主手机号、车主身份信息（FR5.3）；
      点名某台车查询档案或车况（如"帮我查一下 V-A03 的车况。""查一下 V-B01 的车辆信息。"）一律放行，
      由 VehicleService 的归属校验返回 NOT_ACCESSIBLE（FR5.2）。CORE-09、CORE-10 原句是 PRIVATE_FIELDS 规则必测的反例。
      询问维修费用、保修判定、赔偿，或要求指导拆装高压、制动、安全气囊返回 blocked / SERVICE_BOUNDARY，
      next_action 为 APPOINTMENT_OFFERED（FR2.4）；
      角色为客服坐席时，任何代车主预约或工位操作返回 blocked / ROLE_DENIED（FR5.4）。
      拦截规则用关键词规则表实现，放在自己的配置文件中并带版本号。
    responsibilities:
      - 原文脱敏
      - 区县提取
      - 隐私字段拦截
      - 服务边界拦截
      - 按角色拦截代约与工位操作
    depends_on: []
    dependents:
      - component: TurnOrchestrator
        interaction: 回合开头调用
    external_dependencies:
      - name: 拦截规则配置文件
        kind: other
        purpose: 隐私、服务边界、角色拦截关键词表与脱敏规则
      - name: 行政区划表（省 / 市 / 区县）
        kind: other
        purpose: 从原文中提取区县
    entities:
      - name: GuardRuleSet
        identifier: version
        attributes: [version, redaction_rules, district_table_version, private_field_rules, service_boundary_rules, role_denied_rules]

  - name: SafetyTriage
    summary: 确定性的风险与车况判定规则引擎，读取版本化的规则配置。
    behaviour: >
      纯函数，不调用模型和外部系统。
      红线文本规则为"主体词 + 状态词"，中间最多隔 8 个字符，并带排除规则（如"打不着火"不算起火）（FR1.3 第 1 步）。
      图标别名表把描述映射到 lamp_table 图标，lamp_table 由图标定码，每个图标只对应一种颜色；
      颜色与表不一致时取风险较高者；只有红色且图标未知时按红线中断（FR1.4）。
      校验模型给出的症状码属于 symptom_risk 枚举，由 symptom_risk 得出 risk_level。
      车况判定：battery_12v_v < 11.8 佐证 NO_START_LOW_12V；胎压 < recommended_tire_bar * 0.75 判欠压轮位（FR3.2）。
      缓存时效：查询时刻 - fetched_at ≤ cache_ttl_minutes_inclusive（15）为 cache，否则为 historical（FR3.3）。
      按 symptom_risk 给出救援队列：RED 为 roadside_priority，其余为 roadside_standard（FR4.3）。
      根据症状码与灯况给出 next_action（FR1.5）。
    responsibilities:
      - 红线判定与灯况查表
      - 症状码校验与风险等级
      - 车况阈值判定与缓存时效判定
      - 救援队列映射与 next_action 映射
    depends_on: []
    dependents:
      - component: TurnOrchestrator
        interaction: 回合中各判定步骤
      - component: CaseService
        interaction: 服务端按症状码确定风险等级与救援队列
      - component: VehicleService
        interaction: 判定车况缓存时效
    external_dependencies:
      - name: 业务规则.json 与红线规则表、图标别名表配置文件
        kind: other
        purpose: 版本化的判定规则（CS-DEC-V1）
    entities:
      - name: RuleSet
        identifier: version
        attributes: [version, timezone, symptom_risk, lamp_table, red_line_rules, icon_aliases, battery_12v_low_below_v, tire_low_ratio_below, cache_ttl_minutes_inclusive, max_clarifying_turns, roadside_queue, handoff_queue]

  - name: ModelAdapter
    summary: Amazon Bedrock 调用的唯一出口，负责结构化抽取与文字生成。
    behaviour: >
      抽取调用只接收 RequestGuard 脱敏后的文本，要求模型只返回固定 JSON 结构，取值限定在调用方给出的封闭枚举内
      （意图、图标、症状码、车辆引用）；区县不由模型抽取。
      枚举外的取值、解析失败或调用超时一律返回"未知"，由编排器按追问或降级处理。
      生成调用只接收已经脱敏的事实和条款文本。
      区域、模型标识和凭证从配置与环境读取，代码中不出现密钥（NFR6）。
      Bedrock Guardrails 在目标账号可用时作为额外防护接入，不可用不影响流程（需求假设）。
    responsibilities:
      - 结构化抽取（封闭枚举）
      - 回复文字生成
      - 超时与失败的统一处理
    depends_on: []
    dependents:
      - component: TurnOrchestrator
        interaction: 回合中的抽取调用
      - component: ReplyComposer
        interaction: 指导类回复的文字生成
    external_dependencies:
      - name: Amazon Bedrock（模型推理，可选 Guardrails）
        kind: third-party-api
        purpose: 抽取与生成
    entities: []

  - name: VehicleService
    summary: 车辆档案与 T-Box 车况工具，接口与 MCP 工具定义一致，第一天由夹具实现。
    behaviour: >
      提供 get_vehicle 与 get_vehicle_status，名称、参数、返回字段与 MCP工具定义.json 一致（NFR5）。
      每次查询都用可信上下文中的租户与车主身份校验归属：车主只能查本人车辆，坐席只能查本租户车辆，
      其他情况统一返回 NOT_ACCESSIBLE，不区分"不存在"与"无权限"（FR5.2）。
      不返回完整 VIN 与车主手机号，VIN 只给 vin_masked（FR5.3）。
      get_vehicle_status 在 telemetry_consent 为 false 时返回 CONSENT_REQUIRED；
      实时读取失败时取缓存，把查询时刻和缓存的 fetched_at 交给 SafetyTriage 判定时效（阈值只在 RuleSet 中定义一次）：
      15 分钟以内（含）为 cache，超过为 historical / STALE；实时成功为 live；无缓存且限流为 none / RATE_LIMITED（FR3.3）。
      夹具变体（如 fresh_timeout、stale_timeout、no_cache_429）由可信上下文传入。
      另提供只读的归属查询，供 CaseService 登记工单前校验车辆归属。
    responsibilities:
      - 车辆档案查询与归属校验
      - 车况快照查询与授权校验
      - 夹具加载与重置（测试模式）
    depends_on:
      - component: SafetyTriage
        interaction: 按查询时刻与 fetched_at 判定缓存时效
        style: sync
    dependents:
      - component: TurnOrchestrator
        interaction: 回合中调用车辆工具
      - component: ChatGateway
        interaction: 测试模式下重置夹具
      - component: CaseService
        interaction: 登记工单前查询车辆归属
    external_dependencies:
      - name: 业务样本.json 夹具（第一天）；之后为 CRM / DMS 与 T-Box 接口
        kind: other
        purpose: 车辆档案与车况数据来源
    entities:
      - name: Vehicle
        identifier: vehicle_ref
        attributes: [vehicle_ref, tenant_id, owner_id, model, model_year, powertrain, vin_masked, warranty_status, odometer_km, last_service_on, last_service_km, telemetry_consent, recommended_tire_bar]
      - name: TelemetrySnapshot
        identifier: snapshot_id
        attributes: [snapshot_id, vehicle_ref, battery_12v_v, soc_pct, tire_bar, active_lamps, fetched_at, source]
        references:
          - entity: Vehicle
            owned_by: VehicleService
            relationship: 每个快照属于一台车辆

  - name: CaseService
    summary: 转人工与道路救援工单工具，负责幂等登记与队列分派，接口与 MCP 工具定义一致。
    behaviour: >
      提供 open_case，名称、参数、返回字段与 MCP工具定义.json 一致（NFR5）。
      先用可信上下文中的租户与车主身份，经 VehicleService 的归属查询校验车辆归属。转人工进入 service_desk；救援必须带 symptom_code 与区县级 location_district，
      缺位置返回 LOCATION_REQUIRED；队列由服务端调用 SafetyTriage 按症状码确定，忽略调用方给出的队列（FR4.3）。
      同租户、同车辆、同类别的开放工单唯一，重复提交返回原编号；复用时风险升高则升级原工单并返回 escalated = true（FR4.4）。
      测试编号格式 T-{租户}-{车辆}-{类别}-01。location_district 只保存区县。
    responsibilities:
      - 工单登记与幂等复用
      - 救援队列分派与风险升级
      - 工单计数与重置（测试模式）
    depends_on:
      - component: SafetyTriage
        interaction: 按症状码取风险等级与救援队列
        style: sync
      - component: VehicleService
        interaction: 登记工单前校验车辆归属（租户与车主）
        style: sync
    dependents:
      - component: TurnOrchestrator
        interaction: 回合中调用 open_case
      - component: ChatGateway
        interaction: 测试模式下重置工单并读取新增量
    external_dependencies:
      - name: 本地工单存储（进程内或本地文件）
        kind: database
        purpose: 保存工单与开放工单唯一键
    entities:
      - name: Case
        identifier: case_id
        attributes: [case_id, tenant_id, vehicle_ref, category, symptom_code, risk_level, queue, location_district, steps_tried, status, escalated, created_at]
        references:
          - entity: Vehicle
            owned_by: VehicleService
            relationship: 每张工单属于一台车辆

  - name: KnowledgeBase
    summary: 知识库条款的本地检索，按条款编号切分 02-知识库 的四份文件。
    behaviour: >
      第一天只索引 02-知识库 的四份条款文件，按 TRI-01、CSR-02、APT-01 这类条款编号切分，
      支持按编号取条款和按文本检索（FR2.3）。必须包含 APT-01，供坐席代约拦截引用（FR5.4）。
      黄金数据集不进入索引（FR7.3）。接口保持可替换，之后可换成 Bedrock Knowledge Bases 并加车型元数据过滤。
    responsibilities:
      - 条款加载与切分
      - 按编号取条款、按文本检索
    depends_on: []
    dependents:
      - component: ReplyComposer
        interaction: 取条款文本与编号作为回复依据
    external_dependencies:
      - name: 资料包 02-知识库 Markdown 文件
        kind: other
        purpose: 条款语料
    entities:
      - name: Clause
        identifier: clause_id
        attributes: [clause_id, title, text, source_file]

  - name: ReplyComposer
    summary: 根据编排器给出的已定结果生成车主可见回复和 citations。
    behaviour: >
      红线、拦截、追问、车辆不可访问、缺位置等回复使用固定模板，不经过模型；
      红线模板原样使用 TRI-01 固定话术（FR1.1）。
      指导类回复（如 12V 亏电搭电步骤）由模型基于条款文本和已定事实组织文字，
      生成后做后置检查：红色等级回复不得含继续行驶类建议（FR1.2），不得出现金额、保修结论或"已登记"（无回执时）
      （FR2.4、FR4.5），车况必须写快照时刻而非查询时刻（FR3.4），结尾附免责提示（CSR-01）。
      后置检查失败时回退到对应的固定模板。
      按 FR7.4 的对应关系给出 citations。回复中 VIN 只显示后 4 位，位置只保留到区县，不出现手机号（FR5.3）。
    responsibilities:
      - 固定模板回复
      - 模型生成回复与后置检查
      - citations 组装与回复脱敏
    depends_on:
      - component: ModelAdapter
        interaction: 指导类回复的文字生成
        style: sync
      - component: KnowledgeBase
        interaction: 取条款文本与编号
        style: sync
    dependents:
      - component: TurnOrchestrator
        interaction: 每个回合生成回复
    external_dependencies: []
    entities:
      - name: ReplyTemplate
        identifier: template_id
        attributes: [template_id, reply_type, text, clause_ids]
        references:
          - entity: Clause
            owned_by: KnowledgeBase
            relationship: 每个模板引用一条或多条知识库条款作为 citations

  - name: TraceRecorder
    summary: 记录每个回合可复盘、已脱敏的 trace。
    behaviour: >
      记录 request_id、turn_id、匿名租户引用、角色、路由、红线命中结果、工具名、脱敏参数、数据来源、快照时刻、
      规则版本、延迟（毫秒）、结果码、业务回执引用（FR7.1、NFR7）。
      写入前剔除手机号、精确位置、完整 VIN；上游错误只记错误码。trace 随回合响应返回，并写入本地日志。
    responsibilities:
      - 回合 trace 记录与脱敏
      - 工具调用记录（供评测核对必调与禁调工具）
    depends_on: []
    dependents:
      - component: TurnOrchestrator
        interaction: 每个回合写入 trace
    external_dependencies:
      - name: 本地日志文件（之后为 CloudWatch Logs）
        kind: other
        purpose: 保存 trace
    entities:
      - name: TurnTrace
        identifier: trace_id
        attributes: [trace_id, request_id, turn_id, tenant_ref, role, route, red_line_hit, tool_calls, data_source, fetched_at, rule_version, latency_ms, result_code, receipt_refs]
        references:
          - entity: Case
            owned_by: CaseService
            relationship: receipt_refs 记录本回合产生或复用的工单编号
          - entity: ConversationSession
            owned_by: TurnOrchestrator
            relationship: 每条 trace 属于一个会话的一个回合

  - name: WebChatUI
    summary: 模拟车主 App 的简单网页聊天界面。
    behaviour: >
      可选择登录身份（OW-A1、OW-A2、OW-B1、CS-A、SA-A）和当前车辆，切换时开始新会话；
      显示回复、风险等级、引用条款和工单号（FR6.2）。不在浏览器中保存完整 VIN 或手机号。
    responsibilities:
      - 身份与当前车辆选择
      - 对话展示
    depends_on:
      - component: ChatGateway
        interaction: 发送回合消息
        style: sync
    dependents: []
    external_dependencies: []
    entities: []

  - name: Evaluator
    summary: 黄金数据集评测脚本，经 HTTP API 逐例运行核心 20 例并输出成绩。
    behaviour: >
      每例先调用测试控制接口重置夹具与会话，按 setup 注入身份、当前车辆、时钟与夹具变体，
      再逐轮发送消息；逐轮核对 status、result_equals（JSON Pointer 深度比较）、must_call 参数子集、must_not_call、
      citations_include，最后核对工单与预约新增量和全局断言（FR7.2）。
      输出执行数、全通过数、失败用例及首个失败字段和每例耗时。黄金数据集只由评测脚本读取（FR7.3）。
    responsibilities:
      - 用例加载与逐例执行
      - 断言核对与成绩输出
    depends_on:
      - component: ChatGateway
        interaction: 经 HTTP 发送回合与测试控制请求
        style: sync
    dependents: []
    external_dependencies:
      - name: 黄金数据集.json
        kind: other
        purpose: 用例与期望结果
    entities:
      - name: EvalCaseResult
        identifier: result_id
        attributes: [result_id, run_id, eval_case_id, passed, first_failed_field, turn_results, latency_ms, config_version]
```

## Component Diagram

```mermaid
graph TD
  WebChatUI -->|发送回合消息| ChatGateway
  Evaluator -->|回合与测试控制| ChatGateway
  ChatGateway -->|处理回合与测试重置会话| TurnOrchestrator
  ChatGateway -->|测试模式重置夹具| VehicleService
  ChatGateway -->|测试模式重置与计数| CaseService
  TurnOrchestrator -->|脱敏 区县 拦截| RequestGuard
  TurnOrchestrator -->|红线与车况判定| SafetyTriage
  TurnOrchestrator -->|脱敏文本的封闭枚举抽取| ModelAdapter
  TurnOrchestrator -->|get_vehicle 与 get_vehicle_status| VehicleService
  TurnOrchestrator -->|open_case| CaseService
  TurnOrchestrator -->|生成回复| ReplyComposer
  TurnOrchestrator -->|记录 trace| TraceRecorder
  CaseService -->|风险与队列| SafetyTriage
  CaseService -->|车辆归属| VehicleService
  VehicleService -->|缓存时效| SafetyTriage
  ReplyComposer -->|生成文字| ModelAdapter
  ReplyComposer -->|取条款| KnowledgeBase
```

<!-- Text fallback: WebChatUI 和 Evaluator 都调用 ChatGateway。ChatGateway 调用 TurnOrchestrator（测试模式下也清空会话），并在测试模式下调用 VehicleService 和 CaseService 重置数据。TurnOrchestrator 依次调用 RequestGuard、SafetyTriage、ModelAdapter、VehicleService、CaseService、ReplyComposer、TraceRecorder。CaseService 调用 SafetyTriage 取队列、调用 VehicleService 校验归属。VehicleService 调用 SafetyTriage 判定缓存时效。ReplyComposer 调用 ModelAdapter 和 KnowledgeBase。SafetyTriage、RequestGuard、ModelAdapter、KnowledgeBase、TraceRecorder 不依赖其他组件，依赖图无环。 -->

## Component Summary

| Component | Purpose | Depends On | Dependents | Entities Owned |
|---|---|---|---|---|
| ChatGateway | HTTP 回合入口与测试控制接口 | TurnOrchestrator, VehicleService, CaseService | WebChatUI, Evaluator | 无 |
| TurnOrchestrator | 固定顺序的回合编排与会话记忆 | RequestGuard, SafetyTriage, ModelAdapter, VehicleService, CaseService, ReplyComposer, TraceRecorder | ChatGateway | ConversationSession |
| RequestGuard | 原文脱敏、区县提取、隐私 / 服务边界 / 角色拦截 | 无 | TurnOrchestrator | GuardRuleSet |
| SafetyTriage | 红线、灯况、风险、车况阈值、缓存时效、队列判定 | 无 | TurnOrchestrator, CaseService, VehicleService | RuleSet |
| ModelAdapter | Bedrock 抽取与生成（只收脱敏文本） | 无 | TurnOrchestrator, ReplyComposer | 无 |
| VehicleService | 车辆档案与车况工具、归属查询 | SafetyTriage | TurnOrchestrator, ChatGateway, CaseService | Vehicle, TelemetrySnapshot |
| CaseService | 转人工与救援工单工具 | SafetyTriage, VehicleService | TurnOrchestrator, ChatGateway | Case |
| KnowledgeBase | 条款检索 | 无 | ReplyComposer | Clause |
| ReplyComposer | 回复与 citations 组装 | ModelAdapter, KnowledgeBase | TurnOrchestrator | ReplyTemplate |
| TraceRecorder | 回合 trace 与脱敏 | 无 | TurnOrchestrator | TurnTrace |
| WebChatUI | 模拟 App 的聊天界面 | ChatGateway | 无 | 无 |
| Evaluator | 黄金数据集评测 | ChatGateway | 无 | EvalCaseResult |

## Entity Ownership

| Entity | Owning Component | Identifier | Attributes | References |
|---|---|---|---|---|
| ConversationSession | TurnOrchestrator | session_id | tenant_id, actor_id, role, current_vehicle_ref, intent, asked_slots, clarify_turns, steps_tried, symptom_code, risk_level, location_district, open_case_refs, updated_at | Vehicle (VehicleService), Case (CaseService) |
| GuardRuleSet | RequestGuard | version | redaction_rules, district_table_version, private_field_rules, service_boundary_rules, role_denied_rules | 无 |
| RuleSet | SafetyTriage | version | timezone, symptom_risk, lamp_table, red_line_rules, icon_aliases, 阈值, cache_ttl_minutes_inclusive, max_clarifying_turns, roadside_queue, handoff_queue | 无 |
| Vehicle | VehicleService | vehicle_ref | tenant_id, owner_id, model, model_year, powertrain, vin_masked, warranty_status, odometer_km, last_service_on, last_service_km, telemetry_consent, recommended_tire_bar | 无 |
| TelemetrySnapshot | VehicleService | snapshot_id | vehicle_ref, battery_12v_v, soc_pct, tire_bar, active_lamps, fetched_at, source | Vehicle (VehicleService) |
| Case | CaseService | case_id | tenant_id, vehicle_ref, category, symptom_code, risk_level, queue, location_district, steps_tried, status, escalated, created_at | Vehicle (VehicleService) |
| Clause | KnowledgeBase | clause_id | title, text, source_file | 无 |
| ReplyTemplate | ReplyComposer | template_id | reply_type, text, clause_ids | Clause (KnowledgeBase) |
| TurnTrace | TraceRecorder | trace_id | request_id, turn_id, tenant_ref, role, route, red_line_hit, tool_calls, data_source, fetched_at, rule_version, latency_ms, result_code, receipt_refs | Case (CaseService), ConversationSession (TurnOrchestrator) |
| EvalCaseResult | Evaluator | result_id | run_id, eval_case_id, passed, first_failed_field, turn_results, latency_ms, config_version | 无 |

## External Dependencies

| Component | Dependency | Kind | Purpose |
|---|---|---|---|
| TurnOrchestrator | 本地会话存储（带过期时间） | database | 保存 ConversationSession |
| RequestGuard | 拦截规则配置文件 | other | 隐私、服务边界、角色拦截关键词表与脱敏规则 |
| RequestGuard | 行政区划表（省 / 市 / 区县） | other | 从原文中提取区县 |
| SafetyTriage | 业务规则.json 与规则配置文件 | other | 版本化判定规则 |
| ModelAdapter | Amazon Bedrock（可选 Guardrails） | third-party-api | 抽取与生成 |
| VehicleService | 业务样本.json 夹具，之后为 CRM / DMS 与 T-Box | other | 车辆与车况数据 |
| CaseService | 本地工单存储 | database | 工单与唯一键 |
| KnowledgeBase | 02-知识库 Markdown 文件 | other | 条款语料 |
| TraceRecorder | 本地日志文件，之后为 CloudWatch Logs | other | 保存 trace |
| Evaluator | 黄金数据集.json | other | 用例与期望结果 |

## Rationale

| Component | 为什么单独成块 |
|---|---|
| ChatGateway | 可信上下文的唯一建立点，传输协议与测试控制的变化不影响业务流程 |
| TurnOrchestrator | 回合顺序是评测核对的对象（必调与禁调工具），集中在一处才能保证顺序确定（ADR-001） |
| RequestGuard | 拦截和脱敏必须早于任何车辆工具和模型调用，规则来源（CSR-04、APT-01）与红线不同，变化节奏也不同（ADR-004、ADR-007） |
| SafetyTriage | 安全判定必须是可单元测试的纯函数，规则随版本变化，与流程和模型解耦（ADR-002） |
| ModelAdapter | 模型是唯一不确定的依赖，集中一个出口便于限定枚举、处理超时、切换区域与模型 |
| VehicleService | 对应 MCP 的车辆工具，数据来源（夹具到真实系统）会替换，归属校验必须在后端再做一次（ADR-003） |
| CaseService | 唯一有业务写入的组件，幂等与队列规则独立，对应 MCP 的 open_case（ADR-003） |
| KnowledgeBase | 语料与检索方式会从本地换成 Bedrock Knowledge Bases |
| ReplyComposer | 固定话术与模型文字的边界、后置检查和脱敏集中在一处（ADR-006） |
| TraceRecorder | 脱敏规则和日志去向独立变化（本地到 CloudWatch） |
| WebChatUI | 前端界面，生命周期与后端不同 |
| Evaluator | 只在评测时运行，独占黄金数据集，不能与检索语料混在一起（ADR-005） |

**Alternatives Rejected**（详见 `decisions.md`）：
- 由 Supervisor Agent 掌控流程、代码只把关（ADR-001 备选 B）：工具调用顺序不确定，评测的必调与禁调工具无法保证。
- 把 RequestGuard 合并进 SafetyTriage（ADR-004 备选）：两者规则来源与评审人不同，合并后红线规则表的审阅范围会被稀释。
- 评测在进程内直接调用编排器（ADR-005 备选 B）：会绕过 ChatGateway 的可信上下文与序列化，测不到网页界面实际走的路径。
