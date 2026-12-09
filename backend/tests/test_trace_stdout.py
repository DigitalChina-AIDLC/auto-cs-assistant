"""FR12：回合记录同时写标准输出的测试。"""

import io
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

from cs_backend.clock import to_beijing
from cs_backend.models import ResultCode, Role, Route, Status, ToolCall, TurnTrace
from cs_backend.trace_recorder import TraceRecorder, mask_args

NOW = datetime(2026, 12, 9, 10, 0, 0)


def _trace(recorder: TraceRecorder) -> TurnTrace:
    return recorder.build(
        turn_id=1,
        session_id="s_x",
        tenant_id="tenant-a",
        role=Role.OWNER,
        route=Route.TRIAGE,
        status=Status.COMPLETED,
        red_line_hit=False,
        tool_calls=[],
        data_source=None,
        fetched_at=None,
        latency_ms=5,
        result_code=ResultCode.OK,
        receipt_refs=[],
    )


def _file_lines(log_dir: Path) -> list[str]:
    day = to_beijing(NOW)
    path = log_dir / f"turns-{day:%Y%m%d}.jsonl"
    return path.read_text(encoding="utf-8").splitlines()


def test_stdout_gets_exactly_one_json_line(tmp_path, capsys):
    recorder = TraceRecorder(tmp_path, "CS-DEC-V1")
    trace = _trace(recorder)
    recorder.write(trace, NOW)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["trace_id"] == trace.trace_id


def test_stdout_line_equals_file_line(tmp_path, capsys):
    recorder = TraceRecorder(tmp_path, "CS-DEC-V1")
    recorder.write(_trace(recorder), NOW)
    out_lines = capsys.readouterr().out.splitlines()
    assert out_lines == _file_lines(tmp_path)


def test_stdout_written_without_log_dir(tmp_path, capsys):
    recorder = TraceRecorder(None, "CS-DEC-V1")
    recorder.write(_trace(recorder), NOW)
    assert len(capsys.readouterr().out.splitlines()) == 1
    assert list(tmp_path.iterdir()) == []


def test_stdout_kept_when_file_write_fails(tmp_path, capsys, monkeypatch):
    recorder = TraceRecorder(tmp_path, "CS-DEC-V1")

    def boom(self, *args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "open", boom)
    recorder.write(_trace(recorder), NOW)  # 不抛异常
    assert len(capsys.readouterr().out.splitlines()) == 1


def test_stdout_failure_does_not_break_file_write(tmp_path, monkeypatch, caplog):
    class ClosedOut(io.StringIO):
        def write(self, text):
            raise ValueError("I/O operation on closed file. SECRET-DETAIL")

    monkeypatch.setattr(sys, "stdout", ClosedOut())
    recorder = TraceRecorder(tmp_path, "CS-DEC-V1")
    with caplog.at_level(logging.ERROR):
        recorder.write(_trace(recorder), NOW)  # 不抛异常
    assert len(_file_lines(tmp_path)) == 1
    assert "ValueError" in caplog.text
    assert "SECRET-DETAIL" not in caplog.text


def test_stdout_line_has_no_message_or_reply_body(capsys):
    # 走真实的回合路径：消息里带标记文字，回复正文也要出现在响应里。
    # 如果 write 把用户消息或回复正文打到标准输出，下面的断言会失败。
    from fastapi.testclient import TestClient

    from cs_backend.app import create_app
    from cs_backend.config import Settings
    from tests.conftest import StubModel

    marker = "USER-MSG-MARKER-7f3a"
    message = f"{marker} 早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。"
    client = TestClient(create_app(Settings(app_mode="test", log_dir=None), model=StubModel()))
    sid = client.post(
        "/api/test/reset", json={"actor_id": "OW-A1", "selected_vehicle": "V-A01"}
    ).json()["session_id"]
    capsys.readouterr()  # 丢掉准备阶段的输出
    response = client.post("/api/turn", json={"session_id": sid, "message": message})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    reply = str(body["reply"])
    assert reply  # 回复正文确实存在，才有“没有打印”的意义

    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    assert len(lines) == 1
    out = lines[0]
    assert marker not in out
    assert "早上打不着火" not in out
    assert reply not in out
    record = json.loads(out)
    assert set(record) == set(TurnTrace.model_fields)
    assert record["trace_id"] == body["trace"]["trace_id"]
    assert record["result_code"] == "OK"
    assert record["session_id"] == sid


def test_tool_call_args_are_masked_in_stdout_line(tmp_path, capsys):
    # 带手机号和 VIN 的工具参数经 mask_args 脱敏后才进入标准输出这一行。
    phone, vin = "13812345678", "LSVAB1234CD567890"
    recorder = TraceRecorder(tmp_path, "CS-DEC-V1")
    call = ToolCall(
        tool="lookup",
        args_masked=mask_args({"q": f"联系 {phone}", "vins": [vin]}),
        result_code="OK",
        latency_ms=3,
    )
    trace = recorder.build(
        turn_id=1,
        session_id="s_x",
        tenant_id="tenant-a",
        role=Role.OWNER,
        route=Route.TRIAGE,
        status=Status.COMPLETED,
        red_line_hit=False,
        tool_calls=[call],
        data_source=None,
        fetched_at=None,
        latency_ms=5,
        result_code=ResultCode.OK,
        receipt_refs=[],
    )
    recorder.write(trace, NOW)
    out = capsys.readouterr().out
    assert phone not in out
    assert vin not in out
    assert "[手机号]" in out
    assert "****7890" in out
    assert json.loads(out)["tool_calls"][0]["tool"] == "lookup"
