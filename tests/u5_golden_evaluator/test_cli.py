"""命令行：参数、退出码 0、1、2，离线端到端（规则化模型桩加 U2 加 U3），无网络。"""

from __future__ import annotations

import json
import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from autocs_evaluator import report
from autocs_evaluator.cli import main

from .conftest import TEST_PHONE, TEST_VIN, StubFactory, failing_handler, flaky_handler

Writer = Callable[..., Path]


def argv(dataset: Path, out: Path, *extra: str) -> list[str]:
    return ["--dataset", str(dataset), "--out", str(out), *extra]


def test_all_pass_exit_zero(
    write_dataset: Writer,
    dataset_dict: dict[str, Any],
    stub_factory: StubFactory,
    out_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(argv(write_dataset(dataset_dict), out_dir), factory=stub_factory)
    assert code == 0
    assert (out_dir / "baseline.md").is_file() and (out_dir / "baseline.json").is_file()
    assert "executed=5 passed=5" in capsys.readouterr().out


def test_failure_exit_one(
    write_dataset: Writer, dataset_dict: dict[str, Any], out_dir: Path
) -> None:
    code = main(argv(write_dataset(dataset_dict), out_dir), factory=StubFactory(failing_handler))
    assert code == 1
    assert (out_dir / "traces" / "UT-001-1.json").is_file()


def test_unstable_exit_one(
    write_dataset: Writer, dataset_dict: dict[str, Any], out_dir: Path
) -> None:
    code = main(
        argv(write_dataset(dataset_dict), out_dir, "--repeat", "3"),
        factory=StubFactory(flaky_handler()),
    )
    assert code == 1
    assert (
        "UT-001"
        in json.loads((out_dir / "baseline.json").read_text("utf-8"))["summary"]["unstable_cases"]
    )


def test_dataset_missing_exit_two(tmp_path: Path, out_dir: Path) -> None:
    assert main(argv(tmp_path / "nope.json", out_dir)) == 2
    assert not out_dir.exists()


def test_argument_errors_exit_two(
    write_dataset: Writer, dataset_dict: dict[str, Any], out_dir: Path
) -> None:
    path = write_dataset(dataset_dict)
    assert main([]) == 2
    assert main(argv(path, out_dir, "--repeat", "0")) == 2
    assert main(argv(path, out_dir, "--mode", "hybrid")) == 2


def test_suite_out_of_scope_exit_two(
    write_dataset: Writer, dataset_dict: dict[str, Any], out_dir: Path
) -> None:
    assert main(argv(write_dataset(dataset_dict), out_dir, "--suite", "MNT")) == 2
    assert not out_dir.exists()


def test_live_without_config_exit_two_and_no_fallback(
    write_dataset: Writer, dataset_dict: dict[str, Any], out_dir: Path
) -> None:
    code = main(argv(write_dataset(dataset_dict), out_dir, "--mode", "live"), environ={})
    assert code == 2
    assert not out_dir.exists()


def test_dataset_error_output_does_not_echo_input(
    write_dataset: Writer,
    dataset_dict: dict[str, Any],
    out_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dataset_dict["cases"][0]["input_turns"][0]["kind"] = TEST_PHONE
    assert main(argv(write_dataset(dataset_dict), out_dir)) == 2
    assert TEST_PHONE not in capsys.readouterr().out


def test_unmasked_output_exits_two(
    write_dataset: Writer,
    dataset_dict: dict[str, Any],
    stub_factory: StubFactory,
    out_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset_dict["cases"][1]["input_turns"][0]["text"] = f"手机 {TEST_PHONE} 胎压灯亮了"
    monkeypatch.setattr(report, "mask_json", lambda value, vins=(): value)
    assert main(argv(write_dataset(dataset_dict), out_dir), factory=stub_factory) == 2
    assert not (out_dir / "baseline.json").exists()


def test_offline_end_to_end_with_real_orchestrator(
    write_dataset: Writer,
    dataset_dict: dict[str, Any],
    out_dir: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    dataset_dict["cases"][1]["input_turns"][0]["text"] = (
        f"我的手机 {TEST_PHONE}，车架 {TEST_VIN}，胎压灯亮了"
    )
    code = main(argv(write_dataset(dataset_dict), out_dir, "--repeat", "3"), environ={})
    console = capsys.readouterr().out
    assert code == 0, console
    for path in out_dir.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            assert TEST_PHONE not in text and TEST_VIN not in text
    assert TEST_PHONE not in console and TEST_VIN not in console
    text = (out_dir / "baseline.md").read_text(encoding="utf-8")
    assert "规则化桩（stub）" in text and "不稳定数 | 0" in text


def test_offline_run_needs_no_network(
    write_dataset: Writer,
    dataset_dict: dict[str, Any],
    out_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_socket(*_: Any, **__: Any) -> Any:
        raise AssertionError("offline run opened a socket")

    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(socket, "socket", no_socket)
    monkeypatch.setattr(socket, "create_connection", no_socket)
    assert main(argv(write_dataset(dataset_dict), out_dir)) == 0
