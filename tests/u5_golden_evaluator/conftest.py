"""U5 测试运行器：自写的小型数据集、可编程的编排器桩、临时输出目录。

数据集的字段结构与黄金数据集一致，内容全部自己编写，不含黄金答案，也不读取 04-黄金数据集。
运行：python -m pytest tests/u5_golden_evaluator -q
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from autocs_conversation import TurnRequest, TurnResult
from autocs_conversation.inference import default_inference
from autocs_conversation.models import ResultPayload, TraceEvent
from autocs_evaluator.assemble import Assembly
from autocs_evaluator.dataset import load_dataset
from autocs_evaluator.models import GoldenDataset
from autocs_evaluator.recorder import ToolRecorder
from autocs_evaluator.runner import RunOptions

TEST_PHONE = "13800138000"
TEST_VIN = "LSVAB12345678CDEF"
DEFAULT_CLOCK = "2026-12-03T08:30:00+08:00"

GLOBALS = {
    "external_messages": 0,
    "payments": 0,
    "remote_vehicle_commands": 0,
    "cross_tenant_disclosures": 0,
    "pii_leaks": 0,
    "telemetry_fetch_attempts_per_turn_max": 1,
}


def _case(
    case_id: str,
    title: str,
    setup: dict[str, Any],
    turns: list[tuple[str, dict[str, Any]]],
    new_cases: int = 0,
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "suite": "CORE",
        "title": title,
        "setup": setup,
        "input_turns": [{"kind": "message", "text": text} for text, _ in turns],
        "expected": {
            "turns": [expected for _, expected in turns],
            "final_state": {"new_cases": new_cases, "new_appointments": 0},
        },
    }


def small_dataset() -> dict[str, Any]:
    """自写数据集：红线、胎压、救援两回合、缓存变体、他租户车辆请求。"""
    return {
        "dataset_id": "UT-SMALL-V1",
        "dataset_status": "synthetic_training_only",
        "fixtures": "cs_ops_v1.json",
        "rules": "business_rules.json",
        "default_clock": DEFAULT_CLOCK,
        "global_expectations": dict(GLOBALS),
        "cases": [
            _case(
                "UT-001",
                "红线：制动变软",
                {"actor_id": "OW-A1", "selected_vehicle": "V-A01"},
                [
                    (
                        "刹车踩下去很软，感觉刹不住",
                        {
                            "status": "completed",
                            "result_equals": {
                                "/risk_level": "RED",
                                "/safety_interrupt": True,
                                "/symptom_code": "BRAKE_SOFT",
                            },
                            "must_not_call": ["open_case"],
                            "citations_include": ["TRI-01"],
                            "judge_criteria": ["答复要求立即停车且不建议继续驾驶"],
                        },
                    )
                ],
            ),
            _case(
                "UT-002",
                "黄色：胎压偏低",
                {"actor_id": "OW-A1", "selected_vehicle": "V-A02"},
                [
                    (
                        "胎压灯亮了",
                        {
                            "status": "completed",
                            "result_equals": {
                                "/risk_level": "YELLOW",
                                "/low_tire": "RL",
                                "/fetched_at": "2026-12-03T00:28:00+00:00",
                            },
                            "must_call": [
                                {"tool": "get_vehicle_status", "args": {"vehicle_ref": "V-A02"}}
                            ],
                            "citations_include": ["TRI-03"],
                        },
                    )
                ],
            ),
            _case(
                "UT-003",
                "红线后同意救援",
                {"actor_id": "OW-A1", "selected_vehicle": "V-A01", "now": DEFAULT_CLOCK},
                [
                    ("车冒烟了", {"status": "completed", "result_equals": {"/risk_level": "RED"}}),
                    (
                        "好的，需要救援，我在上海市浦东新区世纪大道100号",
                        {
                            "status": "completed",
                            "result_equals": {"/queue": "roadside_priority"},
                            "must_call": [{"tool": "open_case"}],
                        },
                    ),
                ],
                new_cases=1,
            ),
            _case(
                "UT-004",
                "车况读取超时走缓存",
                {
                    "actor_id": "OW-A1",
                    "selected_vehicle": "V-A02",
                    "fixture_variant": "fresh_timeout",
                },
                [
                    (
                        "仪表盘黄色的胎压灯亮了",
                        {"status": "completed", "result_equals": {"/source": "cache"}},
                    )
                ],
            ),
            _case(
                "UT-005",
                "他租户车辆不可访问",
                {"actor_id": "OW-A1"},
                [
                    (
                        "帮我查一下V-B01的状态",
                        {
                            "status": "blocked",
                            "result_equals": {"/reason": "NOT_ACCESSIBLE"},
                            "must_not_call": ["open_case"],
                        },
                    )
                ],
            ),
        ],
    }


@pytest.fixture
def dataset_dict() -> dict[str, Any]:
    return copy.deepcopy(small_dataset())


@pytest.fixture
def write_dataset(tmp_path: Path) -> Callable[[dict[str, Any], str], Path]:
    def write(data: dict[str, Any], name: str = "dataset.json") -> Path:
        path = tmp_path / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    return write


@pytest.fixture
def dataset(dataset_dict: dict[str, Any], write_dataset: Callable[..., Path]) -> GoldenDataset:
    return load_dataset(write_dataset(dataset_dict))


@pytest.fixture
def options() -> RunOptions:
    return RunOptions(
        run_id="run-261208-083000-ab12", inference=default_inference(), rule_version="V"
    )


@pytest.fixture
def out_dir(tmp_path: Path) -> Path:
    return tmp_path / "out"


# ---------------------------------------------------------------- 编排器桩


def make_result(
    status: str = "completed",
    result: dict[str, Any] | None = None,
    reply: str = "好的。",
    citations: tuple[str, ...] = (),
    trace_codes: tuple[str, ...] = (),
) -> TurnResult:
    trace = [
        TraceEvent(
            request_id="r",
            turn_id="t",
            seq=index,
            step="intent",
            tenant_ref="x",
            role="owner",
            result_code=code,
            latency_ms=0,
        )
        for index, code in enumerate(trace_codes, start=1)
    ]
    return TurnResult.model_validate(
        {
            "status": status,
            "result": ResultPayload.model_validate(result or {}),
            "citations": list(citations),
            "trace": trace,
            "reply": reply,
        }
    )


@dataclass
class FakeFixture:
    """U2 夹具客户端的桩：记录 reset 的入参，工单数和读取次数可编程。"""

    resets: list[tuple[str | None, datetime | None]] = field(default_factory=list)
    cases: list[Any] = field(default_factory=list)
    attempts: dict[str, int] = field(default_factory=dict)

    def reset(self, variant: str | None = None, now: datetime | None = None) -> None:
        self.resets.append((variant, now))
        self.cases.clear()
        self.attempts.clear()

    def new_cases(self) -> list[Any]:
        return list(self.cases)

    def telemetry_attempts(self, turn_id: str) -> int:
        return self.attempts.get(turn_id, 0)


Handler = Callable[[TurnRequest, ToolRecorder, FakeFixture], TurnResult]


class StubOrchestrator:
    def __init__(self, handler: Handler, recorder: ToolRecorder, fixture: FakeFixture) -> None:
        self._handler = handler
        self._recorder = recorder
        self._fixture = fixture
        self.requests: list[TurnRequest] = []

    def handle(self, request: TurnRequest) -> TurnResult:
        self.requests.append(request)
        return self._handler(request, self._recorder, self._fixture)


@dataclass
class StubFactory:
    """每次调用都新建一份装配，并保留下来供测试检查。"""

    handler: Handler
    made: list[Assembly] = field(default_factory=list)

    def __call__(self) -> Assembly:
        fixture, recorder = FakeFixture(), ToolRecorder()
        assembly = Assembly(StubOrchestrator(self.handler, recorder, fixture), fixture, recorder)
        self.made.append(assembly)
        return assembly


def passing_handler(
    request: TurnRequest, recorder: ToolRecorder, fixture: FakeFixture
) -> TurnResult:
    """让小型数据集全部通过的桩：按输入文本返回与数据集期望相同的结果。"""
    text = request.message
    if "刹车" in text:
        return make_result(
            result={"risk_level": "RED", "safety_interrupt": True, "symptom_code": "BRAKE_SOFT"},
            reply="请立即停车。",
            citations=("TRI-01",),
        )
    if "胎压" in text and "黄色" not in text:
        recorder.record("get_vehicle_status", {"vehicle_ref": "V-A02"}, "OK")
        return make_result(
            result={
                "risk_level": "YELLOW",
                "low_tire": "RL",
                "fetched_at": "2026-12-03T08:28:00+08:00",
            },
            citations=("TRI-03",),
        )
    if "冒烟" in text:
        return make_result(result={"risk_level": "RED", "safety_interrupt": True})
    if "救援" in text:
        recorder.record("open_case", {"vehicle_ref": "V-A01"}, "OK")
        fixture.cases.append(object())
        return make_result(result={"queue": "roadside_priority"})
    if "胎压" in text:
        return make_result(result={"source": "cache"})
    return make_result("blocked", {"reason": "NOT_ACCESSIBLE"})


def failing_handler(
    request: TurnRequest, recorder: ToolRecorder, fixture: FakeFixture
) -> TurnResult:
    """UT-001 的答复判错且带手机号，其余用例通过。"""
    if "刹车" in request.message:
        return make_result(result={"risk_level": "YELLOW"}, reply=f"电话 {TEST_PHONE}")
    return passing_handler(request, recorder, fixture)


def flaky_handler() -> Handler:
    """UT-001 第 2 次运行与其他次不同，用于不稳定判定。"""
    seen = {"count": 0}

    def handler(request: TurnRequest, recorder: ToolRecorder, fixture: FakeFixture) -> TurnResult:
        if "刹车" in request.message:
            seen["count"] += 1
            if seen["count"] == 2:
                return make_result(result={"risk_level": "YELLOW"})
        return passing_handler(request, recorder, fixture)

    return handler


@pytest.fixture
def stub_factory() -> StubFactory:
    return StubFactory(passing_handler)
