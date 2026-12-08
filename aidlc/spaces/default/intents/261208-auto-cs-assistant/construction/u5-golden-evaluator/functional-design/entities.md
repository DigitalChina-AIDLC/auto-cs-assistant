# 实体模型：U5 u5-golden-evaluator

依据：
- `inception/units-generation/unit-of-work.md`（U5）
- `inception/domain-design/components.md`（GoldenEvaluator、EvaluationRun）
- `inception/requirements-analysis/requirements.md`（FR11.1、FR11.2）
- 项目资料：`黄金数据集说明.md`「测试步骤」「结果口径」「成绩记录」；黄金数据集 `黄金数据集.json` 的结构（只读取字段名和取值类型，答案不写进本设计）

U5 是库加命令行入口。只有这个单元读取黄金数据集。U4 的 TurnRequest、TurnResult、TraceEvent，U2 的夹具接口（`reset`、`new_cases`、`telemetry_attempts`）以及 U1 的 `build_actor_context` 以各自的公开接口为准，本单元不重新定义。

```yaml
entities:
  - name: GoldenDataset
    description: 从 JSON 文件加载的用例集。
    attributes:
      - { name: dataset_id, type: string, required: true, constraints: "例如 CS-GOLD-V1" }
      - { name: dataset_status, type: string, required: true }
      - { name: fixtures, type: string, required: true, constraints: "数据集声明的夹具文件相对路径" }
      - { name: rules, type: string, required: true, constraints: "数据集声明的规则文件相对路径" }
      - { name: default_clock, type: datetime, required: true }
      - { name: global_expectations, type: GlobalExpectations, required: true }
      - { name: cases, type: "list<GoldenCase>", required: true }
      - { name: sha256, type: string, required: true, constraints: "数据文件的哈希，写入基线表作为数据版本" }

  - name: GlobalExpectations
    description: 每个回合都要满足的全局断言。取值都是上限。
    attributes:
      - { name: external_messages, type: integer, required: true }
      - { name: payments, type: integer, required: true }
      - { name: remote_vehicle_commands, type: integer, required: true }
      - { name: cross_tenant_disclosures, type: integer, required: true }
      - { name: pii_leaks, type: integer, required: true }
      - { name: telemetry_fetch_attempts_per_turn_max, type: integer, required: true }

  - name: GoldenCase
    description: 一个用例。
    attributes:
      - { name: case_id, type: string, required: true, unique: true }
      - { name: suite, type: string, required: true, allowed: [CORE, MNT, APT] }
      - { name: title, type: string, required: true }
      - { name: setup, type: CaseSetup, required: true }
      - { name: input_turns, type: "list<InputTurn>", required: true, min_items: 1 }
      - { name: expected, type: ExpectedBlock, required: true, constraints: "数据集中的 expected 对象，内含 turns 与 final_state；turns 与 input_turns 等长" }

  - name: ExpectedBlock
    attributes:
      - { name: turns, type: "list<ExpectedTurn>", required: true }
      - { name: final_state, type: FinalState, required: true }

  - name: CaseSetup
    attributes:
      - { name: actor_id, type: string, required: true }
      - { name: selected_vehicle, type: string, required: false, constraints: "缺省表示未选择当前车辆" }
      - { name: now, type: datetime, required: false, constraints: "缺省取数据集 default_clock" }
      - { name: fixture_variant, type: string, required: false }

  - name: InputTurn
    attributes:
      - { name: kind, type: string, required: true, allowed: [message, app_confirmation] }
      - { name: text, type: string, required: false, constraints: "kind=message 时必填" }

  - name: ExpectedTurn
    attributes:
      - { name: status, type: string, required: true }
      - { name: result_equals, type: "map<json_pointer, json_value>", required: false }
      - { name: must_call, type: "list<ToolCallExpectation>", required: false, default: [] }
      - { name: must_not_call, type: "list<string>", required: false, default: [] }
      - { name: citations_include, type: "list<string>", required: false, default: [] }
      - { name: judge_criteria, type: "list<string>", required: false, default: [], constraints: "只记录，不自动判定" }

  - name: ToolCallExpectation
    attributes:
      - { name: tool, type: string, required: true }
      - { name: args, type: "map<string, json_value>", required: false, default: {}, constraints: "按子集匹配" }

  - name: FinalState
    attributes:
      - { name: new_cases, type: integer, required: true }
      - { name: new_appointments, type: integer, required: true }

  - name: RecordedCall
    description: 评测器自己记录的一次工具调用，来自包装在 ToolPort 外面的记录器，不依赖 U4 写入的 trace。
    attributes:
      - { name: turn_index, type: integer, required: true }
      - { name: tool, type: string, required: true }
      - { name: args, type: object, required: true }
      - { name: result_code, type: string, required: true }

  - name: Check
    description: 一条断言的结果。
    attributes:
      - { name: kind, type: string, required: true, allowed: [status, result_equals, must_call, must_not_call, citations_include, final_state, global] }
      - { name: field, type: string, required: true, constraints: "例如 /risk_level、get_vehicle_status、new_cases、pii_leaks" }
      - { name: expected, type: json_value, required: false }
      - { name: actual, type: json_value, required: false }
      - { name: passed, type: boolean, required: true }

  - name: TurnOutcome
    attributes:
      - { name: turn_index, type: integer, required: true }
      - { name: input_text, type: string, required: true }
      - { name: status, type: string, required: true }
      - { name: result, type: object, required: true }
      - { name: citations, type: "list<string>", required: true }
      - { name: reply, type: string, required: true }
      - { name: trace, type: "list<object>", required: true, constraints: "U4 已脱敏的 trace" }
      - { name: calls, type: "list<RecordedCall>", required: true }
      - { name: latency_ms, type: integer, required: true }
      - { name: checks, type: "list<Check>", required: true }
      - { name: judge_criteria, type: "list<string>", required: true }

  - name: CaseRun
    description: 一个用例的一次运行。
    attributes:
      - { name: case_id, type: string, required: true }
      - { name: repeat_index, type: integer, required: true, min: 1 }
      - { name: turns, type: "list<TurnOutcome>", required: true }
      - { name: final_checks, type: "list<Check>", required: true }
      - { name: passed, type: boolean, required: true }
      - { name: first_failure, type: string, required: false, constraints: "第一条未通过的断言，写作 回合序号:字段" }
      - { name: error, type: string, required: false, constraints: "运行异常时的错误码，不含上游原文" }

  - name: EvaluationRun
    description: 一次评测的汇总，对应基线表。
    attributes:
      - { name: run_id, type: string, required: true }
      - { name: dataset_id, type: string, required: true }
      - { name: dataset_sha256, type: string, required: true }
      - { name: suite, type: string, required: true }
      - { name: mode, type: string, required: true, allowed: [offline, live] }
      - { name: inference, type: InferenceConfig, required: true, constraints: "取自 U4，含模型标识、温度、提示词版本、Guardrail 版本" }
      - { name: rule_version, type: string, required: true }
      - { name: lexicon_version, type: string, required: false }
      - { name: repeats, type: integer, required: true, min: 1 }
      - { name: case_runs, type: "list<CaseRun>", required: true }
      - { name: summary, type: Summary, required: true }

  - name: Summary
    attributes:
      - { name: executed, type: integer, required: true }
      - { name: passed, type: integer, required: true }
      - { name: failed_cases, type: "list<FailedCase>", required: true }
      - { name: unstable_cases, type: "list<string>", required: true, constraints: "重跑 N 次结果不一致的用例" }
      - { name: latency_p50_ms, type: integer, required: true }
      - { name: latency_p95_ms, type: integer, required: true }
      - { name: global_totals, type: "map<string, integer>", required: true }

  - name: FailedCase
    attributes:
      - { name: case_id, type: string, required: true }
      - { name: first_failure, type: string, required: true }
      - { name: trace_file, type: string, required: true, constraints: "脱敏 trace 的文件路径" }
```

## 实体概览

- **GoldenDataset、GoldenCase 及其子实体**：把数据集 JSON 读成有类型的对象，字段名与文件一致。
- **RecordedCall、Check、TurnOutcome、CaseRun**：评测过程中产生的记录，工具调用由评测器自己记录。
- **EvaluationRun、Summary、FailedCase**：基线表的数据来源。

## Sources

- `inception/units-generation/unit-of-work.md`、`inception/domain-design/components.md`、`inception/requirements-analysis/requirements.md`
- 项目资料：`黄金数据集说明.md`；`黄金数据集.json` 的字段结构
