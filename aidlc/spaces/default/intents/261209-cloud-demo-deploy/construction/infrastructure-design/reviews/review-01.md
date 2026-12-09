## Review

**Verdict:** NOT-READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T03:18:09Z
**Iteration:** 1
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/cicd-pipeline.md > 阶段与关口，第 5a、5b、5c 步及其下方说明 | 步骤顺序让带 Bedrock 权限的服务在没有任何认证的情况下暴露在公网。5b 打开 Bedrock 权限并要求"发一句话得到 completed"，5c 才加 Cognito 认证。文档只论证了 5a 无费用风险（"Bedrock 权限还没打开"），对 5b 到 5c 之间没有说明。这段时间任何知道地址的人都能调用 `/api/demo/login` 和 `/api/turn`（web/app.js 里的接口）触发 Nova Pro 调用，与 NFR1.1 的入口认证要求相矛盾，也与"没有认证的公网只保留到 5c"的说法不符 | 调整顺序为 5a 切片、认证、再开 Bedrock 权限。或者在 5a 到 5c 期间把 ALB 安全组限制为你自己的出口 IP。同时改写下方说明，把无认证窗口内是否带 Bedrock 权限写清楚 | New |
| R-02 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/cicd-pipeline.md > 阶段与关口，第 3 步（打标签并推送）与第 5a 到 5d 步 | 标签先于部署验证。第 3 步就推送 `v0.2.0`，而后面 5a 到 5d 要用"切片开关"部署三次，5d 还要改一个环境变量再部署，而且自己承认认证规则可能验证不通过需要回头改。任何一次基础设施代码修正都会让已推送的标签不再包含实际部署的内容。这与 NFR5.1（从目标标签的干净检出部署）和第 4 步"在干净检出的标签上合成"相冲突，也违背 team.md"以 git 标签标记已部署的版本"。标签一旦推送，移动或删除它又是对远端的改写 | 把打标签推迟到冒烟检查全部通过之后（第 6 步之后、第 7 步记录之前）。5a 到 5d 在一个明确的提交上部署，并在文档里写出"切片开关"是提交内的 CDK 上下文，而不是未提交的本机改动。若迭代中需要修正，写明用新标签（如 v0.2.1）而不是移动旧标签 | New |
| R-03 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/cicd-pipeline.md > 前提，"Docker 调用"一行；infrastructure-specification.md > 镜像构建 | 在 Windows PowerShell 加 WSL Docker 的环境下，`CDK_DOCKER` 只指向"一个调用 `wsl docker` 的小脚本"不足以让构建可执行。CDK 会把 Windows 路径（如 `D:git_repo...` 的构建上下文、`-f` 的 Dockerfile 路径）作为参数传给 docker 命令，WSL 里的 docker 看不到这些路径，需要转换为 `/mnt/d/...` 或经 `wslpath` 处理。另外 CDK 是直接启动该程序，不经 shell，`.ps1` 脚本不能直接作为可执行文件，必须是 `.cmd` 或 `.bat`。ECR 登录和推送也要在 WSL 里有自己的 docker 凭证。文档没有提到这些，Code Generation 会在第一次构建时才发现 | 在文档里写明包装脚本的形式（`.cmd`）、路径转换办法，以及 ECR 登录由谁、在哪里执行。或者改为在 WSL 里执行整个 CDK 部署。在 Code Generation 的第一个可验证步骤里加一条：本机 `cdk synth` 后单独构建一次镜像并确认 `linux/amd64` | New |
| R-04 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/infrastructure-specification.md > 部署表 出口一行与基础设施服务表 | 费用只有定性描述，没有数量级。没有 NAT 的理由（"每小时计费"）写了，但 ALB 的小时费、Fargate 0.25 vCPU 0.5 GB 的小时费、ALB 和任务公网 IPv4 地址的按小时费用、Express Mode 自带 CloudWatch 告警（`monitoring-design.md` 写"保留其默认"，与 NFR4.3"不建告警"的措辞有出入）都没有估算。你虽然接受了费用无上限，但"演示几天"的固定费用应让你知道 | 加一行粗略的每天固定费用估算（ALB、Fargate、公网 IPv4），标明是估算和价格查询日期。在 `monitoring-design.md` 说明 Express Mode 自带告警属于平台创建、不是堆栈创建，并确认它与 NFR4.3 一致 | New |
| R-05 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/infrastructure-design/infrastructure-specification.md > 入口认证行与已知风险 1 | 风险 1 写得诚实，有 5d 验证和"回来问你"的停止点，这一点成立。但没有提到 Cognito 应用客户端的回调地址：ALB 认证要求客户端登记 `https://<域名>/oauth2/idpresponse`，而该域名由 Express Mode 在服务创建之后才分配。需要说明回调地址如何取得（服务创建后再创建或更新客户端，这也是认证必须在 5a 之后的原因）。另外自有的高优先级规则需要在认证动作之后有转发到任务目标组的动作，文档没写目标组从哪里取得 | 在已知风险 1 补上这两点：回调地址的来源与顺序，以及认证规则的转发目标。把它们列入 5c 的验证项 | New |

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| sensor-traceability（由主流程运行，通过） | PASS | 未重复运行。我核对了 traceability.json 与 NFR 需求文档：所列 NFR 编号都能在 nfr-requirements 里找到，N/A 理由成立 |

### 其他核对结果

- 后端事实一致：`config.py` 默认端口 8000；`run.ps1` 用 `--host 127.0.0.1`，容器里用 `0.0.0.0` 是必要的差异；`/healthz` 返回 `{"status":"ok","rule_version":...}`，与冒烟检查第 1 项相符。
- 与已批准 NFR 设计的一致性：单实例加 `--workers 1`、ALB 空闲 60 秒大于 35 秒、`APP_MODE` 为常量、日志 3 天并随环境删除、健康检查绕过监听规则认证、任务角色两条语句加人接受的跨区域说明，均无矛盾。
- 密码处理（不进仓库、模板、输出、日志，由 `admin-set-user-password` 设置）与 NFR1.6 一致。
- 我没有查询 AWS 文档来独立核实 Express Mode 的细节（例如 ALB 是否在同一 VPC 的多个 Express 服务之间共享，这会影响"删除即清掉 ALB"的说法）。建议在 Code Generation 的验证里一并确认。

### Summary

三个 Major：Bedrock 在认证之前打开、标签先于验证而打、`CDK_DOCKER` 在 Windows 加 WSL 下按所写无法执行。其余覆盖与事实核对基本成立，修正顺序和构建细节后即可放行。
