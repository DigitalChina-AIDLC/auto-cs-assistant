"""本地运行入口：python -m autocs_conversation.local_app [--static DIR] [--port 8000]。

实现：functional-spec.md“对外接口”。在一个进程内装配 U2 InProcessToolClient、U3 LocalRetriever、
模型（默认 Strands 加 Bedrock，--stub-model 时用规则化桩）和 /chat；只监听 127.0.0.1；
指定 --static 时挂载 U6 演示页。身份用请求头 X-Autocs-Actor 选择（auth.HeaderAuthenticator），
该方式只在本入口和测试中启用（BR1.1）。

静态放行（U6，NFR4.2）：只有指定 --static 时，登录中间件才对“GET 或 HEAD、路径规整后落在静态目录内且
对应已存在文件（/ 对应 index.html）”的请求放行；/chat、/invocations 和其他路径仍要求身份头；
静态目录只能含 .html、.css、.js，否则拒绝启动；部署入口不挂载静态文件，也没有这个放行。
"""

from __future__ import annotations

import argparse
import os
import posixpath
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import cast

from starlette.applications import Starlette
from starlette.routing import BaseRoute, Mount
from starlette.staticfiles import StaticFiles
from starlette.types import Message, Receive, Scope, Send

from autocs_conversation.adapters.inprocess import (
    AllowAllGuardrail,
    InProcessTools,
    JsonlTraceSink,
    MemorySessionStore,
    MemoryTraceSink,
)
from autocs_conversation.adapters.stub_model import PassthroughReplyModel, RuleBasedIntentModel
from autocs_conversation.api import create_app
from autocs_conversation.auth import Authenticator, HeaderAuthenticator
from autocs_conversation.inference import load_inference
from autocs_conversation.orchestrator import ConversationOrchestrator
from autocs_conversation.ports import IntentModelPort, ReplyModelPort, TraceSink
from autocs_knowledge import LocalRetriever
from autocs_tools.fixture import load_fixture

LOCAL_HOST = "127.0.0.1"
STATIC_SUFFIXES = frozenset({".html", ".css", ".js"})


def check_static_dir(static_dir: str | Path) -> Path:
    """静态目录必须存在、是目录，且只含 .html、.css、.js 文件，否则拒绝启动（NFR4.2）。"""
    root = Path(static_dir)
    if not root.is_dir():
        raise SystemExit(f"静态目录不存在或不是目录：{root}")
    bad = sorted(
        p.name for p in root.rglob("*") if p.is_file() and p.suffix.lower() not in STATIC_SUFFIXES
    )
    if bad:
        raise SystemExit(f"静态目录只能包含 .html、.css、.js 文件，发现：{', '.join(bad)}")
    return root.resolve()


def make_static_public_check(root: Path) -> Callable[[Scope], bool]:
    """静态放行规则（NFR4.2）：GET 或 HEAD，路径规整后落在静态目录内且对应已存在的文件。

    `/` 对应 index.html；/chat、/invocations 永远不放行；含 `..`、反斜杠或空字符的路径不放行。
    """
    base = root.resolve()

    def check(scope: Scope) -> bool:
        if scope.get("type") != "http" or scope.get("method") not in ("GET", "HEAD"):
            return False
        path = str(scope.get("path", ""))
        if not path.startswith("/") or "\\" in path or "\x00" in path:
            return False
        if ".." in path.split("/") or "//" in path or posixpath.normpath(path) != path:
            return False
        if path in ("/chat", "/invocations"):
            return False
        target = base / ("index.html" if path == "/" else path.lstrip("/"))
        try:
            resolved = target.resolve()
            resolved.relative_to(base)
        except (OSError, ValueError):
            return False
        return resolved.is_file()

    return check


def build_local_app(
    *,
    stub_model: bool = True,
    static_dir: str | Path | None = None,
    trace_path: str | Path | None = None,
) -> Starlette:
    """装配进程内应用；stub_model=False 时使用 Strands 加 Bedrock（需要 AWS 凭证）。"""
    inference = load_inference()
    intent_model: IntentModelPort
    reply_model: ReplyModelPort
    if stub_model:
        intent_model, reply_model = RuleBasedIntentModel(), PassthroughReplyModel()
    else:
        from autocs_conversation.adapters.strands_model import (
            StrandsIntentModel,
            StrandsReplyModel,
            default_agent_factory,
        )

        model_id = os.environ.get("AUTOCS_MODEL_ID", inference.model_id)
        if model_id == "stub":
            raise SystemExit("请设置环境变量 AUTOCS_MODEL_ID，或使用 --stub-model 离线运行。")
        inference = inference.model_copy(update={"model_id": model_id})
        factory = default_agent_factory(inference, os.environ.get("AWS_REGION", "us-east-1"))
        intent_model, reply_model = StrandsIntentModel(factory), StrandsReplyModel(factory)
        # 演示机提速：AUTOCS_INTENT_MODE=hybrid 时规则优先、模型兜底；
        # AUTOCS_REPLY_POLISH=off 时不再调用模型润色答复（答复内容本来就由模板生成）。
        if os.environ.get("AUTOCS_INTENT_MODE", "") == "hybrid":
            from autocs_conversation.adapters.hybrid_model import HybridIntentModel

            intent_model = HybridIntentModel(intent_model)
        if os.environ.get("AUTOCS_REPLY_POLISH", "") == "off":
            reply_model = PassthroughReplyModel()
    followups = os.environ.get("AUTOCS_FOLLOWUPS", "") == "on"
    full_polish = False
    if not stub_model and os.environ.get("AUTOCS_REPLY_POLISH", "") == "full":
        full_polish = True  # 非红线回合由模型改写整段答复，事实校验不通过时用原文
    stores = None
    if os.environ.get("AUTOCS_FIXTURE") == "demo":
        from autocs_conversation.demo_login import load_raw_fixture
        from autocs_conversation.stores import StoreDirectory
        from autocs_tools.fixture import DEMO_FIXTURE_FILE

        stores = StoreDirectory(load_raw_fixture(DEMO_FIXTURE_FILE).get("stores", []))
    sink: TraceSink = MemoryTraceSink() if trace_path is None else JsonlTraceSink(trace_path)
    orchestrator = ConversationOrchestrator(
        tools=InProcessTools(),
        retriever=LocalRetriever(),
        intent_model=intent_model,
        reply_model=reply_model,
        guardrail=AllowAllGuardrail(),
        sessions=MemorySessionStore(),
        traces=sink,
        inference=inference,
        followups=followups,
        stores=stores,
        full_polish=full_polish,
    )
    extra: list[BaseRoute] = []
    checks: list[Callable[[Scope], bool]] = []
    authenticator: Authenticator = HeaderAuthenticator(load_fixture().actors)
    mode = "inprocess"
    users = [u.strip() for u in os.environ.get("AUTOCS_LOGIN_USERS", "").split(",") if u.strip()]
    if users:
        # 登录模式：身份只来自会话 cookie；请求体里的测试字段（now、fixture_variant）一律拒绝。
        from autocs_conversation.chat_history import ChatHistory, RecordingOrchestrator
        from autocs_conversation.demo_login import (
            CookieAuthenticator,
            LoginRoutes,
            SessionSigner,
            is_public_login_path,
            load_password,
            load_raw_fixture,
        )
        from autocs_tools.fixture import DEMO_FIXTURE_FILE, FIXTURE_FILE

        raw_name = DEMO_FIXTURE_FILE if os.environ.get("AUTOCS_FIXTURE") == "demo" else FIXTURE_FILE
        signer = SessionSigner()
        history = ChatHistory(os.environ.get("AUTOCS_HISTORY_FILE") or None)
        orchestrator = cast(ConversationOrchestrator, RecordingOrchestrator(orchestrator, history))
        login = LoginRoutes(
            load_raw_fixture(raw_name),
            users,
            load_password(),
            signer,
            history=history,
            show_password=os.environ.get("AUTOCS_SHOW_DEMO_PASSWORD", "") == "on",
        )
        extra.extend(login.routes())
        checks.append(is_public_login_path)
        authenticator = CookieAuthenticator(signer, load_fixture().actors, login.allowed)
        mode = "deployed"
    if static_dir is not None:
        root = check_static_dir(static_dir)
        extra.append(Mount("/", app=StaticFiles(directory=str(root), html=True)))
        checks.append(make_static_public_check(root))
    public_check: Callable[[Scope], bool] | None = None
    if checks:
        public_check = lambda scope: any(check(scope) for check in checks)  # noqa: E731
    return create_app(
        orchestrator,
        authenticator,
        mode=mode,
        extra_routes=extra,
        public_check=public_check,
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="autocs_conversation.local_app")
    parser.add_argument("--static", default=None, help="演示页静态目录")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--host",
        default=LOCAL_HOST,
        help="监听地址，默认 127.0.0.1；workshop 演示机上设为 0.0.0.0，并用安全组限制来源 IP",
    )
    parser.add_argument("--stub-model", action="store_true", help="使用规则化模型桩，离线运行")
    parser.add_argument("--trace-file", default=None, help="trace 的 JSON Lines 文件")
    args = parser.parse_args(argv)
    import uvicorn

    app = build_local_app(
        stub_model=args.stub_model, static_dir=args.static, trace_path=args.trace_file
    )
    uvicorn.run(_timed(app), host=args.host, port=args.port)


def _timed(app: Starlette) -> Callable[[Scope, Receive, Send], Awaitable[None]]:
    """在日志里记录每次 /chat 的耗时（毫秒），便于排查“等待很久”的问题；不记录消息内容。"""
    import logging
    import time

    log = logging.getLogger("autocs.timing")
    logging.basicConfig(level=logging.INFO)

    async def close_after(message: Message, send: Send) -> None:
        # 每个响应后关闭连接，浏览器下一次请求一定新建连接。演示机经代理访问时，代理会悄悄
        # 丢弃空闲的长连接，浏览器复用这条死连接时请求根本到不了服务器，表现为“一直在等”。
        if message["type"] == "http.response.start":
            headers = [h for h in message.get("headers", []) if h[0].lower() != b"connection"]
            message = {**message, "headers": [*headers, (b"connection", b"close")]}
        await send(message)

    async def wrapped(scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await app(scope, receive, send)
            return
        if scope.get("path") != "/chat":
            await app(scope, receive, lambda message: close_after(message, send))
            return
        started = time.monotonic()
        status = {"code": 0}

        async def capture(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = int(message["status"])
            await close_after(message, send)

        try:
            await app(scope, receive, capture)
        finally:
            elapsed = int((time.monotonic() - started) * 1000)
            log.info("chat status=%s elapsed_ms=%s", status["code"], elapsed)

    return wrapped


if __name__ == "__main__":
    main()
