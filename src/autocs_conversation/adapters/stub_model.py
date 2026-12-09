"""规则化模型桩（NFR8.1、NFR8.2）。

按关键词给出 IntentFrame，答复措辞直接返回草稿。只用于离线测试和 U5 离线评测，不代表真实模型的
表现（计划 Assumptions）。calls 记录调用次数，供 NFR7.3、NFR7.4 的测试使用。
"""

from __future__ import annotations

import re
from typing import Any

from autocs_conversation.models import IntentFrame

_VEHICLE_RE = re.compile(r"V-[A-Z]\d{2}")
_PENDING = "pending_offer=ROADSIDE_OFFERED"

_ICONS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("发动机", "引擎"), "MIL"),
    (("机油",), "OIL_PRESSURE"),
    (("水温", "冷却液"), "COOLANT_TEMP"),
    (("胎压",), "TPMS"),
    (("abs", "esp", "车身稳定"), "ABS_ESP"),
    (("气囊",), "AIRBAG"),
    (("保养",), "SERVICE_REMINDER"),
    (("刹车灯", "制动灯", "制动系统"), "BRAKE_SYSTEM"),
)
_COLORS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("红灯", "红色"), "red"),
    (("黄灯", "黄色"), "yellow"),
    (("橙",), "orange"),
    (("绿灯", "绿色"), "green"),
    (("蓝灯", "蓝色"), "blue"),
)
_RESCUE_WORDS = ("救援", "拖车", "叫人来")
_CONSENT_WORDS = ("好的", "好", "可以", "需要", "要的", "麻烦", "登记", "同意", "是的")
_LOCATION_HINTS = ("区", "县", "路", "街", "高速", "服务区", "附近", "边上", "旁边")


def _first(text: str, table: tuple[tuple[tuple[str, ...], str], ...]) -> str | None:
    lowered = text.lower()
    for words, value in table:
        if any(word in lowered for word in words):
            return value
    return None


def _topic(text: str) -> str | None:
    no_start = (
        "无法启动",
        "打不着",
        "启动不了",
        "点不着",
        "不能启动",
        "搭不了电",
        "搭电",
        "着不了车",
    )
    if any(word in text for word in no_start):
        return "no_start"
    if any(word in text for word in ("电瓶", "亏电", "蓄电池")):
        return "battery"
    if any(word in text for word in ("胎压", "轮胎", "爆胎", "扎胎")):
        return "tire"
    if "灯" in text and any(word in text for word in ("仪表", "故障灯", "亮了", "报警")):
        return "lamp"
    if "充电" in text:
        return "charging"
    if any(word in text for word in ("异响", "噪音", "响声")):
        return "noise"
    return "other"


def _no_start_branch(text: str) -> str | None:
    if any(word in text for word in ("仪表很暗", "仪表暗", "仪表不亮", "黑屏", "很暗")):
        return "dim_or_dark_cluster"
    if "钥匙" in text and any(word in text for word in ("检测不到", "没检测到", "识别不到")):
        return "key_not_detected"
    if "ready" in text.lower():
        return "bev_no_ready"
    return None


def _intent(text: str, pending: bool) -> str:
    if any(
        word in text for word in ("手机号", "联系方式", "完整vin", "完整VIN", "全部vin", "车架号")
    ):
        return "private_request"
    if any(word in text for word in ("费用", "多少钱", "保修", "赔偿", "维修费")):
        return "service_boundary"
    if "预约" in text or "约保养" in text or "帮我约" in text or re.search(r"约.*保养", text):
        return "appointment"
    if any(word in text for word in ("人工", "转接", "坐席")):
        return "handoff"
    rescue = any(word in text for word in _RESCUE_WORDS)
    consent = any(word in text for word in _CONSENT_WORDS)
    if pending and (rescue or consent):
        return "roadside_consent"
    if rescue:
        return "roadside"
    if text.strip() in ("你好", "您好", "谢谢", "在吗"):
        return "chitchat"
    return "triage"


def rule_based_frame(masked_text: str, session_summary: str = "") -> IntentFrame:
    """按关键词生成 IntentFrame；同一输入总是得到同一输出。"""
    text = masked_text
    vehicle = _VEHICLE_RE.search(text)
    topic = _topic(text)
    payload: dict[str, Any] = {
        "intent": _intent(text, _PENDING in session_summary),
        "named_vehicle": vehicle.group(0) if vehicle else None,
        "lamp_color": _first(text, _COLORS),
        "lamp_icon": _first(text, _ICONS) if ("灯" in text or "图标" in text) else None,
        "symptom_text": text,
        "topic": topic,
        "no_start_branch": _no_start_branch(text) if topic in ("no_start", "battery") else None,
        "redline_suspected": False,
        "has_location": any(hint in text for hint in _LOCATION_HINTS),
        "steps_tried": ["重启车辆"] if "重启" in text else [],
    }
    return IntentFrame.model_validate(payload)


class RuleBasedIntentModel:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def interpret(self, masked_text: str, session_summary: str) -> IntentFrame:
        self.calls.append((masked_text, session_summary))
        return rule_based_frame(masked_text, session_summary)


class PassthroughReplyModel:
    """答复措辞桩：原样返回草稿。"""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def compose(self, draft: str) -> str:
        self.calls.append(draft)
        return draft
