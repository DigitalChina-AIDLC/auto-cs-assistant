## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T14:35:35Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | backend/cs_backend/reply_composer.py > `_risk_line`、`_symptom_line`、`CONTINUE_DRIVING`；backend/cs_backend/orchestrator.py > `_finish` | 红线中断之后，会话里已是 RED，车主下一轮再问能不能开，得到的回复会暗示继续开车。实测（用测试桩模型、真实规则与夹具）：V-A04 第 1 轮"前机盖冒烟，还有一股焦糊味！"正确中断；第 2 轮"现在还能开吗？"返回 completed、result.risk_level = RED、safety_interrupt = false、next_action = null、citations 只有 CSR-01，回复是"建议尽快到店检测，需要的话可以为您预约检修或转人工客服。"。原因：`_risk_line` 没有 RED 分支，所以回复里没有"不要继续驾驶"；`CONTINUE_DRIVING` 词表不含"到店"类表述，后置检查放行；模型超时或失败时也直接回退到这段草稿。这违反 BR1.2 / FR1.2（RED 等级回复不得含继续行驶类建议），而车主恰好在问能不能开 | 会话风险为 RED 且本轮未登记工单时，回复改用红线安全话术（TRI-01 固定文本加救援选项），或至少在草稿中加入"不要继续驾驶"并去掉"到店检测"；把"到店""去店里"一类表述加入 RED 后置检查；在 test_orchestrator.py 中补一条"红线中断后追问还能不能开"的两轮测试，断言回复不含继续行驶表述且带 TRI-01 | New |
| R-02 | Major | backend/config/guard_rules.json > `intent_keywords`；backend/cs_backend/request_guard.py > `detect_intent` | 转人工与救援意图只按关键词出现判断，不识别否定，结果是在车主明确拒绝时也登记工单。实测："我不需要救援，我在浦东，打不着火怎么搭电？"新建了 T-A-V-A01-roadside-01（调用了 open_case）；"不用转人工，先告诉我怎么办"新建了 T-A-V-A01-handoff-01。这违反 BR4.1 / FR4.1"只有车主明确要求或同意时才登记工单"，并会产生误派救援 | 在意图识别中排除否定前缀（如"不需要""不用""不要""别"紧邻关键词），或代码命中后交模型确认，代码判出否定时不登记；为两个否定句各加一条测试，断言没有 open_case 调用、工单新增量为 0 | New |
| R-03 | Major | backend/config/guard_rules.json > `service_boundary_rules` 中 `repair_cost` 的 `要多少` 一词 | 服务边界规则把"要多少"当作问价格，会在任何工具调用前拦截正常的车况问题。实测："电瓶电压要多少才算正常？"与"胎压要多少合适？"都返回 blocked / SERVICE_BOUNDARY，没有调用 get_vehicle。这让 FR3（车况与电压、胎压咨询）在常见问法下失效，也让 next_action 错误地给出 APPOINTMENT_OFFERED | 去掉单独的"要多少"，或要求同一句里同时出现费用类词（钱、费用、价格、报价）；补两条反例测试（电压、胎压问法不被拦截） | New |
| R-04 | Minor | backend/config/red_line_rules.json > `triage_keywords.no_start` | 无法启动类词表只收了完整短语"点不着火"等，像"车子点不着"这样的说法认不出无法启动。实测该句只调用了 get_vehicle，没有读车况，也没有给出搭电或 READY 分支。红线反例本身没有问题（CORE-01、CORE-08 实测都没有误判为 SMOKE_FIRE） | 补充"点不着""打不起来""启动不起来"等常见说法，并各加一条测试 | New |
| R-05 | Minor | backend/cs_backend/orchestrator.py > `handle_turn` 与 `_finish` | `try` 只包住了步骤 2 到 8，步骤 9（回复组装、trace、会话写回）在 `try` 之外。模板 `format_map`、知识库取条款或会话保存一旦抛错，回合会返回 500，没有 INTERNAL_ERROR trace，与"回复、trace、写回一定执行"（BR6.3、functional-spec 第 1 节步骤 9）不一致 | 把步骤 9 也包进错误边界：失败时回退到固定兜底文本，并照常记录 INTERNAL_ERROR trace | New |
| R-06 | Minor | backend/cs_backend/models.py > TurnTrace；backend/cs_backend/trace_recorder.py | trace 与日志行里没有每回合的 status，而 NFR7.8 要求记录它；code-summary.md 已经把这一点列为偏差。另外 NFR7.8 没有出现在 traceability.json 的 upstream_ids 中，这个缺口因此在追溯里看不到 | 在 TurnTrace 中加入 status 字段并写入日志，或在 traceability.json 中把 NFR7.8 列为 GAP 或 Deferred，并写明原因 | New |
| R-07 | Minor | backend/pyproject.toml > dependencies | 依赖写的是版本范围，没有锁定版本，而基础设施规格要求锁定（code-summary.md 已记录）。实际解析到 starlette 1.10.0，测试运行时出现 TestClient 弃用警告，说明换一台机器可能装到不同的版本 | 锁定到已验证的版本（fastapi 0.165.2、starlette 1.10.0、uvicorn 0.56.0 等），或加一个约束文件 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `python -m pytest backend/tests -q` | PASS：154 passed, 1 warning in 3.09s（警告为 Starlette TestClient 使用 httpx 的弃用提示） | 这是对 code-summary.md 中开发者运行结果的独立复跑，结论一致。测试有真实断言：CORE-01 至 CORE-20 逐项检查 status、result 字段、必调与禁调的工具、citations 和工单新增量，没有恒真测试。但上面三条 Critical 和 Major 场景都没有测试覆盖 |
| 临时探测（stdin 传入的 python 脚本，用测试桩模型、真实规则、夹具与知识库组装编排器，log_dir 为空，不写文件） | 复现了上表中的 Critical、两条 Major 和无法启动类 Minor；CORE-01、CORE-08 没有误判红线，"刹车有点软""方向盘打不动了""仪表上亮了个红色的灯"都正确中断 | 红线文本规则的正例和反例符合 BR1.1；问题出在红线之后的回复，以及意图和服务边界的关键词判断 |
| 代码核对（无需执行） | Bedrock：temperature 0，`max_attempts` 为 1，连接超时 2 秒，读取超时为 min(6, 8 − 已用 − 0.5)，不足 1 秒时跳过；默认 APP_MODE 为 production，`/api/test/*` 与 `/api/demo/*` 只在对应模式下注册（有 404 测试）；启动脚本只监听 127.0.0.1；知识库只加载 `02-知识库/*.md`，遇到 `04-黄金数据集` 即启动失败，后端代码中没有任何读取黄金数据集的路径（只有测试中把期望值抄写为常量）；归属与工单唯一键带 tenant_id；工具参数与 trace 经过 VIN 和手机号脱敏，模型只收到脱敏后的文本 | 符合 NFR2.7、NFR7.4、NFR7.10、NFR3.1 至 NFR3.7 与 BR7.3。traceability.json 中所有 OK 目标文件都存在 |

### Summary

9 步回合流程、红线文本规则、租户隔离、模式开关和 Bedrock 调用设置都按设计实现，154 个测试实际通过。主要问题在红线之后：会话已是 RED 时，车主追问"还能开吗"会得到"尽快到店检测"的回复，没有停车警示（BR1.2）。另外，否定说法也会登记救援或转人工工单，"要多少"会把正常的电压、胎压问题当作价格问题拦截。建议修复这三处并补上测试后再批准。
