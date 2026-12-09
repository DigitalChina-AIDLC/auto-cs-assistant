"""Bedrock Converse 适配器与测试桩接口（ADR-006、NFR2.3、NFR2.7、NFR7.4、NFR7.10）。

模型只做两件事：在封闭枚举中抽取字段，以及基于条款与已定事实生成分诊回复。
模型只接收脱敏后的文本（NFR3.4）；任何失败都不让回合报错。
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections.abc import Callable
from typing import Any, Protocol

from pydantic import BaseModel

from .models import Intent, ResultCode, RuleSet

logger = logging.getLogger(__name__)

TURN_BUDGET_S = 8.0
MODEL_TIMEOUT_CAP_S = 6.0
SAFETY_MARGIN_S = 0.5
MIN_CALL_S = 1.0
CONNECT_TIMEOUT_S = 2
LAMP_COLORS = ("red", "yellow", "green")


def call_timeout(elapsed_s: float) -> float | None:
    """单次模型调用的超时：min(6 秒, 8 秒预算 − 已用时间 − 0.5 秒)；不足 1 秒返回 None（跳过调用）。"""
    remaining = TURN_BUDGET_S - elapsed_s - SAFETY_MARGIN_S
    timeout = min(MODEL_TIMEOUT_CAP_S, remaining)
    return None if timeout < MIN_CALL_S else round(timeout, 3)


class Extraction(BaseModel):
    """抽取结果；任何字段不在枚举内都视为未知（None）。"""

    intent: Intent | None = None
    lamp_color: str | None = None
    lamp_icon: str | None = None
    symptom_code: str | None = None
    red_flag: bool = False
    result_code: ResultCode = ResultCode.OK


class ComposeRequest(BaseModel):
    facts: dict[str, Any]
    clauses: list[dict[str, str]]
    draft: str


class ComposeResult(BaseModel):
    text: str | None = None
    result_code: ResultCode = ResultCode.OK


class ModelAdapter(Protocol):
    model_id: str

    def extract(self, redacted_text: str, timeout_s: float) -> Extraction: ...

    def compose(self, request: ComposeRequest, timeout_s: float) -> ComposeResult: ...


def sanitize_extraction(data: Any, rules: RuleSet) -> Extraction:
    """只保留封闭枚举内的取值（NFR1.4）。"""
    if not isinstance(data, dict):
        return Extraction(result_code=ResultCode.MODEL_PARSE_ERROR)
    intents = {item.value for item in Intent}
    codes = {code for group in rules.symptom_risk.values() for code in group}
    intent = data.get("intent")
    color = data.get("lamp_color")
    icon = data.get("lamp_icon")
    symptom = data.get("symptom_code")
    return Extraction(
        intent=Intent(intent) if intent in intents else None,
        lamp_color=color if color in LAMP_COLORS else None,
        lamp_icon=icon if icon in rules.lamps else None,
        symptom_code=symptom if symptom in codes else None,
        red_flag=data.get("red_flag") is True,
    )


def _extract_prompt(rules: RuleSet) -> str:
    codes = [code for group in rules.symptom_risk.values() for code in group]
    return (
        "你是汽车客服系统的信息抽取器。只输出一个 JSON 对象，不要输出其他文字。字段：\n"
        '- "intent"：inquiry、handoff（明确要求转人工）、roadside（明确要求救援）、other 之一，或 null；\n'
        '- "lamp_color"：red、yellow、green 之一，或 null（没提到灯或颜色不明）；\n'
        f'- "lamp_icon"：{", ".join(sorted(rules.lamps))} 之一，或 null；\n'
        f'- "symptom_code"：{", ".join(codes)} 之一，或 null（没有故障描述）；\n'
        '- "red_flag"：描述涉及冒烟起火、刹车失灵、转向失效、事故受伤等安全红线时为 true，否则 false。\n'
        "不确定时填 null，不要猜测。"
    )


COMPOSE_PROMPT = (
    "你是汽车售后智能客服。请根据给定的条款和已确定的事实，写一段给车主的中文回复（不超过 200 字）。"
    "要求：先回答现在还能不能开并说明风险等级；说明可能原因时写“初步判断”；引用车况时写明车况抓取时刻（facts 中的"
    " fetched_hm），不要写查询时刻；不给出维修费用、保修结论或到达时间；没有工单号时不说“已为您登记”；"
    "风险等级为 RED 时不得建议继续行驶。只输出回复正文。"
)


def _first_json_object(text: str) -> Any:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no json object")
    return json.loads(match.group(0))


def _response_text(response: dict) -> str:
    content = response["output"]["message"]["content"]
    return "".join(part.get("text", "") for part in content)


def _default_client_factory(region: str) -> Callable[[float], Any]:
    def factory(read_timeout: float) -> Any:
        import boto3
        from botocore.config import Config

        config = Config(
            connect_timeout=CONNECT_TIMEOUT_S,
            read_timeout=read_timeout,
            retries={"max_attempts": 1, "mode": "standard"},
        )
        return boto3.client("bedrock-runtime", region_name=region, config=config)

    return factory


def _error_code(exc: Exception) -> ResultCode:
    from botocore.exceptions import ConnectTimeoutError, ReadTimeoutError

    if isinstance(exc, ReadTimeoutError | ConnectTimeoutError | TimeoutError):
        return ResultCode.MODEL_TIMEOUT
    return ResultCode.MODEL_ERROR


class BedrockModelAdapter:
    """boto3 Converse 调用；temperature 0，关闭自动重试，按超时值缓存客户端。"""

    def __init__(
        self,
        rules: RuleSet,
        *,
        region: str,
        model_id: str,
        guardrail_id: str | None = None,
        guardrail_version: str | None = None,
        client_factory: Callable[[float], Any] | None = None,
    ) -> None:
        self._rules = rules
        self.model_id = model_id
        self._guardrail = (
            {"guardrailIdentifier": guardrail_id, "guardrailVersion": guardrail_version or "DRAFT"}
            if guardrail_id
            else None
        )
        self._factory = client_factory or _default_client_factory(region)
        self._clients: dict[float, Any] = {}
        self._lock = threading.Lock()
        self._extract_prompt = _extract_prompt(rules)

    def _client(self, timeout_s: float) -> Any:
        key = round(timeout_s, 1)
        with self._lock:
            if key not in self._clients:
                self._clients[key] = self._factory(key)
            return self._clients[key]

    def _converse(self, system: str, user_text: str, timeout_s: float, max_tokens: int) -> str:
        request: dict[str, Any] = {
            "modelId": self.model_id,
            "system": [{"text": system}],
            "messages": [{"role": "user", "content": [{"text": user_text}]}],
            "inferenceConfig": {"temperature": 0, "maxTokens": max_tokens},
        }
        if self._guardrail:
            request["guardrailConfig"] = self._guardrail
        response = self._client(timeout_s).converse(**request)
        return _response_text(response)

    def extract(self, redacted_text: str, timeout_s: float) -> Extraction:
        try:
            text = self._converse(self._extract_prompt, redacted_text, timeout_s, 200)
        except Exception as exc:  # 边界：任何模型错误都降级为未知
            code = _error_code(exc)
            logger.warning("model extract failed: %s", code.value)
            return Extraction(result_code=code)
        try:
            return sanitize_extraction(_first_json_object(text), self._rules)
        except (ValueError, json.JSONDecodeError):
            logger.warning("model extract failed: %s", ResultCode.MODEL_PARSE_ERROR.value)
            return Extraction(result_code=ResultCode.MODEL_PARSE_ERROR)

    def compose(self, request: ComposeRequest, timeout_s: float) -> ComposeResult:
        payload = json.dumps(
            {"facts": request.facts, "clauses": request.clauses, "draft": request.draft},
            ensure_ascii=False,
        )
        try:
            text = self._converse(COMPOSE_PROMPT, payload, timeout_s, 400).strip()
        except Exception as exc:  # 边界：任何模型错误都回退固定模板
            code = _error_code(exc)
            logger.warning("model compose failed: %s", code.value)
            return ComposeResult(result_code=code)
        if not text:
            return ComposeResult(result_code=ResultCode.MODEL_PARSE_ERROR)
        return ComposeResult(text=text)
