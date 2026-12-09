# 代码生成计划：云端演示

## Summary

- Builds: 后端回合记录同时写标准输出（FR12）、容器镜像（Dockerfile）、CDK（Python）基础设施栈（Express Mode、Cognito 登录、任务角色、日志组）、WSL Docker 包装程序、部署与删除文档
- Touches: `backend/cs_backend/trace_recorder.py`、`backend/tests/test_trace_stdout.py`（新）、`Dockerfile`、`.dockerignore`、`infra/`（新目录）
- Tests: 后端新增 6 个单元测试；`infra/` 新增约 22 个 CDK 断言与包装程序单元测试；原有 204 个后端与网页测试、175 个评测器测试保持通过
- Fix: Step 11 给 ALB 安全组加出站 HTTPS 443（部署第 5b 步发现登录回调 500），加对应测试，其余已完成的步骤不重做

依据：`inception/requirements-analysis/requirements.md`（FR1 至 FR12、NFR1 至 NFR6、C1 至 C7）；`construction/nfr-requirements/`、`construction/nfr-design/`、`construction/infrastructure-design/`（均已批准，含你在 Infrastructure Design 批准时要求的 R-06、R-07 修改）；团队做法 `aidlc/spaces/default/memory/team.md`（test-after、`infra/` 与根目录 Dockerfile、ruff、中文注释）；人定约束 `project.md`（只开演示模式；Bedrock 只限这一个模型）。

这个计划没有拆分单元，按一次实现完成。不部署、不调用任何会创建或修改云资源的命令：部署是第 9 阶段 Deployment Execution 的事。本阶段只运行本机测试和 `cdk synth`（只在本机生成模板，不连 AWS 写入）。

## 测试方式（来自 Testing Contract）

test-after：每一层先实现，再写这一层的测试并运行。运行测试的命令在 `unit-test-instructions.md`。

## 步骤

### Step 1：确认测试运行环境（FR12、C6）

- [x] 确认后端现有命令可运行：`pwsh -NoProfile -File backend/scripts/check.ps1`（ruff format 检查、ruff lint、密钥扫描、pytest），记下通过的测试数作为基线。
- [x] 确认评测器命令可运行：`pwsh -NoProfile -File evaluator/scripts/check.ps1`，记下基线。
- 对应：FR12 的验收第三条（原有测试全部通过）。

### Step 2：后端回合记录同时写到标准输出——实现（FR12、FR12.1 至 FR12.3、NFR4.6、NFR4.7）

- [x] 修改 `backend/cs_backend/trace_recorder.py` 的 `TraceRecorder.write`：
  - 先用 `trace.model_dump_json()`（不带结尾换行）生成一行，写到标准输出并立即刷新；这一步在 `log_dir is None` 的提前返回之前，所以日志目录没配置时标准输出仍有这一行。
  - 写标准输出出错（例如标准输出已关闭）时捕获 `OSError` / `ValueError`，用 `logger.error` 只记录异常类型，不影响回合、不影响写文件。
  - 写文件、七天清理、文件写入失败只记错误类型等现有行为一字不改。
- [x] 不改 `TurnTrace` 的字段，不改任何回合结果、接口响应或规则判定（FR12.3、C7）。
- 这是 C7 允许的例外（b），后端唯一的代码改动。

### Step 3：后端回合记录——写测试并运行（FR12）

- [x] 新建 `backend/tests/test_trace_stdout.py`，6 个测试：
  1. 正常回合：标准输出恰好一行 JSON，`trace_id` 与传入的 trace 一致。
  2. 标准输出那一行与写入 `turns-YYYYMMDD.jsonl` 的那一行内容完全相同（去掉文件行结尾换行后比较）。
  3. `log_dir` 为 `None`：标准输出仍有这一行，不写任何文件。
  4. 日志目录不可写（文件写入抛 `OSError`）：标准输出仍有这一行，回合不抛异常。
  5. 标准输出写入失败：不抛异常，文件仍照常写入，错误日志只含异常类型。
  6. 标准输出的那一行不含用户消息正文和回复正文（用带明显标记文字的回合构造，断言标记不出现）。
- [x] 运行 `unit-test-instructions.md` 里的后端单测命令，再运行完整的 `backend/scripts/check.ps1`，确认原有测试全部通过。

### Step 4：容器镜像——实现（FR1、FR1.1 至 FR1.3、NFR1.5、NFR1.6、NFR5.2、NFR2.1）

- [x] 仓库根目录新建 `Dockerfile`：
  - 基础镜像 `python:3.11-slim`（写明具体补丁版本的标签，不用 `latest`），平台 `linux/amd64`。
  - 按 `backend/pyproject.toml` 安装后端（精确锁定的依赖，不装 `dev` 额外依赖）。
  - 复制 `backend/cs_backend/`、`backend/config/`、`web/`、数据包 `汽车行业智能客服系统/汽车行业智能客服系统资料包/`，路径与后端 `config.py` 的默认值一致，因而不用另设 `DATA_PACK_DIR`。
  - 以非 root 用户运行；工作目录可写，供 `backend/logs/` 使用。
  - 启动命令固定：`uvicorn cs_backend.app:create_app --factory --host 0.0.0.0 --port 8000 --workers 1 --app-dir backend`；只暴露 8000 端口。
  - 镜像自带健康检查不加（由 ALB 的目标组健康检查负责）。
- [x] 仓库根目录新建 `.dockerignore`：排除 `.git`、`.env`、`.env.*`、`backend/logs/`、`aidlc/`、`.kiro/`、`evaluator/`、`infra/`、`**/__pycache__`、`**/.ruff_cache`、`**/.pytest_cache`、`*.egg-info`、`cdk.out/`。

### Step 5：容器镜像——写测试并运行（FR1）

- [x] `infra/tests/test_container_files.py`，5 个测试（读取文件内容做断言，不需要 Docker）：
  1. Dockerfile 的启动命令含 `--host 0.0.0.0`、`--port 8000`、`--workers 1`。
  2. Dockerfile 不设置 `APP_MODE`（由部署配置设置），也没有任何 `AKIA` 开头的字符串或 `ENV` 形式的密钥。
  3. Dockerfile 复制了 `backend/config/`、`web/` 和数据包目录。
  4. `.dockerignore` 排除了 `.env`、`.git`、`backend/logs/`、`aidlc/`。
  5. 基础镜像标签不是 `latest`，且指定了 `linux/amd64`。
- [x] 运行 `unit-test-instructions.md` 里的 infra 单测命令。真正构建镜像要用 WSL 的 Docker，在 Step 9 单独验证。

### Step 6：WSL Docker 包装程序——实现（infrastructure-specification.md 已知风险 4、cicd-pipeline.md "在 Windows 上用 WSL 的 Docker"）

- [x] `infra/scripts/wsl_docker.py`：
  - 把参数里形如 `X:\...` 或 `X:/...` 的 Windows 绝对路径改写成 `/mnt/x/...`（盘符转小写，反斜杠转斜杠）；其他参数原样保留。
  - 执行 `wsl docker <改写后的参数>`，标准输入、标准输出、标准错误直接继承（因而 `docker login --password-stdin` 的令牌经标准输入传入，不落盘、不进命令行参数），返回同一个退出码。
  - 找不到 `wsl` 时给出一行中文错误并以非零退出码结束。
- [x] `infra/scripts/wsl-docker.cmd`：一行调用 `python "%~dp0wsl_docker.py" %*`，并原样返回退出码。

### Step 7：WSL Docker 包装程序——写测试并运行

- [x] `infra/tests/test_wsl_docker.py`，6 个测试（不真正调用 WSL，用替身捕获要执行的命令）：
  1. `D:\git_repo\auto-cs-assistant` 改写成 `/mnt/d/git_repo/auto-cs-assistant`。
  2. `-f D:\x\Dockerfile` 只改写路径那一个参数。
  3. 不是路径的参数（`build`、`--platform`、`linux/amd64`、镜像标签）原样保留。
  4. 已经是 `/mnt/...` 或相对路径的参数不变。
  5. 被调用命令的退出码原样返回。
  6. 找不到 `wsl` 时退出码非零，错误信息是中文一行。
- [x] 运行 infra 单测命令。

### Step 8：CDK 基础设施栈——实现（FR2、FR3、FR3.1 至 FR3.3、FR4、FR5、FR6、FR7、FR10、FR11、NFR1.4、NFR1.7、NFR2.1 至 NFR2.3、NFR3.2 至 NFR3.4、NFR4.3、NFR4.5、NFR4.6）

- [x] `infra/requirements.txt`：`aws-cdk-lib==2.278.0`（已查到这一版带 `aws_ecs.CfnExpressGatewayService`）、与之匹配的 `constructs` 精确版本；`infra/requirements-dev.txt`：`pytest==8.4.2`、`pytest-cov` 精确版本。CDK 命令行通过 `npx aws-cdk@<与 aws-cdk-lib 兼容的精确版本>` 运行，版本写在 `infra/README.md` 和 `infra/cdk.json` 旁的说明里。
- [x] `infra/cdk.json`、`infra/app.py`：一个应用、一个堆栈 `AutoCsDemoStack`，环境固定为账号由部署凭证决定、区域 `us-east-1`；应用级加标签 `Project=auto-cs-demo`、`Environment=cloud-demo`。
- [x] `infra/cs_demo/stack.py`，切片开关为 CDK 上下文 `slice`，取值只有 `container`、`auth`、`bedrock`（写在 `cdk.json` 里，部署时用 `-c slice=...` 指定；不是本机未提交的改动），按 cicd-pipeline.md 的 5a、5b、5d 递进：
  - **镜像资产**：`DockerImageAsset` 指向仓库根目录与根目录 `Dockerfile`，平台 `linux/amd64`。
  - **日志组**：显式创建，保留 3 天（`RetentionDays.THREE_DAYS`），删除策略 `DESTROY`。
  - **任务执行角色**：ECS 任务主体可扮演；只授予拉取本资产镜像、写本日志组的权限。
  - **任务角色**：ECS 任务主体可扮演。`slice` 为 `bedrock` 时才加两条语句：`bedrock:InvokeModel` 于 `arn:aws:bedrock:us-east-1:<账号>:inference-profile/us.amazon.nova-pro-v1:0`；`bedrock:InvokeModel` 于 us-east-1、us-west-2、us-east-2 三个区域的 `foundation-model/amazon.nova-pro-v1:0`，条件 `bedrock:InferenceProfileArn` 等于前述配置文件 ARN。没有 `*` 资源，没有其他权限。
  - **Express Mode 基础设施角色**：ECS 服务主体可扮演，附 AWS 为 Express Mode 提供的托管策略（按 AWS 文档取名，写进代码注释并附文档链接）。
  - **网络**：查找默认 VPC 的公有子网；新建任务安全组，只允许来自 Express Mode 管理的 ALB 安全组的 8000 端口入站（ALB 安全组 ARN 由服务的返回值取得）；任务分配公网 IP；不建 NAT 网关。
  - **Express Mode 服务**（`CfnExpressGatewayService`）：`Cpu` 256、`Memory` 512；`ScalingTarget` 最小、最大任务数都为 1；`HealthCheckPath` `/healthz`；主容器用上面的镜像、端口 8000、`awsLogsConfiguration` 指向上面的日志组；环境变量 `APP_MODE=demo`（代码常量，不读上下文或环境变量）、`PORT=8000`、`AWS_REGION=us-east-1`、`BEDROCK_MODEL_ID=us.amazon.nova-pro-v1:0`、`LOG_LEVEL`（默认 `INFO`，可由上下文 `log_level` 设为 `DEBUG`，供 5c 触发服务更新）；`Tags` 带统一标签。
  - **Cognito**（`slice` 为 `auth` 或 `bedrock` 时）：用户池（关闭自助注册，密码策略长度不少于 16，删除策略 `DESTROY`）、前缀域名、应用客户端（生成客户端密钥，OAuth 授权码流程，回调地址 `https://<服务的域名返回值>/oauth2/idpresponse`，在服务之后创建）、一个用户名为 `demo` 的用户（不设密码、不发邀请邮件；密码由你部署后用 `admin-set-user-password` 设置）。
  - **认证规则**（`slice` 为 `auth` 或 `bedrock` 时）：在服务的 HTTPS 监听器（返回值 `ECSManagedResourceArns.IngressPath.ListenerArn`）上，由堆栈自己拥有一条优先级高于 Express Mode 规则的监听规则：条件为该服务的主机名，动作先 `authenticate-cognito`，再转发到服务的目标组（返回值 `ECSManagedResourceArns.IngressPath.TargetGroupArns` 的第一个）。这是已知风险 1 的第一种做法，在 Step 9 的合成检查里核对模板，在部署第 5c 步实际验证。
  - **堆栈输出**：只输出服务地址、日志组名、用户池 ID；不输出客户端密钥、不输出任何密码。
  - 不建预算、费用告警、WAF、限流或自动下线资源（NFR4.3）。
- [x] `infra/README.md`（中文）：前提、设置 `CDK_DOCKER`、部署前只读检查（账号尾号 6954、默认 VPC 存在、us-east-1 没有别的 Express Mode 服务）、按 5a 到 5d 的部署命令、`admin-set-user-password` 命令（提醒不要写进脚本或历史）、九项冒烟检查（第 3 项与 5d 检查 `result_code` 为 `OK`，按你批准时要求的 R-06 修改）、打标签、删除命令与残留检查、CDK 引导仓库里镜像的手动清理、演示结束日期一栏、费用估算。

### Step 9：CDK 基础设施栈——写测试并运行

- [x] `infra/tests/test_stack.py`，CDK 断言测试（`aws_cdk.assertions.Template`，不连 AWS；默认 VPC 查找用固定的测试上下文），11 个测试：
  1. 三种 `slice` 都只有一个 `AWS::ECS::ExpressGatewayService`，最小、最大任务数都为 1。
  2. 环境变量 `APP_MODE` 恒为 `demo`，即使上下文里传别的值。
  3. `BEDROCK_MODEL_ID` 为 `us.amazon.nova-pro-v1:0`，`AWS_REGION` 为 `us-east-1`，`LOG_LEVEL` 默认 `INFO`、上下文为 `DEBUG` 时为 `DEBUG`。
  4. `slice=container` 与 `slice=auth`：任务角色没有任何 `bedrock:` 权限。
  5. `slice=bedrock`：任务角色恰好两条 Bedrock 语句，资源与条件如上，没有 `*`，没有其他模型。
  6. 日志组保留 3 天、删除策略为删除；主容器日志指向它。
  7. `slice=container`：没有 Cognito 资源，没有认证监听规则。
  8. `slice=auth`：有用户池、域名、应用客户端（回调地址以 `/oauth2/idpresponse` 结尾）、一个 `demo` 用户且没有密码属性；认证规则的动作顺序是先认证再转发。
  9. 堆栈输出里没有客户端密钥和密码；整个模板里没有 `AKIA` 开头的字符串。
  10. 模板里没有预算、CloudWatch 告警、WAF、NAT 网关资源。
  11. 所有带标签能力的资源都有 `Project=auto-cs-demo`。
- [x] 运行 infra 单测命令，再运行 infra 覆盖率命令（见下面"覆盖率"）。
- [x] 在 `infra/` 下运行一次 `npx aws-cdk@<版本> synth -c slice=bedrock`，只在本机生成模板（CDK 在 synth 时不构建镜像，镜像在部署时才构建并推送）。
- [x] 用包装程序单独构建一次镜像：`infra/scripts/wsl-docker.cmd build --platform linux/amd64 -t auto-cs-demo:local -f <仓库根目录>\Dockerfile <仓库根目录>`（只构建，不推送、不部署），再用同一个包装程序在容器里启动它，以 `APP_MODE=demo` 请求一次 `/healthz` 得到 `ok`，然后停掉容器。这验证了包装程序的路径转换、镜像内容和启动命令；不写入云端。构建或启动失败时停下，把错误带回来问你（已知风险 4 的备选方案要你决定）。

### Step 11：ALB 安全组允许出站 HTTPS 到 Cognito——实现并测试（部署第 5b 步发现的缺口，你选择回到这里修复）

部署第 5b 步发现：Express Mode 创建的 ALB 安全组出站规则只允许它自己和任务的 8000 端口，ALB 登录回调时无法访问 Cognito 的令牌接口，登录后返回 500。

- [x] `infra/cs_demo/stack.py`：在 `slice` 为 `auth` 或 `bedrock` 时，给服务返回的 ALB 安全组（`ECSManagedResourceArns.IngressPath.LoadBalancerSecurityGroups`，与任务入站规则取同一个值）加一条由堆栈拥有的出站规则 `AWS::EC2::SecurityGroupEgress`：TCP 443，目标 `0.0.0.0/0`，说明用英文（EC2 安全组说明只允许 ASCII）："HTTPS from the ALB to the Cognito token endpoint during login"。`slice=container` 不加。不改入站规则。
- [x] `infra/tests/test_stack.py`：新增测试：`auth`、`bedrock` 切片恰好有一条这样的出站规则（TCP 443、`0.0.0.0/0`，`GroupId` 与任务入站规则的来源安全组相同）；`container` 切片没有；三个切片里所有安全组和规则的说明都是 ASCII。
- [x] `infra/README.md`：5b 的通过条件补一句"正确密码登录后不出现 500"；5c 的验证同时确认这条出站规则在服务更新后仍在（与认证规则同属已知风险 1）。
- [x] 运行 `unit-test-instructions.md` 里的 infra 测试命令与覆盖率命令，以及 `ruff format --check`、`ruff check`、本机 `cdk synth`。
- 安全影响：规则允许 ALB 向任意公网地址的 TCP 443 发起连接；用意是认证时访问 Cognito，但规则本身不限制目的地（Cognito 令牌接口没有固定 IP 段，也没有托管前缀列表）。入站暴露面不变。已批准的 `security-design.md`、`infrastructure-specification.md` 没有写这条出站规则，这里记录这项安全边界的变化，由你在本阶段批准时确认。
- README 5b、5c 和 5d 之后各做一次只读检查，确认规则还在；规则丢失时停下回来问，不手工补。

### Step 10：文档与追踪

- [x] 写 `construction/code-generation/code-summary.md` 和 `construction/code-generation/traceability.json`。

## 覆盖率

组织默认的 infra 范围下限是 80% 行覆盖率加 CI 运行；团队做法写的是"云上基础设施代码不设覆盖率下限"，也没有 CI。两者冲突，这里不降低下限，也不替你选择：

- 后端：Build and Test 在完整测试集上按 80% 测量（`backend` 的现有命令加 `--cov`），不在本阶段放宽。
- `infra/`：用 `pytest-cov` 对 `infra/cs_demo` 与 `infra/scripts` 测行覆盖率，目标 80%，结果写进 `code-summary.md`。
- CI：项目没有 CI，团队做法也确认不建，所以"合并前在 CI 里运行"做不到。这一条记为缺口，由你在批准本计划时知悉。

## Assumptions

没有新增的数据模型元素。

- 默认 VPC：假设 us-east-1 有默认 VPC（Step 8 的网络一项）。部署前的只读检查会核对；没有的话部署前回来问你。
- Express Mode 托管策略名：按 AWS 文档取名，Step 8 写代码时查证并在注释里附链接。

## 不在本计划内

部署、设置 Cognito 密码、冒烟检查、打标签：都在 Deployment Execution 阶段，由你确认后执行。BUG-001 不修（需求分析 Q5）。

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "team",
  "ordering": "先实现每一个可测试的层，再为该层编写并运行测试。",
  "scope": "infra",
  "test_strategy": "standard",
  "project_type": "brownfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. The specific\nmethodology (TDD, BDD, ATDD, or classic test-after) is affirmed at\npractices-discovery and recorded in `team.md` under this heading with explicit\n`Methodology` and `Ordering` fields; Code Generation resolves those fields\nindependently from coverage, tooling, and scope notes.\n\nWhen no posture has been affirmed, our default per scope is:\n- **Methodology**: test-after\n- **Ordering**: implement each applicable testable layer, then write and run\n  that layer's tests.\n- `mvp`, `enterprise`, `feature`, `infra` add an 80% line-coverage\n  floor and CI execution before merge.\n- `bugfix`, `security-patch` add a targeted regression for the specific\n  bug/vulnerability and require the existing suite to remain green.\n- `express` uses the Minimal strategy: requirement-driven unit tests (one per\n  requirement, with a happy-path floor per component); existing tests remain\n  green.\n- `poc`, `refactor`, `workshop`, `classic` add no extra new-test floor and require the\n  existing suite to remain green.\n\nThe active `Test Strategy` still applies in every scope and determines test\nvolume/types. Scope floors are additive; they never reduce or replace the\nselected strategy.\n\nBuild and Test verifies defined coverage floors and affirmed quality targets;\nthey may not be weakened to make a step pass.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    },
    {
      "layer": "team",
      "text": "- **Methodology**: test-after\n- **Ordering**: 先实现每一个可测试的层，再为该层编写并运行测试。\n- **Methodology evidence**: 上一项工作逐层实现后补写测试，最终有 190 个后端测试、14 个网页测试和 175 个评测器测试；没有证据显示测试先于实现编写。访谈中负责人对 test-after 没有提出异议，据此确认。\n- 云上基础设施代码不做静态检查，也不设覆盖率下限；只在部署之后做冒烟检查。\n- 后端和评测器沿用现有检查脚本：`backend/scripts/check.ps1`（ruff format 检查、ruff lint、`secret_scan.py` 密钥扫描、pytest）和 `evaluator/scripts/check.ps1`（ruff format 检查、ruff lint、pytest）。\n- 版本发布前仍跑黄金数据集评测（核心 20 例全部通过）。"
    }
  ],
  "obligations": {
    "strategy": "standard",
    "strategy_volume": [
      "Five to eight tests per component.",
      "Unit tests plus integration tests for key boundaries.",
      "Add E2E, performance, or security tests when requirements demand them."
    ],
    "scope_floor": [
      "Meet an 80% line-coverage floor.",
      "Run the selected tests in CI before merge."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "test-after",
    "runner_step": "Verify the existing test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Verify the existing test runner/configuration and record the exact unit-scoped command.",
      "Data model / database behavior - implement.",
      "Data model / database behavior - write and run its tests after implementation.",
      "Repository / data access - implement.",
      "Repository / data access - write and run its tests after implementation.",
      "Business logic - implement.",
      "Business logic - write and run its tests after implementation.",
      "API / endpoint - implement.",
      "API / endpoint - write and run its tests after implementation.",
      "Frontend behavior - implement.",
      "Frontend behavior - write and run its tests after implementation.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:78d63cadb595a1a11011822ed52ae45e97c1d7afaabc2ac2e000d5888af26fa7",
  "contract_sha256": "sha256:bdfb3998abe69ce7beb1af8d253b9c4bf47f3aa36bf49beaa1497ccba782996b"
}
```
