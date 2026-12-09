"""autocs workshop 演示的 CDK 应用（us-east-1，只有 dev）。

用法（在 infra/ 目录）：
  npx cdk deploy AutocsDemo-dev -c allowedCidr=<你的公网 IP>/32
  npx cdk destroy AutocsDemo-dev

依据：operation/deployment-execution/deployment-log.md“方案变更：workshop 演示”。
"""

from __future__ import annotations

import os

import aws_cdk as cdk
from stacks.demo import DemoStack

app = cdk.App()
env_name = "dev"
model_id = str(app.node.try_get_context("modelId"))
allowed_cidr = str(app.node.try_get_context("allowedCidr") or "")
if not allowed_cidr:
    raise ValueError(
        "请用 -c allowedCidr=<IP>/32[,<IP>/32] 指定允许访问演示页的来源地址；"
        "公网开放需显式传 0.0.0.0/0"
    )
if "0.0.0.0/0" in allowed_cidr:
    print("提示：演示页对公网开放，需用演示密码登录后才能对话；密码在 Secrets Manager。")

aws_env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
    region=os.environ.get("CDK_DEFAULT_REGION", "us-east-1"),
)
DemoStack(
    app,
    f"AutocsDemo-{env_name}",
    env_name=env_name,
    model_id=model_id,
    allowed_cidr=allowed_cidr,
    env=aws_env,
)
cdk.Tags.of(app).add("project", "autocs")
cdk.Tags.of(app).add("env", env_name)
app.synth()
