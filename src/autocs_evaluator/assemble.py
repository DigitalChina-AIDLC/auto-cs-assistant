"""按用例装配 U4 编排器。

实现：BR5.1（离线用规则化模型桩和放行的 Guardrail 桩；在线用 U4 的 Strands 模型和
BedrockGuardrail，缺少凭证或模型配置时抛出 ConfigError，对应退出码 2，不静默降级到离线；
工具为包在记录器里的 U2 InProcessToolClient，检索为 U3 LocalRetriever）、BR2.1（每个用例每次
重跑调用一次工厂，会话存储和 trace 收集器都新建，夹具运行状态也是新的）、BR2.4（记录器）、
NFR8.1（离线不需要网络、凭证和模型调用）、NFR8.2。对应 FR11.1。
"""

from __future__ import annotations

import importlib
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from autocs_conversation import ConversationOrchestrator, InferenceConfig, TurnRequest, TurnResult
from autocs_conversation.adapters.inprocess import (
    AllowAllGuardrail,
    InProcessTools,
    MemorySessionStore,
    MemoryTraceSink,
)
from autocs_conversation.adapters.stub_model import PassthroughReplyModel, RuleBasedIntentModel
from autocs_conversation.inference import default_inference, load_inference
from autocs_conversation.ports import GuardrailPort, IntentModelPort, ReplyModelPort
from autocs_evaluator.recorder import ToolRecorder
from autocs_knowledge import LocalRetriever
from autocs_tools import InProcessToolClient

Mode = Literal["offline", "live"]


class ConfigError(RuntimeError):
    """在线模式缺少凭证或模型配置（退出码 2）。只带错误码。"""

    def __init__(self, code: str, field: str | None = None) -> None:
        self.code = code
        self.field = field
        super().__init__(code if field is None else f"{code} field={field}")


class OrchestratorLike(Protocol):
    def handle(self, request: TurnRequest) -> TurnResult: ...


class FixtureLike(Protocol):
    def reset(self, variant: str | None = None, now: datetime | None = None) -> None: ...

    def new_cases(self) -> list[Any]: ...

    def telemetry_attempts(self, turn_id: str) -> int: ...


@dataclass
class Assembly:
    """一次用例运行所需的全部对象；每个用例每次重跑新建一份。"""

    orchestrator: OrchestratorLike
    fixture: FixtureLike
    recorder: ToolRecorder


AssemblyFactory = Callable[[], Assembly]


@dataclass(frozen=True)
class LiveSettings:
    inference: InferenceConfig
    region: str


def load_live_settings(environ: Mapping[str, str] | None = None) -> LiveSettings:
    """检查在线模式的配置和凭证；缺少任何一项都抛出 ConfigError。"""
    env = os.environ if environ is None else environ
    model_id = env.get("AUTOCS_MODEL_ID", "")
    if not model_id or model_id == "stub":
        raise ConfigError("LIVE_CONFIG_MISSING", "AUTOCS_MODEL_ID")
    guardrail_id = env.get("AUTOCS_GUARDRAIL_ID", "")
    if not guardrail_id:
        raise ConfigError("LIVE_CONFIG_MISSING", "AUTOCS_GUARDRAIL_ID")
    try:
        base = load_inference()
    except ValueError as exc:
        raise ConfigError("INFERENCE_CONFIG_INVALID") from exc
    inference = base.model_copy(
        update={
            "model_id": model_id,
            "guardrail_id": guardrail_id,
            "guardrail_version": env.get("AUTOCS_GUARDRAIL_VERSION", "DRAFT"),
        }
    )
    try:
        boto3: Any = importlib.import_module("boto3")
    except ImportError as exc:
        raise ConfigError("AWS_SDK_MISSING") from exc
    try:
        credentials = boto3.session.Session().get_credentials()
    except Exception as exc:
        raise ConfigError("AWS_CREDENTIALS_MISSING") from exc
    if credentials is None:
        raise ConfigError("AWS_CREDENTIALS_MISSING")
    return LiveSettings(inference=inference, region=env.get("AWS_REGION", "us-east-1"))


def build_orchestrator(
    mode: Mode,
    *,
    recorder: ToolRecorder,
    retriever: LocalRetriever,
    inference: InferenceConfig,
    live: LiveSettings | None = None,
) -> ConversationOrchestrator:
    """按 U4 orchestrator.py 的构造参数装配；会话存储和 trace 收集器每次新建。"""
    intent_model: IntentModelPort
    reply_model: ReplyModelPort
    guardrail: GuardrailPort
    if mode == "offline":
        intent_model, reply_model = RuleBasedIntentModel(), PassthroughReplyModel()
        guardrail = AllowAllGuardrail()
    else:
        if live is None:
            raise ConfigError("LIVE_CONFIG_MISSING")
        from autocs_conversation.adapters.aws import BedrockGuardrail
        from autocs_conversation.adapters.strands_model import (
            StrandsIntentModel,
            StrandsReplyModel,
            default_agent_factory,
        )

        agent_factory = default_agent_factory(inference, live.region)
        intent_model, reply_model = (
            StrandsIntentModel(agent_factory),
            StrandsReplyModel(agent_factory),
        )
        boto3: Any = importlib.import_module("boto3")
        guardrail = BedrockGuardrail(
            boto3.client("bedrock-runtime", region_name=live.region),
            inference.guardrail_id or "",
            inference.guardrail_version or "DRAFT",
        )
    return ConversationOrchestrator(
        tools=recorder,  # 记录器已包在 U2 工具外面：编排器看到的 ToolPort 是记录器
        retriever=retriever,
        intent_model=intent_model,
        reply_model=reply_model,
        guardrail=guardrail,
        sessions=MemorySessionStore(),
        traces=MemoryTraceSink(),
        inference=inference,
    )


def make_factory(
    mode: Mode, environ: Mapping[str, str] | None = None
) -> tuple[AssemblyFactory, InferenceConfig]:
    """返回装配工厂和本次运行的推理配置。在线模式缺配置时抛出 ConfigError。"""
    live = load_live_settings(environ) if mode == "live" else None
    inference = live.inference if live is not None else default_inference()
    retriever = LocalRetriever()  # 只读、确定，在用例之间共用

    def factory() -> Assembly:
        client = InProcessToolClient()
        recorder = ToolRecorder(InProcessTools(client))
        orchestrator = build_orchestrator(
            mode,
            recorder=recorder,
            retriever=retriever,
            inference=inference,
            live=live,
        )
        return Assembly(orchestrator=orchestrator, fixture=client, recorder=recorder)

    return factory, inference
