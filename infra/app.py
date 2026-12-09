"""CDK 应用入口：一个应用、一个堆栈。账号由部署凭证决定，区域固定 us-east-1。"""

import os

import aws_cdk as cdk

from cs_demo.stack import REGION, AutoCsDemoStack

app = cdk.App()
AutoCsDemoStack(
    app,
    "AutoCsDemoStack",
    env=cdk.Environment(account=os.environ.get("CDK_DEFAULT_ACCOUNT"), region=REGION),
)
cdk.Tags.of(app).add("Project", "auto-cs-demo")
cdk.Tags.of(app).add("Environment", "cloud-demo")
app.synth()
