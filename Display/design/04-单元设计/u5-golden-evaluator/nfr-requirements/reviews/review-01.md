## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 派发说明未给出 Date for this review 行，此处不猜测日期
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR8.2 | 在线模式只在启动时检查凭证和模型配置。运行中如果 Bedrock 或 Guardrails 不可用，U4 不会失败。它会静默降级：interpreter.py 返回 MODEL_UNAVAILABLE 并把意图置为 unknown，composer.py 改用模板，orchestrator.py 记 GUARDRAIL_UNAVAILABLE。结果是一份标着“在线”、实际大半回合没有走真实模型的基线表，这与 NFR8.2“不静默降级、不把离线结果标成在线”相冲突。 | 新增一条需求：在线模式下，只要任一回合的 trace 出现 MODEL_UNAVAILABLE、GUARDRAIL_UNAVAILABLE 或同类降级码，该次运行必须在基线表抬头标为“降级运行，不可作为在线结果”，并以非零退出码结束。验证方式：用会抛 PortUnavailable 的模型桩做单元测试。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR3.1 | 脱敏需求只覆盖 baseline.md、baseline.json 和 traces，范围不够。①控制台输出、运行异常的 traceback、pydantic 校验错误（其文本带原始输入值）都不在范围内。②FailedCase 里的期望值和实际值、baseline.json 中通过用例的 input_text 和 reply 是否脱敏没有说明。③没有规定脱敏函数自己出错时怎么办。④没有“写盘前或写盘后再扫一遍”的兜底。⑤验证只用手机号、VIN 和路名三个样例，且是同一个脱敏函数自测。 | 把范围扩到所有输出通道：文件、标准输出和标准错误、异常信息。规定脱敏失败时不写文件并以退出码 2 结束（失败即关闭）。规定写完后用独立于 U1 mask_text 的正则（手机号、17 位 VIN、区县以下地址片段）扫描输出目录，命中则退出码 2。规定运行异常只输出错误码，不输出异常文本和 traceback。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR2.1 | 可复现需求不可验证。①“断言结果完全相同”没有说明对比哪些字段。NFR2 要求的风险等级、症状码、快照来源、工单号一个都没点名。②baseline.json 含 run_id、运行时间、latency_ms，每次必然不同，“评测器自身不引入随机性”与此相矛盾。③U4 的 api.py 用 uuid4 生成 request_id 和 turn_id，session.py 用 uuid4 生成 fact_id。需求没有说明评测器自己生成的 session_id、request_id 是否确定。④工单号在只跑 --case 子集时是否仍与全集运行一致，没有说明。 | 把 NFR2.1 改成明确的比较集合：每回合的 status、risk_level、symptom 码、snapshot 来源、工单号和各项 Check 结果逐项相同。明确排除 run_id、运行时间和 latency_ms 这类易变字段，并说明它们在文件中的位置。规定 session_id、request_id、turn_id 由用例编号、重跑序号和回合序号派生，不用随机数。增加一个单用例子集运行与全集运行工单号一致的测试。 | New |
| R-04 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR1.1 和 traceability.json > NFR1 | NFR1 有两个要求：红线召回率 100%，以及 RED 答复中“可以继续开”类表述为 0 次。NFR1.1 只写了前者，traceability 却把 NFR1 标为 OK。后一项没有落到评测器的任何检查上。另外，“红线用例”靠什么识别也没有写：是靠数据集里的 result_equals 中的 /risk_level，还是靠别的标记。若数据集漏写这项期望，红线漏判就测不出来。 | 在 NFR1.1 中写明红线回合的识别依据。对 RED 回合的 reply 增加检查：不出现禁用短语，或者明确这一项只靠 judge_criteria 人工判定，并在 traceability 中如实标为部分覆盖。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR3.3 | pii_leaks 的判定先用 U1 mask_text 处理，再看文本是否变化。生产代码用同一个函数做脱敏，所以它的漏洞会被评测器一并放过，不算“独立计算”。位置泄露只会比对“本回合输入里出现的区县以下片段”，模型自己写出的其他地址发现不了。此外 mask_text 还会替换确认令牌，可能造成误报。 | 在文档中如实说明这一局限，或改用独立的检测正则。写明确认令牌不计入泄露。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR8.2、NFR7.1 | 离线与在线的诚实性还差几处。①离线模式下基线表抬头的模型标识、温度、提示词版本、Guardrail 版本应写“桩”，需求没有规定，容易被写成真实值。②在线模式只有模型和 Guardrails 走 AWS，工具、夹具和检索仍是进程内实现，基线表应写明这一点，以免被当成端到端结果。③离线模式的 NFR1 召回率不能作为 NFR1 的验收结论，需求没有说。 | 补充这三点，并在基线表抬头逐项写明。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR7.1 | 首答时长没有定义：统计样本是每回合还是每用例，重跑是否计入，P95 用哪种分位数算法，计时用哪种时钟（应是 time.perf_counter 之类的单调时钟，而不是被注入的 setup.now）。 | 给出这些定义，并用固定样本做一个分位数单元测试。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR8.3 | 断言验证清单还缺几类负例：期望是带时区时间而实际值是无时区时间或非时间字符串（不应抛 TypeError，应判失败）；Python 里 True 等于 1 的陷阱，包括 must_call 的 args 子集匹配也要遵守“布尔不等于数字”；RFC 6901 的边界（空指针、数组下标 01 或 -、键含 ~0 和 ~1）；citations_include 比较是否精确。 | 把这些负例列入 NFR8.3 的验证范围。 | New |
| R-09 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR8.1 | “无网络环境下 pytest 通过”没有可执行的办法。开发机通常有网络，这条验证容易形同虚设。 | 规定测试中用 fixture 禁用 socket，并清除 AWS 凭证环境变量，再运行离线用例。 | New |
| R-10 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/security-requirements.md > NFR6.1 和 NFR3.2 | 文件名用数据集中的 case_id 和重跑序号拼接，case_id 来自外部文件，含路径分隔符或 .. 时会写到输出目录之外。--out 指向已有目录时是否覆盖也没有说明。另外 NFR3.2 说“基线表只引用用例编号和断言字段”，但 baseline.json 与 EvaluationRun 字段一致，会带每个回合的 input_text 和 reply，两处互相矛盾。 | 在 BR1.3 的加载校验中加 case_id 格式白名单，输出路径写前检查是否落在 --out 内；说明 --out 已存在时的行为；明确 baseline.json 对通过用例保留哪些字段。 | New |
| R-11 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/tech-stack-decisions.md > 语言与包 | 仓库 pyproject.toml 的 packages.find.include 只列了 U1 至 U4 四个包，package-data 也没有 autocs_evaluator；.gitignore 里有 out/ 但没有默认输出目录 eval-out/。BR1.4 比较夹具和规则文件的 sha256 时，在 Windows 上 autocrlf 会让同一文件的字节不同，可能产生误报的“不一致”退出码 2。 | 在技术选型中列出需要修改的 pyproject 条目和 .gitignore 条目；规定对文本文件做换行规范化后再取 sha256，或按字节比较并说明。 | New |
| R-12 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u5-golden-evaluator/nfr-requirements/traceability.json > coverage NFR4 | NFR4 的 target 只列了 NFR4.1。但 NFR3.3 的来源已写 NFR4，并承担 cross_tenant_disclosures 的检测，应一并列入。NFR4.1 的验证只测未知 actor，没有验证“不构造绕过登录上下文的请求”。 | NFR4 的 target 加上 NFR3.3；NFR4.1 增加一个验证 TurnRequest 的 actor 只来自 build_actor_context 的测试。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 无（本阶段未列校验工具） | 未运行 | 已逐项核对：traceability.json 的 NFR1 至 NFR8 与 security-requirements.md 的编号一致，来源 BR 编号在 rules.md 中均存在。覆盖正确性问题见上方 NFR1 和 NFR4 两行。 |

### Summary

安全需求大体贴合功能设计，断言语义和 BR 引用正确。有四处需要修订：在线模式运行中降级未检测（U4 会静默降级）；脱敏范围、失败处理和独立兜底不足；可复现需求没有定义比较字段，且与 run_id、时长等易变字段矛盾；NFR1 的“可以继续开”表述为 0 次没有落到检查上。按判定规则（Major 超过 2 个）应为 NOT-READY；本次为 advisory 评审，结论供人在关口权衡。
