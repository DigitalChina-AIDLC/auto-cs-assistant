# 架构决策记录：领域设计

依据：`inception/requirements-analysis/requirements.md`、`inception/domain-design/domain-design-questions.md` Q1 和 Q2、项目资料 `汽车行业智能客服系统/`。

| ADR | 标题 | 状态 |
|---|---|---|
| ADR-001 | 由代码编排对话流程，模型只做辅助 | Accepted |
| ADR-002 | 红线判定采用两道确定性检查，拿不准时按红线处理 | Accepted |
| ADR-003 | 外部系统通过端口和适配器接入，本次用合成夹具实现 | Accepted |
| ADR-004 | 业务服务按数据来源拆成车辆、车况、工单三个组件，由 MCP 工具层统一对外 | Accepted |
| ADR-005 | 权限与脱敏各集中在一个组件实现 | Accepted |

---

## ADR-001：由代码编排对话流程，模型只做辅助

### Status
Accepted

### Context
资料写的是“Supervisor Agent 识别红线、分诊、转人工、救援意图，交给对应职责处理”。黄金数据集对每一轮都规定了 must_call 和 must_not_call，例如：
- 红线回合不得调用 get_vehicle_status；
- 只是咨询时不得调用 open_case；
- 索要隐私字段时不得调用 get_vehicle。

需求 NFR2 要求在同一输入下，风险等级、快照来源和工单号可以复现；NFR1 要求红线零漏判。如果由模型决定工具调用，这些约束都只能靠提示词去争取。

**安全影响**：工具调用顺序直接决定红线回合会不会去读车况、会不会遗漏救援提议。

### Decision
`ConversationOrchestrator` 用代码按固定顺序执行每一回合：
1. 前置检查；
2. 识别意图和槽位；
3. 第二道红线检查；
4. 确定目标车辆并鉴权；
5. 分诊；
6. 读取车况；
7. 建工单；
8. 检索；
9. 组织答复；
10. 记录 trace。

调用哪个工具由代码按规则决定。模型以 Strands Agents 中 Supervisor 的身份，只负责两件事：
- `IntentInterpreter`：识别意图、抽取槽位，输出受 schema 约束；
- `ReplyComposer`：按 CSR-01 的结构组织答复措辞。

工具仍然通过 AgentCore Gateway 以 MCP 方式调用，保持和资料中的工具契约一致。[Q2]

### Consequences
- 正面：must_call 和 must_not_call 由代码保证；红线回合不会读车况；评测失败时可以定位到具体步骤；规则和流程都可以脱离模型做单元测试。
- 负面：新增意图需要改代码，不能只改提示词；对资料“Supervisor 自主分派”的字面理解有偏离，需要在架构评审（W4）时说明。
- 中性：模型推理配置（模型标识、温度）需要固定，并写入评测基线。

### Alternatives Rejected
- **模型编排**：Supervisor 模型通过 Strands 自主选择专职子 Agent 和工具，规则只在工具后端校验。灵活性最高，但红线回合是否调用车况工具、咨询回合是否误建工单都取决于模型，NFR2 无法保证。
- **混合编排**：前置检查和权限由代码负责，之后交给模型自主调用工具。前半段可控，但分诊和建单仍有不确定性，评测失败时更难定位原因。

---

## ADR-002：红线判定采用两道确定性检查，拿不准时按红线处理

### Status
Accepted

### Context
TRI-01 要求红线检查先于一切排查，命中后中断流程并原样输出固定话术。需求 FR2.1 要求判定由确定性代码完成，NFR1 要求零漏判。

问题在于车主用的是口语，比如“像油壶一样的红灯”“刹车踩到底才有反应”。只用词典会漏掉没收录的说法，交给模型分类又不是确定性判定。

**安全与合规影响**：漏判会带来人身安全风险和法律风险。资料要求红线话术经售后和法务签字。

### Decision
`SafetyGuard` 做两道检查：[Q1]
1. **第一道（调用模型之前）**：用版本化的同义词词典匹配原始文本，覆盖 symptom_risk.RED 的七类症状。命中后立即中断，本回合不调用任何工具，也不读车况。
2. **第二道（第一道没有命中时）**：`IntentInterpreter` 只抽取槽位（灯的颜色、图标、症状描述），由规则代码再判定一次。红色故障灯（机油压力、水温、制动系统、高压系统）一律走红线流程。

拿不准是否属于红线时，按红线处理。另外，Bedrock Guardrails 作为独立防线并行运行，不替代以上两道检查。

### Consequences
- 正面：最终定级始终由规则代码给出；词典可以单独测试、单独版本化，由法务签字后更新；模型只影响槽位抽取，抽取错误时偏向按红线处理。
- 负面：按红线处理会产生误报，部分非红线问题会被中断并提议救援，可能降低自助解决率；需要维护同义词词典。
- 中性：第二道检查依赖模型抽取槽位，模型的抽取质量需要单独评测（建议在第二天评测中加入红线口语变体）。

### Alternatives Rejected
- **只用同义词词典**：完全确定，但口语覆盖不全，漏判风险高于误报风险，不符合 NFR1。
- **模型直接分类症状码**：覆盖面广，但判定结果不可复现，也不符合 FR2.1“判定不交给模型”的要求。

---

## ADR-003：外部系统通过端口和适配器接入，本次用合成夹具实现

### Status
Accepted

### Context
真实的车辆档案、T-Box 车况、工单和工位接口由 ISV 在试点时提供。开发和验收使用合成夹具 业务样本.json，并要求每个用例重置夹具，支持超时、过期、限流等变体（FR9.2）。评测器还要读取最终业务状态（新增工单数）。

### Decision
`BackendAdapters` 为车辆档案、T-Box 和工单队列分别定义端口接口，接口按 ISV 映射设计。本次只实现夹具适配器，包括可信时钟和变体注入。业务服务只依赖端口，不知道背后是夹具还是 ISV。

### Consequences
- 正面：试点替换 ISV 时只需要换适配器；评测不依赖外部系统，可以在本地复现。
- 负面：夹具行为可能和真实 ISV 不一致（例如限流和回调契约），替换时需要做契约测试。
- 中性：真实 T-Box 的告警回调（EventBridge）留到试点阶段再设计。

### Alternatives Rejected
- **直接对接 ISV 沙箱**：更接近真实环境，但沙箱目前没有，而且无法注入超时、过期等变体，评测不可复现。
- **业务服务内部直接读夹具文件**：实现最简单，但试点替换时要改动所有业务服务。

---

## ADR-004：业务服务按数据来源拆成车辆、车况、工单三个组件，由 MCP 工具层统一对外

### Status
Accepted

### Context
三个工具 get_vehicle、get_vehicle_status、open_case 背后分别是 CRM/DMS、T-Box 和工单系统。它们的错误码和降级规则各不相同：NOT_ACCESSIBLE；CONSENT_REQUIRED、STALE、RATE_LIMITED；LOCATION_REQUIRED 和幂等规则。资料要求通过 AgentCore Gateway 以 MCP 方式提供工具。

### Decision
`VehicleService`、`TelemetryService`、`CaseService` 各自拥有自己的实体（Vehicle、TelemetrySnapshot、Case）和规则。`ToolGateway` 只负责 MCP 协议、schema 校验、调用上下文注入和错误码转换，不包含业务规则。车况服务和工单服务在操作前都通过 `VehicleService` 核对车辆归属。

### Consequences
- 正面：每个服务可以单独测试和替换；租户从调用上下文注入，模型提交的参数里没有租户（NFR4）。
- 负面：组件数量增加；车辆归属会被核对多次，需要在同一回合内复用结果，避免重复读取。
- 中性：这三个服务在单元拆分阶段可以合成一个可部署单元。

### Alternatives Rejected
- **合并成一个业务工具组件**：代码量最少，但三类数据的降级规则会混在一起，试点替换 ISV 时影响面更大。
- **由 ToolGateway 直接实现业务规则**：层次更少，但协议层和业务规则耦合，换掉 Gateway 时要重写规则。

---

## ADR-005：权限与脱敏各集中在一个组件实现

### Status
Accepted

### Context
权限和隐私规则横跨多个组件：
- 对话入口、编排器和车辆服务都要判断车辆归属和角色（FR7.1、FR7.2）；
- 答复、trace 和日志都要脱敏（FR7.3、NFR3）。

如果每个组件各写一套，很容易出现不一致，比如某处 trace 漏了脱敏。

**安全与合规影响**：跨租户泄露和个人信息泄露的容忍度都是 0（NFR3、NFR4）。

### Decision
- `AccessPolicy` 是身份、租户和角色权限的唯一判定点，生成 ActorContext，并统一返回 NOT_ACCESSIBLE 和 ROLE_DENIED。
- `PrivacyFilter` 是唯一的脱敏实现，`ReplyComposer` 和 `TraceRecorder` 都在输出前调用它。

### Consequences
- 正面：规则只需要测试一处；新增身份或字段时只改一个地方。
- 负面：这两个组件成为高扇入的依赖，它们的修改需要完整回归。
- 中性：长期记忆在写入时也要遵守同样的脱敏规则（不保存手机号、精确位置、完整 VIN），由 SessionMemory 在写入前调用同一规则实现。

### Alternatives Rejected
- **每个组件自行检查**：没有共享依赖，但规则容易不一致，违反零泄露要求。
- **只在 API 网关层做权限**：实现简单，但评测器在进程内调用编排器时会绕过网关，权限无法在评测中验证。

## Sources

- `inception/requirements-analysis/requirements.md`
- `inception/domain-design/domain-design-questions.md` [Q1] [Q2]
- 项目资料：01-场景说明.md、01-安全红线与故障分诊.md（TRI-01 至 TRI-03）、02-工具接口与处理规则.md、03-权限记忆与运行边界.md、黄金数据集说明.md
