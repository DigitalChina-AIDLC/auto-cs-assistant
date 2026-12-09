# 单元测试说明：U5 u5-golden-evaluator

## 测试框架与配置

- 测试框架使用 pytest，配置沿用仓库根目录 `pyproject.toml` 中已有的设置（`testpaths=["tests"]`、`pythonpath=["src"]`）。
- 测试文件放在 `tests/u5_golden_evaluator/`。`conftest.py` 提供：一份自写的小型数据集（3 个到 4 个用例，字段结构与黄金数据集一致，内容自己编写，不含黄金答案）、可编程的编排器桩（按用例返回预设的 TurnResult，并通过记录器产生工具调用）、临时输出目录。
- 环境准备：在仓库根目录执行一次 `python -m pip install -e ".[dev]"`。不新增第三方依赖，不需要 AWS 凭证。

## 运行本单元的测试

在仓库根目录执行：

```bash
python -m pytest tests/u5_golden_evaluator -q
```

代码检查和类型检查：

```bash
python -m ruff check src/autocs_evaluator tests/u5_golden_evaluator
python -m mypy src/autocs_evaluator
```

全量回归（确认 U1 至 U4 不受影响）：

```bash
python -m pytest -q
```

## 测试范围

| 测试文件 | 覆盖内容 |
|---|---|
| test_pointer.py | BR3.1，NFR8.3：JSON Pointer 取值和深度比较 |
| test_dataset.py | BR1.1 至 BR1.4：加载、哈希、范围、结构校验、夹具和规则一致性 |
| test_asserts.py | BR3.2 至 BR3.6：status、must_call、must_not_call、citations_include、final_state |
| test_globals.py | BR3.7，NFR3.3：全局断言和红线禁用短语 |
| test_masking.py | NFR3.1：统一脱敏、写后扫描、错误信息不含原始输入 |
| test_runner.py | BR2.1 至 BR2.5、BR4.1、BR4.2：环境重置、时钟、变体、重跑与不稳定判定 |
| test_report.py | BR4.3 至 BR4.5、BR5.1，NFR2.1、NFR7.1、NFR8.2：基线表、退出码、降级标注、可复现性 |
| test_cli.py | 命令行参数、退出码 0、1、2、离线端到端（规则化模型桩加 U2 加 U3） |

## 覆盖率目标

express 范围没有项目级的行覆盖率下限。

## 模拟与桩

- 断言逻辑、统计和报告用桩编排器测试，不依赖 U4 的真实行为；另有一个离线端到端测试，用 U4 的规则化模型桩和进程内适配器运行自写数据集。
- 在线模式的装配只测“缺配置时退出码为 2”和降级标注，不访问 AWS。
- 离线无网络用把套接字创建替换为抛异常的桩来验证。

## 测试数据

- 小型数据集由测试自己编写，字段名与黄金数据集一致。
- 测试不读取 `04-黄金数据集` 下的任何文件。真实黄金数据集只在评测器的真实运行（流水线阶段 7 和 8，或使用者手动运行）中读取。
