"""多轮追问的确定性应答（演示机开启，AUTOCS_FOLLOWUPS=on）。

问题：追问“那我该怎么办”“会不会很严重”“好的谢谢”不带新的症状，编排器会沿用上一轮的槽位，
把同一段分诊结论原样再说一遍；“大概多久能到”还可能被模型认成转人工而建单。
做法：本轮没有红线词、也没有新的症状或话题时，按追问的类型给出对应的回答，
风险等级和症状码沿用会话里上一轮的结论。外部车灯不亮单独处理，避免套用仪表故障灯的结论。
红线判定不受影响：红线词典命中的回合不会走到这里。
"""

from __future__ import annotations

from autocs_conversation.models import Session

THANKS_WORDS = ("谢谢", "感谢", "好的", "明白", "知道了", "收到", "了解了", "辛苦")
ETA_WORDS = ("多久", "多长时间", "什么时候到", "几点到", "多快", "要等多久", "啥时候到")
SEVERITY_WORDS = ("严重", "危险", "要紧", "有事吗", "有问题吗", "影响大")
NEXT_WORDS = ("怎么办", "怎么处理", "该怎么做", "下一步", "然后呢", "还是不行", "试过了",
              "没用", "不管用", "还能做什么")
STORE_WORDS = ("门店", "4S店", "4s店", "服务中心", "维修点", "去哪修", "在哪修")
EXTERIOR_LIGHTS = ("车灯", "大灯", "前灯", "尾灯", "转向灯", "雾灯", "刹车灯", "示宽灯",
                   "日行灯", "近光", "远光", "倒车灯")
LIGHT_FAULT_WORDS = ("不亮", "坏了", "灭了", "烧了")

FOLLOWUP_TEXT: dict[str, str] = {
    "followup_thanks": (
        "不客气。还有其他问题随时告诉我。如果车辆出现冒烟、刹车异常或红色警告灯，"
        "请先在安全位置靠边停车并打开双闪。"
    ),
    "followup_eta": (
        "救援和人工服务的到达时间以调度通知为准，调度会通过电话与您联系，请保持电话畅通。"
        "等待期间请留在安全的位置。"
    ),
    "followup_store": (
        "您车辆的归属服务中心可以在 App 的“我的车辆”里查看。需要的话，我可以为您转人工，"
        "由服务顾问帮您安排到店时间。"
    ),
    "followup_severity_RED": (
        "这属于高风险情况，请不要继续驾驶，在安全位置停车、打开双闪，人员撤离到护栏外。"
        "需要的话，告诉我您所在的区县，我为您登记道路救援。"
    ),
    "followup_severity_YELLOW": (
        "目前判断为黄色风险，需要尽快处理：一般可以低速谨慎行驶到就近门店，不建议长途或高速行驶。"
        "如果灯变成红色，或出现异响、冒烟、动力明显下降，请立即靠边停车。具体以专业检测为准。"
    ),
    "followup_severity_GREEN": "目前判断风险较低，可以正常用车，建议方便时到店检查。",
    "followup_next_no_start": (
        "如果按手册检查蓄电池和钥匙后仍无法启动，您可以："
        "1. 请人搭电（先接正极，负极接车身搭铁点）；"
        "2. 让我为您登记道路救援，请告诉我所在的区县；3. 转人工客服。"
    ),
    "followup_next_tire": (
        "请先在安全地点检查对应轮胎有没有扎钉或明显亏气，可以就近补气到推荐胎压。"
        "如果胎压很快又下降，请到店检查，或让我为您登记道路救援。"
    ),
    "followup_next_other": (
        "建议您尽快到就近门店检测。您可以：1. 转人工客服，由服务顾问帮您安排到店；"
        "2. 如果在路上出现异常，告诉我所在的区县，我为您登记道路救援。"
    ),
    "exterior_light": (
        "外部车灯（大灯、尾灯、转向灯等）不亮，多数是灯泡、保险丝或线路问题，一般不影响车辆行驶，"
        "但夜间和雨雾天会影响安全。建议尽快到店检修；如果是刹车灯不亮，请尽快处理，避免后车追尾。"
    ),
}


def _has_any(text: str, words: tuple[str, ...]) -> bool:
    return any(word in text for word in words)


def _next_route(symptom: str | None) -> str:
    code = symptom or ""
    if code.startswith("NO_START"):
        return "followup_next_no_start"
    if code.startswith("TPMS") or code.startswith("TIRE"):
        return "followup_next_tire"
    return "followup_next_other"


def classify_followup(message: str, session: Session) -> str | None:
    """返回追问路由；不是追问（或说了新的症状、救援、转人工等）时返回 None。"""
    text = message.strip()
    dashboard = "仪表" in text or "警告" in text or "图标" in text
    if not dashboard and _has_any(text, EXTERIOR_LIGHTS) and _has_any(text, LIGHT_FAULT_WORDS):
        return "exterior_light"
    from autocs_conversation.adapters.stub_model import rule_based_frame

    frame = rule_based_frame(text, "")
    if frame.intent not in ("triage", "chitchat"):
        return None  # 转人工、救援、预约、隐私、费用等仍走原来的处理
    if frame.topic not in (None, "other") or frame.lamp_color or frame.lamp_icon:
        return None  # 带了新的症状或灯况，按新问题分诊
    if _has_any(text, ETA_WORDS):
        return "followup_eta"
    if _has_any(text, STORE_WORDS):
        return "followup_store"
    has_context = session.last_symptom_code is not None or session.last_risk is not None
    if has_context and _has_any(text, SEVERITY_WORDS):
        return f"followup_severity_{session.last_risk or 'YELLOW'}"
    if has_context and _has_any(text, NEXT_WORDS):
        return _next_route(session.last_symptom_code)
    if len(text) <= 12 and _has_any(text, THANKS_WORDS):
        return "followup_thanks"
    return None
