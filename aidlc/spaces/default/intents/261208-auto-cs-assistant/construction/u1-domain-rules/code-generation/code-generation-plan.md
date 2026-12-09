# 代码生成计划：U1 u1-domain-rules

## Summary

- Builds: 确定性规则库 `autocs_rules`，包含规则加载、身份权限、隐私脱敏、两道红线检查、分诊和路由结果对照
- Touches: `pyproject.toml`、`src/autocs_rules/`（含 `data/` 下两个 JSON 文件）、`tests/u1_domain_rules/`
- Tests: 约 40 个 pytest 单元测试，其中红线口语测试集为参数化测试，不少于 24 条

## 依据

- 功能设计：`construction/u1-domain-rules/functional-design/`，包括 entities.md、rules.md（BR1.1 至 BR6.2）和 functional-spec.md
- NFR 需求：`construction/u1-domain-rules/nfr-requirements/`，包括 security-requirements.md（NFR1.1 至 NFR8.2）和 tech-stack-decisions.md
- 基础设施：`construction/u1-domain-rules/infrastructure-design/cicd-pipeline.md`
- 单元定义：`inception/units-generation/unit-of-work.md`（U1）；需求：`inception/requirements-analysis/requirements.md`
- Testing Contract：test-after，Minimal 测试策略，express 范围

## 实现步骤

- [ ] **Step 1：项目结构与配置**
  - 在仓库根目录新建 `pyproject.toml`：项目名 `autocs`，要求 Python 3.12 及以上，依赖 `pydantic>=2.7,<3`，开发依赖 `pytest>=8`、`ruff>=0.5`、`mypy>=1.10`。
  - 包路径采用 src 布局：`src/autocs_rules/`，包含 `__init__.py` 和 `py.typed`。`data/*.json` 声明为包数据。
  - 在 `pyproject.toml` 中配置 ruff（line-length 100）和 mypy（strict）。
  - 依据：tech-stack-decisions.md；对应 FR9.3。
- [ ] **Step 2：测试运行器**
  - 在 `pyproject.toml` 中配置 pytest：`testpaths=["tests"]`，`pythonpath=["src"]`。
  - 新建 `tests/u1_domain_rules/__init__.py` 和 `tests/u1_domain_rules/conftest.py`，conftest 提供已加载 RuleSet 和词典的 fixture。
  - 本单元的测试命令为 `python -m pytest tests/u1_domain_rules -q`，记录在 unit-test-instructions.md。
- [ ] **Step 3：数据模型与规则数据（实现）**
  - `src/autocs_rules/models.py`：用 pydantic 定义 entities.md 中的全部实体，每个实体使用 `frozen=True`：
    - RuleSet、LampEntry、RedLineLexicon、LexiconEntry
    - ActorContext、AccessDecision
    - SafetySlots（字段：lamp_color、lamp_icon、symptom_text、topic、no_start_branch、redline_suspected）
    - SafetyVerdict
    - TelemetryEvidence
    - TriageAssessment（字段：turn_id、status、risk_level、symptom_code、safety_interrupt、next_action、reason、telemetry_required、low_tire、citations，另加 rule_version）
    - RouteOutcome
  - SafetyVerdict 和 TriageAssessment 都带 rule_version 和 lexicon_version 两个版本字段（BR1.2）。
  - `src/autocs_rules/data/business_rules.json`：与资料 `03-实现资料/业务规则.json` 内容逐字节一致。用 ASCII 文件名，便于打包；Step 4 有一个测试校验两者一致。
  - `src/autocs_rules/data/redline_lexicon.json`：词典版本 RL-LEX-V1，覆盖 7 个红线症状码，每个症状码都有单词条目（any_terms）和组合条目（all_of_groups）。词条示例：
    - SMOKE_FIRE：冒烟、起火、着火、焦糊味、烧焦味
    - BRAKE_SOFT：刹车软、刹车失灵、刹不住、踩到底；组合条目为“刹车”加“软/没反应/到底”
    - OIL_PRESSURE_RED：机油压力；组合条目为“红”加“油壶/机油”
    - COOLANT_TEMP_RED：开锅、水温报警；组合条目为“红”加“水温/温度计”
    - HV_BATTERY_RED：高压告警、动力电池故障；组合条目为“红”加“高压/动力电池/电池”
    - STEERING_FAILURE：转向失灵、方向盘打不动；组合条目为“方向盘”加“沉/重/打不动”
    - ACCIDENT_INJURY：组合条目为“撞/事故/追尾”加“受伤/流血/伤人”
  - `src/autocs_rules/loader.py`：`load_rules(path=None)` 和 `load_lexicon(path=None)` 默认读取包内数据文件。文件缺失、JSON 无法解析、缺字段、同一症状码出现在多个等级、词典没有覆盖全部 RED 症状码，这些情况都抛出 `RulesLoadError`（BR1.1，NFR8.2）。
  - 依据：BR1.1 至 BR1.3、NFR1.1；对应 FR9.3、FR2.1。
- [ ] **Step 4：数据模型与规则数据（测试）**
  - `tests/u1_domain_rules/test_loader.py`，包含以下测试：
    1. 加载成功后，版本为 CS-DEC-V1，阈值为 11.8、0.75、15、3。
    2. 包内 business_rules.json 与资料原文件逐字节一致；资料文件不存在时跳过此测试。
    3. 文件缺失时抛出 RulesLoadError。
    4. JSON 损坏时抛出 RulesLoadError。
    5. 同一症状码出现在多个等级时抛出 RulesLoadError。
    6. 词典缺少某个 RED 症状码时抛出 RulesLoadError。
    7. 词典中每个 RED 症状码都同时有单词条目和组合条目。
  - 运行 `python -m pytest tests/u1_domain_rules -q`。
- [ ] **Step 5：业务逻辑（实现）**
  - `src/autocs_rules/access.py`：
    - `build_actor_context(actor_id, registry)`：registry 由调用方传入，即 U2 夹具中的 actors 列表；身份未知时抛出 `UnknownActorError`（BR2.1）。
    - `check_vehicle_access(actor, vehicle)`：vehicle 为 None 表示车辆不存在；无权访问时统一返回 NOT_ACCESSIBLE（BR2.2、BR2.3）。
    - `check_operation(actor, intent)`：坐席的 appointment 意图返回 ROLE_DENIED（BR2.4）。
  - `src/autocs_rules/privacy.py`：
    - `mask_vin`、`mask_location`、`mask_phone`、`mask_text`（BR3.1 至 BR3.3）。
    - `mask_location` 的截断规则：在第一个“区”“县”“旗”处截断；没有区县、但有县级市时（例如“苏州市昆山市花桥镇”），截断到第二个“市”；都匹配不到时只保留省市两级。截断时排除“小区”“景区”“园区”中的“区”字。
    - `detect_private_request(text)`：完整 VIN、手机号、电话号码这类请求返回 True（BR3.4）。“他人车辆”不由这里判定，由 U4 的车辆解析加 BR2.2 判为 NOT_ACCESSIBLE。
  - `src/autocs_rules/safety.py`：
    - `normalize(text)`：全角转半角、删除空白和标点、转小写。
    - `lexicon_check(text, rules, lexicon)`：同时命中多个症状码时，按 symptom_risk.RED 的顺序取第一个；否定词不撤销命中（BR4.1、BR4.2、BR4.4）。
    - `slot_check(slots, rules, lexicon)`：按 BR4.3 判定。红色灯但图标未知时，symptom_code 取 OTHER，risk_level 取 RED。槽位只能增加命中，不会撤销第一道检查的结果。
    - `FORBIDDEN_RED_PHRASES`：BR4.5 的 6 条禁用表述。
  - `src/autocs_rules/triage.py`：
    - `telemetry_required(...)`（BR5.4）。
    - `triage(slots, vehicle_facts, evidence, clarify_turns, rules, turn_id)`：依次处理 BR5.1 故障灯查表、BR5.2 追问上限、BR5.3 无法启动分支、BR5.5 未授权、BR5.6 车况判据、BR5.7 车况不可用时的状态、BR5.8 下一步动作。
    - evidence.active_lamps 中有红色灯时，返回 safety_interrupt=true 的 RED 结果（BR5.6）。
    - 历史快照（historical）只用于披露，不作为定级佐证。
  - `src/autocs_rules/routes.py`：`ROUTE_OUTCOMES` 对照表，以及 `route_outcome(route)`（BR6.1、BR6.2）。
  - `src/autocs_rules/__init__.py`：导出以上公共接口。
  - 依据：BR2 至 BR6；对应 FR1.1、FR1.4、FR2.1、FR2.2、FR3.1 至 FR3.3、FR4.1、FR7.1 至 FR7.3。
- [ ] **Step 6：业务逻辑（测试）**
  - `tests/u1_domain_rules/test_access.py`：
    - 未知身份被拒绝。
    - 车主访问本人车辆时允许。
    - 他人车辆、跨租户车辆、不存在的车辆，三者返回完全相同的 NOT_ACCESSIBLE。
    - 坐席的预约意图返回 ROLE_DENIED。
    - 坐席查询本租户车辆时允许。
  - `tests/u1_domain_rules/test_privacy.py`：
    - VIN 只保留后 4 位。
    - “上海市浦东新区沪南公路边上”变为“上海市浦东新区”。
    - “苏州市昆山市花桥镇”变为“苏州市昆山市”。
    - 含“小区”的地址不会在“小”字处截断。
    - 手机号替换为“[已隐藏]”。
    - CORE-12 原句被识别为隐私字段请求。
  - `tests/u1_domain_rules/test_safety.py`：
    - 红线口语测试集为参数化测试，不少于 24 条。每个 RED 症状码至少 3 条，并包含 CORE-04、CORE-05、CORE-06 原句。
    - 否定词不撤销命中。
    - 红色灯但图标未知时判为 RED 和 OTHER。
    - redline_suspected 为真时判为命中。
    - 普通黄灯描述不判为红线。
    - 禁用表述清单共 6 条。
  - `tests/u1_domain_rules/test_triage.py`：
    - 黄色发动机故障灯：MIL_YELLOW、YELLOW、APPOINTMENT_OFFERED。
    - 灯况不清，第 1 轮返回 needs_input 和 LAMP_DETAIL_REQUIRED；第 3 轮后改为 HANDOFF_OFFERED。
    - 仪表暗加 11.1V：NO_START_LOW_12V。
    - 左后轮 1.6 bar（推荐值 2.4）：low_tire=RL、TPMS_LOW。
    - 未授权：needs_input 和 CONSENT_REQUIRED，且 telemetry_required=false。
    - 缓存可用：completed。过期：unavailable 和 STALE。无缓存：unavailable 和 RATE_LIMITED。
    - 车况中出现红色灯时转为 RED。
  - `tests/u1_domain_rules/test_routes.py`：
    - 对照表覆盖 18 类路由。
    - 服务边界返回 blocked、SERVICE_BOUNDARY、APPOINTMENT_OFFERED、CSR-04。
  - `tests/u1_domain_rules/test_determinism.py`：同一输入运行 3 次，结果相同（NFR2.1）。
  - 运行 `python -m pytest tests/u1_domain_rules -q`，以及 `python -m ruff check src/autocs_rules tests/u1_domain_rules` 和 `python -m mypy src/autocs_rules`。
- [ ] **Step 7：文档与追溯**
  - 在每个模块的 docstring 中注明它实现的 BR 编号。
  - 在 code-summary.md 中记录文件清单、实现决定和测试结果，并编写 traceability.json。

## Loop-back 1 修复（构建与测试阶段发现）

离线评测中，车主说“打不着火”“我的车打不着火了”被红线词典判为 SMOKE_FIRE：词条“着火”按子串匹配，命中了“打不着火”里的“着火”（CORE-01、CORE-08）。这会把普通的无法启动误升级为红线。

- [x] **Step 8：红线词典排除短语（实现）**
  - `src/autocs_rules/models.py` 的 `LexiconEntry` 增加可选字段 `exclude_terms`（默认空）。
  - `src/autocs_rules/safety.py` 的词典匹配：先把原文中出现的排除短语替换掉，再做 `any_terms` 和 `all_of_groups` 的匹配。
  - `src/autocs_rules/data/redline_lexicon.json` 的 SMOKE_FIRE 词条加入排除短语：“打不着火”“打不着”“点不着火”“着不了火”“打着火”“点着火”“着车”“不着火”；词典版本升为 `RL-LEX-V2`。
- [x] **Step 9：红线词典排除短语（测试）**
  - 新增回归：“早上打不着火，按启动键没反应”“我的车打不着火了”“点不着火”不命中红线。
  - 保留真实起火的命中：“车着火了”“发动机舱着火”“打不着火，而且车头冒烟”“着火了快救命”仍判为 SMOKE_FIRE。
  - 运行 `python -m pytest tests/u1_domain_rules -q`、全量 `python -m pytest -q`、`python -m ruff check src/autocs_rules tests/u1_domain_rules`、`python -m mypy src/autocs_rules`。

## 不在本单元内

- API 接口层和前端：U1 是库，没有这两层。
- 数据库与持久化：U1 无状态，不涉及。
- 部署产物：U1 没有部署环境，由 U2 和 U4 的构建一起打包。

## Assumptions

- Step 5 的 `check_vehicle_access` 用 vehicle 为 None 表示“车辆不存在”。这样不存在的车辆和无权访问的车辆可以返回同一个 NOT_ACCESSIBLE（BR2.3）。这不是新的数据模型元素，只是接口约定。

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
