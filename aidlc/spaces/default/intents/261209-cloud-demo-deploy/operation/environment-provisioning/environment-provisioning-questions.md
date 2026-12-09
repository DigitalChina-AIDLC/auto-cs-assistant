# 环境创建：问题

这一阶段会在你的 AWS 账号（尾号 6954，us-east-1）里真正创建资源，并开始计费。下面的事要你本人确认，我不能替你定。

我已用只读查询核对了部署前检查（`cd-config.md` 第 1 步）：

- us-east-1 有默认 VPC `vpc-0f084f98f8d4d0437`，6 个子网都设了"启动时分配公网 IP"。注意：这个设置对 Fargate 任务不一定生效，任务能否拉到镜像仍要在 5a 验证（已知风险）。
- 账号在 us-east-1 没有任何 ECS 集群，所以不会和别的 Express Mode 服务共用 ALB（已知风险 5 排除）。
- 堆栈 `AutoCsDemoStack` 还不存在。
- 这次查询用的是 AWS 工具的凭证；部署用你本机的 `default` 凭证，第 0 步会再确认它指向同一账号。

## Q1 提交当前改动

部署要求工作区干净（质量门 G8），标签 `v0.2.0` 要打在实际部署的提交上。现在 `yanlu-dev` 上有这项工作的全部未提交改动（`infra/`、`Dockerfile`、`.dockerignore`、`backend/` 的 FR12 改动与测试、`aidlc/` 记录）。

A. 现在由我提交到 `yanlu-dev`（一个提交，不推送；标签和推送留到冒烟通过后）
B. 你自己提交，提交好后告诉我
X. Other (please specify)

[Answer]:A

## Q2 部署前的黄金数据集（质量门 G7）

需要在本机以测试模式启动后端，跑核心 20 例；会调用 Bedrock（用你本机 `default` 凭证，约 50 次模型调用，费用很小）。

A. 由我在本机运行
B. 跳过这一次（代码改动只有 FR12 的日志输出，上一项工作已全部通过；跳过的话部署记录里写明）
X. Other (please specify)

[Answer]:A

## Q3 数据包是合成数据（质量门 G9）

数据包 `汽车行业智能客服系统/汽车行业智能客服系统资料包/` 会随镜像进入云端。

A. 我确认数据包只含合成数据，没有真实客户或车辆信息
X. Other (please specify)

[Answer]:A

## Q4 谁来执行部署命令

部署会创建 ALB、Fargate 任务、Cognito 用户池、IAM 角色、日志组，并开始计费（固定部分约每天 1.3 美元）。

A. 由我在本机执行 5a 至 5d 的部署命令，每一步关口通过后才进入下一步，任何一步不过就停下来问你；5b 设密码那一步由你自己执行（密码不经过我）
B. 你自己按 `infra/README.md` 执行，执行完把结果告诉我，我来做检查和记录
X. Other (please specify)

[Answer]:A

## Consolidated Summary Confirmation

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
