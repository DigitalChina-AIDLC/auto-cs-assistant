# 基础设施设计：问题

依据：`construction/nfr-design/` 的六份文档（已批准），以及我在这一阶段查到的事实：

- 本机检查：没有 Docker、Finch 之类的容器构建工具；没有装 CDK 命令行；有 Node.js 22 和 AWS CLI 2.43，AWS 配置名只有 `default`。
- AWS 文档：
  - AWS App Runner 从 2026 年 4 月 30 日起不再接受新客户，AWS 推荐改用 Amazon ECS Express Mode。
  - ECS Express Mode 为每个服务分配一个 AWS 提供的域名，自带 HTTPS（AWS 托管证书），流量经应用负载均衡器（ALB）进入，运行在 Fargate 上；最小、最大任务数和健康检查路径都可设；支持 CloudFormation 和 CDK。
  - ALB 的健康检查是负载均衡器直接对容器做的，不经过监听器上的认证规则，所以 NFR Design 里"平台健康检查不受入口认证影响"这一条成立。

这几项会改变设计或需要你本人操作，我不能替你定。

## Q1 运行应用的服务

需要同时满足：自动分配的 HTTPS 地址（不用自己的域名）、只跑一个实例、容器启动命令可自定、入口超时不小于 35 秒、日志保留 3 天。

A. Amazon ECS Express Mode（Fargate 加 ALB，AWS 给域名和证书）。最小、最大任务数都设为 1。这是 AWS 现在推荐的方式，也是唯一一个不用自己域名就有受信任 HTTPS、又能跑容器的选项
B. 普通 ECS Fargate 加 ALB，前面再加 CloudFront 提供 `cloudfront.net` 的 HTTPS 地址。资源更多，配置更复杂
X. Other (please specify)

[Answer]:A

## Q2 入口的用户名密码怎么实现

NFR Design 说过：入口服务做不到"浏览器弹框、密码不进部署模板"的话，要回来问你。查下来，ALB 和 AWS WAF 都不原生支持浏览器弹框式的用户名密码认证：

- 用 WAF 规则比对请求头能做出浏览器弹框，但用户名密码会以明文（Base64）写进 WAF 规则，也就会进部署模板和 AWS 控制台。这违反了"密码不进模板"。
- ALB 原生支持的是接入 Amazon Cognito 用户池：浏览器跳到一个 AWS 托管的登录页（不是弹框），输入用户名密码后回到页面；之后页面里的接口请求靠登录后的 Cookie 自动通过。用户池里只建一个共用用户，密码由你部署后用一条命令设置，不进模板。

A. 用 Cognito 用户池接 ALB：一个共用用户，托管登录页，密码部署后由你设置
B. 在后端加用户名密码校验（浏览器弹框）：密码放 AWS Secrets Manager，由容器启动时读取。要改后端代码，约束 C7 要再开一个例外
C. 用 WAF 规则比对请求头：浏览器弹框，但用户名密码会以可还原的形式出现在 WAF 配置和部署模板里，你接受这一点
D. 去掉这道认证，回到"任何人打开地址就能用"
X. Other (please specify)

[Answer]:A

## Q3 容器镜像在哪里构建

你本机没有容器构建工具，CDK 默认要在本机构建镜像。

A. 你在本机装一个容器构建工具（例如 Docker Desktop 或 Finch），CDK 在本机构建并上传
B. 不在本机构建：部署时把源码打包上传，由 AWS CodeBuild 在云上构建镜像（多一个 CodeBuild 项目，部署时间更长，随环境删除）
X. Other (please specify)

[Answer]: X. 用 WSL 里已装的 Docker 在本机构建（原话：wsl里装了docker）。已核对：WSL 发行版 Ubuntu（WSL 2），Docker 28.0.4，x86_64

## Q4 AWS 账号与 CDK 首次引导

CDK 部署前要对账号和区域做一次"引导"（bootstrap），它会建一个共享的镜像仓库和存储桶，不随本环境删除（NFR Requirements 里已列为例外）。

A. 用 AWS 配置名 `default`，us-east-1 还没引导过，部署文档里加上引导这一步
B. 用 `default`，us-east-1 已经引导过了
X. Other (please specify)（例如另一个配置名）

[Answer]: B. 用 `default`（原话：aws cli配了us-east-1）。已用只读查询核对：账号尾号 6954、调用身份为 IAM 用户；us-east-1 的 `CDKToolkit` 堆栈状态 `CREATE_COMPLETE`，引导版本 32，已引导过B

## Consolidated Summary Confirmation

Does this all look correct before I generate the artifact?

- Looks correct
- Request changes

[Answer]: Looks correct
