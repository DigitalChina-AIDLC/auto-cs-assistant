# 部署配置：云端演示

依据：`construction/ci-pipeline/ci-config.md` 与 `quality-gates.md`（G1 至 G9，本机执行）；`construction/infrastructure-design/infrastructure-specification.md` 与 `cicd-pipeline.md`（5a 至 5d、九项冒烟检查、删除）；`deployment-pipeline-questions.md`（Q1：部署后第 3 天删除；Q2：标签 `v0.2.0`）；团队做法（本机命令部署，不建流水线，单人审批）。

## 总体

没有 CD 流水线服务（团队做法）。部署由你在本机 Windows PowerShell 里按 `infra/README.md` 执行，命令与关口如下。只有一个环境：演示环境，堆栈 `AutoCsDemoStack`，区域 us-east-1，AWS 配置名 `default`（账号尾号 6954）。

## 环境

| 环境 | 用途 | 部署方式 | 审批 |
|---|---|---|---|
| 演示环境 | 公网演示，只开 `APP_MODE=demo` | `npx aws-cdk@2.1149.0 deploy`（在 `infra/` 下），按切片 `container`、`auth`、`bedrock` 依次部署 | 你单人审批；每一步关口通过才进入下一步 |

没有预发环境，没有生产环境（人定约束：公网不部署生产模式）。

## 部署步骤与关口

| 序号 | 步骤 | 关口 |
|---|---|---|
| 0 | 部署前质量门 G1 至 G9（`quality-gates.md`） | 全部通过；`git status` 干净；记下要部署的提交 |
| 1 | 部署前只读检查：账号尾号 6954；us-east-1 有默认 VPC；账号里没有别的 Express Mode 服务 | 三项都确认 |
| 2 | 设 `$env:CDK_DOCKER` 为 `infra/scripts/wsl-docker.cmd` 的完整路径 | `wsl --exec docker --version` 能运行 |
| 3（5a） | `deploy -c slice=container` | 10 分钟内完成，目标组健康数 1，`/healthz` 返回 `ok`；`ServiceEndpoint` 是纯主机名；任务卡在拉镜像就停下回来问你 |
| 4（5b） | `deploy -c slice=auth`，然后用 `Read-Host -AsSecureString` 读入密码、`admin-set-user-password` 设置 | 不带登录被重定向到登录页；错误密码失败；正确密码后页面列出 5 个身份，不出现 500；`infra/README.md` 的只读检查显示 ALB 安全组有出站 TCP 443 到 `0.0.0.0/0` 的规则 |
| 5（5c） | `deploy -c slice=auth -c log_level=DEBUG`，验证后改回 `INFO` 再部署 | 认证仍然生效，出站 443 规则仍在（两次部署后各查一次）；不通过就停下回来问你 |
| 6（5d） | `deploy -c slice=bedrock` | 演示回合 `status` 为 `completed` 且 `result_code` 为 `OK`、`rule_version` 含模型标识；出站 443 规则仍在 |
| 7 | 九项冒烟检查（`infra/README.md`） | 全部通过 |
| 8 | 在第 0 步记下的提交上打标签 `v0.2.0` 并推送 | 标签说明 `model=us.amazon.nova-pro-v1:0 rule_version=CS-DEC-V1 target=cloud-demo` |
| 9 | 写部署记录：标签、提交、模型、规则版本、地址、每一步结果与时间、删除日期（部署完成日加 3 天） | 记录里没有密码和 Cookie |

## 配置

| 项 | 值 | 来源 |
|---|---|---|
| `APP_MODE` | `demo`（代码常量，不可覆盖） | `infra/cs_demo/stack.py` |
| `BEDROCK_MODEL_ID` | `us.amazon.nova-pro-v1:0` | 同上 |
| `AWS_REGION` | `us-east-1` | 同上 |
| `LOG_LEVEL` | `INFO`；第 5c 步临时 `DEBUG` | CDK 上下文 `log_level` |
| 切片 | `container`、`auth`、`bedrock` | CDK 上下文 `slice`，`infra/cdk.json` 默认 `container` |
| 统一标签 | `Project=auto-cs-demo`、`Environment=cloud-demo` | `infra/app.py` |

## 删除

部署完成日加 3 天（Q1）。当天执行 `npx aws-cdk@2.1149.0 destroy`，再按标签 `Project=auto-cs-demo` 查询残留，残留数应为 0；CDK 引导仓库里的镜像按 `infra/README.md` 手动清理（可选）。见 `rollback-runbook.md`。
