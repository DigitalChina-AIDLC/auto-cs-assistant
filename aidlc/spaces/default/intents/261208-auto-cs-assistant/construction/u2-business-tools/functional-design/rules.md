# 业务规则：U2 u2-business-tools

依据：`inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/domain-design/components.md`；项目资料 TRI-03、CSR-02、CSR-03、`01-规则与判定口径.md`、`02-工具接口与处理规则.md`、`业务规则.json`、`业务样本.json`。

```yaml
rules:
  # BR1 调用上下文与工具层
  - id: BR1.1
    statement: 每次工具调用都必须带 ToolContext；ToolContext 缺失或校验失败时，统一返回 NOT_ACCESSIBLE，不透露车辆是否存在。
    category: authorization
    applies_to: ToolGateway
    trigger: 每次工具调用
    logic: >
      进程内模式：从 MCP 请求的 _meta 中读取 ToolContext。
      部署模式：从 Gateway 转发的令牌声明中读取，并校验签名和有效期。
      租户和角色只从 ToolContext 读取。部署模式下出现 fixture_variant 或 now 时，按校验失败处理。
    violation: 返回 NOT_ACCESSIBLE，并在 trace 中记下结果码 CONTEXT_INVALID
    source: FR9.1
  - id: BR1.2
    statement: 工具入参按 MCP工具定义.json 的 schema 校验，拒绝额外字段。
    category: validation
    applies_to: ToolGateway
    trigger: 每次工具调用
    logic: 入参缺少必填字段、出现额外字段、枚举值不合法时，返回 INVALID_ARGUMENT
    violation: 返回 INVALID_ARGUMENT
    source: FR9.1
  - id: BR1.3
    statement: 核心范围只注册 get_vehicle、get_vehicle_status、open_case 三个工具。
    category: constraint
    applies_to: ToolGateway
    trigger: 服务启动
    logic: 其余工具（calc_maintenance、list_service_slots、prepare_appointment）不注册
    violation: 不适用
    source: FR9.1

  # BR2 车辆档案
  - id: BR2.1
    statement: 读取车辆前先调用 U1 的 check_vehicle_access；车辆不存在和没有权限时返回同一个 NOT_ACCESSIBLE。
    category: authorization
    applies_to: VehicleService
    trigger: get_vehicle，以及其他服务读取车辆时
    logic: vehicle = adapter.find(vehicle_ref)，可能为 None；decision = check_vehicle_access(actor, vehicle)；不允许访问时返回 NOT_ACCESSIBLE
    violation: 返回 NOT_ACCESSIBLE
    source: FR7.1
  - id: BR2.2
    statement: 返回的车辆档案只含公开字段，VIN 已脱敏。
    category: policy
    applies_to: Vehicle
    trigger: get_vehicle 返回时
    logic: 只返回 entities.md 中列出的公开字段；brand 从车型名称前缀推导（XX 或 YY）
    violation: 不适用
    source: FR7.3

  # BR3 车况
  - id: BR3.1
    statement: 车辆未授权车况时，返回 CONSENT_REQUIRED。
    category: authorization
    applies_to: TelemetryService
    trigger: get_vehicle_status
    logic: 先按 BR2.1 校验访问权限，再检查 telemetry_consent；为 false 时返回 CONSENT_REQUIRED，不读取 T-Box
    violation: 返回 CONSENT_REQUIRED
    source: FR4.1
  - id: BR3.2
    statement: 每个回合最多尝试一次实时读取。
    category: constraint
    applies_to: TelemetryService
    trigger: get_vehicle_status
    logic: 按 (tenant, turn_id) 计数。同一回合内第二次调用不再访问 T-Box，直接返回第一次的结果
    violation: 不适用
    source: FR4.3
  - id: BR3.3
    statement: 实时读取成功时，返回 source=live，并写入缓存。
    category: policy
    applies_to: TelemetryService
    trigger: T-Box 正常返回
    logic: 返回快照，source=live，fetched_at 取快照自带的时刻；按 telemetry:{tenant}:{vehicle_ref} 写入缓存
    violation: 不适用
    source: FR4.3
  - id: BR3.4
    statement: 实时读取失败时，按缓存年龄降级。
    category: calculation
    applies_to: TelemetryService
    trigger: T-Box 超时或限流
    logic: >
      age = now - cached_at，now 取可信时钟。
      age 小于等于 15 分钟（cache_ttl_minutes_inclusive）：source=cache，fetched_at=cached_at。
      age 大于 15 分钟：source=historical，reason=STALE，fetched_at=cached_at。
      没有缓存：source=none，reason 取上游错误，限流为 RATE_LIMITED，超时为 TIMEOUT。
    violation: 不适用
    source: FR4.3
  - id: BR3.5
    statement: 车况判据随快照一起返回。
    category: calculation
    applies_to: TelemetrySnapshot
    trigger: 有快照数据时
    logic: battery_low = battery_12v_v 小于 11.8；low_tire 取胎压低于 recommended_tire_bar 乘以 0.75 的轮位中数值最低的一个；阈值都从 U1 RuleSet 读取
    violation: 不适用
    source: FR4.2
  - id: BR3.6
    statement: fetched_at 是快照的抓取时刻，不是查询时刻。
    category: constraint
    applies_to: TelemetrySnapshot
    trigger: 每次返回
    logic: 禁止把 now 写入 fetched_at
    violation: 不适用
    source: FR4.4

  # BR4 工单
  - id: BR4.1
    statement: 建单前先按 BR2.1 核对车辆归属。
    category: authorization
    applies_to: CaseService
    trigger: open_case
    logic: 车辆不可访问时返回 NOT_ACCESSIBLE，不建单
    violation: 返回 NOT_ACCESSIBLE
    source: FR6.1
  - id: BR4.2
    statement: 同一租户、车辆、类别下只有一张未关闭的工单；重复提交返回原工单。
    category: constraint
    applies_to: Case
    trigger: open_case
    logic: 已有 open 工单时，reused=true，返回原 case_id；没有时新建，测试编号为 T-{tenant}-{vehicle_ref}-{category}-NN，NN 从 01 开始
    violation: 不适用
    source: FR6.2
  - id: BR4.3
    statement: 复用工单时，如果风险等级升高，就升级原工单。
    category: policy
    applies_to: Case
    trigger: 复用已有工单
    logic: 新风险等级高于原等级（RED 高于 YELLOW 高于 GREEN）时，更新 risk_level 和 queue，escalated=true；救援工单按 BR4.5 重新分派队列
    violation: 不适用
    source: FR6.2
  - id: BR4.4
    statement: 救援工单必须带区县级位置。
    category: validation
    applies_to: CaseService
    trigger: category=roadside
    logic: location_district 为空时返回 LOCATION_REQUIRED，不建单；有值时先调用 U1 的 mask_location，只保留到区县再保存
    violation: 返回 LOCATION_REQUIRED
    source: FR6.3
  - id: BR4.5
    statement: 风险等级由服务端根据症状码确定，并按等级分派队列。
    category: calculation
    applies_to: Case
    trigger: open_case
    logic: >
      risk_level = U1 RuleSet 中 symptom_code 对应的等级。
      symptom_code 为 OTHER 或为空时，取 GREEN。
      调用方随请求传入 risk_hint=RED 时（U1 已判定为红线），以 RED 为准。
      category=handoff 进入 service_desk。
      category=roadside 时，RED 进入 roadside_priority，其他进入 roadside_standard。
    violation: 不适用
    source: FR2.4
  - id: BR4.6
    statement: 工单回执只表示已登记，不表示救援已到达。
    category: policy
    applies_to: CaseReceipt
    trigger: open_case 返回
    logic: 回执中只有 case_id、queue、risk_level、escalated、reused，不包含到达时间或调度状态
    violation: 不适用
    source: FR6.4
  - id: BR4.7
    statement: 部署模式下，工单写入后发送一条消息到 SQS 队列，供坐席和救援调度消费；进程内模式写入内存队列。
    category: policy
    applies_to: CaseService
    trigger: 新建或升级工单
    logic: 消息内容为 case_id、tenant、queue、risk_level、symptom_code、steps_tried、location_district，不包含手机号和完整 VIN；同一事件重复发送时，以 case_id 加事件类型作为去重键
    violation: 发送失败时，工单仍保存，并返回 error，交给调用方告知车主稍后由人工跟进
    source: FR6.1

  # BR5 夹具适配器
  - id: BR5.1
    statement: 夹具适配器从 业务样本.json 加载数据，每个用例开始时重置，同一用例的多轮之间共享状态。
    category: policy
    applies_to: FixtureRun
    trigger: 评测器调用 reset(variant, now)
    logic: 清空 cases、缓存和读取计数；按 variant 设置 T-Box 的行为：fresh_timeout、stale_timeout 为超时并使用对应的 cached_at，no_cache_429 为限流且没有缓存；未设置 variant 时，T-Box 返回样本中的 status
    violation: variant 不在已知列表中时，reset 报错
    source: FR9.2
  - id: BR5.2
    statement: 适配器接口与夹具实现分开定义，便于后续替换为 ISV 实现。
    category: constraint
    applies_to: BackendAdapters
    trigger: 设计约束
    logic: 定义 VehicleRecordPort、TelemetryPort、CaseQueuePort 三个接口，服务层只依赖这些接口
    violation: 不适用
    source: FR9.2
```

## 规则汇总

| 组 | 要点 |
|---|---|
| BR1 | ToolContext 必须存在；schema 严格校验；只注册三个工具 |
| BR2 | 统一的 NOT_ACCESSIBLE；只返回公开字段 |
| BR3 | 未授权返回 CONSENT_REQUIRED；每回合最多一次实时读取；按 live、cache、historical、none 降级；返回车况判据；fetched_at 为抓取时刻 |
| BR4 | 建单前核对归属；未关闭工单唯一；风险升高时升级；救援需要区县位置；服务端分派队列；回执只表示已登记；通过 SQS 分发 |
| BR5 | 夹具重置与变体；端口与实现分离 |

## Sources

- `inception/requirements-analysis/requirements.md`、`inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/domain-design/components.md`
- 项目资料：`02-知识库/01-安全红线与故障分诊.md`（TRI-03）、`02-知识库/03-客服回复与人工接手.md`、`03-实现资料/`
