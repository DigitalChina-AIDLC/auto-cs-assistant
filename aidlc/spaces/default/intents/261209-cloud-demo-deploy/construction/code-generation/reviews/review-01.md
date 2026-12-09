## Review

**Verdict:** READY
**Reviewer:** aidlc-architecture-reviewer-agent
**Date:** 2026-12-09T03:45:31Z
**Iteration:** 1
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

### Validation Tool Results

| Tool | Result | Interpretation |
|---|---|---|
| `python -m pytest backend/tests/test_trace_stdout.py -q` | 6 passed | 与开发者报告一致；但其中第 6 个测试的标记断言恒真（见第一条 Major） |
| `python -m pytest infra/tests -q -c infra/pytest.ini` | 28 passed | 与报告一致；5 个容器文件、7 个包装程序、16 个堆栈断言（含参数化），数量比计划的"约 22"多，没有偏离 |
| `python -m pytest infra/tests -q -c infra/pytest.ini --cov=infra/cs_demo --cov=infra/scripts --cov-report=term-missing --cov-fail-under=80` | 28 passed；总覆盖率 95.15%，达到 80% 下限 | 未覆盖行：`stack.py` 154、156-158（没有预置 VPC 上下文时的默认 VPC 查找分支）、`wsl_docker.py` 46（`__main__` 入口） |
| `git status` 与 `git diff -- backend/cs_backend/trace_recorder.py` | 后端源码只改了 `trace_recorder.py`，其余是新增文件与 `aidlc/` 记录 | C7 满足：差异只有 `import sys`、先写标准输出的 try 块和复用同一行 JSON；写文件、七天清理、文件写入出错的处理一字未改 |
| 对照检查（无命令） | 栈代码与计划逐项一致 | `APP_MODE` 是常量 `demo`；任务角色只有两条 `bedrock:InvokeModel` 语句且只在 `bedrock` 切片，无 `*`；日志组 3 天、`DESTROY`；`min=max=1`；`--workers 1 --host 0.0.0.0 --port 8000`；输出只有服务地址、日志组名、用户池 ID；没有预算、告警、WAF、NAT 资源。`infra/cdk.out` 里的暂存资产没有 `aidlc/`、`.git`、`infra/`，说明 `.dockerignore` 被 CDK 采用 |
| `aidlc engine sensor-traceability` | 未重跑（指挥者已运行，通过） | 我另外核对了 `traceability.json` 里所有目标文件都存在 |

### Summary

没有找到会导致部署时违反硬约束（只开演示模式、Bedrock 只限 `us.amazon.nova-pro-v1:0`）或需要重做设计的缺陷；FR12 的实现与 NFR 设计一致，C7 的"只改 `trace_recorder.py`"成立，三条批准的测试命令都实际通过。两个 Major 是一个恒真的测试（与计划和测试说明承诺的不符）和总结没有说明包装程序在 CDK 实际路径上的验证缺口，二者都可在不改设计的情况下补上；认证规则优先级、主机名取值和公网 IP 三处未验证的部分，总结已如实说明，只需把判断依据写进 README。
