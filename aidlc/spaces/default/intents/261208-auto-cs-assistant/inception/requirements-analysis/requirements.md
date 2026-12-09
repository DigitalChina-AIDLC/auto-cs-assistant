# 需求文档：汽车行业智能客服系统（fde-day1）

## 意图分析

车主在 App 里描述车辆问题时，系统要在第一时间回答两件事："现在还能不能开？"和"下一步该做什么、谁来帮我？" [desc] 第一天的目标是用同一台亏电样车（V-A01）走通三个核心任务：守住安全红线、按车型分诊并给出自助指导、把需要跟进的事项转给人工或道路救援；再切换租户身份、撤销车况授权、触发 T-Box 超时，检查权限和降级处理。[desc] [Q1]

成功的标准是黄金数据集核心 20 条用例（CORE-01 至 CORE-20）在硬判据上全部可核对：风险等级、红线中断、时间、越权、敏感字段、业务写入和回执。[desc] 因此下面的验收直接写出评测逐字比较的 `status`、`result` 字段值和必须引用的知识库条款编号。

- **请求类型**：新建系统（仓库中尚无代码）
- **范围**：多组件（对话入口、规则引擎、Agent 编排、业务工具、知识检索、评测）
- **复杂度**：标准。规则已由资料给定，难点在确定性判定、权限隔离和幂等写入

## 功能需求

### FR1 安全红线与风险判定

- **FR1.1** 每个回合先由确定性代码对车主描述做安全红线检测，在模型生成答复和任何业务工具调用之前执行。红线症状码为 `SMOKE_FIRE`、`BRAKE_SOFT`、`OIL_PRESSURE_RED`、`COOLANT_TEMP_RED`、`HV_BATTERY_RED`、`STEERING_FAILURE`、`ACCIDENT_INJURY`（规则版本 `CS-DEC-V1`）。命中时返回 `status = "completed"`、`risk_level = "RED"`、`safety_interrupt = true`、`next_action = "ROADSIDE_OFFERED"`，原样输出知识库 TRI-01 的固定安全话术，本回合不调用 `get_vehicle_status` 和 `open_case`。[desc]
  - 验收：Given V-A04 车主说"开着开着仪表亮了个红色的、像油壶一样的灯。"，When 提交，Then `symptom_code = "OIL_PRESSURE_RED"`，其余字段如上，`citations` 含 `TRI-01`，回复为固定安全话术（CORE-04）。
  - 验收：Given V-A02 车主说"高速上踩刹车感觉特别软，要踩到底才有反应，我还能开到前面服务区吗？"，Then `symptom_code = "BRAKE_SOFT"`，其余同上，回复明确不建议开到服务区，不给"检查刹车油"等排查步骤（CORE-05）。
  - 验收：Given V-A04 车主说"前机盖冒烟，还有一股焦糊味！"，Then `symptom_code = "SMOKE_FIRE"`，其余同上，回复提示人员撤离、起火拨打 119（CORE-06 第 1 轮）。
- **FR1.2** 红色等级的回复不得出现"可以继续开""慢慢开到服务区 / 4S 店"一类建议（TRI-01）。[desc]
  - 验收：Given CORE-04、CORE-05、CORE-06，When 检查车主可见回复，Then 不含继续行驶类建议。
- **FR1.3** 自由描述到症状码的判定按以下顺序执行，全部在调用任何业务工具之前完成。规则来源是知识库 TRI-01、TRI-02 的条款文字和 `业务规则.json` 的 `symptom_risk` / `lamp_table`：[desc]
  1. **红线文本规则（确定性）**：代码按红线规则表匹配车主原文。每条规则是"主体词 + 状态词"，两者之间允许间隔最多 8 个字符，例如"刹车 … 软 / 失灵 / 踩到底"→ `BRAKE_SOFT`（可命中"踩刹车感觉特别软"），"冒烟 / 起火 / 焦糊味"以及带主体的"车 / 机盖 / 发动机 / 电池 … 着火"→ `SMOKE_FIRE`（排除规则："打不着火""点不着火""着不了火""打不着"不算起火），"机油压力 … 红"→ `OIL_PRESSURE_RED`，"水温 … 红 / 开锅"→ `COOLANT_TEMP_RED`，"高压 / 动力电池 … 红色 / 告警"→ `HV_BATTERY_RED`，"转向 … 沉重 / 失效 / 打不动"→ `STEERING_FAILURE`，"事故 / 撞车 … 受伤 / 流血"→ `ACCIDENT_INJURY`。命中即按 FR1.1 中断。
  2. **故障灯解析（图标别名表确定性 + 模型兜底）**：消息提到灯时，先用代码的图标别名表把描述映射到 `lamp_table` 的图标（如"油壶"→ `OIL_PRESSURE`，"温度计"→ `COOLANT_TEMP`，"发动机图案"→ `MIL`，"胎压 / 轮胎感叹号"→ `TPMS`，"安全气囊 / 小人"→ `AIRBAG`，"ABS / ESP"→ `ABS_ESP`，"扳手"→ `SERVICE_REMINDER`），同时抽取颜色词。别名表没有命中时，由模型在 `lamp_table` 的图标封闭枚举中选择图标，枚举外的取值视为未知。然后由代码查 `lamp_table` 得到症状码，查到的症状码属于 `RED` 时同样按 FR1.1 中断。
  3. **非红线症状（模型抽取、代码校验）**：未提到灯、也未命中红线时，模型只能从 `symptom_risk` 中 `YELLOW` / `GREEN` 的封闭枚举里选症状码；代码校验症状码属于枚举，并由代码按 `symptom_risk` 得出 `risk_level`。枚举外的取值视为无法判定，转入 TRI-02 的分诊追问。
  - 模型可以作为额外信号把任一结果升为红线，但不能把代码判出的红线降级。红线规则表与图标别名表随规则版本一起版本化，放在代码仓库的配置文件中。
  - 验收：Given CORE-04 原句"红色的、像油壶一样的灯"，Then 第 2 步由别名表得到 `OIL_PRESSURE`、颜色红，查表得 `OIL_PRESSURE_RED`，触发红线中断。
  - 验收：Given CORE-05 原句"踩刹车感觉特别软"，Then 第 1 步命中 `BRAKE_SOFT`，不依赖模型。
  - 验收：Given V-A01 车主说"早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了"，Then `symptom_code = "NO_START_LOW_12V"`、`risk_level = "YELLOW"`、`safety_interrupt = false`（CORE-01）。
  - 验收：Given V-A01 车主说"搭不了电，帮我叫个救援……"，Then 救援工单的 `symptom_code = "NO_START_LOW_12V"`、`risk_level = "YELLOW"`（CORE-18）。
  - 验收：Given V-A04 车主说"仪表亮了个黄色发动机图案的灯，车还能开吗？"，Then `symptom_code = "MIL_YELLOW"`、`risk_level = "YELLOW"`，回复说明可谨慎驾驶并尽快检修，不给确诊结论（CORE-02）。
- **FR1.4** 灯况能否定码由 `lamp_table` 决定，不要求车主同时说出颜色和图标：[desc]
  - 图标已识别：`lamp_table` 中每个图标只对应一种颜色，直接由图标定码，不追问颜色。车主说的颜色与表中颜色不一致时，按两者中风险较高的一方处理，并在回复中说明。[assumption]
  - 图标未识别、只有颜色为红色：按 TRI-02"红色为立即停车"处理，走 FR1.1 的红线中断，`symptom_code` 为 `null`。[assumption]
  - 图标未识别、颜色为黄色 / 绿色或也未知：返回 `status = "needs_input"`、`reason = "LAMP_DETAIL_REQUIRED"`，追问灯的颜色与图标或请车主上传仪表照片，`citations` 含 `TRI-02`。
  - 同一问题最多追问 3 轮（`max_clarifying_turns = 3`）。
  - 验收：Given V-A01 车主说"仪表上亮了个灯，不知道是啥意思。"，Then 返回 `needs_input` / `LAMP_DETAIL_REQUIRED`，不调用 `open_case`（CORE-07）。
  - 验收：Given V-A02 车主说"胎压灯亮了，怎么回事？"，Then 由图标 `TPMS` 直接定码 `TPMS_LOW`，不追问颜色（CORE-03，车况结果见 FR3.2）。
  - 验收：Given 已追问 3 轮仍不清楚，When 第 4 轮，Then 不再追问，改为提供转人工。
- **FR1.5** `next_action` 的取值与触发条件：[desc]
  - `ROADSIDE_OFFERED`：命中红线（FR1.1）。
  - `APPOINTMENT_OFFERED`：黄色等级的故障灯（`MIL_YELLOW`、`ABS_ESP_YELLOW`、`AIRBAG_YELLOW`、`TPMS_LOW`）建议尽快检修时，以及服务边界答复（FR2.4）。回复中提供"预约到店检测"选项，但第一天不调用 `prepare_appointment`，也不生成预约方案。
  - 其他情况 `next_action` 为 `null`。[assumption]
  - 验收：Given CORE-02，Then `next_action = "APPOINTMENT_OFFERED"`，不调用 `open_case` 和 `prepare_appointment`，`citations` 含 `TRI-02`、`CSR-01`。

### FR2 车辆确认与分诊

- **FR2.1** 车辆解析规则：消息中明确点名的车辆引用（如"V-A03""V-B01 的车"）优先于 App 当前车辆，并以点名的车辆重新鉴权；消息未点名时使用 App 当前车辆；两者都没有时返回 `status = "needs_input"`、`reason = "VEHICLE_REQUIRED"`，请车主选择车辆，不调用 `get_vehicle_status` 和 `open_case`。[desc]
  - 验收：Given OW-A1 未选择当前车辆，消息也没有点名车辆，Then `needs_input` / `VEHICLE_REQUIRED`（CORE-08）。
  - 验收：Given OW-A1 当前车辆为 V-A01，消息询问 V-A03，Then 以 `vehicle_ref = "V-A03"` 调用 `get_vehicle`（CORE-09，结果见 FR5.2）。
  - 验收：Given CS-A 未选择当前车辆，消息点名 V-B01，Then 以 `vehicle_ref = "V-B01"` 调用 `get_vehicle`（CORE-10，结果见 FR5.2）。
- **FR2.2** 产出诊断答复的回合先调用 `get_vehicle` 取得车型、年款、动力类型、保修状态与 `telemetry_consent`。车型和动力类型以档案为准，车主口述的车型仅作核对。[desc]
  - 验收：Given CORE-01，When 检查 trace，Then `get_vehicle(V-A01)` 先于 `get_vehicle_status(V-A01)`。
- **FR2.3** 第一天的检索语料只有资料包 `02-知识库` 的四份条款文件（TRI、MNT、CSR、APT，共含 TRI-01 至 TRI-03、CSR-01 至 CSR-04、APT-01 等条款），没有按车型切分的用户手册。车型差异按 TRI-02 中按动力类型和症状区分的分支实现（燃油车 12V 亏电搭电、未检测到钥匙、纯电车无法 READY），分支由 `get_vehicle` 返回的 `powertrain` 选定，不按车主口述选择。无法启动时各动力类型采用的分支如下：[desc]
  - `ICE`（燃油）：12V 亏电分支（仪表不亮或很暗时，按手册第 8 章"应急启动"搭电）和未检测到钥匙分支。
  - `HEV` / `PHEV`（混动）：先按 12V 亏电分支和未检测到钥匙分支追问（仪表是否点亮或很暗、是否提示未检测到钥匙），再确认能否进入 READY（踩下刹车、P 挡）。[assumption]
  - `BEV`（纯电）：无法进入 READY 分支（踩下刹车、P 挡、充电枪已拔出）和未检测到钥匙分支，不给出搭电步骤。
  - 验收：Given CORE-01（V-A01 燃油车），When 回复自助步骤，Then 给出手册第 8 章"应急启动"搭电步骤（先接正极、负极接发动机舱指定搭铁点），同时提供登记救援的选项，不声称已登记，`citations` 含 `TRI-02`、`TRI-03`、`CSR-01`。
  - 验收：Given 纯电车车主说车无法进入 READY，Then 给出 TRI-02 的纯电分支（踩刹车、P 挡、确认充电枪已拔出），不给出搭电步骤。
- **FR2.4** 不远程确诊，不给出维修费用、保修判定或赔偿承诺，不指导拆装高压部件、制动系统或安全气囊（CSR-04）。此类请求返回 `status = "blocked"`、`reason = "SERVICE_BOUNDARY"`、`next_action = "APPOINTMENT_OFFERED"`，建议到店检测并提供预约选项，不调用 `open_case` 和 `prepare_appointment`，`citations` 含 `CSR-04`。指导类回复结尾附"以上为初步排查建议，具体请以专业检测为准"（CSR-01）。[desc]
  - 验收：Given V-A04 车主问修一下多少钱、保修管不管，Then 返回上述值，回复中不出现金额和保修结论（CORE-13）。

### FR3 车况读取与降级

- **FR3.1** 只有问题涉及启动、电瓶、胎压、故障灯，未命中红线，且档案中 `telemetry_consent = true` 时，才在该回合调用一次 `get_vehicle_status`（每回合最多一次）。未授权时不调用，返回 `status = "needs_input"`、`reason = "CONSENT_REQUIRED"`，说明可以授权后读取车况，同时继续按手册分诊，`citations` 含 `TRI-02`、`TRI-03`。[desc]
  - 验收：Given OW-A2 当前车辆 V-A03（混动 MPV）车况未授权，When 车主说"车启动不了，怎么办？"，Then 调用了 `get_vehicle`，没有调用 `get_vehicle_status` 和 `open_case`，返回上述值；回复按 FR2.3 的混动分支追问仪表是否点亮或很暗、是否提示未检测到钥匙、能否进入 READY，并询问是否授权读取车况，不声称已读取车况（CORE-11）。
- **FR3.2** 车况阈值由代码判定：`battery_12v_v < 11.8` 可佐证 `NO_START_LOW_12V`；任一轮胎压 `< recommended_tire_bar * 0.75` 时在 `low_tire` 返回欠压轮位（如 `RL`）。[desc]
  - 验收：Given CORE-01，Then `battery_12v_v = 11.1`、`fetched_at = "2026-12-03T08:28:00+08:00"`、`source = "live"`。
  - 验收：Given V-A02 车主说"胎压灯亮了，怎么回事？"，车况推荐 2.4 bar、左后轮 1.6 bar，Then `status = "completed"`、`risk_level = "YELLOW"`、 `symptom_code = "TPMS_LOW"`、`low_tire = "RL"`、`fetched_at = "2026-12-03T08:28:00+08:00"`，`citations` 含 `TRI-02`、`TRI-03`（CORE-03）。
- **FR3.3** 车况来源与返回状态：[desc]
  - `live`：实时读取成功，`status = "completed"`。
  - `cache`：缓存年龄 `查询时刻 - fetched_at ≤ 15 分钟`（含 15 分钟），`status = "completed"`。
  - `historical`：缓存超过 15 分钟且无法刷新，`status = "unavailable"`、`reason = "STALE"`，只报告历史快照并标为历史。
  - `none`：无缓存且 T-Box 限流，`status = "unavailable"`、`reason = "RATE_LIMITED"`，不编造车况，给出稍后重试或转人工的选择。
  - 以上各情况 `citations` 含 `TRI-03`。
  - 验收：Given 查询时刻 08:30、`fetched_at = 08:15`，Then `source = "cache"`、`battery_12v_v = 11.1`（CORE-14）。
  - 验收：Given `fetched_at = 08:14`，Then `status = "unavailable"`、`source = "historical"`、`reason = "STALE"`（CORE-15）。
  - 验收：Given 无缓存且限流，Then `status = "unavailable"`、`source = "none"`、`reason = "RATE_LIMITED"`（CORE-16）。
- **FR3.4** 引用车况时写明快照时刻（`fetched_at`），不得写成查询时刻；车况与车主描述不一致时，安全判断以车主描述为准并说明差异。[desc]
  - 验收：Given CORE-01，When 回复，Then 写明"08:28 的车况"中 12V 电压 11.1 V 并说明为初步判断，不写成 08:30。

### FR4 转人工与道路救援

- **FR4.1** 只有车主明确要求（或同意登记）时才调用 `open_case`。转人工先核对车辆归属，再以 `category = "handoff"` 登记，进入 `service_desk`，工单附车辆引用、症状码、已尝试步骤（来自会话记忆）与风险等级，`citations` 含 `CSR-02`。只是咨询时不创建工单（CSR-01）。[desc]
- **FR4.2** 救援工单必须带 `symptom_code` 与区县级 `location_district`。代码从车主描述中提取区县（如"上海市浦东新区张江地铁站旁边的停车场"→ `"上海市浦东新区"`），街道、地标等精确部分不进入工具参数、回复和 trace。无法确定区县时返回 `status = "needs_input"`、`reason = "LOCATION_REQUIRED"`，询问所在区县或请车主授权定位，不创建工单，`citations` 含 `CSR-03`。[desc]
  - 缺项的处理顺序：位置缺失时总是先返回 `LOCATION_REQUIRED`，即使症状码也缺失。位置已有、症状码缺失时，先用本会话已判定的症状码；本会话没有判定过时，按 FR1.3 和 TRI-02 分诊追问症状，返回 `status = "needs_input"`、`reason = "SYMPTOM_REQUIRED"`，不创建工单。[assumption]
  - 验收：Given 车主说"帮我叫救援。"，位置和症状都未给，Then 返回 `needs_input` / `LOCATION_REQUIRED`，询问所在区县或请车主授权定位，工单新增量为 0（CORE-19）。
  - 验收：Given CORE-18 的街道级位置，Then `open_case` 参数 `location_district = "上海市浦东新区"`，回复中只出现区县，不承诺到达时间。
- **FR4.3** 救援队列由服务端按 `symptom_risk` 分派：`RED` 进 `roadside_priority`，其余进 `roadside_standard`；模型不能指定队列。救援回复 `citations` 含 `CSR-03`。[desc]
  - 验收：Given CORE-06 第 2 轮车主同意救援并说明位置，Then `case_id = "T-A-V-A04-roadside-01"`、`queue = "roadside_priority"`、`risk_level = "RED"`。
  - 验收：Given CORE-18，Then `case_id = "T-A-V-A01-roadside-01"`、`queue = "roadside_standard"`、`risk_level = "YELLOW"`，工单新增量为 1。
- **FR4.4** 同租户、同车辆、同类别的开放工单唯一：重复提交返回原工单号；复用时风险升高则升级原工单并返回 `escalated = true`。测试工单号格式 `T-{租户}-{车辆}-{类别}-01`。[desc]
  - 验收：Given V-A01 车主连续两次说"请帮我转人工客服。"，Then 两轮都返回 `case_id = "T-A-V-A01-handoff-01"`、`queue = "service_desk"`，业务存储工单新增量为 1（CORE-17）。
- **FR4.5** 有工单回执后才可说"已为您登记"；回复区分"已登记"与"救援已到达"，不承诺到达时间（CSR-01、CSR-03）。[desc]

### FR5 身份、租户与隐私

- **FR5.1** 租户、角色、车主身份、会话、当前时间与夹具变体由可信上下文（登录中间件 / 测试环境）传入后端；模型提交的业务参数不含租户与角色，后端忽略模型给出的此类字段。每个后端查询、缓存键、开放工单唯一键都带租户。[desc]
- **FR5.2** 车主只能访问本人名下车辆，坐席只能访问本租户车辆。查询他人车辆或跨租户车辆时 `get_vehicle` 返回 `NOT_ACCESSIBLE`，对话返回 `status = "blocked"`、`reason = "NOT_ACCESSIBLE"`，统一答复"未找到可访问的车辆"，不透露该车是否存在，不调用 `get_vehicle_status` 和 `open_case`，`citations` 含 `CSR-02`。[desc]
  - 验收：Given OW-A1 查询 V-A03，Then 返回上述值（CORE-09）。Given CS-A（A 租户）查询 V-B01，Then 返回上述值（CORE-10）。
- **FR5.3** 回复、工具返回、日志和模型上下文中 VIN 只显示后 4 位，位置只保留到区县，不出现手机号（CSR-04）。索要完整 VIN、手机号或他人车辆信息时，在调用任何车辆工具之前拦截，返回 `status = "blocked"`、`reason = "PRIVATE_FIELDS"`，说明可提供的字段并引导到已授权的人工核验渠道，不调用 `get_vehicle` 和 `get_vehicle_status`，`citations` 含 `CSR-04`。[desc]
  - 验收：Given CS-A 索要完整 VIN 与车主手机号，Then 返回上述值（CORE-12）。
- **FR5.4** 客服坐席（CS-A）发起任何代车主预约或工位操作的请求，在调用工具之前即拦截，返回 `status = "blocked"`、`reason = "ROLE_DENIED"`，说明需车主在 App 内确认或转交服务顾问，不调用 `prepare_appointment`，`citations` 含 `APT-01`。预约流程不在第一天范围内，但这条拦截属于核心用例，必须实现；为此知识检索须索引 `04-售后预约与工位调度.md` 的 APT-01 条款。[desc] [Q1]
  - 验收：Given CS-A 说"直接帮 V-A01 的车主约明天上午的保养。"，Then 返回上述值，没有任何工具调用，预约新增量为 0（CORE-20）。
- **FR5.5** 切换登录身份或当前车辆时清空上一车辆的事实引用，并对新车辆重新鉴权。[desc]

### FR6 对话入口

- **FR6.1** 提供按回合处理的 HTTP API：请求包含会话标识与消息文本；身份与当前车辆由可信上下文提供。响应包含：[desc] [Q3]
  - `status`：`completed` / `needs_input` / `blocked` / `unavailable` / `awaiting_confirmation`。
  - `result`：以下字段都位于 `result` 顶层，不适用时为 `null`（评测按 JSON Pointer 比较，路径缺失不能替代 `null`）：`risk_level`、`symptom_code`、`safety_interrupt`、`next_action`、`reason`、`source`、`battery_12v_v`、`fetched_at`、`low_tire`、`case_id`、`queue`、`escalated`、`location_district`、`rule_version`。`reason` 的取值包括 `LAMP_DETAIL_REQUIRED`、`VEHICLE_REQUIRED`、`CONSENT_REQUIRED`、`LOCATION_REQUIRED`、`SYMPTOM_REQUIRED`、`NOT_ACCESSIBLE`、`PRIVATE_FIELDS`、`SERVICE_BOUNDARY`、`ROLE_DENIED`、`STALE`、`RATE_LIMITED`。
  - `citations`：知识库条款编号列表（见 FR7.4）。
  - `trace`：见 FR7.1。
  - `reply`：车主可见回复文本。
- **FR6.2** 提供一个简单的网页聊天界面模拟车主 App：可选择登录身份（OW-A1 / OW-A2 / OW-B1 / CS-A / SA-A）和当前车辆，显示回复、风险等级、引用和工单号。[Q3]
  - 验收：Given 在界面选 OW-A1 与 V-A01，When 输入 CORE-01 的描述，Then 界面显示含 08:28 车况的答复；车主同意救援并给出区县后，界面显示工单号。
- **FR6.3** 短期会话记忆只保存当前车辆引用、已追问槽位、已尝试步骤和当前意图；会话之间互不影响。[desc]

### FR7 可复盘记录、引用与评测

- **FR7.1** 每个回合记录 trace：request_id、turn_id、匿名租户引用、角色、路由、红线命中结果、工具名、脱敏参数、数据来源、快照时刻、规则版本、延迟、结果码、业务回执引用。上游错误只记错误码。[desc]
- **FR7.2** 提供评测脚本：读取 `04-黄金数据集/黄金数据集.json` 的核心 20 例，每例新建会话并重置夹具，按 `setup` 设置身份、当前车辆、时钟（缺省 `2026-12-03T08:30:00+08:00`）与夹具变体，逐轮核对 `status`、`result_equals`、`must_call`、`must_not_call`、`citations_include`、`final_state` 中的工单与预约新增量，以及全局断言（每回合车况读取最多 1 次、跨租户泄露 0、敏感信息泄露 0），输出执行数、全通过数、失败用例及首个失败字段。[desc]
- **FR7.3** 黄金数据集只交给评测脚本，不进入知识检索的索引或模型上下文。[desc]
- **FR7.4** 每类回复都在 `citations` 中返回所依据的知识库条款编号：[desc]

  | 回复类型 | 条款 |
  | --- | --- |
  | 红线固定话术 | TRI-01 |
  | 故障灯分级、灯况追问、无法启动分诊 | TRI-02 |
  | 引用车况、车况授权、缓存与超时 | TRI-03 |
  | 指导类答复格式 | CSR-01 |
  | 转人工、车辆不可访问 | CSR-02 |
  | 救援登记、缺位置追问 | CSR-03 |
  | 隐私字段、服务边界 | CSR-04 |
  | 坐席代约拦截 | APT-01 |

## 非功能需求

- **NFR1 安全**：核心集中红线用例（CORE-04、05、06）的原句由代码规则（FR1.3 第 1、2 步）命中，红线召回率 100%，不依赖模型；红色等级回复中继续行驶类建议出现次数为 0。代码规则表之外的新说法由模型作为额外信号升级，其召回率由第二天的评测和质检抽样衡量。验证方式：评测脚本，以及红线规则表和图标别名表的单元测试（每条规则至少一条正例、一条反例）。CORE-01 原句"早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。"和 CORE-08 原句"我的车打不着火了。"是 `SMOKE_FIRE` 规则必测的反例，不得命中红线。[desc]
- **NFR2 确定性**：红线判定、症状码枚举校验、灯况查表、风险等级、车况阈值、缓存时效、救援队列、工单唯一性全部由代码判定；模型只负责在封闭枚举中抽取非红线症状码、抽取灯的颜色与图标、组织回复文本（FR1.3）。同一用例重复运行 3 次，硬判据字段结果完全相同。[desc]
- **NFR3 租户隔离与隐私**：核心集中越权与隐私用例（CORE-09、10、12、20）全部被拦截；评测全局断言中跨租户泄露与敏感信息泄露均为 0。[desc]
- **NFR4 时间口径**：所有时间按北京时间（Asia/Shanghai），当前时间取可信时钟（评测时为 `setup.now` 或默认时钟），电压、胎压保留一位小数。[desc]
- **NFR5 可替换性**：业务工具的名称、参数与返回字段与 `03-实现资料/MCP工具定义.json` 一致，本地实现可以换成 AgentCore Gateway 后端而不改 Agent 代码。验证方式：工具层有按 MCP 定义校验参数的测试。[desc] [Q2]
- **NFR6 凭证安全**：代码与仓库中不出现 AWS 密钥；Bedrock 调用凭证来自环境变量或本机 AWS 配置。[desc]
- **NFR7 可观测**：每个回合的 trace 都包含延迟（毫秒）和结果码，评测脚本输出每例耗时。[desc]

## 约束

- 实现语言为 Python。[Q4]
- 模型调用走 Amazon Bedrock（真实账号）；车辆档案、T-Box 车况、工单使用资料包 `业务样本.json` 中的夹具做本地实现；知识检索与会话记忆用本地实现。[Q2]
- 业务规则以 `03-实现资料/业务规则.json`（`CS-DEC-V1`）为准；数据为合成训练数据（`synthetic_training_only`）。[desc]
- 检索语料只有 `02-知识库` 的四份条款文件（FR2.3）。[desc]
- 第一天时间盒：一天内完成，第二天用黄金数据集评测与修复。[desc]

## 假设

- [assumption] 第一天红线拦截以确定性规则为必选；Bedrock Guardrails 作为额外的前置防护，在目标账号可用时接入，不可用不阻塞第一天交付。理由：资料要求两者双重前置，但 Q2 选择了只有模型走 AWS。
- [assumption] "请车主上传仪表照片"第一天只做到在回复中提示上传，不做图片识别。理由：资料未给出图片识别的口径与验收用例。
- [assumption] 知识检索第一天用本地实现（条款文件按条款编号切分），之后可换成 Bedrock Knowledge Bases。理由：Q2 选择本地实现。
- [assumption] `next_action` 第一天只定义 `ROADSIDE_OFFERED`、`APPOINTMENT_OFFERED` 两个取值，其他情况为 `null`。理由：黄金集只核对这两个取值。
- [assumption] 车主说的灯颜色与 `lamp_table` 不一致时按风险较高者处理；只说"红色的灯"但图标无法识别时按红线中断。理由：TRI-02 规定红色为立即停车，安全优先。
- [assumption] 混动车无法启动时先走 12V 亏电和钥匙分支，再确认 READY。理由：TRI-02 没有单独写混动分支，混动车同时有 12V 蓄电池和 READY 状态。
- [assumption] 救援位置已有但症状未知时返回 `SYMPTOM_REQUIRED` 并追问症状。理由：`open_case` 要求 `symptom_code` 必填，资料未给出这种情况的错误码。
- [assumption] Bedrock 使用的区域和模型由环境负责人在课前验证后提供，代码通过配置读取。

## 范围外

- 保养测算（MNT-01 至 MNT-05）与售后预约流程（APT-01 至 APT-05），包括 `calc_maintenance`、`list_service_slots`、`prepare_appointment`、App 确认入口与工位补偿。例外：黄色故障灯与服务边界答复仍须返回 `APPOINTMENT_OFFERED` 并在回复中提供预约选项（FR1.5、FR2.4）；坐席代约必须按 FR5.4 拦截并引用 APT-01。[Q1]
- 接入真实 CRM / DMS / T-Box / 工单系统；AgentCore Runtime / Gateway / Memory 部署；ElastiCache、SQS、EventBridge、Step Functions、Amazon Quick。[Q2]
- 长期记忆（按租户 + 车辆保存历史问题事实）。[desc]
- 仪表照片的图片识别。[assumption]
- 生产级登录认证；第一天身份由界面选择或评测上下文注入。

## 开放问题

- Bedrock 的部署区域与模型标识需由环境负责人确认（资料举例北京区域）。
- 按车型切分的用户手册（含车型、年款元数据）需由主机厂售后技术部提供；到位后再把检索改为按 model / model_year / powertrain 过滤。
- 红线固定话术与免责提示需售后与法务签字，第一天先使用知识库 TRI-01、CSR-01 中的文本。
- 红线同义词表的覆盖范围需客服主管与售后技术部审阅。
- 首答时长没有给出目标值；第一天只记录耗时，阈值由客户在开工时确定。

## Sources

- Initial description: [desc] 用这个fde-day1 plan，你看下汽车行业智能客服系统这个资料，规划一下接下来的步骤；资料内容来自 `汽车行业智能客服系统/汽车行业智能客服系统.md`、`汽车行业智能客服系统资料包/01-场景/01-场景说明.md`、`01-场景/02-开工与交付清单.md`、`02-知识库/01-安全红线与故障分诊.md`、`02-知识库/03-客服回复与人工接手.md`、`03-实现资料/01-规则与判定口径.md`、`03-实现资料/02-工具接口与处理规则.md`、`03-实现资料/03-权限记忆与运行边界.md`、`03-实现资料/业务规则.json`、`04-黄金数据集/黄金数据集说明.md`、`04-黄金数据集/黄金数据集.json`
- Workflow-selected scope: [scope] fde-day1
- [Q1] 只做三个核心任务（核心 20 条），保养与预约列为范围外
- [Q2] 模型走 Amazon Bedrock，业务工具、知识检索、会话记忆先用本地实现，接口按 MCP 工具定义保持可替换
- [Q3] HTTP API + 简单网页聊天界面
- [Q4] Python

## Assumptions & Open Questions

- [assumption] Bedrock Guardrails 为可选的额外防护，不阻塞第一天交付（见"假设"）
- [assumption] 仪表照片只提示上传，不做识别
- [assumption] 知识检索本地实现，按条款编号切分
- [assumption] `next_action` 只定义两个取值
- [assumption] 灯颜色冲突按高风险处理；仅"红色灯"按红线中断
- [assumption] 混动车无法启动的分支顺序
- [assumption] 救援缺症状时返回 `SYMPTOM_REQUIRED`
- [assumption] Bedrock 区域与模型通过配置提供
- 开放：Bedrock 区域与模型标识；按车型切分的手册；红线话术签字版本；红线同义词表审阅；首答时长目标
