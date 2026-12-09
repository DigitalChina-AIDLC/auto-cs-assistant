# 基础设施规格：云端演示

依据：`construction/nfr-design/` 的六份文档（已批准）；`infrastructure-design-questions.md` 的 Q1 至 Q4（本文档里的"本阶段 Q"指它）；以及这一阶段查到的事实：

- AWS App Runner 自 2026 年 4 月 30 日起不再接受新客户，AWS 推荐 Amazon ECS Express Mode（<https://aws.amazon.com/apprunner/>）。
- ECS Express Mode 为每个服务分配 AWS 提供的域名，自带 HTTPS（ACM 证书），流量经 ALB 进入，运行在 Fargate 上，支持 CloudFormation 与 CDK；资源类型 `AWS::ECS::ExpressGatewayService`，可设 `Cpu`、`Memory`、`HealthCheckPath`、`ScalingTarget`（`MinTaskCount`、`MaxTaskCount`）、`TaskRoleArn`、`ExecutionRoleArn`、`InfrastructureRoleArn`、`PrimaryContainer`（含 `awsLogsConfiguration`），返回值含 ALB、监听器、监听规则、日志组的 ARN（CloudFormation 参考文档 `aws-resource-ecs-expressgatewayservice`）。
- 删除 Express Mode 服务会删掉它管理的 ECS 服务、ALB、目标组、监听规则、安全组、ACM 证书、伸缩配置、告警（<https://docs.aws.amazon.com/AmazonECS/latest/developerguide/express-service-delete-task.html>）。
- `us.amazon.nova-pro-v1:0` 是系统定义的推理配置文件，账号内查到它路由到三个区域的同一基础模型：us-east-1、us-west-2、us-east-2（`GetInferenceProfile` 只读查询，2026-12-09）。
- 账号：AWS 配置名 `default`，区域 us-east-1，账号尾号 6954，us-east-1 已做 CDK 引导（`CDKToolkit` 版本 32）。这是用 AWS 工具只读核对的；部署前你要确认本机 `default` 凭证指向同一个账号。

## 部署

| Facet | Choice | Rationale |
|---|---|---|
| 计算模型 | 容器，Amazon ECS Express Mode（Fargate），一个服务 | 本阶段 Q1 = A。唯一一个不用自己域名就有受信任 HTTPS、又能跑容器的选项；App Runner 不再接受新客户 |
| 实例数 | `ScalingTarget` 的 `MinTaskCount` 与 `MaxTaskCount` 都设为 1；容器启动命令固定 `--workers 1` | NFR2.1：会话和工单在进程内存里，不能多实例或多进程 |
| 网络拓扑 | 公网 → Express Mode 管理的面向公网的 ALB（HTTPS 443）→ 任务。任务放在默认 VPC 的子网里，任务安全组只允许来自 ALB 安全组的应用端口入站 | NFR1.4、NFR1.5：公网只到达 ALB；容器只开应用端口 |
| 出口 | 任务需要访问 Bedrock、ECR、CloudWatch Logs。用默认 VPC 的公有子网并给任务分配公网 IP，不建 NAT 网关 | NAT 网关每小时都计费，几天的演示不值得；入站仍只放行 ALB 安全组 [assumption]：账号在 us-east-1 有默认 VPC，Code Generation 时核对；没有的话回来问你 |
| HTTPS 与地址 | Express Mode 提供的域名和 ACM 证书；80 端口按 Express Mode 的默认行为处理（只做跳转或不开放），部署后验证 | FR4、NFR1.4；本阶段不用自己的域名 |
| 入口认证 | Cognito 用户池接 ALB 的认证动作（`authenticate-cognito`），挂在 Express Mode 管理的 HTTPS 监听规则前面；托管登录页；一个共用用户 | 本阶段 Q2 = A；NFR Design 的 `security-design.md` 第 1.1 节。见下面"已知风险 1" |
| 健康检查 | `HealthCheckPath` = `/healthz`，由 ALB 目标组直接对任务做，不经过监听规则上的认证 | NFR2.2、NFR3.3；`security-design.md` 第 1.1 节的条件因此成立 |
| 存储 | 无持久存储；任务的临时磁盘只放 `backend/logs/`，随任务丢失 | NFR6.3 |
| 环境 | 只有一个演示环境，一个 CDK 应用、一个堆栈 | 团队做法 |
| IaC | AWS CDK（Python），`infra/`；Dockerfile 在仓库根目录。Express Mode 服务若没有 L2 构造，就用 L1 的 `CfnExpressGatewayService` | 团队做法；C1 |
| 镜像构建 | 本机构建：CDK 通过环境变量 `CDK_DOCKER` 调用 WSL 里的 Docker（Ubuntu WSL 2，Docker 28.0.4，x86_64）；镜像为 `linux/amd64` | 本阶段 Q3 |
| 资源规格 | 0.25 vCPU、0.5 GB 内存（Fargate 最小档）。部署后用 5 个并发回合验证不出现内存不足；不够就升到 0.25 vCPU、1 GB | NFR Design 的 Q2 = A（最小够用的一档）；NFR3.4 |
| 统一标识 | 所有资源加标签 `Project=auto-cs-demo` 和 `Environment=cloud-demo`；CDK 在应用级加，Express Mode 资源用它的 `Tags` 属性 | FR3.3 |
| 区域 | us-east-1 | C2 |

## 基础设施服务

| Service | Role | Configuration | Notes |
|---|---|---|---|
| Amazon ECS Express Mode 服务 | 计算与入口 | Fargate，0.25 vCPU、0.5 GB；任务数 1 到 1；`HealthCheckPath` `/healthz`；容器端口 8000；环境变量 `APP_MODE=demo`、`PORT=8000`、`AWS_REGION=us-east-1`、`BEDROCK_MODEL_ID=us.amazon.nova-pro-v1:0`、`LOG_LEVEL=INFO`（部署第 5c 步临时改成 `DEBUG` 触发服务更新）；启动命令 `uvicorn ... --host 0.0.0.0 --port 8000 --workers 1` | `APP_MODE` 写成 CDK 代码里的常量，不留覆盖途径（`security-design.md` 第 4 节） |
| ALB（由 Express Mode 管理） | 负载均衡、TLS 终止、认证 | HTTPS 443；空闲超时 60 秒（ALB 默认值，大于 NFR3.2 要求的 35 秒，不改） | 由 Express Mode 创建和删除 |
| Amazon Cognito 用户池 | 入口认证 | 一个用户池、一个应用客户端（带客户端密钥，供 ALB 用）、一个 Cognito 前缀域名（托管登录页）；关闭自助注册；一个用户，用户名固定为 `demo`；密码策略：长度不少于 16 | 删除策略：随堆栈删除。用户池不产生按月固定费，月活用户在免费额度内 |
| Amazon ECR（CDK 引导的共享仓库） | 镜像存放 | CDK 引导时已建 | 不随环境删除（NFR4.5 的例外），部署文档写明清理方法 |
| Amazon CloudWatch Logs | 应用日志 | 一个由堆栈显式创建的日志组，保留 3 天，删除策略 `DESTROY`；Express Mode 的 `awsLogsConfiguration` 指向它 | NFR4.6；不让平台隐式建组 |
| Amazon Bedrock | 模型 | `us.amazon.nova-pro-v1:0`（推理配置文件），路由到 us-east-1、us-west-2、us-east-2 | 只读查询得到的目标区域清单 |
| IAM：任务角色 | 应用调用 Bedrock | 一条语句：`bedrock:InvokeModel` 于 `arn:aws:bedrock:us-east-1:<账号>:inference-profile/us.amazon.nova-pro-v1:0`；一条语句：`bedrock:InvokeModel` 于三个区域的 `foundation-model/amazon.nova-pro-v1:0`，条件 `bedrock:InferenceProfileArn` 等于上述配置文件 ARN。没有其他权限 | NFR1.7；你已接受跨区域的字面差距 |
| IAM：任务执行角色 | 取镜像、写日志 | AWS 托管策略 `AmazonECSTaskExecutionRolePolicy`，或等价的、限定到本日志组和引导仓库的内联策略 | 应用代码拿不到它（`security-design.md` 第 2 节） |
| IAM：Express Mode 基础设施角色 | 让 ECS 代你管理 ALB、证书、伸缩 | AWS 为 Express Mode 提供的托管策略（Code Generation 时按 AWS 文档取名） | 只给 ECS 服务主体扮演 |
| 默认 VPC | 网络 | 用现有默认 VPC 的公有子网 | 不新建 VPC，不建 NAT 网关 |

## Shared Infrastructure

| Shared Resource | Owner Unit | Consumer Units | Access Boundary |
|---|---|---|---|
| CDK 引导资源（`CDKToolkit` 堆栈：资产存储桶、ECR 镜像仓库） | 账号（CDK 引导） | 本环境，以及账号里所有用 CDK 的项目 | 不随本环境删除；镜像资产要手动清理（NFR4.5 的例外） |
| 默认 VPC | 账号 | 本环境 | 只用不改；本环境只在里面建自己的安全组 |

## 已知风险与要先验证的点

1. **Cognito 认证挂到 Express Mode 管理的监听规则上（最大的风险）。** Express Mode 自己创建和管理 ALB 的监听规则。把 `authenticate-cognito` 动作加到它管理的规则上，有两种做法：CDK 自定义资源在服务创建后修改那条规则，或者给监听器加一条优先级更高、由堆栈自己拥有的规则。两种都没有现成的 CDK 写法可照抄，而且 Express Mode 在服务更新时可能把规则改回去。**Code Generation 先做一个小验证**：部署最小切片后加上认证规则，再触发一次服务更新，看认证是否仍在。验证不通过，回来问你（替代做法见 `security-design.md` 第 1.1 节：后端认证需要 C7 再开一个例外，或者去掉认证）。
   认证规则需要的两个值从 Express Mode 服务的返回值里取：监听器 ARN（`ECSManagedResourceArns.IngressPath.ListenerArn`），以及认证通过后转发的目标组（`ECSManagedResourceArns.IngressPath.TargetGroupArns`）。Cognito 应用客户端的回调地址是 `https://<Express Mode 分配的域名>/oauth2/idpresponse`，域名在服务创建后才知道，所以应用客户端在同一个堆栈里排在服务之后创建，引用服务的域名返回值。
2. **默认 VPC 是否存在**：见"部署"表的出口一行。
3. **80 端口的行为**：以 Express Mode 的实际行为为准，部署后验证（NFR1.4）。
4. **在 Windows 上用 WSL 的 Docker 构建**：见 `cicd-pipeline.md` 的"在 Windows 上用 WSL 的 Docker"。Code Generation 先单独验证，不通过就回来问你。
5. **ALB 是否被共享**：Express Mode 会让同一子网配置下的多个服务共用一个 ALB（最多 25 个）。账号里如果已有别的 Express Mode 服务，删除本环境时 ALB 不会被删掉，认证规则也可能影响共享的监听器。Code Generation 部署前用只读查询确认账号在 us-east-1 没有别的 Express Mode 服务；有的话回来问你。

## 费用估算（大致值）

[assumption] 以下按 us-east-1 的公开价格估算，没有用价格接口逐项核对，只用来判断量级；以账单为准。

| 项 | 计费方式 | 大致每天 |
|---|---|---|
| ALB | 按小时加按用量（LCU），几个人的流量用量极小 | 约 0.6 美元 |
| Fargate 0.25 vCPU、0.5 GB，1 个任务 | 按 vCPU 小时和 GB 小时 | 约 0.3 美元 |
| 公网 IPv4 地址 | 每个地址按小时计费；ALB 至少 2 个，任务 1 个 | 约 0.36 美元 |
| CloudWatch Logs | 按写入量和存储量，3 天保留 | 几乎为 0 |
| Cognito | 用户池按月活用户计费，1 个用户在免费额度内 | 0 |
| Bedrock Nova Pro | 按输入、输出令牌计费 | 按使用量；正常演示每天几分钱，被刷时没有上限（NFR4.3，你已接受） |
| 合计（不含 Bedrock） | | 约 1.3 美元，按 3 天演示约 4 美元 |

忘了删除的话，固定部分每月约 40 美元。

## 密码的存放与取用

- 密码不由部署生成，也不进模板：部署完成后，你在本机用一条 AWS CLI 命令给 Cognito 里的 `demo` 用户设置一个永久密码（`admin-set-user-password`），密码只在你的命令行里出现。部署文档写出这条命令，并提醒不要把命令写进脚本或历史记录。
- 因此密码没有"存放处"：它只在 Cognito 里以 AWS 管理的形式存在，随用户池删除。NFR Design 第 1.1 节里"存放处能否彻底删除"的问题不再存在。
- 浏览器体验与 NFR Design 原先写的不同：不是浏览器弹框，而是跳到 Cognito 托管登录页，登录后回到页面（本阶段 Q2 你已选定）。
