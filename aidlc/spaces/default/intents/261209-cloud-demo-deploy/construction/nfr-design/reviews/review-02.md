## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T03:06:11Z
**Iteration:** 2
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Critical | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/security-design.md > 1.1 范围（"所有路径都要认证，包括 `/healthz`……没有免认证的路径"）；aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/reliability-design.md > 设计决定 > 健康检查、自动重启 | 两份文档字面冲突，且没有说明平台健康检查怎么通过入口认证。安全设计要求包括 `/healthz` 在内的每条路径都要认证；可靠性设计却写"平台用 `/healthz` 判断容器是否可以接流量"，并用它做 NFR2.2 的自动重启依据和 NFR3.3 的 10 分钟部署等待。后端的 `/healthz`（`backend/cs_backend/app.py` 第 161 行）本身不要求任何凭证，所以拒绝只会发生在入口层。如果平台健康检查带不出凭证，或者它实际经过入口层，它会一直收到"需要认证"，容器被判不健康，进入重启循环，部署等不到健康而在 10 分钟后失败。设计没有写明健康检查是直连容器（不经入口认证），还是带凭证。NFR2.2 的验证（停容器后 5 分钟内 `/healthz` 返回 `ok`）和 FR9 的第一项冒烟检查走公网地址，也只在 1.1 节一句"要带凭证"里提到，没有说明验证怎么拿到凭证、记录里怎么不泄露密码 | 在 security-design.md 和 reliability-design.md 里明确写一个决定：平台健康检查走哪条路径（直连容器端口、不经过入口认证），或带凭证；并写明这条路径不对公网开放，因此"没有免认证的路径"这句话只针对公网入口。同时写明 NFR2.2 验证和 FR9 冒烟检查如何带凭证，以及记录部署记录时不写出密码。如果所选入口服务做不到直连健康检查，要在设计里说明备选做法 | Resolved (reviewer) |
| R-02 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/security-design.md > 1.1 形态、放在哪里、校验与比较、密码 | 入口认证的实现机制被当作任意入口服务都具备的能力来写，没有 [assumption] 标记。"浏览器弹出输入框"要求入口返回 `WWW-Authenticate: Basic` 的 401；"按常数时间比较凭证（由所选服务的能力决定）"和"密码不进堆栈输出"要求入口服务自带校验并能从存放处读取密码。能带自动分配地址和受信任 HTTPS 的常见托管服务并不一定原生支持共用用户名密码；若靠边缘函数实现，密码常常要写进函数代码或模板，会进入堆栈模板，直接违反本节自己的"不进仓库、镜像、堆栈输出和日志"以及 NFR1.6。设计把这个决定推给 Infrastructure Design，却没有把"所选服务必须原生支持或能不落入模板地读取密码"写成选型条件 | 把"必须能返回 Basic 认证挑战、能不把密码写进模板或函数代码、常数时间比较"加进 Infrastructure Design 的选型条件，并给这一能力假设加 [assumption] 标记；如果做不到，写明降级做法（例如只在 Infrastructure Design 里明示的取舍） | Resolved (reviewer) |
| R-03 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/traceability.json > NFR1.2、NFR1.6 对应的 coverage 行；aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/security-design.md > 3 凭证与镜像内容 | 新增的共用密码没有进入这些行和第 3 节的验证。NFR1.2 的验收是"在仓库、镜像、堆栈输出和日志里搜索访问密钥和密码字符串，没有命中"；第 3 节的检查方法只搜 `AKIA` 和 `.env`，没有任何一步检查这个密码没有进入镜像、堆栈输出、日志（日志里还会有 FR9 的冒烟请求和入口访问记录）。traceability.json 的 NFR1.2、NFR1.6 目标只写运行角色和镜像，也不提密码。结果是设计声称"没有凭证"的验证对新增的唯一秘密没有覆盖 | 在第 3 节加一条检查：部署后在堆栈输出、模板、镜像、日志里搜索该密码值，命中数为 0；入口访问日志不记 Authorization 头。同步更新 traceability.json 中 NFR1.2、NFR1.6 的目标 | Resolved (reviewer) |
| R-04 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/security-design.md > 1.1 密码；aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/traceability.json > NFR4.5 | NFR4.5（删除后不留计费资源）只在 1.1 的差异表里写"如果存放处不能立即彻底删除，就加进例外清单"，没有确定。密码存放处常有删除后保留或延迟删除的机制，可能留下计费项，且 traceability 的 NFR4.5 行（"统一标识加一条删除命令，引导资源是例外"）和 logical-components.md 的"随环境删除"都按"已满足"写，与这个未决状态不一致 | 在 NFR4.5 的目标里注明密码存放处是否随环境彻底删除这一条件，选型后在 Infrastructure Design 回填 | Resolved (reviewer) |
| R-05 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/observability-design.md > FR12 的改动形状 | 示意代码里 `line = <同现在写文件的那一行 JSON>` 若直接取 `trace_recorder.py` 现有的 `line`（`trace.model_dump_json() + "n"`，已含换行），`print(line, flush=True)` 会多输出一个空行，与 FR12.2"标准输出里的记录和文件里的同一行内容完全一致"不符。结构上（先输出再 `log_dir is None` 提前返回）与现有代码一致，这一点没有问题 | 在示意里注明 `print` 用去掉换行的 JSON，或用 `sys.stdout.write(line)` | Resolved (reviewer) |
| R-06 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/observability-design.md > 验证 | 写"原有 204 个测试"，而 `aidlc/spaces/default/intents/261209-cloud-demo-deploy/inception/practices-discovery/team-practices.md` 与 team.md 记录后端测试为 190。该数字沿用自需求文档（需求评审的 R-05 已被接受为风险），设计又再抄了一遍 | 改成"原有测试全部通过"，不写具体个数 | Resolved (reviewer) |
| R-07 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/security-design.md > 1.1 入口访问控制 > "机制假设 [assumption]" 与"校验与比较"行 | 设计要求"入口层原生按常数时间比较凭证、密码不进部署模板"。常见的 AWS 公网入口（例如容器托管服务自带的入口、负载均衡器）一般没有原生的用户名密码认证，需要自写一段入口脚本，那样密码或其哈希就会进入部署模板，与上面的要求冲突。该假设已标注并有回退，所以不阻塞，但这一冲突很可能出现，选型时才发现会浪费一轮。 | 在 Infrastructure Design 开头先核对这一假设；若只能自写入口脚本，把"密码或其哈希会进入模板"作为已知例外和 C7 例外一并交给负责人决定，而不是在实现时才处理。 | New |
| R-08 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/reliability-design.md > 设计决定 > "部署顺序（最小切片先行）"第①步 | 第①步只验证 `/healthz`，但此时公网入口还没有建（第③步才加）。没有写明这一步的 `/healthz` 通过什么途径检查，若依赖平台自带的健康状态，需要写清；若要经公网访问则与第①步的范围冲突。 | 写明第①步用什么途径验证 `/healthz`（例如平台报告的服务健康状态，或平台提供的容器内检查），保持与第③步的入口认证验证区分。 | New |

> R-01 Reviewer note: security-design 1.1 现在写明平台健康检查是平台到容器的内部检查，不经公网入口，公网 `/healthz` 仍要认证；所选服务做不到时必须回来问人，不默认放开。reliability-design 的"健康检查与入口认证"和"验证时怎么带凭证"两行与之一致，矛盾已消除。

> R-02 Reviewer note: security-design 1.1 新增"机制假设 [assumption]"行，说明三项能力未核实，要在 Infrastructure Design 选服务时逐条核对，做不到则回来问人。假设已显式标注并有回退路径。

> R-03 Reviewer note: security-design 第 3 节的检查方法已覆盖密码值（仓库、镜像、堆栈输出、日志、模板，且访问记录不记 `Authorization`）；traceability.json 的 NFR1.2、NFR1.6 目标已同步。

> R-04 Reviewer note: traceability.json 的 NFR4.5 目标写明了条件：密码存放处能否彻底删除要选定服务后才知道，不能则列为例外。

> R-05 Reviewer note: observability-design 的示例中 `line` 不带结尾换行，由 `print` 补换行，不再多出空行。

> R-06 Reviewer note: observability-design 现在写"后端 190 个加网页 14 个，共 204 个"，与团队做法的 190 一致。

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability | 未运行；按交接说明，负责方已运行，结果为通过、无缺口 | 我读了 traceability.json：27 个上游 ID 全部在 coverage 中有 `OK` 行且有目标，与上述说明一致 |

### Summary

上一轮的一项 Critical、两项 Major 和三项 Minor 都已修复，入口认证与健康检查不再矛盾，新增密码也纳入了检查和追踪。剩下两项 Minor 不阻塞，可在 Infrastructure Design 里处理，因此判为 READY。
