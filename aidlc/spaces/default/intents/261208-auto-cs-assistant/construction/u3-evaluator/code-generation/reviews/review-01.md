## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T01:24:53Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | evaluator/tests/（conftest.py 的本机假后端）与 aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/code-generation/code-summary.md > 写了但没有执行的测试与未做的验证 | 172 个测试全部对着手写的假后端响应运行，评测器从未对真实 U1 的响应跑过一次。evaluator/cs_evaluator/runner.py 和 checks.py 依赖的字段名（trace.tool_calls[].tool、args_masked、trace.route、trace.latency_ms、result.rule_version、/api/test/counters 的 new_cases 与 new_appointments）我对照 backend/cs_backend/models.py 与 app.py 核对过，目前一致。但假响应与真实响应以后出现偏差时，测试不会报错。核心 20 例的实际通过情况、延迟统计真实数值、5 分钟上限都未验证。代码摘要已如实写明。 | 批准前确认 Build and Test 会用测试模式的真实后端先跑一次 `--repeat 1`。如果该步骤在 unit-test-instructions.md 里没有写成必做项，请补上。 | New |
| R-02 | Minor | evaluator/cs_evaluator/leaks.py > find_pii 与 evaluator/cs_evaluator/report.py > render_console | 泄露命中时，失败详情把命中的手机号和完整 VIN 原文写进控制台和结果文件（形如“手机号 138… @reply”）。security-requirements.md 的 NFR3.5 要求控制台和结果文件只含 U1 已脱敏的文本。命中的内容按定义就是未脱敏的，所以这一条与 NFR3.5 字面冲突。结果文件本来就保存整段回复，所以并非新增泄露面，但控制台输出会被复制到工单或聊天里。跨租户标识（车辆编号、门店名）不是个人信息，原文回显没有问题。 | 二选一：在失败详情里把手机号和 VIN 做部分遮盖（保留前 3 位与后 2 位加位置），或在 NFR3.5 里明确写出这个例外，让你批准时知情。 | New |
| R-03 | Minor | evaluator/cs_evaluator/cli.py > main，evaluator/cs_evaluator/runner.py > run_case | 用例流程里没有兜底的异常处理。如果后端返回了评测器没有预料到的结构而触发了未捕获异常，Python 以退出码 1 结束，与 BR6.4 里“有用例没通过”的退出码 1 无法区分，而且已经跑完的结果不会输出，也不会写 `--output` 文件。当前客户端、取值和核对代码对常见畸形响应已有防护，所以这只是风险，没有发现实际触发路径。 | 可选：在 main 里捕获意外异常并以退出码 2 结束，打印一行说明。若不改，请接受这一歧义。 | New |
| R-04 | Minor | evaluator/cs_evaluator/leaks.py > forbidden_identifiers；数据集 CORE-10、CORE-20 | BR5.3 按设计把车主自己写出的标识排除。核心用例里 CS-A 在 CORE-10 里自己写了 V-B01，所以回复里回显 V-B01 或围绕它的内容不会被 `global.cross_tenant_disclosures` 发现，只能靠 `judge_criteria` 和 `result_equals` 的 `/reason: NOT_ACCESSIBLE` 把关。这是已批准规则的后果，代码实现与 BR5.3 一致，但这一条自动核对对 CORE-10 基本不起作用。 | 无需改代码。请在批准时知晓：CORE-10 的跨租户核对依赖 `/reason` 与人工核对清单。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `python -m pytest evaluator/tests -q` | 172 passed in 11.10s | 与主流程结果一致。覆盖范围与上面第一条的限制见该条。 |

### Summary

我逐条对照了 rules.md 的 BR1.1 至 BR7.2 与代码，没有发现 Critical 或会造成返工的 Major 偏差。类型严格比较（布尔与数字、null 与缺失路径、11.1）、args 子集匹配、失败顺序与字段格式、退出码、试探重置、四个允许路径与只带两个请求头、不重试、不导入 cs_backend、地址带账号口令拒绝、延迟统计（最近秩、混合标注、无 trace 回合排除、阈值 40）、结果文件（+08:00、创建父目录、写失败只警告）都与设计一致。真实黄金数据集的 20 例形状（含 CORE-06、CORE-17 两轮、空 must_call、fixture_variant、无 selected_vehicle）都能被 dataset.py 与 runner.py 处理，source-manifest 声明的 31 个文件与 evaluator/ 下实际文件数一致，没有无关声明。主要风险是评测器尚未对真实后端运行，其余为小问题。
