"""AutocsDemo-<env>：workshop 演示用的单台 EC2。

一个进程运行 `python -m autocs_conversation.local_app`：对话服务、工具服务（进程内）、演示页，
车辆、车况、缓存、回合计数和工单都在内存里，知识检索用包内的条款文件，模型调用 Bedrock Nova。
- 网络：默认 VPC 的公有子网，带公网 IP；不建 VPC、NAT、终端节点。
- 入站：只开放 8000 端口给 allowedCidr（安全组）；不开 SSH，登录用 SSM Session Manager。
- 权限：实例角色只有 SSM 登录和调用一个 Nova 模型的权限，实例上没有访问密钥。
- 代码：仓库打包成 CDK 资产上传到引导桶，实例启动时下载安装；代码变化会替换实例。
- 登录：登录页列出 LOGIN_USERS，演示密码由 Secrets Manager 生成。
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import CfnOutput, CfnTag, RemovalPolicy, Stack
from aws_cdk import aws_ec2 as ec2
from aws_cdk import aws_iam as iam
from aws_cdk import aws_s3_assets as assets
from aws_cdk import aws_secretsmanager as sm
from constructs import Construct

REPO_ROOT = Path(__file__).resolve().parents[2]
PORT = 8000
# 登录页上的演示用户：王女士（三台车）、赵先生（网约车，故障灯亮）、张女士（华南区域，另一租户）
LOGIN_USERS = "OW-A1,OW-A5,OW-B1"
APP_DIR = "/opt/autocs"
ASSET_EXCLUDES = [
    ".git", ".kiro", "aidlc", "eval-out", "infra", "tests", "node_modules",
    "汽车行业智能客服系统", "**/__pycache__", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "**/*.egg-info", "cdk.out*", ".venv", "AGENTS.md",
]


class DemoStack(Stack):
    def __init__(
        self,
        scope: Construct,
        cid: str,
        *,
        env_name: str,
        model_id: str,
        allowed_cidr: str,
        **kwargs: object,
    ) -> None:
        super().__init__(scope, cid, **kwargs)  # type: ignore[arg-type]

        vpc = ec2.Vpc.from_lookup(self, "DefaultVpc", is_default=True)
        sg = ec2.SecurityGroup(
            self, "DemoSg", vpc=vpc, description="autocs workshop demo", allow_all_outbound=True
        )
        for cidr in [c.strip() for c in allowed_cidr.split(",") if c.strip()]:
            sg.add_ingress_rule(ec2.Peer.ipv4(cidr), ec2.Port.tcp(PORT), "demo page and /chat")

        role = iam.Role(
            self,
            "DemoRole",
            assumed_by=iam.ServicePrincipal("ec2.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("AmazonSSMManagedInstanceCore")
            ],
        )
        is_profile = model_id.startswith(("us.", "global."))
        model_name = model_id.split(".", 1)[1] if is_profile else model_id
        role.add_to_policy(
            iam.PolicyStatement(
                actions=["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
                resources=[
                    f"arn:aws:bedrock:{self.region}:{self.account}:inference-profile/{model_id}",
                    f"arn:aws:bedrock:*::foundation-model/{model_name}",
                ],
            )
        )

        # 演示登录的统一密码：由 Secrets Manager 生成，不出现在模板、用户数据或代码里。
        password = sm.Secret(
            self,
            "DemoPassword",
            secret_name=f"autocs/{env_name}/demo-login-password",
            generate_secret_string=sm.SecretStringGenerator(
                password_length=12, exclude_punctuation=True, include_space=False
            ),
            removal_policy=RemovalPolicy.DESTROY,
        )
        password.grant_read(role)

        code = assets.Asset(self, "Code", path=str(REPO_ROOT), exclude=ASSET_EXCLUDES)
        code.grant_read(role)

        user_data = ec2.UserData.for_linux()
        zip_path = user_data.add_s3_download_command(
            bucket=code.bucket, bucket_key=code.s3_object_key, local_file="/tmp/autocs.zip"
        )
        user_data.add_commands(
            "set -euxo pipefail",
            "dnf install -y python3.12 python3.12-pip unzip",
            "id autocs || useradd --system --create-home autocs",
            f"rm -rf {APP_DIR} && mkdir -p {APP_DIR}",
            f"unzip -q {zip_path} -d {APP_DIR}",
            f"python3.12 -m venv {APP_DIR}/venv",
            f"{APP_DIR}/venv/bin/pip install --quiet {APP_DIR}",
            f"chown -R autocs:autocs {APP_DIR}",
            "cat > /etc/systemd/system/autocs.service <<'EOF'",
            "[Unit]",
            "Description=autocs workshop demo",
            "After=network-online.target",
            "[Service]",
            "User=autocs",
            f"WorkingDirectory={APP_DIR}",
            f"Environment=AUTOCS_MODEL_ID={model_id}",
            f"Environment=AWS_REGION={self.region}",
            f"Environment=AUTOCS_ENV={env_name}",
            "Environment=AUTOCS_FIXTURE=demo",
            "Environment=AUTOCS_INTENT_MODE=hybrid",
            "Environment=AUTOCS_REPLY_POLISH=full",
            "Environment=AUTOCS_FOLLOWUPS=on",
            "Environment=AUTOCS_SHOW_DEMO_PASSWORD=on",
            f"Environment=AUTOCS_HISTORY_FILE={APP_DIR}/data/chat-history.json",
            f"Environment=AUTOCS_LOGIN_USERS={LOGIN_USERS}",
            f"Environment=AUTOCS_DEMO_PASSWORD_SECRET={password.secret_name}",
            f"ExecStart={APP_DIR}/venv/bin/python -m autocs_conversation.local_app"
            f" --host 0.0.0.0 --port {PORT} --static {APP_DIR}/web/demo",
            "Restart=always",
            "RestartSec=3",
            "[Install]",
            "WantedBy=multi-user.target",
            "EOF",
            "systemctl daemon-reload",
            "systemctl enable --now autocs.service",
        )

        instance = ec2.Instance(
            self,
            "Demo",
            instance_name=f"autocs-demo-{env_name}",
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC),
            associate_public_ip_address=True,
            instance_type=ec2.InstanceType("t4g.small"),
            machine_image=ec2.MachineImage.latest_amazon_linux2023(
                cpu_type=ec2.AmazonLinuxCpuType.ARM_64
            ),
            security_group=sg,
            role=role,
            user_data=user_data,
            user_data_causes_replacement=True,
            require_imdsv2=True,
            block_devices=[
                ec2.BlockDevice(
                    device_name="/dev/xvda",
                    volume=ec2.BlockDeviceVolume.ebs(
                        8, encrypted=True, volume_type=ec2.EbsDeviceVolumeType.GP3
                    ),
                )
            ],
        )

        # 固定公网地址：实例因代码更新被替换时，地址保持不变
        eip = ec2.CfnEIP(self, "DemoIp", tags=[CfnTag(key="Name", value=f"autocs-demo-{env_name}")])
        ec2.CfnEIPAssociation(
            self, "DemoIpAssoc", allocation_id=eip.attr_allocation_id,
            instance_id=instance.instance_id,
        )

        CfnOutput(self, "InstanceId", value=instance.instance_id)
        CfnOutput(self, "DemoUrl", value=f"http://{eip.attr_public_ip}:{PORT}/")
        CfnOutput(self, "AllowedCidr", value=allowed_cidr)
        CfnOutput(self, "PasswordSecret", value=password.secret_name)
