# 功能规格：U5 u5-golden-evaluator

依据：`inception/units-generation/unit-of-work.md`（U5）、`inception/units-generation/unit-of-work-story-map.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`。实体以 `entities.md` 为准，规则以 `rules.md` 为准。

本单元覆盖以下需求：FR11.1、FR11.2。

## 对外接口

命令行：

```
python -m autocs_evaluator --dataset <黄金数据集.json> [--suite CORE] [--case <case_id> ...]
    [--repeat N] [--mode offline|live] [--out <目录>]
```

| 选项 | 说明 | 默认 |
|---|---|---|
| `--dataset` | 数据集文件路径，必填 | 无 |
| `--suite` | 套件，本期只接受 CORE | CORE |
| `--case` | 只运行指定用例，可重复 | 全部 |
| `--repeat` | 每个用例重跑次数 | 1 |
| `--mode` | offline 用规则化模型桩；live 接 Bedrock | offline |
| `--out` | 输出目录，写 `baseline.md`、`baseline.json` 和 `traces/` | `eval-out/<run_id>` |

库接口：`run_evaluation(dataset, options, orchestrator_factory) -> EvaluationRun`，供测试和以后的流水线调用。`orchestrator_factory` 返回已装配好的 U4 编排器、U2 夹具客户端和记录器。

退出码：0 全部通过，1 有失败或不稳定用例，2 数据集或参数错误。

## 工作流

### WF1 一次评测

```mermaid
flowchart TD
  A[读取参数] --> B[加载数据集 计算哈希]
  B --> C[选择用例]
  C --> D{还有用例}
  D -- 是 --> E[重置夹具 新建会话]
  E --> F[逐回合运行]
  F --> G[回合断言和全局断言]
  G --> H{还有回合}
  H -- 是 --> F
  H -- 否 --> I[核对新增工单数]
  I --> J[记录 CaseRun]
  J --> D
  D -- 否 --> K[汇总 重跑一致性]
  K --> L[写基线表 脱敏 trace]
  L --> M[按结果返回退出码]
```

<!-- Text fallback: 读取参数后加载数据集并计算哈希，选出要运行的用例。对每个用例：重置夹具、新建会话，逐回合运行；每个回合先做回合断言和全局断言，最后一回合之后核对新增工单数，记录这次运行。全部用例结束后汇总并检查重跑一致性，写基线表和脱敏 trace，按结果返回退出码。 -->

### WF2 一个回合

1. 取输入文本。kind=message 时构造 TurnRequest：actor 来自 setup.actor_id，selected_vehicle 来自 setup，now 和 fixture_variant 来自 setup，session_id 为本用例的新会话，request_id 和 turn_id 由评测器生成并带用例编号、重跑序号和回合序号。
2. 调用 U4 `ConversationOrchestrator.handle`，记录起止时刻得到首答时长。
3. 从记录器取出本回合的 RecordedCall。
4. 按 BR3 逐项断言：status、result_equals、must_call、must_not_call、citations_include；再按 BR3.7 检查全局断言。
5. 把本回合的 TurnOutcome 加入 CaseRun。某一项断言失败不会中断本用例，后续回合继续运行，以便基线表给出完整信息；用例的 first_failure 记第一条未通过的断言。

### WF3 基线表

`baseline.md` 的内容：

1. 抬头：run_id、运行时间、运行模式、数据集编号和 sha256、规则版本、词典版本、模型标识、温度、提示词版本、Guardrail 版本、重跑次数。
2. 汇总表：执行数、全通过数、失败数、不稳定数、首答时长 P50 和 P95、全局断言合计。
3. 用例表：每个用例一行，列出用例编号、标题、结果（通过、失败、不稳定、运行错误）、首个失败字段。
4. 失败用例：每个失败用例列出各条失败断言的期望值和实际值，以及对应的脱敏 trace 文件路径。
5. 待人工判定：每个用例的 judge_criteria 原句，旁边附本回合的 reply（已脱敏），留给人工判定。
6. 若是离线模式，在最前面写明“离线模式结果只验证确定性字段，不代表真实模型的表现”。

`baseline.json` 是同样内容的机器可读版本，字段与 EvaluationRun 一致。

### 状态与结果对照

| 情况 | CaseRun | 退出码影响 |
|---|---|---|
| 所有断言通过 | passed=true | 无 |
| 任一断言失败 | passed=false，first_failure 指向第一条失败断言 | 1 |
| 回合出现运行异常（U4 抛出未处理异常） | passed=false，error 记错误码 | 1 |
| 用例包含 app_confirmation 回合 | passed=false，first_failure=UNSUPPORTED_TURN | 1 |
| 重跑 N 次结果不一致 | 计入 unstable_cases | 1 |
| 数据集或参数错误 | 不产生 EvaluationRun | 2 |

### 错误处理

- 数据集路径不存在或 JSON 不合法：以退出码 2 结束，信息中只有路径和行号。
- 单个用例运行异常：记录错误码，继续运行其他用例。
- live 模式缺少凭证或模型配置：直接以退出码 2 结束，不降级到离线模式。
- 写输出目录失败：以退出码 2 结束，并说明目录。

## 实体关系（由 entities.md 派生）

```mermaid
erDiagram
  GoldenDataset ||--o{ GoldenCase : contains
  GoldenCase ||--o{ InputTurn : has
  GoldenCase ||--o{ ExpectedTurn : expects
  EvaluationRun ||--o{ CaseRun : holds
  CaseRun ||--o{ TurnOutcome : records
  TurnOutcome ||--o{ Check : evaluated_by
  TurnOutcome ||--o{ RecordedCall : observes
```

<!-- Text fallback: 数据集包含多个用例；用例有输入回合和期望回合；一次评测包含多个用例运行；每个用例运行记录多个回合结果；每个回合结果有多条断言结果和多条工具调用记录。 -->

## 规则汇总（由 rules.md 派生）

见 rules.md 末尾的规则汇总表。BR1 是数据集与范围，BR2 是运行环境，BR3 是断言，BR4 是重跑与汇总，BR5 是运行模式。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/units-generation/unit-of-work-story-map.md`、`inception/units-generation/unit-of-work-dependency.md`、`inception/requirements-analysis/requirements.md`、`inception/domain-design/components.md`
- 项目资料：`黄金数据集说明.md`
