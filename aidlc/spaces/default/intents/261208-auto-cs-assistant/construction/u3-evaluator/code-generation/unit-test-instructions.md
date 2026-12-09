# 单元测试说明：u3-evaluator

依据：`code-generation-plan.md`（Step 2、4、6、8、10、12、14、15）、`construction/u3-evaluator/nfr-requirements/tech-stack-decisions.md`（pytest 加本机假后端，只用标准库）、`construction/u3-evaluator/infrastructure-design/cicd-pipeline.md`。

## 测试框架与配置

- 框架：pytest（u1 已安装）；用标准库 `http.server` 在本机线程里起假后端，不需要 httpx 或 FastAPI。
- 配置：`evaluator/pyproject.toml` 中的 `[tool.pytest.ini_options]`，`testpaths = ["tests"]`，`pythonpath = ["."]`，`addopts = "-p no:cacheprovider"`。
- 安装：评测本身没有运行时依赖。测试需要 pytest 与 ruff，沿用 u1 已装好的环境：`python -m pip install -e "backend[dev]"`（Python 3.11 及以上）。

## 运行本单元的测试

在仓库根目录运行（只运行本单元的测试目录）：

```
python -m pytest evaluator/tests -q
```

这条命令在 Step 2 测试运行器就绪后即可运行。测试不访问真实后端，不调用 Bedrock，不需要 AWS 凭证和外网；假后端只监听 `127.0.0.1` 的临时端口。

## 测试范围（Minimal 策略）

| 测试文件 | 覆盖 |
|---|---|
| `evaluator/tests/test_smoke.py` | 包可导入 |
| `evaluator/tests/test_pointer.py` | JSON Pointer 取值与边界，路径不存在与 null 的区分 |
| `evaluator/tests/test_stats.py` | 最近秩百分位的数值样例、按路由分组与合计、样本不足标注 |
| `evaluator/tests/test_dataset.py` | 数据集与夹具加载与校验、核心用例选择、`--cases` 的错误情形；对真实黄金数据集断言 20 个核心用例的结构 |
| `evaluator/tests/test_leaks.py` | 手机号、完整 VIN、跨租户标识的正反例，大小写，排除键 |
| `evaluator/tests/test_checks.py` | status、result_equals、must_call、must_not_call、citations_include、车况读取次数、未登记工具名、文字判据只生成核对条目、最终状态 |
| `evaluator/tests/test_client.py` | 四个请求的路径、请求头、正文，四种结果，不重试，200 非 JSON |
| `evaluator/tests/test_runner.py` | 运行顺序与新会话、失败项与首个失败字段、无法执行的三种情形、重复运行与不稳定、进度行、运行前检查 |
| `evaluator/tests/test_report.py` | 汇总各段与顺序、失败详情、结果文件键与时间戳、写失败只提示、核对阶段耗时、重复 10 次的内存 |
| `evaluator/tests/test_cli.py` | 参数错误的退出码 2、账号口令地址、非本机地址警告、三种退出码、`--cases`、环境变量优先级 |
| `evaluator/tests/test_static_rules.py` | `evaluator/` 里没有 AWS 密钥模式、没有导入 `cs_backend`、没有 `/api/demo`、没有读取 `.aws` |

合计约 60 个测试。数量超过 Minimal 的软指导，原因在 `code-generation-plan.md` 的 Testing Contract 说明里：多数测试直接对应 NFR 文档里已批准的验证要求。

## 覆盖率目标

fde-day1 计划不设行覆盖率下限；本单元不配置覆盖率阈值。若之后设定项目级覆盖率下限，由 Build and Test 在完整测试集上衡量。

## 桩与模拟

- 后端：`conftest.py` 里的假后端夹具，用 `http.server` 在本机线程运行；每个测试按需要设置各路径的响应、延迟、不响应或非 200；记录每个请求的方法、路径、请求头和正文，供断言。
- 响应：测试用工厂函数构造 `status`、`result`、`citations`、`trace`、`reply`，字段与 U1 的 `TurnResult` 一致。
- 时间与内存：核对耗时与内存上限用 `time.perf_counter` 和 `tracemalloc` 测量构造数据上的运行。
- 数据集：单元测试用构造的小数据集；只有 `test_dataset.py` 里的一个测试读取资料包里真实的黄金数据集（只读，不修改）。

## 测试数据

- 构造的数据集、夹具与响应写在测试代码里。
- 资料包 `04-黄金数据集/黄金数据集.json` 只被 `test_dataset.py` 与 `test_checks.py`（CORE-01、CORE-06、CORE-17 的期望）读取；这是 U3 自己的输入，不会交给 U1（FR7.3）。

## 对真实后端运行评测（留给 Build and Test）

本阶段不对真实后端运行评测。Build and Test 阶段按下面步骤做：

1. 在仓库根目录以测试模式启动后端：`pwsh backend/scripts/run.ps1 -Mode test`。
2. 另开一个终端，在仓库根目录运行评测，例如 `pwsh evaluator/scripts/run.ps1 --output evaluator/results/baseline.json`。
3. 需要核对延迟目标时，先 `--repeat 1` 跑一次，读出延迟统计里"调用了模型的回合"的样本数 m，再取 `--repeat` 为 `ceil(40 / m)`（至少 3）重跑。
4. 把结果和根因按资料包"成绩记录"表手填。
