## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T05:47:00Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/functional-design/rules.md > BR2.3；entities.md > 实体概览 | 设计写明“必需引用由 U1 的路由对照表 BR6.1 决定，检索结果只用来补充引用”。共享契约里没有这条分工：components.md 第 441 行写的是 KnowledgeRetriever “返回条款正文和 clause_id，编排器把 clause_id 写入 citations”，unit-of-work.md 的 U1 职责（RuleEngine、AccessPolicy、PrivacyFilter）也没有提到路由对照表或条款引用。U3 的降级行为（检索失败仍能给出必需引用）依赖一个共享契约里不存在的 U1 集成点；按审阅范围本次未打开 U1 文件核对。 | 二选一：在共享契约（components.md 或 contract-summary）里补上“必需引用由 U1 的某个具体组件提供”并写明其接口；或者把 BR2.3 改成与 components.md 一致的说法，说明检索失败时 citations 由谁、用什么来源填写。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/functional-design/functional-spec.md > 对外接口（示意）search 返回 RetrievalResult；rules.md > BR2.3 | search 返回 RetrievalResult，BR2.3 又要求返回 hits=[] 和 error=RETRIEVAL_UNAVAILABLE，但 entities.md 没有定义 RetrievalResult，也没有 error 字段及其取值。BR2.3 的触发条件写了“超时”，却没有给出超时时长；“不重试超过 1 次”也没说清是重试 0 次还是 1 次。LocalRetriever 出错（例如 clauses.json 缺失或损坏）时怎么处理也没有写。U4 的开发者无法据此确定返回形状和失败判定。 | 在 entities.md 加 RetrievalResult（hits: list of RetrievalHit、error: 可空，允许值至少含 RETRIEVAL_UNAVAILABLE），在 BR2.3 写明超时秒数和确切的重试次数，并补充本地实现数据源缺失时的行为（导入时报错还是运行时返回同一错误码）。 | New |
| R-03 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/functional-design/rules.md > BR1.5 | BR1.5 要求上传或同步失败时“不产生部分成功的结果”，但逐个上传条款文件到 S3 本身不是原子操作，前几个文件上传成功后出错，S3 里就已经是部分结果；设计没有说明暂存前缀、回滚或清理办法。另外，重新导入时，已删除或改了条款号的旧条款文件是否会从 S3 删除没有写明，旧条款会继续被 Bedrock KB 检索到并进入 citations，违背 FR10.1 “按当前 4 份文档切片”的意图。 | 写明一种可实现的一致性办法（例如先写到新的版本前缀，全部成功后再切换数据源，或上传前先算出要删除的旧对象并在同步前删除），并把“删除不再存在的条款”加入 BR1.5 或新增一条规则。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/functional-design/rules.md > BR1.3；functional-spec.md > ingest 的 metadata_map 参数 | BR1.3 依赖“元数据映射文件”，但文件的位置、格式和字段都没有定义；entities.md 的 topics 属性也没有任何规则说明从哪里来，而 BR2.2 的本地打分要用到它。 | 在 entities.md 增加映射文件条目的结构（clause_id 到 brand、model、model_year、powertrain、topics），说明默认位置；如果 topics 暂不填写，在 BR2.2 写明打分只用 title 和 body。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/functional-design/rules.md > BR1.1、BR1.2 | 源文档的二级标题形如“## TRI-01 · 安全红线优先”，“·”两边有空格，BR1.1 没有要求去掉空格，按正则 ^[A-Z]{3}-d{2}$ 校验会失败。每份文档第一个二级标题之前的一级标题和前言如何处理没有写。BR1.2 只写了“两个文件中”重复，同一文件内重复没有覆盖。 | 在 BR1.1 写明 clause_id 和 title 去掉首尾空白，一级标题和首个二级标题之前的内容丢弃（或并入 source_doc 说明）；把 BR1.2 改为“整个导入范围内任意两条条款”重复即失败。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/functional-design/rules.md > BR2.2 | 本地打分没有最低分数阈值。目前 13 条条款全部是通用条款，都会通过过滤，所以每次都会返回 top_k=4 条，包括与问题完全无关、分数为 0 的条款，这些条款可能被写进 citations。 | 规定分数为 0（或低于某个阈值）的条款不返回，并说明 Bedrock 实现是否采用同样的阈值。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u3-knowledge/functional-design/functional-spec.md > 实体关系 erDiagram | 图中有 RetrievalQuery 产生 RetrievalHit 的关系，但 entities.md 的 RetrievalQuery 没有声明这条关系；派生视图与源数据不一致。 | 在 entities.md 的 RetrievalQuery 或新增的 RetrievalResult 下补上这条关系，或从图中去掉。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| linter / type-check | 未运行 | 本单元的设计文件中没有 TypeScript 或 JavaScript 代码片段，按派发说明不适用 |
| 人工核对 02-知识库/ 二级标题 | 4 份文档共 13 个二级标题：TRI-01 至 03、MNT-01 至 03、CSR-01 至 04、APT-01 至 03 | 与 WF1 的预期结果一致；标题中“·”两侧带空格，对应 Minor 发现 |
| 人工核对 traceability.json | FR5.1、FR10.1 均为 OK，目标规则 BR1.1 至 BR1.5、BR2.1 至 BR2.4 都在 rules.md 中存在 | 与 unit-of-work-story-map.md 中 U3 的 2 行映射一致，没有遗漏或孤立规则 |

### Summary

切片、元数据过滤和追溯覆盖都清楚，与资料和 FR5.1、FR10.1 一致。主要问题有三个：检索失败时引用改由 U1 提供，这一点共享契约里没有；RetrievalResult 和错误、超时约定没有定义；部署时导入到 S3 的一致性和旧条款清理办法没有写。这三处补齐后即可实施。
