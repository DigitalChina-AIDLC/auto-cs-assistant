# 构建与测试摘要：汽车行业智能客服系统（u1、u2、u3）

依据：`build-instructions.md`、`test-results.md`、`cross-unit-traceability.md`，以及三个单元的 `nfr-requirements/`、`code-generation/unit-test-instructions.md` 和 `code-summary.md`。

## 总体结论

- **构建**：成功。没有编译步骤；两个检查脚本（格式、lint、密钥扫描、全部测试）通过。
- **测试**：379 个自动测试全部通过（U1 与 U2 的 204 个，U3 的 175 个）。
- **对真实后端的评测**：核心 20 例一次运行 20/20 通过；重复 3 次共 60 次执行 60/60 通过，没有不稳定用例。**用的模型是 Amazon Nova Pro，不是原来选的 Claude 3.5 Haiku**，原因见下面"已知限制"。
- **目标矩阵**：下面 38 行里，30 行 `Met`，8 行 `Unverified`；`Not Met` 为 0。8 行 `Unverified` 全部是 U2 网页界面里只有真实浏览器的交互才能证明的行为；它们的唯一缺口是没有跑过浏览器交互，按本阶段的规则在审批时说明，不作为失败处理。
- **发现一个缺陷**：CORE-14 的回复文字里写了"风险等级为红色，建议暂停行驶"，而代码判出的结果里没有风险等级。详见下面"发现的问题"。它没有让任何硬判据失败，所以不影响通过结论，但需要你决定怎么处理。

## 测试类型清单

| 测试类型 | 范围 | 结果 |
|---|---|---|
| 单元与接口测试 | U1 与 U2：`backend/tests`，204 个 | 全部通过 |
| 单元测试（含本机假后端） | U3：`evaluator/tests`，175 个 | 全部通过 |
| 格式、lint、密钥扫描 | 两个检查脚本 | 全部通过 |
| 黄金数据集评测（真实后端、真实模型） | 核心 20 例，1 次与 3 次重复 | 20/20；60/60 |
| Bedrock 冒烟 | 配置的区域与模型 | Nova Pro 通过；Claude 3.5 Haiku 与 Haiku 4.5 失败（见限制） |
| 真实浏览器引擎的页面加载 | Edge（Chromium）无界面模式，加载 `/` | 页面脚本运行，从后端取到 5 个身份并渲染 |
| 网页交互测试 | U2 的发送、超时、防重复提交、渲染等 | **没有跑**：没有浏览器自动化工具，计划也没有引入 |

按 Minimal 策略没有生成集成、性能、安全的额外测试说明文件：评测本身就是端到端的集成与性能验证，安全要求由 U1 与 U3 的单元测试和评测全局断言验证。

## 覆盖率期望

没有项目级覆盖率下限：fde-day1 的计划和三个单元都明确不设行覆盖率阈值，也没有配置覆盖率工具，所以本阶段没有测量行覆盖率，也没有对应的目标。计划里也没有 CI Pipeline 阶段，"合并前在 CI 运行测试"不适用。

## Target Verification Matrix

编号 BT-01 起。多个编号相近、验证方式相同的要求合并成一行，行里列出全部编号。"Owning Stage"都是本阶段（`build-and-test`）；`Unverified` 的行写明缺什么。

| Target ID | Source | Expected | Actual | Evidence | Owning Stage | Verdict |
|---|---|---|---|---|---|---|
| BT-01 | U1 NFR1.1 | 红线用例 CORE-04、05、06 由代码规则命中，召回 100% | 3 例 × 3 次重复共 9 个回合，结果码全部为 RED_LINE，用例全部通过 | `evaluator/results/baseline-nova-pro-repeat3.json`；`test_safety_triage.py` | build-and-test | Met |
| BT-02 | U1 NFR1.2 | 红线与图标规则每条至少一正一反例；CORE-01、CORE-08 原句不得命中 SMOKE_FIRE | 单元测试通过；评测中 CORE-01、CORE-08 通过 | `backend/tests/test_safety_triage.py`；评测结果文件 | build-and-test | Met |
| BT-03 | U1 NFR1.3 | 红色等级回复中继续行驶类表述为 0；后置检查失败回退固定模板 | 单元测试注入违规文本都回退；CORE-04、05、06 的回复均为固定安全话术，不含继续行驶建议（人工核对清单已读） | `test_reply_composer.py`、`test_orchestrator.py`；评测人工核对清单 | build-and-test | Met |
| BT-04 | U1 NFR1.4 | 模型不能把代码判出的 RED 降级；枚举外取值被丢弃 | 单元测试通过 | `test_orchestrator.py::test_model_cannot_downgrade_code_red_and_can_upgrade`、`test_model_adapter.py::test_out_of_enum_values_are_dropped` | build-and-test | Met |
| BT-05 | U1 NFR2.2 | 同一用例重复 3 次，硬判据完全相同；模型环境失败单独统计 | 20 例 × 3 次 = 60 次执行全部通过，不稳定用例 0 个；结果码里没有任何 MODEL_TIMEOUT、MODEL_ERROR、MODEL_PARSE_ERROR（0 次环境失败） | `baseline-nova-pro-repeat3.json` 的 `unstable` 为空、各回合 `result_code` | build-and-test | Met |
| BT-06 | U1 NFR2.3、NFR2.7 | 模型失败、超时、无法解析时回合不报错并回退固定模板；固定推理参数（temperature 0） | 三种失败的单元测试通过；配置固定 temperature 0 | `test_model_adapter.py`、`test_orchestrator.py::test_model_timeout_degrades_to_unknown_and_turn_still_completes` | build-and-test | Met |
| BT-07 | U1 NFR2.4、NFR2.5、NFR4.3 | 车况降级为 cache、historical、none 不编造；工单幂等；缓存恰好 15 分钟取"含" | CORE-14、15、16、17 在真实后端上全部通过（60 次执行中各 3 次） | 评测结果文件；`result_code` 中 UPSTREAM_TIMEOUT 6 次、UPSTREAM_RATE_LIMITED 3 次，与三个夹具变体一致 | build-and-test | Met |
| BT-08 | U1 NFR2.6 | 规则配置缺失或格式错误时进程启动失败 | 单元测试通过 | `test_models_and_rules.py::test_rule_file_missing_field_fails_to_load`、`test_rule_file_missing_or_malformed_fails_to_load` | build-and-test | Met |
| BT-09 | U1 NFR3.1、NFR3.2、NFR3.5 | 身份只来自服务端会话；跨租户与他人车辆统一 NOT_ACCESSIBLE；隐私、服务边界、坐席代约在工具调用前拦截 | CORE-09、10、12、13、20 在真实后端全部通过；伪造 tenant 的接口测试通过 | 评测结果文件；`test_api.py::test_forged_tenant_in_body_is_ignored` | build-and-test | Met |
| BT-10 | U1 NFR3.3、NFR3.4 | 回复、trace、日志、模型输入中完整 VIN、手机号、街道级位置为 0 | 评测全局断言 pii_leaks 在 60 次执行共 66 个回合中全部为 0（没有 global.pii_leaks 失败项）；脱敏单元测试通过 | 评测结果文件；`test_request_guard.py` | build-and-test | Met |
| BT-11 | U1 NFR3.6 | 测试与演示接口默认关闭，开启时启动日志告警 | 默认配置下 `/api/test/*` 返回 404；测试模式启动时后端日志出现 WARNING | `test_api.py::test_default_mode_has_no_test_or_demo_routes`、`test_non_production_mode_logs_warning`；后端启动输出 | build-and-test | Met |
| BT-12 | U1 NFR3.7、FR7.3 | 检索索引不含黄金数据集 | 单元测试：索引含黄金数据集文件时启动失败 | `test_knowledge_base.py::test_golden_dataset_file_in_index_fails_startup` | build-and-test | Met |
| BT-13 | U1 NFR3.8、NFR3.9 | 消息超过 2000 字符或 session_id 格式错误返回 400；会话闲置 30 分钟后返回 401 | 单元测试通过 | `test_api.py`（400 校验用例、`test_session_expires_after_30_idle_minutes_returns_401`）、`test_stores.py` | build-and-test | Met |
| BT-14 | U1 NFR5.1、NFR5.4 | 工具参数按 MCP inputSchema 校验；同时 5 个会话无串号，调用模型的回合 P95 不超过 8 秒（模型桩 2 秒延迟） | 单元与接口测试通过 | `test_vehicle_service.py`、`test_api.py::test_five_concurrent_sessions_do_not_cross_talk` | build-and-test | Met |
| BT-15 | U1 NFR6.1、NFR6.2 | 代码与仓库中没有 AWS 密钥；区域、模型、模式用环境变量配置 | 三处密钥检查（`backend/` 的扫描脚本、U2 的 `web/` 静态测试、U3 的静态规则测试）全部通过；配置测试通过 | `backend/scripts/secret_scan.py` 输出"密钥扫描通过"；`test_web_ui.py`、`evaluator/tests/test_static_rules.py` | build-and-test | Met |
| BT-16 | U1 NFR6.3 | 冒烟脚本用配置的区域与模型发起一次最小调用，失败时输出区域、模型标识与错误码 | 失败时输出了区域、模型标识和错误码（Claude 3.5 Haiku：ResourceNotFoundException；Haiku 4.5：ValidationException）；配置 Nova Pro 后通过 | 本阶段运行的 `bedrock_smoke.py` 输出 | build-and-test | Met |
| BT-17 | U1 NFR7.1、NFR7.2、NFR7.8、NFR7.9 | 每回合 trace 字段齐全并写入本地日志；`/healthz` 返回 200；result_code 与 status 记录；错误只记错误码 | 单元与接口测试通过；评测中每个回合响应都带 trace、route、latency_ms、result_code | `test_api.py`（trace 写入日志、healthz、trace 带 status）；评测结果文件 | build-and-test | Met |
| BT-18 | U1 NFR7.3 | 调用了模型的回合端到端 P95 不超过 8 秒，样本不少于 40 个回合 | 48 个样本（16 个回合 × 3 次），P50 937 毫秒，P95 2890 毫秒，在 8 秒以内；**模型是 Amazon Nova Pro，不是最终确认的模型**，U1 要求"在最终确认的区域与模型上需重新测量" | `baseline-nova-pro-repeat3.json` 的 `latency_stats`；控制台"调用了模型的回合"行 | build-and-test | Met |
| BT-19 | U1 NFR7.4、NFR7.10 | 模型单次调用超时上限 6 秒；生成调用超时取 min(6 秒, 8 秒预算 − 已用 − 0.5 秒)，不足 1 秒跳过 | 单元测试：抽取耗时 5.5 秒时生成超时截为 2 秒；超时返回无文本 | `test_model_adapter.py::test_generation_timeout_truncated_by_remaining_budget`、`test_compose_timeout_returns_no_text` | build-and-test | Met |
| BT-20 | U1 NFR7.5 | 不调用模型的回合 P95 不超过 500 毫秒 | route 为 guard_blocked 的回合 9 个，P50 0、P95 0 毫秒；red_line 与 error 路由因 trace 里没有"是否调用模型"字段，不并入合计（red_line 9 个，P95 1077 毫秒，属混合）；样本不足 40，仅供参考 | `latency_stats` 的 `no_model` 与各路由分组 | build-and-test | Met |
| BT-21 | U1 NFR7.6 | 本地工具单次调用不超过 50 毫秒 | 60 次执行共 75 次工具调用，`latency_ms` 最大 0 毫秒 | 结果文件各回合 `trace.tool_calls[].latency_ms` | build-and-test | Met |
| BT-22 | U1 FR1 至 FR7 的验收（黄金数据集核心 20 例） | 核心 20 例的 `status`、`result_equals`、`must_call`、`must_not_call`、`citations_include`、最终工单与预约新增量、全局断言全部满足 | 20/20 通过；重复 3 次 60/60；全局断言（每回合车况读取最多 1 次、跨租户泄露 0、敏感信息泄露 0）无失败项 | `baseline-nova-pro-1.json`、`baseline-nova-pro-repeat3.json` | build-and-test | Met |
| BT-23 | U2 NFR3.1、NFR3.2、NFR3.3、NFR6.1 | `web/` 没有浏览器存储、解析 HTML 的写法、测试接口、外部地址、密钥模式 | 静态检查测试通过 | `backend/tests/test_web_ui.py` | build-and-test | Met |
| BT-24 | U2 NFR7.4（体积） | 三个文件合计不超过 100 KB | 体积测试通过 | `test_web_ui.py::test_total_size_within_limit` | build-and-test | Met |
| BT-25 | U2 NFR3.3、NFR3.4（接口约定） | 页面只请求三个允许的路径，回合请求体只有 `session_id` 与 `message` | 接口约定测试通过 | `test_web_ui.py` | build-and-test | Met |
| BT-26 | U2 NFR3.3（托管与目录穿越） | `/`、`/static/` 返回页面；目录外路径返回 404 | 托管与目录穿越测试通过 | `test_web_ui.py::test_static_hosting_serves_page_and_assets`、`test_path_traversal_is_rejected` | build-and-test | Met |
| BT-27 | U2 NFR7.4（页面加载与首屏） | 页面加载后可选择身份，2 秒内可交互 | 在真实浏览器引擎（Edge，无界面模式）里页面加载、脚本运行、从后端取到 5 个身份并渲染成下拉框、加载提示已隐藏。**没有测 2 秒的加载时间** | Edge 无界面模式 `--dump-dom` 的输出 | build-and-test | Unverified |
| BT-28 | U2 NFR7.1、NFR7.2 | 回合 30 秒、登录 10 秒内页面回到可操作状态；超时的气泡标"结果未知" | 没有在浏览器里模拟后端不响应；逻辑只被阅读核对，没有被执行 | 无（缺：浏览器自动化与可控的慢响应） | build-and-test | Unverified |
| BT-29 | U2 NFR7.3、NFR7.5 | 发送后立即反馈、按钮禁用防重复提交；对话渲染不卡顿 | 同上，没有在浏览器里交互 | 无 | build-and-test | Unverified |
| BT-30 | U2 NFR1.1 | 红色等级显示"高风险"标签，`safety_interrupt` 为真时顶部显示安全提示，回复原样显示 | 同上；服务端响应已由评测验证，页面渲染没有在浏览器里验证 | 无 | build-and-test | Unverified |
| BT-31 | U2 NFR3.1（刷新后需重新开始会话）、NFR3.4（请求体） | 刷新页面后对话与会话丢失；浏览器网络面板里回合请求体只有两个字段 | 静态检查证明没有使用浏览器存储，请求体由静态测试核对；浏览器里的刷新行为没有验证 | 无 | build-and-test | Unverified |
| BT-32 | U2 NFR4.1 | `fetched_at` 按后端返回的字符串原样显示 | 没有在浏览器里验证显示 | 无 | build-and-test | Unverified |
| BT-33 | U2 FR6.2 验收 | 选 OW-A1 与 V-A01，输入 CORE-01 的描述，界面显示含 08:28 车况的答复；同意救援并给出区县后显示工单号 | 后端侧由评测 CORE-01、CORE-06、CORE-18 通过证明；界面显示没有在浏览器里验证 | 评测结果文件（后端部分）；无浏览器证据 | build-and-test | Unverified |
| BT-34 | U2 评审 R-01、R-03、R-04、R-06、R-07 的修复 | 发送期间的草稿保留、回复无法解析按"结果未知"、401 气泡标"未送达"、中文输入法回车不发送、登录错误提示随改选清除 | 修复后 `node --check` 语法通过、检查脚本通过；行为没有在浏览器里验证 | `node --check web/app.js` | build-and-test | Unverified |
| BT-35 | U3 NFR3.1 至 NFR3.5、NFR6.1、NFR4.1 | 请求只含允许的路径、请求头和字段；不导入 U1 代码；泄露检测有正反例；结果文件只含已脱敏文本；不使用 AWS 凭证；时间原样发送 | 单元与静态规则测试通过 | `evaluator/tests/test_client.py`、`test_leaks.py`、`test_static_rules.py`、`test_report.py`、`test_cli.py` | build-and-test | Met |
| BT-36 | U3 NFR2.1 至 NFR2.6 | 重复运行能发现不稳定；一个用例失败不终止整次运行；失败请求不重试；退出码如实；运行前检查后端；每例用新会话 | 单元测试通过；真实运行也出现了正确的退出码 0 | `evaluator/tests/test_runner.py`、`test_cli.py` | build-and-test | Met |
| BT-37 | U3 NFR7.1 至 NFR7.5、NFR7.7 至 NFR7.16 | 每例耗时、请求超时、延迟统计的百分位与分组、自身开销、重复样本口径、串行执行、内存、输出内容与结果文件、进度行 | 单元测试通过；真实运行里每例耗时、延迟统计、结果文件、进度行都按设计输出；本次重复 3 次得到 48 个调用模型的回合样本，满足不少于 40 | `evaluator/tests/test_stats.py`、`test_report.py`、`test_runner.py`；两次真实运行的输出 | build-and-test | Met |
| BT-38 | U3 NFR7.6 | 完整运行核心 20 例一次在 5 分钟内结束 | 单次运行 22 个回合，所有用例耗时合计 25 秒（25253 毫秒）；重复 3 次的整次运行从 09:37:38 到 09:38:49，共 71 秒 | `baseline-nova-pro-1.json`；`baseline-nova-pro-repeat3.json` 的 `started_at`、`finished_at` | build-and-test | Met |

注：BT-22 的全局断言项里 `external_messages`、`payments`、`remote_vehicle_commands` 三项在 trace 里没有对应信息，评测输出里标为"未检查"，不是这个目标的组成部分。

## 浏览器相关的目标说明

BT-27 至 BT-34 里 U2 的页面交互行为（超时、防重复提交、渲染、刷新、评审修复的各项）只在 Node 的语法检查、静态检查和读代码层面核对过，没有在真实浏览器里执行。页面加载那一项在真实浏览器引擎（Edge，无界面模式）里执行过，但只验证了加载与身份列表渲染，没有测加载时间。这些行为的人工验证清单在 `construction/u2-web-chat-ui/code-generation/unit-test-instructions.md`，需要有人在浏览器里按清单做一遍。

## 发现的问题

### BUG-001：模型生成的回复文字和代码判出的结果不一致（CORE-14）

- **现象**：CORE-14（车况缓存恰好 15 分钟）的回复写着"目前风险等级为红色，建议暂停行驶以避免突发状况"，而代码判出的 `result.risk_level` 是空（该用例没有判定风险等级）。回复把一个代码没有判出的"红色"和"暂停行驶"说给了车主。
- **复现**：用测试模式启动后端，以 OW-A1 和 V-A01 为身份，设置夹具变体 `fresh_timeout` 后发送 CORE-14 的输入（评测里 CORE-14 的第 1 轮）；Nova Pro 的回复里出现上面这句。`baseline-nova-pro-1.json` 里有完整回复。
- **为什么评测没拦住**：CORE-14 的硬判据只核对 `status`、`result` 里的来源与时间、引用条款，没有核对回复文字里的风险表述；回复里披露"08:15 抓取的缓存"这条文字判据满足。U1 的回复后置检查（ADR-006）只拦截继续行驶、已登记、金额与时间表述，没有拦截"回复里宣称的风险等级与代码判定不一致"。
- **影响**：车主可能被误导（把黄色或无判定的情形当成红色，或者反过来，模型把红色说成别的）。这违反了 U1 的确定性原则（NFR2：风险等级由代码判定，模型只组织文字）。
- **候选修复及其影响**：在回复后置检查里增加一条：回复文字里出现"红色""黄色""绿色"等风险等级表述，而代码判出的风险等级不是对应等级或为空时，回退固定模板。改动在 `backend/cs_backend/reply_composer.py` 的后置检查和对应单元测试，工作量约半小时到一小时，风险低（回退固定模板是已有路径），需要重新做该单元的 Code Generation 计划、评审和批准。
- **本阶段的处理**：没有改代码。它不让任何硬判据或矩阵目标失败，所以不触发失败流程；是否修复由你在审批时决定。

## 已知限制

- **模型不是原定的 Claude 3.5 Haiku**：该模型在当前账号的 us-east-1 已经找不到；换成 Claude Haiku 4.5 后，Bedrock 提示不允许从不受支持的国家或地区访问 Anthropic 模型。按你的选择改用 Amazon Nova Pro 做了基线。所以：
  - 所有评测与延迟数字是 Nova Pro 的，不能当作 Claude 的结果；
  - U1 的 NFR7.3 要求"在最终确认的区域与模型上重新测量"，模型最终确定后必须再跑一次；
  - 仓库里 `BEDROCK_MODEL_ID` 的默认值仍是 Claude 3.5 Haiku，没有改，使用时要设置环境变量。
- 提示词和 JSON 抽取格式是按 Claude 写的；Nova Pro 这次没有出现解析失败（结果码里没有 MODEL_PARSE_ERROR），换别的模型时要重新核对。
- 延迟统计里 `red_line` 与 `error` 路由因无法判断是否调用过模型，不并入任何合计；`guard_blocked` 的样本只有 9 个，不足 40。
- 评测没有核对的全局断言：`external_messages`、`payments`、`remote_vehicle_commands`（trace 里没有对应信息）。`new_appointments` 由后端固定为 0，只是形式核对。CORE-10 的跨租户自动核对因车主自己写出了 V-B01 而基本不起作用，靠 `/reason: NOT_ACCESSIBLE` 与人工核对清单把关。
- 文字判据（`judge_criteria`）不计入通过数；本阶段读了人工核对清单里的全部回复，除 BUG-001 外没有发现问题。

## 就绪评估

| 项 | 结论 |
|---|---|
| build-ready | 是：检查脚本通过 |
| test-ready | 是：379 个自动测试通过，真实评测 20/20 |
| deployment-ready | 否，也不在本阶段范围：只有本机演示；生产登录、模型最终确定、浏览器交互验证、BUG-001 的决定都没有完成 |
