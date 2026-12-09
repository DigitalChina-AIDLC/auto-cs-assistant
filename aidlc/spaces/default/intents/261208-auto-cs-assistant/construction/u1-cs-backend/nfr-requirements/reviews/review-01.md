## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-08T13:31:39Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/nfr-requirements/reliability-requirements.md > NFR2.2 | NFR2.2 要求同一用例重跑 3 次，status、风险、工具调用集合等硬判据完全相同。但这些字段有一部分取决于模型抽取：非红线症状码、意图、灯的颜色与图标（functional-spec.md 步骤 4）。NFR7.4 和 NFR2.3 又规定模型超时或返回无法解析时，字段按"未知"处理并改用模板。所以一次 6 秒超时就会让同一用例从 completed 变成 needs_input，工具调用集合也跟着变。文档里没有任何一条需求约束模型的推理参数（例如 temperature 固定为 0、模型版本固定），也没有说评测时超时如何处理。另外，验证方式只重跑"一条用例"，没有覆盖 NFR2 上游说的"同一用例"（核心集每一例）。 | 在 NFR2.x 中补一条需求：抽取调用使用固定的推理参数（temperature 0、固定模型标识），并写明重跑比较时如何对待超时降级（比如重跑中出现超时就记为环境失败，而不是确定性失败）。把验证方式改为核心 20 例每例重跑 3 次后逐字段比较。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/nfr-requirements/tech-stack-decisions.md > 默认区域与模型 | 默认区域定为 us-east-1，依据是 [Q3]，该问题标注由开发回答。但 requirements.md 的开放问题写明"Bedrock 的部署区域与模型标识需由环境负责人确认（资料举例北京区域）"。客户资料 03-权限记忆与运行边界.md 也写"目标部署区域由客户确定（如北京区域）"。选型表和 security-requirements.md 的合规说明都没有记录这条开放问题仍待确认，也没有写明这只是第一天在合成数据上的默认值。目标区域还未验证是否提供同一模型和 Guardrails，而 NFR7.3 的 8 秒目标和"否决 Sonnet 4"的理由都建立在 us-east-1 + Haiku 的延迟上，换区域后可能不成立。 | 在选型表中把区域与模型标注为"第一天开发默认值，待环境负责人确认"，并引用 requirements.md 的开放问题。在合规说明中写明：第一天只处理合成数据，真实车主数据进入前要先确认部署区域。注明 NFR7.3 要在最终确认的区域与模型上重新测量。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/nfr-requirements/performance-requirements.md > NFR7.4 与"延迟预算"末段 | NFR7.4 规定单次模型调用超时固定为 6 秒。表后一段又说第二次调用的超时按剩余预算计算，剩余不足 1 秒时跳过生成。两处说法不同，而且后一条规则没有编号，也没有验证方式。另外，NFR7.3 的 P95 是在核心 20 例的全部回合上统计的，其中包含不调用模型的回合，样本也很小，结果会偏乐观。 | 把动态超时规则写成一条带编号的需求，例如 NFR7.x，并配一个单元测试：模拟抽取耗时 5.5 秒，断言生成调用的超时被截短或改走模板。同时改写 NFR7.4，与这条规则一致。在 NFR7.3 中写明 P95 只统计调用了模型的回合，并写明最小样本量或重复次数。 | New |
| R-04 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/nfr-requirements/tech-stack-decisions.md > Web 框架 / 模型调用；scalability-requirements.md > NFR5.4 | boto3 的 Converse 调用是同步阻塞的。如果 FastAPI 回合接口写成 async 函数并直接调用 boto3，事件循环会被阻塞，5 个并发会话（NFR5.4）的模型调用会排队执行，最长可达数个 6 秒。这样 NFR7.3 在演示场景下可能不达标。选型里没有说明并发模型。 | 在选型中写明回合接口用同步 def（由线程池执行），或者把 boto3 调用放进线程执行器。给 NFR5.4 增加一个耗时断言：并发 5 个会话时，单回合耗时仍满足 NFR7.3。 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/nfr-requirements/tech-stack-decisions.md > 默认区域与模型 | 选型只写了"Claude 3.5 Haiku"，没有写具体的模型标识，也没有写是否需要跨区域推理配置文件（inference profile）。有些 Claude 模型在部分区域不能按需直接调用，只能通过 inference profile 调用；这一点本次审查没有在目标账号验证。requirements.md 的假设写的是"环境负责人在课前验证后提供"，但没有需求规定程序在启动或冒烟时验证配置的模型确实可以调用。 | 增加一条需求：启动自检或冒烟脚本用配置的区域和模型标识发起一次最小调用，失败时给出明确错误。在选型中记录实际使用的模型标识或 inference profile 标识。 | New |
| R-06 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/nfr-requirements/observability-requirements.md > NFR7.8 | NFR7.8 把"结果码"列为成功、needs_input、blocked、unavailable、错误，这些其实是回合的 status。rules.md 中 BR1.2 的 result_code 用的是 POSTCHECK_FALLBACK，NFR2.3 和 NFR7.9 也说 trace 记录错误码。结果码的取值集合在各处不一致，"成功"也与响应中 status 的取值 completed 不同。 | 区分 status 和 result_code 两个指标，或者在 NFR7.8 中列出 result_code 的完整枚举，至少包含 POSTCHECK_FALLBACK、模型错误码和上游错误码，并把"成功"统一写成 completed。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/nfr-requirements/security-requirements.md > NFR3.8、NFR3.1 | NFR3.8 规定消息长度上限 2000 字符和 session_id 格式校验，但功能设计和需求中都没有这两项，文档也没注明来源。另外，安全需求没有规定会话的有效期和失效条件，而 BR5.1 依赖"会话有效"来决定是否返回 401。客户资料 03-权限记忆与运行边界.md 也提到会话表要设置过期时间。 | 为 NFR3.8 注明来源，例如写明这是本阶段为防止滥用而设定的值。补一条需求定义会话有效期，比如闲置多少分钟后失效，再补一个过期后返回 401 的接口测试。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261208-auto-cs-assistant/construction/u1-cs-backend/nfr-requirements/security-requirements.md > NFR6.1 验证方式 | NFR6.1 允许凭证来自本机 AWS 配置，也就是默认凭证链，而默认凭证链本身会读取本机的凭证文件。验证方式却写"启动不读任何密钥文件路径"，容易被理解为两者矛盾。 | 把验证方式改为"应用代码不引用、不拼接任何凭证文件路径，凭证完全交给 boto3 默认凭证链"。 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| 无声明的校验工具 | 未运行 | 本阶段没有声明校验工具。人工核对的结果：traceability.json 中 NFR1 至 NFR7 都是 OK，所列的 NFRx.y 编号在各需求文件中都存在（NFR1.1–1.4、NFR2.1–2.6、NFR3.1–3.8、NFR4.1–4.3、NFR5.1–5.4、NFR6.1–6.2、NFR7.1–7.9）；每个需求行都带继承来的编号和验证方式。 |

### Summary

需求编号完整，追溯成立，与 ADR-001 至 ADR-007 及功能设计基本一致，技术选型与 Q1、Q3 的回答相符。批准前主要应权衡两点：第一，NFR2.2 的确定性要求与模型抽取、超时降级之间存在冲突，目前没有任何约束保证重跑结果相同；第二，默认区域 us-east-1 是开发选定的，而需求开放问题和客户资料都说区域由环境负责人或客户确定，文档中没有标注这一点仍待确认。
