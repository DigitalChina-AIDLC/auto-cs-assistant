"""部署模式适配器（AWS）。boto3 和 mcp 只在这里延迟导入，测试用桩客户端注入。

实现：
- McpGatewayTools（NFR4.2、NFR7.6）：经 AgentCore Gateway 调用 U2；Authorization 头放 Cognito
  M2M 访问令牌（缓存到过期前 60 秒），上下文令牌 HS256、有效期 60 秒、aud=autocs-tools、不含
  now 和 fixture_variant，按 AUTOCS_CONTEXT_TRANSPORT 放在 _meta 或请求头 X-Autocs-Context。
  工具超时 5 秒，不重试。
- BedrockGuardrail（BR1.5、NFR7.6）：ApplyGuardrail，只有提示词攻击过滤动作为 BLOCKED 才算拦截，
  仅脱敏（MASK）不算拦截；超时 2 秒，异常时返回“不可用”。
- AgentCoreMemoryStore（BR7.1、BR7.2、NFR4.5）：会话和长期事实都以事件保存，过期和 90 天过滤
  由代码判断；actorId 只用字母、数字和连字符。
- CloudWatchTraceSink（NFR6.4、NFR6.5）：每回合一条 JSON，并输出 EMF 指标。
所有外部调用捕获异常后转换为端口错误，日志只记录错误类型（NFR6.3）。
这些适配器未在真实 AWS 上验证，需要在部署流水线阶段的 dev 环境确认。
"""

from __future__ import annotations

import base64
import importlib
import json
import logging
import re
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import jwt

from autocs_conversation.config import ConversationConfig
from autocs_conversation.models import Session, VehicleFact
from autocs_conversation.ports import GuardrailVerdict, PortUnavailable
from autocs_tools import ToolContext, ToolError, ToolResult
from autocs_tools.context import CONTEXT_META_KEY, TOKEN_ALGORITHM, TOKEN_AUDIENCE

_LOG = logging.getLogger("autocs_conversation.aws")

CONTEXT_HEADER = "X-Autocs-Context"
CONTEXT_TOKEN_SECONDS = 60
TOOL_TIMEOUT_SECONDS = 5
GUARDRAIL_TIMEOUT_SECONDS = 2
M2M_REFRESH_MARGIN_SECONDS = 60
_ID_CLEAN_RE = re.compile(r"[^A-Za-z0-9-]")
_TEST_ONLY = ("now", "fixture_variant")


def clean_id(value: str) -> str:
    return _ID_CLEAN_RE.sub("-", value)


# --------------------------------------------------------------------------- 令牌


class M2MTokenProvider:
    """Cognito 客户端凭证令牌，缓存到过期前 60 秒。fetch 返回（令牌，有效秒数）。"""

    def __init__(
        self,
        fetch: Callable[[], tuple[str, float]],
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._monotonic = monotonic
        self._token: str | None = None
        self._expires_at = 0.0
        self._lock = threading.Lock()

    def token(self) -> str:
        with self._lock:
            now = self._monotonic()
            if self._token is None or now >= self._expires_at - M2M_REFRESH_MARGIN_SECONDS:
                token, lifetime = self._fetch()
                self._token, self._expires_at = token, now + lifetime
            return self._token


def cognito_token_fetcher(
    secret_json: Callable[[], str], token_url: str
) -> Callable[[], tuple[str, float]]:
    """用 Secrets Manager 中的 {client_id, client_secret, scope} 换取访问令牌。"""

    def fetch() -> tuple[str, float]:
        secret = json.loads(secret_json())
        basic = base64.b64encode(
            f"{secret['client_id']}:{secret['client_secret']}".encode()
        ).decode()
        form = {"grant_type": "client_credentials"}
        if secret.get("scope"):
            form["scope"] = secret["scope"]
        request = urllib.request.Request(  # noqa: S310 - 地址来自部署配置
            token_url,
            data=urllib.parse.urlencode(form).encode(),
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        with urllib.request.urlopen(request, timeout=TOOL_TIMEOUT_SECONDS) as response:  # noqa: S310
            body = json.loads(response.read())
        return str(body["access_token"]), float(body.get("expires_in", 3600))

    return fetch


class ContextTokenSigner:
    """签发 U2 的上下文令牌（NFR4.2）。"""

    def __init__(
        self,
        signing_key: Callable[[], str],
        clock: Callable[[], float] = time.time,
        lifetime_seconds: int = CONTEXT_TOKEN_SECONDS,
    ) -> None:
        self._key = signing_key
        self._clock = clock
        self._lifetime = lifetime_seconds

    def sign(self, context: ToolContext) -> str:
        claims = context.model_dump(mode="json", exclude_none=True)
        for name in _TEST_ONLY:
            claims.pop(name, None)
        issued = int(self._clock())
        claims.update({"iat": issued, "exp": issued + self._lifetime, "aud": TOKEN_AUDIENCE})
        return jwt.encode(claims, self._key(), algorithm=TOKEN_ALGORITHM)


# --------------------------------------------------------------------------- 工具


@dataclass(frozen=True)
class RawToolResponse:
    is_error: bool
    structured: dict[str, Any] | None
    text: str


McpCaller = Callable[
    [str, str, dict[str, Any], dict[str, str], dict[str, Any], float], RawToolResponse
]


def mcp_caller(
    url: str,
    tool: str,
    args: dict[str, Any],
    headers: dict[str, str],
    meta: dict[str, Any],
    timeout: float,
) -> RawToolResponse:
    """用官方 mcp 客户端（streamable HTTP）调用一次工具。"""
    anyio: Any = importlib.import_module("anyio")
    client_mod: Any = importlib.import_module("mcp.client.streamable_http")
    mcp: Any = importlib.import_module("mcp")

    async def run() -> RawToolResponse:
        with anyio.fail_after(timeout):
            async with client_mod.streamablehttp_client(url, headers=headers, timeout=timeout) as (
                read,
                write,
                _,
            ):
                async with mcp.ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, args, meta=meta or None)
        text = "".join(getattr(block, "text", "") for block in result.content)
        return RawToolResponse(bool(result.isError), result.structuredContent, text)

    return anyio.run(run)  # type: ignore[no-any-return]


_ERROR_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def parse_tool_error(text: str) -> ToolError:
    match = _ERROR_JSON_RE.search(text)
    if match:
        try:
            data = json.loads(match.group(0))
            return ToolError(code=data["code"], message=str(data.get("message") or "error"))
        except (ValueError, KeyError):
            pass
    return ToolError(code="INVALID_ARGUMENT", message="error")


class McpGatewayTools:
    def __init__(
        self,
        url: str,
        m2m: M2MTokenProvider,
        signer: ContextTokenSigner,
        *,
        transport: str = "meta",
        caller: McpCaller = mcp_caller,
        tool_prefix: str = "",
    ) -> None:
        self._url = url
        self._m2m = m2m
        self._signer = signer
        self._transport = transport
        self._caller = caller
        self._prefix = tool_prefix

    def call(self, tool: str, args: dict[str, Any], context: ToolContext) -> ToolResult:
        try:
            token = self._signer.sign(context)
            headers = {"Authorization": f"Bearer {self._m2m.token()}"}
            meta: dict[str, Any] = {}
            if self._transport == "header":
                headers[CONTEXT_HEADER] = token
            else:
                meta[CONTEXT_META_KEY] = token
            raw = self._caller(
                self._url, self._prefix + tool, args, headers, meta, TOOL_TIMEOUT_SECONDS
            )
        except Exception as exc:
            raise PortUnavailable(f"工具调用失败：{type(exc).__name__}") from exc
        if raw.is_error:
            return ToolResult(ok=False, error=parse_tool_error(raw.text))
        data = raw.structured
        if data is None:
            try:
                data = json.loads(raw.text)
            except ValueError as exc:
                raise PortUnavailable("工具返回不可解析") from exc
        return ToolResult(ok=True, result=dict(data))


# --------------------------------------------------------------------------- Guardrails


class BedrockGuardrail:
    def __init__(self, client: Any, guardrail_id: str, version: str) -> None:
        self._client = client
        self._id = guardrail_id
        self._version = version

    def check(self, text: str) -> GuardrailVerdict:
        try:
            response = self._client.apply_guardrail(
                guardrailIdentifier=self._id,
                guardrailVersion=self._version,
                source="INPUT",
                content=[{"text": {"text": text}}],
            )
        except Exception as exc:
            _LOG.warning("Guardrails 不可用：%s", type(exc).__name__)
            return GuardrailVerdict("unavailable")
        if response.get("action") != "GUARDRAIL_INTERVENED":
            return GuardrailVerdict("pass")
        for assessment in response.get("assessments") or []:
            policy = assessment.get("contentPolicy") or {}
            for item in policy.get("filters") or []:
                if item.get("type") == "PROMPT_ATTACK" and item.get("action") == "BLOCKED":
                    return GuardrailVerdict("blocked")
        return GuardrailVerdict("pass")


# --------------------------------------------------------------------------- 会话存储


class AgentCoreMemoryStore:
    """AgentCore Memory 事件存储：每次保存追加一个事件，读取时取最新的一个。"""

    FACT_SESSION = "vehicle-facts"

    def __init__(self, client: Any, memory_id: str) -> None:
        self._client = client
        self._memory_id = memory_id
        self._locks: dict[tuple[str, str, str], threading.RLock] = {}
        self._guard = threading.Lock()

    @contextmanager
    def lock(self, tenant: str, actor_id: str, session_id: str) -> Iterator[None]:
        key = (tenant, actor_id, session_id)
        with self._guard:
            lock = self._locks.setdefault(key, threading.RLock())
        with lock:
            yield

    def _put(self, actor: str, session: str, payload: dict[str, Any]) -> None:
        try:
            self._client.create_event(
                memoryId=self._memory_id,
                actorId=clean_id(actor),
                sessionId=clean_id(session),
                eventTimestamp=datetime.now(UTC),
                payload=[{"blob": json.dumps(payload, ensure_ascii=False, default=str)}],
            )
        except Exception as exc:
            raise PortUnavailable(f"Memory 写入失败：{type(exc).__name__}") from exc

    def _events(self, actor: str, session: str) -> list[tuple[datetime, dict[str, Any]]]:
        found: list[tuple[datetime, dict[str, Any]]] = []
        token: str | None = None
        try:
            while True:
                args: dict[str, Any] = {
                    "memoryId": self._memory_id,
                    "actorId": clean_id(actor),
                    "sessionId": clean_id(session),
                    "includePayloads": True,
                    "maxResults": 100,
                }
                if token:
                    args["nextToken"] = token
                page = self._client.list_events(**args)
                for event in page.get("events", []):
                    for item in event.get("payload", []):
                        blob = item.get("blob")
                        if isinstance(blob, str):
                            found.append((event["eventTimestamp"], json.loads(blob)))
                token = page.get("nextToken")
                if not token:
                    return found
        except Exception as exc:
            raise PortUnavailable(f"Memory 读取失败：{type(exc).__name__}") from exc

    def load(self, tenant: str, actor_id: str, session_id: str, now: datetime) -> Session | None:
        events = self._events(f"{tenant}-{actor_id}", session_id)
        if not events:
            return None
        session = Session.model_validate(max(events, key=lambda item: item[0])[1])
        return None if session.expires_at <= now else session

    def save(self, session: Session) -> None:
        self._put(
            f"{session.tenant}-{session.actor_id}",
            session.session_id,
            session.model_dump(mode="json"),
        )

    def add_fact(self, fact: VehicleFact) -> None:
        self._put(
            f"{fact.tenant}-{fact.vehicle_ref}", self.FACT_SESSION, fact.model_dump(mode="json")
        )

    def recent_facts(
        self, tenant: str, vehicle_ref: str, symptom_code: str, since: date
    ) -> list[VehicleFact]:
        facts = [
            VehicleFact.model_validate(data)
            for _, data in self._events(f"{tenant}-{vehicle_ref}", self.FACT_SESSION)
        ]
        return [f for f in facts if f.symptom_code == symptom_code and f.occurred_on >= since]


# --------------------------------------------------------------------------- trace

_METRICS = (
    ("Turns", "Count"),
    ("RedlineHits", "Count"),
    ("RedPhraseBlocked", "Count"),
    ("FirstReplyLatencyMs", "Milliseconds"),
    ("ModelErrors", "Count"),
    ("IntentSchemaInvalid", "Count"),
    ("GuardrailUnavailable", "Count"),
    ("ToolUnavailable", "Count"),
    ("CaseNotifyPending", "Count"),
)


def emf_metrics(record: Mapping[str, Any], env: str) -> dict[str, Any]:
    """按 monitoring-design.md 的指标表生成 EMF 字段。"""
    events = record.get("events", [])
    codes = [str(event.get("result_code")) for event in events]
    reply: Mapping[str, Any] = next((e for e in reversed(events) if e.get("step") == "reply"), {})
    values: dict[str, float] = {
        "Turns": 1,
        "RedlineHits": float(any(c == "REDLINE_HIT" for c in codes)),
        "RedPhraseBlocked": float("RED_PHRASE_BLOCKED" in codes),
        "FirstReplyLatencyMs": float(reply.get("latency_ms", 0)),
        "ModelErrors": float("MODEL_UNAVAILABLE" in codes),
        "IntentSchemaInvalid": float("INTENT_SCHEMA_INVALID" in codes),
        "GuardrailUnavailable": float("GUARDRAIL_UNAVAILABLE" in codes),
        "ToolUnavailable": float(record.get("route") == "upstream_unavailable"),
        "CaseNotifyPending": float("CASE_NOTIFY_PENDING" in codes),
    }
    return {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": "AutoCS/Conversation",
                    "Dimensions": [["env"], ["env", "status"], ["env", "route"]],
                    "Metrics": [{"Name": name, "Unit": unit} for name, unit in _METRICS],
                }
            ],
        },
        "env": env,
        "status": record.get("status", ""),
        "route": record.get("route", ""),
        **values,
    }


class CloudWatchTraceSink:
    def __init__(self, client: Any, log_group: str, env: str, stream: str | None = None) -> None:
        self._client = client
        self._group = log_group
        self._env = env
        self._stream = stream or f"conversation-{int(time.time())}"
        self._ready = False
        self._lock = threading.Lock()

    def _ensure_stream(self) -> None:
        if self._ready:
            return
        try:
            self._client.create_log_stream(logGroupName=self._group, logStreamName=self._stream)
        except Exception as exc:
            if type(exc).__name__ != "ResourceAlreadyExistsException":
                raise
        self._ready = True

    def write(self, record: dict[str, Any]) -> None:
        message = json.dumps({**record, **emf_metrics(record, self._env)}, ensure_ascii=False)
        try:
            with self._lock:
                self._ensure_stream()
                self._client.put_log_events(
                    logGroupName=self._group,
                    logStreamName=self._stream,
                    logEvents=[{"timestamp": int(time.time() * 1000), "message": message}],
                )
        except Exception as exc:  # trace 写入失败不影响回合（NFR2.4）
            _LOG.warning("trace 写入失败：%s", type(exc).__name__)


# --------------------------------------------------------------------------- 装配


def secret_getter(client: Any, name: str) -> Callable[[], str]:
    def get() -> str:
        return str(client.get_secret_value(SecretId=name)["SecretString"])

    return get


class _CachedSecret:
    def __init__(self, fetch: Callable[[], str], ttl: float = 300.0) -> None:
        self._fetch, self._ttl = fetch, ttl
        self._value: str | None = None
        self._at = 0.0

    def get(self) -> str:
        if self._value is None or time.monotonic() - self._at >= self._ttl:
            self._value, self._at = self._fetch(), time.monotonic()
        return self._value


def build_deployed_app(config: ConversationConfig, create_app: Callable[..., Any]) -> Any:
    """部署模式装配；缺少 boto3 或配置时直接失败。"""
    from autocs_conversation.adapters.strands_model import (
        StrandsIntentModel,
        StrandsReplyModel,
        default_agent_factory,
    )
    from autocs_conversation.auth import CognitoAuthenticator
    from autocs_conversation.inference import load_inference
    from autocs_conversation.orchestrator import ConversationOrchestrator
    from autocs_knowledge import BedrockRetriever
    from autocs_knowledge.retriever import create_bedrock_runtime_client
    from autocs_tools.fixture import load_fixture

    boto3: Any = importlib.import_module("boto3")
    botocore_config: Any = importlib.import_module("botocore.config")
    region = config.region
    secrets = boto3.client("secretsmanager", region_name=region)
    guard_client = boto3.client(
        "bedrock-runtime",
        region_name=region,
        config=botocore_config.Config(
            read_timeout=GUARDRAIL_TIMEOUT_SECONDS,
            connect_timeout=GUARDRAIL_TIMEOUT_SECONDS,
            retries={"total_max_attempts": 1, "mode": "standard"},
        ),
    )
    inference = load_inference().model_copy(
        update={
            "guardrail_id": config.guardrail_id,
            "guardrail_version": config.guardrail_version,
        }
    )
    factory = default_agent_factory(inference, region)
    token_url = config.m2m_token_url or (
        f"https://{config.cognito_user_pool_id}.auth.{region}.amazoncognito.com/oauth2/token"
    )
    signing = _CachedSecret(secret_getter(secrets, config.signing_secret_name))
    tools = McpGatewayTools(
        config.gateway_url,
        M2MTokenProvider(
            cognito_token_fetcher(secret_getter(secrets, config.m2m_secret_name), token_url)
        ),
        ContextTokenSigner(signing.get),
        transport=config.context_transport,
        tool_prefix=config.gateway_tool_prefix,
    )
    orchestrator = ConversationOrchestrator(
        tools=tools,
        retriever=BedrockRetriever(config.knowledge_base_id, create_bedrock_runtime_client(region)),
        intent_model=StrandsIntentModel(factory),
        reply_model=StrandsReplyModel(factory),
        guardrail=BedrockGuardrail(guard_client, config.guardrail_id, config.guardrail_version),
        sessions=AgentCoreMemoryStore(
            boto3.client("bedrock-agentcore", region_name=region), config.memory_id
        ),
        traces=CloudWatchTraceSink(
            boto3.client("logs", region_name=region), config.log_group, config.env
        ),
        inference=inference,
        trace_salt=secret_getter(secrets, config.trace_salt_secret_name)(),
    )
    from jwt import PyJWKClient

    issuer = f"https://cognito-idp.{region}.amazonaws.com/{config.cognito_user_pool_id}"
    authenticator = CognitoAuthenticator(
        PyJWKClient(f"{issuer}/.well-known/jwks.json"),
        issuer=issuer,
        client_id=config.cognito_client_id,
        registry=load_fixture().actors,
    )
    return create_app(orchestrator, authenticator, mode="deployed")
