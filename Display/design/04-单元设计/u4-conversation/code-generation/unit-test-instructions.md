# 单元测试说明：U4 u4-conversation

## 测试框架与配置

- 测试框架使用 pytest，配置沿用仓库根目录 `pyproject.toml` 中已有的设置（`testpaths=["tests"]`、`pythonpath=["src"]`）。
- 测试文件放在 `tests/u4_conversation/`。`conftest.py` 提供：已重置的 U2 InProcessToolClient、U3 LocalRetriever、规则化模型桩、放行的 Guardrail 桩、内存会话存储、内存 trace 收集器，以及按 actor_id 构造回合请求的辅助函数。
- 环境准备：在仓库根目录执行一次 `python -m pip install -e ".[dev]"`，会装上 `strands-agents`、`starlette`、`uvicorn` 和 `pyjwt[crypto]`。AWS 和模型调用都用桩，不需要 AWS 凭证，也不需要安装 `aws` 可选依赖。

## 运行本单元的测试

在仓库根目录执行：

```bash
python -m pytest tests/u4_conversation -q
```

代码检查和类型检查：

```bash
python -m ruff check src/autocs_conversation tests/u4_conversation
python -m mypy src/autocs_conversation
```

全量回归（确认 U1、U2、U3 不受影响）：

```bash
python -m pytest -q
```

## 测试范围

| 测试文件 | 覆盖内容 |
|---|---|
| test_models.py | ResultPayload 序列化、IntentFrame 与 SafetySlots |
| test_privacy.py | NFR3.1，BR5.3 的区县提取 |
| test_adapters.py | NFR2.5、NFR4.2、NFR4.3，Guardrail 结果解析，规则化模型桩 |
| test_orchestrator.py | BR1 至 BR5，FR1 至 FR7，NFR1.1、NFR1.4、NFR2.1、NFR4.9、NFR4.10、NFR5.1 |
| test_composer.py | BR2.4、BR2.5、BR5.4、BR6.1，NFR1.2、NFR1.5 |
| test_trace.py | NFR3.2、NFR6.1 至 NFR6.3 |
| test_session.py | BR1.3、BR7.1、BR7.2，FR8 |
| test_api.py | BR1.1、BR1.2，NFR4.1、NFR4.4、NFR5.3，local_app |

## 覆盖率目标

express 范围没有项目级的行覆盖率下限。

## 模拟与桩

- 模型：规则化模型桩（包内 `adapters/stub_model.py`）；需要模拟模型输出不符 schema 或措辞违规时，在测试中用简单的替身覆盖。
- Guardrails、Bedrock 检索、AgentCore Memory、CloudWatch、Secrets Manager、Cognito JWKS：都通过构造参数注入桩对象，不使用 moto，不访问网络。
- 部署模式的 Cognito 令牌用测试中生成的 RSA 密钥签发；U2 上下文令牌用测试密钥签发，并用 U2 的校验函数验证。

## 测试数据

- 车辆、车况、身份和变体：U2 夹具 `src/autocs_tools/data/cs_ops_v1.json`。
- 知识条款：U3 `src/autocs_knowledge/data/clauses.json`。
- 测试消息由测试自行编写。不读取黄金数据集。
