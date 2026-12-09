## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T00:52:07Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/nfr-requirements/performance-requirements.md > NFR7.3 路由分组 | 按 `trace.route` 把 red_line 和 error 整体归入"不调用模型"组与 orchestrator.py 不符。`_extract_step`（模型抽取）在 `_guard_step`、`_red_line_step` 之后执行；之后 `_lamp_and_symptom_step` 里的 `_interrupt`（模型抽取出的 `red_flag`、灯的图标、症状码）同样把 route 设成 `red_line`，此时该回合已经调用过模型。`handle_turn` 捕获异常后设 `Route.ERROR` 也可能发生在模型调用之后。guard_blocked 才是确定不调用模型的路由。trace 里没有"是否调用模型"的字段。结果是"不调用模型"组混入约 8 秒级的样本，U1 的 NFR7.5（P95 不超过 500 毫秒）会被误判超标，或者数值失真。 | 修改分组口径：把 guard_blocked 单独列为"确定不调用模型"，red_line 与 error 单独成组或标注"混合"，不要并入任何合计；或者要求 U1 在 trace 里增加可判别的标记再据此分组。同时回写核对 U1 NFR7.5 的"按路由统计"口径是否一致。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/nfr-requirements/performance-requirements.md > NFR7.3、NFR7.6；tech-stack-decisions.md > 运行时依赖 | 没有定义 P50、P95 的计算方法。样本只有几十个（NFR7.6 要求至少 40 个），最近秩法、`statistics.quantiles` 的 exclusive 与 inclusive 法、线性插值给出的 P95 各不相同，足以改变是否达到 8 秒目标的结论。NFR7.3 的单元测试要"断言 P95 的值"，但没有可依据的标准，实现者无法确定期望值。 | 在 NFR7.3 里写明百分位算法（例如最近秩：升序排序后取第 ceil(0.95×n) 个），并给出一个带数值的测试样例；样本数不足时的标注阈值也写明。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/functional-design/functional-spec.md 与 rules.md（BR6.2、BR6.5）对照 nfr-requirements/ 的 NFR7.3、NFR7.12、NFR7.13、NFR7.15 | 这些要求超出了已批准的功能设计：功能设计写明 `trace.latency_ms` 只在结果文件里保留、不参与判定，输出格式只有四段，没有延迟统计段；失败详情里没有 `trace_id`；没有逐用例进度行；结果文件的 `run_id`、`repeat`、起止时间也没有在 BR6.5 里定义。NFR7.3 只输出不判定，与"不判定延迟"不冲突，但确实是功能设计之外新增的输出，代码计划必须自行补上。另外 NFR7.3 没有说明无 trace 的回合（HTTP 失败）是否从样本中排除，以及统计段放在控制台输出的哪个位置、是否写进结果文件。 | 在代码计划里明确列出这些新增输出（统计段、失败详情里的 trace_id、进度行、结果文件新增键），并规定无 trace 的回合不进入延迟样本；必要时让人在审批时确认接受这些超出功能设计的输出。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/nfr-requirements/performance-requirements.md > NFR7.6、NFR7.3 的编号和标注 | 编号 NFR7.1 至 NFR7.15 在三份表里无重复、无缺号。但标注不完全诚实：上游 NFR7 只要求回合 trace 含延迟和结果码、评测脚本输出每例耗时，所以只有 NFR7.1（每例耗时）真正落实上游；NFR7.6 标"上游 NFR7"，实际是 U1 的 NFR7.3 的验证口径；NFR7.10 的大部分内容也是 U3 自有。另外 U3 的 NFR7.3、NFR7.5 与 U1 的同号要求含义不同（U1 的是 P95 目标，U3 的是统计输出和一次完整运行的时长），跨单元引用容易混淆。 | 把 NFR7.6 改标为"U3 自有，验证 U1 NFR7.3 的样本口径"，NFR7.10 改为"U3 自有，含上游每例耗时"；凡是提到别的单元编号处，一律写"U1 的 NFR7.x"，并在文件开头写一句同号不同义的说明。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/nfr-requirements/performance-requirements.md > NFR7.6 | "核心 20 例重复三次至少产生 40 个调用模型的回合样本"无法由本单元验证。一次运行共 22 个回合，其中 CORE-04、05、06、09、10、12、20 等用例很可能被 guard 或红线文本规则在模型调用之前拦截，实际调用模型的回合数可能在 40 上下，没有余量；再叠加上一条的分组问题，样本数更不确定。 | 先用第二天的实测数核实每次运行调用模型的回合数；不够时把 `--repeat` 的要求提高到 5，或把"至少 40 个"改成按实际每次回合数换算的重复次数。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/nfr-requirements/reliability-requirements.md > NFR2.6 | NFR2.6 写的是"前一个用例的会话、工单和夹具变体不影响后一个用例"，这是 U1 重置接口的性质，U3 只能验证它每例用重置返回的新 `session_id`（验证方式也只断言这一点）。表述超出了可验证范围。 | 把要求改写成"每个用例使用该例重置返回的 `session_id`，不复用上一例的会话"，隔离性本身归 U1 的测试。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/nfr-requirements/performance-requirements.md > NFR7.2；tech-stack-decisions.md > HTTP 客户端 | `urllib.request` 的 `timeout` 是单次套接字阻塞等待的上限，不是整个请求的总时限，服务器每隔几秒吐一点数据可以让请求远超 30 秒。验证方式只用"完全不响应"的假服务器，覆盖不到这种情况。`--timeout` 的非法值（0、负数）也没有规定。 | 注明超时按套接字等待语义实现并接受这一限制，或加总时限；规定 `--timeout` 必须为正数，否则退出码 2。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/nfr-requirements/tech-stack-decisions.md > JSON Pointer、运行时依赖 | 只用标准库基本可行，但自行实现的 JSON Pointer 要在需求里写清楚数组下标的边界（前导零、`-`、非数字下标按路径不存在处理），否则 BR3.2 的"路径缺失"判定无法一致地验证。另外 NFR4.1 和 NFR7.13 要求带 `+08:00` 的时间戳，Windows 上没有 tzdata 时 `zoneinfo("Asia/Shanghai")` 不可用，依赖清单里也没有列出 `datetime`、`urllib.parse`、`pathlib`、`tracemalloc` 等实际会用到的模块。 | 在代码计划里补一条 JSON Pointer 的边界用例清单；时间戳用固定偏移 `timezone(timedelta(hours=8))`，不用 `zoneinfo`；依赖清单改成"只用标准库"并不再罗列具体模块。 | New |
| R-09 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-evaluator/nfr-requirements/security-requirements.md > NFR3.1、NFR3.3、NFR6.1 | 与功能设计的一致性检查结果：NFR3.1 的四个路径与功能规格的四个接口一致；NFR2.3（不重试）与 BR2.4 一致；NFR2.6 对应 BR2.1。三处小问题：（1）NFR3.1 的测试没有断言请求头里没有注入身份的头，而 NFR3.2 声称不使用；（2）NFR3.3 对非本机地址只警告、不确认就继续重置，BR2.5 的试探重置在警告之后立刻发生；（3）NFR6.1 要求带账号口令的地址退出码 2，这是功能设计里没有的新错误情形，应补进错误处理表。 | 在 NFR3.1 的测试里加入请求头断言；让人在审批时确认"只警告不确认"是否可接受；把带账号口令的地址加入错误处理的退出码 2 情形。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability | 未重新运行；主流程已运行，通过且无缺口 | 我另行核对：traceability.json 里引用的 NFR2.1 至 NFR2.6、NFR3.1 至 NFR3.5、NFR4.1、NFR6.1、NFR7.1 至 NFR7.15 都在需求表中存在，没有一个编号被引用两次且含义不同；NFR1、NFR5 标 N/A 并给出了理由，可以接受 |

### Summary

编号和追溯关系自洽，安全、可靠性要求与功能设计规则一致。需要人在审批前权衡的主要问题有两个：NFR7.3 按 `trace.route` 把 red_line、error 归入"不调用模型"组，与 orchestrator.py 里模型抽取先于灯况与症状红线判定的实际流程不符，会扭曲对 U1 NFR7.5 的核对；百分位算法没有定义，测试无从断言。其余是功能设计之外新增输出、标注不准和可验证范围的小问题，代码计划需要接手。
