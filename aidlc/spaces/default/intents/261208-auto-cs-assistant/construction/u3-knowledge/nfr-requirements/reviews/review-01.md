## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T05:49:41Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/nfr-requirements/security-requirements.md > NFR3.1 与“威胁与控制”表 | 隐私要求只检查导入的条款正文，没有约束检索请求本身。requirements.md 的 NFR3 要求“模型上下文”中手机号、精确位置、完整 VIN 出现 0 次；部署模式下 BedrockRetriever 会把查询文本发给 Knowledge Base 的 retrieve（由嵌入模型处理），而查询文本来自车主消息，可能含手机号或 VIN。两份产物都没有说明查询文本在发给 Bedrock 前是否已脱敏、由谁脱敏（U3 还是 U4）。 | 在 NFR3 下增加一条细化需求（如 NFR3.2）：RetrievalQuery 的查询文本在调用 Bedrock retrieve 前必须已脱敏，写明由 U4 保证还是 U3 再做一次检查，并给出单元测试方式（例如含手机号的查询发给桩客户端时，桩收到的文本中没有手机号）。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/nfr-requirements/security-requirements.md > NFR4.1；traceability.json > NFR4 | NFR4 是租户隔离（每个查询、缓存键、工单键都带租户，跨租户泄露为 0），但 NFR4.1 写的是按车型元数据过滤，RetrievalQuery 不带租户。这样能隔离租户，只是因为 requirements.md 的一条假设：A 租户是 XX 品牌、B 租户是 YY 品牌。如果两个租户卖同一品牌，或以后加入某租户专有的条款，按车型过滤就挡不住跨租户。traceability.json 却把 NFR4 记为 OK。 | 二选一并写清楚：(a) 说明知识库是所有租户共用的公开条款，不含租户专有内容，NFR4 对 U3 记为 N/A 并写明理由；或 (b) 给条款元数据加 tenant 字段，检索按 tenant 过滤，并把这一点写进 NFR4.1 和它的测试。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/nfr-requirements/security-requirements.md > NFR7.1 | 两个问题。第一，“50 毫秒”这个数没有来源：NFR7 写明阈值由客户开工时确定，产物没说明 50 毫秒是本单元自定的预算。第二，“超时 2 秒”和 rules.md 中 BR2.3 的“不重试超过 1 次”放在一起，看不出 2 秒是每次尝试的上限还是总上限，最坏情况可能是 4 秒，会计入首答时长。 | 说明 50 毫秒是 U3 自定的预算及其依据；写明 2 秒是单次还是含重试的总时长，并把检索的最坏耗时写清楚。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/nfr-requirements/security-requirements.md > NFR5.1；traceability.json > NFR5 | NFR5 是“无越界副作用”（对外消息、支付、远程控车为 0，每回合车况读取最多 1 次），NFR5.1 写的却是黄金集不入库，这条来自 FR10.1 和 BR1.4，和 NFR5 无关。 | 把黄金集排除挪到不挂 NFR 编号的说明里，或挂到更合适的位置；NFR5 改成说明 U3 检索没有对外副作用（例如检索只读，导入只写 S3 和触发 KB 同步），或记为 N/A 并写明理由。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/nfr-requirements/security-requirements.md > NFR3.1 | NFR3 也包括精确位置，但导入检查只查手机号和 17 位 VIN。另外没有写 VIN 的匹配规则（例如排除 I、O、Q 的 17 位字母数字），太宽的正则可能把正常文本误判为 VIN，导致导入失败。 | 写明 VIN 和手机号的匹配规则；说明精确位置为什么不需要检查，或加上检查。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/nfr-requirements/security-requirements.md > “威胁与控制”表最后一行 | 最小权限只提到检索用的 bedrock:Retrieve。导入在部署模式下还要 S3 写入和 bedrock-agent StartIngestionJob（见 tech-stack-decisions.md 的“导入上传”），而且导入和检索运行时机不同，应该用不同的身份。 | 补充：导入身份只允许写指定 S3 前缀并触发指定数据源的同步；检索身份只有指定 Knowledge Base 的 Retrieve。具体策略留给基础设施设计。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/nfr-requirements/security-requirements.md > NFR6.1 | NFR6 的 trace 要求记录数据来源、延迟和结果码，NFR6.1 只要求返回 clause_id。U4 要写这些字段，需要 U3 返回检索模式（本地或 Bedrock）、耗时和错误码（RETRIEVAL_UNAVAILABLE）。 | 在 NFR6.1 中写明 RetrievalResult 还要带检索来源、耗时和错误码，供 U4 写入 trace。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| linter | 未运行 | 产物里没有 TypeScript/JavaScript 片段，不适用 |
| type-check | 未运行 | 同上 |

### Summary

对一个 library 单元来说，产物范围合适，技术选型理由充分，追踪覆盖完整。值得在批准前考虑的问题有两个：一是发给 Bedrock 的检索查询文本缺少脱敏要求；二是租户隔离（NFR4）实际依赖“品牌按租户区分”这条假设，却被记为 OK。
