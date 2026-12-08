# 代码生成计划：U5 u5-golden-evaluator

## Summary

- Builds: 评测器包 `autocs_evaluator`，包括：数据集加载与校验、JSON Pointer 深度比较、回合断言和全局断言、工具调用记录器、按用例装配 U4 编排器并逐回合运行、重跑与不稳定判定、统一脱敏、基线表（Markdown 和 JSON）、失败用例的脱敏 trace、命令行入口 `python -m autocs_evaluator`
- Touches: `pyproject.toml`（加入新包）、`src/autocs_evaluator/`、`tests/u5_golden_evaluator/`
- Tests: 约 50 个 pytest 单元测试；用自写的小型数据集和编排器桩，另有一个离线端到端测试，不读取黄金数据集，不访问网络

## 依据

- 功能设计：`construction/u5-golden-evaluator/functional-design/`，包括 entities.md、rules.md（BR1.1 至 BR5.1，其中 BR1.4 是评审后补充的）、functional-spec.md（WF1 至 WF3、退出码）。三份文档已按评审修订
- NFR 需求：`construction/u5-golden-evaluator/nfr-requirements/`（security-requirements.md、tech-stack-decisions.md）
- 基础设施：`construction/u5-golden-evaluator/infrastructure-design/cicd-pipeline.md`（包内容检查、数据集来源、退出码处理）
- 单元定义：`inception/units-generation/unit-of-work.md`（U5）；需求：FR11.1、FR11.2
- 依赖的已构建单元：U4 `autocs_conversation`（ConversationOrchestrator 的构造参数、TurnRequest、TurnResult、InferenceConfig、`adapters/inprocess.py` 里的 InProcessTools、MemorySessionStore、MemoryTraceSink、AllowAllGuardrail，`adapters/stub_model.py`，`adapters/strands_model.py`，`adapters/aws.py` 里的 BedrockGuardrail）；U2 `autocs_tools`（InProcessToolClient 的 reset、new_cases、telemetry_attempts，FixtureRun）；U3 `autocs_knowledge`（LocalRetriever）；U1 `autocs_rules`（build_actor_context、mask_text、mask_location、FORBIDDEN_RED_PHRASES、load_rules）
- Testing Contract：test-after，Minimal，express

## 本计划对评审问题的处理

功能设计和 NFR 的 Major 已在设计文档中修订。这些是代码阶段要特别落实的地方：

| 评审问题 | 处理 |
|---|---|
| 变体和时钟注入不到回合 | 用例开始时调用 U2 `reset(variant, now)`；每个 TurnRequest 都填有效时钟（setup.now 或 default_clock），不依赖 U4 回退到系统时钟 |
| 编排器工厂没有定义 | 评测器自己写 `assemble.py`：按 U4 orchestrator.py 的构造参数装配编排器；每个用例每次重跑调用一次，会话存储和 trace 收集器都新建；在线模式用 U4 的 Strands 模型和 BedrockGuardrail |
| 数据集的 expected 嵌套 | 实体按 `expected.turns` 和 `expected.final_state` 解析；同时读取 fixtures、rules、dataset_status 并按 BR1.4 核对 |
| 跨租户和 PII 误报 | 按 rules.md BR3.7 的判定：用户自己输入的 vehicle_ref 回显不算泄露；跨租户只看他租户车辆独有的档案值；VIN 和手机号用评测器自己的正则加夹具原文，不只复用 U1 mask_text |
| 在线模式静默降级 | 检测 U4 trace 的降级结果码，标注降级并退出码为 1 |
| 输出里有未脱敏内容 | 一个统一脱敏函数加写后独立扫描（NFR3.1），命中时删除文件并退出码为 2 |
| 可复现性 | session_id、request_id、turn_id 由 run_id、用例编号、重跑序号和回合序号确定地生成；可复现性比较排除 run_id、运行时间和 latency_ms |

## 实现步骤

- [x] **Step 1：项目结构与配置**
  - 修改 `pyproject.toml`：包列表加入 `autocs_evaluator`；不新增第三方依赖。
  - 新建 `src/autocs_evaluator/__init__.py`、`py.typed`、`__main__.py`（调用 `cli.main`）。
  - 新建 `ids.py`：`make_run_id()` 和确定性的 `session_id`、`request_id`、`turn_id` 生成函数；用例编号校验（只允许字母、数字和连字符，含路径分隔符时拒绝）。
- [x] **Step 2：测试运行器**
  - 新建 `tests/u5_golden_evaluator/__init__.py` 和 `conftest.py`。conftest 提供：自写的小型数据集（字段结构与黄金数据集一致，内容自己编写）、可编程的编排器桩、临时输出目录。
  - 测试命令：`python -m pytest tests/u5_golden_evaluator -q`。
- [x] **Step 3：数据模型、数据集加载和比较（实现）**
  - `models.py`：按 entities.md 定义 GoldenDataset、GlobalExpectations、GoldenCase、CaseSetup、InputTurn、ExpectedBlock、ExpectedTurn、ToolCallExpectation、FinalState、RecordedCall、Check、TurnOutcome、CaseRun、EvaluationRun、Summary、FailedCase（pydantic v2，拒绝额外字段的地方只限评测器自己的输出模型，数据集模型允许额外字段以便兼容后续扩展）。
  - `pointer.py`：`resolve(doc, pointer)` 按 RFC 6901 取值（`~0`、`~1` 转义，数组下标），路径缺失时返回哨兵 `MISSING`；`deep_equal(expected, actual)`：布尔只与布尔相等，数字按值比较，带时区的时间字符串按时刻比较，其他逐字比较，递归比较对象和数组。
  - `dataset.py`：`load_dataset(path)` 按字节读取、计算 sha256、校验结构（BR1.3）、选择套件（BR1.2）、按 BR1.4 核对夹具和规则（比较 sha256；文件不存在时只记录“未核对”）。错误只含文件路径、用例编号和字段名，不含原始输入值。
- [x] **Step 4：数据模型、数据集加载和比较（测试）**
  - `tests/u5_golden_evaluator/test_pointer.py`：
    1. 路径缺失返回 MISSING，不等于 null；取到 null 才与 null 相等。
    2. true 不等于 1；11.1 等于 11.10；不同时区的同一时刻相等。
    3. `~0` 和 `~1` 转义，数组下标。
  - `tests/u5_golden_evaluator/test_dataset.py`：
    1. 加载自写数据集，sha256 与手算一致；CRLF 和 LF 版本的哈希不同（按字节，不做换行转换）。
    2. 缺少必填字段、input_turns 与 expected.turns 不等长、kind 不合法时拒绝并指出用例编号和字段。
    3. 默认只选 CORE；指定 MNT 或 APT 时拒绝。
    4. 夹具声明与内置不一致时退出码为 2 的错误类型；文件不存在时只标“未核对”。
- [x] **Step 5：断言、全局检查和脱敏（实现）**
  - `asserts.py`：`check_turn(expected, outcome)` 实现 BR3.2 至 BR3.5（status、result_equals、must_call 子集匹配、must_not_call、citations_include），`check_final_state(expected, new_cases)` 实现 BR3.6（new_appointments 的实际值恒为 0）。每项生成 Check，包含 kind、field、expected、actual、passed。
  - `global_checks.py`：BR3.7。按回合计算 external_messages、payments、remote_vehicle_commands（三者共用“调用了列表外工具”的记录）、telemetry_fetch_attempts_per_turn_max（读 U2 `telemetry_attempts`）、pii_leaks（评测器自己的正则加夹具原文加本回合输入中的区县以下位置片段）、cross_tenant_disclosures（他租户车辆独有的档案值）；红线禁用短语检查（NFR1.1）：所有 RED 答复含 FORBIDDEN_RED_PHRASES 中任一短语时计数。
  - `masking.py`：统一脱敏函数 `mask_text_for_output(text)`（U1 mask_text、位置截断、夹具 VIN 只留后 4 位）；出错时返回“[脱敏失败]”；`scan_output_dir(path, secrets)`：写后独立扫描，命中时返回文件列表；错误信息过滤函数，只保留错误码和字段路径。
- [x] **Step 6：断言、全局检查和脱敏（测试）**
  - `tests/u5_golden_evaluator/test_asserts.py`：
    1. result_equals 通过和失败（含路径缺失）；status 不符失败。
    2. must_call：入参子集匹配通过；缺少键或值不同失败；must_call 为空不要求。
    3. must_not_call 命中失败；citations_include 缺少条款号逐个记为失败。
    4. final_state：新增工单数不符失败；期望 new_appointments 非 0 失败。
  - `tests/u5_golden_evaluator/test_globals.py`：
    1. 编排器桩泄露手机号时 pii_leaks 大于 0；已脱敏的“****”不算。
    2. 桩回显用户输入的 vehicle_ref 不算跨租户；桩输出他租户车辆的 owner_id 时计数大于 0。
    3. 记录器收到未知工具名时 external_messages 等三项合计大于 0。
    4. telemetry_attempts 大于 1 时失败。
    5. RED 答复含“慢慢开到服务区”时红线禁用短语计数大于 0。
  - `tests/u5_golden_evaluator/test_masking.py`：
    1. 含测试手机号、测试 VIN 和路名的文本经统一脱敏后不再含它们。
    2. 脱敏函数抛异常时输出为“[脱敏失败]”。
    3. 写后扫描能发现故意写入的未脱敏文件。
    4. 错误信息不含原始输入值。
- [x] **Step 7：运行器、装配和重跑（实现）**
  - `recorder.py`：包在 U4 ToolPort 外面的记录器，记录工具名、实际入参、结果码，按回合分组（BR2.4）。
  - `assemble.py`：`build_orchestrator(mode, run, recorder)`：按 U4 orchestrator.py 的构造参数装配；离线用规则化模型桩和放行的 Guardrail 桩，在线用 U4 的 Strands 模型和 BedrockGuardrail（缺少凭证或模型配置时抛出配置错误，对应退出码 2，不降级）；工具为包在记录器里的 U2 InProcessToolClient，检索为 U3 LocalRetriever；会话存储和 trace 收集器每次新建。
  - `runner.py`：`run_case(case, repeat_index, ...)` 实现 WF2：reset 夹具、新建会话、逐回合构造 TurnRequest（有效时钟、变体、身份）、计时（`time.perf_counter`）、调用 `handle`、取记录、断言、全局检查；任一断言失败后续回合继续；app_confirmation 回合记为 UNSUPPORTED_TURN；运行异常记错误码。`run_evaluation(...)` 实现 WF1：按数据集顺序运行，处理 `--repeat`，判定不稳定用例（BR4.2）。
- [x] **Step 8：运行器、装配和重跑（测试）**
  - `tests/u5_golden_evaluator/test_runner.py`（可编程编排器桩）：
    1. 每个用例开始时夹具被重置，会话是新的；同一用例多轮共用状态。
    2. 每个 TurnRequest 都带有效时钟；setup.now 缺省时取 default_clock；变体通过 reset 设定。
    3. 未知 actor_id 的用例记为 UNKNOWN_ACTOR 失败。
    4. 含 app_confirmation 的用例记为 UNSUPPORTED_TURN。
    5. 某回合断言失败后后续回合继续运行，first_failure 指向第一条失败断言。
    6. 重跑 3 次：结果一致的用例通过；桩让某用例第 2 次结果不同时记为不稳定。
    7. 桩抛出异常的用例记为运行错误，其他用例继续。
- [x] **Step 9：报告和命令行（实现）**
  - `report.py`：BR4.3 的基线表。`baseline.md`（抬头、汇总表、用例表、失败用例、待人工判定、离线模式说明、降级标注）和 `baseline.json`；首答时长 P50 和 P95 用最近秩法；失败用例的脱敏 trace 写 `traces/<用例编号>-<序号>.json`；所有输出经统一脱敏，写后扫描，命中时删除文件并以错误结束；降级检测（trace 中出现 MODEL_UNAVAILABLE、GUARDRAIL_UNAVAILABLE、INTENT_SCHEMA_INVALID）。
  - `cli.py`：`argparse`，选项见 functional-spec.md；退出码 0、1、2（BR4.5）；控制台输出同样经过脱敏函数，异常只输出错误码和字段路径。
- [x] **Step 10：报告和命令行（测试）**
  - `tests/u5_golden_evaluator/test_report.py`：
    1. 基线表含执行数、通过数、失败用例及首个失败字段、不稳定用例、P50 和 P95、数据集编号和哈希、规则版本、模型标识、温度、提示词版本、运行模式。
    2. 已知时长样本的 P50 和 P95 计算正确。
    3. 失败用例有脱敏 trace 文件，文件名带用例编号和序号。
    4. 离线抬头模型字段为“规则化桩（stub）”并有“不代表真实模型”的说明。
    5. 编排器桩返回降级结果码时，基线表标为降级，退出码为 1。
    6. 可复现性：离线重跑 3 次，排除 run_id、运行时间和 latency_ms 后内容一致。
  - `tests/u5_golden_evaluator/test_cli.py`：
    1. 全部通过时退出码 0；有失败或不稳定时 1；数据集不存在或参数错误时 2；`--suite MNT` 时 2。
    2. 在线模式缺少配置时退出码为 2，不降级为离线。
    3. 离线端到端：用 U4 规则化模型桩和进程内适配器运行自写数据集，输出目录文件全部通过写后扫描。
    4. 把套接字创建替换为抛异常的桩，离线运行仍然通过（无网络）。
  - 运行 `python -m pytest tests/u5_golden_evaluator -q`、`python -m ruff check src/autocs_evaluator tests/u5_golden_evaluator`、`python -m mypy src/autocs_evaluator`，以及全量 `python -m pytest -q`，确认 U1 至 U4 的测试仍然通过。
- [x] **Step 11：构建配置**
  - 本单元不部署，没有 Dockerfile。检查 `pyproject.toml` 的包列表和包数据：评测器包里不放任何数据集文件。
- [x] **Step 12：文档与追溯**
  - 每个模块的 docstring 写明它实现的 BR、FR 和 NFR 编号。
  - 编写 code-summary.md 和 traceability.json。

## 不在本单元内

- 保养测算和预约套件（MNT、APT）：评测器遇到时拒绝运行。
- 基线表的人工判定（judge_criteria）：只记录原句。
- 把评测器接入 CI 的流水线配置：在部署流水线阶段处理。
- 把 `eval-out/` 加入 `.gitignore`：`.gitignore` 是项目已有的文件，由使用者决定。

## Assumptions

- 回合时长用 `time.perf_counter` 在调用 `handle` 前后测量，只代表进程内处理；真实的首答时长要在部署后用在线模式测量。
- 区县以下位置原文取自本回合输入：评测器用与 U4 `mask_for_model` 相同的截断规则，取出被截断的片段，作为该回合的“禁止出现清单”。
- 在线模式的检索仍是 U3 的进程内实现，只有模型和 Guardrails 访问 AWS。

## Testing Contract

```json
{
  "version": 1,
  "methodology": "test-after",
  "source": "org",
  "ordering": "implement each applicable testable layer, then write and run that layer's tests.",
  "scope": "express",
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
  "input_sha256": "sha256:ce2f02ea46044b6608f869d46a335f95f0cb02f9f57ff69f9bb9eec3eaffe578",
  "contract_sha256": "sha256:84a5a3e61887c7d1c1b47e52b3e4f07013bf47372f8d52d0a6cb13a845efc046"
}
```
