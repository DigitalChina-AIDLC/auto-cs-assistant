# 测试结果：云端演示

运行时间：2026-12-09，本机 Windows PowerShell，Python 3.12.3（满足 3.11 及以上）。

## 构建

| 检查 | 退出码 | 结果 |
|---|---|---|
| `ruff format --check infra --config infra/ruff.toml` | 0 | 9 个文件已格式化 |
| `ruff check infra --config infra/ruff.toml` | 0 | 通过 |
| `npx aws-cdk@2.1149.0 synth -c slice=bedrock`（虚构 VPC 与子网上下文，`--quiet`） | 0 | 合成成功；提示 86 个功能开关未配置 |

## 测试命令

每条不同的命令只运行一次。

| 命令 | 退出码 | 总数 | 通过 | 失败 | 跳过 |
|---|---|---|---|---|---|
| `pwsh -NoProfile -File backend/scripts/check.ps1`（含 `python -m pytest backend/tests -q`，后端加网页测试） | 0 | 211 | 211 | 0 | 0 |
| `pwsh -NoProfile -File evaluator/scripts/check.ps1` | 0 | 175 | 175 | 0 | 0 |
| `python -m pytest infra/tests -q -c infra/pytest.ini --cov=infra/cs_demo --cov=infra/scripts --cov-report=term-missing --cov-fail-under=80` | 0 | 36 | 36 | 0 | 0 |
| `python -m pytest backend/tests -q --cov=backend/cs_backend --cov-report=term --cov-fail-under=80`（项目级覆盖率，完整后端测试集） | 0 | 211 | 211 | 0 | 0 |

`python -m pytest backend/tests/test_trace_stdout.py -q` 与 `python -m pytest infra/tests -q -c infra/pytest.ini` 是上面命令的子集，结果已含在内，没有重复计数。后端测试有一条与本工作无关的弃用警告（`starlette.testclient` 使用 `httpx`）。

## 覆盖率

| 范围 | 命令 | 行覆盖率 | 下限 |
|---|---|---|---|
| 后端完整测试集（`backend/cs_backend`） | 上表第 4 条 | 94.98% | 80% |
| `infra/cs_demo` 与 `infra/scripts` | 上表第 3 条 | `stack.py` 95%、`wsl_docker.py` 97%；该命令的总计 95.01%（统计里也包含了被 infra 测试导入的后端模块） | 80% |
| `trace_recorder.py`（FR12 改动） | 上表第 4 条 | 96% | 无单独目标 |

## 失败

没有失败的命令或测试。

## 没有在本阶段运行的检查

需要部署后的真实环境，由本计划后面的 Deployment Execution 阶段（第 9 阶段）负责，见 `build-and-test-summary.md` 的目标矩阵里 `Unverified` 的行。

## 失败处理记录

- 2026-12-09：按本阶段规则，12 个只能在真实云环境验证的目标为 `Unverified`，本阶段判为未通过。代码里没有可修复的东西，所以只给出"接受"或"停止"两个选项。负责人选择了 **Accept failure**：接受这一结论，进入本阶段的批准环节。这些目标由 Environment Provisioning 与 Deployment Execution 阶段验证。
