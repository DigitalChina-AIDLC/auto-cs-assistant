# 代码生成计划：u1-cs-backend

## Summary

- Builds: 智能客服后端（FastAPI 单进程）：规则引擎、拦截与脱敏、车辆 / 车况 / 工单工具、条款检索、Bedrock 调用、回复组装、trace、回合编排、回合 / 演示 / 测试控制接口
- Touches: 新建 `backend/`（`cs_backend/` 包、`config/` 规则文件、`tests/`、`scripts/`、`pyproject.toml`、`.env.example`、`.gitignore`）；不改动仓库里已有的文件
- Tests: 约 60 个 pytest 测试（规则与模型单元测试、工具与存储测试、编排场景测试、FastAPI 接口测试），模型调用全部用桩，不需要 AWS；修复轮（Step 14、15）按代码评审 R-01 至 R-07 修复并补约 10 个回归测试；第二轮（Step 16、17）按 R-08 至 R-11 再修复并补约 10 个回归测试

依据：`construction/u1-cs-backend/functional-design/`（entities.md、rules.md BR1.1 至 BR7.4、functional-spec.md）、`construction/u1-cs-backend/nfr-requirements/`（NFR1.x 至 NFR7.x、tech-stack-decisions.md）、`construction/u1-cs-backend/infrastructure-design/`（infrastructure-specification.md、monitoring-design.md、cicd-pipeline.md）、`inception/units-generation/unit-of-work.md`、`inception/requirements-analysis/requirements.md`。本次没有 stories.md，计划步骤按 FR / BR / NFR 编号追溯。

Testing Contract：方法 test-after（org 默认），顺序为"每个可测层先实现、再写并运行该层测试"；测试策略 Minimal（每条需求至少一个可验证测试，每个组件至少一个正常路径单元测试）；fde-day1 不额外加覆盖率下限，已有测试保持通过（本仓库此前没有测试）。

## 代码布局

```
backend/
  pyproject.toml          依赖与 pytest / ruff 配置
  .env.example            环境变量说明（不含敏感值）
  .gitignore              忽略 logs/、.venv/、__pycache__/
  config/                 版本化规则文件（JSON）
  cs_backend/
    config.py             环境变量与路径配置
    clock.py              可信时钟
    models.py             实体与响应模型（Pydantic）
    rules_loader.py       规则文件加载与校验
    fixtures.py           业务样本夹具加载
    stores.py             会话存储、工单存储（接口 + 进程内实现）
    vehicle_service.py    get_vehicle、get_vehicle_status、归属查询
    case_service.py       open_case
    knowledge_base.py     条款切分与检索
    request_guard.py      脱敏、区县提取、隐私 / 服务边界 / 角色拦截
    safety_triage.py      红线、灯况、症状、车况阈值、缓存时效、队列、next_action
    model_adapter.py      Bedrock Converse 适配器与测试桩接口
    reply_composer.py     固定模板、模型生成、后置检查、citations
    trace_recorder.py     trace 记录与脱敏、本地日志
    orchestrator.py       回合编排（functional-spec 第 1 节 9 步）
    app.py                FastAPI 应用、路由、模式开关、静态托管
  scripts/
    check.ps1、check.sh   本地检查脚本
    secret_scan.py        密钥扫描
    bedrock_smoke.py      Bedrock 冒烟
    run.ps1、run.sh       启动脚本
  tests/                  pytest 测试
```

夹具、业务规则、知识库直接从资料包目录只读加载（路径在 `config.py` 中可配置），不复制，也不修改资料包中的任何文件。黄金数据集不被后端读取（FR7.3）。

## 步骤

### 第一部分：项目骨架与测试运行器

- [ ] **Step 1：项目骨架与生产配置**（NFR6.1、NFR6.2）
  - 新建 `backend/pyproject.toml`：Python 3.11 及以上；依赖 fastapi、uvicorn、pydantic v2、boto3；开发依赖 pytest、httpx、ruff；ruff 配置；pytest 配置（`testpaths = ["tests"]`，`pythonpath = ["."]`）。
  - 新建 `backend/.env.example`（`APP_MODE`、`AWS_REGION`、`BEDROCK_MODEL_ID`、`BEDROCK_GUARDRAIL_ID`、`BEDROCK_GUARDRAIL_VERSION`、`LOG_LEVEL`、`DATA_PACK_DIR`、`PORT`，都不含敏感值）与 `backend/.gitignore`。
  - 新建 `cs_backend/config.py`：读取环境变量；`APP_MODE` 取 production（默认）、demo、test；资料包路径默认指向仓库内 `汽车行业智能客服系统/汽车行业智能客服系统资料包`。
  - 新建 `cs_backend/clock.py`：可信时钟接口，默认取 `2026-12-03T08:30:00+08:00` 风格的注入时间或系统时间，北京时区（NFR4.1、NFR4.2）。
- [ ] **Step 2：测试运行器就绪**
  - 新建 `backend/tests/conftest.py`（公共夹具：可注入时钟、模型桩、测试用 App 工厂）与 `backend/tests/test_smoke.py`（导入包并断言版本号存在）。
  - 运行命令 `python -m pytest backend/tests -q`，确认可运行，记录在 `unit-test-instructions.md`。

### 第二部分：数据模型与规则配置

- [ ] **Step 3：实体模型与规则文件（实现）**（entities.md 全部实体；BR1.1、BR1.3、BR1.4、BR4.2、BR5.3、BR5.4、BR2.4、NFR2.6）
  - `cs_backend/models.py`：TrustedContext、ConversationSession（含 symptom_code、risk_level、location_district，BR6.3、BR1.8）、Vehicle、TelemetrySnapshot、StatusReading、Case、TurnTrace、TurnResult（result 固定包含 FR6.1 的 14 个字段，不适用为 null，BR6.1）、Clause、ReplyTemplate、DistrictEntry；枚举 RiskLevel、Status、ResultCode（NFR7.8 枚举）。
  - `backend/config/red_line_rules.json`：每条规则含 symptom_code、subjects（可为空）、states、max_gap（缺省 8）、excludes；内容按 BR1.1，含"打不着火""点不着火""着不了火""打不着"排除词。
  - `backend/config/icon_aliases.json`：别名到 lamp_table 图标（BR1.3）。
  - `backend/config/guard_rules.json`：脱敏规则、隐私字段、服务边界、坐席代约关键词（BR5.3、BR2.4、BR5.4）。
  - `backend/config/districts_shanghai.json`：上海市 16 个区及别名（如"浦东新区""浦东"补全为"上海市浦东新区"）（BR4.2）。
  - `backend/config/reply_templates.json`：ReplyTemplate 各 reply_type 的固定文本与 clause_ids；红线模板原样使用 TRI-01 固定话术（BR1.1、BR7.4）。
  - `cs_backend/rules_loader.py`：加载 `业务规则.json`（CS-DEC-V1）与上述文件，组装 RuleSet、GuardRuleSet；任一文件缺失或格式错误时抛出启动错误（NFR2.6）。
- [ ] **Step 4：数据模型与规则文件（测试）**
  - `tests/test_models_and_rules.py`：TurnResult 序列化后 result 含全部 14 个键；规则文件能加载且版本为 CS-DEC-V1；缺字段的规则文件导致加载失败；区划表含 16 个区且"浦东"补全为"上海市浦东新区"。

### 第三部分：数据访问与工具

- [ ] **Step 5：夹具、存储、车辆与工单工具、条款检索（实现）**（BR2.2、BR3.1、BR3.3、BR4.1、BR4.3、BR4.4、BR5.2、BR7.3、NFR3.2、NFR3.9、NFR5.1 至 NFR5.3）
  - `cs_backend/fixtures.py`：加载 `业务样本.json`（actors、vehicles、variants），支持重置。
  - `cs_backend/stores.py`：SessionStore 与 CaseStore 接口及进程内实现（加锁；会话闲置 30 分钟过期，NFR3.9；工单唯一键 (tenant_id, vehicle_ref, category)，status = open 时唯一）。
  - `cs_backend/vehicle_service.py`：`get_vehicle(vehicle_ref)`、`get_vehicle_status(vehicle_ref)` 与只读归属查询；参数按 `MCP工具定义.json` 的 inputSchema 校验（NFR5.1）；归属规则按 BR5.2，失败统一 NOT_ACCESSIBLE；未授权 CONSENT_REQUIRED；按夹具变体模拟超时与限流，取缓存后交给 SafetyTriage 判时效（BR3.3）；返回只含 vin_masked，不含手机号与完整 VIN。
  - `cs_backend/case_service.py`：`open_case`，参数按 MCP inputSchema 校验；经 VehicleService 校验归属；roadside 缺 location_district 返回 LOCATION_REQUIRED；队列按 risk(symptom_code) 与编排器传入的回合 risk_level 较高者分派（BR4.3）；同键开放工单复用，风险升高时升级并 escalated = true（BR4.4）；测试编号 `T-{tenant}-{vehicle_ref}-{category}-01`；提供工单新增量计数与重置。
  - `cs_backend/knowledge_base.py`：只从 `02-知识库` 目录读取 Markdown，按 `## TRI-01 · ...` 这类标题切分为 Clause；按编号取条款、按文本检索；索引中出现非 `02-知识库` 文件时启动失败（BR7.3、NFR3.7）。
- [ ] **Step 6：数据访问与工具（测试）**
  - `tests/test_vehicle_service.py`：OW-A1 取 V-A01 成功且无完整 VIN；OW-A1 取 V-A03 与 CS-A 取 V-B01 返回 NOT_ACCESSIBLE（CORE-09、CORE-10）；V-A03 车况返回 CONSENT_REQUIRED；V-A01 实时 11.1 V、fetched_at 08:28、live；fresh_timeout 得 cache（08:15）；stale_timeout 得 historical / STALE（08:14）；no_cache_429 得 none / RATE_LIMITED；参数多余字段被拒绝。
  - `tests/test_case_service.py`：handoff 进 service_desk 且编号为 T-A-V-A01-handoff-01；重复提交返回同一编号、新增量为 1（CORE-17）；SMOKE_FIRE 救援进 roadside_priority（T-A-V-A04-roadside-01）；NO_START_LOW_12V 救援进 roadside_standard；缺位置返回 LOCATION_REQUIRED 且不新增；风险升高时 escalated = true；他人车辆返回 NOT_ACCESSIBLE。
  - `tests/test_knowledge_base.py`：能取到 TRI-01 至 TRI-03、CSR-01 至 CSR-04、APT-01；索引中没有 `04-黄金数据集` 的文件（FR7.3）。
  - `tests/test_stores.py`：会话闲置 30 分钟后过期；工单唯一键按租户隔离。

### 第四部分：业务逻辑

- [ ] **Step 7：拦截、规则引擎、模型适配器、回复组装、trace、编排（实现）**（BR1.1 至 BR1.8、BR2.1、BR2.3、BR2.4、BR3.1 至 BR3.4、BR4.1、BR4.2、BR4.5、BR5.1、BR5.3 至 BR5.5、BR6.3、BR7.1、BR7.4、NFR1.x、NFR2.3、NFR2.7、NFR3.3、NFR3.4、NFR7.4、NFR7.10）
  - `cs_backend/request_guard.py`：脱敏（手机号、17 位 VIN、街道 / 门牌 / 地标）；按区划表提取区县并补全；依次判 PRIVATE_FIELDS（只拦敏感字段，点名查车放行）、ROLE_DENIED（角色为 agent 的代约与工位操作）、SERVICE_BOUNDARY。
  - `cs_backend/safety_triage.py`：红线文本规则（主体词加状态词，间隔不超过 max_gap；subjects 为空只看状态词；排除词按状态词位置判断，BR1.1）；图标别名与 lamp_table 查表、颜色冲突取高风险、红色无图标中断（BR1.3、BR1.4）；症状码封闭枚举校验与定级（BR1.6）；车况阈值与"仅无法启动类才用电压佐证"（BR3.2）；缓存时效 15 分钟含边界（BR3.3）；救援队列与 next_action 映射（BR1.7、BR4.3）。
  - `cs_backend/model_adapter.py`：`ModelAdapter` 接口（`extract`、`compose`）；`BedrockModelAdapter` 用 boto3 Converse，temperature 0，模型标识来自配置（NFR2.7）；botocore 关闭自动重试（max_attempts 为 1）、连接超时 2 秒，读取超时按回合剩余预算计算、上限 6 秒（NFR7.4、NFR7.10），按超时值缓存客户端；抽取要求返回固定 JSON，枚举外取值、解析失败、超时一律返回"未知"并带 result_code（MODEL_TIMEOUT、MODEL_ERROR、MODEL_PARSE_ERROR，NFR2.3）；可选附带 Guardrail；只接收脱敏文本（NFR3.4）。
  - `cs_backend/reply_composer.py`：按 reply_type 选固定模板；triage_guidance 由模型基于条款文本和已定事实生成，再做后置检查：红色等级无继续行驶类表述（BR1.2）、写快照时刻而非查询时刻（BR3.4）、无回执不说"已为您登记"、不说已到达或承诺时间（BR4.5）、无金额与保修结论（BR2.4）、附免责提示；任一检查失败回退固定模板并标 POSTCHECK_FALLBACK；按 BR7.4 给 citations；输出前脱敏（NFR3.3）。
  - `cs_backend/trace_recorder.py`：组装 TurnTrace（匿名租户引用、脱敏参数、延迟、result_code）；写入 `backend/logs/turns-YYYYMMDD.jsonl`（BR7.1、NFR7.1、NFR7.2、NFR7.9）。
  - `cs_backend/orchestrator.py`：按 functional-spec 第 1 节 9 步执行：会话加载（会话 RED 不重复中断，BR1.8）；RequestGuard 拦截（命中时仍跑一次红线文本规则）；红线文本规则；模型抽取；灯况与症状判定（无症状继续）；车辆解析（点名优先，鉴权通过后才切换并清空上一车辆事实，本轮区县保留，BR2.1、BR5.5）；车况读取条件与每回合最多一次（BR3.1）；工单缺项顺序（先位置后症状，BR4.2）；回复、trace、会话写回一定执行（BR6.3）；追问最多 3 轮（BR1.5）；回合总预算 8 秒。
- [ ] **Step 8：业务逻辑（测试）**
  - `tests/test_request_guard.py`：CORE-12 原句得 PRIVATE_FIELDS；CORE-09、CORE-10 原句不命中 PRIVATE_FIELDS；CORE-20 原句（角色 agent）得 ROLE_DENIED；CORE-13 原句得 SERVICE_BOUNDARY；手机号、17 位 VIN、街道被脱敏；"上海市浦东新区张江地铁站旁边的停车场"得"上海市浦东新区"，"我在浦东"补全为"上海市浦东新区"。
  - `tests/test_safety_triage.py`：CORE-04 原句经别名表得 OIL_PRESSURE_RED；CORE-05、CORE-06 原句命中 BRAKE_SOFT、SMOKE_FIRE；CORE-01、CORE-08 原句不命中任何红线；单说"有焦糊味"命中 SMOKE_FIRE；"胎压灯亮了"定码 TPMS_LOW；"仪表上亮了个灯"无法定码；11.1 V 加无法启动类佐证 NO_START_LOW_12V，单查电压不改写症状；RL 1.6 bar 判欠压；15 分钟为 cache、16 分钟为 historical；RED 进 roadside_priority；next_action 映射。
  - `tests/test_model_adapter.py`：用桩客户端验证 temperature 0 与模型标识；超时、错误、无法解析返回"未知"与对应 result_code；剩余预算 2 秒时读取超时被截短；剩余不足 1 秒时跳过生成；枚举外取值被丢弃。
  - `tests/test_reply_composer.py`：红色等级回复含"可以慢慢开到服务区"时回退模板；写成查询时刻时回退；无回执写"已为您登记"时回退；citations 按回复类型给出。
  - `tests/test_orchestrator.py`（模型桩按关键词返回确定结果）：覆盖核心场景 CORE-01、02、03、04、05、06（两轮）、07、08、09、10、11、12、13、14、15、16、17（两轮）、18、19、20，逐项断言 status、result 关键字段、工具调用集合（必调与禁调）、citations 与工单新增量；另测追问达到 3 轮后改为提供转人工、点名他人车辆被拒后会话保持原样。

### 第五部分：接口层

- [ ] **Step 9：FastAPI 应用与路由（实现）**（BR5.1、BR6.1、BR6.2、BR7.2、NFR3.1、NFR3.6、NFR3.8、NFR5.4、NFR7.8）
  - `cs_backend/app.py`：应用工厂按 APP_MODE 注册路由；回合接口为同步 `def`（线程池执行）。
  - `POST /api/turn`：请求只含 session_id 与 message（长度上限 2000），正文中的 tenant / role / actor 字段被忽略；会话无效或过期返回 401；返回 TurnResult。
  - `GET /api/demo/identities`、`POST /api/demo/login`：仅 demo 或 test 模式注册。
  - `POST /api/test/reset`、`GET /api/test/counters`：仅 test 模式注册；reset 按 setup 设置 actor_id、selected_vehicle、now、fixture_variant，返回 session_id；counters 返回工单新增量与预约新增量（固定 0）。
  - `GET /healthz`：返回 200 与规则版本。
  - 静态托管：`/` 返回仓库 `web/index.html`，`/static/` 提供 `web/` 下其他文件；`web/` 不存在时 `/` 返回简短说明（U2 尚未构建）。
  - 非 production 模式启动时输出 WARNING 日志。
- [ ] **Step 10：接口层（测试）**
  - `tests/test_api.py`：默认模式应用中 `/api/test/*` 与 `/api/demo/*` 返回 404；test 模式下 reset 后 CORE-01 回合返回 completed 与 14 个 result 键；正文伪造 tenant 不影响结果；无效 session_id 返回 401；超长消息返回 400；counters 在 CORE-17 两轮后为 1；`/healthz` 返回 200；demo 模式 identities 不含完整 VIN 与手机号；5 个并发会话各跑一回合结果互不串号（模型桩模拟 2 秒延迟，耗时不超过 8 秒）。

### 第六部分：前端

- [ ] **Step 11：前端行为**：不适用，网页界面由 U2 构建；本单元只提供静态托管（Step 9）。

### 第七部分：环境、构建与文档

- [ ] **Step 12：检查脚本、冒烟与启动脚本**（cicd-pipeline.md；NFR6.1、NFR6.3）
  - `scripts/check.ps1` 与 `scripts/check.sh`：依次运行 `ruff format --check`、`ruff check`、`python backend/scripts/secret_scan.py`、`python -m pytest backend/tests -q`，任一失败返回非零。
  - `scripts/secret_scan.py`：扫描 `backend/` 下文件中以 AKIA 或 ASIA 开头的访问密钥 ID、`aws_secret_access_key` 字样与凭证文件路径拼接。
  - `scripts/bedrock_smoke.py`：用配置的区域与模型发起一次最小 Converse 调用，失败时输出区域、模型标识与错误码。
  - `scripts/run.ps1` 与 `scripts/run.sh`：以指定 APP_MODE 启动 Uvicorn，只监听 127.0.0.1。
- [ ] **Step 13：文档与追溯**
  - 在 `code-summary.md` 中记录运行方式、文件清单、实现决定与偏差；生成 `source-manifest.json` 与 `traceability.json`（由编排者在 Step 5 完成）。

### 第八部分：审查修复（按代码评审 R-01 至 R-07，用户要求全部修复）

- [ ] **Step 14：修复实现**（BR1.2、BR4.1、BR2.4、BR2.3、BR6.3、NFR7.8、NFR7.9）
  - R-01 红线后追问（BR1.2、BR1.8）：`reply_composer.py` 的风险说明增加 RED 分支；会话风险为 RED 且本轮没有登记工单时，回复使用 TRI-01 红线安全话术加救援选项，citations 含 TRI-01，next_action 为 ROADSIDE_OFFERED；RED 后置检查的继续行驶词表加入"到店""去店里""开去 4S"等表述；模型失败时的回退草稿不得含这些表述（`orchestrator.py` 的 `_finish` 同步调整）。
  - R-02 否定意图（BR4.1）：`request_guard.py` 的 `detect_intent` 识别紧邻意图词的否定前缀（"不需要""不用""不要""别""无需"等），否定时不判为 handoff 或 roadside；否定词表加入 `guard_rules.json`。
  - R-03 "要多少"误拦截（BR2.4）：`guard_rules.json` 的服务边界 `repair_cost` 去掉单独的"要多少"，改为要求同一句里出现费用类词（钱、费用、价格、报价、多少钱）。
  - R-04 无法启动说法（BR2.3、BR3.2）：`red_line_rules.json` 的无法启动词表补充"点不着""打不起来""启动不起来""发动不了"等常见说法（不影响 SMOKE_FIRE 的排除词）。
  - R-05 步骤 9 错误边界（BR6.3）：`orchestrator.py` 把回复组装、trace、会话写回也纳入错误边界；失败时回退到固定兜底文本，照常记录 result_code = INTERNAL_ERROR 的 trace，不返回 500。
  - R-06 trace 中的 status（NFR7.8）：`models.py` 的 TurnTrace 增加 `status` 字段（取值同 TurnResult.status，NFR7.8 要求的每回合 status 指标），`trace_recorder.py` 写入日志行；traceability 中补上 NFR7.8。
  - R-07 依赖锁定（infrastructure-specification.md 依赖管理）：`pyproject.toml` 把运行与开发依赖锁定到已验证的版本（fastapi 0.165.2、starlette 1.10.0、uvicorn 0.56.0、pytest 8.4.2、ruff 0.17.6，以及当前解析到的 pydantic、boto3、httpx 版本）。
- [ ] **Step 15：修复测试**
  - `tests/test_orchestrator.py`：V-A04 第 1 轮"前机盖冒烟，还有一股焦糊味！"后第 2 轮"现在还能开吗？"，断言回复不含继续行驶与"到店"类表述、citations 含 TRI-01、next_action 为 ROADSIDE_OFFERED；"我不需要救援，我在浦东，打不着火怎么搭电？"与"不用转人工，先告诉我怎么办"不调用 open_case、工单新增量为 0；"车子点不着"读取车况并给出无法启动分支；步骤 9 抛错时返回 INTERNAL_ERROR 回合而不是 500。
  - `tests/test_request_guard.py`："电瓶电压要多少才算正常？""胎压要多少合适？"不命中 SERVICE_BOUNDARY；"修一下要多少钱？"仍命中。
  - `tests/test_reply_composer.py`：RED 等级回复含"到店检测"时回退模板。
  - `tests/test_api.py` 或 trace 测试：日志行与响应中的 trace 都含 status。
  - 运行 `python -m pytest backend/tests -q`，全部通过。

### 第九部分：第二轮审查修复（代码评审 R-08 至 R-11）

- [x] **Step 16：修复实现**（BR1.8、BR1.2、BR4.1、BR2.4）
  - R-08 会话风险只升不降（BR1.8）：`orchestrator.py` 的 `_complete` 与 `_write_back` 中，本轮判定的风险低于会话已有的 RED 时，result.risk_level 与会话都保留 RED；result.symptom_code 取本轮判定的症状码（会话中的红线症状码另存，供救援登记取最高风险）；回复使用 TRI-01 红线话术加救援选项，不给自助搭电步骤，next_action 为 ROADSIDE_OFFERED；只有新会话（重新登录或测试重置）或切换车辆时会话风险才清空。同步在 `functional-design/rules.md` 的 BR1.8 写明"会话风险只升不降"。
  - R-09 否定范围收紧（BR4.1）：`request_guard.py` 只在否定词紧挨意图词，或两者之间只隔"帮我""给我""叫""再"这类动词或助词时才算否定；"别废话转人工""不要再问我转人工"这类句子仍算要求。
  - R-10 无"钱"字的费用问法（BR2.4）：`guard_rules.json` 的 `repair_cost` 增加第二组条件：同一句里同时出现维修或更换类动词（修、换、更换、维修）和"多少"即命中；单独的"要多少"仍不命中。
  - R-11 否定词表补全（BR4.1）：`guard_rules.json` 的 `intent_negations` 补"不想""先不""没必要""暂不""不打算"。
- [x] **Step 17：修复测试**
  - `tests/test_orchestrator.py`：V-A01 三轮"前机盖冒烟，还有一股焦糊味！"→"现在车子点不着了"→"那现在还能开吗？"，第 2、3 轮 result.risk_level 都为 RED、回复含 TRI-01 话术且无搭电步骤、next_action 为 ROADSIDE_OFFERED；红线后接着"好，帮我叫救援，我在浦东"仍进入 roadside_priority。
  - `tests/test_request_guard.py`："别废话转人工""不要再问我转人工"判为 handoff；"我不想转人工"不判为 handoff；"先不叫救援""没必要叫救援"不判为 roadside；"修好要多少""换个电瓶要花多少"命中 SERVICE_BOUNDARY；"胎压要多少合适？"仍不命中。
  - 运行 `python -m pytest backend/tests -q` 与 `backend/scripts/check.ps1`，全部通过。

## 需求与步骤对照

| 需求 | 步骤 |
|---|---|
| FR1.1 至 FR1.5（红线、灯况、next_action） | 3、7、8 |
| FR2.1 至 FR2.4（车辆解析、分诊、服务边界） | 5、7、8 |
| FR3.1 至 FR3.4（车况读取与降级） | 5、7、8 |
| FR4.1 至 FR4.5（转人工与救援） | 5、7、8 |
| FR5.1 至 FR5.5（身份、租户、隐私） | 5、7、8、9、10 |
| FR6.1、FR6.3（回合 API、会话记忆） | 3、5、9、10 |
| FR6.2（U1 部分：演示登录与静态托管） | 9、10 |
| FR7.1、FR7.4（trace、citations） | 7、8 |
| FR7.2（U1 部分：测试控制接口） | 9、10 |
| FR7.3（索引排除黄金数据集） | 5、6 |
| NFR1 至 NFR7 | 3 至 12（见各步骤括号内编号） |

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
