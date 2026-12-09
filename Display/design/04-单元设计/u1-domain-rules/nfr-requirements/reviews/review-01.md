## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T05:16:55Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/security-requirements.md > NFR3.1 | 位置脱敏只写了“保留到区县”，验收只有一个带“新区”的例子。按 rules.md BR3.2 的做法，截取到第一个“区”“县”或“市辖区”为止。地址里没有这些字时（例如县级市“苏州市昆山市花桥镇某路”），需求没说怎么处理，精确位置可能原样输出，NFR3 要求精确位置出现 0 次。“小区”“景区”这类字也会被误当成区县截断点，需求同样没有覆盖。 | 在 NFR3.1 写明找不到区县时的兜底做法（例如只保留到地级市，或整段替换为“[已隐藏]”），以及“小区”“景区”这类非行政区字样怎么处理。验收中补充无区县、县级市、含“小区”这几类地址的测试。 | New |
| R-02 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/security-requirements.md > 威胁与控制 > 车主绕开红线 | 控制措施说错别字可以靠“文本归一化”处理。BR4.1 的归一化只做全角转半角、删除空白和标点、统一大小写，处理不了错别字和同音字。NFR1.2 的测试集也没有错别字样例，这条控制没有需求和测试支撑。 | 二选一：要求词典为每个症状码收录常见错别字和同音字变体，并在 NFR1.2 测试集中加入这些样例；或者删掉“错别字”这一说法，把它列为已知的剩余风险。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/security-requirements.md > 威胁与控制 > 提示注入 | 这里写“红线判定和权限判定都不经过模型”，但第二道红线检查（BR4.3）用的是模型抽取的槽位，这句话不准确。真正的安全性质是：模型的输出只能增加红线命中，不能撤销第一道词典的命中。这条性质目前没有写成需求，也没有测试。 | 把这句话改成准确的说法，并增加一条需求，例如“slot_check 的结果只能把 hit 从 false 改为 true；词典已经命中时，任何槽位都不能改成未命中”，配一条单元测试。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/security-requirements.md > NFR1.4 | 禁用表述清单只要求 4 条，但 rules.md BR4.5 列了 6 条（另有“开回家”“问题不大”）。按 NFR1.4 写的验收测试，漏掉后两条也会通过。 | 把 NFR1.4 的清单和验收改为与 BR4.5 一致的 6 条，或者直接写“与 BR4.5 完全一致”。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/security-requirements.md > NFR3.1 | BR3.3 要求同时删除确认令牌，NFR3.1 只写了手机号和固话，令牌没有需求，也没有测试。VIN 的识别口径也没写，例如小写、中间带空格、VIN 字符集不含 I、O、Q，开发者得自己猜。 | 在 NFR3.1 补上令牌格式的脱敏要求；写明 VIN 的识别规则（17 位、字符集、大小写、是否允许中间有分隔符），并为每种情况加测试。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/security-requirements.md > 威胁与控制 > 个人信息泄露 | NFR3 要求模型上下文中的个人信息也为 0，但这里写的调用点只有答复、trace 和会话写入，没有模型输入。车主消息本身可能带手机号或精确位置（CORE-06），会原样进入意图识别模型。 | 写明脱敏函数也适用于送入模型之前的文本，并告知 U4 在调用模型前使用；如果救援登记需要区县位置，说明先脱敏再提取的顺序。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/security-requirements.md > NFR4.1 | “未知 actor_id 被拒绝”需要一份已登记身份清单，但 U1 是无状态库，tech-stack-decisions.md 只列了业务规则.json 和红线词典两个数据文件。这份清单从哪里来（调用方传入，还是单独的数据文件）没有说明，开发者没法确定 build_actor_context 的输入。 | 写明已登记身份的来源和加载方式；如果是数据文件，按 NFR8.2 的方式在文件缺失或损坏时启动失败，并加入技术选型表。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/security-requirements.md > NFR2.1 | NFR2.1 写“时间由调用方传入”，但 functional-spec.md 的对外接口里没有一个函数带时间参数；tech-stack-decisions.md 却为 BR1.3 引入了 zoneinfo。U1 在什么地方用到时间不清楚，开发者可能在库内直接读系统时钟。 | 写明哪个函数接收时间、以什么形式传入（带时区的 datetime）；如果 U1 不需要时间，就删掉这句话和 zoneinfo 的选型。 | New |
| R-09 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/traceability.json > NFR6 | NFR6 被标为 N/A，但 rules.md BR1.2 和 unit-of-work.md 的 U1 实现说明都要求 U1 随每次判定返回规则版本和词典版本，供 trace 使用，这是 U1 对 NFR6 的一部分责任。标成 N/A 会让这条责任没有测试。 | 增加一条 NFR6.1（每个 SafetyVerdict 和 TriageAssessment 都带 rule_version 和 lexicon_version），在 security-requirements.md 中配上单元测试，并把 traceability.json 中 NFR6 改为 OK。 | New |
| R-10 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-domain-rules/nfr-requirements/tech-stack-decisions.md > 技术选型表 | pydantic、pytest、ruff、mypy 都没有写版本范围；业务规则.json 是中文文件名，需要打进 autocs_rules 包或从外部路径读取，这一点也没有说明。 | 在 pyproject.toml 的选型中写明各依赖的版本范围；说明规则文件和词典文件是作为包内数据打包，还是由调用方传入路径。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| linter | 未运行 | 本次的三个产物中没有 TypeScript 或 JavaScript 代码片段，这个检查不适用 |
| type-check | 未运行 | 同上，没有可检查的代码片段 |

### Summary

作为一个库单元，U1 交付了应有的安全需求、技术选型和追溯三份产物，NFR1 至 NFR4、NFR8 都拆成了可测试的子需求，N/A 的理由也成立。最需要关注的是位置脱敏没有兜底规则，可能让 NFR3 的零泄露目标失守；其余问题是需求与 BR3、BR4、BR1.2 之间的小缺口，以及威胁表里两处说法不准确。
