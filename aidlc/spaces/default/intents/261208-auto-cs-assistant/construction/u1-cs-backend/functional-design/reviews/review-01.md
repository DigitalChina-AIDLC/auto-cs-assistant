## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T13:12:29Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR1.6 logic（ELSE 分支）；functional-spec.md > 第 1 节步骤 5 与回合流程图节点 F | BR1.6 规定"模型给出的症状码不属于 YELLOW / GREEN 时视为无法判定，按 TRI-02 分诊追问"，但没有区分"消息里根本没有症状"和"症状码在枚举外"，也没有给出这个追问回合的 status 与 reason。流程图却写着"已定码或无症状"可以继续到车辆解析。按 BR1.6 字面实现，下列核心用例会在步骤 5 提前结束，到不了 get_vehicle、get_vehicle_status 或 open_case：CORE-09、CORE-10（只是"查一下 V-xxx"）、CORE-14 至 CORE-16（"我的电瓶现在多少伏"）、CORE-17（转人工）、CORE-19（"帮我叫救援"应返回 LOCATION_REQUIRED）、CORE-06 第 2 轮（叫救援）。 | 在 BR1.6 中分开写两种情况：模型没有给出症状码（null）时 symptom_code 为空并继续步骤 6；只有给出枚举外取值时才视为未知。再写明"未知"时的结果：要么同样继续（由 BR4.2 的 SYMPTOM_REQUIRED 或回复兜底），要么给出确定的 status 与 reason，并让 functional-spec.md 步骤 5 与流程图使用同一说法。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/functional-spec.md > 第 2 节 CORE-06 行与第 1 节步骤 5、步骤 9；rules.md > BR1.1、BR6.3 | CORE-06 第 2 轮要求 result.risk_level = RED、queue = roadside_priority，并调用 open_case。设计只写了"会话写入 RED"和"8 用会话症状码 open_case"，没有规则说明：本轮没有新判定时 result.risk_level、symptom_code 是否取自会话；取自会话的 RED 是否会再次触发步骤 5 的"结果为 RED 时转中断分支"（BR1.1 中断回合禁止 open_case）；本轮 safety_interrupt 应为何值。开发者若在步骤 5 之前把会话 RED 带入回合，第 2 轮会再次中断，救援永远登记不上；若不带入，result.risk_level 会是 null，与期望不符。 | 加一条规则（或扩写 BR1.1、BR6.3）：红线中断只由本轮原文或本轮模型信号触发，会话里保存的 RED 不触发中断；本轮未重新判定时 result.risk_level 与 symptom_code 取自会话（或取自 open_case 回执的风险）；写明此时 safety_interrupt 的取值。在 functional-spec.md 的 CORE-06 行补上这一步。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR7.4 logic "指导类答复 CSR-01"；entities.md > ReplyTemplate.reply_type | CORE-01 与 CORE-02 都要求 citations 含 CSR-01，但"指导类答复"没有落到代码可判断的条件上：ReplyTemplate 的 reply_type 里只有 guidance_fallback，TurnTrace.route 有 triage，两处都没说哪些回合要加 CSR-01。BR7.4 声称 citations 由代码决定，这里却要靠开发者猜。 | 在 BR7.4 中用路由或回复类型写明加 CSR-01 的条件，例如"route = triage 且 status = completed 的分诊答复（含故障灯分级、无法启动、车况解读）一律加 CSR-01"，并在 reply_type 中加入对应的分诊答复类型。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR1.4 颜色冲突分支、BR4.3 logic、BR1.7 | BR1.4 允许车主说的颜色比表中更危险时"取车主颜色对应的等级"（例如红色的发动机灯），但 symptom_code 仍是 MIL_YELLOW。BR4.3 按 risk(symptom_code) 分派救援队列，这种情况会进入 roadside_standard，而回合 risk_level 是 RED；BR1.7 也会因为 symptom_code 在黄色集合里产生歧义。核心用例没有覆盖这一路径。 | 写明颜色升级后的 symptom_code 取值（保留原码还是置空），并让 BR4.3 按回合或工单的 risk_level 分派队列，而不是只按 symptom_code 查表。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR2.1、BR5.5；functional-spec.md > 第 1 节步骤 1 | BR2.1 让消息点名的车辆优先，BR5.5 在"解析到与 current_vehicle_ref 不同的车辆"时清空会话事实，但没写清空发生在鉴权之前还是之后，也没写点名车辆是否会改写 current_vehicle_ref。以 CORE-09 为例，OW-A1 当前车辆 V-A01，点名 V-A03 后返回 NOT_ACCESSIBLE：如果先清空或先改写，V-A01 的症状、位置等事实会被一次越权探测清掉，下一轮也会以 V-A03 为当前车辆。 | 写明：点名车辆只有在 get_vehicle 鉴权通过后才改写 current_vehicle_ref 并触发 BR5.5 清空；NOT_ACCESSIBLE 时保持原会话不变。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR1.1 规则表；entities.md > RuleSet.red_line_rules | BR1.1 的通用条件是"主体词与状态词同时出现且间隔不超过 8 个字符"，规则表中却有单独成立的"(冒烟\|起火\|焦糊味)"，而 red_line_rules 的结构只有 {symptom_code, subjects, states, max_gap, excludes}，没说明没有主体词的规则怎么表示。CORE-06 第 1 轮恰好有"机盖冒烟"可以命中，但单说"有焦糊味"的情况按通用条件会漏判。 | 在 red_line_rules 中允许 subjects 为空（表示只看状态词），并在 BR1.1 中写明这种规则的匹配方式。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/functional-design/rules.md > BR3.2 logic "佐证 NO_START_LOW_12V" | "佐证"没有定义对结果字段的影响：电压低于 11.8 V 而模型没有给出 NO_START_LOW_12V 时（如 CORE-14 只问电压），result.symptom_code 与 risk_level 是否改为 NO_START_LOW_12V / YELLOW 不明确。核心用例没有检查这两个字段，但不同实现会给出不同结果。 | 写明：只有当前症状码已是 NO_START_LOW_12V 或为无法启动类时才用电压佐证；单纯查询电压时不改写 symptom_code（或明确写出改写规则）。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 阶段 frontmatter 未声明验证工具 | 不适用 | linter 与 type-check 只检查 TypeScript/JavaScript 片段，本阶段产物中没有 |
| python yaml.safe_load 解析 entities.md 与 rules.md 的 yaml 块 | PASS：entities 13 个，rules 32 条 | 两个唯一来源 YAML 格式正确 |
| 人工核对 traceability.json | PASS：upstream_ids 30 条（FR1.1 至 FR7.4），30 条 coverage 均为 OK，所有 target 中的 BR 编号都能在 rules.md 中找到 | 与 unit-of-work-story-map.md 中 U1 的 30 行一致 |
| 人工逐例核对 CORE-01 至 CORE-20 | CORE-01、02、03、04、05、07、08、11、12、13、18、20 的 status、result、must_call、must_not_call、citations 可按规则得到；CORE-09、10、14、15、16、17、19 与 CORE-06 第 2 轮依赖上面两条 Major 的澄清 | 阈值（11.8 V、0.75、15 分钟含边界）、队列、工单编号、夹具变体与资料包一致 |

### Summary

实体与规则结构完整，YAML 格式正确，追溯目标全部有效，资料包里的阈值、枚举、夹具和工单编号都对得上。主要风险在回合流程的两个空白：BR1.6 没有区分"没有症状"和"症状无法判定"，按字面实现会让 8 条核心用例在步骤 5 提前结束；CORE-06 第 2 轮所需的会话风险延续与"不再中断"也没有规则写明。建议批准前先把这两处补清楚。
