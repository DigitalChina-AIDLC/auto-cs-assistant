# 交付流程：云端演示

依据：团队做法（`aidlc/spaces/default/memory/team.md`：本机命令部署、不建流水线、git 标签、单人审批）；`construction/nfr-design/reliability-design.md`（分步部署、失败清理）；`infrastructure-specification.md`。

没有 CI/CD 流水线。"流水线"就是你在本机按顺序执行的一组命令，每一步有通过条件，任一步失败就停下。

## 前提

| 项 | 内容 |
|---|---|
| 工具 | Node.js 22（已有）；AWS CLI 2（已有）；CDK 命令行（用 `npx` 运行，版本锁定在 `infra/` 的依赖文件里）；Python 3.11+；WSL 2 里的 Docker 28 |
| Docker 调用 | 见下面"在 Windows 上用 WSL 的 Docker" |
| 账号 | AWS 配置名 `default`，us-east-1；部署前用只读命令确认 `default` 指向账号尾号 6954 |
| 数据 | 部署前由你确认数据包是合成数据（NFR6.5） |

## 在 Windows 上用 WSL 的 Docker

CDK 构建镜像时会直接启动 `CDK_DOCKER` 指向的程序（不经过 shell），并传入 Windows 路径（例如构建目录 `D:\git_repo\auto-cs-assistant`）。WSL 里的 docker 看不到 Windows 路径。所以设计如下：

| 项 | 设计 |
|---|---|
| 包装程序 | `infra/scripts/wsl-docker.cmd`，一个 `.cmd` 文件（不是 `.ps1`），转调同目录的 Python 脚本 `wsl_docker.py` |
| 路径转换 | Python 脚本把参数里形如 `X:\...` 的 Windows 绝对路径改写成 `/mnt/x/...`，再执行 `wsl docker <参数>` |
| 输入输出 | 原样转发标准输入、标准输出、标准错误和退出码。CDK 登录 ECR 时用 `docker login --password-stdin`，令牌经标准输入传入，因此 ECR 登录也在 WSL 的 docker 里完成，令牌不落盘、不进命令行参数 |
| 设置 | 部署前在当前 PowerShell 会话里设 `$env:CDK_DOCKER` 为该 `.cmd` 的完整路径 |
| 平台 | 镜像构建指定 `linux/amd64`（WSL 的 Docker 是 x86_64，与 Fargate 的 X86_64 一致） |
| 风险 | 这是没有现成参考的组合，Code Generation 先单独验证：用它构建一次镜像并推送到引导仓库（`infrastructure-specification.md` 的已知风险 4）。不通过的备选：在 WSL 里运行整个 CDK 部署（要在 WSL 里装 Node.js 和 Python，并读取 Windows 下的 AWS 配置），这一改动要回来问你 |

## 版本与标签

- 部署只从一个已提交、工作区干净的提交出发：部署前检查 `git status` 没有未提交的改动。
- 标签在冒烟检查全部通过之后才打，打在实际部署的那个提交上；中途若要改代码，就新提交、从头再走一遍，标签不会指向没部署过的内容（NFR5.1、FR8.1）。
- 冒烟检查通过后再推送标签。

## 阶段与关口

| 序号 | 阶段 | 命令（形状，具体写法在 Code Generation） | 通过条件（关口） |
|---|---|---|---|
| 1 | 本机检查 | `pwsh backend/scripts/check.ps1`、`pwsh evaluator/scripts/check.ps1` | 全部测试、ruff、密钥扫描通过 |
| 2 | 黄金数据集 | 本机测试模式启动后端，`pwsh evaluator/scripts/run.ps1` | 核心 20 例全部通过（团队做法：发布前必跑） |
| 3 | 确认提交 | `git status`，记下 `git rev-parse HEAD` | 工作区干净；提交里有 `infra/`、Dockerfile、数据包、FR12 改动 |
| 4 | 合成模板 | `npx cdk synth` | 合成成功；在生成的模板里搜不到 `AKIA` 开头的字符串；模板里 `APP_MODE` 只有 `demo` |
| 5a | 部署最小切片：只有容器 | `npx cdk deploy`，切片开关为"只有容器"：没有认证规则，任务角色没有 Bedrock 权限 | 部署在 10 分钟内完成；ALB 目标组健康数为 1；用 Express Mode 的地址请求 `/healthz` 返回 `ok` |
| 5b | 加入口认证 | 再次 `npx cdk deploy`，打开 Cognito 认证；之后你用 `aws cognito-idp admin-set-user-password` 给 `demo` 设密码 | 不带登录访问被重定向到 Cognito 登录页；错误密码登录失败；正确密码登录后页面打开并列出 5 个身份 |
| 5c | 验证认证在服务更新后仍在 | 把 `LOG_LEVEL` 从 `INFO` 改成 `DEBUG` 再部署一次（`LOG_LEVEL` 是后端 `config.py` 支持的环境变量，列在 `infrastructure-specification.md` 的环境变量清单里），验证后改回 `INFO` 再部署 | 认证仍然生效。不通过：停下来回来问你（已知风险 1），此时 Bedrock 权限还没打开 |
| 5d | 加 Bedrock 权限 | 再次 `npx cdk deploy`，打开 Bedrock 权限 | 登录后演示模式发一句需要模型的话（例如 OW-A1、V-A01 问"早上打不着火，仪表很暗"），回复的 `status` 为 `completed`，**且** `trace.result_code` 为 `OK`、`trace.rule_version` 含 `us.amazon.nova-pro-v1:0`；日志组里这一回合附近没有模型调用失败的警告。只看 `status` 不够：后端会把模型错误降级成 `MODEL_ERROR`、`MODEL_TIMEOUT` 等结果码，回合仍以 `completed` 结束 |
| 6 | 冒烟检查 | 带登录态请求 | 见下面"冒烟检查" |
| 7 | 打标签并推送 | `git tag -a v0.2.0 -m 'model=us.amazon.nova-pro-v1:0 rule_version=CS-DEC-V1 target=cloud-demo'`（打在第 3 步记下的提交上），`git push origin v0.2.0` | 标签指向实际部署的提交；推送成功 |
| 8 | 记录 | 在部署记录里写：标签、提交、模型、规则版本、地址、各步结果和时间、演示结束日期 | 记录里没有密码和 Cookie |

### 与团队做法里切片顺序的差别

团队做法写的是"切片跑通后，再依次加入 Bedrock 权限、公网访问和网页"。这里把入口认证放在 Bedrock 权限之前（5b 先于 5d），原因：Express Mode 一创建服务就有公网地址，如果先开 Bedrock 权限，在认证生效之前，公网上的任何人都能触发模型调用并产生费用。先加认证、验证认证不会被服务更新覆盖、最后才开 Bedrock，就没有这段无保护又能花钱的窗口。

第 5a 步到 5b 完成前，公网上没有认证。这段时间能访问到的只有 `/healthz` 和演示页面，演示接口能用，数据是合成的；Bedrock 权限没有打开，回合会因模型调用无权限而降级，不产生模型费用。

## 冒烟检查（部署后，带登录态）

1. 公网地址的 `/healthz` 返回 200，`status` 为 `ok`，`rule_version` 为 `CS-DEC-V1`。
2. `/api/demo/identities` 返回 5 个身份，页面能打开。
3. 以 OW-A1 和 V-A01 模拟登录发一句需要模型的话，返回 `status` 为 `completed`，且 `trace.result_code` 为 `OK`（不是 `MODEL_ERROR`、`MODEL_TIMEOUT` 等降级结果码）；在日志组里按该回合的 `trace_id` 找到这一行，其 `result_code` 也是 `OK`（FR11）。
4. 不带登录态请求任一路径，被重定向到 Cognito 登录页，不返回业务内容。
5. `/api/test/reset`、`/api/test/counters` 返回"未找到"（FR5.2）。
6. 超过 2000 字符的消息返回校验错误（NFR1.8）。
7. 同时发 5 个演示回合，全部 `completed`（NFR3.4）。
8. 手动停掉运行的任务，5 分钟内 `/healthz` 恢复 `ok`（NFR2.2）。
9. `http://` 访问被拒绝或跳转到 `https://`，不返回页面内容（NFR1.4）。

带登录态的方法：在浏览器里登录后操作页面；命令行检查用浏览器里的认证 Cookie，Cookie 只放在你本机当前会话的环境变量里，不写进记录。

## 部署策略与回滚

- 策略：重建。单实例，Express Mode 默认的部署方式对一个实例没有区别，用它的默认值，不另配。
- 回滚：这是首次云端部署，没有旧版本。出问题就修好后新提交、从第 1 步重走，或整体删除。

## 删除（止损手段）

| 序号 | 命令（形状） | 结果 |
|---|---|---|
| 1 | `npx cdk destroy` | 删除堆栈创建的全部资源：Express Mode 服务（连同它管理的 ALB、证书、安全组、伸缩配置、部署失败告警）、Cognito 用户池与域名、日志组、IAM 角色 |
| 2 | 按统一标签 `Project=auto-cs-demo` 查询残留资源 | 残留数为 0 |
| 3 | 手动清理 CDK 引导仓库里本环境的镜像（可选） | 引导资源本身保留（NFR4.5 的例外） |

删除命令必须能在部署失败、资源不全的状态下成功（NFR2.3）。部署文档写明演示结束日期，结束当天执行删除。

## 密钥管理

- 不在任何地方存 AWS 访问密钥：部署用你本机的 `default` 凭证，运行时用任务角色。
- Cognito 用户密码由你在部署后用命令设置，只在你的命令行里出现，不进仓库、模板、堆栈输出、日志、部署记录。
- Cognito 应用客户端的客户端密钥由 CloudFormation 生成并直接交给 ALB 的认证动作，不作为堆栈输出导出。
- ECR 登录令牌经标准输入传给 WSL 的 docker，不落盘。
