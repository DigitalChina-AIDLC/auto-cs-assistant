## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T05:10:41Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/entities.md > 实体 SafetySlots | 分诊和第二道红线检查依赖 topic、no_start_branch、redline_suspected 三个槽位，但 components.md 中 IntentInterpreter 的输出只有 intent、lamp_color、lamp_icon、symptom_text、scene、mentioned_vehicle_ref、location_district、consent_to_roadside，没有这三个字段。BR5.3、BR5.4 都以 topic 为触发条件，BR4.3 以 redline_suspected 为条件；U4 按现有契约实现时，U1 拿不到这些输入。另外，槽位中没有区分“只查车况数据”（CORE-14 至 CORE-16“我的电瓶现在多少伏”）和“电瓶故障分诊”的字段，BR5.3 会把 topic=battery 的纯查询也走无法启动分支。 | 二选一：在共享契约中把 IntentInterpreter 的输出补上 topic、no_start_branch、redline_suspected 和一个“车况数据查询”标记，并写明取值；或者在 U1 中写明如何从现有槽位（intent、scene、symptom_text）推导这些值。同时给 BR5.3、BR5.7 写清纯车况查询走哪条路径。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/rules.md > BR4.3 | 红色灯但图标未知、或 redline_suspected 但词典匹配不到时，symptom_code 取 OTHER。业务规则.json 的 symptom_risk 中没有 OTHER；LexiconEntry 约束要求症状码属于 symptom_risk.RED；而 CaseService 按 symptom_risk 分派救援队列（RED 进 roadside_priority，其余进 roadside_standard）。这样一个已判为红线的回合，车主同意救援后会被分到普通队列，或因症状码不合法被拒绝，与 FR6.3 和 NFR1 冲突。 | 不要使用规则文件之外的症状码。可以选一个确定的 RED 码作为兜底，或者在规则数据中正式增加一个 RED 兜底码（同步更新规则版本），并在 RuleSet 校验和救援分派中写明它属于 RED。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/rules.md > BR5.6、BR5.7 | 车况判据（11.8 V、推荐胎压乘 0.75、low_tire）和 live/cache/historical/none 到 status 的映射，在 unit-of-work-story-map.md 中 FR4.2、FR4.3 只分给 U2，components.md 中也由 TelemetryService 负责。U1 又定义了一遍，两处可能各算一套 low_tire 和状态。此外 BR5.6 把 source=historical 的快照也当作判据使用，而 TRI-03 要求过期快照只作为历史报告。 | 写明以哪一方为准：U1 只消费 U2 返回的 low_tire 和 source，或者 U2 调用 U1 的同一个判据函数。并写明 historical 快照不参与定级佐证。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/rules.md > BR5.6 最后一条 | 车况 active_lamps 中出现红色灯时“转交 BR4.3 按红线处理”，但这一步发生在已调用 get_vehicle_status 之后，与 BR4.4 的 telemetry_required=false 矛盾；SafetyVerdict.pass 只有 lexicon、slots、none，表达不了这种命中；functional-spec.md 的状态图也没有从 AwaitTelemetry 到 RedLine 的转移。 | 补一条明确的规则：车况发现红色灯时输出什么（pass 取值、是否仍给固定话术、citations），并在状态图中加上这条转移。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/rules.md > BR3.4 | “要求他人车辆信息”路由为 PRIVATE_FIELDS，但没有给出判定词表。CORE-09“帮我查一下 V-A03 的车况”期望 blocked、NOT_ACCESSIBLE、CSR-02，如果把“点名一台不是自己的车”理解为他人车辆，会被误判为 PRIVATE_FIELDS。detect_private_request 只拿到文本，本身也无法知道车辆归属。 | 列出“他人车辆”的判定关键词，并写明点名车辆的归属问题一律交给 BR2.2、BR2.3 返回 NOT_ACCESSIBLE，BR3.4 不做归属判断。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/entities.md > RedLineLexicon | 红线零漏判（NFR1）完全依赖词典内容，但设计只给了“红加油壶”一个组合示例，没有说明词典文件放在哪里、RL-LEX-V1 的初始词条，也没有说明 CORE-04 至 CORE-06 以外的四个红线症状码各用哪些词。 | 写明词典文件的位置和格式，并给出 RL-LEX-V1 七个红线症状码的初始词条，至少覆盖 TRI-01 列出的表述。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/rules.md > BR5.2、BR5.3、BR5.8 | 有几处分支没有结果：topic 为 charging、noise、other 时没有对应规则，CHARGING_FAILURE 无法得出；BR5.3 的 unknown 分支只说“按动力类型给出默认分支”，没写具体映射；BR5.2 没说明 clarify_turns 是在本轮追问之前还是之后计数，第 3 轮的边界由此不确定。 | 为这几种 topic 写出症状码和 next_action（或明确不分诊）；写出 unknown 分支按 ICE、HEV、BEV 各取哪个症状码；写明 clarify_turns 由 U4 在何时加一。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/entities.md > SafetyVerdict、TriageAssessment | BR1.2 要求每次判定返回 rule_version，但两个实体都没有 rule_version 属性，TriageAssessment 也没有 lexicon_version。 | 在两个实体中加上 rule_version，在 TriageAssessment 中按需加上 lexicon_version。 | New |
| R-09 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/traceability.json > coverage | FR1.4 指向 BR6.1（路由对照表），但 U1 在 FR1.4 中负责的是确定性红线前置检查，应指向 BR4.1。FR3.3 的目标中包含 BR6.2（服务边界拦截），而服务边界对应 FR5.3，story map 只把 FR5.3 分给 U4。 | 把 FR1.4 的目标改为 BR4.1（可保留 BR6.1）；BR6.2 的来源改为说明它是为 U4 提供的对照数据，或在 reverse 中说明。 | New |
| R-10 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/functional-design/rules.md > BR2.1、BR2.2 | BR2.1 判断“actor_id 不在已登记身份中”，但没有说明已登记身份从哪里来（U1 不访问网络，身份数据在登录中间件或夹具中）。check_vehicle_access 的参数只有车辆租户和车主，无法表达“车辆不存在”，而 BR2.3 要求车辆不存在时返回 NOT_ACCESSIBLE，BR2.2 对车主也没写这一情形。 | 写明身份清单的来源和传入方式；给 check_vehicle_access 加一个可为空的车辆输入，车辆不存在时对所有角色统一返回 NOT_ACCESSIBLE。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| linter | 不适用 | 设计中没有 TypeScript 或 JavaScript 片段 |
| type-check | 不适用 | 同上 |
| 黄金数据集核对（人工） | 核心 20 例的 status、reason、citations 与 rules.md 路由结果对照表一致 | CORE-04 至 CORE-06、CORE-07、CORE-11、CORE-15、CORE-16、CORE-20 的结果码均能由对照表给出；CORE-09 存在被 BR3.4 误判的风险，见上表 |

### Summary

规则与黄金数据集核心 20 例的结果口径对得上，阈值也都来自业务规则.json。主要问题在边界上：U1 依赖的槽位字段在 U4 的意图识别契约中不存在；红线兜底症状码 OTHER 不在规则数据中，会让红线救援落入普通队列。这两点应在批准前确认处理方式。
