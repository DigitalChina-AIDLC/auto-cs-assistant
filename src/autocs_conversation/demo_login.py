"""workshop 演示机的登录（只用于 local_app，不替代部署模式的 Cognito 登录）。

- 登录页列出 AUTOCS_LOGIN_USERS 指定的几位演示用户（称呼、城市、职业），选中后输入演示密码登录。
- 密码只有一个（AUTOCS_DEMO_PASSWORD，或从 Secrets Manager 的 AUTOCS_DEMO_PASSWORD_SECRET 读取），
  用常数时间比较。
- 登录成功后下发 HttpOnly、SameSite=Strict 的会话 cookie：actor_id、过期时间和 HMAC-SHA256 签名，
  签名密钥在进程启动时随机生成，重启后需要重新登录。
- 登录模式下身份只来自 cookie，请求头 X-Autocs-Actor 不再被接受。
- /api/me 只返回当前登录用户自己的画像和名下车辆。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections.abc import Callable, Iterable, Mapping
from http.cookies import SimpleCookie
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import BaseRoute, Route
from starlette.types import Scope

from autocs_conversation.auth import ACTOR_SCOPE_KEY, AuthError
from autocs_rules import ActorContext, UnknownActorError, build_actor_context

COOKIE_NAME = "autocs_session"
SESSION_SECONDS = 8 * 3600
PUBLIC_LOGIN_PATHS = frozenset({"/login", "/logout", "/api/users"})
MAX_FAILED_PER_MINUTE = 10


class LoginConfigError(RuntimeError):
    """登录模式缺少用户或密码配置。"""


def load_password(environ: Mapping[str, str] | None = None) -> str:
    env = os.environ if environ is None else environ
    direct = env.get("AUTOCS_DEMO_PASSWORD", "")
    if direct:
        return direct
    secret_name = env.get("AUTOCS_DEMO_PASSWORD_SECRET", "")
    if not secret_name:
        raise LoginConfigError("登录模式需要 AUTOCS_DEMO_PASSWORD 或 AUTOCS_DEMO_PASSWORD_SECRET")
    import importlib

    boto3: Any = importlib.import_module("boto3")
    client = boto3.client("secretsmanager", region_name=env.get("AWS_REGION", "us-east-1"))
    value = str(client.get_secret_value(SecretId=secret_name)["SecretString"])
    if not value:
        raise LoginConfigError("演示密码为空")
    return value


class SessionSigner:
    def __init__(self, key: bytes | None = None, clock: Callable[[], float] = time.time) -> None:
        self._key = key or secrets.token_bytes(32)
        self._clock = clock

    def _mac(self, payload: str) -> str:
        digest = hmac.new(self._key, payload.encode(), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).decode().rstrip("=")

    def issue(self, actor_id: str) -> str:
        payload = f"{actor_id}.{int(self._clock()) + SESSION_SECONDS}"
        return f"{payload}.{self._mac(payload)}"

    def verify(self, token: str) -> str:
        actor_id, _, rest = token.partition(".")
        expires, _, mac = rest.partition(".")
        if not actor_id or not expires.isdigit() or not mac:
            raise AuthError("cookie 格式不对")
        if not hmac.compare_digest(mac, self._mac(f"{actor_id}.{expires}")):
            raise AuthError("cookie 签名不对")
        if int(expires) < self._clock():
            raise AuthError("cookie 已过期")
        return actor_id


def _cookie_value(headers: Mapping[str, str]) -> str:
    jar: SimpleCookie = SimpleCookie()
    try:
        jar.load(headers.get("cookie", ""))
    except Exception as exc:  # 不合法的 cookie 头按未登录处理
        raise AuthError("cookie 不合法") from exc
    morsel = jar.get(COOKIE_NAME)
    if morsel is None or not morsel.value:
        raise AuthError("未登录")
    return morsel.value


class CookieAuthenticator:
    """登录模式的认证器：只认会话 cookie，并且只认允许登录的用户。"""

    def __init__(
        self, signer: SessionSigner, registry: Iterable[Mapping[str, object]], allowed: set[str]
    ) -> None:
        self._signer = signer
        self._registry = tuple(registry)
        self._allowed = allowed

    def authenticate(self, headers: Mapping[str, str]) -> ActorContext:
        actor_id = self._signer.verify(_cookie_value(headers))
        if actor_id not in self._allowed:
            raise AuthError("该用户不允许登录")
        try:
            return build_actor_context(actor_id, self._registry)
        except UnknownActorError as exc:
            raise AuthError("身份未登记") from exc


def _public_user(actor: Mapping[str, Any]) -> dict[str, Any]:
    profile = actor.get("profile") or {}
    return {
        "id": actor["id"],
        "display_name": actor.get("display_name") or actor["id"],
        "role": actor.get("role"),
        "city": profile.get("city"),
        "occupation": profile.get("occupation"),
    }


class LoginRoutes:
    """登录相关的路由；raw_fixture 是演示夹具 JSON（含画像、车牌等展示字段）。"""

    def __init__(
        self,
        raw_fixture: Mapping[str, Any],
        allowed: list[str],
        password: str,
        signer: SessionSigner,
        *,
        secure_cookie: bool = False,
        clock: Callable[[], float] = time.time,
        show_password: bool = False,
        history: Any = None,
    ) -> None:
        self._show_password = show_password
        self._history = history
        actors = {a["id"]: a for a in raw_fixture["actors"]}
        missing = [a for a in allowed if a not in actors]
        if missing or not allowed:
            raise LoginConfigError(f"登录用户不在夹具中：{missing}")
        self._raw = raw_fixture
        self._actors = actors
        self._allowed = allowed
        self._password = password
        self._signer = signer
        self._secure = secure_cookie
        self._clock = clock
        self._failures: list[float] = []

    @property
    def allowed(self) -> set[str]:
        return set(self._allowed)

    def _throttled(self) -> bool:
        now = self._clock()
        self._failures = [t for t in self._failures if now - t < 60]
        return len(self._failures) >= MAX_FAILED_PER_MINUTE

    async def users(self, request: Request) -> Response:
        body: dict[str, Any] = {"users": [_public_user(self._actors[a]) for a in self._allowed]}
        if self._show_password:
            # workshop 需要：把演示密码显示在登录页上，打开页面的同事都能看到并登录
            body["demo_password"] = self._password
        return JSONResponse(body)

    async def login(self, request: Request) -> Response:
        if self._throttled():
            return JSONResponse({"error": "too_many_attempts"}, status_code=429)
        try:
            body = await request.json()
        except ValueError:
            return JSONResponse({"error": "invalid_json"}, status_code=400)
        actor_id = body.get("actor_id") if isinstance(body, dict) else None
        password = body.get("password") if isinstance(body, dict) else None
        ok_password = isinstance(password, str) and hmac.compare_digest(
            password.encode(), self._password.encode()
        )
        if not isinstance(actor_id, str) or actor_id not in self._allowed or not ok_password:
            self._failures.append(self._clock())
            return JSONResponse({"error": "invalid_credentials"}, status_code=401)
        response = JSONResponse({"ok": True})
        response.set_cookie(
            COOKIE_NAME,
            self._signer.issue(actor_id),
            max_age=SESSION_SECONDS,
            httponly=True,
            samesite="strict",
            secure=self._secure,
            path="/",
        )
        return response

    async def logout(self, request: Request) -> Response:
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE_NAME, path="/")
        return response

    async def me(self, request: Request) -> Response:
        actor: ActorContext = request.scope[ACTOR_SCOPE_KEY]
        raw = self._actors[actor.actor_id]
        if actor.role == "owner":
            vehicles = [v for v in self._raw["vehicles"] if v.get("owner_id") == actor.actor_id]
        else:
            vehicles = [v for v in self._raw["vehicles"] if v.get("tenant") == actor.tenant]
        fields = ("vehicle_ref", "tenant", "owner_id", "model", "model_year", "powertrain",
                  "plate", "color", "nickname")
        owner_ids = {v.get("owner_id") for v in vehicles}
        actors = [raw] + [
            {k: self._actors[o][k] for k in ("id", "role", "tenant", "display_name")}
            for o in sorted(str(x) for x in owner_ids)
            if o != actor.actor_id and o in self._actors
        ]
        catalog = {
            "tenants": {t["tenant"]: t["display_name"] for t in self._raw.get("tenants", [])},
            "actors": [
                {k: a[k] for k in ("id", "role", "tenant", "display_name", "profile") if k in a}
                for a in actors
            ],
            "vehicles": [{k: v[k] for k in fields if k in v} for v in vehicles],
        }
        saved = self._history.get(actor.actor_id) if self._history is not None else None
        return JSONResponse({"actor_id": actor.actor_id, "catalog": catalog, "history": saved})

    async def new_session(self, request: Request) -> Response:
        """“开始新会话”：清空自己保存的对话，换成新的 session_id。"""
        actor: ActorContext = request.scope[ACTOR_SCOPE_KEY]
        try:
            body = await request.json()
        except ValueError:
            body = None
        session_id = body.get("session_id") if isinstance(body, dict) else None
        if not isinstance(session_id, str) or not 0 < len(session_id) <= 128:
            return JSONResponse({"error": "invalid_session_id"}, status_code=400)
        if self._history is not None:
            self._history.reset(actor.actor_id, session_id)
        return JSONResponse({"ok": True})

    def routes(self) -> list[BaseRoute]:
        return [
            Route("/api/users", self.users, methods=["GET"]),
            Route("/login", self.login, methods=["POST"]),
            Route("/logout", self.logout, methods=["POST"]),
            Route("/api/me", self.me, methods=["GET"]),
            Route("/api/new-session", self.new_session, methods=["POST"]),
        ]


def is_public_login_path(scope: Scope) -> bool:
    return scope.get("type") == "http" and scope.get("path") in PUBLIC_LOGIN_PATHS


def load_raw_fixture(name: str) -> dict[str, Any]:
    from importlib import resources

    text = resources.files("autocs_tools").joinpath("data", name).read_text("utf-8")
    return dict(json.loads(text))
