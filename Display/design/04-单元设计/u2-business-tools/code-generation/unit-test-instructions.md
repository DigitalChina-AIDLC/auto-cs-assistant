# 单元测试说明：U2 u2-business-tools

## 测试框架与配置

- 测试框架使用 pytest，配置沿用仓库根目录 `pyproject.toml` 中已有的设置（`testpaths=["tests"]`、`pythonpath=["src"]`）。
- 测试文件放在 `tests/u2_business_tools/`。`conftest.py` 提供：已重置的夹具运行（now 为 2026-12-03T08:30:00+08:00）、车主和坐席的 ToolContext、DynamoDB、SQS、Redis 的桩客户端。
- 环境准备：在仓库根目录执行一次 `python -m pip install -e ".[dev]"`，会装上主依赖 `mcp` 和 `pyjwt`。AWS 和 Redis 都用桩，不需要安装 `aws` 可选依赖。

## 运行本单元的测试

在仓库根目录执行：

```bash
python -m pytest tests/u2_business_tools -q
```

代码检查和类型检查：

```bash
python -m ruff check src/autocs_tools tests/u2_business_tools
python -m mypy src/autocs_tools
```

全量回归（确认 U1、U3 不受影响）：

```bash
python -m pytest -q
```

## 测试范围

| 测试文件 | 覆盖内容 |
|---|---|
| test_models.py | BR1.2、BR2.2 |
| test_adapters.py | BR5.1、BR5.2，BR3.2 和 BR4.2 的存储层，BR4.7 的队列选择 |
| test_vehicle.py | BR2.1、BR2.2，FR7.1、FR7.3 |
| test_telemetry.py | BR3.1 至 BR3.6，FR4.1 至 FR4.4 |
| test_case.py | BR4.1 至 BR4.7，FR2.4、FR6.1 至 FR6.4 |
| test_gateway.py | BR1.1、BR1.3，FR9.1、FR9.2 |
| test_server.py | BR1.3，MCP 工具列表 |

## 覆盖率目标

express 范围没有项目级的行覆盖率下限。

## 模拟与桩

- DynamoDB、SQS、Secrets Manager 客户端和 Redis 客户端，都通过构造参数注入简单的桩对象。不使用 moto，不访问网络。
- DynamoDB 事务的条件失败，由桩抛出测试中自行定义的异常来模拟，异常带 `ConditionalCheckFailed` 原因码。
- 部署模式的令牌测试使用测试内生成的临时密钥，不读取真实密钥。

## 测试数据

- 车辆和车况：包内的 `data/cs_ops_v1.json`（复制自资料 `03-实现资料/业务样本.json`）。
- schema 一致性测试读取资料 `03-实现资料/MCP工具定义.json`。
- 不读取黄金数据集。
