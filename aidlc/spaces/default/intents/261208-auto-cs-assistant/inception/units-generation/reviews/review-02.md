## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T12:57:40Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/units-generation/unit-of-work-dependency.md > 集成点（U1 → U2 回合 API 行） | U2 要让用户选择登录身份（OW-A1、OW-A2、OW-B1、CS-A、SA-A）和当前车辆（FR6.2），components.md 中 ChatGateway 的登录中间件也写明可信上下文来自"界面选择的登录身份"。但 U1 → U2 的集成点只写了"请求含会话标识与消息"，没有说明界面选中的身份和当前车辆用什么方式传给 U1（请求头、cookie 还是登录端点），也没有说明界面从哪里拿到某个身份名下可选的车辆列表。U2 的边界又写明不能调用测试控制接口，而 U3 注入身份走的正是测试控制接口。U2 和 U1 没有依赖之外的协调，可以各自构建，两边很可能各自定一套传法，到联调时才发现对不上。 | 在集成点表中为 U1 → U2 补一行"演示登录 / 身份选择"契约：写明身份与当前车辆的传递方式、可选身份与车辆列表的获取接口，以及它只在本地演示或测试模式下生效、与 FR5.1 可信上下文的关系；同时在 U1 职责中写明提供这一接口。 | Resolved (reviewer) |
| R-02 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/units-generation/unit-of-work.md > U2 u2-web-chat-ui 实现说明与约束 | U2 的部署方式是"嵌入 U1，由 U1 托管静态页面"，但没有约定 U2 的静态文件放在仓库哪个目录、由 U1 在哪个 URL 路径下提供。这是两个单元之间唯一的文件级契约，不写清楚的话 U1 的托管代码和 U2 的产出位置需要事后对齐。 | 在 U1 或 U2 的实现说明中写明静态文件目录和对外路径（例如 U2 产出放在某个固定目录，U1 在根路径下提供），并在集成点表的"静态文件托管"行中引用。 | Resolved (reviewer) |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/units-generation/unit-of-work-story-map.md > FR7.3 行与 traceability.json FR7.3 | FR7.3 在映射表中写为 U1; U3，traceability.json 只把目标记为 U3。按阶段规则这没有错（OK 目标出现在该行），但 FR7.3 的另一半约束"不进入知识检索索引或模型上下文"落在 U1 的 KnowledgeBase 上。U1 的功能设计如果只看 traceability 的目标，可能漏掉对应的验收检查。 | 保留现状即可；如希望更清楚，可在 U1 的实现说明中加一条"检索索引构建时排除 04-黄金数据集 目录，并有测试验证"。 | Resolved (reviewer) |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/units-generation/unit-of-work-dependency.md > 集成点表（U1 → U3 测试控制接口行） | 修订后回合 API 规定"只带 session_id，身份与当前车辆从服务端会话读取"，但测试控制接口行只写了"注入身份 / 时钟 / 夹具变体"，没有说明 U3 每例重置并注入身份后如何拿到 session_id（由测试控制接口返回，还是再调用演示登录接口）。而 components.md 中 ChatGateway 写的是"测试模式下的请求头"建立可信上下文，两处说法不同，U1 与 U3 的开发者可能各按一种实现。 | 在测试控制接口行写明：重置并按 `setup` 注入身份、当前车辆后返回新的 session_id，之后 U3 的回合请求与 U2 一样只带 session_id；或者明确 U3 改用演示登录接口取会话。并说明 components.md 中的"请求头"方式是否仍然保留。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/units-generation/traceability.json > coverage 中 FR6.2、FR7.2、FR7.3 | 映射表 unit-of-work-story-map.md 中这三条都是跨单元需求（FR6.2：U2 与 U1；FR7.2：U3 与 U1；FR7.3：U1 与 U3），但 traceability.json 每条只写了一个单元，漏掉了 U1 承担的部分（静态托管、测试控制接口、索引排除黄金数据集）。按 traceability.json 追溯时，U1 的这几项责任会看不到。 | 把这三条的 target 改成与映射表一致的多个单元（例如 "U2; U1"、"U3; U1"、"U1; U3"）。 | New |

> R-01 Reviewer note: 集成点表新增演示登录 / 身份选择契约：`GET /api/demo/identities` 返回身份与名下车辆（不含完整 VIN 与手机号），`POST /api/demo/login` 在服务端建立会话并返回 session_id，回合请求只带 session_id，仅在演示或测试模式存在，并关联 FR5.1、FR5.5；U1 职责与 U2 实现说明都已写入。

> R-02 Reviewer note: U2 产出目录定为 `web/`，入口 `web/index.html`，其他文件走 `/static/`；U1 职责与集成点表的静态文件托管行一致引用。

> R-03 Reviewer note: U1 实现说明写明建索引只读 `02-知识库`、排除 `04-黄金数据集` 并用测试验证；需求映射表 FR7.3 行同时列出 U1 与 U3。

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 无 | 本阶段未声明验证工具 | 依人工核对：依赖图 U2→U1、U3→U1 无环；12 个组件全部分配（U1 十个，ConversationSession 属于 TurnOrchestrator 的实体，不是组件）；FR1.1 至 FR7.4 共 30 条都有对应单元；单元划分与问题文件 Q1=B、Q2=A 一致。 |

### Summary

上一轮的三项问题都已修复，演示登录契约、静态目录和索引排除都写清楚了。剩下两处小问题：U3 在测试模式下如何取得 session_id 尚未写明，以及 traceability.json 中跨单元需求只记了一个单元；两者都不妨碍批准，可在 U1 功能设计中补齐。
