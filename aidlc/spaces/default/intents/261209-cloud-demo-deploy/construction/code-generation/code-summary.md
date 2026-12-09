# 代码摘要：云端演示

依据：已批准的 `code-generation-plan.md` 与 `unit-test-instructions.md`。10 个步骤、23 个任务全部完成。没有部署，没有推送镜像，没有创建或修改任何云资源。

## 新建与修改的文件

| 文件 | 新建或修改 | 内容 |
|---|---|---|
| `backend/cs_backend/trace_recorder.py` | 修改 | `TraceRecorder.write` 先把回合的一行 JSON 写到标准输出并刷新，再处理 `log_dir is None` 的提前返回；标准输出出错只记异常类型（FR12）。写文件与清理的原有行为不变 |
| `backend/tests/test_trace_stdout.py` | 新建 | 6 个测试 |
| `Dockerfile` | 新建 | `python:3.11.13-slim-bookworm`（`linux/amd64`），可编辑安装后端，复制 `backend/config/`、`web/`、数据包，非 root 用户，`uvicorn ... --host 0.0.0.0 --port 8000 --workers 1` |
| `.dockerignore` | 新建 | 排除 `.git`、`.env`、`backend/logs/`、`aidlc/`、`.kiro/`、`evaluator/`、`infra/`、缓存等 |
| `infra/scripts/wsl_docker.py`、`infra/scripts/wsl-docker.cmd`、`infra/scripts/__init__.py` | 新建 | WSL Docker 包装程序：Windows 路径改写成 `/mnt/<盘符>/...`，标准输入输出与退出码原样传递 |
| `infra/app.py`、`infra/cdk.json`、`infra/cs_demo/__init__.py`、`infra/cs_demo/stack.py` | 新建 | 堆栈 `AutoCsDemoStack`，切片上下文 `slice`（`container`、`auth`、`bedrock`，默认 `container`） |
| `infra/requirements.txt`、`infra/requirements-dev.txt`、`infra/pytest.ini`、`infra/ruff.toml`、`infra/.gitignore` | 新建 | 依赖、测试、ruff 配置；`infra/.gitignore` 忽略 `cdk.out/`、`cdk.context.json` |
| `infra/tests/test_container_files.py`、`test_wsl_docker.py`、`test_stack.py` | 新建 | 评审修改后共 36 个测试 |
| `infra/README.md` | 新建 | 中文部署与删除手册：前提、只读检查、5a 至 5d、设密码命令、九项冒烟检查、打标签、删除与残留检查、费用 |

## 关键实现决定

- 版本：`aws-cdk-lib==2.278.0`、`constructs==10.8.1`、`pytest==8.4.2`、`pytest-cov==7.1.0`，CDK 命令行 `npx aws-cdk@2.1149.0`。
- Express Mode 服务用 L1 构造 `aws_ecs.CfnExpressGatewayService`：0.25 vCPU、0.5 GB，任务数 1 到 1，健康检查 `/healthz`，日志指向堆栈创建的 3 天日志组；属性名已对照安装的包核对。
- Express Mode 基础设施角色附托管策略 `arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices`（已按 AWS 托管策略参考核对）。
- 任务角色只在 `slice=bedrock` 时有两条 `bedrock:InvokeModel` 语句：推理配置文件，以及三个区域的基础模型（带 `bedrock:InferenceProfileArn` 条件），没有 `*`。
- `APP_MODE=demo` 是代码常量，上下文传别的值也不生效（有测试）。
- 认证规则由堆栈自己拥有，挂在 Express Mode 的 HTTPS 监听器上，先 Cognito 认证再转发；Cognito 用户 `demo` 不设密码。
- 任务安全组的入站来源取服务返回的 ALB 安全组，用独立的入站规则资源避免循环依赖。

## 测试结果

| 命令 | 结果 |
|---|---|
| `python -m pytest backend/tests/test_trace_stdout.py -q` | 7 通过（评审修改后，见下面"评审意见的修改"） |
| `pwsh -NoProfile -File backend/scripts/check.ps1` | 211 通过（原 204 加新 7），ruff 与密钥扫描通过 |
| `pwsh -NoProfile -File evaluator/scripts/check.ps1` | 175 通过，与基线一致（评审修改没有碰评测器） |
| `python -m pytest infra/tests -q -c infra/pytest.ini` | 36 通过（评审修改后）；Step 11 后 39 通过；review-02 修改后 42 通过，覆盖率 95.58% |
| infra 覆盖率命令（`--cov-fail-under=80`） | 通过，行覆盖率 95.54%（评审修改后） |
| 后端覆盖率（参考，Build and Test 在完整测试集上正式测量） | 95%，`trace_recorder.py` 93% |
| `npx aws-cdk@2.1149.0 synth -c slice=bedrock` 加虚构的 VPC 与子网上下文 | 成功，模板符合计划 |
| WSL Docker 构建镜像 `auto-cs-demo:local`，以 `APP_MODE=demo` 启动并请求 `/healthz` | `{"status":"ok","rule_version":"CS-DEC-V1"}`，非 root 运行；测试容器已删除，镜像留在 WSL 本地，未推送 |

## 写了但本阶段没有运行的检查

| 检查 | 原因 |
|---|---|
| 九项冒烟检查、5c 的认证保持验证 | 需要真实部署，属于 Deployment Execution |
| CI 里运行测试 | 项目没有 CI，团队做法确认不建；计划里记为缺口 |

## 与计划的不同

- **任务公网 IP**：Express Mode 的网络配置只有子网和安全组，没有"分配公网 IP"的开关。任务放在默认 VPC 的公有子网，是否能拉镜像、通过健康检查，要在部署第 5a 步确认。
- **synth 时有只读的账号查询**：CDK 命令行用本机 `default` 凭证做了只读查询，合成模板里出现了真实账号号；没有写入。VPC 与子网通过上下文传入，没有查询默认 VPC。
- **`wsl-docker.cmd` 是两行**（调用加退出码），计划写的是一行。
- **Dockerfile 的 `FROM --platform=linux/amd64` 触发一条 Docker 警告**，不影响构建；计划的测试要求它，保留。

## 部署后回到本阶段的修复（Step 11）

2026-12-09 第一次真实部署时，第 5b 步登录回调返回 500。原因是 Express Mode 创建的 ALB 安全组只允许出站到它自己和任务的 8000 端口，ALB 访问不到 Cognito 的令牌接口。你选择回到 Code Generation 修代码。

| 文件 | 修改 |
|---|---|
| `infra/cs_demo/stack.py` | `auth`、`bedrock` 切片给 ALB 安全组加一条由堆栈拥有的出站规则：TCP 443 到 `0.0.0.0/0`（访问 Cognito 令牌接口）；`container` 切片不加；入站规则不变 |
| `infra/tests/test_stack.py` | 新增 3 个测试函数（参数化后 6 个用例）：`auth`、`bedrock` 恰好一条这样的规则，`GroupId` 与任务入站规则的来源安全组相同；`container` 没有；三个切片所有安全组说明都是 ASCII |
| `infra/README.md` | 5b 通过条件加"正确密码登录后不出现 500"并说明这条规则的来由；5c 同时确认规则在服务更新后仍在 |

结果：`infra/tests` 42 个通过（首次实现时 39 个，评审修改后加了 ASCII 测试）；覆盖率 95.58%（`stack.py` 95%、`wsl_docker.py` 97%）；ruff 格式与检查通过；本机 `cdk synth -c slice=auth` 成功。规则能否解决 500、能否在服务更新后保留，要在重新部署的 5b、5c 和 5d 之后验证。

安全影响：规则允许 ALB 向任意公网地址的 TCP 443 发起连接。用意是登录回调时访问 Cognito 的令牌和用户信息接口，但规则本身不限制目的地：Cognito 没有固定 IP 段，也没有托管前缀列表，安全组不能按域名放行。入站暴露面不变。这是对已批准的 `security-design.md`、`infrastructure-specification.md` 的补充（两份文档没有写 ALB 出站规则），在本阶段批准时由你确认。

首次评审（review-02）的修改：

| 意见 | 修改 |
|---|---|
| R-07（Critical） | 安全组规则说明改成 ASCII 英文 "HTTPS from the ALB to the Cognito token endpoint during login"（EC2 拒绝非 ASCII 说明，原中文说明会让部署失败）；新增 `test_security_group_descriptions_are_ascii`，三个切片所有安全组和规则的说明都必须是 ASCII |
| R-08 | 出站规则测试改为断言其 `GroupId` 与任务入站规则的 `SourceSecurityGroupId` 完全相同，且引用 `LoadBalancerSecurityGroups` |
| R-09 | README 增加只读检查命令（从 ALB 读出安全组 ID，查出站 443 规则），在 5b、5c 和 5d 之后各做一次；规则丢失时停下，不手工补规则、不继续 5d |
| R-10 | 本节和计划 Step 11、README 的措辞改准：规则放行所有公网 443，Cognito 只是用意 |
| R-11 | `unit-test-instructions.md` 补上新测试；`traceability.json` 加出站规则的映射 |

## 评审意见的修改（你要求修掉 R-01 至 R-06）

| 意见 | 修改 |
|---|---|
| R-01 | `test_trace_stdout.py`：改为经 `/api/turn` 发一个带标记文字 `USER-MSG-MARKER-7f3a` 的真实回合，断言标准输出恰好一行、不含标记、消息和回复正文；另加一个测试，让手机号和 VIN 经 `mask_args` 进入工具调用，断言标准输出里是脱敏后的形式。后端新测试共 7 个 |
| R-02 | `wsl_docker.py` 改用 `wsl --exec docker`，含空格的参数不再被拆开；`key=D:\...` 形式的路径也改写；`login --password-stdin` 仍直接继承标准输入。新增对应测试。README 5a 写明 CDK 经 `CDK_DOCKER` 的登录、推送、`--config` 路径还没验证过，5a 是第一次真正走到，失败就停下回来问你。用新包装程序重新手动构建了一次镜像，成功，未推送 |
| R-03 | README 增加"5a 的额外检查和停下条件"：先确认 `ServiceEndpoint` 是纯主机名；任务卡在拉镜像或 10 分钟内不健康就停下回来问；主机名或回调地址的问题在 5b 就会暴露。堆栈新增 `bare_host()`，用 CloudFormation 内置函数去掉可能的 `https://` 前缀和路径，用于监听规则的主机名条件和 Cognito 回调地址，并加了离线解析的测试 |
| R-04 | `test_stack.py`：扫描整个模板里所有 `AWS::IAM::*` 资源；`container`、`auth` 切片里 IAM 中没有任何 `bedrock:`；`bedrock` 切片里只有任务角色这一个 IAM 资源含 Bedrock 操作，且恰好两条语句 |
| R-05 | `.dockerignore` 增加 `**/.env`、`**/.env.*`；测试改为按整行检查 |
| R-06 | README 的设密码步骤改为 `Read-Host -AsSecureString` 读入，只在当前会话里转成明文并以变量传给命令，命令历史里只留下变量名；用完在 `finally` 里清零并删除变量；说明为什么不用临时文件（会把明文写到磁盘），并给出历史文件位置 `(Get-PSReadLineOption).HistorySavePath` |

修改时还发现 `infra/` 下几个文件的 ruff 格式和导入顺序没有通过检查（之前报告的"通过"不准确），已用 `ruff format`、`ruff check --fix` 修好，相关改动只是格式，行为不变。`infra/app.py` 只因此改了导入顺序。

`bare_host()` 的做法是把端点拼成"端点://端点"后按 `://` 拆分取第 2 段，因为 CloudFormation 不能直接取最后一段；测试离线解析通过，但还没有对真实的端点值跑过，第 5a、5b 步是第一次真实检验。

## 仍待部署时验证的风险

- 已知风险 1：认证规则优先级写成 `1`，是否与 Express Mode 自建规则冲突、主机名条件取值是否是纯主机名、服务更新后是否仍生效，都在第 5c 步验证。
- ALB 出站 443 规则（Step 11）：ALB 安全组由 Express Mode 管理，服务更新时可能收回或重建这条规则，CloudFormation 看不到这种带外变化，重新部署同一切片也不一定补回；Express Mode 如果自己加了相同规则，部署会报重复规则。处理：README 在 5b、5c、5d 之后各做一次只读检查，规则丢失或部署报重复时停下回来问，不手工改安全组。
- 已知风险 2、5：默认 VPC 是否存在、账号里有没有别的 Express Mode 服务，部署前只读检查。

## 环境变化

`aws-cdk-lib`、`constructs`、`pytest-cov` 装进了本机的 Python 环境；pip 同时把 `typing_extensions` 升到 4.16.0，并提示与本项目无关的 `snowflake-cli-labs` 依赖冲突。
