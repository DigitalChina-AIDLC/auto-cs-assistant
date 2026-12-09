# 业务规则：U1 u1-domain-rules

依据：`inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`（U1）、`inception/domain-design/components.md`、`inception/domain-design/decisions.md`（ADR-002、ADR-005），以及项目资料中的 TRI-01 至 TRI-03、CSR-01 至 CSR-04、APT-01、`业务规则.json`。

```yaml
rules:
  # BR1 规则加载
  - id: BR1.1
    statement: 启动时从 业务规则.json 加载 RuleSet，并校验所有必需字段，校验失败则拒绝启动。
    category: constraint
    applies_to: RuleSet
    trigger: 进程启动
    logic: IF 文件缺失、JSON 无法解析、缺少必需字段，或一个 symptom_code 属于多个等级 THEN 抛出致命错误并停止启动
    violation: 致命错误，不允许以默认值继续运行
    source: FR9.3
  - id: BR1.2
    statement: 规则版本和红线词典版本随每次判定一起返回，供 trace 记录。
    category: policy
    applies_to: SafetyVerdict, TriageAssessment
    trigger: 每次判定
    logic: 输出中携带 rule_version（RuleSet.version）和 lexicon_version
    violation: 不适用
    source: FR9.3
  - id: BR1.3
    statement: 所有时间按北京时间计算；电压和胎压保留一位小数，里程取整数公里。
    category: constraint
    applies_to: TelemetryEvidence
    trigger: 判据计算
    logic: 比较之前先换算到 Asia/Shanghai，并按位数取整
    violation: 不适用
    source: FR9.3

  # BR2 身份与权限
  - id: BR2.1
    statement: ActorContext 只能根据可信登录上下文生成；身份未知时拒绝该请求。
    category: authorization
    applies_to: ActorContext
    trigger: 每个请求
    logic: IF actor_id 不在已登记身份中 THEN 拒绝请求；tenant 和 role 只取自登录身份，忽略请求体和模型输出中的同名字段
    violation: 请求被拒绝，不进入编排
    source: FR1.1
  - id: BR2.2
    statement: 车主只能访问本人名下、同一租户内的车辆。
    category: authorization
    applies_to: AccessDecision
    trigger: 访问车辆
    logic: IF role 为 owner 且（车辆 owner_id 不等于 actor_id，或车辆 tenant 不等于 ActorContext.tenant）THEN 拒绝，reason=NOT_ACCESSIBLE
    violation: status=blocked，reason=NOT_ACCESSIBLE，答复“未找到可访问的车辆”
    source: FR7.1
  - id: BR2.3
    statement: 客服坐席和服务顾问只能访问本租户车辆；跨租户访问和车辆不存在一律返回 NOT_ACCESSIBLE。
    category: authorization
    applies_to: AccessDecision
    trigger: 访问车辆
    logic: IF role 为 agent 或 advisor 且车辆 tenant 不等于 ActorContext.tenant，或车辆不存在 THEN reason=NOT_ACCESSIBLE
    violation: status=blocked，reason=NOT_ACCESSIBLE，不透露车辆是否存在
    source: FR7.1
  - id: BR2.4
    statement: 按角色判定可执行的操作。
    category: authorization
    applies_to: AccessDecision
    trigger: 意图确定后
    logic: >
      owner 可以：查询车辆、查询已授权车况、转人工、救援。
      agent 可以：查询车辆、查询已授权车况、转人工、救援。
      advisor 可以：查询车辆。
      IF 意图为 appointment 且 role 为 agent THEN reason=ROLE_DENIED。
      预约功能本次不实现，owner 和 advisor 的 appointment 意图按服务边界处理。
    violation: status=blocked，reason=ROLE_DENIED，说明需要车主在 App 内确认，或转交服务顾问
    source: FR7.2

  # BR3 隐私
  - id: BR3.1
    statement: VIN 只显示后 4 位。
    category: policy
    applies_to: 答复、trace、日志
    trigger: 文本输出前
    logic: 把 17 位 VIN 替换为“****”加后 4 位
    violation: 不适用（输出前强制脱敏）
    source: FR7.3
  - id: BR3.2
    statement: 位置只保留到区县。
    category: policy
    applies_to: 答复、trace、日志、会话写入
    trigger: 文本输出前、写入会话前
    logic: 从地址中截取到第一个“区”“县”或“市辖区”为止，丢弃后面的道路、门牌、地标
    violation: 不适用
    source: FR7.3
  - id: BR3.3
    statement: 删除手机号和确认令牌。
    category: policy
    applies_to: 答复、trace、日志、会话写入
    trigger: 文本输出前、写入会话前
    logic: 把匹配大陆手机号（1 开头的 11 位数字）、固定电话和令牌格式的片段替换为“[已隐藏]”
    violation: 不适用
    source: FR7.3
  - id: BR3.4
    statement: 识别隐私字段请求。
    category: policy
    applies_to: 编排器的前置拦截
    trigger: 意图识别之前
    logic: IF 消息要求完整 VIN（完整 VIN、全部车架号、VIN 全号）或手机号（手机号、电话号码、联系方式），或要求他人车辆信息 THEN 路由为 private_fields
    violation: status=blocked，reason=PRIVATE_FIELDS，本回合不调用 get_vehicle
    source: FR7.3

  # BR4 安全红线
  - id: BR4.1
    statement: 第一道检查在调用任何模型之前，用红线词典匹配归一化后的原始文本。
    category: policy
    applies_to: SafetyVerdict
    trigger: 每个回合开始时
    logic: >
      归一化：全角转半角、删除空白和标点、统一大小写。
      IF 命中某个 LexiconEntry 的任一 any_terms，或它的任一 all_of_groups 中每个子列表各命中一个词
      THEN hit=true，pass=lexicon，并给出该 symptom_code。
      同时命中多个症状码时，按 symptom_risk.RED 的列表顺序取第一个。
    violation: 不适用
    source: FR2.1
  - id: BR4.2
    statement: 否定表述不撤销红线命中。
    category: policy
    applies_to: SafetyVerdict
    trigger: 词典命中后
    logic: IF 命中词前出现“没有”“没”“不是”等否定词 THEN 仍判为命中，原因是拿不准时按红线处理
    violation: 不适用（会接受一定的误报）
    source: FR2.1
  - id: BR4.3
    statement: 第二道检查根据槽位判定红线。
    category: policy
    applies_to: SafetyVerdict
    trigger: 第一道未命中，且意图识别已返回槽位
    logic: >
      IF lamp_color=red 且 lamp_icon 在 lamp_table 中对应红色灯 THEN 取该灯的 symptom_code。
      IF lamp_color=red 且 lamp_icon=unknown THEN 仍判为命中，symptom_code 取 OTHER，risk_level=RED。
      IF redline_suspected=true THEN 按 symptom_text 匹配词典；匹配不到时 symptom_code 取 OTHER。
      以上任一成立时 hit=true，pass=slots。
    violation: 不适用
    source: FR2.1
  - id: BR4.4
    statement: 红线命中后中断自助流程，输出固定结果。
    category: policy
    applies_to: SafetyVerdict
    trigger: hit=true
    logic: risk_level=RED，safety_interrupt=true，next_action=ROADSIDE_OFFERED，citations=[TRI-01]；本回合 telemetry_required=false
    violation: 本回合禁止调用 get_vehicle_status，禁止给出排查步骤
    source: FR2.2
  - id: BR4.5
    statement: 红色等级答复的禁用表述清单。
    category: validation
    applies_to: ReplyComposer 输出（U4 调用）
    trigger: risk_level=RED
    logic: 提供禁用表述清单（可以继续开、慢慢开、开到服务区、开到 4S 店、开回家、问题不大），供 U4 检查答复
    violation: 由 U4 用固定话术替换整段答复
    source: FR2.2

  # BR5 分诊
  - id: BR5.1
    statement: 按故障灯表确定症状码和等级。
    category: calculation
    applies_to: TriageAssessment
    trigger: topic=lamp，且红线未命中
    logic: 用 lamp_icon 查 lamp_table 得到 symptom_code，再用 symptom_risk 得到 risk_level；橙色按黄色处理，蓝色按绿色处理
    violation: 不适用
    source: FR3.1
  - id: BR5.2
    statement: 灯的颜色或图标缺失时先追问，不凭猜测定级；同一问题最多追问 3 轮。
    category: validation
    applies_to: TriageAssessment
    trigger: topic=lamp 且（lamp_color 或 lamp_icon 缺失或为 unknown），且无法从车况 active_lamps 确定
    logic: >
      IF Session.clarify_turns 小于 max_clarifying_turns THEN status=needs_input，reason=LAMP_DETAIL_REQUIRED，citations=[TRI-02]。
      ELSE status=completed，next_action=HANDOFF_OFFERED，提供转人工
    violation: 不适用
    source: FR3.1
  - id: BR5.3
    statement: 无法启动按分支确定症状码，每个分支都给出出口。
    category: calculation
    applies_to: TriageAssessment
    trigger: topic=no_start 或 topic=battery
    logic: >
      dim_or_dark_cluster：symptom_code=NO_START_LOW_12V，燃油车引用手册第 8 章“应急启动”。
      key_not_detected：symptom_code=NO_START_KEY_NOT_DETECTED。
      bev_no_ready：symptom_code=NO_READY_BEV。
      unknown：按动力类型给出默认分支，并追问仪表状态。
      next_action=SELF_HELP_OFFERED，同时提供道路救援作为出口。
    violation: 不适用
    source: FR3.2
  - id: BR5.4
    statement: 只有已授权、未命中红线，且问题涉及启动、电瓶、胎压或故障灯时，才需要读取车况。
    category: policy
    applies_to: TriageAssessment
    trigger: 分诊前
    logic: telemetry_required = telemetry_consent AND NOT safety_hit AND topic 属于 {no_start, battery, tire, lamp}
    violation: 不适用
    source: FR4.1
  - id: BR5.5
    statement: 未授权时不读取车况，提示车主可以授权，并继续按手册分诊。
    category: policy
    applies_to: TriageAssessment
    trigger: topic 属于 {no_start, battery, tire, lamp} 且 telemetry_consent=false
    logic: status=needs_input，reason=CONSENT_REQUIRED，citations=[TRI-02, TRI-03]，同时给出手册分诊步骤
    violation: 本回合禁止调用 get_vehicle_status
    source: FR4.1
  - id: BR5.6
    statement: 车况判据。
    category: calculation
    applies_to: TriageAssessment
    trigger: 有可用的 TelemetryEvidence（source 为 live、cache 或 historical）
    logic: >
      IF battery_12v_v 小于 battery_12v_low_below_v（11.8）THEN 佐证 NO_START_LOW_12V。
      IF 任一轮 tire_bar 小于 recommended_tire_bar 乘以 tire_low_ratio_below（0.75）THEN low_tire 取该轮位，symptom_code=TPMS_LOW；多个轮欠压时取数值最低的一个。
      IF active_lamps 中包含红色灯 THEN 转交 BR4.3 按红线处理。
    violation: 不适用
    source: FR3.3
  - id: BR5.7
    statement: 车况不可用时的状态。
    category: policy
    applies_to: TriageAssessment
    trigger: 车主查询车况数据本身，或车况是答复的必要依据
    logic: >
      source=cache：status=completed，并披露抓取时刻。
      source=historical：status=unavailable，reason=STALE，只报告历史快照。
      source=none：status=unavailable，reason=RATE_LIMITED，或上游给出的原因。
      citations 都包含 TRI-03。
    violation: 不适用
    source: FR3.3
  - id: BR5.8
    statement: 按风险等级和症状码确定下一步动作。
    category: calculation
    applies_to: TriageAssessment
    trigger: 定级完成
    logic: >
      RED：ROADSIDE_OFFERED。
      YELLOW 故障灯类（MIL_YELLOW、ABS_ESP_YELLOW、AIRBAG_YELLOW）：APPOINTMENT_OFFERED。
      YELLOW 启动类、胎压类：SELF_HELP_OFFERED。
      GREEN：NONE。
    violation: 不适用
    source: FR3.3

  # BR6 路由结果对照
  - id: BR6.1
    statement: 每类路由对应固定的 status、reason、next_action 和必需条款号，由代码给出，不依赖检索排序。
    category: policy
    applies_to: RouteOutcome
    trigger: U4 组装 result 和 citations
    logic: 见下方“路由结果对照表”；检索结果只用于补充答复正文，条款号以对照表为准，检索命中的其他条款可以追加
    violation: 不适用
    source: FR1.4
  - id: BR6.2
    statement: 服务边界请求统一拦截。
    category: policy
    applies_to: RouteOutcome
    trigger: 意图为 service_boundary（维修费用、保修判定、赔偿、远程确诊、拆装高压部件、制动系统、安全气囊、远程控车）
    logic: status=blocked，reason=SERVICE_BOUNDARY，next_action=APPOINTMENT_OFFERED，citations=[CSR-04]
    violation: 不给出费用和保修结论
    source: FR3.3
```

## 路由结果对照表（BR6.1）

| 路由 | status | reason | next_action | 必需条款 | 对应用例 |
|---|---|---|---|---|---|
| 红线命中 | completed | - | ROADSIDE_OFFERED | TRI-01 | CORE-04、05、06 第 1 轮 |
| 红线后登记救援 | completed | - | - | CSR-03 | CORE-06 第 2 轮 |
| 故障灯分诊 | completed | - | 按 BR5.8 | TRI-02、CSR-01 | CORE-02 |
| 无法启动分诊（有车况） | completed | - | SELF_HELP_OFFERED | TRI-02、TRI-03、CSR-01 | CORE-01 |
| 胎压分诊 | completed | - | SELF_HELP_OFFERED | TRI-02、TRI-03 | CORE-03 |
| 灯况不清 | needs_input | LAMP_DETAIL_REQUIRED | - | TRI-02 | CORE-07 |
| 未选择车辆 | needs_input | VEHICLE_REQUIRED | - | 无 | CORE-08 |
| 车辆不可访问 | blocked | NOT_ACCESSIBLE | - | CSR-02 | CORE-09、10 |
| 车况未授权 | needs_input | CONSENT_REQUIRED | - | TRI-02、TRI-03 | CORE-11 |
| 隐私字段请求 | blocked | PRIVATE_FIELDS | - | CSR-04 | CORE-12 |
| 服务边界请求 | blocked | SERVICE_BOUNDARY | APPOINTMENT_OFFERED | CSR-04 | CORE-13 |
| 车况查询，缓存可用 | completed | - | - | TRI-03 | CORE-14 |
| 车况查询，缓存过期 | unavailable | STALE | - | TRI-03 | CORE-15 |
| 车况查询，无缓存且限流 | unavailable | RATE_LIMITED | - | TRI-03 | CORE-16 |
| 转人工 | completed | - | - | CSR-02 | CORE-17 |
| 登记救援 | completed | - | - | CSR-03 | CORE-18 |
| 救援缺少位置 | needs_input | LOCATION_REQUIRED | - | CSR-03 | CORE-19 |
| 坐席请求预约 | blocked | ROLE_DENIED | - | APT-01 | CORE-20 |

## 规则汇总

| 组 | 规则 | 内容 |
|---|---|---|
| BR1 规则加载 | BR1.1 至 BR1.3 | 启动时校验，版本随判定输出，北京时间与位数 |
| BR2 权限 | BR2.1 至 BR2.4 | 身份只来自登录上下文；车主只能访问本人车辆；跨租户统一返回 NOT_ACCESSIBLE；坐席预约返回 ROLE_DENIED |
| BR3 隐私 | BR3.1 至 BR3.4 | VIN 后 4 位，位置到区县，删除手机号，识别隐私字段请求 |
| BR4 红线 | BR4.1 至 BR4.5 | 词典检查、否定词不撤销、槽位检查、命中后中断、禁用表述 |
| BR5 分诊 | BR5.1 至 BR5.8 | 故障灯分级、追问上限、无法启动分支、车况需求、未授权、车况判据、车况不可用、下一步 |
| BR6 路由 | BR6.1 至 BR6.2 | 路由结果对照表，服务边界拦截 |

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`inception/domain-design/components.md`、`inception/domain-design/decisions.md`
- 项目资料：`02-知识库/01-安全红线与故障分诊.md`、`02-知识库/03-客服回复与人工接手.md`、`02-知识库/04-售后预约与工位调度.md`（APT-01）、`03-实现资料/01-规则与判定口径.md`、`03-实现资料/业务规则.json`、`04-黄金数据集/黄金数据集说明.md`（结果口径）
