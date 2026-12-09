"""ReplyComposer：答复组织、措辞改写和禁用短语检查。

实现：
- BR2.4 与 NFR1.3、NFR7.4：红线回合直接输出 TRI-01 固定话术（含救援询问），不调用模型。
  U1 红线词典只含匹配词，没有固定话术文本，所以话术常量写在这里，并由测试对照 U3 的 TRI-01 条款。
- BR2.5 与 NFR1.5：本回合 RED 或会话 last_risk=RED 时，答复含 FORBIDDEN_RED_PHRASES 任一短语就
  替换为模板，result_code 记 RED_PHRASE_BLOCKED。
- BR4.5：答复写快照抓取时刻，不写查询时刻；历史数据标明“历史”。
- BR5.4：只有拿到工单回执才说“已为您登记”；不承诺到达时间。
- BR6.1：分诊答复按 CSR-01 顺序（风险等级、初步判断及依据、下一步），指导类结尾附免责提示；
  只有“下一步”段落交给模型改写。
- BR6.3：最后统一经过 mask_text。BR7.2：同类问题 90 天内出现过时补充到店检测建议。
- NFR2.4：模型不可用时使用模板，不改写。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from autocs_conversation.followup import FOLLOWUP_TEXT
from autocs_conversation.models import ResultPayload
from autocs_conversation.ports import PortUnavailable, ReplyModelPort
from autocs_rules import FORBIDDEN_RED_PHRASES, mask_text

RED_SCRIPT = (
    "您描述的情况可能涉及行车安全。请立即在安全位置靠边停车、打开双闪、人员撤离到护栏外，"
    "不要继续驾驶。如有人员受伤或起火，请立即拨打 120 / 119。需要我为您登记道路救援吗？"
)
DISCLAIMER = "以上为初步排查建议，具体请以专业检测为准。"
REPEAT_HINT = "近期出现过同类问题，建议到店检测。"
RED_PHRASE_BLOCKED = "RED_PHRASE_BLOCKED"
NOT_ACCESSIBLE_TEXT = "未找到可访问的车辆。请确认选择的是您名下的车辆，或转人工处理。"
MAX_REWRITE_CHARS = 400

TRIAGE_ROUTES = frozenset(
    {
        "lamp_triage",
        "no_start_triage",
        "tire_triage",
        "triage_generic",
        "telemetry_cache",
        "telemetry_stale",
        "telemetry_rate_limited",
        "telemetry_timeout",
        "consent_required",
    }
)

_SAFETY_PREFIX_ROUTES = frozenset(
    {"roadside_location_required", "vehicle_required", "upstream_unavailable"}
)
_SYMPTOM_TEXT = {
    "NO_START_LOW_12V": "12V 蓄电池电量可能不足，导致无法启动",
    "NO_START_KEY_NOT_DETECTED": "车辆可能没有检测到钥匙",
    "NO_READY_BEV": "车辆可能无法进入 READY 状态",
    "MIL_YELLOW": "发动机故障灯（黄色）亮起，提示发动机或排放系统相关故障",
    "ABS_ESP_YELLOW": "ABS 或车身稳定系统故障灯（黄色）亮起",
    "AIRBAG_YELLOW": "安全气囊故障灯（黄色）亮起",
    "TPMS_LOW": "有轮胎胎压偏低",
    "CHARGING_FAILURE": "充电功能可能异常",
    "MAINTENANCE_REMINDER": "保养提醒灯亮起",
    "INFO_LAMP": "提示类指示灯亮起",
}
_RISK_TEXT = {
    "RED": "红色（高风险）",
    "YELLOW": "黄色（需要尽快处理）",
    "GREEN": "绿色（风险较低）",
}
_WHEEL_TEXT = {"FL": "左前", "FR": "右前", "RL": "左后", "RR": "右后"}
_QUEUE_TEXT = {
    "service_desk": "服务台",
    "roadside_priority": "优先救援队列",
    "roadside_standard": "普通救援队列",
}
_STATIC_TEXT = {
    "vehicle_required": "请先在 App 中选择车辆，或告诉我是哪一辆车。",
    "lamp_detail_required": "请告诉我仪表上亮的是什么颜色、什么图标的灯，也可以上传仪表照片。",
    "roadside_location_required": (
        "登记道路救援需要您所在的区县级位置，请告诉我所在的区县，例如“上海市浦东新区”。"
    ),
    "not_accessible": NOT_ACCESSIBLE_TEXT,
    "private_fields": (
        "出于隐私保护，我无法提供完整 VIN 或手机号，VIN 只显示后 4 位。"
        "如需核验，请通过已授权的人工渠道办理。"
    ),
    "service_boundary": (
        "维修费用、保修判定和赔偿无法在线给出结论。建议您到店检测，需要时可联系服务顾问预约。"
    ),
    "role_denied": "预约需要车主在 App 内确认，或转交服务顾问办理，坐席无法代为预约。",
    "appointment_unavailable": "预约功能本期暂未开放，建议您到店检测，或转人工处理。",
    "upstream_unavailable": "系统暂时无法完成处理，请稍后重试，或转人工处理。",
    "chitchat": "您好，我是汽车客服助手，可以排查故障、转人工或登记道路救援，请描述您遇到的问题。",
    **FOLLOWUP_TEXT,
}


@dataclass(frozen=True)
class ReplyContext:
    """ReplyComposer 的输入；字段由编排器按本回合结果填写。"""

    route: str
    payload: ResultPayload
    red_context: bool = False
    safety_prefix: bool = False
    repeat_hint: bool = False
    topic: str | None = None
    text: str | None = None  # 编排器已生成的答复正文（例如门店列表），优先使用


@dataclass(frozen=True)
class ComposedReply:
    text: str
    code: str | None = None
    model_used: bool = False


class ReplyComposer:
    def __init__(self, model: ReplyModelPort | None = None, *, full_polish: bool = False) -> None:
        self._model = model
        # full_polish：非红线回合由模型改写整段答复（不只是“下一步”一句），
        # 改写结果必须保留原文的全部数字、风险等级，且不新增数字，否则用原文。
        self._full_polish = full_polish

    def compose(self, ctx: ReplyContext) -> ComposedReply:
        if ctx.route == "redline":
            return ComposedReply(mask_text(RED_SCRIPT))
        text, model_used = self._draft(ctx)
        if ctx.repeat_hint and ctx.route in TRIAGE_ROUTES:
            text = f"{text}{REPEAT_HINT}"
        code: str | None = None
        if ctx.red_context and _has_forbidden(text):
            text, code = self._template(ctx), RED_PHRASE_BLOCKED
            model_used = False
        return ComposedReply(mask_text(text), code, model_used)

    def _draft(self, ctx: ReplyContext) -> tuple[str, bool]:
        if ctx.text is not None:
            return ctx.text, False
        if self._full_polish and not ctx.red_context and self._model is not None:
            polished = self._full_polish_draft(ctx)
            if polished is not None:
                return polished
        if ctx.route == "roadside_offer":
            return "需要我为您登记道路救援吗？如需要，请告诉我您所在的区县。", False
        if ctx.route in _STATIC_TEXT:
            text = _STATIC_TEXT[ctx.route]
            if ctx.safety_prefix and ctx.route in _SAFETY_PREFIX_ROUTES:
                text = f"{RED_SCRIPT}{text}"  # 红线回合建单未成功时，安全提示仍要先给出
            return text, False
        if ctx.payload.case_id is not None:
            return self._receipt_text(ctx), False
        if ctx.route in TRIAGE_ROUTES:
            return self._triage_text(ctx)
        return _STATIC_TEXT["upstream_unavailable"], False

    def _template(self, ctx: ReplyContext) -> str:
        """禁用短语被替换后使用的模板：只含固定话术和救援询问，或工单回执说明（BR2.5）。"""
        if ctx.payload.case_id is not None:
            return self._receipt_text(ctx)
        return RED_SCRIPT

    @staticmethod
    def _receipt_text(ctx: ReplyContext) -> str:
        payload = ctx.payload
        queue = _QUEUE_TEXT.get(payload.queue or "", "服务台")
        is_handoff = payload.queue == "service_desk"
        kind = "人工服务" if is_handoff else "道路救援"
        if payload.reused:
            return (
                f"您已有一张{kind}工单（{payload.case_id}）正在处理中，"
                "无需重复登记，请保持电话畅通。"
            )
        text = (
            f"已为您登记{kind}（工单 {payload.case_id}，{queue}）。"
            "调度会尽快联系您，请保持电话畅通。"
        )
        if not is_handoff:
            text += "登记不代表救援已到达，具体时间以调度通知为准。"
            if payload.risk_level == "RED":
                text += "救援到达前请留在安全位置并保持双闪开启。"
        return text

    def _full_polish_draft(self, ctx: ReplyContext) -> tuple[str, bool] | None:
        if ctx.route in TRIAGE_ROUTES and ctx.payload.case_id is None:
            draft = f"{self._head(ctx)}下一步：{self._next_step(ctx)}"
            suffix = DISCLAIMER
        elif ctx.route.startswith("followup_") and ctx.route != "followup_thanks":
            draft, suffix = _STATIC_TEXT[ctx.route], ""
        else:
            return None
        assert self._model is not None
        try:
            rewritten = self._model.compose(draft).strip()
        except PortUnavailable:
            rewritten = ""
        if _keeps_facts(draft, rewritten):
            return f"{rewritten}{suffix}", True
        return f"{draft}{suffix}", False

    def _triage_text(self, ctx: ReplyContext) -> tuple[str, bool]:
        payload = ctx.payload
        head = self._head(ctx)
        step = self._next_step(ctx)
        used = False
        if self._model is not None:
            try:
                rewritten = self._model.compose(step).strip()
            except PortUnavailable:
                rewritten = ""
            if _acceptable(rewritten, has_receipt=payload.case_id is not None):
                step, used = rewritten, True
        return f"{head}下一步：{step}{DISCLAIMER}", used

    @staticmethod
    def _head(ctx: ReplyContext) -> str:
        payload = ctx.payload
        parts = [f"风险等级：{_RISK_TEXT.get(payload.risk_level or '', '暂未判定')}。"]
        if payload.reason == "CONSENT_REQUIRED":
            parts.append("读取车况需要您授权，您可以在 App 中开启授权；目前先按手册给出初步建议。")
        symptom = _SYMPTOM_TEXT.get(payload.symptom_code or "")
        basis = ReplyComposer._basis(payload)
        if symptom is not None:
            suffix = f"（依据：{basis}）" if basis else ""
            parts.append(f"初步判断：{symptom}{suffix}。")
        elif basis:
            parts.append(f"车况情况：{basis}。")
        else:
            parts.append("初步判断：目前信息不足，暂时无法判断具体原因。")
        if payload.low_tire is not None:
            parts.append(f"{_WHEEL_TEXT[payload.low_tire]}轮胎压偏低。")
        if payload.reason == "STALE":
            parts.append("当前只有历史数据，可能已不准确，您可以稍后重试或转人工。")
        elif payload.reason in ("RATE_LIMITED", "TIMEOUT"):
            parts.append("暂时查不到实时车况，您可以稍后重试或转人工。")
        return "".join(parts)

    @staticmethod
    def _basis(payload: ResultPayload) -> str:
        if payload.source in (None, "none") or payload.fetched_at is None:
            return ""
        label = {"live": "实时", "cache": "缓存", "historical": "历史"}[payload.source]
        stamp = payload.fetched_at.strftime("%Y-%m-%d %H:%M")
        volt = "" if payload.battery_12v_v is None else f"，12V 电压 {payload.battery_12v_v:.1f}V"
        return f"车况抓取时刻 {stamp}（{label}）{volt}"

    @staticmethod
    def _next_step(ctx: ReplyContext) -> str:
        action = ctx.payload.next_action
        if action == "APPOINTMENT_OFFERED":
            return "建议您尽快到店检测，需要时可联系服务顾问预约。"
        if action == "HANDOFF_OFFERED":
            return "我可以为您转接人工继续处理。"
        if action == "SELF_HELP_OFFERED":
            if ctx.topic == "tire" or ctx.payload.symptom_code == "TPMS_LOW":
                return "请尽快检查并补充胎压，并前往就近门店检测。"
            return "请按手册先检查蓄电池和钥匙状态；仍无法解决时，我可以为您转人工或登记道路救援。"
        return "如有其他症状，请继续描述，我会继续协助您。"


def _has_forbidden(text: str) -> bool:
    return any(phrase in text for phrase in FORBIDDEN_RED_PHRASES)


_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_RISK_WORDS = ("红色", "黄色", "绿色", "暂未判定")


def _numbers(text: str) -> set[float]:
    """按数值比较（“08:28”写成“8点28分”也算保留）。"""
    return {float(n) for n in _NUMBER_RE.findall(text)}


def _keeps_facts(draft: str, rewritten: str) -> bool:
    """改写不能丢数字、不能新增数字、不能改风险等级、不能加禁用短语或“已登记”。"""
    if not rewritten or len(rewritten) > max(MAX_REWRITE_CHARS, len(draft) * 2):
        return False
    if _numbers(draft) != _numbers(rewritten):
        return False
    for word in _RISK_WORDS:
        if (word in draft) != (word in rewritten):
            return False
    if _has_forbidden(rewritten) or ("已为您登记" in rewritten and "已为您登记" not in draft):
        return False
    # 不允许改写时凭空加上安抚性的结论
    for claim in _NEW_CLAIMS:
        if claim in rewritten and claim not in draft:
            return False
    return True


_NEW_CLAIMS = ("可以开", "能开", "没问题", "不影响", "放心", "不严重", "没事", "安全的")


def _acceptable(text: str, *, has_receipt: bool) -> bool:
    if not text or len(text) > MAX_REWRITE_CHARS:
        return False
    return has_receipt or "已为您登记" not in text
