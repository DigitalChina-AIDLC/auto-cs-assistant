"""对话 HTTP 接口（Starlette）。

实现：BR1.1（身份来自登录中间件，请求体中的 tenant、role、actor_id 一律忽略）、BR1.2（返回
TurnResult 的 5 个字段）、NFR4.4 与 NFR5.3（部署模式请求带 now 或 fixture_variant 返回 400；
消息超过 2000 字符返回 413）。接口：POST /chat（本地）、POST /invocations 和 GET /ping
（AgentCore Runtime 约定，端口 8080）。同步的 handle 放进线程池执行，同一会话由 SessionStore 的
锁串行化（NFR2.5）。部署入口 deployed_app 在第一次请求时才读取配置并装配，缺配置时失败。
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route
from starlette.types import Receive, Scope, Send

from autocs_conversation.auth import ACTOR_SCOPE_KEY, Authenticator, AuthMiddleware
from autocs_conversation.config import ConversationConfig, load_config
from autocs_conversation.models import TurnRequest
from autocs_conversation.orchestrator import ConversationOrchestrator
from autocs_rules import ActorContext

MAX_MESSAGE_CHARS = 2000
MAX_SESSION_ID_CHARS = 128
_TEST_ONLY_FIELDS = ("now", "fixture_variant")


def _bad(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": code}, status_code=status)


def create_app(
    orchestrator: ConversationOrchestrator,
    authenticator: Authenticator,
    *,
    mode: str = "inprocess",
    extra_routes: Sequence[BaseRoute] = (),
    public_check: Callable[[Scope], bool] | None = None,
) -> Starlette:
    async def chat(request: Request) -> Response:
        actor: ActorContext = request.scope[ACTOR_SCOPE_KEY]
        try:
            body = await request.json()
        except ValueError:
            return _bad(400, "invalid_json")
        if not isinstance(body, dict):
            return _bad(400, "invalid_body")
        parsed = _parse_body(body, mode)
        if isinstance(parsed, Response):
            return parsed
        session_id, message, selected, now, variant = parsed
        turn = TurnRequest(
            session_id=session_id,
            message=message,
            selected_vehicle=selected,
            actor=actor,
            request_id=uuid.uuid4().hex,
            turn_id=f"T-{uuid.uuid4().hex[:12]}",
            now=now,
            fixture_variant=variant,
        )
        result = await run_in_threadpool(orchestrator.handle, turn)
        return JSONResponse(result.to_dict())

    async def ping(request: Request) -> Response:
        return JSONResponse({"status": "Healthy"})

    routes: list[BaseRoute] = [
        Route("/chat", chat, methods=["POST"]),
        Route("/invocations", chat, methods=["POST"]),
        Route("/ping", ping, methods=["GET"]),
        *extra_routes,
    ]
    return Starlette(
        routes=routes,
        middleware=[
            Middleware(AuthMiddleware, authenticator=authenticator, public_check=public_check)
        ],
    )


def _parse_body(
    body: dict[str, Any], mode: str
) -> Response | tuple[str, str, str | None, datetime | None, str | None]:
    if mode == "deployed" and any(field in body for field in _TEST_ONLY_FIELDS):
        return _bad(400, "field_not_allowed")
    message, session_id = body.get("message"), body.get("session_id")
    if not isinstance(message, str) or not message.strip():
        return _bad(400, "invalid_message")
    if len(message) > MAX_MESSAGE_CHARS:
        return _bad(413, "message_too_long")
    if not isinstance(session_id, str) or not 0 < len(session_id) <= MAX_SESSION_ID_CHARS:
        return _bad(400, "invalid_session_id")
    selected = body.get("selected_vehicle")
    if selected is not None and not isinstance(selected, str):
        return _bad(400, "invalid_selected_vehicle")
    now: datetime | None = None
    variant = body.get("fixture_variant")
    if mode != "deployed":
        raw_now = body.get("now")
        try:
            now = datetime.fromisoformat(raw_now) if isinstance(raw_now, str) else None
        except ValueError:
            return _bad(400, "invalid_now")
        if now is not None and now.tzinfo is None:
            return _bad(400, "invalid_now")
        if variant is not None and not isinstance(variant, str):
            return _bad(400, "invalid_fixture_variant")
    return session_id, message, selected or None, now, variant if mode != "deployed" else None


def build_deployed_app(config: ConversationConfig | None = None) -> Starlette:
    """部署模式装配：Cognito 认证、Gateway 工具、Bedrock、AgentCore Memory、CloudWatch。"""
    from autocs_conversation.adapters import aws

    cfg = config if config is not None else load_config()
    app: Starlette = aws.build_deployed_app(cfg, create_app)
    return app


class _LazyDeployedApp:
    """uvicorn 入口 autocs_conversation.api:deployed_app；第一次请求时才装配。"""

    def __init__(self) -> None:
        self._app: Starlette | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self._app is None:
            self._app = build_deployed_app()
        await self._app(scope, receive, send)


deployed_app = _LazyDeployedApp()
