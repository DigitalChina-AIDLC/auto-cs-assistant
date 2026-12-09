# 代码生成计划：u3-evaluator

## Summary

- Builds: 黄金数据集评测脚本：读取核心 20 例，经 HTTP 在 u1 后端上逐例重置、逐轮发送并核对字段、工单与预约新增量、全局断言，输出执行数、全通过数、失败用例与首个失败字段、每例耗时、延迟统计和人工核对清单，支持选例、重复运行和结果文件
- Touches: 新建 `evaluator/`（`cs_evaluator/` 包、`tests/`、`scripts/`、`pyproject.toml`、`.gitignore`）；不改动 `backend/`、`web/` 和仓库里已有的文件
- Tests: 约 60 个 pytest 测试（JSON Pointer 与百分位、数据集加载、逐轮核对、泄露检测、HTTP 客户端、运行流程、报告与命令行、静态规则），全部用构造的响应或本机假后端，不需要真实后端、AWS 或网络

依据：`construction/u3-evaluator/functional-design/`（functional-spec.md、entities.md、rules.md BR1.1 至 BR7.2）、`construction/u3-evaluator/nfr-requirements/`（performance、security、scalability、reliability、observability 五份要求与 tech-stack-decisions.md）、`construction/u3-evaluator/infrastructure-design/`（infrastructure-specification.md、monitoring-design.md、cicd-pipeline.md）、`inception/units-generation/unit-of-work.md`、`inception/requirements-analysis/requirements.md`。本次没有 stories.md，计划步骤按 FR / BR / NFR 编号追溯。

Testing Contract：方法 test-after（org 默认），顺序为"每个可测层先实现、再写并运行该层测试"；测试策略 Minimal（每条需求至少一个可验证测试，每个组件至少一个正常路径测试）；fde-day1 不额外加覆盖率下限，U1 与 U2 已有的 204 个测试保持通过。测试数量超过 Minimal 的"约 5 至 15 个"软指导：NFR 文档为每条要求写明了验证方式（泄露检测的正反例、JSON Pointer 的边界、百分位的数值样例、请求头断言等），这些是已批准的验证要求，不是额外增加的测试。

## 代码布局

```
evaluator/
  pyproject.toml          无运行时依赖；pytest（pythonpath）与 ruff 配置，与 backend/ 对齐
  .gitignore              忽略 results/、__pycache__/、.pytest_cache/、.ruff_cache/
  cs_evaluator/
    __init__.py           版本号
    __main__.py           python -m cs_evaluator 入口
    models.py             dataclass：Setup、InputTurn、MustCall、TurnExpectation、FinalState、EvalCase、
                          TurnOutcome、CheckFailure、ReviewItem、EvalCaseResult、EvalRun
    pointer.py            JSON Pointer 取值（边界按 tech-stack-decisions.md）
    dataset.py            加载并校验数据集与夹具、选出核心用例、建立其他租户标识表
    client.py             urllib 客户端：四个接口，四种结果，超时，不重试，只带两个请求头
    checks.py             逐轮核对 BR3.1 至 BR3.5、BR5.1、未登记工具名提示、最终状态 BR4.1
    leaks.py              敏感信息与跨租户检测 BR5.2、BR5.3
    stats.py              最近秩百分位、按路由分组的延迟统计 NFR7.3、NFR7.4
    runner.py             试探与重置、逐例逐轮执行、重复运行与不稳定标记、进度行
    report.py             控制台汇总、人工核对清单、未检查项目、结果文件；东八区固定偏移时间戳
    cli.py                参数解析与校验、退出码 0、1、2
  scripts/
    check.ps1、check.sh   本地检查脚本（Ruff、pytest）
    run.ps1、run.sh       启动脚本（把 evaluator 放进模块搜索路径，参数原样转交）
  tests/                  pytest 测试
```

评测不导入 `cs_backend`，只通过 HTTP 与 u1 交互（ADR-005）。黄金数据集和业务样本从资料包目录只读加载，路径可配置。

## 步骤

### 第一部分：项目骨架与测试运行器

- [x] **Step 1：项目骨架与配置**（NFR6.1、NFR3.2；`tech-stack-decisions.md`）
  - 新建 `evaluator/pyproject.toml`：Python 3.11 及以上；无运行时依赖；pytest 配置（`testpaths = ["tests"]`，`pythonpath = ["."]`，`addopts = "-p no:cacheprovider"`）；ruff 配置与 `backend/pyproject.toml` 一致（行宽 100、目标 py311、选 E F W I B UP、忽略 E501）。开发依赖不重复声明，沿用 u1 已装的 pytest 与 ruff。
  - 新建 `evaluator/.gitignore`：`results/`、`__pycache__/`、`.pytest_cache/`、`.ruff_cache/`。
  - 新建 `cs_evaluator/__init__.py`（版本号）与 `__main__.py`（调用 `cli.main`）。
- [x] **Step 2：测试运行器就绪**
  - 新建 `evaluator/tests/conftest.py`（公共夹具：构造用例与响应的工厂函数、本机假后端夹具的占位）与 `evaluator/tests/test_smoke.py`（导入包并断言版本号存在）。
  - 运行 `python -m pytest evaluator/tests -q`，确认可运行，记录在 `unit-test-instructions.md`。

### 第二部分：纯逻辑层

- [x] **Step 3：数据结构、JSON Pointer 与统计（实现）**（`entities.md` 全部实体；BR3.2 的取值部分；NFR7.3、NFR7.4）
  - `models.py`：按 `entities.md` 定义 dataclass，字段名、默认值与约束一致；`CheckFailure.field` 的格式常量集中在一处。
  - `pointer.py`：按 `tech-stack-decisions.md` 的边界实现 RFC 6901 子集取值，返回"找到的值"或"路径不存在"两种结果，两者可区分，找到 `null` 也是找到。
  - `stats.py`：最近秩百分位（第 ceil(p×n) 个，p 取 0.5、0.95）；按 `trace.route` 分组并给出"调用了模型的回合"（clarify、triage、handoff、roadside）与"确定不调用模型的回合"（guard_blocked）两行合计；red_line 与 error 单列并标"混合"；无 trace 的回合不进样本；n 小于 40 标"样本不足 40，仅供参考"，n 为 0 标"无样本"。
- [x] **Step 4：数据结构、JSON Pointer 与统计（测试）**
  - `tests/test_pointer.py`：空串、顶层键、转义 `~0` `~1`、数组下标合法与前导零 `01`、`-`、负数、非数字、越界、对标量继续取值、值为 `null` 与路径不存在的区分、不以 `/` 开头。
  - `tests/test_stats.py`：NFR7.4 的三个数值样例（1 至 40 毫秒得 P50=20、P95=38；单值 7；10、20、30、40 得 20 与 40）、分组与合计、red_line 与 error 不并入合计、无 trace 回合被排除、样本不足标注与无样本。

### 第三部分：数据加载与核对规则

- [x] **Step 5：数据集与夹具加载（实现）**（BR1.1、BR1.2、BR1.3 的输入部分、BR5.3 的标识表）
  - `dataset.py`：读取数据集 JSON 并校验结构（缺 `setup`、`input_turns`、`expected.turns`、`expected.final_state`，或回合数不一致时报错，指出文件与用例编号）；选出 `suite` 为 `CORE` 的用例；`--cases` 里的编号不在核心用例中（含数据集有但非核心的编号）按未知编号报错；选中 0 个用例报错；读取夹具（缺 `actors`、`vehicles`、`stores` 报错），按租户建立车辆编号、门店编号、门店名称、身份编号的表。所有错误用同一个异常类型，由命令行转成退出码 2。
- [x] **Step 6：数据集与夹具加载（测试）**
  - `tests/test_dataset.py`：用构造的小数据集验证正常加载、缺字段、回合数不一致、非 CORE 编号、未知编号、选中 0 个、夹具缺字段；用资料包里的真实黄金数据集断言恰有 20 个核心用例、每例回合数与期望回合数一致、`fixture_variant` 只取三个允许值（资料包文件只读）。
- [x] **Step 7：核对规则（实现）**（BR3.1 至 BR3.7、BR4.1、BR5.1、BR5.2、BR5.3、BR5.4 的提示部分、BR6.3 的字段格式）
  - `leaks.py`：手机号（11 位，1 开头，第二位 3 至 9，前后不是数字）与完整 VIN（17 位，字母不含 I、O、Q，不区分大小写，前后不是字母或数字，不要求字母数字并存）；遍历 `reply`、`result`、`trace` 里所有字符串值，键名为 `session_id`、`request_id`、`trace_id`、`case_id`、`receipt_refs` 的值跳过；跨租户：其他租户标识（车辆编号、门店编号、门店名称、身份编号）不区分大小写，去掉该例全部车主消息里自己写出的标识。
  - `checks.py`：对一轮响应依次核对 status 相等、`result_equals`（按 Pointer 深度比较，布尔不等于数字，路径缺失与 null 区分）、`must_call`（参数子集，对 `args_masked`）、`must_not_call`、`citations_include`、`get_vehicle_status` 次数不超过数据集 `telemetry_fetch_attempts_per_turn_max`、泄露检测；每个失败追加一条 CheckFailure（`field` 格式、期望值、实际值、该回合 `trace_id`）；为每条 `judge_criteria` 生成 ReviewItem；收集未登记的工具名；最终状态核对 `new_cases` 与 `new_appointments`。
- [x] **Step 8：核对规则（测试）**
  - `tests/test_leaks.py`：手机号、完整 VIN 各一个正例和反例，VIN 大小写各一例，纯数字 17 位被判为 VIN，排除键里的值不触发，跨租户标识的正例、车主自己写出的标识的反例（含大小写不同）。
  - `tests/test_checks.py`：每条规则的通过与失败各一例（status、result_equals 的相等、不等、路径缺失、null 对缺失、布尔对数字、浮点 11.1；must_call 子集、缺工具、参数不等、实际多出键；must_not_call；citations_include；车况读取超过一次；未登记工具名只提示不失败）；`judge_criteria` 只生成 ReviewItem 不产生失败；用资料包里 CORE-01、CORE-06、CORE-17 的期望加构造的"完全符合"响应，断言全部通过；失败项顺序、`field` 格式与 `trace_id`。

### 第四部分：HTTP 与运行流程

- [x] **Step 9：HTTP 客户端与假后端（实现）**（BR1.3、BR2.1、BR2.4、BR2.5；NFR3.1、NFR3.2、NFR2.3、NFR7.2）
  - `client.py`：用标准库发请求；四个方法（健康检查、重置、回合、读取新增量）；每个请求带超时；返回"成功数据 / 错误（状态码、`error.code`、`error.message`）/ 网络异常（请求未发出）/ 超时"，不抛出；200 但正文不是合法 JSON 对象时返回"响应无法解析"；不重试；请求头只有 `Content-Type` 与 `Accept`；请求路径只在四个允许的路径里；重置正文只含 `actor_id`、`selected_vehicle`、`now`、`fixture_variant`（没有的不带），回合正文只含 `session_id` 与 `message`。
  - `tests/conftest.py` 里补一个用标准库 `http.server` 在本机线程里起的假后端夹具：可按路径返回构造的响应、记录每个请求的方法、路径、请求头和正文、可配置延迟、不响应或返回非 200。
- [x] **Step 10：HTTP 客户端与假后端（测试）**
  - `tests/test_client.py`：四个请求的路径、方法、正文键和请求头（只有 `content-type`、`accept`，没有 `x-` 开头的头和 `authorization`）；成功、400/401/500 错误体、连接失败、超时、200 非 JSON 的各自结果；失败的回合请求只发一次；请求正文不含 `expected`、`judge_criteria`、`case_id` 的内容。
- [x] **Step 11：运行流程（实现）**（BR2.1 至 BR2.5、BR3.7、BR4.1、BR6.1、BR7.1、BR7.2；NFR2.1 至 NFR2.6、NFR7.1）
  - `runner.py`：运行前检查（健康检查，再用第一个选中用例的 setup 试探重置；连不上、404、其他非 200 都按错误处理）；对每个用例每次重复：重置并取 `session_id`（`now` 缺省取数据集 `default_clock`），按顺序发回合，不支持的 `kind` 和请求失败生成 `T{n}.kind`、`T{n}.http`、`reset` 失败项并结束该例，逐轮调用 `checks`，最后读新增量并核对；用例耗时为墙钟毫秒；`passed` 当且仅当失败项为空，首个失败字段取第一条；重复运行时比较同一用例各次的 `passed` 与每轮 `status`、`result`，标"不稳定"并指出回合；每个用例结束时通过回调输出一行进度（用例编号、重复序号、是否通过、耗时，不含回复全文）；一个用例失败不终止整次运行。
- [x] **Step 12：运行流程（测试）**
  - `tests/test_runner.py`：用假后端按脚本返回响应：全通过的一例；每个回合的状态、`result_equals`、新增量不符各一例；重置失败、回合 500、`kind` 不支持各自生成对应失败项且其余用例仍运行；失败项的先后顺序与首个失败字段；请求严格按"重置、回合、读取新增量"顺序且每例用自己的新 `session_id`；`now` 缺省取数据集默认时钟；重复运行三次一致不标、不一致标并指出回合；进度行格式；试探重置 404、400、连不上各自报错且没有用例被运行。

### 第五部分：报告与命令行

- [x] **Step 13：报告与命令行（实现）**（BR6.2 至 BR6.5、BR5.4、BR7.1；NFR3.3、NFR3.5、NFR4.1、NFR6.1、NFR7.2、NFR7.11 至 NFR7.16）
  - `report.py`：控制台输出按顺序为数据集编号、规则版本、后端地址、汇总、失败用例（全部失败项，按发生顺序，含期望与实际和 `trace_id`）、每例耗时、延迟统计、人工核对清单、未检查项目（`external_messages`、`payments`、`remote_vehicle_commands`，以及 `new_appointments` 由后端固定为 0、只是形式核对）、未登记工具名提示；`config_version` 为数据集编号加 `|` 加首个成功回合返回的 `result.rule_version`；结果文件（`--output`）为 JSON，含 `run_id`、`config_version`、`base_url`、`repeat`、`started_at`、`finished_at`、`latency_stats`、全部结果；时间戳用固定东八区偏移（`timezone(timedelta(hours=8))`），不用 `zoneinfo`；写文件前先创建父目录；写失败只提示，不改变评测结论和退出码；不指定 `--output` 不写任何文件。
  - `cli.py`：参数 `--base-url`（环境变量 `CS_BASE_URL`，默认 `http://127.0.0.1:8000`）、`--dataset`、`--fixtures`、`--cases`、`--repeat`、`--timeout`、`--output`；`--repeat` 小于 1 或非整数、`--timeout` 非正数或非数字、`--base-url` 带账号口令（`用户:口令@`）都退出码 2；主机不是 `127.0.0.1`、`localhost`、`::1` 时在输出开头警告"重置会清空该后端的会话与工单"然后继续；退出码 0（全部通过）、1（有用例没通过）、2（数据集、夹具、后端、参数错误）。
- [x] **Step 14：报告与命令行（测试）**
  - `tests/test_report.py`：汇总各段齐全且顺序正确；失败详情的顺序、格式、`trace_id`；人工核对清单；未检查项目的三项与 `new_appointments` 说明；未登记工具名提示；结果文件的键集合、`config_version`、时间戳以 `+08:00` 结尾、不含环境变量的值、写入失败只提示、不指定 `--output` 目录里没有新文件、父目录自动创建；用 NFR7.5 的样例断言核对阶段的耗时不超过上限；重复 10 次核心 20 例形状的运行结束且峰值内存不超过 50 MB。
  - `tests/test_cli.py`：各参数错误的退出码 2；带账号口令的地址；非本机地址警告且继续、本机地址不警告；三种退出码各一例；`--cases` 选例；`CS_BASE_URL` 与 `--base-url` 的优先级（命令行优先）。

### 第六部分：脚本、静态规则与全量验证

- [x] **Step 15：脚本与静态规则**（NFR3.2、NFR6.1；`cicd-pipeline.md`）
  - 新建 `evaluator/scripts/check.ps1`、`check.sh`：依次 `ruff format --check evaluator`、`ruff check evaluator`、`python -m pytest evaluator/tests -q`；任一步失败即返回非零；不改 `backend/scripts/`。
  - 新建 `evaluator/scripts/run.ps1`、`run.sh`：把 `evaluator` 放进模块搜索路径，运行 `python -m cs_evaluator`，参数原样转交，退出码原样返回。
  - `tests/test_static_rules.py`：读取 `evaluator/` 下的文本文件（`.py`、`.ps1`、`.sh`、`.toml`、`.md`、`.json`、`.txt`、`.example`，以及 `.env` 开头的文件，排除缓存目录），核对：没有 AWS 访问密钥 ID 模式、`aws_secret_access_key` 字样、凭证文件路径拼接（三个模式的关键字用拼接构造，避免匹配到测试文件自己）；`cs_evaluator` 包源码里没有导入 `cs_backend`、没有 `/api/demo` 字符串、没有读取 `.aws` 的写法（这些关键字同样用拼接构造）。
- [x] **Step 16：全量检查与追溯**
  - 运行 `pwsh -NoProfile -File evaluator/scripts/check.ps1`，再运行 `pwsh -NoProfile -File backend/scripts/check.ps1`，确认 U3 新增测试与 U1、U2 已有的 204 个测试都通过。
  - 写 `code-summary.md`、`source-manifest.json`、`traceability.json`：FR7.2、FR7.3、各 BR 与 NFR 指向对应源码或测试文件。
  - 人工验证（对真实后端运行评测）不在本阶段：留给 Build and Test，在 `unit-test-instructions.md` 里写出步骤。

## 假设

无。本计划没有新增数据模型、字段或表：`models.py` 的实体来自 `entities.md`，结果文件的键来自 `observability-requirements.md` 的 NFR7.14。

## 追溯

| 需求 | 计划步骤 | 落点 |
|---|---|---|
| FR7.2（读取核心 20 例、重置、逐轮核对、新增量、全局断言、输出成绩） | Step 5、7、9、11、13 | `dataset.py`、`checks.py`、`leaks.py`、`client.py`、`runner.py`、`report.py` |
| FR7.3（数据集只由 U3 读取，期望不发给 U1） | Step 9、10、15 | `client.py`、`test_client.py`、`test_static_rules.py` |
| BR1.1、BR1.2 | Step 5、6 | `dataset.py`、`test_dataset.py` |
| BR1.3 | Step 9、10 | `client.py`、`test_client.py` |
| BR2.1 至 BR2.5 | Step 9、11、12 | `client.py`、`runner.py`、`test_runner.py` |
| BR3.1 至 BR3.7 | Step 7、8 | `checks.py`、`test_checks.py` |
| BR4.1 | Step 7、11、12 | `checks.py`、`runner.py`、`test_runner.py` |
| BR5.1 至 BR5.4 | Step 7、8、13 | `checks.py`、`leaks.py`、`test_leaks.py`、`report.py` |
| BR6.1 至 BR6.5 | Step 11、13、14 | `runner.py`、`report.py`、`cli.py`、`test_report.py`、`test_cli.py` |
| BR7.1、BR7.2 | Step 11、12 | `runner.py`、`test_runner.py` |
| NFR2.1 至 NFR2.6 | Step 10、12、14 | `test_client.py`、`test_runner.py`、`test_cli.py` |
| NFR3.1 至 NFR3.5 | Step 8、10、14、15 | `test_leaks.py`、`test_client.py`、`test_cli.py`、`test_report.py`、`test_static_rules.py` |
| NFR4.1 | Step 11、13、14 | `runner.py`、`report.py`、`test_report.py` |
| NFR6.1 | Step 14、15 | `test_cli.py`、`test_static_rules.py` |
| NFR7.1 至 NFR7.7 | Step 3、4、11、12、14 | `stats.py`、`runner.py`、`test_stats.py`、`test_runner.py`、`test_report.py` |
| NFR7.8 至 NFR7.10 | Step 12、14 | `test_runner.py`、`test_report.py` |
| NFR7.11 至 NFR7.16 | Step 13、14 | `report.py`、`test_report.py` |

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "org",
  "ordering": "implement each applicable testable layer, then write and run that layer's tests.",
  "scope": "fde-day1",
  "test_strategy": "minimal",
  "project_type": "greenfield",
  "applicable_notes": [
    {
      "layer": "org",
      "text": "We treat tests as a first-class deliverable in every Bolt. The specific\nmethodology (TDD, BDD, ATDD, or classic test-after) is affirmed at\npractices-discovery and recorded in `team.md` under this heading with explicit\n`Methodology` and `Ordering` fields; Code Generation resolves those fields\nindependently from coverage, tooling, and scope notes.\n\nWhen no posture has been affirmed, our default per scope is:\n- **Methodology**: test-after\n- **Ordering**: implement each applicable testable layer, then write and run\n  that layer's tests.\n- `mvp`, `enterprise`, `feature`, `infra` add an 80% line-coverage\n  floor and CI execution before merge.\n- `bugfix`, `security-patch` add a targeted regression for the specific\n  bug/vulnerability and require the existing suite to remain green.\n- `express` uses the Minimal strategy: requirement-driven unit tests (one per\n  requirement, with a happy-path floor per component); existing tests remain\n  green.\n- `poc`, `refactor`, `workshop`, `classic` add no extra new-test floor and require the\n  existing suite to remain green.\n\nThe active `Test Strategy` still applies in every scope and determines test\nvolume/types. Scope floors are additive; they never reduce or replace the\nselected strategy.\n\nBuild and Test verifies defined coverage floors and affirmed quality targets;\nthey may not be weakened to make a step pass.\n\nAffirm a stricter posture in `team.md` if the team commits to one."
    }
  ],
  "obligations": {
    "strategy": "minimal",
    "strategy_volume": [
      "One verifiable test per requirement at the narrowest effective level.",
      "At least one happy-path unit test per component.",
      "Unit tests are the default; a bugfix/security scope floor may require an integration or E2E regression when that is the narrowest level that reproduces the defect."
    ],
    "scope_floor": [
      "Keep the existing test suite green.",
      "This scope adds no extra new-test floor beyond the selected test strategy."
    ],
    "combination_rule": "Apply every selected-strategy obligation and every scope-floor obligation; neither replaces the other, and a targeted scope regression may add the narrowest necessary test type beyond the strategy default."
  },
  "plan_profile": {
    "methodology": "test-after",
    "runner_step": "Bootstrap the minimal test runner/configuration and record the exact unit-scoped command.",
    "runner_ready_before_first_test": true,
    "testable_layers": [
      "Data model / database behavior",
      "Repository / data access",
      "Business logic",
      "API / endpoint",
      "Frontend behavior"
    ],
    "steps": [
      "Project structure and production configuration skeleton.",
      "Bootstrap the minimal test runner/configuration and record the exact unit-scoped command.",
      "Data model / database behavior - implement.",
      "Data model / database behavior - write and run its tests after implementation.",
      "Repository / data access - implement.",
      "Repository / data access - write and run its tests after implementation.",
      "Business logic - implement.",
      "Business logic - write and run its tests after implementation.",
      "API / endpoint - implement.",
      "API / endpoint - write and run its tests after implementation.",
      "Frontend behavior - implement.",
      "Frontend behavior - write and run its tests after implementation.",
      "Environment/build configuration.",
      "Documentation and traceability."
    ]
  },
  "input_sha256": "sha256:419636040e9940d8ae07311fc61a718ce2f14cf9afae1ab14985bbe7178260ba",
  "contract_sha256": "sha256:8ed673d74f2568bbadfa4eb43a74b8d07c816f4d6c50aae1fa909722e2d72fa2"
}
```
