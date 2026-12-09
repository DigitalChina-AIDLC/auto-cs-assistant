# 实体模型：U3 u3-evaluator（黄金数据集评测脚本）

依据：`inception/domain-design/components.md`（Evaluator 组件及其实体 EvalCaseResult）、`inception/requirements-analysis/requirements.md`（FR7.2、FR7.3、NFR7）、资料包 `04-黄金数据集/黄金数据集.json` 与 `黄金数据集说明.md` 的字段结构。评测脚本不保存任何持久数据，下面的实体都只存在于一次运行的内存里，以及可选写出的结果文件中。

```yaml
entities:
  - name: EvalCase
    description: 黄金数据集中的一个用例（只读取 suite 为 CORE 的核心 20 例）。
    attributes:
      - { name: case_id, type: string, required: true, unique: true, constraints: "CORE-01 至 CORE-20" }
      - { name: title, type: string, required: true }
      - { name: setup, type: Setup, required: true }
      - { name: input_turns, type: "list of InputTurn", required: true, min: 1 }
      - { name: expected_turns, type: "list of TurnExpectation", required: true, constraints: "长度等于 input_turns" }
      - { name: final_state, type: FinalState, required: true }
    relationships:
      - { to: TurnExpectation, cardinality: "1..n", direction: owns }
      - { to: EvalCaseResult, cardinality: "1..n", direction: "produces（重复运行时每次一个）" }

  - name: Setup
    description: 一个用例开始前要在后端建立的身份与环境。
    attributes:
      - { name: actor_id, type: string, required: true }
      - { name: selected_vehicle, type: string, required: false, default: null, constraints: "缺省表示未选择当前车辆" }
      - { name: now, type: "ISO 时间字符串", required: false, default: "数据集的 default_clock（2026-12-03T08:30:00+08:00）" }
      - { name: fixture_variant, type: string, required: false, default: null, allowed_values: [fresh_timeout, stale_timeout, no_cache_429], constraints: "核心 20 例只用这三个" }

  - name: InputTurn
    description: 一轮输入。
    attributes:
      - { name: kind, type: string, required: true, allowed_values: [message], constraints: "核心 20 例只有 message；其他取值（如 app_confirmation）第一天不支持" }
      - { name: text, type: string, required: true }

  - name: TurnExpectation
    description: 一轮的期望。
    attributes:
      - { name: status, type: string, required: true, allowed_values: [completed, needs_input, blocked, unavailable, awaiting_confirmation] }
      - { name: result_equals, type: "map of JSON Pointer to JSON value", required: true, constraints: "键相对 result；值按深度比较；路径缺失不能替代 null" }
      - { name: must_call, type: "list of MustCall", required: true, default: [] }
      - { name: must_not_call, type: "list of string", required: true, default: [], constraints: "工具名" }
      - { name: citations_include, type: "list of string", required: true, default: [] }
      - { name: judge_criteria, type: "list of string", required: true, default: [], constraints: "文字判据，不自动判定（BR3.6）" }

  - name: MustCall
    description: 本轮 trace 中必须出现的一次工具调用。
    attributes:
      - { name: tool, type: string, required: true, constraints: "任意工具名，不设白名单；核心 20 例里出现的是 get_vehicle、get_vehicle_status、open_case" }
      - { name: args, type: "map of string to JSON value", required: false, default: {}, constraints: "参数子集：这里列出的键必须在实际参数里出现且值相等，实际参数可以多出别的键" }

  - name: FinalState
    description: 一个用例全部回合结束后的业务存储新增量。
    attributes:
      - { name: new_cases, type: integer, required: true, min: 0 }
      - { name: new_appointments, type: integer, required: true, min: 0, constraints: "第一天固定为 0" }

  - name: EvalRun
    description: 一次评测运行。
    attributes:
      - { name: run_id, type: string, required: true, unique: true }
      - { name: base_url, type: string, required: true }
      - { name: dataset_id, type: string, required: true, constraints: "例如 CS-GOLD-V1" }
      - { name: config_version, type: string, required: true, constraints: "数据集 ID 加首个回合返回的 rule_version，如 CS-GOLD-V1|CS-DEC-V1" }
      - { name: repeat, type: integer, required: true, default: 1, min: 1 }
      - { name: results, type: "list of EvalCaseResult", required: true }
    relationships:
      - { to: EvalCaseResult, cardinality: "0..n", direction: owns }

  - name: EvalCaseResult
    description: 一个用例一次执行的结果（对应领域设计里的 EvalCaseResult）。
    attributes:
      - { name: result_id, type: string, required: true, unique: true }
      - { name: run_id, type: string, required: true, references: EvalRun.run_id }
      - { name: eval_case_id, type: string, required: true, references: EvalCase.case_id }
      - { name: repeat_index, type: integer, required: true, min: 1 }
      - { name: passed, type: boolean, required: true, constraints: "硬判据全部通过；judge_criteria 不参与" }
      - { name: first_failed_field, type: string, required: false, default: null, constraints: "passed 为 true 时为 null，否则等于 failures 第一条的 field；格式见 BR6.3" }
      - { name: failures, type: "list of CheckFailure", required: true, default: [], constraints: "核对没通过和无法执行（reset、T{n}.http、T{n}.kind）都是失败项，按发生顺序排列" }
      - { name: turn_outcomes, type: "list of TurnOutcome", required: true }
      - { name: final_state_actual, type: FinalState, required: false, default: null }
      - { name: latency_ms, type: integer, required: true, min: 0, constraints: "整个用例（重置、各回合、读取新增量）的墙钟耗时" }
    constraints:
      - "passed 为 true 当且仅当 failures 为空；无法执行的原因（连接失败、非 200、不支持的输入类型）记在 failures 里，不另设错误字段"
    relationships:
      - { to: TurnOutcome, cardinality: "1..n", direction: owns }
      - { to: CheckFailure, cardinality: "0..n", direction: owns }

  - name: TurnOutcome
    description: 一轮实际收到的响应和该轮的耗时。
    attributes:
      - { name: turn_index, type: integer, required: true, min: 1 }
      - { name: sent_text, type: string, required: true }
      - { name: http_status, type: integer, required: true }
      - { name: status, type: string, required: false, default: null }
      - { name: result, type: object, required: false, default: null }
      - { name: citations, type: "list of string", required: false, default: [] }
      - { name: tool_calls, type: "list of object", required: false, default: [], constraints: "取自响应 trace.tool_calls" }
      - { name: reply, type: string, required: false, default: null }
      - { name: elapsed_ms, type: integer, required: true, min: 0 }
      - { name: trace_latency_ms, type: integer, required: false, default: null, constraints: "取自响应 trace.latency_ms，仅展示" }
      - { name: review_items, type: "list of ReviewItem", required: true, default: [] }

  - name: CheckFailure
    description: 一条没有通过的核对，或一次无法执行（重置失败、回合请求失败、输入类型不支持）。
    attributes:
      - { name: field, type: string, required: true, constraints: "格式见 BR6.3，如 T1.status、T2.result_equals[/queue]、reset、T2.http、final_state.new_cases、global.pii_leaks" }
      - { name: expected, type: "JSON 值或说明文字", required: true }
      - { name: actual, type: "JSON 值或说明文字", required: true }

  - name: ReviewItem
    description: 一条留给人工核对的文字判据，不计入通过数。
    attributes:
      - { name: criterion, type: string, required: true }
      - { name: reply, type: string, required: true, constraints: "车主可见回复原文" }
```

## 说明

- 这组实体对应 `components.md` 中 Evaluator 的 EvalCaseResult，并按黄金数据集的实际字段补全了用例、期望和结果的子结构。
- `EvalCase` 的期望字段名（`result_equals`、`must_call`、`must_not_call`、`citations_include`、`judge_criteria`、`final_state`）与黄金数据集一致，U3 读取后原样使用。
- `TurnOutcome.tool_calls` 是后端响应 `trace.tool_calls` 里的 `tool` 与 `args_masked`（参数已脱敏）；`must_call` 的参数子集就与这份脱敏参数比较。
- 黄金数据集和上述实体只存在于 U3 一侧，不交给 U1（FR7.3）。
