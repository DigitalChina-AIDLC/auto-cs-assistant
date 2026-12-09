# 回滚手册：云端演示

依据：`deployment-strategy.md`（中止条件）、`cd-config.md`、`construction/infrastructure-design/cicd-pipeline.md`（删除一节）、NFR2.3 与 NFR4.5。

这是首次云端部署，没有"上一个版本"可以回退。回滚有两种：退回到上一个切片，或整体删除。

## 什么时候回滚

`deployment-strategy.md` 的任一中止条件出现时。

## 方式一：退回上一个切片

适用于后一步出问题、前一步曾经正常的情况。

| 出问题的步骤 | 退回命令（在 `infra/` 下） | 结果 |
|---|---|---|
| 5d（Bedrock） | `npx aws-cdk@2.1149.0 deploy -c slice=auth` | 撤销 Bedrock 权限，登录仍在；不再产生模型费用 |
| 5b、5c（登录） | `npx aws-cdk@2.1149.0 deploy -c slice=container` | 撤销 Cognito、认证规则和 ALB 出站 443 规则；公网又变成无登录，但此时没有 Bedrock 权限，不产生模型费用 |

退回后，查明原因，修好后新提交，从 `cd-config.md` 第 0 步重来。

安全影响：退回到 `container` 会让公网在一段时间内没有登录，但只能访问演示页面和 `/healthz`，回合因没有 Bedrock 权限而降级。如果不想有这段时间，直接用方式二。

## 方式二：整体删除

适用于：5a 就失败、任何一步不确定状态、演示结束日到期（部署完成日加 3 天），或被刷要止损。

1. 在 `infra/` 下运行 `npx aws-cdk@2.1149.0 destroy`，确认删除 `AutoCsDemoStack`。半成品状态下也要能成功；失败时重跑一次，仍失败就在 CloudFormation 控制台查看卡住的资源，删除后再重跑。
2. 按标签 `Project=auto-cs-demo` 在 us-east-1 查询残留资源（只读查询），残留数应为 0。日志组随堆栈删除。
3. 可选：在 CDK 引导的 ECR 仓库里删除本环境推送的镜像（`infra/README.md` 有命令）。引导资源本身保留，它不属于本环境。
4. 在部署记录里写下删除时间与残留检查结果。

## 回滚后的验证

- 方式一：按退回到的切片重跑对应关口（`cd-config.md`）。
- 方式二：残留检查为 0；公网地址不可访问。

## 联系与升级

只有你一个负责人（项目所有者），没有第二级；出现不确定情况，先整体删除止损，再排查。
