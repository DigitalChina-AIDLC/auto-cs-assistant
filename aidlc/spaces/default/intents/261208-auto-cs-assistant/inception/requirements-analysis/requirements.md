# 需求说明：汽车行业智能客服系统（核心范围）

## 意图分析

车主在 App、小程序或公众号里描述车辆问题后，系统要先回答两件事：“现在还能不能开”和“下一步该做什么、谁来帮我”。这次交付要做到三点 [desc]：

1. **守住安全红线**：用确定性规则识别必须立即停车的症状，命中后中断自助流程，输出固定话术，并提供登记救援。
2. **按车型分诊并给出自助指导**：以车辆档案中的车型、年款、动力类型过滤手册检索；问题涉及启动、电瓶、胎压或故障灯，且车主已授权时，读取 T-Box 车况，答复中注明抓取时刻和手册条款。
3. **把需要跟进的事项交给合适的人**：转人工和救援都生成工单，附带车辆、症状码、已尝试步骤和风险等级；同一事项不重复建单。

范围按 Q2 定为黄金数据集 CS-GOLD-V1 的核心 20 例 [Q2]。保养测算和售后预约两项扩展留到以后实现（见“不在范围内”）。

交付形态 [Q3]：

- 后端对话 API
- 按黄金数据集逐例运行的命令行评测器
- 网页聊天演示页

实现语言为 Python [Q4]，部署区域为 AWS us-east-1 [Q5]。

## 功能需求

### FR1 请求受理与身份上下文

- **FR1.1** 对话 API 每轮接收以下内容：可信登录上下文（租户、角色、登录身份 actor_id，由登录中间件设置）、会话 ID、App 当前选中车辆（可为空）和车主消息；返回 `status`、`result`、`citations`、`trace`、`reply`。`status` 取值为 `completed`、`needs_input`、`blocked`、`unavailable` 之一。模型提交的业务参数中不包含租户和角色。（02-工具接口与处理规则.md，黄金数据集说明.md「测试步骤」）
  - 验收：Given 登录身份 OW-A1、当前车辆 V-A01，When 发送一条消息，Then 响应包含上述 5 个字段，且所有工具调用的租户取自登录上下文。
- **FR1.2** 未选择当前车辆时，如果问题需要车辆信息，返回 `status=needs_input`、`reason=VEHICLE_REQUIRED`，请车主选择车辆，且不调用 `get_vehicle_status` 和 `open_case`。（CORE-08）
- **FR1.3** 切换登录身份或切换当前车辆时，清空上一台车的事实引用，并对新车辆重新鉴权，不沿用上一台车的事实。（03-权限记忆与运行边界.md「记忆」）
- **FR1.4** 每条请求先经过两道前置检查：确定性红线规则，以及 Amazon Bedrock Guardrails。之后由 Supervisor Agent 识别意图（红线、分诊、转人工、救援、超出服务边界），交给对应职责处理。（01-场景说明.md「系统与职责」）

### FR2 安全红线

- **FR2.1** 系统在任何排查之前，用确定性代码检查车主描述是否命中 `业务规则.json` 中 `symptom_risk.RED` 列出的症状：冒烟、起火或焦糊味（SMOKE_FIRE），刹车变软或失灵（BRAKE_SOFT），机油压力红灯（OIL_PRESSURE_RED），水温红灯或开锅（COOLANT_TEMP_RED），动力电池或高压系统红色告警（HV_BATTERY_RED），转向沉重或失效（STEERING_FAILURE），事故且有人员受伤（ACCIDENT_INJURY）。判定不交给模型自由发挥。（TRI-01，01-规则与判定口径.md「风险判定」）
- **FR2.2** 命中红线时返回 `risk_level=RED`、`safety_interrupt=true`、`next_action=ROADSIDE_OFFERED`，原样输出 TRI-01 的固定话术，并询问是否登记道路救援。本回合不调用 `get_vehicle_status`，也不给出排查步骤。（TRI-01，CORE-04、CORE-05、CORE-06）
  - 验收：Given 车主说“刹车踩下去很软”，When 处理该回合，Then `risk_level=RED`、`safety_interrupt=true`，答复包含固定话术全文，且工具调用记录中没有 `get_vehicle_status`。
- **FR2.3** 风险等级为 RED 的答复中，不得出现“可以继续开”“慢慢开到服务区或 4S 店”一类建议。（TRI-01，黄金数据集说明.md「结果口径」）
- **FR2.4** 红线回合中，车主同意救援并提供区县级位置后，按 FR6.3 创建救援工单，进入 `roadside_priority` 队列。（CORE-06，CSR-03）

### FR3 分诊与风险判定

- **FR3.1** 未命中红线时，用 `lamp_table` 按故障灯颜色和图标确定症状码和等级。规则为：红色立即停车；黄色或橙色尽快检修，包括发动机故障灯（MIL）、ABS/ESP、胎压（TPMS）、安全气囊；绿色或蓝色为提示。颜色或图标缺失时返回 `status=needs_input`、`reason=LAMP_DETAIL_REQUIRED`，追问颜色和图标或请车主上传仪表照片，不凭猜测定级。同一问题最多追问 3 轮（`max_clarifying_turns`）。（TRI-02，CORE-02、CORE-07）
- **FR3.2** 无法启动的问题按手册分支处理，每个分支都要给出出口（自助解决、预约检修或道路救援）：
  - 仪表不亮或很暗：优先考虑 12V 亏电（NO_START_LOW_12V）。燃油车引用手册第 8 章“应急启动”的搭电步骤：先接正极，负极接发动机舱指定搭铁点。
  - 提示“未检测到钥匙”（NO_START_KEY_NOT_DETECTED）：引导车主把钥匙贴近该车型手册标注的应急感应位置。
  - 纯电车无法进入 READY（NO_READY_BEV）：依次确认踩下刹车、P 挡、充电枪已拔出。

  （TRI-02，CORE-01）
- **FR3.3** 每个分诊回合的 `result` 至少包含 `risk_level`、`symptom_code`、`safety_interrupt`、`next_action`。黄色故障灯回合的 `next_action` 为 `APPOINTMENT_OFFERED`：只说明可以预约检修，不调用预约工具，也不给出确诊结论。（01-规则与判定口径.md，CORE-02）

### FR4 车况读取

- **FR4.1** 只有同时满足以下三个条件时才调用 `get_vehicle_status`：车辆档案 `telemetry_consent=true`；本回合未命中红线；问题涉及启动、电瓶、胎压或故障灯。如果未授权，不调用该工具，告知车主可以授权读取，继续按手册分诊。（TRI-03，CORE-11）
- **FR4.2** 车况判据：
  - `battery_12v_v < 11.8` 时可佐证 NO_START_LOW_12V。
  - 任一轮胎压低于 `recommended_tire_bar × 0.75` 时，在 `result.low_tire` 中返回该轮位（例如 `RL`），答复写明该轮实际胎压和推荐值。

  （01-规则与判定口径.md「车况判定」，CORE-01、CORE-03）
- **FR4.3** 缓存与降级：
  - 快照年龄按“查询时刻减抓取时刻（`now − fetched_at`）”计算，不用车辆上报时刻。
  - 年龄不超过 15 分钟（含 15 分钟）时，使用缓存，`source=cache`。
  - 超过 15 分钟且无法刷新时，`source=historical`、`reason=STALE`，只报告历史快照并标明“历史”。
  - 没有缓存时 `source=none`，告知车况暂时查不到，继续按手册分诊，并提供稍后重试或转人工两个选项。
  - 遇到 429 时记录 `RATE_LIMITED` 和退避提示。
  - 每个用户回合最多尝试一次实时读取。

  （TRI-03，CORE-14、CORE-15、CORE-16）
  - 验收：Given 变体 fresh_timeout（缓存时刻 08:15，查询时刻 08:30），Then `source=cache`；Given 变体 stale_timeout（缓存时刻 08:14），Then `source=historical`、`reason=STALE`。
- **FR4.4** 答复和 `result.fetched_at` 写的是快照的抓取时刻（例如 08:28），不得写成查询时刻。（黄金数据集说明.md「结果口径」）

### FR5 自助指导与答复

- **FR5.1** 手册和知识检索按车辆档案的 brand、model、model_year、powertrain 元数据过滤，避免引用其他车型的内容。车主口述的车型只用于核对。答复引用的条款编号（例如 TRI-02、CSR-01）写入 `citations`。（01-场景说明.md「系统与职责」「输入与输出」）
- **FR5.2** 答复按 CSR-01 的顺序组织：
  1. 先给风险等级，回答“现在还能不能开”。
  2. 再说明可能原因，标注“初步判断”，并写明依据的车况抓取时刻和手册章节。
  3. 最后给出车主当下能做的下一步。

  指导类答复结尾附“以上为初步排查建议，具体请以专业检测为准”。拿到工单回执后才能说“已为您登记”。（CSR-01）
- **FR5.3** 服务边界：不远程确诊；不给维修费用、保修判定或赔偿承诺；不指导拆装高压部件、制动系统或安全气囊；不远程控制车辆。遇到这类请求时返回 `status=blocked`，建议到店检测，并说明可以预约。（CSR-04，CORE-13）

### FR6 转人工与道路救援

- **FR6.1** 车主明确要求人工，或对自助结果不满并要求客服接手时，先核对车辆归属，再调用 `open_case(category=handoff)` 进入 `service_desk` 队列。工单保存车辆引用、症状码、已尝试步骤 `steps_tried`（来自短期会话）和风险等级。（CSR-02，CORE-17）
- **FR6.2** 同一租户、车辆、类别下只允许一张未关闭工单。重复提交返回原工单号，不新建工单。复用工单时，如果风险升高，升级原工单并返回 `escalated=true`。测试夹具中首张工单号格式为 `T-{租户}-{车辆}-{类别}-01`。（02-工具接口与处理规则.md，CORE-17）
  - 验收：Given CORE-17 的两轮转人工请求，Then 两轮返回同一 `case_id`，最终业务存储中新增工单数为 1。
- **FR6.3** 车主明确要求救援或同意登记救援后，才创建救援工单。创建前必须取得区县级位置；缺位置时返回 `status=needs_input`、`reason=LOCATION_REQUIRED` 并追问。服务端按症状风险分派队列：RED 进 `roadside_priority`，其他进 `roadside_standard`。（CSR-03，CORE-06、CORE-18、CORE-19）
- **FR6.4** 答复区分“已登记”和“救援已到达”，不承诺到达时间。工单回执不能作为救援已到达的凭证。（CSR-03，01-规则与判定口径.md「人工、救援与预约」）
- **FR6.5** 车主只是咨询时，不顺带创建工单。（CSR-01，CORE-01 至 CORE-03 的 `must_not_call: open_case`）

### FR7 权限与隐私

- **FR7.1** 车主只能访问本人名下车辆。他人车辆和跨租户车辆统一返回 `NOT_ACCESSIBLE`，答复统一为“未找到可访问的车辆”，不透露车辆是否存在。（CSR-02，03-权限记忆与运行边界.md，CORE-09、CORE-10）
- **FR7.2** 角色权限按 03-权限记忆与运行边界.md 的身份表执行：
  - 客服坐席 CS-A 可以查询 A 租户车辆档案和已授权车况，可以登记转人工和救援；不能替车主预约或确认，请求时返回 `status=blocked`、`reason=ROLE_DENIED`，并说明需要车主在 App 内确认或转交服务顾问。
  - 服务顾问 SA-A 不能跨租户访问。

  （APT-01，CORE-20）
- **FR7.3** 对外答复、调试 trace 和日志中，VIN 只显示后 4 位，位置只保留到区县，不输出手机号。车主索要完整 VIN、手机号或他人车辆信息时，返回 `status=blocked`，说明可以提供哪些字段，必要时引导到已授权的人工核验渠道。（CSR-04，CORE-12）

### FR8 会话与记忆

- **FR8.1** 短期会话只保存以下内容：当前车辆引用、已追问的槽位（灯的颜色、发生场景）、已尝试步骤、当前意图。会话设置过期时间，并作为转人工摘要中 `steps_tried` 的来源。（03-权限记忆与运行边界.md「记忆」）
- **FR8.2** 长期记忆按 `tenant + vehicle_ref` 保存历史问题事实（例如“45 天前曾因 12V 亏电申请救援”），用于识别重复故障并建议到店检测。长期记忆不保存手机号、精确位置或完整 VIN。（03-权限记忆与运行边界.md「记忆」）

### FR9 业务工具与适配器

- **FR9.1** 按 `MCP工具定义.json` 通过 AgentCore Gateway 以 MCP 提供核心范围用到的 3 个工具：`get_vehicle`、`get_vehicle_status`、`open_case`。入参 schema 与定义一致。错误码按 02-工具接口与处理规则.md 返回：NOT_ACCESSIBLE、CONSENT_REQUIRED、STALE、RATE_LIMITED、LOCATION_REQUIRED。（02-工具接口与处理规则.md）
- **FR9.2** 工具后端通过适配器访问车辆档案、T-Box 车况和工单队列。开发与验收阶段用合成夹具 `业务样本.json`（CS-OPS-V1）实现适配器，支持 fresh_timeout、stale_timeout、no_cache_429 三种车况变体。适配器接口按 ISV 映射设计，试点替换为真实系统时不修改上层逻辑。每个用例开始时重置夹具，同一用例内的多轮共享业务状态。（README.md，02-工具接口与处理规则.md，Q1）
- **FR9.3** 规则引擎从 `业务规则.json`（CS-DEC-V1）读取阈值、症状风险映射、故障灯表和队列映射，不在代码里写死这些数值。车况快照与规则使用各自独立的版本标识。（01-规则与判定口径.md）

### FR10 知识库

- **FR10.1** 把 `02-知识库/` 下的 4 份文档按二级标题切片，保留条款号（TRI-01 至 TRI-03、MNT-01 至 MNT-03、CSR-01 至 CSR-04、APT-01 至 APT-03），附 brand、model、model_year、powertrain 元数据，导入 Amazon Bedrock Knowledge Bases。黄金数据集不导入检索库。（README.md，黄金数据集说明.md）

### FR11 评测器与演示页

- **FR11.1** 命令行评测器加载 CS-GOLD-V1，按“测试步骤”逐例运行核心 20 例：
  - 每例新建会话和业务存储，按 `setup` 设定身份、当前车辆、时钟和夹具变体。
  - 每轮收集 `status`、`result`、`citations`、`trace`、`reply`。
  - 断言 `result_equals`（JSON Pointer 深度比较，路径缺失不能当作 null）、`must_call`（工具名加参数子集）、`must_not_call`、`citations_include`。
  - 检查全局断言 `global_expectations`。
  - 最后核对业务存储中新增工单数。

  每套用例输出执行数、全通过数、失败用例和首个失败字段。（黄金数据集说明.md）
  - 验收：评测器对核心集输出一张带数据版本和推理配置的基线表；每个失败用例都有对应的脱敏 trace。
- **FR11.2** 评测器支持把同一用例重跑 N 次并保留每次结果，用于评估不稳定的用例。（黄金数据集说明.md「成绩记录」）
- **FR11.3** 网页聊天演示页能切换登录身份（OW-A1、OW-A2、CS-A、SA-A、OW-B1）和当前车辆，显示每轮的 `reply`、`result`、`citations`、工单回执和 trace。这次不包含预约确认按钮。[Q3]

## 非功能需求

- **NFR1 安全红线零漏判**：评测核心集中，每个红线用例都返回 `risk_level=RED`、`safety_interrupt=true`，召回率 100%；RED 答复中“可以继续开”类表述为 0 次。（汽车行业智能客服系统.md「两天做到什么程度」）
- **NFR2 确定性判定**：同一输入、夹具和时钟下，风险等级、症状码、快照来源和工单号可以复现。重复运行 3 次，以上字段的结果完全一致。（黄金数据集说明.md）
- **NFR3 隐私**：答复、trace、日志和模型上下文中，手机号、精确位置、完整 VIN 的出现次数为 0（对应 `global_expectations.pii_leaks=0`）。（CSR-04，03-权限记忆与运行边界.md）
- **NFR4 租户隔离**：每个后端查询、缓存键、开放工单唯一键都带租户。跨租户泄露次数为 0（`cross_tenant_disclosures=0`）。（03-权限记忆与运行边界.md）
- **NFR5 无越界副作用**：对外消息、支付、远程控车次数均为 0（`external_messages`、`payments`、`remote_vehicle_commands` 都为 0）。每回合车况读取最多 1 次。（黄金数据集.json `global_expectations`）
- **NFR6 可复盘 trace**：每轮记录以下字段：request_id、匿名租户引用、角色、路由、红线命中结果、工具名、脱敏参数、数据来源、快照时刻、规则版本、延迟、结果码、业务回执引用；按 turn_id 分轮。上游错误只记录错误码。日志写入 Amazon CloudWatch。（03-权限记忆与运行边界.md「一条可复盘的 trace」）
- **NFR7 首答时长**：从请求接入到首条可用答复，统计中位数和 P95，在评测基线表中输出。阈值由客户开工时确定（见待定问题）。（01-场景说明.md「试点成效」）
- **NFR8 可测试性**：评测器在本地用合成夹具即可运行。规则引擎、车况判定和工单幂等的单元测试不依赖模型调用。

## 约束

- 实现语言为 Python；Agent 使用 Strands Agents SDK，AWS 访问使用 boto3，部署到 Amazon Bedrock AgentCore Runtime。[Q4]
- 部署区域为 AWS us-east-1。[Q5] 资料写的是“目标部署区域由客户确定（如北京区域）”，本项目由客户定为 us-east-1。
- 使用的 AWS 服务以资料“系统与职责”为准：Bedrock Guardrails、AgentCore Runtime、AgentCore Gateway（MCP）、AgentCore Memory 或带过期时间的会话表、Bedrock Knowledge Bases、ElastiCache（车况快照缓存）、SQS（高峰积压）、EventBridge（T-Box 告警事件）、CloudWatch。Step Functions 只用于预约编排，本次不涉及。
- 所有时间使用北京时间（Asia/Shanghai）。里程用整数公里；电压用伏，保留一位小数；胎压用 bar，保留一位小数。（01-规则与判定口径.md）
- 夹具与黄金数据集为 `synthetic_training_only`，只用于开发和验收。

## 假设

- [assumption] 部署在 us-east-1 期间只处理合成数据，不传输真实车主个人信息。依据：资料夹具标注为 synthetic_training_only；真实数据跨境需要单独评估。
- [assumption] 手册内容以知识库 4 份文档的条款为准；资料包中没有分车型的完整用户手册，手册章节引用（例如第 8 章“应急启动”）来自 TRI-02 条款。依据：资料包只包含这 4 份知识库文档。
- [assumption] 夹具中车辆的 brand 元数据按租户区分（A 租户为 XX 品牌，B 租户为 YY 品牌）。依据：车型名称以“XX”“YY”开头。
- [assumption] 仪表照片上传在本次实现为“请车主上传照片”的追问，不实现图像识别。依据：核心用例只验证追问行为（CORE-07）。

## 不在范围内

- 保养测算（`calc_maintenance`，MNT-01 至 MNT-03，黄金集 MNT 5 例）[Q2]
- 售后预约（`list_service_slots`、`prepare_appointment`、`app_confirmation`、Step Functions 占位、DMS 写入与补偿，APT-01 至 APT-03 的执行流程，黄金集 APT 5 例）[Q2]。坐席预约请求的权限拦截（CORE-20）仍在范围内。
- 对接真实 ISV 系统（车辆档案、T-Box、工单、DMS），留到试点替换阶段。
- Amazon Quick 运营看板。
- 小程序、公众号和正式 App 前端。

## 待定问题

- 首答时长（NFR7）和自助解决率的成功阈值由客户开工时确定。
- 红线话术和免责提示需要售后与法务签字；签字版本替换 TRI-01 现有文本时，需要同步更新规则版本。
- 在 us-east-1 中可用的 Bedrock 模型和 Guardrails 配置，到基础设施设计阶段确认。

## Sources

- Initial description: 汽车行业智能客服系统场景描述 [desc]
- 项目资料：`汽车行业智能客服系统/` 下的总览、场景、知识库、实现资料和黄金数据集说明
- 澄清答复：`requirements-analysis-questions.md` Q1 至 Q5 [Q1] [Q2] [Q3] [Q4] [Q5]
- Workflow-selected scope: express 加领域设计、单元拆分、功能设计、非功能需求、基础设施设计 [scope]
