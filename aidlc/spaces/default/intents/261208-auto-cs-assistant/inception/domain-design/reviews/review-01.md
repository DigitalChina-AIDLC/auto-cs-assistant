## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T04:27:52Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > SessionMemory 实体 Session 的 attributes；TriageService 实体 TriageAssessment | 上一回合的定级结果没有地方跨回合保存。TriageAssessment 以 turn_id 为标识，只属于单个回合；Session 只有 current_vehicle_ref、asked_slots、steps_tried、intent、clarify_turns，没有 symptom_code 和 risk_level。CORE-06 第 2 轮车主只说“好，帮我叫救援，我在上海市浦东新区沪南公路边上”，这句话不命中红线词典，但黄金集要求 open_case 带 symptom_code=SMOKE_FIRE，并返回 queue=roadside_priority、risk_level=RED。按现在的目录实现，第 2 轮拿不到第 1 轮的 SMOKE_FIRE，CORE-06 会失败；CORE-17 转人工工单要带症状码和风险等级（FR6.1），也有同样的问题；CaseService 判断“风险升高则升级”同样需要上一次的风险。 | 在 Session 中加入上一次定级的 symptom_code、risk_level（以及是否处于红线中断状态），写明由编排器在第 (7) 步或红线命中后写入，并在转人工和救援意图的回合中读取作为 open_case 参数。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > KnowledgeRetriever behaviour；ConversationOrchestrator behaviour 第 (6)、(9) 步 | citations 的来源对拦截回合和无车辆回合没有定义。KnowledgeRetriever 只按车辆档案元数据过滤，而 CORE-12（CS-A，未选车辆，要求 CSR-04）、CORE-20（CS-A，未选车辆，要求 APT-01）、CORE-08（未选车辆）都没有车辆档案；隐私和服务边界请求在第 (6) 步前“直接拦截，返回 blocked”，没有说明是否还会执行第 (9) 步检索。此外 citations 完全依赖向量检索排序，而评测器对每例断言 citations_include，同一用例重跑时引用可能不同。只有红线回合由 SafetyGuard 给出固定的 TRI-01 引用。 | 写明每类回合的必需条款号由谁确定：例如由规则代码按路由（红线 TRI-01、隐私 CSR-04、服务边界 CSR-04、坐席预约 APT-01、救援 CSR-03、分诊 TRI-02/TRI-03 加 CSR-01）给出固定引用，检索只补充正文；并写明没有车辆时检索只用通用条款。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > ToolGateway、GoldenEvaluator、BackendAdapters 的 depends_on | 编排器通过 AgentCore Gateway 以 MCP 调用工具，而评测器在进程内直接调用 BackendAdapters 重置夹具、设置变体和可信时钟。如果工具服务运行在 Gateway 后面的另一个运行时里，评测器的重置和时钟设置到不了那份夹具状态，NFR8“本地即可运行评测”和 FR9.2“每例重置夹具”都会失效。目录里没有说明本地评测时是否绕过 Gateway。 | 在目录或 ADR-003 中写明前提：评测和本地运行时 ToolGateway 与业务服务、夹具在同一进程（或说明远程时如何重置夹具和下发时钟），供单元拆分阶段据此分组。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/decisions.md > ADR-005 Consequences；components.md > SessionMemory depends_on、PrivacyFilter dependents | ADR-005 说 SessionMemory 写入长期记忆前调用 PrivacyFilter 的同一规则，但目录中 SessionMemory 的 depends_on 为空，PrivacyFilter 的 dependents 也没有 SessionMemory，组件图同样缺这条边。NFR3 还要求模型上下文中精确位置为 0，而 PrivacyFilter 只作用于答复输出和 trace，送入 ReplyComposer 的上下文和写入会话的原始消息（例如 CORE-06 的“沪南公路边上”）不经过脱敏。 | 在目录中补上 SessionMemory 到 PrivacyFilter 的依赖并同步组件图；写明 ReplyComposer 的模型输入和会话写入是否也先脱敏，或说明 IntentInterpreter 必须看到原文的例外。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > ConversationOrchestrator behaviour 第 (3)、(8) 步；decisions.md > ADR-002 Decision | 第一道红线命中后的流程有两处说法不一致：目录写“跳到第 (9) 步，不调用 IntentInterpreter 之外的任何工具”，但跳到第 (9) 步本身就跳过了第 (4) 步的 IntentInterpreter；ADR-002 写“本回合不调用任何工具”。另外跳过第 (8) 步意味着车主在同一条消息里既描述红线症状又同意救援并给出位置时，不会按 FR2.4 建单，这种情况没有说明。 | 统一两处说法，并写明红线命中且同一消息已含救援同意和区县位置时的处理（建单或下一轮再建）。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > Session.clarify_turns 与 TriageAssessment.clarify_count | 追问次数同时出现在 SessionMemory 的 Session 和 TriageService 的 TriageAssessment 中，同一事实有两个归属，max_clarifying_turns 的计数以哪个为准不清楚。 | 指定追问次数只由 Session 保存，TriageAssessment 只读取或删除该属性。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 无（本阶段未列验证工具） | 人工核对 | 组件名唯一；所有 component 和 owned_by 均已声明；depends_on 与 dependents 对称；依赖图无环；每个实体只有一个归属并有标识；traceability.json 覆盖 FR1.1 至 FR11.3 共 35 项，目标均能在目录中找到。唯一的对称性缺口是 ADR-005 中 SessionMemory 调用 PrivacyFilter 未进目录（见上表）。 |

### Summary

组件边界清楚，代码编排加两道红线检查的决定与 must_call、must_not_call 的可复现要求一致，目录结构本身无环且引用完整。批准前值得考虑两点：跨回合的症状码和风险等级没有归属，CORE-06 第 2 轮会因此失败；拦截回合和无车辆回合的条款引用来源没有定义，citations_include 断言可能不稳定。
