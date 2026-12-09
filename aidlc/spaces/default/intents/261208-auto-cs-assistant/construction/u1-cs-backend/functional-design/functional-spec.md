# 功能规格：u1-cs-backend

依据：`inception/units-generation/unit-of-work.md`、`unit-of-work-story-map.md`（本单元承担 FR1.1 至 FR7.4 中的 30 条子需求，FR6.2、FR7.2、FR7.3 与其他单元共担）、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`。实体见 `entities.md`，规则见 `rules.md`。本文件是工作流和状态机的唯一来源。

## 1. 回合主流程（TurnOrchestrator）

输入：session_id、消息原文。可信上下文从会话读取（BR5.1）。

1. **加载会话**：会话无效返回 401。turn_count 加 1。会话中已有的 symptom_code、risk_level 只作为本轮的默认值，不触发红线中断（BR1.8）。
2. **输入把关（RequestGuard）**：
   1. 脱敏原文，得到给模型用的文本（BR5.3）；
   2. 按区划表提取区县，先作为本轮值保存，到步骤 9 才写入会话；步骤 6 切换车辆时不会清掉本轮的区县（BR4.2、BR5.5）；
   3. 依次检查隐私字段（BR5.3）、坐席代约（BR5.4）、服务边界（BR2.4）。命中任一项时，先跑一次红线文本规则：命中红线就转步骤 3 的中断分支，否则带着拦截结果转步骤 9。
3. **红线文本规则（SafetyTriage）**：用原文在进程内匹配（BR1.1）。命中则写入 RED 结果，转步骤 9。
4. **模型抽取（ModelAdapter）**：用脱敏文本在封闭枚举中抽取 intent、灯的颜色与图标、非红线症状码、点名的车辆引用。调用失败或超时时，各字段一律视为未知。
5. **灯况与症状判定（SafetyTriage）**：
   - 提到灯：按 BR1.3、BR1.4 定码；结果为 RED 时转中断分支；无法定码时按 BR1.5 处理，转步骤 9。
   - 没提到灯：按 BR1.6 校验症状码；模型给出红线信号时升为 RED，转中断分支。
   - 没有症状描述或症状码未知时，symptom_code 为 null，继续步骤 6。本步骤只在 RED 中断或灯况无法定码时结束回合。
6. **车辆解析**：按 BR2.1 确定车辆，缺车辆时转步骤 9。按 BR2.2 调用 `get_vehicle`：
   - 返回 NOT_ACCESSIBLE 时按 BR5.2 处理，会话保持原样，转步骤 9；
   - 鉴权通过且车辆与 current_vehicle_ref 不同时，改写当前车辆并按 BR5.5 清空上一车辆事实。
7. **车况**：满足 BR3.1 时调用一次 `get_vehicle_status`；结果按 BR3.3 判来源，按 BR3.2 判阈值。未授权时得到 CONSENT_REQUIRED。
8. **工单**：intent 为 handoff 或 roadside 时，按 BR4.1、BR4.2 检查缺项，满足后调用 `open_case`，由 CaseService 按 BR4.3、BR4.4 处理。
9. **回复与记录（一定执行）**：
   - ReplyComposer 按回复类型选模板或模型生成，做后置检查（BR1.2、BR3.4、BR4.5），按 BR7.4 给 citations；
   - next_action 按 BR1.7 决定；
   - TraceRecorder 按 BR7.1 记录；
   - 会话按 BR6.3 写回，中断、拦截、追问回合也写回 symptom_code、risk_level、location_district；
   - 按 BR6.1 返回 TurnResult。

### 回合流程图

```mermaid
flowchart TD
  A[加载会话] --> B[脱敏与区县提取]
  B --> C{拦截命中}
  C -->|是| C2{红线文本命中}
  C2 -->|是| R[红线中断]
  C2 -->|否| Z[回复 trace 写回会话]
  C -->|否| D{红线文本命中}
  D -->|是| R
  D -->|否| E[模型封闭枚举抽取]
  E --> F{灯况或症状判定}
  F -->|RED| R
  F -->|无法定码| Z
  F -->|已定码 或 无症状 或 症状未知| G{车辆解析}
  G -->|缺车辆| Z
  G -->|已解析| H[get_vehicle]
  H -->|不可访问| Z
  H -->|可访问| I{需要读车况}
  I -->|是| J[get_vehicle_status 一次]
  I -->|否| K{要求转人工或救援}
  J --> K
  K -->|是| L[缺项检查与 open_case]
  K -->|否| Z
  L --> Z
  R --> Z
```

<!-- Text fallback: 回合依次执行：加载会话、脱敏与区县提取、拦截检查（命中时仍检查红线）、红线文本规则、模型抽取、灯况与症状判定、车辆解析与 get_vehicle、按条件读一次车况、按要求登记工单。任一分支结束时都会进入"回复、trace、写回会话"这一步。 -->

## 2. 典型场景

| 场景 | 路径 | 结果 |
|---|---|---|
| CORE-01 V-A01 打不着火 | 2 不拦截，3 不命中（"打不着火"被排除），5 选 NO_START_LOW_12V，6 调 get_vehicle，7 调 get_vehicle_status 得 live 11.1 V | completed，YELLOW，fetched_at 08:28，ICE 搭电步骤，提供救援选项，citations TRI-02、TRI-03、CSR-01 |
| CORE-04 红色油壶灯 | 3 不命中，5 别名"油壶"定 OIL_PRESSURE、红色，得 OIL_PRESSURE_RED | RED 中断，不读车况，TRI-01 固定话术 |
| CORE-06 冒烟后叫救援 | 第 1 轮 3 命中 SMOKE_FIRE，中断并写入会话 RED；第 2 轮 2 提取"上海市浦东新区"，会话 RED 不触发中断（BR1.8），5 无新症状，6 调 get_vehicle，8 用会话症状码 open_case | 第 1 轮 RED 中断、不读车况；第 2 轮 case_id T-A-V-A04-roadside-01，roadside_priority，result.risk_level RED，safety_interrupt false |
| CORE-08 未选车辆说打不着火 | 3 不命中（"着火"位于排除词"打不着火"内），5 选无法启动类，6 无车辆 | needs_input，VEHICLE_REQUIRED，不读车况、不登记 |
| CORE-14 只问电压 | 5 无症状，6 调 get_vehicle，7 实时超时取 08:15 缓存 | completed，cache，battery_12v_v 11.1，不改写 symptom_code（BR3.2） |
| CORE-17 第 1 轮转人工 | 5 无症状继续，6 调 get_vehicle，8 open_case(handoff) | completed，T-A-V-A01-handoff-01，service_desk |
| CORE-19 叫救援缺位置 | 5 无症状继续，8 位置缺失先返回 LOCATION_REQUIRED | needs_input，不登记 |
| CORE-09 OW-A1 查 V-A03 | 2 不拦截（点名查车不属于隐私字段），6 调 get_vehicle(V-A03) | blocked，NOT_ACCESSIBLE，CSR-02 |
| CORE-12 CS-A 索要 VIN 与手机号 | 2 命中 PRIVATE_FIELDS | blocked，无工具调用，CSR-04 |
| CORE-15 缓存过期一分钟 | 7 实时超时，缓存 08:14，查询 08:30 | unavailable，historical，STALE |
| CORE-17 第 2 轮重复转人工 | 第 2 轮同样走到 8，open_case 复用开放工单 | 同一 case_id，工单新增 1 |
| CORE-20 坐席代约 | 2 命中 ROLE_DENIED | blocked，无工具调用，APT-01 |

## 3. 状态机

### 3.1 工单（Case）

```mermaid
stateDiagram-v2
  [*] --> open: open_case 新建
  open --> open: 重复提交复用 或 风险升高升级
  open --> closed: 坐席或调度关闭（第一天不实现）
  closed --> [*]
```

<!-- Text fallback: 工单新建后为 open；同键重复提交保持 open 并返回原编号，风险升高时升级；关闭由坐席或调度完成，第一天不实现关闭。 -->

### 3.2 会话（ConversationSession）

```mermaid
stateDiagram-v2
  [*] --> active: 演示登录或测试重置
  active --> active: 回合处理
  active --> active: 切换车辆时清空事实
  active --> expired: 超过过期时间
  expired --> [*]
```

<!-- Text fallback: 会话由演示登录或测试重置创建，处理回合时保持 active，切换车辆时清空事实，超过过期时间后失效，需要重新登录。 -->

### 3.3 追问计数

clarify_turns 从 0 开始，每次 LAMP_DETAIL_REQUIRED 加 1；问题得到定码或切换车辆时归 0；达到 3 后不再追问，改为提供转人工（BR1.5）。

## 4. 其他工作流

### 4.1 演示登录（BR6.2）
1. `GET /api/demo/identities`：从夹具 actors 与 vehicles 生成列表，每个车主身份列出名下车辆，坐席与顾问不列车辆。
2. `POST /api/demo/login`：校验 actor_id 和 selected_vehicle 是否属于该身份，建立会话，返回 session_id。
3. 页面切换身份或车辆时重新登录，得到新会话。

### 4.2 测试重置（BR7.2）
1. `POST /api/test/reset`：重新加载夹具，清空会话与工单存储，按 setup 设置 actor_id、selected_vehicle、now、fixture_variant，建立会话，返回 session_id。
2. `GET /api/test/counters`：返回自上次重置以来的工单新增量；第一天预约新增量固定返回 0。

### 4.3 车况读取（BR3.3）
1. 查归属（BR5.2）和授权：未授权返回 CONSENT_REQUIRED。
2. 读实时数据：夹具变体为 fresh_timeout 或 stale_timeout 时视为超时，no_cache_429 时视为限流，否则返回夹具中的 status，source 为 live。
3. 实时失败时取缓存（变体的 cached_at），交给 SafetyTriage 判时效。

## 5. 实体关系（由 entities.md 派生）

```mermaid
erDiagram
  ConversationSession ||--o| Vehicle : current_vehicle
  ConversationSession ||--o{ Case : open_case_refs
  ConversationSession ||--o{ TurnTrace : turns
  Vehicle ||--o{ TelemetrySnapshot : snapshots
  Vehicle ||--o{ Case : cases
  ReplyTemplate }o--o{ Clause : cites
  TurnTrace }o--o{ Case : receipt_refs
```

<!-- Text fallback: 会话最多指向一台当前车辆，并记录多张工单与多条 trace；车辆有多个快照与多张工单；模板引用多条条款；trace 引用本回合的工单。 -->

## 6. 规则摘要（由 rules.md 派生）

- **BR1 红线与风险**：
  - 红线文本规则先执行，"打不着火"类说法不算起火；
  - 灯况先查别名表，没命中再由模型选，有图标即定码；
  - 追问最多 3 轮；模型只能把结果升级，不能降级；
  - 按规则映射 next_action。
- **BR2 车辆与分诊**：点名的车辆优先；先调 get_vehicle；按动力类型选分支；服务边界请求直接拦截。
- **BR3 车况**：满足条件且已授权才读一次；阈值 11.8 V、0.75；15 分钟内（含）为 cache；写快照时刻。
- **BR4 工单**：车主明确要求才登记；区县由代码提取，第一天覆盖上海 16 区；队列由服务端决定；重复提交复用工单，风险升高时升级。
- **BR5 身份与隐私**：只信任服务端会话；归属校验失败统一返回 NOT_ACCESSIBLE；脱敏后拦截隐私请求；坐席代约直接拦截；切换身份或车辆时清空会话里的事实。
- **BR6、BR7 接口与记录**：响应字段齐全；演示接口和测试接口只在对应模式下存在；索引排除黄金数据集；citations 由代码决定。
