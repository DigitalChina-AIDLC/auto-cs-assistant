## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T12:20:13Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > TurnOrchestrator behaviour 第 4 步；ModelAdapter behaviour | 第 4 步把车主原文交给 ModelAdapter 抽取意图、车辆引用和区县。ModelAdapter 只写明“生成调用只接收已经脱敏的事实”，抽取调用的输入没有任何脱敏。CORE-18、CORE-06 第 2 轮的原文带街道级位置（如“沪南公路边上”“张江地铁站旁边的停车场”），车主也可能在原文里写手机号。FR5.3 要求模型上下文中位置只保留到区县、不出现手机号；FR4.2 还写明区县由“代码从车主描述中提取”，而本设计改成了模型抽取，且“区县的封闭枚举”在任何组件里都没有来源。 | 指定由哪个组件在调用模型之前对原文脱敏（去掉手机号、完整 VIN、街道与地标），并把区县提取放到代码中（例如 SafetyTriage 或一个专门的位置解析职责，配一张区县表），模型只拿到脱敏后的文本；或者在 decisions.md 中记录偏离 FR4.2/FR5.3 的理由并请需求方确认。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > RequestGuard behaviour（PRIVATE_FIELDS 规则） | RequestGuard 是只看原文的关键词纯函数，却要拦截“他人车辆信息”并返回 PRIVATE_FIELDS。它不知道车辆归属，无法判断哪台车是“他人的”。CORE-09（“帮我查一下 V-A03 的车况。”）和 CORE-10（“查一下 V-B01 的车辆信息。”）要求先调用 get_vehicle 再返回 NOT_ACCESSIBLE；若关键词把“查某车的车况/车辆信息”判为他人车辆信息，这两例的 must_call 会失败。两条规则的边界没有写明。 | 在 RequestGuard 的 behaviour 中写明 PRIVATE_FIELDS 只拦截索要敏感字段（完整 VIN、手机号、车主身份等）的请求；点名某台车查询档案或车况一律放行，由 VehicleService 归属校验返回 NOT_ACCESSIBLE。为 CORE-09、CORE-10 的原句各加一条“不得命中”的反例测试。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > CaseService behaviour 与 depends_on | CaseService 写明“先按可信上下文校验车辆归属”（FR4.1、ADR-003 第二道校验），但车辆的 owner_id、tenant_id 属于 VehicleService 的 Vehicle，而 CaseService 的 depends_on 只有 SafetyTriage。这是没有写出来的依赖；Units Generation 若把两者拆到不同单元，CaseService 拿不到归属数据。 | 在 CaseService 的 depends_on 增加 VehicleService（取归属），并在 VehicleService 的 dependents 中对称补上；或写明归属校验由谁完成、CaseService 从哪里取数据。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > ChatGateway responsibilities（测试控制接口） | 测试控制接口要“重置夹具与会话”“读取工单与预约计数”。会话归 TurnOrchestrator 所有，但 ChatGateway 对 TurnOrchestrator 的 interaction 只写了处理回合；预约新增量（FR7.2 final_state 的 new_appointments，CORE-20 要求为 0）没有任何组件或实体负责计数。 | 在 ChatGateway 对 TurnOrchestrator 的 interaction 中加上测试模式重置会话；写明预约新增量第一天由谁给出（例如固定为 0，因为第一天没有预约工具），避免评测读取一个无人负责的计数。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > SafetyTriage 实体 RuleSet 与 VehicleService behaviour | RuleSet 包含 cache_ttl_minutes_inclusive，归 SafetyTriage 所有，但按 15 分钟判定 cache / historical 的是 VehicleService，它不依赖 SafetyTriage。同一个阈值由两个组件各自读取，规则版本升级时可能不一致。 | 明确缓存时效阈值的唯一归属：要么由 VehicleService 自己持有该配置，要么由 VehicleService 把 fetched_at 交给 SafetyTriage 判定来源。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > TurnOrchestrator behaviour 第 2、3 步 | 红线“中断”时是否仍执行第 8 步（ReplyComposer 出固定话术、TraceRecorder 记 trace、写回会话）没有写明。CORE-06 第 2 轮（“好，帮我叫救援，我在上海市浦东新区沪南公路边上。”）要以第 1 轮判出的 SMOKE_FIRE 调用 open_case，这依赖第 1 轮中断时把症状码和风险等级写入会话；拦截分支同样需要 trace。 | 写明中断与拦截分支跳过的只是工具调用，仍然执行回复、trace 和会话写回，并把 symptom_code、risk_level 写入 ConversationSession。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/inception/domain-design/components.md > 实体 ReplyTemplate、TurnTrace、EvalCaseResult | ReplyTemplate.clause_ids 指向 KnowledgeBase 的 Clause，TurnTrace.receipt_refs 指向 CaseService 的 Case，但都没有在 references 中声明；EvalCaseResult.case_id 是黄金集用例编号，与 Case 的 case_id 同名，容易混淆。 | 为 ReplyTemplate 和 TurnTrace 补上 references；把 EvalCaseResult 的属性改名为 eval_case_id 一类不与工单编号冲突的名字。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 无（阶段 frontmatter 未声明验证工具） | 人工核对 | 组件名唯一；所有 component 与 owned_by 都是已声明组件；无自依赖；depends_on 与 dependents 全部对称（逐条核对 15 条边）；每个实体只有一个归属组件且有标识；依赖图无环；数据库、Bedrock、日志均列为 external_dependencies。traceability.json 覆盖 FR1.1 至 FR7.4 全部 30 个编号，均为 OK，目标都能在 components.md 中找到。 |

### Summary

组件目录结构完整，YAML 满足阶段规定的全部格式规则，30 个 FR 都有对应组件或实体，确定性编排与红线规则引擎的拆分与 NFR1、NFR2 一致。批准前最值得关注的两点：模型抽取调用会拿到含街道位置和手机号的原文，与 FR5.3、FR4.2 冲突；RequestGuard 的“他人车辆信息”关键词规则若写宽，会让 CORE-09、CORE-10 在调用 get_vehicle 之前被拦截。
