## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T02:56:15Z
**Iteration:** 2
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-requirements/security-requirements.md > NFR1.7 | NFR1.7 要求运行角色"只授予 us-east-1 的 `us.amazon.nova-pro-v1:0`""不授予其他区域"。但 `us.` 前缀是跨区域推理配置文件：按 AWS 对推理配置文件的授权方式，调用它除了配置文件本身的 ARN，通常还需要对它所路由到的各目标区域里底层基础模型 `amazon.nova-pro-v1:0` 的调用权限（可以用 `bedrock:InferenceProfileArn` 条件限制到该配置文件）。按字面只给 us-east-1 会让演示回合失败，与 NFR1.7 自己的验证项"演示回合成功"和 FR6 验收互相矛盾。这一条我是按 AWS 行为判断的，没有在仓库里找到可核对的证据，请求设计者对照 AWS 文档确认。它也触及人定的硬约束（只允许 us-east-1 的这一个模型），所以不能由设计阶段悄悄放宽。 | 把 NFR1.7 改成可验证的明确表述：列出角色允许的资源（配置文件 ARN；以及需要时底层基础模型 ARN 及其限制条件），写明"不授予其他模型"如何判定；如果必须含其他区域的底层模型 ARN，请作为明确的待你确认事项提出，不要默认。验证项里加上静态检查权限策略的资源列表，不能只靠回合成功来证明权限没有多给。 | Resolved (reviewer) |
| R-02 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-requirements/scalability-requirements.md > 容量与增长 > 数据增长 | 文中写"会话空闲 30 分钟失效，内存不会无限增长"。代码不支持这个说法：`backend/cs_backend/stores.py` 的 `InMemorySessionStore` 只在对同一个 `session_id` 调用 `get` 时才删除过期会话，没有任何定期清理；从未再被访问的会话会一直留在内存里直到进程重启。而 `/api/demo/login` 在公网上没有登录、没有限流，任何人可以不停创建会话。结果是公网上可以让单个实例的内存持续增长直到被杀，容器重启后所有人的会话和工单丢失（NFR6.3）。安全文档的威胁表和 NFR4.3 只谈了费用，没有提到这一路径。 | 删除"内存不会无限增长"这一说法，改为如实描述：过期会话不会被主动清理，未限流的登录可使内存持续增长。把它写进威胁表和已接受风险；并在 NFR3.4 或新增条目里为容器内存给出可检查的约束（例如重启后能自动恢复由 NFR2.2 覆盖，且内存规格在设计里定出并记录），或明确声明这条风险由你接受。 | Resolved (reviewer) |
| R-03 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-requirements/security-requirements.md > NFR4.5 | NFR4.5 写"删完不留任何仍在计费的资源""按 FR3.3 的统一标识查不到残留资源"。CDK 构建容器镜像资产时，镜像会推到 CDK 引导（bootstrap）创建的共享 ECR 仓库和 S3 桶里，这些不属于应用堆栈，删除堆栈不会清掉，也不会带本环境的统一标识。所以"唯一的止损手段"实际上留下仍在计费的镜像和文件存储（金额小，但与"不留任何"相悖）。文档在费用问题上声称了做不到的事。 | 把 NFR4.5 改成可验证且诚实的表述：删除命令移除堆栈创建的全部资源（含日志组）；CDK 引导资源及其中的镜像资产被明确列为例外，写出其名称和是否要手动清理；验证项相应拆成"堆栈资源残留数为 0"和"引导资源按文档手动处理"。FR10 的验收同理需要在设计里对齐。 | Resolved (reviewer) |
| R-04 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-requirements/performance-requirements.md > NFR3.4 与 scalability-requirements.md > 需求表 NFR3.4 | NFR3.4 同时作为完整表格行出现在 `performance-requirements.md` 和 `scalability-requirements.md` 两份文档中，不满足"每个派生 ID 只在一份文档里定义"。目前两处文字相近，一旦只改一处就会冲突。`traceability.json` 把它归在 NFR3 之下，只有一条映射，所以没有暴露问题。 | 只在一份文档里定义 NFR3.4，另一份只用文字引用（"见 NFR3.4"）而不再放表格行。 | Resolved (reviewer) |
| R-05 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-requirements/scalability-requirements.md > 容量与增长 > 负载；security-requirements.md > NFR4.3、费用相关、威胁与处理 | 出处标注 Q2、Q3、Q5 与本阶段问题文件对不上：本阶段 `nfr-requirements-questions.md` 只有 Q1（同时在线人数）和 Q2（日志保留 3 天），没有 Q3、Q5。"环境只开几天（Q2）"在本阶段的 Q2 里没有这个回答（Q2 是日志保留期），引用的应当是需求分析阶段的另一组编号。"环境只开几天"也没有任何地方给出数字，等于没有 `[assumption]` 标记的新增假设。 | 把出处改成带阶段的写法（例如"需求分析 Q3"），避免与本阶段的 Q 编号混淆；"只开几天"要么给出你确认的出处，要么标 `[assumption]`。 | Resolved (reviewer) |
| R-06 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-requirements/observability-requirements.md > NFR4.7；security-requirements.md > NFR1.6 | NFR4.7 只检查"没有 `reply` 或消息文本"，却同时要求"日志里不含凭证"（NFR1.6：不含令牌）。`models.py` 的 `TurnTrace` 含 `session_id`，而 `/api/turn` 只凭 `session_id` 鉴权，所以它实际上是持有者令牌；它会随回合记录写入云端日志并保留 3 天。需求没有就此做出取舍。 | 明确写出：`session_id` 会进入日志，作为演示环境接受（数据合成、日志只有你能读），或要求在写入标准输出前截断/哈希。并让 NFR4.7 的验证项覆盖 `session_id`。 | Resolved (reviewer) |
| R-07 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-requirements/reliability-requirements.md > NFR2.2 | NFR2.2 的验证方式是"部署文档写明重启策略；设计阶段落实"，这是文档检查，不是对部署结果的通过/失败检查，无法证明进程退出后容器真的会重启。 | 改为可执行的检查，例如：结束应用进程后在限定时间内 `/healthz` 恢复返回 200；并给出时间上限。 | Resolved (reviewer) |
| R-08 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-requirements/security-requirements.md > 威胁与处理（反复请求造成 Bedrock 费用上升） | 费用暴露的描述偏轻：只写"接受"。没有说明三点事实：（1）无需任何身份即可通过 `/api/demo/login` 拿到会话再无限调用 `/api/turn`；（2）环境无人值守又没有任何告警，你只能靠自己去看账单才会发现被刷；（3）没有自动下线，忘了删除就会一直计费（固定的基础设施费用也在持续）。 | 在威胁表和 NFR4.3 里把这三点写明，并给出你自己的止损检查方式（例如部署文档里写明演示结束时间和删除步骤）。不要求增加限流或预算，这是你已接受的决定。 | Resolved (reviewer) |

> R-01 Reviewer note: NFR1.7 现在把 Bedrock 权限写成两类资源：us-east-1 的推理配置文件，以及配置文件目标区域里的同一基础模型 `amazon.nova-pro-v1:0`（带只能经由该配置文件调用的条件）。验证项是静态检查策略资源（只有这两类、无 `*`、无其他模型），再加演示回合成功。表后有"需要你确认"段落，明说这与人定约束的字面有出入，并给出不接受时的后果（改模型标识会影响 FR7）。目标区域清单留给设计阶段按 AWS 文档确定，这是合理的留白。

> R-02 Reviewer note: 已删除"内存不增长"的说法。`scalability-requirements.md` 的"数据增长"如实写明只在同一 `session_id` 再次读取时才清除过期会话。我核对了 `stores.py`：`InMemorySessionStore.get` 只在命中后过期时 `del`，没有定期清理。威胁表新增"反复创建会话撑大进程内存"一行，标为已接受，并由 NFR2.2 兜底。

> R-03 Reviewer note: NFR4.5 已把 CDK 引导创建的镜像仓库和存放镜像资产的存储桶列为明确例外，说明它们不带统一标识、删除堆栈不会清掉，并要求部署文档写出清理方法。验证项也已拆开，并指出这与 `requirements.md` 的 FR10 措辞的差别。

> R-04 Reviewer note: NFR3.4 只在 `performance-requirements.md` 的表里定义。`scalability-requirements.md` 只用一句话引用，`traceability.json` 仍把它归在 NFR3 下。

> R-05 Reviewer note: 各文档开头已写明"本阶段 Q"和"需求分析 Q"的含义，引用处也已加前缀。

> R-06 Reviewer note: NFR1.6 和 NFR4.7 都把 `session_id` 写成明确的例外，威胁表给出接受理由（日志不对公网开放、保留 3 天、会话 30 分钟失效）。

> R-07 Reviewer note: NFR2.2 的验证项现在是真实操作：停掉运行的容器，5 分钟内 `/healthz` 返回 `ok`，结果记入部署记录。

> R-08 Reviewer note: 威胁表的费用一行现在叠加写出三个事实：无需身份即可无限调用、无人值守无告警、无自动下线。还加了自查项：部署文档写明演示结束日期和删除步骤。

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| aidlc engine sensor-traceability | 我没有运行，采用主导者的结果：通过，无缺口 | 我另外核对了 `traceability.json` 中的目标 ID，在各文档里都能找到，其中 NFR3.4 只定义一次。 |
| 表格连续性检查 | 通过 | `security-requirements.md` 的需求表是连续的六行，"需要你确认"段落在表之后。 |
| 对照后端代码 | 通过 | `stores.py` 的 `SESSION_IDLE_MINUTES = 30`，过期清理只发生在 `get` 里，与文档说法一致。 |

### Summary

上一轮的八项发现都已修复。我没有找到新的 Critical 或 Major 问题。NFR1.7 与人定约束字面不一致的地方已作为待你确认的事项如实写出，不是悄悄放宽。
