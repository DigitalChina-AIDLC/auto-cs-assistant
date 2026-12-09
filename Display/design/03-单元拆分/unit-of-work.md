# 工作单元：汽车行业智能客服系统（核心范围）

依据：
- `inception/domain-design/components.md`（20 个组件）
- `inception/domain-design/decisions.md`（ADR-001 至 ADR-005）
- `inception/requirements-analysis/requirements.md`（FR1 至 FR11，NFR1 至 NFR8）
- `inception/units-generation/units-generation-questions.md`（Q1=A，方案已批准）

拆分方式：按职责和部署目标分组。系统共有两个可部署服务：
- 对话服务，部署在 AgentCore Runtime；
- 工具服务，作为 MCP 服务器，经 AgentCore Gateway 对外提供。

本地评测和演示时，两者在同一个 Python 进程内运行，工具调用经过进程内的 MCP 客户端完成 [Q1]。本方案不做走通骨架（walking skeleton），因为 express 范围的 `skeleton: off`。

## 单元一览

| Unit ID | Directory | 类型 | 部署方式 | 复杂度 | 包含组件 |
|---|---|---|---|---|---|
| U1 | u1-domain-rules | library | 嵌入 U2、U4 | M | RuleEngine, AccessPolicy, PrivacyFilter, SafetyGuard, TriageService |
| U2 | u2-business-tools | service | 独立部署（MCP 服务器，经 AgentCore Gateway 对外提供）；本地在进程内运行 | L | BackendAdapters, VehicleService, TelemetryService, CaseService, ToolGateway |
| U3 | u3-knowledge | library | 嵌入 U4；导入部分是离线命令行 | S | KnowledgeIngestor, KnowledgeRetriever |
| U4 | u4-conversation | service | 独立部署（AgentCore Runtime） | L | ConversationOrchestrator, IntentInterpreter, ReplyComposer, SessionMemory, TraceRecorder, ChatApi |
| U5 | u5-golden-evaluator | library | 开发和评测用的命令行工具，不单独部署 | M | GoldenEvaluator |
| U6 | u6-demo-web | ui | 由 U4 提供静态页面 | S | DemoWebUI |

## U1 u1-domain-rules（library）

**边界**：所有确定性判定都集中在这个单元。它不依赖 AWS，也不调用模型和网络，因此可以单独做单元测试。

**职责**：
- RuleEngine：加载 `业务规则.json`（CS-DEC-V1），提供症状风险、故障灯表、阈值和队列映射（FR9.3）。
- AccessPolicy：生成 ActorContext，判定车辆归属、租户隔离和角色权限，统一返回 NOT_ACCESSIBLE 和 ROLE_DENIED（FR7.1、FR7.2、NFR4）。
- PrivacyFilter：负责 VIN 后 4 位、位置到区县、手机号删除这三条脱敏规则（FR7.3、NFR3）。
- SafetyGuard：执行两道红线检查，第一道是词典，第二道是槽位，拿不准时按红线处理。同义词词典单独版本化（FR2.1、FR2.2、NFR1）。
- TriageService：负责故障灯分级、追问控制、无法启动的分支、是否需要车况的判定，以及 next_action（FR3.1 至 FR3.3、FR4.1）。

**实现说明**：
- Python 包，不使用模型。
- 红线词典和故障灯表都从数据文件加载，词典版本写入 trace。

## U2 u2-business-tools（service）

**边界**：这个单元以 MCP 服务器的形式提供 get_vehicle、get_vehicle_status、open_case 三个工具，并承载背后的业务服务和外部系统端口。

**职责**：
- BackendAdapters：定义车辆档案、T-Box 和工单队列三个端口，并提供夹具实现（`业务样本.json`，CS-OPS-V1）。夹具支持 fresh_timeout、stale_timeout、no_cache_429 三种变体和可信时钟，每个用例开始时重置；另外提供新增工单数的查询（FR9.2）。
- VehicleService：在授权范围内查询车辆档案（FR7.1）。
- TelemetryService：负责授权检查、live/cache/historical/none 四种来源、每回合最多一次实时读取，以及电压和胎压判据（FR4.1 至 FR4.4）。
- CaseService：负责转人工和救援建单、幂等、风险升级、位置校验和队列分派（FR6.1 至 FR6.4、FR2.4）。
- ToolGateway：提供与 `MCP工具定义.json` 一致的 schema，注入调用上下文，并统一错误码（FR9.1）。

**实现说明**：
- 用 Python MCP SDK 实现 MCP 服务器。
- 同一套代码支持两种运行模式：
  - 部署模式：部署后作为 AgentCore Gateway 的目标；
  - 进程内模式：本地评测和演示使用。
- 租户和角色从调用上下文注入，工具入参中不出现这两项。ActorContext 的传递方式见 `unit-of-work-dependency.md` 中的“ActorContext 传递契约”。
- 外部依赖在两种模式下的实现：

  | 外部依赖 | 部署模式 | 进程内模式 |
  |---|---|---|
  | 车况快照缓存 | ElastiCache | 内存缓存，带租户前缀的键，TTL 规则相同 |
  | 工单积压队列 | SQS | 内存队列 |
  | 外部系统 | ISV 适配器（试点时接入） | 夹具适配器 |

  两种实现都放在同一个端口接口后面，按配置选择。

## U3 u3-knowledge（library）

**边界**：负责知识条款的切片导入，以及按车型元数据过滤的检索。

**职责**：
- KnowledgeIngestor：把 `02-知识库/` 下的 4 份文档按二级标题切片，保留条款号，附上车型元数据或“通用”标记，导入 Bedrock Knowledge Bases（FR10.1）。
- KnowledgeRetriever：只用车辆档案的 brand、model、model_year、powertrain 以及通用标记做过滤检索，返回 clause_id（FR5.1）。

**实现说明**：
- 导入部分是一个离线命令行。
- 检索接口同时提供本地实现，基于切片文件的关键词检索，供本地评测在不连 AWS 时使用。
- 黄金数据集不进入检索库。

## U4 u4-conversation（service）

**边界**：负责对话入口和每一回合的编排。系统中只有这个单元调用模型。

**职责**：
- ChatApi：对话 HTTP 接口和登录中间件，返回 status、result、citations、trace、reply 五个字段（FR1.1、FR1.3）。
- ConversationOrchestrator：按固定顺序编排每一回合；解析目标车辆，消息中点名的车辆优先；拦截隐私类和服务边界类请求；由代码决定调用哪些工具（FR1.2、FR1.4、FR5.3、FR6.5）。
- IntentInterpreter：基于 Strands Agents 和 Bedrock，识别意图并抽取槽位，输出受 schema 约束（FR1.4）。
- ReplyComposer：按 CSR-01 的结构组织答复；红线命中时原样输出固定话术；不对 RED 给出“可以继续开”一类建议（FR2.3、FR5.2、FR6.4）。
- SessionMemory：短期会话和长期车辆事实（FR8.1、FR8.2）。
- TraceRecorder：记录可复盘的 trace 和首答耗时，写入 CloudWatch（NFR6、NFR7）。

**实现说明**：
- 部署到 AgentCore Runtime。部署模式下只对外提供对话调用入口，不托管网页。
- 模型调用接在端口后面，单元测试时可以换成桩。
- 推理配置（模型标识、温度）写入 trace 和评测基线。
- 外部依赖在两种模式下的实现：

  | 外部依赖 | 部署模式 | 进程内模式 |
  |---|---|---|
  | 会话与长期事实 | AgentCore Memory | 内存会话存储，过期规则相同 |
  | trace | CloudWatch Logs | 本地 JSON Lines 文件，脱敏规则相同 |
  | 模型推理 | Bedrock | Bedrock，或测试用桩 |
  | 知识检索 | Bedrock Knowledge Bases | U3 的本地检索实现 |

  选择进程内模式时，评测只需要连接 Bedrock 模型推理；使用桩时完全离线。
- 本地运行入口（`local_app`）由 U4 负责：它在一个进程内装配 U2 的工具服务和 U4 的对话 API。启动参数中指定 U6 的静态文件目录时，同时挂载演示页。

## U5 u5-golden-evaluator（library）

**边界**：命令行评测器。它在同一进程内装配 U4 的编排器和 U2 的工具服务，按 CS-GOLD-V1 逐例运行核心 20 例。

**职责**：
- 对每个用例：新建会话、重置夹具，并设置身份、当前车辆、时钟和变体。
- 断言 result_equals、must_call、must_not_call、citations_include 和 global_expectations，最后核对新增工单数。
- 输出基线表，内容包括执行数、全通过数、失败用例、首个失败字段、数据版本和推理配置；支持同一用例重跑 N 次（FR11.1、FR11.2）。

**实现说明**：
- 只有这个单元读取黄金数据集。
- judge_criteria 不做自动判定，只记录车主可见的原句，留给人工判定。

## U6 u6-demo-web（ui）

**边界**：网页聊天演示页。

**职责**：
- 可以切换五个登录身份和当前车辆。
- 展示 reply、result、citations、工单回执和脱敏后的 trace。
- 不包含预约确认按钮（FR11.3）。

**实现说明**：
- U6 只交付静态页面文件（HTML、JS、CSS）。页面由 U4 的本地运行入口 `local_app` 挂载，只在本地进程内模式下提供；部署后的 AgentCore Runtime 不托管页面。
- 登录身份由演示页作为测试上下文传入，只有进程内模式接受；部署模式下拒绝这种测试上下文。
