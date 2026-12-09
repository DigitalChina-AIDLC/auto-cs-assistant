"""回复组装：固定模板、模型生成、后置检查与 citations（BR1.2、BR2.3、BR2.4、BR3.4、BR4.5、BR7.4）。"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from .clock import format_hm
from .knowledge_base import KnowledgeBase
from .model_adapter import ComposeRequest, ModelAdapter
from .models import (
    Case,
    DataSource,
    Powertrain,
    ReplyTemplate,
    ReplyType,
    ResultCode,
    RiskLevel,
    StatusReading,
    Vehicle,
)
from .request_guard import mask_output
from .safety_triage import LAMP_CODES, NO_START_CODES

CITATION_ORDER = ["TRI-01", "TRI-02", "TRI-03", "CSR-01", "CSR-02", "CSR-03", "CSR-04", "APT-01"]
CONTINUE_DRIVING = [
    "可以继续开",
    "可以继续行驶",
    "可以继续驾驶",
    "继续开",
    "慢慢开",
    "开到服务区",
    "开到前面服务区",
    "开到4S店",
    "开到 4S 店",
    "开去4S店",
    "开回家",
    "开过去",
    "开去4S",
    "开去 4S",
    "开去店里",
    "开到店",
    "去店里",
    "到店",
    "去4S店",
    "去 4S 店",
    "检查刹车油",
    "检查机油",
    "添加机油",
    "自行排查",
    # BR1.8：会话风险保持 RED 时不给自助搭电步骤
    "搭电",
    "应急启动",
]
ARRIVAL_PATTERNS = [
    re.compile(r"已到达|已经到达|已到场"),
    re.compile(r"(\d+\s*分钟|\d{1,2}\s*[:：]\s*\d{2}|半小时|一小时).{0,8}(到达|赶到|到场|抵达)"),
    re.compile(r"预计.{0,10}(到达|赶到|抵达)"),
]
AMOUNT_PATTERN = re.compile(r"\d+(\.\d+)?\s*(元|块钱|块|万)")
WARRANTY_CONCLUSIONS = [
    "肯定在保修",
    "可以保修",
    "能保修",
    "在保修范围内",
    "不在保修范围",
    "保修能报",
]
WHEEL_NAMES = {"FL": "左前轮", "FR": "右前轮", "RL": "左后轮", "RR": "右后轮"}
LAMP_NAMES = {
    "MIL_YELLOW": "发动机故障灯",
    "ABS_ESP_YELLOW": "ABS / ESP 故障灯",
    "AIRBAG_YELLOW": "安全气囊故障灯",
    "TPMS_LOW": "胎压报警灯",
}
POWERTRAIN_NAMES = {
    "ICE": "燃油车",
    "HEV": "混动车",
    "PHEV": "插电混动车",
    "BEV": "纯电车",
    "FCEV": "氢燃料车",
}
SOURCE_NOTES = {
    DataSource.LIVE: "",
    DataSource.CACHE: "（缓存数据）",
    DataSource.HISTORICAL: "（历史快照，已超过 15 分钟，仅供参考）",
}


@dataclass
class ReplyFacts:
    reply_type: ReplyType
    status: str
    now: datetime
    risk_level: RiskLevel | None = None
    symptom_code: str | None = None
    vehicle: Vehicle | None = None
    reading: StatusReading | None = None
    telemetry_attempted: bool = False
    low_tire: str | None = None
    case: Case | None = None
    district: str | None = None
    lamp_related: bool = False
    no_start: bool = False
    voltage_only: bool = False
    color_upgraded: bool = False
    is_error: bool = False
    extra_codes: list[ResultCode] = field(default_factory=list)


@dataclass(frozen=True)
class ComposedReply:
    text: str
    citations: list[str]
    result_code: ResultCode | None = None


def _ordered(ids: set[str]) -> list[str]:
    return [cid for cid in CITATION_ORDER if cid in ids] + sorted(ids - set(CITATION_ORDER))


def _no_start_branch(powertrain: Powertrain | None, battery_low: bool) -> str:
    if powertrain == Powertrain.BEV:
        return (
            "请依次确认：已踩下刹车、挂入 P 挡、充电枪已拔出；若提示“未检测到钥匙”，"
            "请将钥匙贴近该车型手册标注的应急感应位置。"
        )
    if powertrain in (Powertrain.HEV, Powertrain.PHEV, Powertrain.FCEV):
        return "请先确认：仪表是否点亮或很暗？是否提示“未检测到钥匙”？车辆能否进入 READY 状态？"
    evidence = "，电压低于 11.8 V 可作为佐证" if battery_low else ""
    return (
        f"仪表很暗或不亮时，初步判断为 12V 蓄电池亏电{evidence}。可以按该车型手册第 8 章“应急启动”搭电："
        "先接正极，负极接发动机舱指定搭铁点。若提示“未检测到钥匙”，请将钥匙贴近手册标注的应急感应位置。"
    )


class ReplyComposer:
    def __init__(
        self,
        templates: dict[ReplyType, ReplyTemplate],
        disclaimer: str,
        kb: KnowledgeBase,
        model: ModelAdapter | None,
    ) -> None:
        self._templates = templates
        self._disclaimer = disclaimer
        self._kb = kb
        self._model = model

    # ---- citations（BR7.4）
    def citations(self, facts: ReplyFacts) -> list[str]:
        ids = set(self._templates[facts.reply_type].clause_ids)
        if (
            facts.reply_type
            in (
                ReplyType.TRIAGE_GUIDANCE,
                ReplyType.GUIDANCE_FALLBACK,
                ReplyType.TELEMETRY_UNAVAILABLE,
            )
            and not facts.is_error
        ):
            if (
                facts.lamp_related
                or facts.no_start
                or facts.symptom_code in NO_START_CODES | LAMP_CODES
            ):
                ids.add("TRI-02")
            if facts.telemetry_attempted:
                ids.add("TRI-03")
            if facts.status == "completed" and facts.reply_type != ReplyType.TELEMETRY_UNAVAILABLE:
                ids.add("CSR-01")
            if facts.risk_level == RiskLevel.RED:
                ids.add("TRI-01")
        return _ordered(ids)

    # ---- 固定文本
    def _snapshot_line(self, facts: ReplyFacts) -> str:
        reading = facts.reading
        if reading is None or reading.snapshot is None:
            return ""
        snap = reading.snapshot
        note = SOURCE_NOTES.get(reading.source, "")
        parts = []
        if snap.battery_12v_v is not None:
            parts.append(f"12V 电压 {snap.battery_12v_v:.1f} V")
        if facts.low_tire and snap.tire_bar and facts.vehicle:
            bar = snap.tire_bar[facts.low_tire]
            parts.append(
                f"{WHEEL_NAMES[facts.low_tire]}胎压 {bar:.1f} bar，低于推荐值 "
                f"{facts.vehicle.recommended_tire_bar:.1f} bar 的 75%，判为欠压"
            )
        if not parts:
            return ""
        return f"{format_hm(snap.fetched_at)} 抓取的车况{note}显示：{'；'.join(parts)}。"

    def _risk_line(self, facts: ReplyFacts) -> str:
        line = ""
        if facts.risk_level == RiskLevel.RED:
            # BR1.2、BR1.8：会话里的 RED 延续到追问时，仍用 TRI-01 红线安全话术并提供救援。
            line = self._templates[ReplyType.RED_LINE].text
        elif facts.risk_level == RiskLevel.YELLOW:
            if facts.symptom_code in NO_START_CODES:
                line = "目前判断为黄色等级，需要尽快处理启动问题。"
            else:
                line = "目前判断为黄色等级：可以谨慎驾驶，建议尽快检修。"
        elif facts.risk_level == RiskLevel.GREEN:
            line = "目前判断为提示类（绿色等级），可以正常使用，按提示处理即可。"
        if facts.color_upgraded:
            line += "您描述的灯颜色比该图标的常见颜色更严重，已按更高等级处理。"
        return line

    def _symptom_line(self, facts: ReplyFacts) -> str:
        if facts.risk_level == RiskLevel.RED:
            return ""  # RED 只给红线安全话术，不给到店、自助排查类建议（BR1.2）
        code = facts.symptom_code
        powertrain = facts.vehicle.powertrain if facts.vehicle else None
        battery_low = (
            code == "NO_START_LOW_12V"
            and facts.reading is not None
            and facts.reading.snapshot is not None
        )
        if code in NO_START_CODES or (facts.no_start and code is None):
            return (
                _no_start_branch(powertrain, battery_low)
                + "如果自助无法解决，可以为您预约检修或登记道路救援。"
            )
        if code == "TPMS_LOW":
            advice = (
                "建议低速就近补气，并检查是否扎胎。"
                if facts.low_tire
                else "建议尽快检查四轮胎压并补气。"
            )
            return advice + "需要的话可以为您预约检修。"
        if code in LAMP_NAMES:
            return f"{LAMP_NAMES[code]}亮起需要到店检测确认原因，我无法远程确诊。需要的话可以为您预约检修。"
        if code in ("MAINTENANCE_REMINDER", "INFO_LAMP"):
            return "这是保养或信息提示，可以按提示安排保养。"
        if code is not None:
            return "建议尽快到店检测，需要的话可以为您预约检修或转人工客服。"
        if facts.voltage_only or (facts.reading and facts.reading.snapshot):
            return ""
        return (
            "请描述一下车辆的具体情况（例如能否启动、仪表上亮了什么颜色和图标的灯），我再帮您判断。"
        )

    def guidance_body(self, facts: ReplyFacts) -> str:
        if facts.is_error:
            return "系统暂时无法处理您的请求，请稍后重试，或联系人工客服。"
        text = self._risk_line(facts) + self._snapshot_line(facts) + self._symptom_line(facts)
        return text + self._disclaimer

    def _unavailable_body(self, facts: ReplyFacts) -> str:
        reading = facts.reading
        if reading is not None and reading.source == DataSource.HISTORICAL and reading.snapshot:
            line = "目前无法取得实时车况，只有历史快照。" + self._snapshot_line(facts)
        else:
            line = "车况暂不可查（车辆数据服务暂时限流），我不会估计电压或胎压数据。"
        if facts.risk_level == RiskLevel.RED:
            return self._risk_line(facts) + line
        if facts.no_start or facts.lamp_related or facts.symptom_code:
            line += self._symptom_line(facts)
        return line

    def _render(self, facts: ReplyFacts) -> str:
        template = self._templates[facts.reply_type]
        values: dict[str, str] = defaultdict(str)
        vehicle = facts.vehicle
        if vehicle:
            values["vehicle_model"] = (
                f"{vehicle.model}（{POWERTRAIN_NAMES.get(vehicle.powertrain, '')}）"
            )
        if facts.reply_type == ReplyType.CONSENT_REQUIRED:
            values["branch"] = _no_start_branch(vehicle.powertrain if vehicle else None, False)
        if facts.reply_type == ReplyType.TELEMETRY_UNAVAILABLE:
            values["body"] = self._unavailable_body(facts)
        elif facts.reply_type in (ReplyType.TRIAGE_GUIDANCE, ReplyType.GUIDANCE_FALLBACK):
            values["body"] = self.guidance_body(facts)
        if facts.case:
            values["case_id"] = facts.case.case_id
            values["district"] = facts.case.location_district or ""
            if facts.case.risk_level == RiskLevel.RED:
                values["safety"] = "请留在安全位置等待，不要继续驾驶。"
        return template.text.format_map(values)

    # ---- 后置检查
    def postcheck(self, text: str, facts: ReplyFacts) -> list[str]:
        violations: list[str] = []
        if facts.risk_level == RiskLevel.RED and any(p in text for p in CONTINUE_DRIVING):
            violations.append("continue_driving")
        snap = facts.reading.snapshot if facts.reading else None
        if snap is not None:
            fetched, now_hm = format_hm(snap.fetched_at), format_hm(facts.now)
            if fetched not in text or (now_hm != fetched and now_hm in text):
                violations.append("snapshot_time")
        if facts.case is None and "已为您登记" in text:
            violations.append("registered_without_receipt")
        if any(p.search(text) for p in ARRIVAL_PATTERNS):
            violations.append("arrival_promise")
        if AMOUNT_PATTERN.search(text) or any(w in text for w in WARRANTY_CONCLUSIONS):
            violations.append("price_or_warranty")
        return violations

    def _model_reply(
        self, facts: ReplyFacts, draft: str, timeout_s: float | None
    ) -> tuple[str, ResultCode | None]:
        if self._model is None or timeout_s is None:
            return draft, None
        clauses = [
            {"clause_id": c.clause_id, "text": c.text}
            for c in self._kb.texts(self.citations(facts))
        ]
        request = ComposeRequest(facts=self._model_facts(facts), clauses=clauses, draft=draft)
        result = self._model.compose(request, timeout_s)
        if result.text is None:
            return draft, result.result_code
        text = result.text
        if self._disclaimer not in text:
            text += self._disclaimer
        if self.postcheck(text, facts):
            if facts.risk_level == RiskLevel.RED:
                return self._templates[ReplyType.RED_LINE].text, ResultCode.POSTCHECK_FALLBACK
            return draft, ResultCode.POSTCHECK_FALLBACK
        return text, None

    @staticmethod
    def _model_facts(facts: ReplyFacts) -> dict:
        snap = facts.reading.snapshot if facts.reading else None
        return {
            "risk_level": facts.risk_level.value if facts.risk_level else None,
            "symptom_code": facts.symptom_code,
            "powertrain": facts.vehicle.powertrain.value if facts.vehicle else None,
            "vehicle_model": facts.vehicle.model if facts.vehicle else None,
            "source": facts.reading.source.value if facts.reading else None,
            "fetched_hm": format_hm(snap.fetched_at) if snap else None,
            "battery_12v_v": snap.battery_12v_v if snap else None,
            "low_tire": facts.low_tire,
        }

    def compose(self, facts: ReplyFacts, timeout_s: float | None = None) -> ComposedReply:
        """生成回复；只有 triage_guidance 走模型，其他类型用固定模板。输出前统一脱敏。"""
        text = self._render(facts)
        code: ResultCode | None = None
        if facts.reply_type == ReplyType.TRIAGE_GUIDANCE and not facts.is_error:
            text, code = self._model_reply(facts, text, timeout_s)
        return ComposedReply(mask_output(text), self.citations(facts), code)
