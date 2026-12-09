"""CDK 断言测试：不连 AWS，默认 VPC 用固定的测试上下文，账号号用 123456789012。"""

import json
from functools import cache

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template

from cs_demo.stack import AutoCsDemoStack

ACCOUNT = "123456789012"
PROFILE_ARN = f"arn:aws:bedrock:us-east-1:{ACCOUNT}:inference-profile/us.amazon.nova-pro-v1:0"


@cache
def _template(slice_name: str, log_level: str = "INFO", app_mode: str = "") -> dict:
    context = {
        "slice": slice_name,
        "log_level": log_level,
        "vpc_id": "vpc-0123456789abcdef0",
        "public_subnet_ids": ["subnet-0aaa", "subnet-0bbb"],
        "aws:cdk:disable-asset-staging": True,
    }
    if app_mode:
        context["APP_MODE"] = app_mode  # 故意传入，断言不会生效
    app = cdk.App(context=context)
    stack = AutoCsDemoStack(app, "T", env=cdk.Environment(account=ACCOUNT, region="us-east-1"))
    cdk.Tags.of(app).add("Project", "auto-cs-demo")
    return Template.from_stack(stack).to_json()


def _resources(tpl: dict, rtype: str) -> dict:
    return {k: v for k, v in tpl["Resources"].items() if v["Type"] == rtype}


def _env(tpl: dict) -> dict:
    (svc,) = _resources(tpl, "AWS::ECS::ExpressGatewayService").values()
    pairs = svc["Properties"]["PrimaryContainer"]["Environment"]
    return {p["Name"]: p["Value"] for p in pairs}


def _task_role_statements(tpl: dict) -> list:
    statements = []
    for policy in _resources(tpl, "AWS::IAM::Policy").values():
        roles = policy["Properties"]["Roles"]
        if any("TaskRole" in json.dumps(r) for r in roles):
            statements += policy["Properties"]["PolicyDocument"]["Statement"]
    return statements


@pytest.mark.parametrize("slice_name", ["container", "auth", "bedrock"])
def test_single_service_with_one_task(slice_name):
    tpl = _template(slice_name)
    (svc,) = _resources(tpl, "AWS::ECS::ExpressGatewayService").values()
    props = svc["Properties"]
    assert props["ScalingTarget"]["MinTaskCount"] == 1
    assert props["ScalingTarget"]["MaxTaskCount"] == 1
    assert props["Cpu"] == "256" and props["Memory"] == "512"
    assert props["HealthCheckPath"] == "/healthz"
    assert props["PrimaryContainer"]["ContainerPort"] == 8000


def test_app_mode_is_always_demo():
    assert _env(_template("bedrock", app_mode="production"))["APP_MODE"] == "demo"
    assert _env(_template("container"))["APP_MODE"] == "demo"


def test_model_region_and_log_level():
    env = _env(_template("container"))
    assert env["BEDROCK_MODEL_ID"] == "us.amazon.nova-pro-v1:0"
    assert env["AWS_REGION"] == "us-east-1"
    assert env["LOG_LEVEL"] == "INFO"
    assert _env(_template("container", log_level="DEBUG"))["LOG_LEVEL"] == "DEBUG"


def test_invalid_slice_and_log_level_rejected():
    for context in ({"slice": "nope"}, {"log_level": "TRACE"}):
        app = cdk.App(context={"vpc_id": "vpc-1", "public_subnet_ids": ["s-1"], **context})
        with pytest.raises(ValueError):
            AutoCsDemoStack(app, "Bad")


def _iam_resources(tpl: dict) -> dict:
    return {k: v for k, v in tpl["Resources"].items() if v["Type"].startswith("AWS::IAM::")}


def _statements_of(resource: dict) -> list:
    """一个 IAM 资源里的全部权限语句：角色的内联策略、Policy、ManagedPolicy。"""
    props = resource["Properties"]
    docs = [props["PolicyDocument"]] if "PolicyDocument" in props else []
    docs += [p["PolicyDocument"] for p in props.get("Policies", [])]
    statements = []
    for doc in docs:
        statement = doc["Statement"]
        statements += statement if isinstance(statement, list) else [statement]
    return statements


def _has_bedrock_action(statement: dict) -> bool:
    actions = statement.get("Action", [])
    actions = [actions] if isinstance(actions, str) else actions
    return any(a.startswith("bedrock:") for a in actions)


@pytest.mark.parametrize("slice_name", ["container", "auth"])
def test_no_bedrock_permission_before_bedrock_slice(slice_name):
    iam_resources = _iam_resources(_template(slice_name))
    assert iam_resources  # 确实扫到了 IAM 资源
    for logical_id, resource in iam_resources.items():
        assert "bedrock:" not in json.dumps(resource), logical_id


def test_bedrock_actions_only_in_task_role_statements():
    tpl = _template("bedrock")
    holders = []
    for logical_id, resource in _iam_resources(tpl).items():
        count = sum(_has_bedrock_action(s) for s in _statements_of(resource))
        if count:
            holders.append((logical_id, count))
        else:
            assert "bedrock:" not in json.dumps(resource), logical_id
    assert len(holders) == 1
    logical_id, count = holders[0]
    assert "TaskRole" in logical_id
    assert count == 2


def test_bedrock_slice_has_exactly_two_scoped_statements():
    statements = _task_role_statements(_template("bedrock"))
    assert len(statements) == 2
    first, second = statements
    assert first["Action"] == "bedrock:InvokeModel"
    assert first["Resource"] == PROFILE_ARN
    assert second["Action"] == "bedrock:InvokeModel"
    assert sorted(second["Resource"]) == sorted(
        f"arn:aws:bedrock:{r}::foundation-model/amazon.nova-pro-v1:0"
        for r in ("us-east-1", "us-west-2", "us-east-2")
    )
    assert second["Condition"] == {"StringEquals": {"bedrock:InferenceProfileArn": PROFILE_ARN}}
    assert "*" not in json.dumps(statements)


def test_log_group_retention_removal_and_container_wiring():
    tpl = _template("container")
    (group,) = _resources(tpl, "AWS::Logs::LogGroup").values()
    assert group["Properties"]["RetentionInDays"] == 3
    assert group["DeletionPolicy"] == "Delete"
    (svc,) = _resources(tpl, "AWS::ECS::ExpressGatewayService").values()
    logs_cfg = svc["Properties"]["PrimaryContainer"]["AwsLogsConfiguration"]
    assert "AppLogs" in json.dumps(logs_cfg["LogGroup"])


def test_container_slice_has_no_cognito_or_auth_rule():
    tpl = _template("container")
    for rtype in (
        "AWS::Cognito::UserPool",
        "AWS::Cognito::UserPoolClient",
        "AWS::ElasticLoadBalancingV2::ListenerRule",
    ):
        assert not _resources(tpl, rtype)


def test_auth_slice_resources_and_action_order():
    tpl = _template("auth")
    (pool,) = _resources(tpl, "AWS::Cognito::UserPool").values()
    assert pool["Properties"]["AdminCreateUserConfig"]["AllowAdminCreateUserOnly"] is True
    assert pool["Properties"]["Policies"]["PasswordPolicy"]["MinimumLength"] >= 16
    assert len(_resources(tpl, "AWS::Cognito::UserPoolDomain")) == 1
    (client,) = _resources(tpl, "AWS::Cognito::UserPoolClient").values()
    assert client["Properties"]["GenerateSecret"] is True
    assert json.dumps(client["Properties"]["CallbackURLs"]).endswith('/oauth2/idpresponse"]]}]')
    (user,) = _resources(tpl, "AWS::Cognito::UserPoolUser").values()
    assert user["Properties"]["Username"] == "demo"
    assert "UserAttributes" not in user["Properties"]
    assert "password" not in json.dumps(user["Properties"]).lower()
    (rule,) = _resources(tpl, "AWS::ElasticLoadBalancingV2::ListenerRule").values()
    actions = sorted(rule["Properties"]["Actions"], key=lambda a: a["Order"])
    assert [a["Type"] for a in actions] == ["authenticate-cognito", "forward"]
    assert rule["Properties"]["Priority"] == 1


def _resolve(node, endpoint: str):
    """只实现本堆栈用到的内置函数：Fn::Join、Fn::Split、Fn::Select 和指向服务地址的 GetAtt。"""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return [_resolve(x, endpoint) for x in node]
    ((key, value),) = node.items()
    if key == "Fn::GetAtt":
        assert value[1] == "Endpoint"
        return endpoint
    if key == "Fn::Join":
        return value[0].join(_resolve(value[1], endpoint))
    if key == "Fn::Split":
        return _resolve(value[1], endpoint).split(value[0])
    if key == "Fn::Select":
        return _resolve(value[1], endpoint)[int(value[0])]
    raise AssertionError(f"测试里没有实现 {key}")


@pytest.mark.parametrize(
    "raw",
    ["abc.ecs.us-east-1.on.aws", "https://abc.ecs.us-east-1.on.aws", "https://abc.on.aws/x"],
)
def test_host_condition_and_callback_use_bare_host(raw):
    tpl = _template("auth")
    (rule,) = _resources(tpl, "AWS::ElasticLoadBalancingV2::ListenerRule").values()
    host_node = rule["Properties"]["Conditions"][0]["HostHeaderConfig"]["Values"][0]
    expected = raw.removeprefix("https://").split("/")[0]
    assert _resolve(host_node, raw) == expected
    (client,) = _resources(tpl, "AWS::Cognito::UserPoolClient").values()
    callback = client["Properties"]["CallbackURLs"][0]
    assert _resolve(callback, raw) == f"https://{expected}/oauth2/idpresponse"


def test_no_secrets_in_outputs_or_template():
    tpl = _template("bedrock")
    text = json.dumps(tpl)
    assert "AKIA" not in text
    for name, out in tpl["Outputs"].items():
        assert "secret" not in name.lower() and "password" not in name.lower()
        assert "ClientSecret" not in json.dumps(out)
    assert set(tpl["Outputs"]) == {"ServiceEndpoint", "LogGroupName", "UserPoolId"}


def test_no_budget_alarm_waf_or_nat():
    text = json.dumps(_template("bedrock"))
    for forbidden in (
        "AWS::Budgets::",
        "AWS::CloudWatch::Alarm",
        "AWS::WAFv2::",
        "AWS::EC2::NatGateway",
    ):
        assert forbidden not in text


def test_taggable_resources_carry_project_tag():
    tpl = _template("bedrock")
    tagged = 0
    for res in tpl["Resources"].values():
        tags = res["Properties"].get("Tags") or res["Properties"].get("UserPoolTags")
        if tags is None:
            continue
        tagged += 1
        if isinstance(tags, dict):
            assert tags.get("Project") == "auto-cs-demo"
        else:
            assert {"Key": "Project", "Value": "auto-cs-demo"} in tags
    assert tagged >= 3


def test_task_security_group_ingress_only_from_alb():
    tpl = _template("container")
    (ingress,) = _resources(tpl, "AWS::EC2::SecurityGroupIngress").values()
    props = ingress["Properties"]
    assert props["FromPort"] == 8000 and props["ToPort"] == 8000
    assert "SourceSecurityGroupId" in props and "CidrIp" not in props


@pytest.mark.parametrize("slice_name", ["auth", "bedrock"])
def test_alb_egress_https_rule_with_auth(slice_name):
    tpl = _template(slice_name)
    (egress,) = _resources(tpl, "AWS::EC2::SecurityGroupEgress").values()
    props = egress["Properties"]
    assert props["IpProtocol"] == "tcp"
    assert props["FromPort"] == 443 and props["ToPort"] == 443
    assert props["CidrIp"] == "0.0.0.0/0"
    # 作用对象是服务返回的 ALB 安全组：与任务入站规则的来源安全组是同一个表达式
    (ingress,) = _resources(tpl, "AWS::EC2::SecurityGroupIngress").values()
    assert props["GroupId"] == ingress["Properties"]["SourceSecurityGroupId"]
    group = json.dumps(props["GroupId"])
    assert "LoadBalancerSecurityGroups" in group
    assert "TaskSecurityGroup" not in group
    # EC2 安全组规则说明只接受 ASCII 字符，非 ASCII 会让部署失败
    assert props["Description"].isascii()


@pytest.mark.parametrize("slice_name", ["container", "auth", "bedrock"])
def test_security_group_descriptions_are_ascii(slice_name):
    tpl = _template(slice_name)
    for rtype, key in (
        ("AWS::EC2::SecurityGroup", "GroupDescription"),
        ("AWS::EC2::SecurityGroupIngress", "Description"),
        ("AWS::EC2::SecurityGroupEgress", "Description"),
    ):
        for res in _resources(tpl, rtype).values():
            value = res["Properties"].get(key, "")
            assert isinstance(value, str) and value.isascii(), (rtype, value)


def test_container_slice_has_no_alb_egress_rule():
    assert not _resources(_template("container"), "AWS::EC2::SecurityGroupEgress")
