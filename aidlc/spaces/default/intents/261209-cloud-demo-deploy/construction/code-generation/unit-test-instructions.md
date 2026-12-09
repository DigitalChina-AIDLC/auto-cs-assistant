# 单元测试说明：云端演示

测试方式：test-after（团队做法）。策略：Standard（每个组件 5 到 8 个测试，加关键边界的集成测试）。所有命令都从仓库根目录运行，按写的原样运行。

## 框架与配置

| 部分 | 框架 | 配置 |
|---|---|---|
| 后端（FR12 改动） | pytest 8.4.2（已在 `backend/pyproject.toml` 的 `dev` 依赖里） | 沿用 `backend/pyproject.toml` 的 `[tool.pytest.ini_options]` |
| `infra/` | pytest 8.4.2、pytest-cov（精确版本写在 `infra/requirements-dev.txt`）、`aws_cdk.assertions` | `infra/pytest.ini`（Code Generation 新建），`testpaths = tests`；CDK 测试用固定的测试上下文模拟默认 VPC 查找，不连 AWS |

## 运行本工作的测试

后端新增测试（只跑这一个文件）：

```
python -m pytest backend/tests/test_trace_stdout.py -q
```

`infra/` 的测试（只跑 `infra/tests/`）：

```
python -m pytest infra/tests -q -c infra/pytest.ini
```

`infra/` 的覆盖率（单独一条命令，后面不接别的步骤）：

```
python -m pytest infra/tests -q -c infra/pytest.ini --cov=infra/cs_demo --cov=infra/scripts --cov-report=term-missing --cov-fail-under=80
```

原有测试保持通过（回归，不是本工作的新测试，但必须通过）：

```
pwsh -NoProfile -File backend/scripts/check.ps1
```

```
pwsh -NoProfile -File evaluator/scripts/check.ps1
```

## Step 11 新增的 infra 测试

`infra/tests/test_stack.py` 在部署第 5b 步后新增 3 个测试函数（按切片参数化后共 6 个用例），`infra/tests` 共 42 个用例：

- `test_alb_egress_https_rule_with_auth`：`auth`、`bedrock` 切片恰好一条 `AWS::EC2::SecurityGroupEgress`，TCP 443、`0.0.0.0/0`；其 `GroupId` 与任务入站规则的 `SourceSecurityGroupId` 完全相同（都是服务返回的 ALB 安全组），说明是 ASCII。
- `test_container_slice_has_no_alb_egress_rule`：`container` 切片没有这条规则。
- `test_security_group_descriptions_are_ascii`：三个切片里所有安全组和安全组规则的说明都只含 ASCII 字符（EC2 拒绝非 ASCII 说明）。

## 覆盖率目标

- `infra/cs_demo` 与 `infra/scripts`：行覆盖率不低于 80%，由上面的覆盖率命令检查。
- 后端：项目级的 80% 行覆盖率下限在完整测试集上由 Build and Test 测量，不在本工作的单测命令里判定。
- 项目没有 CI，"合并前在 CI 里运行"做不到，已在计划里记为缺口。

## 替身与模拟

- 后端测试用 pytest 的 `capsys` 捕获标准输出；用 `tmp_path` 作为日志目录；用替身让文件写入或标准输出写入抛出 `OSError`。
- 包装程序测试用替身替换 `subprocess` 的调用和 `shutil.which("wsl")`，只断言要执行的命令和返回的退出码，不真正调用 WSL。
- CDK 测试不连 AWS：账号和区域写成测试常量，默认 VPC 查找结果通过测试上下文提供。

## 测试数据

- 后端：用测试里构造的 `TurnTrace`，用户消息和回复里带明显的标记文字，用于断言它们不出现在日志行里。
- 不使用真实凭证、真实账号号或真实密码；测试账号号用 `123456789012`。

## 本阶段不运行的检查

- 真正的云上部署、冒烟检查、Cognito 登录：在 Deployment Execution 阶段运行。
- 镜像的实际构建在计划 Step 9 运行一次（本机，经 WSL 的 Docker），不推送。
