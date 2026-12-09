"""BR4.3 至 BR4.5、BR5.1，NFR2.1、NFR3.2、NFR7.1、NFR8.2：基线表、trace、退出码、可复现性。"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from autocs_conversation import TurnRequest, TurnResult
from autocs_evaluator import report
from autocs_evaluator.dataset import load_dataset
from autocs_evaluator.models import EvaluationRun, GoldenDataset
from autocs_evaluator.recorder import ToolRecorder
from autocs_evaluator.report import OutputError, exit_code_for, render_markdown, write_outputs
from autocs_evaluator.runner import RunOptions, run_evaluation, summarize

from .conftest import (
    TEST_PHONE,
    TEST_VIN,
    FakeFixture,
    StubFactory,
    failing_handler,
    make_result,
    passing_handler,
)


def do_run(dataset: GoldenDataset, options: RunOptions, factory: StubFactory) -> EvaluationRun:
    return run_evaluation(dataset, options, factory)


def test_baseline_contains_required_fields(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory, out_dir: Path
) -> None:
    run = do_run(dataset, replace(options, repeats=2, lexicon_version="LEX-1"), stub_factory)
    write_outputs(run, out_dir)
    text = (out_dir / "baseline.md").read_text(encoding="utf-8")
    for needle in (
        "UT-SMALL-V1",
        dataset.sha256,
        "run-261208-083000-ab12",
        "LEX-1",
        "intent-v1",
        "温度",
        "执行数",
        "全通过数",
        "首答时长 P50",
        "首答时长 P95",
        "红线召回",
        "离线",
    ):
        assert needle in text
    data = json.loads((out_dir / "baseline.json").read_text(encoding="utf-8"))
    assert data["summary"]["executed"] == 5 and data["dataset_sha256"] == dataset.sha256
    assert data["inference"]["temperature"] == 0.0


def test_failed_case_listed_with_first_failure_and_trace(
    dataset: GoldenDataset, options: RunOptions, out_dir: Path
) -> None:
    run = do_run(dataset, options, StubFactory(failing_handler))
    write_outputs(run, out_dir)
    text = (out_dir / "baseline.md").read_text(encoding="utf-8")
    assert "UT-001" in text and "1:/risk_level" in text
    trace = out_dir / "traces" / "UT-001-1.json"
    assert trace.is_file()
    assert not (out_dir / "traces" / "UT-002-1.json").exists()
    payload = trace.read_text(encoding="utf-8")
    assert TEST_PHONE not in payload and "[已隐藏]" in payload
    assert exit_code_for(run) == 1


def test_percentiles_in_baseline(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    run = do_run(dataset, options, stub_factory)
    turns = [t for r in run.case_runs for t in r.turns]
    for turn, value in zip(turns, [10, 20, 30, 40, 50, 60], strict=True):
        turn.latency_ms = value
    run.summary = summarize(run.case_runs, list(run.case_titles))
    assert (run.summary.latency_p50_ms, run.summary.latency_p95_ms) == (30, 60)
    data = report.build_baseline(run)
    md = render_markdown(data)
    assert "| 首答时长 P50（ms） | 30 |" in md and "| 首答时长 P95（ms） | 60 |" in md


def test_offline_header_labels_stub_and_disclaims(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory, out_dir: Path
) -> None:
    write_outputs(do_run(dataset, options, stub_factory), out_dir)
    text = (out_dir / "baseline.md").read_text(encoding="utf-8")
    assert "规则化桩（stub）" in text and "不代表真实模型的表现" in text
    assert "降级" not in text


def test_live_header_notes_in_process_tools(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    live = replace(
        options, mode="live", inference=options.inference.model_copy(update={"model_id": "model-x"})
    )
    md = render_markdown(report.build_baseline(do_run(dataset, live, stub_factory)))
    assert "model-x" in md and "只有模型推理和 Guardrails 访问 AWS" in md
    assert "不代表真实模型的表现" not in md


def test_degraded_trace_marks_run_and_exits_one(
    dataset: GoldenDataset, options: RunOptions, out_dir: Path
) -> None:
    def handler(req: TurnRequest, rec: ToolRecorder, fx: FakeFixture) -> TurnResult:
        if "刹车" in req.message:
            return make_result(
                result={
                    "risk_level": "RED",
                    "safety_interrupt": True,
                    "symptom_code": "BRAKE_SOFT",
                },
                citations=("TRI-01",),
                trace_codes=("MODEL_UNAVAILABLE",),
            )
        return passing_handler(req, rec, fx)

    run = do_run(dataset, options, StubFactory(handler))
    assert run.summary.passed == 5  # 断言都通过，仍然因为降级而不是正常运行
    assert run.summary.degraded_turns == 1 and run.summary.degraded_cases == ["UT-001"]
    assert exit_code_for(run) == 1
    write_outputs(run, out_dir)
    assert "降级（1 个回合）" in (out_dir / "baseline.md").read_text(encoding="utf-8")


def test_clean_run_exits_zero(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    assert exit_code_for(do_run(dataset, options, stub_factory)) == 0


def test_judge_criteria_are_listed_for_manual_review(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory
) -> None:
    md = render_markdown(report.build_baseline(do_run(dataset, options, stub_factory)))
    section = md.split("## 待人工判定")[1]
    assert "答复要求立即停车且不建议继续驾驶" in section and "请立即停车" in section


def _stable(path: Path) -> Any:
    def strip(value: Any) -> Any:
        if isinstance(value, dict):
            return {
                k: strip(v)
                for k, v in value.items()
                if k not in ("run_id", "started_at") and not k.startswith("latency")
            }
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value

    return strip(json.loads(path.read_text(encoding="utf-8")))


def test_reproducible_across_three_runs(
    dataset: GoldenDataset, options: RunOptions, stub_factory: StubFactory, tmp_path: Path
) -> None:
    docs = []
    for number in range(3):
        run = do_run(
            dataset, replace(options, run_id=f"run-261208-08300{number}-ab1{number}"), stub_factory
        )
        target = tmp_path / f"out{number}"
        write_outputs(run, target)
        docs.append(_stable(target / "baseline.json"))
    assert docs[0] == docs[1] == docs[2]


def test_unmasked_output_is_deleted_and_reported(
    dataset_dict: dict[str, Any],
    write_dataset: Any,
    options: RunOptions,
    stub_factory: StubFactory,
    out_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset_dict["cases"][1]["input_turns"][0]["text"] = (
        f"手机 {TEST_PHONE} 车架 {TEST_VIN} 胎压灯亮了"
    )
    run = do_run(load_dataset(write_dataset(dataset_dict)), options, stub_factory)
    monkeypatch.setattr(report, "mask_json", lambda value, vins=(): value)
    with pytest.raises(OutputError) as err:
        write_outputs(run, out_dir)
    assert err.value.code == "OUTPUT_UNMASKED"
    assert err.value.files == ("baseline.json",)
    assert not (out_dir / "baseline.json").exists()


def test_masked_output_has_no_sensitive_text_and_no_dataset_copy(
    dataset_dict: dict[str, Any],
    write_dataset: Any,
    options: RunOptions,
    stub_factory: StubFactory,
    out_dir: Path,
) -> None:
    dataset_dict["cases"][1]["input_turns"][0]["text"] = (
        f"手机 {TEST_PHONE} 车架 {TEST_VIN} 在上海市浦东新区世纪大道100号 胎压灯亮了"
    )
    run = do_run(load_dataset(write_dataset(dataset_dict)), options, stub_factory)
    write_outputs(run, out_dir)
    for path in out_dir.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert TEST_PHONE not in text and TEST_VIN not in text and "世纪大道" not in text
            assert '"input_turns"' not in text and "dataset_status" not in text
    assert not any(p.name.endswith("dataset.json") for p in out_dir.rglob("*"))
