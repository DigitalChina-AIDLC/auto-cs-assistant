# 功能规格：U2 u2-business-tools

依据：`inception/units-generation/unit-of-work.md`（U2）、`inception/units-generation/unit-of-work-story-map.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`。实体以 `entities.md` 为准，规则以 `rules.md` 为准。

本单元覆盖以下需求：FR2.4、FR4.1 至 FR4.4、FR6.1 至 FR6.4、FR7.1、FR7.3、FR9.1、FR9.2。

## 对外接口

MCP 工具（与 MCP工具定义.json 一致）：

| 工具 | 入参 | 成功返回 | 错误码 |
|---|---|---|---|
| get_vehicle | vehicle_ref | Vehicle 的公开字段 | NOT_ACCESSIBLE |
| get_vehicle_status | vehicle_ref | TelemetrySnapshot | NOT_ACCESSIBLE、CONSENT_REQUIRED；降级时不报错，source/reason 写明情况 |
| open_case | vehicle_ref、category、symptom_code、location_district、steps_tried，另加可选的 risk_hint | CaseReceipt | NOT_ACCESSIBLE、LOCATION_REQUIRED |

说明：
- `risk_hint` 只接受 `RED`，是 MCP 定义之外的扩展字段，用来把 U1 的红线判定传给服务端（BR4.5）。R-01 风险中提到的“OTHER 症状进普通队列”问题，就是靠这个字段解决的。
- 本地测试接口（进程内模式专用）：`reset(variant, now)`、`new_cases()`、`telemetry_attempts(turn_id)`。

## 工作流

### WF1 工具调用

1. 读取 ToolContext（BR1.1），校验入参（BR1.2）。
2. 交给对应的服务处理。
3. 把服务层的错误统一转换为 ToolError 返回。

### WF2 get_vehicle_status

```mermaid
flowchart TD
  A[调用] --> B{车辆可访问}
  B -- 否 --> X[NOT_ACCESSIBLE]
  B -- 是 --> C{已授权车况}
  C -- 否 --> Y[CONSENT_REQUIRED]
  C -- 是 --> D{本回合已读取过}
  D -- 是 --> E[返回本回合第一次的结果]
  D -- 否 --> F[实时读取 T-Box]
  F -- 成功 --> G[live 并写入缓存]
  F -- 失败 --> H{有缓存}
  H -- 否 --> I[none 加上游原因]
  H -- 是 --> J{缓存年龄不超过 15 分钟}
  J -- 是 --> K[cache]
  J -- 否 --> L[historical 加 STALE]
```

<!-- Text fallback: 先判断车辆是否可访问，不可访问返回 NOT_ACCESSIBLE；再判断是否已授权车况，未授权返回 CONSENT_REQUIRED；本回合已经读取过的，直接返回第一次的结果；否则实时读取 T-Box，成功返回 live 并写入缓存；失败时没有缓存返回 none 和上游原因；有缓存时，年龄不超过 15 分钟返回 cache，超过返回 historical 和 STALE。 -->

验证示例：
- fresh_timeout：缓存时刻 08:15，now 为 08:30，缓存年龄正好 15 分钟，返回 cache（CORE-14）。
- stale_timeout：缓存时刻 08:14，缓存年龄 16 分钟，返回 historical 和 STALE（CORE-15）。
- no_cache_429：返回 none 和 RATE_LIMITED（CORE-16）。
- 无变体：V-A01 返回 live，fetched_at 为 08:28，battery_12v_v 为 11.1，battery_low 为 true（CORE-01）。V-A02 返回 low_tire=RL（CORE-03）。

### WF3 open_case

1. 按 BR4.1 核对车辆归属。
2. category=roadside 时，按 BR4.4 校验位置。
3. 按 BR4.5 确定风险等级和队列。
4. 已有未关闭工单时，按 BR4.2 和 BR4.3 复用，必要时升级；否则新建。
5. 按 BR4.7 发送队列消息，然后返回回执。

验证示例：
- CORE-17：两次转人工都返回 T-A-V-A01-handoff-01，第二次 reused=true，新增工单数为 1。
- CORE-06 第 2 轮：车辆 V-A04，symptom_code=SMOKE_FIRE，位置“上海市浦东新区沪南公路边上”保存为“上海市浦东新区”，返回 T-A-V-A04-roadside-01、roadside_priority、RED。
- CORE-18：V-A01，NO_START_LOW_12V，返回 roadside_standard、YELLOW。
- CORE-19：没有位置，返回 LOCATION_REQUIRED，不建单。

### 工单状态

```mermaid
stateDiagram-v2
  [*] --> open: 新建
  open --> open: 复用或升级
  open --> closed: 坐席关闭
  closed --> [*]
```

<!-- Text fallback: 工单新建后处于 open 状态；复用或升级时仍为 open；由坐席关闭后变为 closed。核心范围内不实现关闭操作。 -->

## 实体关系（由 entities.md 派生）

```mermaid
erDiagram
  Vehicle ||--o{ TelemetrySnapshot : reports
  Vehicle ||--o{ Case : has
  FixtureRun ||--o{ Case : records
  SnapshotCacheEntry ||--|| TelemetrySnapshot : holds
```

<!-- Text fallback: 一台车有多张车况快照和多张工单；一次夹具运行记录多张工单；一条缓存记录保存一张快照。 -->

## 规则汇总（由 rules.md 派生）

见 rules.md 末尾的规则汇总表。BR1 是工具层，BR2 是车辆，BR3 是车况，BR4 是工单，BR5 是夹具。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-story-map.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`
- 项目资料：`02-工具接口与处理规则.md`、`业务样本.json`
