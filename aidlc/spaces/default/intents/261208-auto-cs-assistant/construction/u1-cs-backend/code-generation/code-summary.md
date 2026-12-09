# 代码总结：u1-cs-backend

依据：`code-generation-plan.md`（Step 1 至 Step 12 已完成）、`unit-test-instructions.md`，以及开发者的构建报告。

## 运行方式

- 安装：在仓库根目录运行 `python -m pip install -e "backend[dev]"`（Python 3.11 及以上）。
- 测试：`python -m pytest backend/tests -q`（不调用 AWS，不需要网络）。
- 本地检查：`pwsh -NoProfile -File backend/scripts/check.ps1`（ruff 格式检查、ruff lint、密钥扫描、pytest）；非 Windows 用 `backend/scripts/check.sh`。
- 启动：`backend/scripts/run.ps1` 或 `run.sh`，以 `uvicorn cs_backend.app:create_app --factory` 启动，只监听 127.0.0.1；`APP_MODE=demo` 用于演示，`APP_MODE=test` 用于评测。
- Bedrock 冒烟：`python backend/scripts/bedrock_smoke.py`（需要 AWS 凭证，课前在目标账号运行）。

## 新建的文件

| 位置 | 文件 |
|---|---|
| `backend/` | `pyproject.toml`、`.env.example`、`.gitignore` |
| `backend/config/` | `red_line_rules.json`、`icon_aliases.json`、`guard_rules.json`、`districts_shanghai.json`、`reply_templates.json` |
| `backend/cs_backend/` | `__init__.py`、`config.py`、`clock.py`、`models.py`、`rules_loader.py`、`fixtures.py`、`stores.py`、`vehicle_service.py`、`case_service.py`、`knowledge_base.py`、`request_guard.py`、`safety_triage.py`、`model_adapter.py`、`reply_composer.py`、`trace_recorder.py`、`orchestrator.py`、`app.py` |
| `backend/scripts/` | `check.ps1`、`check.sh`、`secret_scan.py`、`bedrock_smoke.py`、`run.ps1`、`run.sh` |
| `backend/tests/` | `__init__.py`、`conftest.py` 与 12 个测试文件（smoke、models_and_rules、vehicle_service、case_service、knowledge_base、stores、request_guard、safety_triage、model_adapter、reply_composer、orchestrator、api） |

没有修改仓库中已有的文件；资料包目录未改动；`web/` 未创建（属于 U2）；后端不读取 `04-黄金数据集/`。安装与运行产生的 `backend/cs_backend.egg-info/`、`__pycache__/`、`backend/.ruff_cache/`、`backend/logs/` 由 `backend/.gitignore` 忽略。

## 关键实现决定

- **代码先判、模型兜底**：转人工 / 救援意图词、灯的颜色、图标别名、无法启动描述、点名车辆（V-xxx）先由代码识别；模型抽取只在代码没认出时补位，只接受封闭枚举内的取值，只能把结果升为 RED。模型超时或出错时结果仍正确（有测试）。
- **分诊词表单独存放**：灯、颜色、启动、电瓶、胎压、意图等词表放在独立的 `TriageVocabulary` 对象中，从计划中的规则文件加载，使 `RuleSet`、`GuardRuleSet` 与 entities.md 保持一致。
- **时间预算**：每次模型调用超时为 min(6 秒, 8 秒 − 已用 − 0.5 秒)，不足 1 秒时跳过调用；Bedrock 调用 temperature 0、关闭自动重试、连接超时 2 秒，按超时值缓存客户端；配置了 Guardrail 时才附带。
- **红线回复**：RED 等级的模型回复后置检查失败时回退 TRI-01 固定话术；模板文本与知识库条款一致（有测试）。
- **trace 版本**：`trace.rule_version` 记为 `CS-DEC-V1|<模型标识>|temperature=0`（NFR2.7）；`result.rule_version` 为 `CS-DEC-V1`。
- **时钟**：测试模式使用可由 `/api/test/reset` 设置的固定时钟；演示与生产模式用系统时间按北京时间（固定 +08:00 偏移，因 Windows 无时区库且计划未列入 `tzdata`）。
- **会话**：session_id 格式为 `s_` 加 32 个字符；格式错误返回 400，未知或过期返回 401；NOT_ACCESSIBLE 回合只写回 turn_count 与过期时间。
- **测试重置**：`/api/test/reset` 接受顶层或嵌套在 `setup` 下的字段；夹具中与车况无关的变体（slot_taken、dms_failure）视为无变体，未知变体名返回 400。
- **追问上限**：3 轮追问用完后，回合返回 completed、reason 为 null、clarify_limit 模板（提供转人工）、result_code CLARIFY（规格未规定此情况的 status）。

## 测试情况

- 开发者最后一次运行 `python -m pytest backend/tests -q`：154 个通过，0 个失败；`backend/scripts/check.ps1` 全部步骤通过。
- 覆盖：每条 FR 子需求至少一个测试；`test_orchestrator.py` 覆盖 CORE-01 至 CORE-20 的回合结果、工具调用集合、citations 与工单新增量；另有追问上限、点名他人车辆被拒后会话不变等场景。
- 编排者在本阶段尝试复跑测试命令时，Kiro 没有执行该命令，因此上面的结果来自开发者的运行记录，未经编排者独立复跑。

## 写了但本阶段未执行的测试

- 无。所有测试都在本地运行过。需要真实 AWS 的检查不是测试：Bedrock 冒烟脚本和 NFR7.3 的 P95 延迟测量需要在确认后的区域与模型上运行，第二天由 U3 评测脚本完成。本仓库没有 CI 配置（按基础设施设计 [Q1] 使用本地检查脚本）。

## 修复轮（计划 Step 14、15，代码评审 R-01 至 R-07）

修改的文件（未新建或删除源文件）：`backend/pyproject.toml`、`backend/config/guard_rules.json`、`backend/config/red_line_rules.json`、`backend/cs_backend/models.py`、`rules_loader.py`、`request_guard.py`、`reply_composer.py`、`orchestrator.py`、`trace_recorder.py`，测试 `test_models_and_rules.py`、`test_orchestrator.py`、`test_request_guard.py`、`test_reply_composer.py`、`test_api.py`。

- **R-01 红线后追问**：会话风险为 RED 时，分诊回复改用 TRI-01 红线话术（含救援选项），citations 加 TRI-01；继续行驶词表加入"到店""去店里""开去4S""开过去"，模型文本触发即回退；本轮无新判定、无工单、无 reason 且路由为 triage 时 next_action 为 ROADSIDE_OFFERED。
- **R-02 否定意图**：否定词（不需要、不用、不要、别、无需等）与意图词相隔不超过 3 个字且中间无标点或"了"时视为否定，不登记工单；"不用了，帮我转人工"仍算要求；模型从否定句抽出的意图同样被忽略。否定词表放在 `guard_rules.json` 的 `intent_negations`。
- **R-03**：服务边界 `repair_cost` 改为"钱、费用、价格、报价、收费"，去掉"要多少""花多少"。
- **R-04**：无法启动词表补充"点不着""打不起来""启动不起来""发动不了"等。
- **R-05**：步骤 9 出错时返回 status unavailable、result_code INTERNAL_ERROR 的兜底回合，trace 照常写入，不返回 500。
- **R-06**：TurnTrace 增加必填字段 `status`，日志行随之带上；traceability 补上 NFR7.8。
- **R-07**：依赖锁定为 fastapi 0.165.2、starlette 1.10.0、uvicorn 0.56.0、pydantic 2.11.7、boto3 1.42.7、pytest 8.4.2、httpx 0.28.1、ruff 0.17.6。
- 测试：开发者运行 `python -m pytest backend/tests -q` 为 176 passed、0 failed（修复前 154）；`backend/scripts/check.ps1` 全部通过。

## 第二轮修复（计划 Step 16、17，代码评审 R-08 至 R-11）

修改的文件（未新建或删除源文件）：`backend/cs_backend/orchestrator.py`、`reply_composer.py`、`request_guard.py`、`backend/config/guard_rules.json`，测试 `test_orchestrator.py`、`test_request_guard.py`。

- **R-08 会话风险只升不降**：会话已是 RED、本轮判出更低风险时，result.risk_level 保持 RED（symptom_code 取本轮判定值），回复用红线模板，next_action 为 ROADSIDE_OFFERED；会话保留红线症状码，之后的救援登记进入 roadside_priority；只有本轮新的红线中断才改写会话风险，切换车辆后清空。RED 后置检查加入"搭电""应急启动"。BR1.8 已写明此规则。
- **R-09 否定范围收紧**：否定词与意图词之间只允许隔"帮我、给我、替我、帮忙、帮、给、叫、再、转、找、请、个"中的词（最多 3 个）；"别废话转人工""不要再问我转人工"仍登记。
- **R-10**：`repair_cost` 增加第二条规则：同时出现"修、换、更换、维修"和"多少"即拦截；"胎压要多少合适？"不拦截。
- **R-11**：否定词表补"不想""先不""没必要""暂不""不打算"。
- 测试：开发者运行 `python -m pytest backend/tests -q` 为 190 passed、0 failed（上一轮 176）；`backend/scripts/check.ps1` 全部通过。

第二轮遗留：
- R-10 按整条消息匹配（现有规则都是整条匹配），"机油多少公里换一次？"这类保养周期问题可能被误拦为 SERVICE_BOUNDARY；第一天保养测算在范围外，资料包与测试中没有此类句子。
- 搭电文本后置检查只认"搭电""应急启动"两个词，模型换种说法时拦不住。
- 只保留会话 RED（与 BR1.8 一致）；会话 YELLOW、本轮 GREEN 时仍会降级。

## 与计划的偏差和遗留问题

- **与 BR1.7 的偏差**：BR1.7 规定本轮没有中断时 next_action 为 null；按 R-01 修复，会话 RED 延续到本轮且没有登记工单时给 ROADSIDE_OFFERED。建议之后回写 rules.md。
- **已知边界情况（未处理）**：会话为 RED 时，如果本轮由车况判出 NO_START_LOW_12V（YELLOW），本轮风险会被覆盖为 YELLOW。不在 R-01 至 R-07 范围内。
- **一条测试警告**：Starlette 1.10 提示 TestClient 使用 httpx 已不推荐、建议改用 httpx2；计划没有列入 httpx2，未安装。
- **Bedrock 未实测**：默认区域与模型仍是开发默认值，待环境负责人确认。
- **脱敏可能多删**：街道与地标规则有时会删掉普通短语（如"在路上"），只影响发给模型的文本；所有规则判定都用原文。
- **演示模式没有车况变体**：缓存与过期场景只在测试模式出现；演示模式下实时车况带着夹具中 2026-12-03 的时刻，而时钟是真实时间。
- 脚本位于 `backend/scripts/`（计划代码布局中 `scripts/` 位于 `backend/` 下）。
