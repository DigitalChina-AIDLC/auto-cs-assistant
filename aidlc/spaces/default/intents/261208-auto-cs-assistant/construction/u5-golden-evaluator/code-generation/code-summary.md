# 代码摘要：U5 u5-golden-evaluator

## 结果

- 新包 `src/autocs_evaluator/`：数据集加载与校验、JSON Pointer 深度比较、回合断言和全局断言、工具调用记录器、按用例装配 U4 编排器并逐回合运行、重跑与不稳定判定、统一脱敏与写后扫描、基线表（Markdown 和 JSON）、失败用例的脱敏 trace、命令行入口 `python -m autocs_evaluator`。
- 测试 `tests/u5_golden_evaluator/`：84 个，全部通过。全量 `python -m pytest -q` 为 316 passed（U1 至 U4 原有的 232 个不受影响）。
- `ruff check`、`ruff format --check` 无问题；`mypy src/autocs_evaluator`（strict）检查 14 个源文件，无问题。
- 测试只用自写的小型数据集，没有读取黄金数据集。在线模式（`--mode live`）没有真实运行，只测了缺配置时退出码为 2。

## 模块

| 模块 | 内容 | 规则 |
|---|---|---|
| ids.py | run_id 和确定性的会话、请求、回合编号；用例编号校验 | NFR2.1、NFR3.3 |
| models.py | 数据集和评测结果的数据模型 | entities.md |
| pointer.py | JSON Pointer 取值和深度比较，路径缺失不等于 null | BR3.1、NFR8.3 |
| dataset.py | 加载、哈希、结构校验、套件选择、夹具和规则核对 | BR1.1 至 BR1.4 |
| asserts.py | status、result_equals、must_call、must_not_call、citations_include、final_state | BR3.2 至 BR3.4、BR3.6 |
| global_checks.py | 全局断言、红线禁用短语 | BR3.7、NFR1.1、NFR5 |
| masking.py | 统一脱敏、写后扫描、错误信息过滤 | NFR3.1 |
| recorder.py | 工具调用记录器 | BR2.4 |
| assemble.py | 离线和在线装配，缺配置不降级 | BR5.1、NFR8.2 |
| runner.py | 用例和评测运行、重跑与不稳定判定 | BR2.1 至 BR2.5、BR4.1、BR4.2 |
| report.py | 基线表、脱敏 trace、降级标注、首答时长 | BR3.5、BR4.3、BR4.4、NFR7.1 |
| cli.py | 命令行与退出码 | BR4.5 |

## 与计划的偏差

1. 包数据里多了 `py.typed`，与 U4 一致。
2. 夹具里只有 `vin_masked`，没有完整 VIN 和手机号，所以从夹具取这类原文的集合为空。隐私检测实际靠评测器自己的正则、U1 `mask_text` 前后是否一致的比较，以及本回合输入里的位置片段。
3. 在线模式用环境变量 `AUTOCS_MODEL_ID`、`AUTOCS_GUARDRAIL_ID`、`AUTOCS_GUARDRAIL_VERSION` 和 boto3 凭证判断是否缺配置，缺任何一项退出码为 2。这些名字计划没有规定。
4. 脱敏只针对自由文本字段；`sha256`、`run_id`、`request_id`、`turn_id`、`tenant_ref` 等结构字段不脱敏，避免 U1 手机号正则误伤十六进制串。
5. 写后扫描命中时只删除命中的文件，不删整个目录，退出码为 2；流水线按文档不上传输出目录。
6. 降级检测对离线和在线都生效。
7. 在线检索的 `LocalRetriever` 在用例间共用一个只读实例；工具客户端、夹具、会话存储和 trace 收集器每次都新建。
8. 数据集校验额外拒绝：重复的 `case_id`、不带时区的时钟、`kind=message` 但没有 `text` 的回合。

## 已知限制

- 在线模式没有真实运行，需要在部署流水线阶段的 dev 环境验证。
- 离线模式的结果只验证确定性字段，不代表真实模型的表现；首答时长只反映进程内处理。
- 夹具中没有完整 VIN，跨租户判定里“他租户独有的档案值”能用到的字段有限。
