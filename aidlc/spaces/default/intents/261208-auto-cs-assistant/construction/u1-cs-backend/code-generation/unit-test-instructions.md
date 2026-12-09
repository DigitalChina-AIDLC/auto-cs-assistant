# 单元测试说明：u1-cs-backend

依据：`code-generation-plan.md`（Step 2、4、6、8、10）、`construction/u1-cs-backend/nfr-requirements/tech-stack-decisions.md`（pytest、FastAPI TestClient、模型桩）、`construction/u1-cs-backend/infrastructure-design/cicd-pipeline.md`。

## 测试框架与配置

- 框架：pytest；接口测试用 FastAPI 的 TestClient（依赖 httpx）。
- 配置：`backend/pyproject.toml` 中的 `[tool.pytest.ini_options]`，`testpaths = ["tests"]`，`pythonpath = ["."]`。
- 安装：在仓库根目录运行 `python -m pip install -e "backend[dev]"`（Python 3.11 及以上）。

## 运行本单元的测试

在仓库根目录运行（只运行本单元的测试目录）：

```
python -m pytest backend/tests -q
```

这条命令在 Step 2 测试运行器就绪后即可运行。测试不调用 Bedrock，不需要 AWS 凭证，也不需要网络。

## 测试范围（Minimal 策略）

| 测试文件 | 覆盖 |
|---|---|
| `backend/tests/test_smoke.py` | 包可导入 |
| `backend/tests/test_models_and_rules.py` | 响应结构、规则文件加载与校验、区划表 |
| `backend/tests/test_vehicle_service.py` | 归属校验、授权、四种车况来源、MCP 参数校验 |
| `backend/tests/test_case_service.py` | 队列分派、幂等、升级、缺位置 |
| `backend/tests/test_knowledge_base.py` | 条款切分、排除黄金数据集 |
| `backend/tests/test_stores.py` | 会话过期、租户隔离 |
| `backend/tests/test_request_guard.py` | 脱敏、区县提取、三类拦截及反例 |
| `backend/tests/test_safety_triage.py` | 红线正例与反例、灯况、阈值、时效、队列、next_action |
| `backend/tests/test_model_adapter.py` | 推理参数、超时与错误降级、预算截短 |
| `backend/tests/test_reply_composer.py` | 后置检查回退、citations |
| `backend/tests/test_orchestrator.py` | 核心 20 个场景的回合结果、工具调用集合、工单新增量 |
| `backend/tests/test_api.py` | 模式开关、回合接口、演示与测试接口、401 与 400、并发 |

合计约 60 个测试，每条 FR 子需求至少有一个测试，每个组件至少有一个正常路径测试。

修复轮（计划 Step 15）在 `test_orchestrator.py`、`test_request_guard.py`、`test_reply_composer.py`、`test_api.py` 中补约 10 个回归测试：红线中断后追问不得出现继续行驶或到店表述、否定意图不登记工单、"要多少"类车况问法不被服务边界拦截、"车子点不着"识别为无法启动、步骤 9 出错返回 INTERNAL_ERROR 回合、trace 含 status。运行命令不变。

第二轮修复（计划 Step 17）在 `test_orchestrator.py`、`test_request_guard.py` 中再补约 10 个回归测试：红线后报无法启动再追问时风险保持 RED、无标点的真实转人工请求仍登记、补全的否定说法不登记、不带"钱"字的维修费用问法被拦截。运行命令不变。

## 覆盖率目标

fde-day1 计划不设行覆盖率下限；本单元不配置覆盖率阈值。若之后设定项目级覆盖率下限，由 Build and Test 在完整测试集上衡量。

## 桩与模拟

- 模型：测试使用 `ModelAdapter` 接口的桩实现，按消息关键词返回确定的抽取结果，生成调用返回固定文本；超时、错误、无法解析由桩按参数模拟。
- boto3：`test_model_adapter.py` 用伪造的 Bedrock 客户端对象检查请求参数（temperature、模型标识、超时），不发出网络请求。
- 时钟：通过可信时钟接口注入，缺省 `2026-12-03T08:30:00+08:00`。

## 测试数据

- 夹具：资料包 `03-实现资料/业务样本.json`（只读）；每个测试前重置夹具与存储。
- 规则：资料包 `03-实现资料/业务规则.json` 与 `backend/config/` 下的规则文件。
- 知识库：资料包 `02-知识库/`（只读）。
- 测试不读取 `04-黄金数据集/`；核心场景的输入句子直接写在测试中。
