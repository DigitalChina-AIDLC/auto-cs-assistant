# 构建与交付流水线：U2 u2-business-tools

依据：
- `construction/u2-business-tools/infrastructure-design/infrastructure-specification.md`
- `construction/u2-business-tools/nfr-requirements/tech-stack-decisions.md`、`security-requirements.md`
- `construction/u2-business-tools/functional-design/functional-spec.md`
- `inception/domain-design/components.md`

## 流水线阶段

| 顺序 | 阶段 | 内容 | 通过条件 |
|---|---|---|---|
| 1 | 代码检查 | `ruff check`、`ruff format --check`，检查 `src/autocs_tools` 和 `tests/u2_business_tools` | 无错误 |
| 2 | 类型检查 | `mypy --strict src/autocs_tools` | 无错误 |
| 3 | 单元测试 | `pytest tests/u2_business_tools`，使用夹具、内存缓存和内存队列 | 全部通过，不需要网络 |
| 4 | 依赖漏洞扫描 | `pip-audit` | 没有高危或严重漏洞 |
| 5 | 打包镜像 | 用 Dockerfile 构建 arm64 镜像：基础镜像为 `python:3.12-slim`，用非 root 用户运行，并安装 `.[aws]` 依赖；镜像标签使用提交 SHA，推送到 ECR | 构建成功 |
| 6 | 基础设施检查 | `cdk synth`，然后用 `cdk-nag` 做安全规则检查 | 没有未处理的错误 |
| 7 | 部署 dev | `cdk deploy CoreStack ToolsStack --context env=dev` | CloudFormation 部署成功 |
| 8 | 冒烟测试 | 通过 Gateway 以测试身份调用 `get_vehicle`。由于 dev 环境接的是夹具，应返回 V-A01；再用 OW-B1 的身份调用 V-A01，应返回 NOT_ACCESSIBLE | 两项都通过 |
| 9 | 人工审批 | 由技术负责人和业务负责人审批。资料要求先做只读灰度：dev 环境验证通过后，生产环境先只开放 `get_vehicle` 和 `get_vehicle_status`，`open_case` 后开 | 审批通过 |
| 10 | 部署 prod | 与第 7 步相同，使用 `env=prod` | 部署成功，冒烟测试通过 |

## 部署策略与回滚

- **部署策略**：AgentCore Runtime 每发布一次镜像就生成一个新的不可变版本；把 Runtime 端点切换到新版本后，Gateway 的流量随之切换。
- **回滚**：把 Runtime 端点指回上一个版本，通常 5 分钟内可以完成。DynamoDB 和 SQS 中的数据保留不动。资料要求回滚时保留工单，供人工对账。
- **开关**：环境变量 `AUTOCS_ENABLED_TOOLS` 控制哪些工具对外注册，用来分阶段开放写入类工具。

## 密钥管理

- 流水线通过 OIDC 角色访问 AWS，不使用长期访问密钥。
- 运行时的签名密钥从 Secrets Manager 读取，不写进镜像，也不放在环境变量里。

## Sources

- `construction/u2-business-tools/infrastructure-design/infrastructure-specification.md`、`construction/u2-business-tools/nfr-requirements/`、`construction/u2-business-tools/functional-design/functional-spec.md`、`inception/domain-design/components.md`
- 项目资料：`02-开工与交付清单.md`「试点替换与验收」
