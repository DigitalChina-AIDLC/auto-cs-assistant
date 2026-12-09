"""公共夹具：用标准库 http.server 在本机线程里起的假后端。

假后端只监听 127.0.0.1 的临时端口；记录每个请求的方法、路径、请求头和正文，
可按路径配置响应、延迟、不响应（长延迟）或非 200。构造响应的工厂函数在 helpers.py。
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest


@dataclass
class RecordedRequest:
    method: str
    path: str
    headers: dict[str, str]
    raw_body: bytes

    @property
    def json(self) -> Any:
        return json.loads(self.raw_body.decode("utf-8")) if self.raw_body else None


@dataclass
class Reply:
    status: int = 200
    body: Any = field(default_factory=dict)
    delay: float = 0.0

    def body_bytes(self) -> bytes:
        if isinstance(self.body, bytes):
            return self.body
        if isinstance(self.body, str):
            return self.body.encode("utf-8")
        return json.dumps(self.body, ensure_ascii=False).encode("utf-8")


Responder = Callable[[RecordedRequest], "Reply | dict"]


def error_body(code: str, message: str = "错误") -> dict:
    return {"error": {"code": code, "message": message}}


class FakeBackend:
    def __init__(self) -> None:
        self.requests: list[RecordedRequest] = []
        self.lock = threading.Lock()
        self.handlers: dict[tuple[str, str], Responder | Reply | dict] = {}
        self.session_counter = 0
        # turn 请求按消息文本取响应：文本 -> 响应体 / Reply / 可调用对象
        self.turn_responses: dict[str, Any] = {}
        self.counters_queue: list[dict] = []
        self.default_counters: dict = {"new_cases": 0, "new_appointments": 0}
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.server.daemon_threads = True
        self.server.backend = self  # type: ignore[attr-defined]
        self.thread = threading.Thread(
            target=lambda: self.server.serve_forever(poll_interval=0.02), daemon=True
        )

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def start(self) -> FakeBackend:
        self.thread.start()
        return self

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def on(self, method: str, path: str, handler: Responder | Reply | dict) -> None:
        self.handlers[(method, path)] = handler

    def paths(self) -> list[tuple[str, str]]:
        return [(r.method, r.path) for r in self.requests]

    def requests_to(self, path: str) -> list[RecordedRequest]:
        return [r for r in self.requests if r.path == path]

    def respond(self, request: RecordedRequest) -> Reply:
        handler = self.handlers.get((request.method, request.path))
        if handler is None:
            handler = self._default(request)
        if callable(handler):
            handler = handler(request)
        return handler if isinstance(handler, Reply) else Reply(200, handler)

    def _default(self, request: RecordedRequest) -> Reply | dict | Responder:
        key = (request.method, request.path)
        if key == ("GET", "/healthz"):
            return {"status": "ok", "rule_version": "CS-DEC-V1"}
        if key == ("POST", "/api/test/reset"):
            with self.lock:
                self.session_counter += 1
                return {"session_id": f"S-{self.session_counter:04d}"}
        if key == ("GET", "/api/test/counters"):
            with self.lock:
                return self.counters_queue.pop(0) if self.counters_queue else self.default_counters
        if key == ("POST", "/api/turn"):
            message = (request.json or {}).get("message")
            scripted = self.turn_responses.get(message)
            if scripted is None:
                return Reply(500, error_body("INTERNAL", "未配置响应"))
            return scripted(request) if callable(scripted) else scripted
        return Reply(404, error_body("NOT_FOUND", "没有这个接口"))


class _Handler(BaseHTTPRequestHandler):
    def _handle(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        request = RecordedRequest(
            self.command, self.path, {k.lower(): v for k, v in self.headers.items()}, raw
        )
        backend: FakeBackend = self.server.backend  # type: ignore[attr-defined]
        with backend.lock:
            backend.requests.append(request)
        reply = backend.respond(request)
        if reply.delay:
            time.sleep(reply.delay)
        payload = reply.body_bytes()
        try:
            self.send_response(reply.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except OSError:
            pass  # 客户端已超时断开

    do_GET = _handle
    do_POST = _handle

    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def fake_backend():
    backend = FakeBackend().start()
    try:
        yield backend
    finally:
        backend.stop()
