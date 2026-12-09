# 集成测试说明：云端演示

策略：Standard，需要关键边界的集成测试。这项工作的关键边界有四条：

| 边界 | 本机能测的部分 | 测法 | 部署后才能测的部分 |
|---|---|---|---|
| 后端回合 → 标准输出 | 经 FastAPI 测试客户端发真实回合，看标准输出那一行 | `python -m pytest backend/tests/test_trace_stdout.py -q`（含经 `/api/turn` 的集成测试） | 标准输出进入云端日志组、能按 `trace_id` 查到（冒烟检查第 3 项） |
| CDK 代码 → CloudFormation 模板 | 合成模板并断言资源、权限、标签 | `python -m pytest infra/tests -q -c infra/pytest.ini`；`npx aws-cdk@2.1149.0 synth`（见 `build-instructions.md`） | 模板在账号里实际部署成功（5a 到 5d） |
| Windows → WSL Docker | 包装程序的路径改写、退出码、标准输入传递 | `infra/tests/test_wsl_docker.py`；本机手动构建镜像 | CDK 经 `CDK_DOCKER` 的登录、推送（5a 首次执行） |
| 容器 → 后端 | 本机用 WSL Docker 启动镜像，以 demo 模式请求 `/healthz` | Code Generation 阶段已手动验证一次 | Fargate 上拉镜像、健康检查、ALB 转发、Cognito 登录、Bedrock 调用（5a 到 5d 与九项冒烟检查） |

## 测试数据与环境

- 本机测试用后端自带的合成数据包和测试替身，不连 AWS。
- 部署后的检查用合成数据、`demo` 用户和你部署后设置的密码；密码不写进任何记录。

## 覆盖率

集成测试不单独设覆盖率目标；项目级 80% 行覆盖率在完整测试集上测量（见 `test-results.md`）。
