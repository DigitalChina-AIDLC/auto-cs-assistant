# 功能规格：U3 u3-evaluator（黄金数据集评测脚本）

## 依据

- `inception/units-generation/unit-of-work.md`：U3 的职责（读取核心 20 例、每例先重置、逐轮核对、输出成绩）、边界（只通过 HTTP 交互，不导入 U1 的代码）、实现说明（Python、地址通过参数或环境变量配置、断言逻辑要有单元测试）。
- `inception/units-generation/unit-of-work-story-map.md`：U3 承担 FR7.2 的评测脚本部分和 FR7.3 的数据集独占读取；NFR7 中"每例耗时"的输出由 U3 承担。
- `inception/units-generation/unit-of-work-dependency.md`：U1 提供给 U3 的集成点（回合 API、测试控制接口）。
- `inception/requirements-analysis/requirements.md`：FR7.2、FR7.3、FR6.1（响应字段）、NFR2、NFR3、NFR7。
- `inception/domain-design/components.md` 与 `decisions.md`：Evaluator 组件、ADR-005（评测经 HTTP 运行，测试控制接口只在测试模式开启）。
- 资料包 `04-黄金数据集/黄金数据集说明.md`：测试步骤和结果口径。
- 本阶段问题文件 `functional-design-questions.md`：Q1 全局断言用文本规则判；Q2 文字判据留人工核对；Q3 支持选例和重复运行。

U3 是 `service` 类单元，没有界面。实体见 `entities.md`，规则编号 BR1.1 至 BR7.2 见 `rules.md`。本文件规定评测的流程、命令行、输出和错误处理。

## 范围

**在范围内**
- 读取黄金数据集的核心 20 例，经 HTTP 在 U1 上逐例逐轮运行，核对每轮字段、最终工单与预约新增量、全局断言。
- 输出执行数、全通过数、失败用例及首个失败字段、每例耗时，并列出留给人工核对的文字判据。
- 选例、重复运行、可选写出完整结果文件。

**不在范围内**
- 保养测算（MNT）和售后预约（APT）两个扩展用例集。
- 用模型判文字判据（问题 Q2 选了人工核对）。
- 修复失败：评测只报告，不改 U1。

## 与 U1 的接口（只用这四个）

| 用途 | 请求 | 成功响应 | 失败响应 |
|---|---|---|---|
| 健康检查 | `GET /healthz` | `{"status":"ok","rule_version"}` | 连接失败视为后端不可用 |
| 重置并建立会话 | `POST /api/test/reset`，正文 `{"actor_id","selected_vehicle","now","fixture_variant"}`（后两项和 `selected_vehicle` 没有时不带） | `{"session_id"}` | 404：后端未开启测试模式；400：`error.code` 为 `VALIDATION_FAILED` 或 `INVALID_IDENTITY` |
| 发送回合 | `POST /api/turn`，正文 `{"session_id","message"}` | `{"status","result","citations","trace","reply"}` | 400 或 401 或 5xx，正文 `{"error":{"code","message"}}` |
| 读取新增量 | `GET /api/test/counters` | `{"new_cases","new_appointments"}` | 404：后端未开启测试模式 |

评测不使用任何演示接口，也不使用请求头注入身份（身份只来自重置建立的会话，ADR-005）。

## 命令行

```
python -m <评测入口> [--base-url URL] [--dataset PATH] [--fixtures PATH]
                    [--cases ID,ID,...] [--repeat N] [--timeout 秒] [--output PATH]
```

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--base-url` | 环境变量 `CS_BASE_URL`，没有则 `http://127.0.0.1:8000` | U1 的地址 |
| `--dataset` | 仓库内资料包 `04-黄金数据集/黄金数据集.json` | 黄金数据集 |
| `--fixtures` | 仓库内资料包 `03-实现资料/业务样本.json` | 用于 BR5.3 取其他租户标识；只读 |
| `--cases` | 核心 20 例全部 | 逗号分隔的用例编号（BR1.1） |
| `--repeat` | 1 | 每例重复次数（BR7.1） |
| `--timeout` | 30 | 每个 HTTP 请求的等待上限（秒），超过按 BR2.4 处理 |
| `--output` | 不写文件 | 完整结果 JSON 的路径（BR6.5） |

具体的模块名和入口命令在代码计划里定。

## 总流程

```mermaid
flowchart TD
    A[读取参数] --> B[加载数据集和夹具 BR1.1 BR1.2]
    B -->|失败| X2[退出码 2]
    B --> C[检查后端 BR2.5]
    C -->|不可用| X2
    C --> D[对每个用例和每次重复]
    D --> E[重置并取 session_id BR2.1]
    E -->|失败| F[标记无法执行]
    E --> G[逐轮发送 BR2.2]
    G -->|类型不支持或请求失败| F
    G --> H[核对本轮 BR3.1 到 BR3.5 BR5.1 BR5.2 BR5.3 BR5.4]
    H --> G
    G -->|回合全部结束| I[读取新增量并核对 BR4.1]
    I --> J[汇总用例结果 BR6.1]
    F --> J
    J --> D
    D -->|全部结束| K[重复运行标不稳定 BR7.2]
    K --> L[输出成绩与人工核对清单 BR6.2]
    L --> M[可选写结果文件 BR6.5]
    M --> N{全部通过?}
    N -->|是| X0[退出码 0]
    N -->|否| X1[退出码 1]
```

<!-- Text fallback: 读取参数后加载数据集和夹具，失败退出码 2；检查后端，不可用退出码 2。然后对每个用例和每次重复：重置取得 session_id（失败标记无法执行），逐轮发送并核对本轮（类型不支持或请求失败标记无法执行），回合全部结束后读取新增量并核对，汇总该用例的结果。全部结束后标出重复运行里的不稳定用例，输出成绩和人工核对清单，可选写出结果文件。全部通过退出码 0，否则退出码 1。 -->

## 工作流程

### WF1 启动与加载

1. 读取参数；`--repeat` 小于 1 或不是整数时退出码 2。
2. 加载数据集：按 BR1.2 校验结构，按 BR1.1 选出 CORE 用例并应用 `--cases`。
3. 加载夹具，建立"其他租户的标识"表（BR5.3 用）：车辆编号、门店编号、门店名称、身份编号，按租户分组。
4. 检查后端（BR2.5）：`GET /healthz`；再用一次带第一个选中用例 setup 的重置请求试探测试接口是否开启。重置返回 404 时退出码 2，提示"后端未以测试模式启动（APP_MODE=test）"；返回其他非 200 响应（如 400 `INVALID_IDENTITY`）同样退出码 2，并原样给出状态码和 `error.code`。试探用的重置结果不计入成绩，后续每例仍会重新重置。

### WF2 运行一个用例

对每个选中的用例，重复 `--repeat` 次：

1. 记录开始时间；按 BR2.1 重置并取得 `session_id`。失败则生成一条 `reset` 失败项（BR2.1），该例结束。
2. 对第 n 轮（n 从 1 开始）：
   1. `kind` 不是 `message` 则按 BR2.3 生成 `T{n}.kind` 失败项并结束该例。
   2. 发送 `POST /api/turn`，记录这一轮的墙钟耗时。非 200、超时、连接失败按 BR2.4 生成 `T{n}.http` 失败项并结束该例；这条失败项排在此前各轮已有的失败项之后。
   3. 取响应的 `status`、`result`、`citations`、`trace.tool_calls`、`reply`，依次执行核对：BR3.1、BR3.2、BR3.3、BR3.4、BR3.5，然后全局断言 BR5.1、BR5.2、BR5.3、BR5.4。每个失败追加一条 CheckFailure，不中断（BR3.7）。
   4. 对 `judge_criteria` 的每一条生成 ReviewItem（BR3.6）。
3. 所有轮结束后，读取 `GET /api/test/counters`，按 BR4.1 核对 `new_cases` 与 `new_appointments`。
4. 按 BR6.1 判定 `passed`（失败项为空才通过），首个失败字段取失败项列表的第一条（BR6.3），记录整例耗时。无法执行的原因（reset、`T{n}.http`、`T{n}.kind`）和核对没通过一样，都是失败项。

### WF3 汇总与输出

1. `--repeat` 大于 1 时，按 BR7.2 对比同一用例各次的 `passed`、每轮 `status` 和 `result`，标出不稳定的用例及差异所在回合。
2. 按 BR6.2 输出，格式见下。
3. 指定了 `--output` 时按 BR6.5 写出文件。
4. 按 BR6.4 设置退出码。

## 输出格式

控制台输出分四段：

```
评测数据集：CS-GOLD-V1    规则版本：CS-DEC-V1    后端：http://127.0.0.1:8000
执行数：20    全通过数：18    失败：2

失败用例
  CORE-14  首个失败字段 T1.result_equals[/source]   期望 "cache"   实际 "live"
  CORE-20  首个失败字段 final_state.new_appointments   期望 0   实际 1

每例耗时（毫秒）
  CORE-01  1842    CORE-02  1203    ...

人工核对（文字判据，不计入通过数）
  CORE-01 第 1 轮
    判据：写明 08:28 车况中 12V 电压 11.1 V，说明为初步判断。
    回复：……
  ...

未检查的项目
  全局断言：external_messages、payments、remote_vehicle_commands（trace 里没有对应信息）
  final_state.new_appointments：第一天由后端固定为 0，只是形式核对
出现未登记的工具名：（没有则不显示这一段）
```

- 重复运行时，每个用例每次的结果分别列出，不稳定的用例在名称后标"不稳定"。
- 失败用例下列出该例全部失败项，按发生顺序排列，第一项的字段就是首个失败字段；无法执行（reset、`T{n}.http`、`T{n}.kind`）的原因也是其中一项。
- 回复原文里的内容原样打印（它已经由 U1 脱敏）；评测不额外保存回复以外的车主信息。

## 错误处理

| 情况 | 处理 | 退出码 |
|---|---|---|
| 数据集或夹具文件不存在或不是预期结构 | 指出文件和用例编号，不运行 | 2 |
| 夹具（业务样本）文件不存在或不是预期结构 | 指出文件，不运行 | 2 |
| `--cases` 里有数据集没有的编号，或不是核心用例的编号（如 MNT-01），或最终选中 0 个用例 | 列出这些编号，不运行 | 2 |
| `--repeat` 小于 1 | 提示，不运行 | 2 |
| 后端连不上、测试接口 404，或试探重置返回其他非 200 | 提示用测试模式启动后端或给出状态码和 `error.code`，不运行 | 2 |
| 某例重置失败、回合请求失败、输入类型不支持 | 该例生成对应失败项（reset、`T{n}.http`、`T{n}.kind`），继续其他用例 | 1 |
| 回合里出现 get_vehicle、get_vehicle_status、open_case 之外的工具名 | 只在输出里提示，不判失败 | 按评测结论 |
| 某例有核对没通过 | 该例失败，继续其他用例 | 1 |
| `--output` 写文件失败 | 提示，不影响评测结论 | 按评测结论 |
| 全部通过 | 无 | 0 |

## 隐私与边界

- 请求里只有 setup 的字段、`session_id` 和 `message`；黄金数据集的期望、用例编号、判据都不发给 U1（BR1.3、FR7.3）。
- U3 不导入 U1 的代码，只通过 HTTP 交互（ADR-005）；读取业务样本文件只是为了取其他租户的标识（BR5.3），不用它重置后端。
- 结果文件和控制台里的回复是 U1 已经脱敏后的文本；U3 自己不记录车主的原始输入以外的个人信息。

## 实体关系（由 `entities.md` 推出的视图）

```mermaid
erDiagram
    EvalRun ||--o{ EvalCaseResult : owns
    EvalCase ||--o{ EvalCaseResult : produces
    EvalCase ||--|{ TurnExpectation : owns
    TurnExpectation ||--o{ MustCall : lists
    EvalCaseResult ||--|{ TurnOutcome : owns
    EvalCaseResult ||--o{ CheckFailure : owns
    TurnOutcome ||--o{ ReviewItem : owns
```

<!-- Text fallback: 一次 EvalRun 包含多个 EvalCaseResult。每个 EvalCase 产生一个或多个 EvalCaseResult（重复运行时每次一个），并拥有一个或多个 TurnExpectation，每个 TurnExpectation 列出若干 MustCall。每个 EvalCaseResult 拥有一个或多个 TurnOutcome 和零个或多个 CheckFailure，每个 TurnOutcome 拥有零个或多个 ReviewItem。 -->

## 规则一览（由 `rules.md` 推出的视图）

| 分组 | 规则 | 内容 |
|---|---|---|
| 加载 | BR1.1 至 BR1.3 | 选核心 20 例、数据集校验、期望不发给 U1 |
| 执行 | BR2.1 至 BR2.5 | 重置、共用会话、不支持的输入类型、请求失败、检查测试模式 |
| 每轮核对 | BR3.1 至 BR3.7 | status、result_equals、must_call、must_not_call、citations_include、文字判据、全部执行 |
| 最终状态 | BR4.1 | 工单与预约新增量 |
| 全局断言 | BR5.1 至 BR5.4 | 车况读取次数、敏感信息、跨租户、未检查项 |
| 结果 | BR6.1 至 BR6.5 | 通过判定、输出、失败字段格式、退出码、结果文件 |
| 重复 | BR7.1、BR7.2 | 重复运行与不稳定标记 |

## 需求覆盖

| 需求 | 本文件与规则中的落点 |
|---|---|
| FR7.2 | WF1 至 WF3；BR1.1、BR1.2、BR2.1 至 BR2.5、BR3.1 至 BR3.7、BR4.1、BR5.1 至 BR5.4、BR6.1 至 BR6.5 |
| FR7.3 | BR1.3 与"隐私与边界"一节：数据集只由 U3 读取 |
| NFR7（每例耗时） | BR6.2 的每例耗时；BR6.5 的结果文件 |
| NFR2（重复运行结果相同） | BR7.1、BR7.2 |

## 假设

- `must_call` 与后端响应里 `trace.tool_calls[].args_masked` 比较，参数已经过 U1 的脱敏。黄金数据集的 must_call 参数（车辆编号、类别、症状码、区县）脱敏后保持不变，评测按这个前提设计；如果脱敏改变了某个参数，该例会以 `must_call` 失败暴露出来，由 Build and Test 阶段处理。
- 17 位 VIN 与手机号的识别只是格式检查：VIN 不区分大小写，也不要求字母与数字同时出现，宁可多报也不漏判，误报由人工看失败详情判断；排除键是 `session_id`、`request_id`、`trace_id`、`case_id`、`receipt_refs`，避免把 U1 生成的编号当成 VIN。
- 跨租户标识比较不区分大小写，车主自己写出的标识按该例全部回合的车主消息计。禁出现标识有意只取其他租户的车辆编号、门店编号、门店名称和身份编号四类；其他租户的车型、掩码 VIN 等字段不在其中，靠人工看回复核对。
- 工具名不设白名单：第一天只有 get_vehicle、get_vehicle_status、open_case 三个，之后增加工具时评测不会因此失败，只会在输出里提示。
- 每个 HTTP 请求默认等待 30 秒，长于 U1 的单回合 P95 目标，只用于避免评测卡住；需要时用 `--timeout` 调整。
- 用例的耗时是墙钟耗时，包含网络和重置，不等于 U1 在 trace 里记录的延迟；`trace.latency_ms` 只在结果文件里保留，不参与判定。
- 退出码 1 表示至少一个用例没通过，包括无法执行的用例。
