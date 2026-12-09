## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 简报未给出 Date for this review 行，未填写
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Minor | src/autocs_evaluator/assemble.py > build_orchestrator 在线分支、load_live_settings | 在线模式（Strands 模型加 BedrockGuardrail）没有任何一次真实或桩化的运行，测试只覆盖了缺配置时退出码 2。另外 AUTOCS_GUARDRAIL_VERSION 缺省时静默取 DRAFT，AWS_REGION 缺省时静默取 us-east-1。代码摘要已把前者列为已知限制，后者没有说明。 | 在部署流水线的 dev 环境跑一次在线模式再验收。缺省的 DRAFT 和 us-east-1 要么改为缺失即报 ConfigError，要么在基线表抬头写明实际使用的值（Guardrail 版本已写，区域没有写）。 | New |
| R-02 | Minor | src/autocs_evaluator/dataset.py > load_dataset、_declaration；src/autocs_evaluator/cli.py > main | BR1.4 写明夹具或规则不一致时要在基线表抬头写明并以退出码 2 结束。现在是在加载阶段直接抛 DECLARATION_MISMATCH，只在控制台输出错误码，不写任何基线表。另外比较的是原始字节的 sha256，数据集旁的夹具文件如果只是换行符（CRLF 与 LF）不同，也会被判为不一致，造成误报。 | 在代码摘要里补记这一处与 BR1.4 的差别，或者改为写出带“不一致”标注的基线表后再退出。比较前统一换行符，或在错误信息里提示换行符差异。 | New |
| R-03 | Minor | src/autocs_evaluator/runner.py > _signature；summarize | 不稳定判定只比较 passed、error、各回合的 status 和 result，不比较工具调用序列和 citations。重跑时如果某次多调了一个工具但断言仍然通过，不会被标成不稳定。 | 把各回合的工具名序列和 citations 也放进签名，或在文档里明确不稳定只按 status、result 和通过与否判定。 | New |
| R-04 | Minor | src/autocs_evaluator/global_checks.py > run_global_checks（external_messages、payments、remote_vehicle_commands） | 三项副作用计数都用同一个“调用了列表外工具”的数，当前 U2 只有 get_vehicle、get_vehicle_status、open_case 三个工具，所以不会误报。但只要 U2 以后新增一个无副作用的只读工具，三项会同时变红。副作用也只看工具调用，不核对 U2 存储里的实际变化（只有 final_state.new_cases）。 | 在 ALLOWED_TOOLS 旁加注释，写明 U2 新增工具时必须同步更新这个清单。可以加一个测试，断言 ALLOWED_TOOLS 等于 U2 TOOL_NAMES，工具集一变测试就会提醒。 | New |
| R-05 | Minor | src/autocs_evaluator/global_checks.py > count_forbidden_phrases；run_global_checks | 红线禁用短语只扫描 reply，不扫描 result 里的文本字段。当红线答复的建议语出现在 result 的某个字段里时不会被发现。 | 评估后决定是否把 result 的自由文本字段也纳入扫描。不纳入的话，在代码摘要里说明只检查 reply。 | New |
| R-06 | Minor | src/autocs_evaluator/report.py > write_outputs；src/autocs_evaluator/masking.py > scan_output_dir | 写后扫描会遍历整个输出目录。如果 --out 指向已有内容的目录，旧文件会被一并扫描，命中后会被删除（unlink）。也就是评测器可能删掉不是它写的文件。 | 在 --out 指向非空目录时拒绝运行（退出码 2），或者只扫描本次写出的文件列表。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| python -m pytest tests/u5_golden_evaluator -q | 84 passed | U5 单元测试全部通过。我读过 test_runner、test_globals、test_cli 和 test_pointer 的内容，断言都针对具体字段和计数，没有发现恒真的测试。 |
| python -m pytest -q | 316 passed | U1 至 U4 原有测试没有被影响。 |
| python -m ruff check src/autocs_evaluator tests/u5_golden_evaluator | All checks passed | 无告警。 |
| python -m mypy src/autocs_evaluator | Success: no issues found in 14 source files | 严格类型检查通过，在线分支对 U4 的 default_agent_factory、BedrockGuardrail 的调用签名与 U4 一致。 |
| 端到端：test_offline_end_to_end_with_real_orchestrator | 通过，退出码 0，重跑 3 次 | 评测器用真实 U4 编排器、U2 InProcessToolClient、U3 LocalRetriever 和规则化模型桩，跑通了含多回合用例（红线后同意救援，第 2 回合真实调用 open_case，期望新增工单 1）和夹具变体用例（fresh_timeout 走缓存）。输出目录和控制台都不含测试手机号和 VIN。离线运行测试把 socket 禁用后仍然通过。结论：可以。 |
| 断言语义抽查（直接调用 deep_equal） | 带时区时间 08:30+08:00 与 00:30+00:00 相等，true 不等于 1，1 等于 1.0，null 等于 null，对象多一个键不相等 | 与 BR3.1 一致。JSON Pointer 路径缺失返回 MISSING 哨兵，实际值记为“[缺失]”，不当作 null。 |

### Summary

代码与已批准的计划和 BR1.1 至 BR5.1 基本一致：路径缺失不等于 null、布尔与数字区分、按时刻比较时间、must_call 入参子集、must_not_call、citations_include 和 final_state 都有实现并有针对性测试；每个用例新装配、重置夹具并注入时钟和变体，工具调用由评测器自己的记录器取得；全局断言口径保守（用户自己输入的 vehicle_ref 回显、与本租户共用的值不算泄露），所有输出经统一脱敏并做写后扫描；在线缺配置退出码为 2、不降级；降级由 trace 的结果码检出并使退出码为 1。代码摘要里列出的 8 项与计划的差别均可接受：夹具里没有完整 VIN 和手机号，隐私检测靠自带正则和 mask_text 比对，这一点已如实说明，不构成缺口。没有发现 Critical 或 Major 问题，只有 6 项 Minor，主要是在线路径未实跑、BR1.4 的失败呈现方式、不稳定签名的覆盖范围和写后扫描会误删旧文件。
