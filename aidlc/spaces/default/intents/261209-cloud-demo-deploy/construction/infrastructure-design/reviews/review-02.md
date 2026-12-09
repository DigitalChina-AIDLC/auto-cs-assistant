## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T03:21:14Z
**Iteration:** 2
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/cicd-pipeline.md > 阶段与关口，第 5a、5b、5c 步及其下方说明 | 步骤顺序让带 Bedrock 权限的服务在没有任何认证的情况下暴露在公网。5b 打开 Bedrock 权限并要求"发一句话得到 completed"，5c 才加 Cognito 认证。文档只论证了 5a 无费用风险（"Bedrock 权限还没打开"），对 5b 到 5c 之间没有说明。这段时间任何知道地址的人都能调用 `/api/demo/login` 和 `/api/turn`（web/app.js 里的接口）触发 Nova Pro 调用，与 NFR1.1 的入口认证要求相矛盾，也与"没有认证的公网只保留到 5c"的说法不符 | 调整顺序为 5a 切片、认证、再开 Bedrock 权限。或者在 5a 到 5c 期间把 ALB 安全组限制为你自己的出口 IP。同时改写下方说明，把无认证窗口内是否带 Bedrock 权限写清楚 | Resolved (reviewer) |
| R-02 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/cicd-pipeline.md > 阶段与关口，第 3 步（打标签并推送）与第 5a 到 5d 步 | 标签先于部署验证。第 3 步就推送 `v0.2.0`，而后面 5a 到 5d 要用"切片开关"部署三次，5d 还要改一个环境变量再部署，而且自己承认认证规则可能验证不通过需要回头改。任何一次基础设施代码修正都会让已推送的标签不再包含实际部署的内容。这与 NFR5.1（从目标标签的干净检出部署）和第 4 步"在干净检出的标签上合成"相冲突，也违背 team.md"以 git 标签标记已部署的版本"。标签一旦推送，移动或删除它又是对远端的改写 | 把打标签推迟到冒烟检查全部通过之后（第 6 步之后、第 7 步记录之前）。5a 到 5d 在一个明确的提交上部署，并在文档里写出"切片开关"是提交内的 CDK 上下文，而不是未提交的本机改动。若迭代中需要修正，写明用新标签（如 v0.2.1）而不是移动旧标签 | Resolved (reviewer) |
| R-03 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/cicd-pipeline.md > 前提，"Docker 调用"一行；infrastructure-specification.md > 镜像构建 | 在 Windows PowerShell 加 WSL Docker 的环境下，`CDK_DOCKER` 只指向"一个调用 `wsl docker` 的小脚本"不足以让构建可执行。CDK 会把 Windows 路径（如 `D:git_repo...` 的构建上下文、`-f` 的 Dockerfile 路径）作为参数传给 docker 命令，WSL 里的 docker 看不到这些路径，需要转换为 `/mnt/d/...` 或经 `wslpath` 处理。另外 CDK 是直接启动该程序，不经 shell，`.ps1` 脚本不能直接作为可执行文件，必须是 `.cmd` 或 `.bat`。ECR 登录和推送也要在 WSL 里有自己的 docker 凭证。文档没有提到这些，Code Generation 会在第一次构建时才发现 | 在文档里写明包装脚本的形式（`.cmd`）、路径转换办法，以及 ECR 登录由谁、在哪里执行。或者改为在 WSL 里执行整个 CDK 部署。在 Code Generation 的第一个可验证步骤里加一条：本机 `cdk synth` 后单独构建一次镜像并确认 `linux/amd64` | Resolved (reviewer) |
| R-04 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/infrastructure-specification.md > 部署表 出口一行与基础设施服务表 | 费用只有定性描述，没有数量级。没有 NAT 的理由（"每小时计费"）写了，但 ALB 的小时费、Fargate 0.25 vCPU 0.5 GB 的小时费、ALB 和任务公网 IPv4 地址的按小时费用、Express Mode 自带 CloudWatch 告警（`monitoring-design.md` 写"保留其默认"，与 NFR4.3"不建告警"的措辞有出入）都没有估算。你虽然接受了费用无上限，但"演示几天"的固定费用应让你知道 | 加一行粗略的每天固定费用估算（ALB、Fargate、公网 IPv4），标明是估算和价格查询日期。在 `monitoring-design.md` 说明 Express Mode 自带告警属于平台创建、不是堆栈创建，并确认它与 NFR4.3 一致 | Resolved (reviewer) |
| R-05 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/infrastructure-specification.md > 入口认证行与已知风险 1 | 风险 1 写得诚实，有 5d 验证和"回来问你"的停止点，这一点成立。但没有提到 Cognito 应用客户端的回调地址：ALB 认证要求客户端登记 `https://<域名>/oauth2/idpresponse`，而该域名由 Express Mode 在服务创建之后才分配。需要说明回调地址如何取得（服务创建后再创建或更新客户端，这也是认证必须在 5a 之后的原因）。另外自有的高优先级规则需要在认证动作之后有转发到任务目标组的动作，文档没写目标组从哪里取得 | 在已知风险 1 补上这两点：回调地址的来源与顺序，以及认证规则的转发目标。把它们列入 5c 的验证项 | Resolved (reviewer) |
| R-06 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/cicd-pipeline.md > 阶段与关口，第 5d 步的通过条件；冒烟检查第 3 项 | 5d 的通过条件是"得到 `status` 为 `completed` 的回复"，冒烟第 3 项也是 `completed`。但模型调用失败时，`backend/cs_backend/model_adapter.py` 把错误降级为 `MODEL_ERROR`、`MODEL_TIMEOUT` 或 `MODEL_PARSE_ERROR` 的抽取结果，`orchestrator.py` 仍可能以 `Status.COMPLETED` 收尾，例如走追问或红线分支。所以 Bedrock 权限写错、区域错、模型 ID 错时，这条关口照样通过。第 5d 步就是为了验证 Bedrock 权限，这个关口却验证不到它。 | 把 5d 和冒烟第 3 项的通过条件改成：回合的 `result_code` 为 `OK`，且该回合日志里没有 `model extract failed` 或 `model compose failed` 的警告；选一句会进入模型抽取分支的话（不是红线话术）作为检查用语。 | New |
| R-07 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/cicd-pipeline.md > 第 5c 步 | 5c 用"改日志级别"触发服务更新。`config.py` 确实支持 `LOG_LEVEL`，但 `infrastructure-specification.md` 的环境变量清单没有列它，规格里"APP_MODE 写成常量、没有覆盖途径"也没说明其余变量能否由开关改动。 | 在规格的环境变量清单里加上 `LOG_LEVEL`（默认 `INFO`），并说明 5c 的触发方式（把它改成 `DEBUG` 再部署），5c 之后恢复。 | New |

> R-01 Reviewer note: `cicd-pipeline.md` 的阶段表已改为 5a 只有容器、5b 加 Cognito 认证、5c 验证认证在服务更新后仍在、5d 才开 Bedrock 权限。"与团队做法里切片顺序的差别"一节说明了偏离原因和 5a 到 5b 之间的无认证窗口。我核对了 `model_adapter.py`：模型调用失败被 `except Exception` 捕获并降级，所以 5a 阶段没有 Bedrock 权限时不会产生模型费用，文档的说法成立。

> R-02 Reviewer note: 新增"版本与标签"一节：只从干净、已提交的树部署，冒烟检查通过后才打标签并推送，标签打在第 3 步记下的提交上；标签步骤移到第 7 步，在第 6 步冒烟检查之后。

> R-03 Reviewer note: 新增"在 Windows 上用 WSL 的 Docker"一节：`.cmd` 包装程序调用 Python 脚本，改写 `X:` 路径为 `/mnt/x/`，转发标准输入、输出、错误和退出码，ECR 登录令牌经标准输入进入 WSL 的 docker；指定 `linux/amd64`；列为已知风险 4，Code Generation 先验证，备选方案要回来问人。设计层面已可实现，剩余不确定性由先验证的关口承担。

> R-04 Reviewer note: `infrastructure-specification.md` 有标注 `[assumption]` 的费用表。我按公开价格复算：ALB 约 0.54 美元每天，Fargate 约 0.30 美元每天，3 个公网 IPv4 约 0.36 美元每天，合计约 1.2 至 1.3 美元每天、每月约 38 至 40 美元，与文档一致。`monitoring-design.md` 已说明 Express Mode 的部署失败告警不是费用告警。

> R-05 Reviewer note: 已知风险 1 写明了监听器 ARN、目标组 ARN 的取值来源，以及回调地址 `https://<域名>/oauth2/idpresponse` 和"应用客户端在服务之后创建"；新增已知风险 5 覆盖共享 ALB。

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability | 未运行；按任务说明，主导者已运行并通过 | 采用主导者的结果 |

### Summary

上一轮的三个 Major 和两个 Minor 都已在文档里修好，并有可追溯的依据。新发现一个 Major：5d 和冒烟第 3 项只看 `status`，而后端会把模型错误降级成仍然 `completed` 的回合，所以 Bedrock 权限错了关口也过得去。一个 Major 在容许范围内（不超过 2 个），所以判定 READY；该关口应在交付前改成检查 `result_code` 和日志。
