"""Strands Agents 加 Bedrock 的模型适配器（FR1.4）。

实现：NFR5.2（Agent 不注册任何工具，只返回结构化输出）、NFR4.3（每回合新建 Agent，不复用对话
历史）、NFR2.2（temperature=0）、NFR7.6（模型超时 15 秒，不重试）、BR3.3（输出不符合 schema 时
抛出 SchemaInvalid）。strands 和 botocore 都延迟导入，离线测试不需要 Bedrock。
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any

from pydantic import ValidationError

from autocs_conversation.models import InferenceConfig, IntentFrame
from autocs_conversation.ports import PortUnavailable, SchemaInvalid

MODEL_TIMEOUT_SECONDS = 15

INTENT_PROMPT = (
    "你是汽车客服系统的意图识别器，只输出结构化结果。"
    "根据车主消息填写 intent、named_vehicle、lamp_color、lamp_icon、symptom_text、topic、"
    "no_start_branch、redline_suspected、has_location、steps_tried。"
    "拿不准是否涉及行车安全时，redline_suspected 填 true。"
    "has_location 只表示车主是否提供了位置，不要复述位置。不要回答问题，不要调用任何工具。"
)
REPLY_PROMPT = (
    "你是汽车品牌的在线客服，语气亲切、专业、简洁，像真人客服一样跟车主说话。"
    "把给定段落改写成自然的客服回复：开头保留风险等级原文（例如“黄色（需要尽快处理）”），"
    "再用口语说明原因和下一步。可以分行，但不要用 Markdown 标题。"
    "必须保留段落里的所有数字、时间、电压、胎压、风险等级（红色、黄色、绿色）和轮位；"
    "不得增加原文没有的判断（例如“可以开”“没问题”）、数字、电话、地址或事实；不得承诺到达时间；"
    "不得给出维修费用、保修判定或确诊结论；不得说“已为您登记”；只输出改写后的回复。"
)

AgentFactory = Callable[[str], Any]


def default_agent_factory(inference: InferenceConfig, region: str) -> AgentFactory:
    """返回按系统提示词新建 Agent 的函数；每次调用都新建模型客户端和 Agent。"""

    def build(system_prompt: str) -> Any:
        strands: Any = importlib.import_module("strands")
        models: Any = importlib.import_module("strands.models")
        botocore_config: Any = importlib.import_module("botocore.config")
        client_config = botocore_config.Config(
            read_timeout=MODEL_TIMEOUT_SECONDS,
            connect_timeout=MODEL_TIMEOUT_SECONDS,
            retries={"total_max_attempts": 1, "mode": "standard"},
        )
        model = models.BedrockModel(
            model_id=inference.model_id,
            temperature=inference.temperature,
            max_tokens=inference.max_tokens,
            region_name=region,
            boto_client_config=client_config,
        )
        return strands.Agent(
            model=model, tools=[], system_prompt=system_prompt, callback_handler=None
        )

    return build


class StrandsIntentModel:
    def __init__(self, agent_factory: AgentFactory) -> None:
        self._factory = agent_factory

    def interpret(self, masked_text: str, session_summary: str) -> IntentFrame:
        agent = self._factory(INTENT_PROMPT)
        prompt = f"会话摘要：{session_summary or '无'}\n车主消息：{masked_text}"
        try:
            frame = agent.structured_output(IntentFrame, prompt)
        except ValidationError as exc:
            raise SchemaInvalid("意图识别输出不符合 schema") from exc
        except Exception as exc:  # 记录类型名即可，不记录上游文本（NFR6.3）
            if type(exc).__name__ == "StructuredOutputException":
                raise SchemaInvalid("意图识别输出不符合 schema") from exc
            raise PortUnavailable(f"模型调用失败：{type(exc).__name__}") from exc
        if not isinstance(frame, IntentFrame):
            raise SchemaInvalid("意图识别输出不符合 schema")
        return frame


class StrandsReplyModel:
    def __init__(self, agent_factory: AgentFactory) -> None:
        self._factory = agent_factory

    def compose(self, draft: str) -> str:
        agent = self._factory(REPLY_PROMPT)
        try:
            text = str(agent(draft)).strip()
        except Exception as exc:
            raise PortUnavailable(f"模型调用失败：{type(exc).__name__}") from exc
        if not text:
            raise PortUnavailable("模型返回为空")
        return text
