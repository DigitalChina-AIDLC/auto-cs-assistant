# 云端演示部署（infra）

把汽车智能客服后端、网页和演示数据打成一个容器镜像，部署到 AWS ECS Express Mode（us-east-1），入口用 Cognito 登录保护，Bedrock 只允许调用 `us.amazon.nova-pro-v1:0`。

- 只用演示模式（`APP_MODE=demo`，模拟登录、合成数据），这是堆栈代码里的常量，不能通过上下文或环境变量改成别的值。
- 单实例（0.25 vCPU、0.5 GB），没有预算告警、WAF、限流或自动下线，费用风险由负责人接受。
- 本文档只描述命令；部署、设置密码、冒烟检查、打标签都由负责人在部署阶段亲自执行。

## 版本

| 组件 | 版本 |
|---|---|
| `aws-cdk-lib` | 2.278.0（含 `aws_ecs.CfnExpressGatewayService`） |
| `constructs` | 10.8.1 |
| CDK 命令行 | `npx aws-cdk@2.1149.0`（下文简写为 `cdk`） |
| 基础镜像 | `python:3.11.13-slim-bookworm`，平台 `linux/amd64` |

Express Mode 基础设施角色使用 AWS 托管策略 `AmazonECSInfrastructureRoleforExpressGatewayServices`，ARN 为 `arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices`，文档：https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonECSInfrastructureRoleforExpressGatewayServices.html

## 前提

1. Python 环境里安装依赖：`python -m pip install -r infra/requirements-dev.txt`。
2. Node.js 22 已装（`npx` 会下载指定版本的 CDK 命令行）。
3. Docker 只在 WSL 2 里。让 CDK 通过包装程序调用它，在当前 PowerShell 会话里设置：

   ```powershell
   $env:CDK_DOCKER = "D:\git_repo\auto-cs-assistant\infra\scripts\wsl-docker.cmd"
   ```

   包装程序把参数里的 Windows 路径（包括 `key=D:\x`、`--file=D:\x\Dockerfile` 这种等号后面的路径）改写成 `/mnt/d/...`，再执行 `wsl --exec docker ...`（不经 WSL 默认 shell 重新解析，带空格的参数保持完整），标准输入输出原样传递，退出码原样返回。
4. 用你自己的 AWS 凭证（`aws login` 或你平时的方式），目标账号尾号 6954，区域 us-east-1。
5. 账号还没有 CDK 引导资源时，先由你自己决定并执行一次引导（本仓库不替你做）：`cdk bootstrap aws://<账号>/us-east-1`。

## 部署前只读检查

```powershell
aws sts get-caller-identity --query Account --output text      # 尾号应为 6954
aws ec2 describe-vpcs --region us-east-1 --filters Name=isDefault,Values=true --query "Vpcs[].VpcId"   # 默认 VPC 存在
aws ecs list-clusters --region us-east-1                        # 没有别的 Express Mode 服务占用
git status                                                      # 工作区干净；记下 git rev-parse HEAD
```

没有默认 VPC 时先停下，回来讨论，不要自行创建。

## 5a 的额外检查和停下条件

5a 是第一次真正走 CDK 的镜像发布流程。本机构建经过包装程序已验证；但 CDK 自己的 `docker login`、`docker push` 和 `--config` 路径经 `CDK_DOCKER` 传给包装程序，**还没有验证过**，5a 就是第一次实际运行。如果镜像发布失败，就停下来回来找负责人：改成在 WSL 里运行 CDK 的备选做法需要负责人决定，不要自行改。

5a 部署完成后依次检查：

1. 堆栈输出 `ServiceEndpoint` 是裸主机名（没有 `https://`，没有路径）。堆栈在监听规则的主机条件和 Cognito 回调地址里会自动去掉 `https://` 前缀和路径，但输出里带了前缀说明属性格式和预期不同，也要告诉负责人。
2. 任务一直卡在拉取镜像，或 10 分钟内没有变为健康：停下，回来找负责人，不要重试部署。

主机名或回调地址的问题在 5b 就会暴露（登录跳转失败或回调被拒），不用等到 5c。

5b 说明：堆栈给 ALB 安全组加了一条出站 TCP 443 规则，因为 Express Mode 的 ALB 安全组默认只允许出站到自己和任务的 8000 端口；2026-12-09 首次真实部署时登录回调因此返回 500。

这条规则放行的是 ALB 到任意公网地址的 TCP 443，不只到 Cognito：Cognito 令牌端点没有固定 IP 段，安全组又不能按域名放行。用意是让 ALB 在登录回调时访问 Cognito 的令牌和用户信息接口。ALB 本身只转发到任务和调用 Cognito，不会主动访问别的地址。

在 5b、5c 的两次部署之后和 5d 之后，各做一次只读检查，确认这条规则还在（安全组 ID 从 ALB 读出，不写死）：

```powershell
$lbArn = aws elbv2 describe-load-balancers --region us-east-1 --query "LoadBalancers[?starts_with(LoadBalancerName, 'ecs-express-gateway-alb')].LoadBalancerArn | [0]" --output text
$sgId = aws elbv2 describe-load-balancers --region us-east-1 --load-balancer-arns $lbArn --query "LoadBalancers[0].SecurityGroups[0]" --output text
aws ec2 describe-security-groups --region us-east-1 --group-ids $sgId --query "SecurityGroups[0].IpPermissionsEgress[?FromPort==``443`` && ToPort==``443``]"
```

通过条件：输出里有一条 `IpProtocol` 为 `tcp`、端口 443、`CidrIp` 为 `0.0.0.0/0` 的规则。如果账号里有多个 `ecs-express-gateway-alb` 开头的负载均衡器，改用堆栈资源里的那个。规则不在（Express Mode 在服务更新时改写了安全组）：停下，不要手工加规则，也不要继续 5d，回来找负责人决定。手工加规则会和堆栈定义不一致，下一次部署时状态不可预期。

## 切片与部署命令

切片由 CDK 上下文 `slice` 决定，默认值 `container` 写在 `cdk.json`。顺序必须是 5a、5b、5c、5d：入口认证先于 Bedrock 权限，避免公网上没有保护又能产生模型费用。

在 `infra/` 目录下运行：

| 步骤 | 命令 | 通过条件 |
|---|---|---|
| 合成 | `npx aws-cdk@2.1149.0 synth -c slice=bedrock` | 成功；模板里没有 `AKIA`，`APP_MODE` 只有 `demo` |
| 5a 只有容器（先读上面“5a 的额外检查和停下条件”） | `npx aws-cdk@2.1149.0 deploy -c slice=container` | 10 分钟内完成；目标组健康数为 1；地址的 `/healthz` 返回 `ok` |
| 5b 加登录 | `npx aws-cdk@2.1149.0 deploy -c slice=auth`，然后设密码（见下） | 不带登录访问被重定向到 Cognito；错误密码失败；正确密码登录后页面列出 5 个身份，且正确密码登录后不出现 500 |
| 5c 验证认证不被覆盖 | `npx aws-cdk@2.1149.0 deploy -c slice=auth -c log_level=DEBUG`，验证后用 `-c log_level=INFO` 再部署一次 | 认证仍然生效，且 ALB 安全组上的出站 443 规则在服务更新后仍在；不通过就停下回来问（已知风险 1） |
| 5d 加 Bedrock | `npx aws-cdk@2.1149.0 deploy -c slice=bedrock` | 登录后发一句需要模型的话，`status` 为 `completed` 且 `trace.result_code` 为 `OK`、`trace.rule_version` 含 `us.amazon.nova-pro-v1:0`；再做一次上面的出站 443 规则检查，规则仍在 |

设置 `demo` 用户的密码（用户池 ID 取自堆栈输出 `UserPoolId`）。密码不要写进脚本、文件或命令历史记录。下面的做法让 `Read-Host -AsSecureString` 在提示符下读入密码（输入不回显，也不进历史），只在当前会话里转成明文放进变量，命令行里写的是变量名 `$plain`，PSReadLine 记录的是这几个字符，不是密码本身；用完立刻清掉变量：

```powershell
$secure = Read-Host -AsSecureString "demo 用户的新密码（至少 16 位）"
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    aws cognito-idp admin-set-user-password --region us-east-1 --user-pool-id <UserPoolId> --username demo --password $plain --permanent
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    Remove-Variable plain, secure, bstr -ErrorAction SilentlyContinue
}
```

选用变量展开而不是临时 `--cli-input-json` 文件，是因为后者要把明文密码写到磁盘上，即使马上删除也会在磁盘上留下一小段时间；变量展开只在进程内存里和这一条 `aws` 子进程的命令行里存在，本机只有你一个用户。PSReadLine 历史文件位置用 `(Get-PSReadLineOption).HistorySavePath` 查看；执行后可以打开它确认里面没有密码。

没有 `default VPC` 上下文时，堆栈在部署时查找默认 VPC（只读查询，结果缓存到被 git 忽略的 `cdk.context.json`）。离线合成可以传 `-c vpc_id=vpc-xxxx -c public_subnet_ids=subnet-aaa,subnet-bbb`。

## 冒烟检查（部署后，带登录态）

带登录态的方法：在浏览器里登录后操作页面；命令行检查用浏览器里的认证 Cookie，Cookie 只放在当前会话的环境变量里，不写进任何记录。

1. 公网地址的 `/healthz` 返回 200，`status` 为 `ok`，`rule_version` 为 `CS-DEC-V1`。
2. `/api/demo/identities` 返回 5 个身份，页面能打开。
3. 以 OW-A1 和 V-A01 模拟登录发一句需要模型的话，返回 `status` 为 `completed`，且 `trace.result_code` 为 `OK`（不是 `MODEL_ERROR`、`MODEL_TIMEOUT` 等降级结果码）；在日志组里按该回合的 `trace_id` 找到这一行，其 `result_code` 也是 `OK`。
4. 不带登录态请求任一路径，被重定向到 Cognito 登录页，不返回业务内容。
5. `/api/test/reset`、`/api/test/counters` 返回“未找到”。
6. 超过 2000 字符的消息返回校验错误。
7. 同时发 5 个演示回合，全部 `completed`。
8. 手动停掉运行的任务，5 分钟内 `/healthz` 恢复 `ok`。
9. `http://` 访问被拒绝或跳转到 `https://`，不返回页面内容。

## 打标签

冒烟检查全部通过之后，打在实际部署的那个提交上，再推送：

```powershell
git tag -a v0.2.0 -m 'model=us.amazon.nova-pro-v1:0 rule_version=CS-DEC-V1 target=cloud-demo'
git push origin v0.2.0
```

部署记录里写：标签、提交、模型、规则版本、地址、各步结果和时间、演示结束日期。记录里不能有密码和 Cookie。

## 删除（止损手段）

部署失败、资源不全时也能执行：

```powershell
npx aws-cdk@2.1149.0 destroy -c slice=bedrock
```

然后按统一标签查询残留，结果应为 0：

```powershell
aws resourcegroupstaggingapi get-resources --region us-east-1 --tag-filters Key=Project,Values=auto-cs-demo --query "ResourceTagMappingList[].ResourceARN"
```

CDK 引导仓库（`cdk-hnb659fds-container-assets-<账号>-us-east-1`）里本环境的镜像可以手动清理；引导资源本身保留。

## 演示结束日期

演示结束日期：`____-__-__`（部署时由负责人填写，结束当天执行删除）。

## 费用估算

固定部分（不含 Bedrock）每天约 1.3 美元，按 3 天演示约 4 美元；忘了删除的话每月约 40 美元。构成：ALB 约 0.6 美元/天、Fargate 0.25 vCPU / 0.5 GB 一个任务约 0.3 美元/天、公网 IPv4 地址约 0.36 美元/天；Cognito 在免费额度内；日志保留 3 天。Bedrock 按令牌计费，正常演示每天几分钱，没有费用上限。明细见 infrastructure-design 的 `infrastructure-specification.md`。

## 本机测试

```powershell
python -m pytest infra/tests -q -c infra/pytest.ini
python -m pytest infra/tests -q -c infra/pytest.ini --cov=infra/cs_demo --cov=infra/scripts --cov-report=term-missing --cov-fail-under=80
```

本机构建镜像（只构建，不推送）：

```powershell
infra\scripts\wsl-docker.cmd build --platform linux/amd64 -t auto-cs-demo:local -f D:\git_repo\auto-cs-assistant\Dockerfile D:\git_repo\auto-cs-assistant
```
