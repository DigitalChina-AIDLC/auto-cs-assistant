# 构建说明：云端演示

所有命令从仓库根目录运行（CDK 命令在 `infra/` 下运行），在 Windows PowerShell 里执行。

## 依赖安装

| 部分 | 命令 |
|---|---|
| 后端 | `pip install -e "backend[dev]"`（依赖精确锁定在 `backend/pyproject.toml`） |
| 评测器 | 沿用上一项工作的安装方式（`evaluator/` 的 `pyproject.toml`） |
| 基础设施 | `pip install -r infra/requirements.txt -r infra/requirements-dev.txt`（`aws-cdk-lib==2.278.0`、`constructs==10.8.1`、`pytest==8.4.2`、`pytest-cov==7.1.0`） |
| CDK 命令行 | 不全局安装，用 `npx aws-cdk@2.1149.0` |
| 容器构建 | WSL 2 里的 Docker（本机为 Ubuntu、Docker 28.0.4、x86_64）；Windows 侧通过 `infra/scripts/wsl-docker.cmd` 调用 |

## 环境设置

- 本机运行测试不需要 AWS 凭证，也不需要环境变量。
- 合成模板时传入 VPC 与子网上下文，避免查询默认 VPC：`-c vpc_id=<vpc-id> -c public_subnet_ids=<subnet-a>,<subnet-b>`。不传时 CDK 会用本机 `default` 凭证只读查询默认 VPC，并把结果缓存在被忽略的 `infra/cdk.context.json`。
- 部署时设 `$env:CDK_DOCKER` 为 `infra/scripts/wsl-docker.cmd` 的完整路径（见 `infra/README.md`）。

## 构建与静态检查

| 检查 | 命令 | 本次结果 |
|---|---|---|
| 后端格式、lint、密钥扫描、测试 | `pwsh -NoProfile -File backend/scripts/check.ps1` | 通过 |
| 评测器格式、lint、测试 | `pwsh -NoProfile -File evaluator/scripts/check.ps1` | 通过 |
| 基础设施格式 | `ruff format --check infra --config infra/ruff.toml` | 通过，9 个文件 |
| 基础设施 lint | `ruff check infra --config infra/ruff.toml` | 通过 |
| CDK 合成（只在本机） | 在 `infra/` 下：`npx aws-cdk@2.1149.0 synth -c slice=bedrock -c vpc_id=vpc-0123456789abcdef0 -c public_subnet_ids=subnet-0aaa1111,subnet-0bbb2222 --quiet` | 通过（只提示有 86 个功能开关未配置） |
| 镜像构建（只在本机，不推送） | `infra/scripts/wsl-docker.cmd build --platform linux/amd64 -t auto-cs-demo:local -f <仓库根目录>\Dockerfile <仓库根目录>` | Code Generation 阶段两次构建成功（修改包装程序前后各一次），本阶段没有重复 |

团队做法规定基础设施代码不做 cfn-lint 一类的静态检查（C6），这里也不跑。部署前的变更预览（`cdk diff`）需要云端凭证，由 Deployment Execution 负责。

## 常见问题

| 现象 | 处理 |
|---|---|
| `cdk synth` 报找不到默认 VPC | 传 `vpc_id` 与 `public_subnet_ids` 上下文；或确认 us-east-1 有默认 VPC |
| 构建时报 docker 找不到 | 确认 `$env:CDK_DOCKER` 指向 `.cmd` 文件，`wsl --exec docker --version` 能运行 |
| Docker 提示 `FromPlatformFlagConstDisallowed` | 已知警告，不影响构建 |
| pip 提示 `snowflake-cli-labs` 依赖冲突 | 与本项目无关，可忽略 |
