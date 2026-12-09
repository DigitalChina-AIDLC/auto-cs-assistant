# 代码摘要：u3-evaluator

依据：`code-generation-plan.md`（Step 1 至 16，已全部完成并勾选）、`construction/u3-evaluator/functional-design/`、`nfr-requirements/`、`infrastructure-design/`。

## 创建的文件（全部在 `evaluator/` 下）

| 文件 | 内容 |
|---|---|
| `pyproject.toml`、`.gitignore` | 无运行时依赖；pytest 与 ruff 配置与 `backend/` 对齐；忽略 `results/`、`__pycache__/`、`.pytest_cache/`、`.ruff_cache/` |
| `cs_evaluator/__init__.py`、`__main__.py` | 版本号；`python -m cs_evaluator` 入口 |
| `cs_evaluator/models.py` | 评测用的数据结构（用例、期望、回合结果、失败项、人工核对项、用例结果、一次运行）和失败字段格式（BR6.3）的集中定义 |
| `cs_evaluator/pointer.py` | JSON Pointer 取值，边界按 `tech-stack-decisions.md`，"路径不存在"与"值为 null"可区分 |
| `cs_evaluator/stats.py` | 最近秩百分位；按 `trace.route` 分组的延迟统计与两个合计；red_line、error 标"混合"；样本不足 40 的标注 |
| `cs_evaluator/dataset.py` | 加载与校验黄金数据集和业务样本，选出核心 20 例，`--cases` 的错误情形，建立其他租户的标识表 |
| `cs_evaluator/leaks.py` | 手机号与完整 VIN 检测，跨租户标识检测（不区分大小写、排除车主自己写出的标识和 U1 生成的编号字段） |
| `cs_evaluator/checks.py` | 逐轮核对 status、result_equals、must_call、must_not_call、citations_include、车况读取次数、泄露；文字判据只生成人工核对条目；未登记工具名的提示；最终状态核对 |
| `cs_evaluator/client.py` | 标准库 HTTP 客户端：四个接口、四种结果加"响应无法解析"、不重试、只带两个请求头、不抛出 |
| `cs_evaluator/runner.py` | 运行前检查、逐例重置、逐轮发送与核对、无法执行的三种情形、重复运行与不稳定标记、进度行 |
| `cs_evaluator/report.py` | 控制台输出（汇总、失败详情、每例耗时、延迟统计、人工核对、未检查项目、未登记工具名）、结果文件、东八区固定偏移时间戳 |
| `cs_evaluator/cli.py` | 参数解析与校验、非本机地址警告、退出码 0、1、2 |
| `scripts/check.ps1`、`check.sh` | 本地检查脚本：格式检查、lint、测试 |
| `scripts/run.ps1`、`run.sh` | 启动脚本：把 `evaluator` 放进模块搜索路径，参数原样转交 |
| `tests/` | 13 个文件，172 个测试；`conftest.py` 里是本机假后端，`helpers.py` 里是构造响应与用例的函数 |

没有改动 `backend/`、`web/`、已有测试和仓库里已有的文件（README、资料包等）。

## 关键实现决定

- 评测只用 Python 标准库，不导入 `cs_backend`，只通过 HTTP 与后端交互（ADR-005）。请求只发四个允许的路径，请求头只有 `Content-Type` 和 `Accept`，请求正文里没有任何期望、用例编号或判据。
- 失败的回合请求不重试，因为回合可能已经被后端处理，重发会多写工单。
- 无法执行（重置失败、回合请求失败、输入类型不支持）和核对没通过一样是失败项，按发生顺序排列，首个失败字段取第一条。
- 全局断言里观察不到的三项（`external_messages`、`payments`、`remote_vehicle_commands`）输出里标为"未检查"，`new_appointments` 注明是形式核对；出现未登记的工具名只提示，不判失败。
- 延迟统计只输出，不判定；`red_line` 和 `error` 路由不并入任何合计，因为 trace 里没有"是否调用了模型"的字段。

## 如何运行

1. 在仓库根目录以测试模式启动后端：`pwsh backend/scripts/run.ps1 -Mode test`。
2. 另开一个终端，在仓库根目录运行评测：`pwsh evaluator/scripts/run.ps1`，可加 `--cases CORE-01,CORE-06`、`--repeat 3`、`--output evaluator/results/baseline.json`、`--base-url`、`--timeout`。
3. 退出码：0 全部通过，1 有用例没通过，2 数据集、后端或参数不可用。

## 测试

| 命令 | 结果 |
|---|---|
| `python -m pytest evaluator/tests -q` | 172 个测试通过 |
| `pwsh -NoProfile -File evaluator/scripts/check.ps1`（格式、lint、测试） | 通过 |
| `pwsh -NoProfile -File backend/scripts/check.ps1`（U1 与 U2 的格式、lint、密钥扫描、全部测试） | 通过，204 个测试 |

## 写了但没有执行的测试与未做的验证

- 没有对真实后端运行评测：没有启动后端，也没有真实模型调用。所以黄金数据集的 20 例实际通过多少、延迟统计的真实数值、"完整运行 5 分钟内"（NFR7.6）都没有验证，留给 Build and Test。对应的步骤写在 `unit-test-instructions.md` 末尾。
- 没有可度量的行覆盖率：本计划不设覆盖率下限。

## 与计划和设计的差异

- 测试 172 个，计划写"约 60 个"：参数化用例和 NFR 文档里要求的验证项展开后数量更多。
- 计划 Step 2 说要把运行命令记进 `unit-test-instructions.md`，该文件已经含有这条命令，没有再改。
- 测试用的构造函数放在 `tests/helpers.py`，没有放在 `conftest.py`（计划写在 conftest.py）。
- 开发者自己定的几处（计划和设计没有规定）：
  - 读取新增量的请求失败时，生成 `final_state.new_cases` 和 `final_state.new_appointments` 两条失败项，实际值写失败原因。
  - `TurnOutcome` 多存了一份原始 trace；`EvalRun` 多了 `unstable` 和 `rule_version` 字段；结果文件除规定的键外还写 `dataset_id`、`rule_version`、`unstable`。
  - 数据集只校验 `suite` 为 CORE 的用例，非核心用例直接跳过；数据集缺 `telemetry_fetch_attempts_per_turn_max` 时取 1；没有任何成功回合时 `config_version` 的规则版本写"未知"。
  - 连接被拒绝在 Windows 上约 2 秒才返回，并带系统错误号 10060；带系统错误号的算"连接失败"，没有的套接字等待超时才算"超时"。
  - 泄露检测命中时，失败详情里原本写出命中的手机号、VIN 原文；评审后已改为遮盖（见下一节）。跨租户标识（车辆编号、门店名）仍原文回显，它们不是个人信息。结果文件里仍保存后端返回的整段回复，这是 NFR3.5 允许的"U1 已脱敏的响应文本"。

## 评审后的修复（R-02、R-03）

| 评审意见 | 改动 |
|---|---|
| R-02 | 泄露命中的手机号和完整 VIN 在失败详情里遮盖：只保留前 3 位和后 2 位，中间用星号，并带位置（如 `手机号 138******78 @reply`）；新增测试 |
| R-03 | `cli.main` 增加兜底异常处理：运行或输出过程中出现未预料的错误时，打印一行说明并以退出码 2 结束，不再与"有用例没通过"的退出码 1 混淆；新增两个测试（运行中出错、输出渲染出错）。已经跑完的部分结果在这种情况下不会输出，这一点没有改 |

修复后：`python -m pytest evaluator/tests -q` 通过 175 个测试，`evaluator/scripts/check.ps1` 和 `backend/scripts/check.ps1`（204 个测试）都通过。R-01（没有对真实后端运行）和 R-04（CORE-10 的跨租户自动核对依赖 `/reason` 与人工核对）没有改代码，按评审建议接受。
