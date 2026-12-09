"""测试用工厂函数：构造与后端 TurnResult 同形状的响应、用例与数据集。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from cs_evaluator.models import (
    EvalCase,
    FinalState,
    InputTurn,
    MustCall,
    Setup,
    TurnExpectation,
)

REPO = Path(__file__).resolve().parents[2]
PACK = REPO / "汽车行业智能客服系统" / "汽车行业智能客服系统资料包"
GOLD_PATH = PACK / "04-黄金数据集" / "黄金数据集.json"
FIXTURES_PATH = PACK / "03-实现资料" / "业务样本.json"

RESULT_KEYS = (
    "risk_level",
    "symptom_code",
    "safety_interrupt",
    "next_action",
    "reason",
    "source",
    "battery_12v_v",
    "fetched_at",
    "low_tire",
    "case_id",
    "queue",
    "escalated",
    "location_district",
)


def tool_call(tool: str, **args: Any) -> dict:
    return {"tool": tool, "args_masked": args, "result_code": "OK", "latency_ms": 1}


def make_result(**fields: Any) -> dict:
    result: dict[str, Any] = dict.fromkeys(RESULT_KEYS)
    result["safety_interrupt"] = False
    result["rule_version"] = "CS-DEC-V1"
    result.update(fields)
    return result


def make_trace(
    route: str = "triage",
    latency_ms: int = 12,
    tool_calls: list[dict] | None = None,
    trace_id: str = "tr-0001",
    status: str = "completed",
) -> dict:
    return {
        "trace_id": trace_id,
        "request_id": "req-1",
        "turn_id": 1,
        "session_id": "S-0001",
        "tenant_ref": "A",
        "role": "owner",
        "route": route,
        "status": status,
        "red_line_hit": False,
        "tool_calls": tool_calls or [],
        "data_source": None,
        "fetched_at": None,
        "rule_version": "CS-DEC-V1",
        "latency_ms": latency_ms,
        "result_code": "OK",
        "receipt_refs": [],
    }


def make_response(
    status: str = "completed",
    result: dict | None = None,
    citations: list[str] | None = None,
    tool_calls: list[dict] | None = None,
    reply: str = "已为您处理。",
    route: str = "triage",
    latency_ms: int = 12,
    trace_id: str = "tr-0001",
) -> dict:
    return {
        "status": status,
        "result": result if result is not None else make_result(),
        "citations": citations or [],
        "trace": make_trace(route, latency_ms, tool_calls, trace_id, status),
        "reply": reply,
    }


def compliant_response(expectation: TurnExpectation, *, trace_id: str = "tr-0001") -> dict:
    """按期望反推一个完全符合的响应。"""
    result = make_result()
    for pointer, value in expectation.result_equals.items():
        result[pointer[1:]] = value
    calls = [tool_call(item.tool, **item.args) for item in expectation.must_call]
    return make_response(
        status=expectation.status,
        result=result,
        citations=list(expectation.citations_include),
        tool_calls=calls,
        trace_id=trace_id,
    )


def make_case(
    case_id: str = "CORE-01",
    turns: int = 1,
    *,
    setup: Setup | None = None,
    expectations: list[TurnExpectation] | None = None,
    final_state: FinalState | None = None,
    kinds: list[str] | None = None,
) -> EvalCase:
    kinds = kinds or ["message"] * turns
    return EvalCase(
        case_id=case_id,
        title=f"title {case_id}",
        setup=setup or Setup(actor_id="OW-A1", selected_vehicle="V-A01"),
        input_turns=[
            InputTurn(kind=k, text=f"{case_id} 第 {i} 句") for i, k in enumerate(kinds, 1)
        ],
        expected_turns=expectations
        or [
            TurnExpectation(status="completed", result_equals={"/risk_level": "YELLOW"})
            for _ in kinds
        ],
        final_state=final_state or FinalState(0, 0),
    )


def write_dataset(path: Path, cases: list[EvalCase], dataset_id: str = "DS-T") -> Path:
    """把 EvalCase 列表写成数据集 JSON（供 CLI 测试使用）。"""
    raw_cases = []
    for case in cases:
        setup = {"actor_id": case.setup.actor_id}
        for key in ("selected_vehicle", "now", "fixture_variant"):
            value = getattr(case.setup, key)
            if value is not None:
                setup[key] = value
        raw_cases.append(
            {
                "case_id": case.case_id,
                "suite": "CORE",
                "title": case.title,
                "setup": setup,
                "input_turns": [{"kind": t.kind, "text": t.text} for t in case.input_turns],
                "expected": {
                    "turns": [
                        {
                            "status": e.status,
                            "result_equals": e.result_equals,
                            "must_call": [{"tool": m.tool, "args": m.args} for m in e.must_call],
                            "must_not_call": e.must_not_call,
                            "citations_include": e.citations_include,
                            "judge_criteria": e.judge_criteria,
                        }
                        for e in case.expected_turns
                    ],
                    "final_state": {
                        "new_cases": case.final_state.new_cases,
                        "new_appointments": case.final_state.new_appointments,
                    },
                },
            }
        )
    data = {
        "dataset_id": dataset_id,
        "default_clock": "2026-12-03T08:30:00+08:00",
        "global_expectations": {"telemetry_fetch_attempts_per_turn_max": 1},
        "cases": raw_cases,
    }
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def write_fixtures(path: Path) -> Path:
    data = {
        "actors": [
            {"id": "OW-A1", "role": "owner", "tenant": "A"},
            {"id": "OW-B1", "role": "owner", "tenant": "B"},
        ],
        "vehicles": [
            {"tenant": "A", "vehicle_ref": "V-A01"},
            {"tenant": "B", "vehicle_ref": "V-B01"},
        ],
        "stores": [{"store_id": "S-ZH-01", "tenant": "B", "name": "珠海服务中心"}],
    }
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


__all__ = [
    "FIXTURES_PATH",
    "GOLD_PATH",
    "MustCall",
    "compliant_response",
    "make_case",
    "make_response",
    "make_result",
    "make_trace",
    "tool_call",
    "write_dataset",
    "write_fixtures",
]
