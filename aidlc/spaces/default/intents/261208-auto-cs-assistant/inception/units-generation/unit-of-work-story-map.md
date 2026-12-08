# 需求到单元的映射

本阶段没有产出 `stories.md`，所以按 `inception/requirements-analysis/requirements.md` 的子需求 ID 逐条映射。一行列出多个单元时，表示这几个单元各自实现该需求的一部分，并且都要在各自的功能设计中追溯这条需求的验收标准。单元的定义见 `unit-of-work.md`，依赖关系见 `unit-of-work-dependency.md`。

| 需求 | Unit | Directory | 说明 |
|---|---|---|---|
| FR1.1 | U4; U1 | u4-conversation; u1-domain-rules | U4 负责对话 API 和五个返回字段；U1 负责生成 ActorContext |
| FR1.2 | U4 | u4-conversation | 解析目标车辆：消息中点名的车辆优先，都没有时返回 VEHICLE_REQUIRED |
| FR1.3 | U4 | u4-conversation | 身份或车辆切换时清空会话中的车辆事实 |
| FR1.4 | U4; U1 | u4-conversation; u1-domain-rules | U4 负责回合顺序、Guardrails 和意图识别；U1 负责确定性红线前置检查 |
| FR2.1 | U1 | u1-domain-rules | 两道红线检查和同义词词典 |
| FR2.2 | U1; U4 | u1-domain-rules; u4-conversation | U1 输出 RED、safety_interrupt 和 ROADSIDE_OFFERED；U4 保证本回合不读车况，并输出固定话术 |
| FR2.3 | U4 | u4-conversation | ReplyComposer 检查 RED 答复中的禁用表述 |
| FR2.4 | U2; U4 | u2-business-tools; u4-conversation | U2 负责建单并分派到 roadside_priority；U4 负责确认同意和位置 |
| FR3.1 | U1; U4 | u1-domain-rules; u4-conversation | U1 负责查故障灯表和控制追问；U4 负责抽取颜色和图标槽位 |
| FR3.2 | U1 | u1-domain-rules | 无法启动的三个分支及各自出口 |
| FR3.3 | U1; U4 | u1-domain-rules; u4-conversation | U1 给出定级字段；U4 把它们组装进 result |
| FR4.1 | U1; U2 | u1-domain-rules; u2-business-tools | U1 判定是否需要车况；U2 检查授权 |
| FR4.2 | U2 | u2-business-tools | 12V 电压和胎压判据 |
| FR4.3 | U2 | u2-business-tools | 缓存、过期、限流降级，以及每回合最多一次实时读取 |
| FR4.4 | U2; U4 | u2-business-tools; u4-conversation | U2 返回 fetched_at；U4 在答复中如实披露 |
| FR5.1 | U3 | u3-knowledge | 按车型元数据过滤检索 |
| FR5.2 | U4 | u4-conversation | 按 CSR-01 的答复结构加免责句 |
| FR5.3 | U4 | u4-conversation | 拦截服务边界类请求 |
| FR6.1 | U2; U4 | u2-business-tools; u4-conversation | U2 负责转人工建单；U4 从会话中提供 steps_tried |
| FR6.2 | U2 | u2-business-tools | 开放工单唯一、复用和升级 |
| FR6.3 | U2; U4 | u2-business-tools; u4-conversation | U2 负责位置校验和队列分派；U4 负责追问位置 |
| FR6.4 | U2; U4 | u2-business-tools; u4-conversation | U2 定义回执语义；U4 在答复中区分“已登记”和“已到达” |
| FR6.5 | U4 | u4-conversation | 咨询回合不建单 |
| FR7.1 | U1; U2 | u1-domain-rules; u2-business-tools | U1 负责归属判定；U2 统一返回 NOT_ACCESSIBLE |
| FR7.2 | U1; U4 | u1-domain-rules; u4-conversation | U1 负责角色权限；U4 拦截坐席的预约请求 |
| FR7.3 | U1; U2; U4 | u1-domain-rules; u2-business-tools; u4-conversation | U1 实现脱敏规则；U2 只返回脱敏后的 VIN；U4 拦截隐私字段请求并返回 blocked，在答复和 trace 输出前调用脱敏 |
| FR8.1 | U4 | u4-conversation | 短期会话 |
| FR8.2 | U4 | u4-conversation | 长期车辆事实 |
| FR9.1 | U2 | u2-business-tools | MCP 工具和 schema |
| FR9.2 | U2 | u2-business-tools | 端口和夹具适配器 |
| FR9.3 | U1 | u1-domain-rules | 规则加载 |
| FR10.1 | U3 | u3-knowledge | 知识切片与导入 |
| FR11.1 | U5 | u5-golden-evaluator | 黄金集评测 |
| FR11.2 | U5 | u5-golden-evaluator | 重跑 N 次 |
| FR11.3 | U6 | u6-demo-web | 网页演示页 |

## 跨单元需求

- **隐私与租户隔离**（FR7.1、FR7.3、NFR3、NFR4）：规则在 U1 中实现，U2 和 U4 调用。评测时由 U5 检查 global_expectations。
- **红线零漏判**（FR2.1、FR2.2、NFR1）：判定在 U1 中完成，U4 负责不读车况并输出固定话术，U5 负责验收。

## 单元内的实现顺序

- U1：RuleEngine，然后依次是 AccessPolicy、PrivacyFilter、SafetyGuard、TriageService。
- U2：BackendAdapters（夹具），然后依次是 VehicleService、TelemetryService、CaseService、ToolGateway。
- U3：KnowledgeIngestor（切片），然后是 KnowledgeRetriever。
- U4：SessionMemory 和 TraceRecorder，然后依次是 IntentInterpreter、ReplyComposer、ConversationOrchestrator、ChatApi。
- U5：用例加载，然后依次是回合执行、断言、基线报告。
- U6：页面结构，然后是身份和车辆切换、结果展示。

## 覆盖核对

- 35 条子需求都已分配到单元。
- 每个单元都至少有一行映射：U1 有 12 行，U2 有 13 行，U3 有 2 行，U4 有 20 行，U5 有 2 行，U6 有 1 行。
