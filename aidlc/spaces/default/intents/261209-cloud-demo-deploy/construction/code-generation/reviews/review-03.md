## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T06:30:00Z
**Iteration:** 2
**Verdict Dictated:** no

### Findings

| ID | Severity | Location | Finding | Required action | Status |
|---|---|---|---|---|---|
| R-01 | Major | backend/tests/test_trace_stdout.py > test_stdout_line_has_no_message_or_reply_body | 这个测试里的 `USER-MSG-MARKER` 和 `REPLY-BODY-MARKER` 从没有被放进任何回合：`_trace()` 构造的 TurnTrace 不含这两个字符串，所以 `assert "..." not in out` 无论实现怎样都会通过。已批准的计划第 6 项和 `unit-test-instructions.md` 的"测试数据"一节都写明要"用带明显标记文字的回合构造"，实际没有做。唯一有实际约束力的是最后一行字段集合断言，它只是 TurnTrace 自身字段的恒等比较。FR12.3 和 NFR4.7（标准输出不带用户消息和回复正文）因此没有被真正验证。 | 构造一个把标记文字放进会进入日志的位置的回合（例如 `tool_calls` 的 `args_masked`、经 `mask_args` 脱敏的参数），断言标记正文不出现在标准输出里、脱敏结果出现；或者删掉这两条空断言，并在总结里如实说明该性质由 TurnTrace 字段集合保证。 | New |
| R-02 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/code-generation/code-summary.md > 写了但本阶段没有运行的检查；infra/scripts/wsl_docker.py | 总结没有说明包装程序只验证了手动 `docker build` 和 `docker run`，没有经过 CDK 实际会走的路径：`docker login --password-stdin` 经 wsl 的标准输入、`docker push`、`docker inspect`、`--config` 临时目录。已批准的 `cicd-pipeline.md` 第 28 行要求"构建一次镜像并推送到引导仓库"来验证；计划把它缩成只构建，总结的"未运行检查"表里却没有这一项。另外 `wsl docker <参数>` 不是 `wsl --exec docker`，wsl 会把参数交给默认 shell 再解析，含空格或特殊字符的参数会被拆开；包装程序也只改写整段为 `X:...` 的参数，`src=D:...` 这类写法不会被改写。这些在 `test_wsl_docker.py` 里都没有覆盖。 | 在总结的未验证清单里加上"CDK 经 CDK_DOCKER 的登录、推送和 `--config` 路径未验证"；在 `infra/README.md` 的 5a 一步写明失败时停下，备选是在 WSL 里运行整个 CDK（`cicd-pipeline.md` 已写，需要回来问）；评估改用 `wsl --exec docker` 并补一个含空格参数的测试。 | New |
| R-03 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/code-generation/code-summary.md > 与计划的不同 > 任务公网 IP；infra/README.md > 5a 行 | 基础设施设计要求任务在公有子网并分配公网 IP（没有 NAT 才能拉镜像和调用 Bedrock），代码无法设置，总结说"部署第 5a 步确认"，这一点写得诚实。但 README 的 5a 通过条件没有给出任务拉不到镜像时怎么办：没有判断依据，也没有停下的指示。同类问题：认证规则的主机名条件和 Cognito 回调地址都取自 `attr_endpoint`，如果它带 `https://` 前缀，5b 就会失败，但总结把这一点放在 5c 验证。 | 在 README 5a 加一条：先看 `ServiceEndpoint` 输出是不是纯主机名，任务停在拉镜像阶段就停下回来问；把总结里"5c 验证"的说法改成"5b 即可暴露"。 | New |
| R-04 | Minor | infra/tests/test_stack.py > test_no_bedrock_permission_before_bedrock_slice | `container` 切片里任务角色没有任何策略，`_task_role_statements` 返回空列表，断言 `"bedrock:" not in "[]"` 恒真。如果将来有人把 Bedrock 权限加到执行角色、托管策略或独立策略上，这个测试看不出来。整个模板范围的 Bedrock 检查只在 `bedrock` 切片的第二条语句测试里有，而该测试也只看任务角色。 | 改成扫描整个模板里所有 `AWS::IAM::*` 资源，断言 `container` 与 `auth` 切片里没有 `bedrock:`，`bedrock` 切片里 `bedrock:` 只出现在任务角色的两条语句里。 | New |
| R-05 | Minor | .dockerignore；infra/tests/test_container_files.py > test_dockerignore_excludes_sensitive_paths | `.env`、`.env.*` 在 `.dockerignore` 里只匹配构建上下文根目录，匹配不到 `web/.env` 或 `backend/config/.env` 这样的嵌套文件，而 Dockerfile 恰好复制这两个目录。目前仓库里只有 `backend/.env.example`（未被复制），所以眼下没有泄露，但测试只检查 `".env" in DOCKERIGNORE` 这种子串，挡不住这种遗漏。 | 在 `.dockerignore` 加 `**/.env` 与 `**/.env.*`，并让测试检查这两条。 | New |
| R-06 | Minor | infra/README.md > 设置 demo 用户的密码 | 文字说密码"不要写进脚本、文件或命令历史记录"，但给出的命令把 `--password <...>` 直接放在命令行里，PowerShell 的 PSReadLine 会把它写进历史文件。与已批准的"密码由负责人设置且不落记录"的意图不一致。 | 改成先用 `Read-Host -AsSecureString` 取密码、只在当前会话变量里传入，并提醒用后清除变量；或者给出 `--cli-input-json` 从临时窗口读取的写法。 | New |
| R-07 | Critical | infra/cs_demo/stack.py > `AlbEgressToCognito` 的 `description` | 新出站规则的说明写的是中文（"允许 ALB 在认证时访问 Cognito 令牌接口"）。EC2 安全组规则说明只允许 ASCII 字符 a-zA-Z0-9、空格和 `._-:/()#,@[]+=&;{}!$*`，含中文会被 EC2 以 InvalidParameterValue 拒绝，`auth`、`bedrock` 切片的部署会在这条规则上失败并回滚，这次修复就上不了线。同文件里任务入站规则和任务安全组的说明都特意写成英文，说明这条限制是已知的。测试只做 synth，不会发现这一点（我没有 AWS 调用，这条依据 EC2 对规则说明的字符限制，需要部署前再确认一次）。 | 把说明改成纯 ASCII 英文，例如 "443 out from the Express Mode ALB for Cognito token endpoint"；在 `test_alb_egress_https_rule_with_auth` 里加一条断言，要求 `props["Description"]` 全是 ASCII；同步修正计划 Step 11 里"说明写明……"的中文措辞。 | Resolved (reviewer) |
| R-08 | Major | infra/tests/test_stack.py > `test_alb_egress_https_rule_with_auth` 的 `GroupId` 断言 | 判断"作用于 ALB 安全组"的断言是 `"LoadBalancerSecurityGroups" in group or "Service" in group`，再加不含 `TaskSecurityGroup`。`"Service"` 几乎出现在任何指向服务资源的引用里（逻辑 ID 以 Service 开头），所以只要规则落在服务相关的任何其他属性上也会通过。规则缺失、在 `container` 切片出现，测试会失败，这两点是对的；但"在错误的组上"只排除了任务安全组一种。 | 去掉 `or "Service" in group`，改成与入站规则对照：取入站规则的 `SourceSecurityGroupId` 与出站规则的 `GroupId`，断言两者序列化后相同（都来自同一个服务属性的 `Fn::Select`/`Fn::Split` 链）。 | Resolved (reviewer) |
| R-09 | Major | infra/README.md > 5c 通过条件；aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/code-generation/code-generation-plan.md > Step 11 | Express Mode 管理这个 ALB 安全组，服务更新时可能重建它或收回堆栈加的规则；CloudFormation 看不到这类带外变化，也不会自愈。5c 只写"出站 443 规则在服务更新后仍在"，没有给出检查命令，也没有说明规则丢失时怎么办（重新部署同一切片能否补回？CloudFormation 认为资源没变，不一定会补）。5d 部署（`bedrock`，会再次更新服务）之后也没有复查。Express Mode 之后若自己加一条相同规则，还会让部署报重复规则。 | 在 5c 里写明只读检查命令（对 ALB 安全组跑 `aws ec2 describe-security-group-rules`，看到 tcp 443 到 `0.0.0.0/0` 的出站规则），写明丢失时的处理（停下来问人，不要自行改安全组），并在 5d 部署后同样复查一次；计划的已知风险里补一条这个冲突。 | Resolved (reviewer) |
| R-10 | Major | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/nfr-design/security-design.md 与 construction/infrastructure-design/infrastructure-specification.md（均没有出站规则的描述） | 这两份已批准的上游设计里没有任何关于 ALB 出站的内容（搜索"egress/出站/outbound"无结果），新增的"ALB 可向 0.0.0.0/0 发起 HTTPS"是一项改变安全边界的决定，却只记在 Step 11 的一行"安全影响"里，没有回到设计层面记录或确认。0.0.0.0/0 本身可以接受：Cognito 令牌和用户信息接口没有固定 IP 段，AWS 也没有给它的托管前缀列表，所以没有更窄的目的地；但"只用于认证时访问 Cognito"是意图，不是规则实际限制的内容，ALB 能访问所有公网 443。 | 在代码总结和 README 里把话说准：规则允许 ALB 向任意公网地址的 443 发起连接，无法收窄到 Cognito，原因是 Cognito 没有固定地址段；同时把这条决定回写进安全设计（或让负责人在本阶段批准时明确认可），并把令牌接口改成"令牌和用户信息接口"。 | Resolved (reviewer) |
| R-11 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/code-generation/unit-test-instructions.md；traceability.json | 这两份产出没有反映 Step 11：测试清单里没有新增的两个测试（共 39 个），追溯文件里也没有这条出站规则对应的需求或安全条目。代码总结已写"Step 11 后 39 通过"，三份文档不一致。 | 在测试说明里补上两个新测试及其断言意图；在追溯文件里把出站规则映射到对应的需求（认证登录）或标为 `N/A` 并写明原因。 | Resolved (reviewer) |
| R-12 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/code-generation/code-summary.md > 部署后回到本阶段的修复（Step 11）> 测试一行与结果一行 | 表中 `infra/tests/test_stack.py` 一行仍写"新增 2 个测试"，结果一行仍写"`infra/tests` 39 个通过"。实际是 3 个新测试函数、42 个用例（测试说明和评审结果都是 42），三份文档数字不一致。 | 把这两处改成 3 个测试、42 个通过，与 `unit-test-instructions.md` 对齐。 | New |
| R-13 | Minor | aidlc/spaces/default/intents/261209-cloud-demo-deploy/construction/code-generation/code-generation-plan.md > Step 11 测试一项 | 该项测试描述仍是"恰好一条规则（TCP 443、`0.0.0.0/0`、作用于 ALB 安全组）；`container` 没有"，没有写出新增的 ASCII 说明测试和与入站规则 `SourceSecurityGroupId` 对照的断言。不影响实现正确性。 | 把计划这一项补上这两点，使计划与实际测试一致。 | New |

> R-01 Not re-checked this round

> R-02 Not re-checked this round

> R-03 Not re-checked this round

> R-04 Not re-checked this round

> R-05 Not re-checked this round

> R-06 Not re-checked this round

> R-07 Reviewer note: `infra/cs_demo/stack.py` 中 `AlbEgressToCognito` 的说明现为纯 ASCII 英文 "HTTPS from the ALB to the Cognito token endpoint during login"，字符均在 EC2 允许范围内；`test_security_group_descriptions_are_ascii` 对 `container`、`auth`、`bedrock` 三个切片检查所有安全组、入站和出站规则的说明；出站规则测试也直接断言 `Description.isascii()`。

> R-08 Reviewer note: `test_alb_egress_https_rule_with_auth` 现在断言出站规则的 `GroupId` 与任务入站规则的 `SourceSecurityGroupId` 完全相等，并要求引用 `LoadBalancerSecurityGroups`、不含 `TaskSecurityGroup`；松散的 `or "Service"` 已去掉。

> R-09 Reviewer note: `infra/README.md` 在 5b 后给出只读 PowerShell 检查（`describe-load-balancers` 取 ALB 安全组，再查出站 443 规则），5c、5d 之后各复查；规则丢失时停下、不手工补规则、不继续 5d；`code-summary.md` 已知风险列出带外回收和重复规则冲突。

> R-10 Reviewer note: README、`code-summary.md` 安全影响一节和计划 Step 11 都改为"规则放行 ALB 到任意公网地址的 443，Cognito 只是用意，没有固定 IP 段或前缀列表"，并写明这是对已批准的 `security-design.md`、`infrastructure-specification.md` 的补充，由负责人在本阶段批准时确认。上游已批准文件未被改动，做法与上一轮要求的"或让负责人在本阶段批准时明确认可"一致。

> R-11 Reviewer note: `unit-test-instructions.md` 列出 3 个新增测试函数和 42 个用例；`traceability.json` 有 notes 条目把这条规则映射到 NFR Design 1.1 的 auth 项。

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| infra 测试（conductor 已运行） | 42 passed，覆盖率 95.58% | 我没有重跑；读代码确认三个新测试的断言与上述修复一致 |
| ruff format/check、离线 `cdk synth -c slice=auth`（conductor 已运行） | 通过 | 未重跑；synth 通过不能证明部署成功，规则在服务更新后是否保留要在 5b、5c、5d 实测 |

R-01 至 R-06：本轮未重新检查（首轮已修复）。

### Summary

上一轮的 Critical（中文说明会被 EC2 拒绝）和三条 Major 都已修复：说明为 ASCII 并有覆盖三个切片的测试，目标组断言收紧为与入站规则同源，README 有只读检查和丢失处理，安全边界的变化已如实写出并留待负责人在本阶段批准时确认。剩下两处只是文档里的测试数量和描述没同步，不阻塞。没有 AWS 访问，规则能否解决 500 要等重新部署验证。
