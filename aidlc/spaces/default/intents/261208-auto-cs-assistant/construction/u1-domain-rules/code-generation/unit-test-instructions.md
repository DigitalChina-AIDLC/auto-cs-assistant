# 单元测试说明：U1 u1-domain-rules

## 测试框架与配置

- 测试框架为 pytest 8 及以上，配置写在仓库根目录的 `pyproject.toml` 中：`[tool.pytest.ini_options]`，`testpaths = ["tests"]`，`pythonpath = ["src"]`。
- 测试文件放在 `tests/u1_domain_rules/` 下。`conftest.py` 提供两个 fixture：`rules`（已加载的 RuleSet）和 `lexicon`（已加载的红线词典）。
- 准备环境（在仓库根目录执行一次）：

```bash
python -m pip install -e ".[dev]"
```

## 运行本单元的测试

在仓库根目录执行：

```bash
python -m pytest tests/u1_domain_rules -q
```

代码检查和类型检查：

```bash
python -m ruff check src/autocs_rules tests/u1_domain_rules
python -m mypy src/autocs_rules
```

这些命令不需要网络，也不需要 AWS 凭证。

## 测试范围

本单元采用 Minimal 测试策略：每条需求对应一个测试，每个组件至少有一个正常路径的测试。另外，安全相关部分按 NFR 需求加测。

| 测试文件 | 覆盖内容 |
|---|---|
| test_loader.py | BR1.1：规则加载与校验，包内数据文件与资料原文件一致；NFR1.1、NFR8.2 |
| test_access.py | BR2.1 至 BR2.4；NFR4.1 至 NFR4.3 |
| test_privacy.py | BR3.1 至 BR3.4；NFR3.1、NFR3.2 |
| test_safety.py | BR4.1 至 BR4.5：红线口语测试集不少于 24 条；NFR1.2 至 NFR1.4 |
| test_triage.py | BR5.1 至 BR5.8 |
| test_routes.py | BR6.1、BR6.2 |
| test_determinism.py | NFR2.1 |

## 覆盖率目标

express 范围没有项目级的行覆盖率下限。硬性要求是红线口语测试集召回率 100%（NFR1.2）。

## 模拟与桩

本单元不调用模型、网络和 AWS，不需要任何 mock。身份清单和车辆数据由测试直接构造。

## 测试数据

- 规则：包内的 `src/autocs_rules/data/business_rules.json`，与资料中的 `业务规则.json` 一致。
- 红线词典：`src/autocs_rules/data/redline_lexicon.json`。
- 红线口语样例：写在 `test_safety.py` 的参数化列表中，包含黄金数据集说明里公开的用例原句（CORE-04、CORE-05、CORE-06）。黄金数据集文件本身不被测试读取。
- 车辆和身份：参照 `业务样本.json` 中的 V-A01、V-A02、V-A04 和 OW-A1、CS-A、OW-B1，在测试中直接构造。
