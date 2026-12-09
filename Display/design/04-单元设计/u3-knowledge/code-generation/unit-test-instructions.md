# 单元测试说明：U3 u3-knowledge

## 测试框架与配置

- 测试框架使用 pytest，配置沿用仓库根目录 `pyproject.toml` 中已有的设置（`testpaths=["tests"]`、`pythonpath=["src"]`）。
- 测试文件放在 `tests/u3_knowledge/`。`conftest.py` 提供两类 fixture：资料中的知识库源目录，以及用 `tmp_path` 构造的测试文档。
- 环境准备：在仓库根目录执行一次 `python -m pip install -e ".[dev]"`。Bedrock 和 S3 都用桩，所以不需要安装 aws 可选依赖。

## 运行本单元的测试

在仓库根目录执行：

```bash
python -m pytest tests/u3_knowledge -q
```

代码检查和类型检查：

```bash
python -m ruff check src/autocs_knowledge tests/u3_knowledge
python -m mypy src/autocs_knowledge
```

## 测试范围

| 测试文件 | 覆盖内容 |
|---|---|
| test_ingest.py | BR1.1 至 BR1.5，NFR3.1、NFR5.1 |
| test_retriever.py | BR2.1 至 BR2.4，NFR2.1、NFR4.1、NFR6.1、NFR7.1 |

## 覆盖率目标

express 范围没有项目级的行覆盖率下限。

## 模拟与桩

- S3 客户端、`bedrock-agent` 客户端和 `bedrock-agent-runtime` 客户端，都通过构造参数注入简单的桩对象。不使用 moto，不访问网络。
- 超时的情况，由桩抛出 `botocore` 风格的超时异常来模拟。为避免依赖 boto3，异常类型在测试中自行定义，实现代码统一捕获 `Exception`。

## 测试数据

- 知识文档：资料中的 `汽车行业智能客服系统/汽车行业智能客服系统资料包/02-知识库/` 目录，以及测试中构造的临时文档。
- 不读取黄金数据集。
