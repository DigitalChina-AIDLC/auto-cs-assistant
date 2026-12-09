"""登录中间件：身份只来自登录态，不来自请求体。

实现：BR1.1 与 NFR4.1。进程内模式（只在 local_app 和测试中启用）从请求头 X-Autocs-Actor 读取
actor_id；部署模式用 Cognito JWKS 校验访问令牌（签名、iss、client_id、token_use=access、exp），
actor_id 取 custom:actor_id，没有时取 username，再经 U1 build_actor_context 得到租户和角色。
缺少令牌、校验失败或 actor_id 未登记一律返回 HTTP 401（失败即关闭），响应不说明具体原因。
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from typing import Any, Protocol

import anyio.to_thread
import jwt
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from autocs_rules import ActorContext, UnknownActorError, build_actor_context

ACTOR_HEADER = "x-autocs-actor"
ACTOR_SCOPE_KEY = "autocs_actor"
PUBLIC_PATHS = frozenset({"/ping"})


class AuthError(Exception):
    """认证失败；消息只用于日志，不返回给调用方。"""


class Authenticator(Protocol):
    def authenticate(self, headers: Mapping[str, str]) -> ActorContext: ...


class HeaderAuthenticator:
    """进程内模式：演示页或评测器通过请求头选择 actor_id。"""

    def __init__(self, registry: Iterable[Mapping[str, object]]) -> None:
        self._registry = tuple(registry)

    def authenticate(self, headers: Mapping[str, str]) -> ActorContext:
        actor_id = headers.get(ACTOR_HEADER, "").strip()
        if not actor_id:
            raise AuthError("缺少登录身份")
        try:
            return build_actor_context(actor_id, self._registry)
        except UnknownActorError as exc:
            raise AuthError("身份未登记") from exc


class JwksClient(Protocol):
    def get_signing_key_from_jwt(self, token: str) -> Any: ...


class CognitoAuthenticator:
    """部署模式：校验 Cognito 访问令牌。"""

    def __init__(
        self,
        jwks_client: JwksClient,
        *,
        issuer: str,
        client_id: str,
        registry: Iterable[Mapping[str, object]],
    ) -> None:
        self._jwks = jwks_client
        self._issuer = issuer
        self._client_id = client_id
        self._registry = tuple(registry)

    def authenticate(self, headers: Mapping[str, str]) -> ActorContext:
        scheme, _, token = headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise AuthError("缺少令牌")
        try:
            key = self._jwks.get_signing_key_from_jwt(token.strip()).key
            claims: dict[str, Any] = jwt.decode(
                token.strip(),
                key,
                algorithms=["RS256"],
                issuer=self._issuer,
                options={"require": ["exp", "iss"], "verify_aud": False},
            )
        except Exception as exc:
            raise AuthError(f"令牌校验失败：{type(exc).__name__}") from exc
        if claims.get("token_use") != "access" or claims.get("client_id") != self._client_id:
            raise AuthError("令牌类型或 client_id 不符")
        actor_id = claims.get("custom:actor_id") or claims.get("username")
        if not isinstance(actor_id, str) or not actor_id:
            raise AuthError("令牌缺少 actor_id")
        try:
            return build_actor_context(actor_id, self._registry)
        except UnknownActorError as exc:
            raise AuthError("身份未登记") from exc


class AuthMiddleware:
    """纯 ASGI 中间件：认证通过后把 ActorContext 放进 scope，失败返回 401。"""

    def __init__(
        self,
        app: ASGIApp,
        authenticator: Authenticator,
        public_paths: frozenset[str] = PUBLIC_PATHS,
        public_check: Callable[[Scope], bool] | None = None,
    ) -> None:
        self._app = app
        self._authenticator = authenticator
        self._public = public_paths
        # U6：本地静态模式下放行静态文件请求（NFR4.2）；默认不传，行为不变。
        self._public_check = public_check

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["path"] in self._public
            or (self._public_check is not None and self._public_check(scope))
        ):
            await self._app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        try:
            actor = await anyio.to_thread.run_sync(self._authenticator.authenticate, headers)
        except AuthError:
            response = JSONResponse({"error": "unauthorized"}, status_code=401)
            await response(scope, receive, send)
            return
        scope[ACTOR_SCOPE_KEY] = actor
        await self._app(scope, receive, send)
