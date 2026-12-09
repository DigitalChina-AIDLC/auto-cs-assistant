## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T00:00:00Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | src/autocs_conversation/orchestrator.py > _decide 与 _after_redline（RESCUE_WORDS 判定） | 救援请求词由代码按子串判定，没有否定检查。我实际运行：红线回合（车子冒烟了）后，用户说“不用救援了，我在浦东新区”，系统调用了 get_vehicle 和 open_case，建出工单 T-A-V-A01-roadside-01，答复“已为您登记道路救援”。用户明确拒绝后仍建单，违反 BR2.1（拒绝救援时清除待答复状态）和“救援工单只在车主明确要求或同意后创建”（NFR4.10）。DECLINE_WORDS 只在没有命中救援词时才起作用。 | 在把意图改成 roadside 之前，先检查救援词前后的否定或拒绝表述（DECLINE_WORDS 与“不用/不需要”紧邻救援词的写法），命中时清除 pending_offer 并按普通回合处理；补充测试：拒绝加位置、首轮“不需要救援”两种情形都不得调用 open_case。 | New |
| R-02 | Major | src/autocs_conversation/privacy.py > mask_for_model 与 _DETAIL_RE | 区县以下位置只按关键词（路、街、号、村、桥、口等）截断。我实际运行：“我在浦东新区张江镇某某小区3栋”和“我在浦东新区的万达广场”原样进入模型输入和 Guardrails，没有截断；“海淀区中关村软件园”只截掉“中关村”。镇、乡、小区、楼栋、广场、商场、地标等写法都会漏掉，不满足“街道级以下位置不进入模型输入”（NFR3.1、FR7.3）。code-summary.md 把它列为已知限制，但这是隐私要求，不是可选项。test_privacy.py 只覆盖了含“路、号”的样例。 | 区县命中后，把区县之后到该子句结束的内容整体替换为“[位置已截断]”（而不是按关键词匹配），并补充镇、乡、小区、楼栋、广场、地标的测试；工单入参继续只用 extract_district。 | New |
| R-03 | Minor | tests/u4_conversation/test_orchestrator.py > test_each_tool_is_called_at_most_once_per_turn | 只测一个无法启动的回合：get_vehicle_status 不超过 1 次、open_case 为 0 次。没有构造“代码路径可能第二次调用”的回合，所以 _call 里的次数上限从未被触发验证；“红线回合和被拦截回合不调用工具”由 test_red_symptoms_interrupt_without_reading_telemetry 等覆盖，范围尚可。 | 增加用模型桩让同一回合两次要求建单或读车况的用例，断言第二次不发出调用，并返回 upstream_unavailable。 | New |
| R-04 | Minor | src/autocs_conversation/adapters/aws.py > mcp_caller、build_deployed_app；tests/u4_conversation/test_api.py | 部署模式装配和 MCP 调用没有任何测试（code-summary.md 已承认）。“部署模式失败即关闭”目前只由配置缺项测试、令牌校验测试和 /invocations 拒绝测试间接覆盖；装配本身（把 CognitoAuthenticator 接进 create_app、mode=deployed）无测试。 | 增加一个用桩客户端装配 build_deployed_app 的测试，断言无令牌请求返回 401、带 now 的请求返回 400；真实 AWS 行为留待 dev 环境确认并写入流水线阶段的检查项。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u4-conversation/code-generation/source-manifest.json > writes（src/autocs.egg-info/） | 清单把 pip 安装产生的 src/autocs.egg-info/ 列为写入目标，这是生成物，不是本单元交付的源码。 | 从清单和版本控制中去掉，或确认已在 .gitignore。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u4-conversation/code-generation/traceability.json > coverage（NFR4.10、BR2.1、NFR3.1、FR7.3） | 这四项都标为 OK，指向实现文件，但上面两个 Major 说明它们没有被完整满足。其余条目（含三个 N/A 及其理由）与代码和测试位置一致。 | 修复两个 Major 后保持 OK；若暂不修复，改为 GAP 并写明原因。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| python -m pytest tests/u4_conversation -q | PASS：81 passed | 结果与 code-summary.md 一致，测试中没有 assert True、skip 或 xfail；但未覆盖两个 Major 所述情形 |
| 手工探测（临时脚本，已删除） | 拒绝加位置仍建单；镇、小区、广场未截断 | 确认两个 Major；红线首轮无工具调用、红线固定话术、同句要求救援建单均符合设计 |

### Summary

主线符合计划与 BR1.1 至 BR7.2：词典红线先于 Guardrails 且不可被模型或 Guardrails 覆盖，红线回合无工具调用并输出固定话术，部署模式身份只来自令牌，会话按租户、用户和会话隔离，错误只记录错误码，状态、原因和引用与 U1 路由表一致。code-summary.md 列出的 7 项偏差可以接受（新增路由在表外但状态原因合理，固定话术常量由测试对照 TRI-01）。按规则（无 Critical，Major 不超过 2）判定 READY；建议在批准前修复两个 Major，它们分别影响“未经同意不建单”和“位置不进模型”两条核心保证。
