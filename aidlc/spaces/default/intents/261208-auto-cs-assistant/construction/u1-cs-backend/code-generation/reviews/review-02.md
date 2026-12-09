## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T15:03:31Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | backend/cs_backend/reply_composer.py > `_risk_line`、`_symptom_line`、`CONTINUE_DRIVING`；backend/cs_backend/orchestrator.py > `_finish` | 红线中断之后，会话里已是 RED，车主下一轮再问能不能开，得到的回复会暗示继续开车。实测（用测试桩模型、真实规则与夹具）：V-A04 第 1 轮"前机盖冒烟，还有一股焦糊味！"正确中断；第 2 轮"现在还能开吗？"返回 completed、result.risk_level = RED、safety_interrupt = false、next_action = null、citations 只有 CSR-01，回复是"建议尽快到店检测，需要的话可以为您预约检修或转人工客服。"。原因：`_risk_line` 没有 RED 分支，所以回复里没有"不要继续驾驶"；`CONTINUE_DRIVING` 词表不含"到店"类表述，后置检查放行；模型超时或失败时也直接回退到这段草稿。这违反 BR1.2 / FR1.2（RED 等级回复不得含继续行驶类建议），而车主恰好在问能不能开 | 会话风险为 RED 且本轮未登记工单时，回复改用红线安全话术（TRI-01 固定文本加救援选项），或至少在草稿中加入"不要继续驾驶"并去掉"到店检测"；把"到店""去店里"一类表述加入 RED 后置检查；在 test_orchestrator.py 中补一条"红线中断后追问还能不能开"的两轮测试，断言回复不含继续行驶表述且带 TRI-01 | Resolved (reviewer) |
| R-02 | Major | backend/config/guard_rules.json > `intent_keywords`；backend/cs_backend/request_guard.py > `detect_intent` | 转人工与救援意图只按关键词出现判断，不识别否定，结果是在车主明确拒绝时也登记工单。实测："我不需要救援，我在浦东，打不着火怎么搭电？"新建了 T-A-V-A01-roadside-01（调用了 open_case）；"不用转人工，先告诉我怎么办"新建了 T-A-V-A01-handoff-01。这违反 BR4.1 / FR4.1"只有车主明确要求或同意时才登记工单"，并会产生误派救援 | 在意图识别中排除否定前缀（如"不需要""不用""不要""别"紧邻关键词），或代码命中后交模型确认，代码判出否定时不登记；为两个否定句各加一条测试，断言没有 open_case 调用、工单新增量为 0 | Resolved (reviewer) |
| R-03 | Major | backend/config/guard_rules.json > `service_boundary_rules` 中 `repair_cost` 的 `要多少` 一词 | 服务边界规则把"要多少"当作问价格，会在任何工具调用前拦截正常的车况问题。实测："电瓶电压要多少才算正常？"与"胎压要多少合适？"都返回 blocked / SERVICE_BOUNDARY，没有调用 get_vehicle。这让 FR3（车况与电压、胎压咨询）在常见问法下失效，也让 next_action 错误地给出 APPOINTMENT_OFFERED | 去掉单独的"要多少"，或要求同一句里同时出现费用类词（钱、费用、价格、报价）；补两条反例测试（电压、胎压问法不被拦截） | Resolved (reviewer) |
| R-04 | Minor | backend/config/red_line_rules.json > `triage_keywords.no_start` | 无法启动类词表只收了完整短语"点不着火"等，像"车子点不着"这样的说法认不出无法启动。实测该句只调用了 get_vehicle，没有读车况，也没有给出搭电或 READY 分支。红线反例本身没有问题（CORE-01、CORE-08 实测都没有误判为 SMOKE_FIRE） | 补充"点不着""打不起来""启动不起来"等常见说法，并各加一条测试 | Resolved (reviewer) |
| R-05 | Minor | backend/cs_backend/orchestrator.py > `handle_turn` 与 `_finish` | `try` 只包住了步骤 2 到 8，步骤 9（回复组装、trace、会话写回）在 `try` 之外。模板 `format_map`、知识库取条款或会话保存一旦抛错，回合会返回 500，没有 INTERNAL_ERROR trace，与"回复、trace、写回一定执行"（BR6.3、functional-spec 第 1 节步骤 9）不一致 | 把步骤 9 也包进错误边界：失败时回退到固定兜底文本，并照常记录 INTERNAL_ERROR trace | Resolved (reviewer) |
| R-06 | Minor | backend/cs_backend/models.py > TurnTrace；backend/cs_backend/trace_recorder.py | trace 与日志行里没有每回合的 status，而 NFR7.8 要求记录它；code-summary.md 已经把这一点列为偏差。另外 NFR7.8 没有出现在 traceability.json 的 upstream_ids 中，这个缺口因此在追溯里看不到 | 在 TurnTrace 中加入 status 字段并写入日志，或在 traceability.json 中把 NFR7.8 列为 GAP 或 Deferred，并写明原因 | Resolved (reviewer) |
| R-07 | Minor | backend/pyproject.toml > dependencies | 依赖写的是版本范围，没有锁定版本，而基础设施规格要求锁定（code-summary.md 已记录）。实际解析到 starlette 1.10.0，测试运行时出现 TestClient 弃用警告，说明换一台机器可能装到不同的版本 | 锁定到已验证的版本（fastapi 0.165.2、starlette 1.10.0、uvicorn 0.56.0 等），或加一个约束文件 | Resolved (reviewer) |
| R-08 | Critical | backend/cs_backend/orchestrator.py > `_write_back` 与 `_complete` 中 `risk = s.risk_level if s.symptom_judged else base.risk_level` | 会话已是 RED（冒烟起火）后，本轮代码判出 YELLOW 会直接覆盖会话风险。实测 V-A01：第 1 轮"前机盖冒烟，还有一股焦糊味！"得 RED；第 2 轮"现在车子点不着了"得 YELLOW / NO_START_LOW_12V，回复教车主自己搭电，没有停车警示；第 3 轮"那现在还能开吗？"仍是 YELLOW、next_action 为 null，回复只说"需要尽快处理启动问题"。这就是 R-01 要避免的结果，多隔一轮即可触发；R-04 扩大无法启动词表后更容易走到。code-summary 已把它列为"已知边界情况（未处理）"。 | 会话风险只升不降：本轮判定低于会话 RED 时，result 与会话都保留 RED（症状码可按设计决定是否保留会话的），回复用红线话术并提供救援；把这条写进 rules.md BR1.8；补"红线后报无法启动、再追问能否开"的三轮测试。 | New |
| R-09 | Major | backend/cs_backend/request_guard.py > `NEGATION_FILLER` 与 `_intent_hits`；backend/config/guard_rules.json > `intent_negations` 中的"别""不要" | 否定窗口允许否定词与意图词之间隔 3 个字且不要求标点，没有标点的真实要求被当成否定。实测 `detect_intent`："别废话转人工"返回 None，"不要再问我转人工"返回 None，都不会登记转人工工单。聊天里省略标点很常见。 | 只在否定词紧挨意图词或中间只有"给我叫""帮我"这类动词时才算否定（例如把间隔收紧到动词白名单），或者"别""不要"后面跟的不是意图动词时不算否定；补这两句作为应登记的反例测试。 | New |
| R-10 | Minor | backend/config/guard_rules.json > service_boundary_rules `repair_cost` | 去掉"要多少""花多少"后，不带"钱"字的费用问法不再拦截：实测"换个电瓶要花多少""修好要多少"的 `check` 结果为 None，会进入分诊并交给模型生成。回复后置检查的金额正则只能在模型写出"元/块/万"时兜住。 | 对"花多少""要多少"加上维修/更换类动词作为第二组条件（如 修、换、更换 + 多少），而不是恢复单独的"要多少"；补"修好要多少"拦截、"胎压要多少"不拦截两条测试。 | New |
| R-11 | Minor | backend/config/guard_rules.json > `intent_negations` | 否定词表不全，常见否定说法仍登记工单。实测："我不想转人工"返回 handoff，"先不叫救援""没必要叫救援"返回 roadside。 | 补"不想""先不""没必要""暂不"等，并各加一条断言无 open_case 的测试。 | New |

> R-01 Reviewer note: 会话 RED 且本轮无新判定时，`_risk_line` 改用 T-RED-LINE 话术，`_symptom_line` 对 RED 返回空，citations 加 TRI-01，`_is_red_follow_up` 给 ROADSIDE_OFFERED；CONTINUE_DRIVING 加入"到店""去店里"等。两条新测试通过。但同类风险经另一条路径仍可复现，见新发现第 1 条。

> R-02 Reviewer note: `intent_negations` 加否定窗口后，"我不需要救援""不用转人工"不再登记工单，模型给出的同一意图也被忽略。修复带来的漏判与残余误判见新发现第 2、4 条。

> R-03 Reviewer note: `repair_cost` 只认"钱、费用、价格、报价、收费"；实测"胎压要多少才正常""12V电压要多少"不再拦截。副作用见新发现第 3 条。

> R-04 Reviewer note: 无法启动词表已补"点不着"等；`test_colloquial_no_start_reads_telemetry_and_gives_no_start_branch` 通过。

> R-05 Reviewer note: `_finish` 用 try 包住 `_complete`，出错走 `_fallback_turn`，返回 unavailable、INTERNAL_ERROR，并写 trace。遗留两点：兜底里的 `tracer.write` 若再出错仍会抛出（日志写失败时依旧 500）；`_complete` 已写 trace 后在 `_write_back` 出错，会对同一 turn_id 写两条 trace，且已登记的工单号不会写回会话 open_case_refs。

> R-06 Reviewer note: TurnTrace 有必填 `status`，trace_recorder 写入日志行；traceability.json 有 NFR7.8 → trace_recorder.py。

> R-07 Reviewer note: pyproject.toml 全部用 `==` 锁定，与本机 `pip list` 实际版本一致（fastapi 0.165.2、starlette 1.10.0、uvicorn 0.56.0、pydantic 2.11.7、boto3 1.42.7、pytest 8.4.2、httpx 0.28.1、ruff 0.17.6）。

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `python -m pytest backend/tests -q` | 176 passed, 1 warning in 3.09s（警告：Starlette 提示 TestClient 用 httpx 已不推荐） | 与 code-summary 中的 176 passed 一致；现有测试没有覆盖上面的红线降级和无标点否定场景。 |
| 补充探查（`python -X utf8 -c`，调用测试里的 `_start` 与 RequestGuard，不写文件） | 见新发现中的实测输出 | 证实红线会话被 YELLOW 覆盖、否定窗口漏判与误判、费用问法放行。 |

### Summary

R-01 至 R-07 按各自的复现用例都已修好，测试 176 个全部通过。主要问题是会话 RED 仍会被后续回合的 YELLOW 判定覆盖：冒烟起火之后报一句"点不着"，系统就改教搭电、不再提示停车，这和 R-01 是同一种安全后果，建议批准前先处理；否定判断收得过宽，会吞掉不带标点的真实转人工要求。
