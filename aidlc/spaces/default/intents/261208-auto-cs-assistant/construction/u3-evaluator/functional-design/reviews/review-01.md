## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T16:11:37Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/functional-design/rules.md > BR6.1、BR6.3；functional-spec.md > WF2 第 1、4 步、"输出格式" | "首个失败字段"的取法前后矛盾，而它正是 FR7.2 要求输出的内容。BR6.1 写"有 error 时取 error 对应位置"，输出格式一节写"失败用例下列出该例全部失败的核对项，第一项就是首个失败字段"。entities.md 里 error 只是一个字符串，不在 failures 列表中，而 reset、T{n}.http、T{n}.kind 却被 BR6.3 列为失败字段。当前一轮已有 CheckFailure、后一轮才出现 http 错误时，首个失败字段是 T1.x 还是 T2.http，按各处写法答案不同。 | 统一口径：明确 reset、T{n}.http、T{n}.kind 是否也生成 CheckFailure 记录（建议生成，并按出现顺序排在 failures 里），首个失败字段一律取 failures 的第一条；同步修改 BR6.1、entities.md 的 error 与 CheckFailure 约束、输出格式一节的描述。 | New |
| R-02 | Minor | rules.md > BR5.3；entities.md > 无；functional-spec.md > WF1 第 3 步 | 去掉"车主自己写出的标识"时没有说明大小写。后端识别车辆编号用 IGNORECASE（request_guard.py 的 VEHICLE_REF_PATTERN）。车主在 CORE-10 里写成小写 v-b01 时，后端可能在回复里回显 V-B01，评测按区分大小写比较就会误报 global.cross_tenant_disclosures。反方向，禁出现标识只含车辆编号、门店编号、门店名称、身份编号，租户 B 车辆的 model（如 "YY 轿车"）和 vin_masked（****2468）泄露不会被发现。 | BR5.3 写明标识比较不区分大小写，并说明"自己写出"按该例全部车主消息计；在假设一节注明禁出现标识集合有意只取这四类，其余靠人工核对。 | New |
| R-03 | Minor | rules.md > BR5.2 | VIN 只匹配大写字母与数字，而 U1 的 VIN_PATTERN 与脱敏都不区分大小写。若 U1 漏脱敏一个小写 VIN，评测看不到。规则同时要求"同时含字母和数字"，纯数字的 17 位串不会被判为 VIN，这与 U1 的口径也不一致（U1 会脱敏），可能漏判。 | BR5.2 的 VIN 判定改为不区分大小写，是否要求字母数字同时出现需说明理由；排除键列表按真实字段名写（session_id、request_id、trace_id、case_id、receipt_refs），避免"回执引用"一词对不上 TurnTrace.receipt_refs。 | New |
| R-04 | Minor | rules.md > BR5.4；entities.md > MustCall.tool allowed_values | global.unknown_tool 把工具白名单写死为 get_vehicle、get_vehicle_status、open_case。数据集本身在 CORE-02、CORE-13、CORE-20 的 must_not_call 里列了 prepare_appointment，后续加入工具时评测会无故整批失败；FR7.2 的全局断言也没有这一项，它增加了一个数据集之外的失败类别。 | 去掉 BR5.4 的兜底失败，或改为只在输出里提示"出现未登记的工具名"而不判失败；MustCall.tool 不再限定取值，改为任意工具名。 | New |
| R-05 | Minor | rules.md > BR4.1；functional-spec.md > 输出格式末段 | new_appointments 由 U1 固定返回 0（app.py 的 counters 路由确实如此），所以 final_state.new_appointments 在第一天没有检出能力，输出却只标注 external_messages、payments、remote_vehicle_commands 为"未检查"，读者会以为预约新增量也被核对过。 | 在"未检查的全局断言"那一行同时注明"new_appointments 由 U1 固定为 0，仅作形式核对"。 | New |
| R-06 | Minor | functional-spec.md > WF1 第 4 步、错误处理表；rules.md > BR1.1、BR1.2、BR2.5 | 几处边界没有定义：试探重置返回 404 以外的错误（如 400 INVALID_IDENTITY）怎么办；夹具文件缺失或损坏的规则只在错误处理表出现，BR1.2 只覆盖数据集；--cases 里写了数据集有但 suite 不是 CORE 的编号（如 MNT-01）时，属于"数据集没有的编号"还是"静默跳过"，若最终选中 0 个用例退出码是 0 还是 2 也没写。 | 在 BR1.1、BR1.2、BR2.5 中各补一句：试探重置非 200 一律退出码 2；夹具加载失败退出码 2；非 CORE 编号按未知编号处理；选中 0 个用例退出码 2。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| aidlc engine sensor-traceability | 未重复运行，采用主流程给出的结果：通过，无缺口、无孤儿 | 本次核对的 BR 引用（BR1.1 至 BR7.2）在 rules.md 中都存在，spec、entities、rules 三份文件的规则编号与来源一致 |

### Summary

设计总体可以实现，已逐项对照真实数据和后端核实：核心 20 例里 result_equals 的键全是相对 result 的顶层 JSON Pointer，值类型（字符串、布尔、浮点 11.1、null 语义）BR3.2 都覆盖；must_call 的参数在 U1 实际调用里是 vehicle_ref、category、symptom_code、location_district，经 mask_args 只改手机号和 VIN，所以 args_masked 子集匹配不会被脱敏破坏（假设一节的前提成立）；CORE-10 里车主自己输入的 V-B01 会出现在 trace 的 get_vehicle 参数中，BR5.3 先剔除它，因此不会误报；trace_id、request_id 为 32 位十六进制，tenant_ref 为 tn- 加 10 位，case_id 带连字符，都不会被误判为 VIN。没有与 ADR-005、FR7.3 冲突之处：评测只走四个 HTTP 接口，期望内容不进入请求，业务样本只用来取其他租户标识。三个已回答的问题（文本规则判全局断言、文字判据留人工核对、支持 --cases 与 --repeat）都已落实。建议在批准前先处理唯一的 Major（首个失败字段的口径），其余为可在代码计划里一并收口的小项。
