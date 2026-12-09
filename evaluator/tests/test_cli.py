import io

import pytest
from conftest import Reply, error_body
from helpers import (
    compliant_response,
    make_case,
    make_response,
    make_result,
    write_dataset,
    write_fixtures,
)

from cs_evaluator import cli
from cs_evaluator.cli import (
    DEFAULT_BASE_URL,
    DEFAULT_DATASET,
    DEFAULT_FIXTURES,
    UsageError,
    is_local,
    main,
    resolve_base_url,
)


@pytest.fixture
def data(tmp_path):
    cases = [make_case("CORE-01"), make_case("CORE-02")]
    paths = {
        "dataset": write_dataset(tmp_path / "ds.json", cases),
        "fixtures": write_fixtures(tmp_path / "fx.json"),
        "cases": cases,
    }
    return paths


def _argv(data, backend, *extra):
    return [
        "--base-url",
        backend.base_url,
        "--dataset",
        str(data["dataset"]),
        "--fixtures",
        str(data["fixtures"]),
        *extra,
    ]


def _run(argv):
    out, err = io.StringIO(), io.StringIO()
    return main(argv, out=out, err=err), out.getvalue(), err.getvalue()


def _script(backend, cases, fail=()):
    for case in cases:
        for turn, expectation in zip(case.input_turns, case.expected_turns, strict=True):
            if case.case_id in fail:
                backend.turn_responses[turn.text] = make_response(
                    result=make_result(risk_level="RED")
                )
            else:
                backend.turn_responses[turn.text] = compliant_response(expectation)


def test_exit_0_when_all_pass(data, fake_backend):
    _script(fake_backend, data["cases"])
    code, out, err = _run(_argv(data, fake_backend))
    assert code == 0 and err == ""
    assert "执行数：2    全通过数：2    失败：0" in out
    assert "[进度] CORE-01 第 1/1 次 通过" in out


def test_exit_1_when_a_case_fails(data, fake_backend):
    _script(fake_backend, data["cases"], fail={"CORE-02"})
    code, out, _ = _run(_argv(data, fake_backend))
    assert code == 1
    assert "全通过数：1    失败：1" in out and "CORE-02  首个失败字段" in out


def test_exit_2_when_backend_is_not_in_test_mode(data, fake_backend):
    fake_backend.on("POST", "/api/test/reset", Reply(404, error_body("NOT_FOUND")))
    code, out, err = _run(_argv(data, fake_backend))
    assert code == 2 and "APP_MODE=test" in err
    assert fake_backend.requests_to("/api/turn") == []
    assert "执行数" not in out


@pytest.mark.parametrize("value", ["0", "-1", "abc", "nan", "inf", ""])
def test_bad_timeout_exits_2(data, fake_backend, value):
    code, _, err = _run(_argv(data, fake_backend, "--timeout", value))
    assert code == 2 and "--timeout" in err
    assert fake_backend.requests == []


@pytest.mark.parametrize("value", ["0", "-2", "abc", "1.5", ""])
def test_bad_repeat_exits_2(data, fake_backend, value):
    code, _, err = _run(_argv(data, fake_backend, "--repeat", value))
    assert code == 2 and "--repeat" in err
    assert fake_backend.requests == []


def test_unknown_option_exits_2(data, fake_backend):
    code, _, _ = _run(_argv(data, fake_backend, "--nope"))
    assert code == 2


def test_base_url_with_credentials_exits_2_without_echoing_secret(data, fake_backend):
    argv = [
        "--base-url",
        "http://alice:hunter2@127.0.0.1:9",
        "--dataset",
        str(data["dataset"]),
        "--fixtures",
        str(data["fixtures"]),
    ]
    code, out, err = _run(argv)
    assert code == 2 and "账号口令" in err
    assert "hunter2" not in out + err


def test_base_url_scheme_must_be_http(data, fake_backend):
    argv = ["--base-url", "ftp://127.0.0.1", "--dataset", str(data["dataset"])]
    assert _run(argv)[0] == 2


def test_cases_validation_exits_2(data, fake_backend):
    code, _, err = _run(_argv(data, fake_backend, "--cases", "CORE-01,NOPE-1"))
    assert code == 2 and "NOPE-1" in err
    assert _run(_argv(data, fake_backend, "--cases", ","))[0] == 2
    assert fake_backend.requests == []


def test_cases_selects_only_listed_cases(data, fake_backend):
    _script(fake_backend, data["cases"])
    code, out, _ = _run(_argv(data, fake_backend, "--cases", "CORE-02"))
    assert code == 0 and "执行数：1" in out
    texts = [r.json["message"] for r in fake_backend.requests_to("/api/turn")]
    assert texts == [data["cases"][1].input_turns[0].text]


def test_dataset_errors_exit_2(data, fake_backend, tmp_path):
    argv = _argv(data, fake_backend)
    argv[argv.index("--dataset") + 1] = str(tmp_path / "missing.json")
    assert _run(argv)[0] == 2
    argv = _argv(data, fake_backend)
    argv[argv.index("--fixtures") + 1] = str(tmp_path / "missing.json")
    assert _run(argv)[0] == 2


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("http://127.0.0.1:8000", True),
        ("http://localhost:8000", True),
        ("http://LOCALHOST", True),
        ("http://[::1]:8000", True),
        ("http://example.com", False),
        ("https://10.0.0.5:8000", False),
    ],
)
def test_is_local(host, expected):
    assert is_local(host) is expected


def test_local_address_has_no_warning(data, fake_backend):
    _script(fake_backend, data["cases"])
    _, out, err = _run(_argv(data, fake_backend))
    assert "警告" not in out + err


def test_non_local_address_warns_then_continues(data, fake_backend, monkeypatch):
    monkeypatch.setattr(cli, "is_local", lambda url: False)
    _script(fake_backend, data["cases"])
    code, out, _ = _run(_argv(data, fake_backend))
    assert code == 0
    assert out.startswith("警告：") and "重置会清空该后端的会话与工单" in out.splitlines()[0]
    assert "执行数：2" in out


def test_non_local_unreachable_still_attempts_run(data, tmp_path):
    argv = [
        "--base-url",
        "http://203.0.113.9:81",
        "--dataset",
        str(data["dataset"]),
        "--fixtures",
        str(data["fixtures"]),
        "--timeout",
        "0.3",
    ]
    code, out, err = _run(argv)
    assert code == 2 and "警告：" in out and "错误：" in err


def test_env_var_is_used_and_command_line_wins(data, fake_backend, monkeypatch):
    _script(fake_backend, data["cases"])
    bogus = "http://127.0.0.1:9"
    monkeypatch.setenv("CS_BASE_URL", fake_backend.base_url)
    argv = ["--dataset", str(data["dataset"]), "--fixtures", str(data["fixtures"])]
    assert _run(argv)[0] == 0
    monkeypatch.setenv("CS_BASE_URL", bogus)
    assert _run(_argv(data, fake_backend))[0] == 0  # 命令行优先


def test_resolve_base_url_precedence_and_default():
    assert resolve_base_url(None, {}) == DEFAULT_BASE_URL
    assert resolve_base_url(None, {"CS_BASE_URL": "http://h:1/"}) == "http://h:1"
    assert resolve_base_url("http://cli:2", {"CS_BASE_URL": "http://env:1"}) == "http://cli:2"
    with pytest.raises(UsageError):
        resolve_base_url(None, {"CS_BASE_URL": "http://u:p@h"})


def test_output_file_written_and_parent_created(data, fake_backend, tmp_path):
    _script(fake_backend, data["cases"])
    target = tmp_path / "results" / "run.json"
    code, out, _ = _run(_argv(data, fake_backend, "--output", str(target)))
    assert code == 0 and target.is_file() and str(target) in out


def test_no_output_option_writes_no_file(data, fake_backend, tmp_path, monkeypatch):
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    _script(fake_backend, data["cases"])
    before = {p.name for p in tmp_path.iterdir()}
    assert _run(_argv(data, fake_backend))[0] == 0
    assert list(workdir.iterdir()) == []
    assert {p.name for p in tmp_path.iterdir()} == before


def test_output_write_failure_only_warns_and_keeps_exit_code(data, fake_backend, tmp_path):
    _script(fake_backend, data["cases"])
    blocker = tmp_path / "blocker"
    blocker.write_text("x", encoding="utf-8")
    code, _, err = _run(_argv(data, fake_backend, "--output", str(blocker / "run.json")))
    assert code == 0 and "结果文件写入失败" in err
    _script(fake_backend, data["cases"], fail={"CORE-01"})
    code, _, err = _run(_argv(data, fake_backend, "--output", str(blocker / "run.json")))
    assert code == 1 and "结果文件写入失败" in err


def test_default_paths_point_to_pack_files():
    assert DEFAULT_DATASET.is_file() and DEFAULT_FIXTURES.is_file()


def test_help_exits_0():
    assert _run(["--help"])[0] == 0


def test_unexpected_exception_exits_2_not_1(data, fake_backend, monkeypatch):
    """未预料的内部错误不能与"有用例没通过"（退出码 1）混淆。"""

    def boom(*args, **kwargs):
        raise RuntimeError("内部坏了")

    monkeypatch.setattr(cli, "run_all", boom)
    code, out, err = _run(_argv(data, fake_backend))
    assert code == 2
    assert "未预料的错误" in err and "RuntimeError" in err and "内部坏了" in err
    assert "执行数" not in out


def test_unexpected_exception_while_rendering_exits_2(data, fake_backend, monkeypatch):
    _script(fake_backend, data["cases"])

    def boom(*args, **kwargs):
        raise ValueError("渲染坏了")

    monkeypatch.setattr(cli, "render_console", boom)
    code, _, err = _run(_argv(data, fake_backend))
    assert code == 2 and "ValueError" in err
