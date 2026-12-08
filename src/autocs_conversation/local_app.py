"""本地运行入口：python -m autocs_conversation.local_app [--static DIR] [--port 8000]。

实现：functional-spec.md“对外接口”。在一个进程内装配 U2 InProcessToolClient、U3 LocalRetriever、
模型（默认 Strands 加 Bedrock，--stub-model 时用规则化桩）和 /chat；只监听 127.0.0.1；
指定 --static 时挂载 U6 演示页。身份用请求头 X-Autocs-Actor 选择（auth.HeaderAuthenticator），
该方式只在本入口和测试中启用（BR1.1）。
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from pathlib import Path

from starlette.applications import Starlette
from starlette.routing import BaseRoute, Mount
from starlette.staticfiles import StaticFiles

from autocs_conversation.adapters.inprocess import (
    AllowAllGuardrail,
    InProcessTools,
    JsonlTraceSink,
    MemorySessionStore,
    MemoryTraceSink,
)
from autocs_conversation.adapters.stub_model import PassthroughReplyModel, RuleBasedIntentModel
from autocs_conversation.api import create_app
from autocs_conversation.auth import HeaderAuthenticator
from autocs_conversation.inference import load_inference
from autocs_conversation.orchestrator import ConversationOrchestrator
from autocs_conversation.ports import IntentModelPort, ReplyModelPort, TraceSink
from autocs_knowledge import LocalRetriever
from autocs_tools.fixture import load_fixture

LOCAL_HOST = "127.0.0.1"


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
    )
    extra: Sequence[BaseRoute] = ()
    if static_dir is not None:
        extra = (Mount("/", app=StaticFiles(directory=str(static_dir), html=True)),)
    return create_app(
        orchestrator,
        HeaderAuthenticator(load_fixture().actors),
        mode="inprocess",
        extra_routes=extra,
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="autocs_conversation.local_app")
    parser.add_argument("--static", default=None, help="演示页静态目录")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--stub-model", action="store_true", help="使用规则化模型桩，离线运行")
    parser.add_argument("--trace-file", default=None, help="trace 的 JSON Lines 文件")
    args = parser.parse_args(argv)
    import uvicorn

    app = build_local_app(
        stub_model=args.stub_model, static_dir=args.static, trace_path=args.trace_file
    )
    uvicorn.run(app, host=LOCAL_HOST, port=args.port)


if __name__ == "__main__":
    main()
