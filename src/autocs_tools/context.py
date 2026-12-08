"""调用上下文的读取与校验（ActorContext 传递契约）。

实现：BR1.1。进程内模式从 MCP 请求 _meta 中的 autocs_context 读取 ToolContext（字典）；部署模式
从 _meta 中的 autocs_context 读取 U4 签发的令牌，用 PyJWT 按 HS256 校验签名、exp（有效期不超过
5 分钟）和 aud=autocs-tools，部署模式下出现 fixture_variant 或 now 时校验失败。任何失败都抛出
ContextError，由 ToolGateway 统一返回 NOT_ACCESSIBLE，调用记录的结果码为 CONTEXT_INVALID。
签名密钥由调用方注入（部署时来自 Secrets Manager），CachedSigningKey 在进程内缓存 5 分钟，
代码中不写密钥。对应 FR9.1。

Gateway 入站授权若改为 RS256 和 JWKS，只需替换 TokenContextReader，ContextReader 接口不变。
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from typing import Any, Final, Protocol

import jwt
from pydantic import ValidationError

from autocs_tools.models import ToolContext

CONTEXT_META_KEY: Final = "autocs_context"
TOKEN_AUDIENCE: Final = "autocs-tools"
TOKEN_ALGORITHM: Final = "HS256"
MAX_TOKEN_LIFETIME_SECONDS: Final = 300
SIGNING_KEY_CACHE_SECONDS: Final = 300
_REGISTERED_CLAIMS: Final = frozenset({"exp", "iat", "nbf", "aud", "iss", "jti", "sub"})
_TEST_ONLY_CLAIMS: Final = frozenset({"fixture_variant", "now"})


class ContextError(Exception):
    """ToolContext 缺失或校验失败；消息只用于日志，不返回给调用方。"""


class ContextReader(Protocol):
    def read(self, meta: Mapping[str, Any] | None) -> ToolContext: ...


def _validate(fields: Mapping[str, Any]) -> ToolContext:
    try:
        context = ToolContext.model_validate(dict(fields))
        context.to_actor()  # owner 的 owner_id 必须等于 actor_id
    except ValidationError as exc:
        raise ContextError(f"ToolContext 字段不合法：{exc.error_count()} 处错误") from exc
    return context


class InProcessContextReader:
    """进程内模式：_meta.autocs_context 是 ToolContext 的字典形式。"""

    def read(self, meta: Mapping[str, Any] | None) -> ToolContext:
        value = (meta or {}).get(CONTEXT_META_KEY)
        if not isinstance(value, Mapping):
            raise ContextError("缺少 ToolContext")
        return _validate(value)


class CachedSigningKey:
    """在进程内缓存签名密钥 ttl_seconds 秒；fetch 失败时抛出原异常。"""

    def __init__(
        self,
        fetch: Callable[[], str],
        ttl_seconds: float = SIGNING_KEY_CACHE_SECONDS,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._ttl = ttl_seconds
        self._monotonic = monotonic
        self._value: str | None = None
        self._loaded_at = 0.0

    def get(self) -> str:
        now = self._monotonic()
        if self._value is None or now - self._loaded_at >= self._ttl:
            self._value = self._fetch()
            self._loaded_at = now
        return self._value


class TokenContextReader:
    """部署模式：_meta.autocs_context 是 HS256 签名的短期令牌。"""

    def __init__(self, signing_key: Callable[[], str]) -> None:
        self._signing_key = signing_key

    def read(self, meta: Mapping[str, Any] | None) -> ToolContext:
        token = (meta or {}).get(CONTEXT_META_KEY)
        if not isinstance(token, str) or not token:
            raise ContextError("缺少上下文令牌")
        try:
            key = self._signing_key()
        except Exception as exc:
            raise ContextError(f"无法取得签名密钥：{type(exc).__name__}") from exc
        claims = self._decode(token, key)
        lifetime = int(claims["exp"]) - int(claims["iat"])
        if lifetime > MAX_TOKEN_LIFETIME_SECONDS:
            raise ContextError(f"令牌有效期 {lifetime} 秒，超过上限")
        forbidden = _TEST_ONLY_CLAIMS & set(claims)
        if forbidden:
            raise ContextError(f"部署模式不接受字段：{', '.join(sorted(forbidden))}")
        return _validate({k: v for k, v in claims.items() if k not in _REGISTERED_CLAIMS})

    @staticmethod
    def _decode(token: str, key: str) -> dict[str, Any]:
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key,
                algorithms=[TOKEN_ALGORITHM],
                audience=TOKEN_AUDIENCE,
                options={"require": ["exp", "iat", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise ContextError(f"令牌校验失败：{type(exc).__name__}") from exc
        return claims
