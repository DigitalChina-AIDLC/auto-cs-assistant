"""云端演示堆栈：ECS Express Mode + Cognito 登录 + 最小权限角色。

切片开关（CDK 上下文 `slice`，写在 cdk.json，部署时用 `-c slice=...` 覆盖）：
- container：只有容器服务和日志组，没有登录、没有 Bedrock 权限（5a）
- auth：加 Cognito 登录与 ALB 认证规则（5b）
- bedrock：再加任务角色的两条 Bedrock 权限语句（5d）

设计依据：construction/infrastructure-design/infrastructure-specification.md、
nfr-design/security-design.md。
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import (
    Aws,
    CfnOutput,
    Fn,
    RemovalPolicy,
    Stack,
    Tags,
)
from aws_cdk import (
    aws_cognito as cognito,
)
from aws_cdk import (
    aws_ec2 as ec2,
)
from aws_cdk import (
    aws_ecr_assets as ecr_assets,
)
from aws_cdk import (
    aws_ecs as ecs,
)
from aws_cdk import (
    aws_elasticloadbalancingv2 as elbv2,
)
from aws_cdk import (
    aws_iam as iam,
)
from aws_cdk import (
    aws_logs as logs,
)
from constructs import Construct

# 演示模式是代码常量：不读上下文、不读环境变量，公网部署只能是演示模式（project.md 的约束）。
APP_MODE = "demo"
REGION = "us-east-1"
MODEL_ID = "us.amazon.nova-pro-v1:0"
FOUNDATION_MODEL_ID = "amazon.nova-pro-v1:0"
# 跨区域推理配置文件 us.amazon.nova-pro-v1:0 会路由到这三个区域的基础模型（NFR1.7）。
ROUTED_REGIONS = ("us-east-1", "us-west-2", "us-east-2")
CONTAINER_PORT = 8000
SLICES = ("container", "auth", "bedrock")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
REPO_ROOT = Path(__file__).resolve().parents[2]

# Express Mode 基础设施角色的 AWS 托管策略（已按 AWS 托管策略参考文档核对，路径含 service-role/）：
# https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonECSInfrastructureRoleforExpressGatewayServices.html
INFRA_POLICY_ARN = (
    "arn:aws:iam::aws:policy/service-role/AmazonECSInfrastructureRoleforExpressGatewayServices"
)


def bare_host(endpoint: str) -> str:
    """去掉服务地址可能带的 `https://` 前缀和路径，只留主机名（无论有没有前缀都成立）。

    CloudFormation 没有“取最后一个元素”，用一个固定位置的办法：
    把地址拼成 `<地址>://<地址>` 再按 `://` 拆分，第 2 个元素（下标 1）总是主机名部分：
    无前缀 `h` 得 [h, h]；有前缀 `https://h` 得 [https, h, https, h]。
    最后再按 `/` 拆分取第一段，去掉可能的路径。
    """
    doubled = Fn.join("", [endpoint, "://", endpoint])
    host_and_path = Fn.select(1, Fn.split("://", doubled))
    return Fn.select(0, Fn.split("/", host_and_path))


class AutoCsDemoStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        slice_name = self.node.try_get_context("slice") or "container"
        if slice_name not in SLICES:
            raise ValueError(f"slice 取值无效：{slice_name}，可选 {', '.join(SLICES)}")
        log_level = str(self.node.try_get_context("log_level") or "INFO").upper()
        if log_level not in LOG_LEVELS:
            raise ValueError(f"log_level 取值无效：{log_level}，可选 {', '.join(LOG_LEVELS)}")
        with_auth = slice_name in ("auth", "bedrock")
        with_bedrock = slice_name == "bedrock"

        # --- 镜像资产：synth 时不构建，部署时由 CDK_DOCKER 指向的包装程序构建并推送 ---
        image = ecr_assets.DockerImageAsset(
            self,
            "Image",
            directory=str(REPO_ROOT),
            file="Dockerfile",
            platform=ecr_assets.Platform.LINUX_AMD64,
        )

        # --- 日志组：显式创建，保留 3 天，随堆栈删除 ---
        log_group = logs.LogGroup(
            self,
            "AppLogs",
            retention=logs.RetentionDays.THREE_DAYS,
            removal_policy=RemovalPolicy.DESTROY,
        )

        # --- 任务执行角色：只拉本镜像、写本日志组 ---
        execution_role = iam.Role(
            self,
            "ExecutionRole",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
        )
        image.repository.grant_pull(execution_role)
        log_group.grant_write(execution_role)

        # --- 任务角色：容器里的应用用它调用 AWS；bedrock 切片之前没有任何权限 ---
        task_role = iam.Role(
            self, "TaskRole", assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com")
        )
        if with_bedrock:
            profile_arn = f"arn:aws:bedrock:{REGION}:{self.account}:inference-profile/{MODEL_ID}"
            # 语句 1：只能调用这一个推理配置文件。
            task_role.add_to_policy(
                iam.PolicyStatement(
                    sid="InvokeInferenceProfile",
                    actions=["bedrock:InvokeModel"],
                    resources=[profile_arn],
                )
            )
            # 语句 2：只允许经由该配置文件到达三个区域的同一个基础模型。
            task_role.add_to_policy(
                iam.PolicyStatement(
                    sid="InvokeRoutedFoundationModel",
                    actions=["bedrock:InvokeModel"],
                    resources=[
                        f"arn:aws:bedrock:{region}::foundation-model/{FOUNDATION_MODEL_ID}"
                        for region in ROUTED_REGIONS
                    ],
                    conditions={"StringEquals": {"bedrock:InferenceProfileArn": profile_arn}},
                )
            )

        # --- Express Mode 基础设施角色：ECS 用它创建并管理 ALB、目标组、安全组等 ---
        infra_role = iam.Role(
            self,
            "InfrastructureRole",
            assumed_by=iam.ServicePrincipal("ecs.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_managed_policy_arn(
                    self, "InfraManagedPolicy", INFRA_POLICY_ARN
                )
            ],
        )

        # --- 网络：默认 VPC 的公有子网，不建 NAT 网关 ---
        # 上下文 vpc_id 与 public_subnet_ids 优先（测试和离线 synth 用）；
        # 没有就在部署时查找默认 VPC（只读查询，结果缓存在 cdk.context.json）。
        vpc_id = self.node.try_get_context("vpc_id")
        subnet_ids = self.node.try_get_context("public_subnet_ids")
        if isinstance(subnet_ids, str):  # 命令行传入时写成逗号分隔的字符串
            subnet_ids = [s.strip() for s in subnet_ids.split(",") if s.strip()]
        if not (vpc_id and subnet_ids):
            vpc = ec2.Vpc.from_lookup(self, "DefaultVpc", is_default=True)
            vpc_id = vpc.vpc_id
            subnet_ids = [s.subnet_id for s in vpc.public_subnets]

        task_sg = ec2.CfnSecurityGroup(
            self,
            "TaskSecurityGroup",
            group_description="auto-cs-demo task: allow 8000 from the Express Mode ALB only",
            vpc_id=vpc_id,
        )

        env_vars = {
            "APP_MODE": APP_MODE,
            "PORT": str(CONTAINER_PORT),
            "AWS_REGION": REGION,
            "BEDROCK_MODEL_ID": MODEL_ID,
            "LOG_LEVEL": log_level,
        }

        # --- Express Mode 服务 ---
        # 属性名已对照 aws-cdk-lib 2.278.0 的 aws_ecs.CfnExpressGatewayService 核对。
        # 注意：Express Mode 的网络配置只有 subnets 与 security_groups，没有“分配公网 IP”开关；
        # 任务放在默认 VPC 的公有子网里，由 Express Mode 管理公网访问（与计划的差异，见总结）。
        service = ecs.CfnExpressGatewayService(
            self,
            "Service",
            infrastructure_role_arn=infra_role.role_arn,
            execution_role_arn=execution_role.role_arn,
            task_role_arn=task_role.role_arn,
            cpu="256",
            memory="512",
            health_check_path="/healthz",
            network_configuration=ecs.CfnExpressGatewayService.ExpressGatewayServiceNetworkConfigurationProperty(
                subnets=list(subnet_ids),
                security_groups=[task_sg.attr_group_id],
            ),
            scaling_target=ecs.CfnExpressGatewayService.ExpressGatewayScalingTargetProperty(
                min_task_count=1, max_task_count=1
            ),
            primary_container=ecs.CfnExpressGatewayService.ExpressGatewayContainerProperty(
                image=image.image_uri,
                container_port=CONTAINER_PORT,
                aws_logs_configuration=ecs.CfnExpressGatewayService.ExpressGatewayServiceAwsLogsConfigurationProperty(
                    log_group=log_group.log_group_name, log_stream_prefix="app"
                ),
                environment=[
                    ecs.CfnExpressGatewayService.KeyValuePairProperty(name=k, value=v)
                    for k, v in env_vars.items()
                ],
            ),
            tags=[
                {"key": "Project", "value": "auto-cs-demo"},
                {"key": "Environment", "value": "cloud-demo"},
            ],
        )
        service.node.add_dependency(log_group)

        # 任务只接受来自 Express Mode 管理的 ALB 安全组的 8000 端口入站。
        # 属性返回的是安全组 ARN（arn:...:security-group/sg-xxx），取最后一段作为 ID。
        alb_sg_arn = Fn.select(
            0,
            service.attr_ecs_managed_resource_arns_ingress_path_load_balancer_security_groups,
        )
        alb_sg_id = Fn.select(1, Fn.split("/", alb_sg_arn))
        ec2.CfnSecurityGroupIngress(
            self,
            "TaskIngressFromAlb",
            group_id=task_sg.attr_group_id,
            ip_protocol="tcp",
            from_port=CONTAINER_PORT,
            to_port=CONTAINER_PORT,
            source_security_group_id=alb_sg_id,
            description="8000 from the Express Mode ALB",
        )

        # --- Cognito 登录（auth、bedrock 切片）---
        if with_auth:
            # Express Mode 的 ALB 安全组默认只允许出站到自己和任务的 8000 端口，
            # ALB 登录回调时访问不了 Cognito 令牌接口（部署第 5b 步发现，回调返回 500）。
            # 由堆栈自己拥有一条出站 HTTPS 规则；入站不变。
            ec2.CfnSecurityGroupEgress(
                self,
                "AlbEgressToCognito",
                group_id=alb_sg_id,
                ip_protocol="tcp",
                from_port=443,
                to_port=443,
                cidr_ip="0.0.0.0/0",
                # EC2 安全组规则说明只接受 ASCII 字符，所以这里写英文。
                description="HTTPS from the ALB to the Cognito token endpoint during login",
            )
            self._add_auth(service)

        CfnOutput(self, "ServiceEndpoint", value=service.attr_endpoint)
        CfnOutput(self, "LogGroupName", value=log_group.log_group_name)

        Tags.of(self).add("Project", "auto-cs-demo")
        Tags.of(self).add("Environment", "cloud-demo")

    def _add_auth(self, service: ecs.CfnExpressGatewayService) -> None:
        endpoint = bare_host(service.attr_endpoint)

        pool = cognito.UserPool(
            self,
            "UserPool",
            self_sign_up_enabled=False,
            password_policy=cognito.PasswordPolicy(min_length=16),
            removal_policy=RemovalPolicy.DESTROY,
        )
        # 域名前缀要全局唯一：用堆栈 ID 的第一段，不泄露账号号。
        stack_guid = Fn.select(0, Fn.split("-", Fn.select(2, Fn.split("/", Aws.STACK_ID))))
        domain_prefix = Fn.join("-", ["auto-cs-demo", stack_guid])
        domain = pool.add_domain(
            "Domain",
            cognito_domain=cognito.CognitoDomainOptions(domain_prefix=domain_prefix),
        )
        client = pool.add_client(
            "AlbClient",
            generate_secret=True,
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[cognito.OAuthScope.OPENID],
                callback_urls=[Fn.join("", ["https://", endpoint, "/oauth2/idpresponse"])],
            ),
            supported_identity_providers=[cognito.UserPoolClientIdentityProvider.COGNITO],
        )
        client.node.add_dependency(service)
        # 用户 demo 不设密码、不发邀请邮件；密码部署后用 admin-set-user-password 设置。
        cognito.CfnUserPoolUser(
            self,
            "DemoUser",
            user_pool_id=pool.user_pool_id,
            username="demo",
            message_action="SUPPRESS",
        )

        # 堆栈自己拥有一条监听规则，优先级数字小于 Express Mode 自建的规则：先认证再转发。
        # 已知风险 1 的第一种做法：数字 1 是否与 Express Mode 的规则冲突，在部署第 5c 步验证。
        listener_arn = service.attr_ecs_managed_resource_arns_ingress_path_listener_arn
        target_group_arn = Fn.select(
            0, service.attr_ecs_managed_resource_arns_ingress_path_target_group_arns
        )
        elbv2.CfnListenerRule(
            self,
            "AuthRule",
            listener_arn=listener_arn,
            priority=1,
            conditions=[
                elbv2.CfnListenerRule.RuleConditionProperty(
                    field="host-header",
                    host_header_config=elbv2.CfnListenerRule.HostHeaderConfigProperty(
                        values=[endpoint]
                    ),
                )
            ],
            actions=[
                elbv2.CfnListenerRule.ActionProperty(
                    type="authenticate-cognito",
                    order=1,
                    authenticate_cognito_config=elbv2.CfnListenerRule.AuthenticateCognitoConfigProperty(
                        user_pool_arn=pool.user_pool_arn,
                        user_pool_client_id=client.user_pool_client_id,
                        user_pool_domain=domain.domain_name,
                        on_unauthenticated_request="authenticate",
                        scope="openid",
                    ),
                ),
                elbv2.CfnListenerRule.ActionProperty(
                    type="forward", order=2, target_group_arn=target_group_arn
                ),
            ],
        )

        CfnOutput(self, "UserPoolId", value=pool.user_pool_id)
