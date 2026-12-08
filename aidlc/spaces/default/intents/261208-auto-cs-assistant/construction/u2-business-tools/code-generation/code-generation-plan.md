# 代码生成计划：U2 u2-business-tools

## Summary

- Builds: 业务工具服务包 `autocs_tools`，包括三个 MCP 工具（get_vehicle、get_vehicle_status、open_case）、车辆、车况、工单三个服务、端口与夹具适配器、进程内调用客户端、HS256 上下文令牌校验、AWS 适配器（DynamoDB、Valkey、SQS），以及工单补发 Lambda 的处理函数
- Touches: `pyproject.toml`（加入新包、主依赖 `mcp` 和 `pyjwt`、可选依赖 `aws` 中加入 `redis`）、`src/autocs_tools/`（含 `data/cs_ops_v1.json`）、`tests/u2_business_tools/`、`deploy/u2-business-tools/Dockerfile`
- Tests: 约 30 个 pytest 单元测试；AWS 和 Redis 调用都用注入的桩，不访问网络

## 依据

- 功能设计：`construction/u2-business-tools/functional-design/`，包括 entities.md、rules.md（BR1.1 至 BR5.2）、functional-spec.md
- NFR 需求：`construction/u2-business-tools/nfr-requirements/`（6 份），其中 tech-stack-decisions.md 定下了 `mcp`、PyJWT、pydantic v2、redis、boto3
- 基础设施：`construction/u2-business-tools/infrastructure-design/infrastructure-specification.md`
- 单元定义：`inception/units-generation/unit-of-work.md`（U2）、`unit-of-work-dependency.md`（ActorContext 传递契约）
- 需求：FR2.4、FR4.1 至 FR4.4、FR6.1 至 FR6.4、FR7.1、FR7.3、FR9.1、FR9.2
- Testing Contract：test-after，Minimal，express

## 本计划对前几轮评审问题的处理

功能设计、NFR 和基础设施三轮评审（都是 advisory）提出的问题，本计划在代码中按下面的方式处理：

| 问题 | 处理 |
|---|---|
| `risk_hint` 与严格 schema 冲突 | 不加入工具入参。改为 ToolContext 中的可选字段 `risk_floor`（只接受 `RED`），由 U4 在令牌声明或 `_meta` 中传入。入参仍按 MCP工具定义.json 严格校验 |
| 读取计数按车辆还是按回合 | 按 `tenant#turn_id` 计数，同一回合内所有车辆合计最多一次实时读取（FR4.3、NFR5） |
| 同一回合的第二台车 | 不再实时读取，直接走缓存降级路径；没有缓存时返回 `source=none`、`reason=RATE_LIMITED` |
| 用 cached_at 还是 fetched_at 算缓存年龄 | 按缓存中快照的 `fetched_at` 计算年龄，返回的 `fetched_at` 也是这个值（BR3.6） |
| 计数条件 `fetch_count < 1` 在记录不存在时失败 | DynamoDB 计数改用 `attribute_not_exists(pk)` 条件的 PutItem 占位：写入成功即本回合第一次 |
| 工单唯一性的条件写入无效（基础设施评审 Critical） | DynamoDB 实现用事务：同一分区下写一条 `sk=OPEN` 的锁记录（指向 case_id），与工单记录在同一个 TransactWriteItems 中写入，锁记录带 `attribute_not_exists` 条件；事务因条件失败时读取锁记录，复用已有工单 |
| 幂等存储 | 内存实现与 DynamoDB 实现遵循同一个 `CaseRepository` 端口，测试对两者用同一组用例 |
| 补发触发 | 工单写入时 `notify_pending=true`；发送成功后清除；发送失败时保留标志，回执带 `notify_error=QUEUE_UNAVAILABLE`。补发函数 `resend_pending(records)` 供 Lambda 使用 |
| 补发 Lambda 没有事件过滤、失败后无人处理 | 处理函数只处理 `notify_pending=true` 的新镜像，其余记录跳过；发送失败时抛出异常，交给 Lambda 的重试和失败目标；去重键 `case_id#event` 写在消息正文中 |
| 三个业务队列共用一个 SQS 队列 | `SqsCaseQueue` 按逻辑队列名读取三个队列地址（`AUTOCS_QUEUE_URL_SERVICE_DESK`、`AUTOCS_QUEUE_URL_ROADSIDE_PRIORITY`、`AUTOCS_QUEUE_URL_ROADSIDE_STANDARD`）；缺少某个地址时启动失败。基础设施规格中的队列数量在部署流水线阶段按这一点调整 |
| 调用记录缺 `rule_version` | 每次工具调用写一条结构化记录：tool、request_id、turn_id、tenant、结果码、耗时毫秒、`rule_version`，不写手机号、完整 VIN 和位置原文 |

## 实现步骤

- [x] **Step 1：项目结构与配置**
  - 修改 `pyproject.toml`：包列表加入 `autocs_tools`；主依赖加入 `mcp>=1.2`、`pyjwt>=2.8`；可选依赖 `aws` 加入 `redis>=5`；把 `data/*.json` 声明为 `autocs_tools` 的包数据。
  - 新建 `src/autocs_tools/__init__.py`、`py.typed`。
  - 把资料 `03-实现资料/业务样本.json` 复制为 `src/autocs_tools/data/cs_ops_v1.json`，内容不改。
  - 新建 `src/autocs_tools/config.py`：从环境变量读取运行模式（`AUTOCS_MODE=inprocess|deployed`）、表名、队列地址、Valkey 地址和签名密钥名。部署模式下缺少必需配置时启动失败，不使用默认值。
- [x] **Step 2：测试运行器**
  - 新建 `tests/u2_business_tools/__init__.py` 和 `conftest.py`。conftest 提供：已重置的夹具运行（now 为 2026-12-03T08:30:00+08:00）、车主和坐席的 ToolContext、DynamoDB、SQS、Redis 的桩客户端。
  - 测试命令：`python -m pytest tests/u2_business_tools -q`。
- [x] **Step 3：数据模型（实现）**
  - `src/autocs_tools/models.py`：按 entities.md 定义 Vehicle、VehiclePublic、TelemetrySnapshot、SnapshotCacheEntry、Case、CaseReceipt、ToolContext、ToolError。
    - ToolContext 增加可选字段 `risk_floor`（只接受 `RED`），见上表。
    - Case 增加 `notify_pending`；CaseReceipt 增加可选的 `notify_error`。
    - ToolError 的错误码加入 `QUEUE_UNAVAILABLE`。
  - `src/autocs_tools/schemas.py`：从 MCP工具定义.json 中取出三个工具的 inputSchema，写成常量；`validate_args(tool, args)` 实现必填、额外字段、枚举、`minLength` 的校验，不满足时返回 INVALID_ARGUMENT（BR1.2）。
- [x] **Step 4：数据模型（测试）**
  - `tests/u2_business_tools/test_models.py`：
    1. 三个工具的 schema 常量与资料中的 MCP工具定义.json 一致。
    2. 缺少 vehicle_ref、多出 `risk_hint`、category 不在枚举中，都返回 INVALID_ARGUMENT。
    3. VehiclePublic 不包含 owner_id、home_store 和手机号。
- [x] **Step 5：端口与适配器（实现）**
  - `src/autocs_tools/ports.py`：定义 VehicleRecordPort、TelemetryPort、SnapshotCache、TurnCounter、CaseRepository、CaseQueuePort（BR5.2）。
  - `src/autocs_tools/fixture.py`：从 `cs_ops_v1.json` 加载车辆、车况和变体。`FixtureRun.reset(variant, now)` 按 BR5.1 清空工单、缓存和计数；变体 fresh_timeout、stale_timeout 设置超时和对应的缓存快照，no_cache_429 设置限流且没有缓存；未知变体报错；slot_taken、dms_failure 只接受不实现。提供内存版的缓存、计数、工单库和队列，以及 `new_cases()`、`telemetry_attempts(turn_id)`。
  - `src/autocs_tools/aws_adapters.py`（只在部署模式导入 boto3 和 redis）：
    - `DynamoTurnCounter`：`attribute_not_exists(pk)` 条件 PutItem，TTL 1 小时。
    - `DynamoCaseRepository`：按上表用 `sk=OPEN` 锁记录加事务写入；升级用带 `status=open` 条件的 UpdateItem。
    - `ValkeySnapshotCache`：键 `telemetry:{tenant}:{vehicle_ref}`，TTL 24 小时，TLS 连接。
    - `SqsCaseQueue`：按逻辑队列名发送到对应地址。
    - 所有外部调用都捕获异常，转换成端口定义的错误类型，不吞掉错误。
- [x] **Step 6：端口与适配器（测试）**
  - `tests/u2_business_tools/test_adapters.py`：
    1. 夹具重置后工单、缓存和计数都为空；未知变体报错。
    2. 内存计数器与 `DynamoTurnCounter`（桩）对同一回合的第二次占位都返回 false，对首次都返回 true。
    3. `DynamoCaseRepository`（桩）在事务条件失败时读取锁记录并返回已有工单。
    4. `SqsCaseQueue` 按队列名选择地址；缺少地址时构造失败。
    5. `ValkeySnapshotCache`（桩）的键带租户。
- [x] **Step 7：业务服务（实现）**
  - `src/autocs_tools/services/vehicle.py`：BR2.1、BR2.2。先 `find(vehicle_ref)`，再调用 U1 的 `check_vehicle_access`；不存在和无权限都返回 NOT_ACCESSIBLE。brand 从车型名称前缀推导。
  - `src/autocs_tools/services/telemetry.py`：BR3.1 至 BR3.6，按 functional-spec.md 的 WF2 实现，另加上表中的两项调整（按回合合计计数、按 fetched_at 计算缓存年龄）。同一回合同一车辆的第二次调用返回第一次的结果；阈值从 U1 RuleSet 读取；`now` 在部署模式下取系统时钟，进程内模式下取夹具时钟。
  - `src/autocs_tools/services/case.py`：BR4.1 至 BR4.7。
    - 风险等级取 RuleSet 中症状码对应的等级；OTHER 或空时取 GREEN；ToolContext 带 `risk_floor=RED` 时取 RED。
    - 救援工单先调用 U1 的 `mask_location`。
    - 复用时风险升高则升级，并重新分派队列。
    - 新建或升级后先写 `notify_pending=true`，再发送消息（正文含去重键 `case_id#created` 或 `case_id#escalated`，不含手机号和完整 VIN），发送成功后清除标志。
  - `src/autocs_tools/resend.py`：`resend_pending(records, queue, repo)` 和 Lambda 入口 `handler(event, context)`，按上表处理。
- [x] **Step 8：业务服务（测试）**
  - `tests/u2_business_tools/test_vehicle.py`：
    1. 车主读取自己的 V-A01，返回公开字段，VIN 已脱敏。
    2. 读取他人车辆和不存在的车辆，返回同一个 NOT_ACCESSIBLE，消息文本相同。
  - `tests/u2_business_tools/test_telemetry.py`：
    1. V-A01 返回 live，fetched_at 为 08:28，battery_low=true（CORE-01）；V-A02 返回 low_tire=RL（CORE-03）。
    2. fresh_timeout 返回 cache（CORE-14）；stale_timeout 返回 historical 和 STALE（CORE-15）；no_cache_429 返回 none 和 RATE_LIMITED（CORE-16）。
    3. 同一回合调用两次，T-Box 只被访问一次，`telemetry_attempts` 为 1。
    4. 同一回合读取第二台车，不访问 T-Box，按缓存降级。
    5. 未授权车况返回 CONSENT_REQUIRED，不访问 T-Box。
    6. 返回的 fetched_at 不等于 now。
  - `tests/u2_business_tools/test_case.py`：
    1. CORE-17：两次转人工返回同一 case_id，第二次 reused=true，新增工单数为 1。
    2. CORE-06：V-A04 SMOKE_FIRE 进入 roadside_priority、RED，位置保存为“上海市浦东新区”。
    3. CORE-18：NO_START_LOW_12V 进入 roadside_standard、YELLOW。
    4. CORE-19：没有位置返回 LOCATION_REQUIRED，不建单。
    5. OTHER 症状加 `risk_floor=RED` 进入 roadside_priority。
    6. 先 YELLOW 后 RED，同一工单升级，escalated=true。
    7. 队列发送失败时工单仍保存，`notify_pending=true`，回执带 QUEUE_UNAVAILABLE；`resend_pending` 补发后标志清除。
    8. 队列消息正文不含手机号、完整 VIN 和位置原文。
- [x] **Step 9：工具层与 MCP 服务器（实现）**
  - `src/autocs_tools/context.py`：BR1.1。进程内模式从 `_meta` 读取 ToolContext；部署模式从 `_meta` 中的 `autocs_context` 令牌读取，用 PyJWT 按 HS256 校验签名、`exp`（有效期不超过 5 分钟）和 `aud=autocs-tools`；部署模式下出现 fixture_variant 或 now 时校验失败。失败统一返回 NOT_ACCESSIBLE，调用记录的结果码为 CONTEXT_INVALID。签名密钥从 Secrets Manager 读取并在进程内缓存 5 分钟，代码中不写密钥。
  - `src/autocs_tools/gateway.py`：`ToolGateway.call(tool, args, meta)`，按 WF1 依次处理上下文、入参校验、服务分发和错误转换；只注册三个工具（BR1.3）；写结构化调用记录（含 `rule_version`）。
  - `src/autocs_tools/inprocess.py`：`InProcessToolClient`，直接调用 ToolGateway，另提供 `reset`、`new_cases`、`telemetry_attempts` 三个测试接口。
  - `src/autocs_tools/server.py`：用 `mcp` 的 FastMCP 注册三个工具，处理函数从请求的 `_meta` 取上下文后交给 ToolGateway；`python -m autocs_tools.server` 以 streamable HTTP 方式启动，监听 `0.0.0.0:8000/mcp`（AgentCore Runtime 的 MCP 约定）。
- [x] **Step 10：工具层与 MCP 服务器（测试）**
  - `tests/u2_business_tools/test_gateway.py`：
    1. 没有上下文时返回 NOT_ACCESSIBLE，调用记录为 CONTEXT_INVALID。
    2. 部署模式下：签名正确的令牌通过；签名错误、过期、`aud` 不符、带 fixture_variant 的令牌都返回 NOT_ACCESSIBLE。
    3. 只能调用三个工具；调用 calc_maintenance 返回 INVALID_ARGUMENT。
    4. 调用记录包含 rule_version，不含手机号和完整 VIN。
    5. `InProcessToolClient` 跑通 CORE-17 的两轮转人工。
  - `tests/u2_business_tools/test_server.py`：FastMCP 服务器的工具列表正好是三个，入参 schema 与常量一致。
  - 运行 `python -m pytest tests/u2_business_tools -q`、`python -m ruff check src/autocs_tools tests/u2_business_tools`、`python -m mypy src/autocs_tools`，以及全量 `python -m pytest -q`，确认 U1 和 U3 的测试仍然通过。
- [x] **Step 11：构建配置**
  - 新建 `deploy/u2-business-tools/Dockerfile`：基于 arm64 的 Python 3.12 精简镜像，安装本包和 `aws` 可选依赖，以非 root 用户运行 `python -m autocs_tools.server`，暴露 8000 端口。
- [x] **Step 12：文档与追溯**
  - 每个模块的 docstring 写明它实现的 BR 编号和 FR 编号。
  - 编写 code-summary.md 和 traceability.json。

## 不在本单元内

- CDK 的 CoreStack 和 ToolsStack、Gateway 与 Runtime 的创建、队列数量的调整：在部署流水线阶段编写。
- Gateway 入站授权改为 RS256 和 JWKS 的方案：由 U4 基础设施设计决定；本单元先实现 `_meta` 中 HS256 令牌的校验，接口留有替换余地。
- 保养测算和预约工具（已推迟）。

## Assumptions

- 同一回合读取第二台车时返回 `reason=RATE_LIMITED`，是把“每回合一次”的上限看作一种限流。功能设计中没有写明这种情况，这是本计划的取舍。
- `notify_error`、`QUEUE_UNAVAILABLE`、`risk_floor`、`notify_pending` 是为处理评审问题新增的字段；功能设计文档本身未修改。
- 测试 schema 一致性时会读取资料中的 MCP工具定义.json，不读取黄金数据集。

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
