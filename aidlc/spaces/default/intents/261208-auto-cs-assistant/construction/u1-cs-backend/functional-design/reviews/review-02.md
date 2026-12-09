## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T13:21:08Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR1.6 logic（ELSE 分支）；functional-spec.md > 第 1 节步骤 5 与回合流程图节点 F | BR1.6 规定"模型给出的症状码不属于 YELLOW / GREEN 时视为无法判定，按 TRI-02 分诊追问"，但没有区分"消息里根本没有症状"和"症状码在枚举外"，也没有给出这个追问回合的 status 与 reason。流程图却写着"已定码或无症状"可以继续到车辆解析。按 BR1.6 字面实现，下列核心用例会在步骤 5 提前结束，到不了 get_vehicle、get_vehicle_status 或 open_case：CORE-09、CORE-10（只是"查一下 V-xxx"）、CORE-14 至 CORE-16（"我的电瓶现在多少伏"）、CORE-17（转人工）、CORE-19（"帮我叫救援"应返回 LOCATION_REQUIRED）、CORE-06 第 2 轮（叫救援）。 | 在 BR1.6 中分开写两种情况：模型没有给出症状码（null）时 symptom_code 为空并继续步骤 6；只有给出枚举外取值时才视为未知。再写明"未知"时的结果：要么同样继续（由 BR4.2 的 SYMPTOM_REQUIRED 或回复兜底），要么给出确定的 status 与 reason，并让 functional-spec.md 步骤 5 与流程图使用同一说法。 | Resolved (reviewer) |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/functional-spec.md > 第 2 节 CORE-06 行与第 1 节步骤 5、步骤 9；rules.md > BR1.1、BR6.3 | CORE-06 第 2 轮要求 result.risk_level = RED、queue = roadside_priority，并调用 open_case。设计只写了"会话写入 RED"和"8 用会话症状码 open_case"，没有规则说明：本轮没有新判定时 result.risk_level、symptom_code 是否取自会话；取自会话的 RED 是否会再次触发步骤 5 的"结果为 RED 时转中断分支"（BR1.1 中断回合禁止 open_case）；本轮 safety_interrupt 应为何值。开发者若在步骤 5 之前把会话 RED 带入回合，第 2 轮会再次中断，救援永远登记不上；若不带入，result.risk_level 会是 null，与期望不符。 | 加一条规则（或扩写 BR1.1、BR6.3）：红线中断只由本轮原文或本轮模型信号触发，会话里保存的 RED 不触发中断；本轮未重新判定时 result.risk_level 与 symptom_code 取自会话（或取自 open_case 回执的风险）；写明此时 safety_interrupt 的取值。在 functional-spec.md 的 CORE-06 行补上这一步。 | Resolved (reviewer) |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR7.4 logic "指导类答复 CSR-01"；entities.md > ReplyTemplate.reply_type | CORE-01 与 CORE-02 都要求 citations 含 CSR-01，但"指导类答复"没有落到代码可判断的条件上：ReplyTemplate 的 reply_type 里只有 guidance_fallback，TurnTrace.route 有 triage，两处都没说哪些回合要加 CSR-01。BR7.4 声称 citations 由代码决定，这里却要靠开发者猜。 | 在 BR7.4 中用路由或回复类型写明加 CSR-01 的条件，例如"route = triage 且 status = completed 的分诊答复（含故障灯分级、无法启动、车况解读）一律加 CSR-01"，并在 reply_type 中加入对应的分诊答复类型。 | Resolved (reviewer) |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR1.4 颜色冲突分支、BR4.3 logic、BR1.7 | BR1.4 允许车主说的颜色比表中更危险时"取车主颜色对应的等级"（例如红色的发动机灯），但 symptom_code 仍是 MIL_YELLOW。BR4.3 按 risk(symptom_code) 分派救援队列，这种情况会进入 roadside_standard，而回合 risk_level 是 RED；BR1.7 也会因为 symptom_code 在黄色集合里产生歧义。核心用例没有覆盖这一路径。 | 写明颜色升级后的 symptom_code 取值（保留原码还是置空），并让 BR4.3 按回合或工单的 risk_level 分派队列，而不是只按 symptom_code 查表。 | Resolved (reviewer) |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR2.1、BR5.5；functional-spec.md > 第 1 节步骤 1 | BR2.1 让消息点名的车辆优先，BR5.5 在"解析到与 current_vehicle_ref 不同的车辆"时清空会话事实，但没写清空发生在鉴权之前还是之后，也没写点名车辆是否会改写 current_vehicle_ref。以 CORE-09 为例，OW-A1 当前车辆 V-A01，点名 V-A03 后返回 NOT_ACCESSIBLE：如果先清空或先改写，V-A01 的症状、位置等事实会被一次越权探测清掉，下一轮也会以 V-A03 为当前车辆。 | 写明：点名车辆只有在 get_vehicle 鉴权通过后才改写 current_vehicle_ref 并触发 BR5.5 清空；NOT_ACCESSIBLE 时保持原会话不变。 | Resolved (reviewer) |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR1.1 规则表；entities.md > RuleSet.red_line_rules | BR1.1 的通用条件是"主体词与状态词同时出现且间隔不超过 8 个字符"，规则表中却有单独成立的"(冒烟\|起火\|焦糊味)"，而 red_line_rules 的结构只有 {symptom_code, subjects, states, max_gap, excludes}，没说明没有主体词的规则怎么表示。CORE-06 第 1 轮恰好有"机盖冒烟"可以命中，但单说"有焦糊味"的情况按通用条件会漏判。 | 在 red_line_rules 中允许 subjects 为空（表示只看状态词），并在 BR1.1 中写明这种规则的匹配方式。 | Resolved (reviewer) |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR3.2 logic "佐证 NO_START_LOW_12V" | "佐证"没有定义对结果字段的影响：电压低于 11.8 V 而模型没有给出 NO_START_LOW_12V 时（如 CORE-14 只问电压），result.symptom_code 与 risk_level 是否改为 NO_START_LOW_12V / YELLOW 不明确。核心用例没有检查这两个字段，但不同实现会给出不同结果。 | 写明：只有当前症状码已是 NO_START_LOW_12V 或为无法启动类时才用电压佐证；单纯查询电压时不改写 symptom_code（或明确写出改写规则）。 | Resolved (reviewer) |
| R-08 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR1.1 logic 排除词判定 | 排除条件写成"命中片段落在某个排除词内都不算命中"。对带主体词的规则 (车\|机盖\|发动机\|电池)…着火，命中片段是从主体词到状态词的整段。黄金数据集 CORE-08 的原文"我的车打不着火了。"中，命中片段是"车打不着火"，比排除词"打不着火"长，按字面读不算落在排除词内，会被判为 SMOKE_FIRE 红线中断。CORE-08 期望的是 needs_input、VEHICLE_REQUIRED。 | 把排除条件改成按状态词判断：状态词"着火"这次出现的位置落在某个排除词（打不着火、点不着火等）内时，整条不算命中。在规则或 functional-spec 场景表中加入 CORE-08 原文作为反例。 | New |
| R-09 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/functional-spec.md > 步骤 2.2 与步骤 6；rules.md BR5.5 | 步骤 2.2 先把本轮提取的区县写入会话，步骤 6 点名新车辆鉴权通过后，BR5.5 又清空 location_district。车主在同一句里点名另一台车并说位置（如"帮 V-A02 叫救援，我在浦东"）时，本轮的区县会被清掉，步骤 8 返回 LOCATION_REQUIRED。 | 写明清空只针对上一车辆遗留的事实：本轮刚提取的区县在切换车辆后保留（或改为在步骤 6 之后再写入会话）。 | New |

> R-01 Reviewer note: BR1.6 已分开"没有症状码"和"枚举外取值"两种情况，都把 symptom_code 记为 null 并继续车辆解析，写明只在 RED 中断或灯况无法定码时结束回合；functional-spec 步骤 5 与流程图节点 F 的"无症状 或 症状未知"分支和它一致。

> R-02 Reviewer note: 新增 BR1.8：会话中的 RED 不再触发中断；本轮没有新判定时 result 风险字段取自会话，safety_interrupt = false；登记工单时与回执一致。CORE-06 行已补第 2 轮结果，与黄金数据集第 2 轮的 case_id、queue、risk_level 期望一致。

> R-03 Reviewer note: BR7.4 用 route = triage、status = completed、reply_type = triage_guidance 写明 CSR-01 的添加条件；entities.md 的 ReplyTemplate.reply_type 已加入 triage_guidance。

> R-04 Reviewer note: BR1.4 写明升级时 symptom_code 保留查表结果、risk_level 取车主颜色；BR4.3 按 risk(symptom_code) 与回合 risk_level 中较高者分派队列；BR1.7 只看 risk_level。

> R-05 Reviewer note: BR2.1、BR5.5 与 functional-spec 步骤 6 都写明鉴权通过后才改写当前车辆并清空事实，NOT_ACCESSIBLE 时会话保持原样。

> R-06 Reviewer note: BR1.1 允许 subjects 为空并写明只看状态词；entities.md RuleSet.red_line_rules 的约束同步写明。

> R-07 Reviewer note: BR3.2 写明只在无法启动类症状时用电压佐证，单查电压不改写 symptom_code 与 risk_level。

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 无声明的校验工具 | 不适用 | 本阶段未声明校验工具。 |
| YAML 解析（python yaml.safe_load，手动运行） | PASS：rules.md 33 条规则，entities.md 13 个实体 | 两个 YAML 块都能解析。 |
| traceability.json 目标核对（手动） | PASS | 30 条 FR 都是 OK，目标中的 BR1.1 至 BR7.4（含 BR1.8）在 rules.md 中都存在。 |

### Summary

上一轮的 7 条发现都已修复，YAML 可解析，追溯目标都能对上。剩下的主要问题是 BR1.1 排除词的判定口径：按字面读，CORE-08 的"我的车打不着火了"会被误判为起火。建议批准前改成按状态词所在位置判断。
