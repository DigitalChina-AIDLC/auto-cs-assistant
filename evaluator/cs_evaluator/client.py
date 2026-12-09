"""HTTP 客户端（BR1.3、BR2.4）：标准库 urllib；每个请求带超时；不重试；从不抛出。

只发四个允许的请求，只带 Content-Type 与 Accept 两个请求头，不带任何身份类的头。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from .models import Setup

PATH_HEALTH = "/healthz"
PATH_RESET = "/api/test/reset"
PATH_TURN = "/api/turn"
PATH_COUNTERS = "/api/test/counters"
ALLOWED_PATHS = frozenset({PATH_HEALTH, PATH_RESET, PATH_TURN, PATH_COUNTERS})

KIND_OK = "ok"
KIND_HTTP_ERROR = "http_error"
KIND_NETWORK = "network_error"
KIND_TIMEOUT = "timeout"
KIND_UNPARSEABLE = "unparseable"


@dataclass
class ClientResult:
    kind: str
    http_status: int | None = None
    data: dict | None = None
    error_code: str | None = None
    error_message: str | None = None
    detail: str = ""
    elapsed_ms: int = 0

    @property
    def ok(self) -> bool:
        return self.kind == KIND_OK

    def describe(self) -> str:
        """给失败项的 actual 用：HTTP 状态码与 error.code，或超时、连接失败原因。"""
        if self.kind == KIND_OK:
            return "HTTP 200"
        if self.kind == KIND_HTTP_ERROR:
            code = f" {self.error_code}" if self.error_code else ""
            return f"HTTP {self.http_status}{code}"
        if self.kind == KIND_TIMEOUT:
            return "超时"
        if self.kind == KIND_UNPARSEABLE:
            return "HTTP 200，响应无法解析"
        return f"连接失败：{self.detail}" if self.detail else "连接失败"


def _is_read_timeout(reason: object) -> bool:
    """套接字等待超时没有 errno；带系统错误号的（如 Windows 连接被拒绝后的 10060）是连接失败。"""
    return isinstance(reason, TimeoutError) and reason.errno is None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """不跟随重定向：评测只与 --base-url 指定的后端通信。"""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class Client:
    def __init__(self, base_url: str, timeout: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        # 空的代理表：不使用环境变量里的代理，请求只到 base_url
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    def health(self) -> ClientResult:
        return self._request("GET", PATH_HEALTH)

    def reset(self, setup: Setup, now: str | None) -> ClientResult:
        body: dict[str, Any] = {"actor_id": setup.actor_id}
        if setup.selected_vehicle is not None:
            body["selected_vehicle"] = setup.selected_vehicle
        if now is not None:
            body["now"] = now
        if setup.fixture_variant is not None:
            body["fixture_variant"] = setup.fixture_variant
        return self._request("POST", PATH_RESET, body)

    def turn(self, session_id: str, message: str) -> ClientResult:
        return self._request("POST", PATH_TURN, {"session_id": session_id, "message": message})

    def counters(self) -> ClientResult:
        return self._request("GET", PATH_COUNTERS)

    def _request(self, method: str, path: str, body: dict | None = None) -> ClientResult:
        if path not in ALLOWED_PATHS:
            raise ValueError(f"不允许的请求路径：{path}")
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self.base_url + path,
            data=payload,
            method=method,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        started = time.perf_counter()
        result = self._send(request)
        result.elapsed_ms = int((time.perf_counter() - started) * 1000)
        return result

    def _send(self, request: urllib.request.Request) -> ClientResult:
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                status = response.status
                raw = response.read()
        except urllib.error.HTTPError as exc:
            return self._http_error(exc)
        except urllib.error.URLError as exc:
            if _is_read_timeout(exc.reason):
                return ClientResult(KIND_TIMEOUT, detail="超时")
            return ClientResult(KIND_NETWORK, detail=str(exc.reason))
        except TimeoutError as exc:
            if _is_read_timeout(exc):
                return ClientResult(KIND_TIMEOUT, detail="超时")
            return ClientResult(KIND_NETWORK, detail=str(exc))
        except Exception as exc:  # 连接被重置、协议错误等：评测不能因此抛出
            return ClientResult(KIND_NETWORK, detail=type(exc).__name__)
        if status != 200:
            return ClientResult(KIND_HTTP_ERROR, http_status=status)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return ClientResult(KIND_UNPARSEABLE, http_status=status)
        if not isinstance(data, dict):
            return ClientResult(KIND_UNPARSEABLE, http_status=status)
        return ClientResult(KIND_OK, http_status=status, data=data)

    @staticmethod
    def _http_error(exc: urllib.error.HTTPError) -> ClientResult:
        code = message = None
        try:
            parsed = json.loads(exc.read().decode("utf-8"))
            error = parsed.get("error") if isinstance(parsed, dict) else None
            if isinstance(error, dict):
                code, message = error.get("code"), error.get("message")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            pass
        return ClientResult(
            KIND_HTTP_ERROR,
            http_status=exc.code,
            error_code=code if isinstance(code, str) else None,
            error_message=message if isinstance(message, str) else None,
        )
