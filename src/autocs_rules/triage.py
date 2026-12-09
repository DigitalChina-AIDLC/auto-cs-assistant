"""故障分诊（TriageService）。

实现：BR5.1（故障灯查表定级，橙色按黄色、蓝色按绿色）、BR5.2（灯况不清先追问，最多
max_clarifying_turns 轮后转人工）、BR5.3（无法启动按分支定症状码）、BR5.4（是否需要读取车况）、
BR5.5（未授权时不读车况）、BR5.6（12V 电压与胎压判据；车况出现红色灯时转为红线）、
BR5.7（车况不可用时的状态）、BR5.8（按等级和症状码确定下一步动作）。

本模块不读系统时钟、不访问网络，相同输入得到相同结果（NFR2.1）。
历史快照（historical）只用于披露，不作为定级佐证。
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from autocs_rules.models import RuleSet, SafetySlots, TelemetryEvidence, TriageAssessment, Wheel

TELEMETRY_TOPICS: frozenset[str] = frozenset({"no_start", "battery", "tire", "lamp"})
_GRADING_SOURCES = frozenset({"live", "cache"})
_LAMP_SYMPTOMS = frozenset({"MIL_YELLOW", "ABS_ESP_YELLOW", "AIRBAG_YELLOW"})
_COLOR_ALIASES = {"orange": "yellow", "blue": "green"}
_BRANCH_SYMPTOMS = {
    "dim_or_dark_cluster": "NO_START_LOW_12V",
    "key_not_detected": "NO_START_KEY_NOT_DETECTED",
    "bev_no_ready": "NO_READY_BEV",
}

# 分诊过程中的中间结果用 TriageAssessment 的字段名组成的字典表示，最后一次性校验成实体。
Draft = dict[str, Any]


def telemetry_required(topic: str | None, telemetry_consent: bool, safety_hit: bool) -> bool:
    """BR5.4：已授权、未命中红线，且问题涉及启动、电瓶、胎压或故障灯时才读取车况。"""
    return telemetry_consent and not safety_hit and topic in TELEMETRY_TOPICS


def next_action_for(risk_level: str | None, symptom_code: str | None) -> str | None:
    """BR5.8：RED 救援；黄色故障灯类预约；黄色启动类和胎压类自助；GREEN 无动作。"""
    if risk_level == "RED":
        return "ROADSIDE_OFFERED"
    if risk_level == "YELLOW":
        return "APPOINTMENT_OFFERED" if symptom_code in _LAMP_SYMPTOMS else "SELF_HELP_OFFERED"
    if risk_level == "GREEN":
        return "NONE"
    return None


def _merge(*groups: tuple[str, ...]) -> tuple[str, ...]:
    merged: list[str] = []
    for group in groups:
        merged.extend(item for item in group if item not in merged)
    return tuple(merged)


def _decimal(value: float) -> Decimal:
    return Decimal(str(value))


def _grading_evidence(evidence: TelemetryEvidence | None) -> TelemetryEvidence | None:
    """只有实时数据和有效缓存可以作为定级佐证。"""
    if evidence is None or evidence.source not in _GRADING_SOURCES:
        return None
    return evidence


def _graded(code: str, rules: RuleSet, citations: tuple[str, ...]) -> Draft:
    risk = rules.risk_of(code)
    return {
        "status": "completed",
        "risk_level": risk,
        "symptom_code": code,
        "next_action": next_action_for(risk, code),
        "citations": citations,
    }


def _red_lamp_code(evidence: TelemetryEvidence | None, rules: RuleSet) -> str | None:
    grading = _grading_evidence(evidence)
    for lamp in grading.active_lamps if grading else ():
        entry = rules.lamp_entry(lamp)
        if entry is not None and entry.color == "red":
            return entry.symptom_code
    return None


def _single_known_lamp(evidence: TelemetryEvidence | None, rules: RuleSet) -> str | None:
    grading = _grading_evidence(evidence)
    lamps = grading.active_lamps if grading else ()
    known = [lamp for lamp in lamps if rules.lamp_entry(lamp) is not None]
    return known[0] if len(known) == 1 else None


def _lamp_draft(
    slots: SafetySlots, evidence: TelemetryEvidence | None, clarify_turns: int, rules: RuleSet
) -> Draft:
    color = _COLOR_ALIASES.get(slots.lamp_color or "", slots.lamp_color)
    icon = slots.lamp_icon
    detail_known = color not in (None, "unknown") and icon not in (None, "unknown")
    lamp = icon if detail_known else _single_known_lamp(evidence, rules)
    entry = rules.lamp_entry(lamp) if lamp else None
    if entry is not None:
        return _graded(entry.symptom_code, rules, ("TRI-02", "CSR-01"))
    if clarify_turns < rules.max_clarifying_turns:
        return {"status": "needs_input", "reason": "LAMP_DETAIL_REQUIRED", "citations": ("TRI-02",)}
    return {"status": "completed", "next_action": "HANDOFF_OFFERED", "citations": ("TRI-02",)}


def _battery_low(evidence: TelemetryEvidence | None, rules: RuleSet) -> bool:
    grading = _grading_evidence(evidence)
    voltage = grading.battery_12v_v if grading else None
    return voltage is not None and _decimal(voltage) < _decimal(rules.battery_12v_low_below_v)


def _no_start_draft(
    slots: SafetySlots,
    vehicle_facts: Mapping[str, Any],
    evidence: TelemetryEvidence | None,
    rules: RuleSet,
) -> Draft:
    branch = slots.no_start_branch or "unknown"
    if branch == "unknown":
        is_bev = vehicle_facts.get("powertrain") == "BEV"
        use_bev = is_bev and not _battery_low(evidence, rules)
        branch = "bev_no_ready" if use_bev else "dim_or_dark_cluster"
    draft = _graded(_BRANCH_SYMPTOMS[branch], rules, ("TRI-02", "CSR-01"))
    return {**draft, "next_action": "SELF_HELP_OFFERED"}


def _low_tire(
    vehicle_facts: Mapping[str, Any], evidence: TelemetryEvidence | None, rules: RuleSet
) -> Wheel | None:
    """BR5.6：胎压低于推荐值乘以 tire_low_ratio_below 为欠压；多轮欠压取数值最低的一个。"""
    grading = _grading_evidence(evidence)
    if grading is None or not grading.tire_bar:
        return None
    recommended = grading.recommended_tire_bar or vehicle_facts.get("recommended_tire_bar")
    if not isinstance(recommended, int | float):
        return None
    limit = _decimal(float(recommended)) * _decimal(rules.tire_low_ratio_below)
    low = [(bar, wheel) for wheel, bar in grading.tire_bar.items() if _decimal(bar) < limit]
    return min(low)[1] if low else None


def _base_draft(
    slots: SafetySlots,
    vehicle_facts: Mapping[str, Any],
    evidence: TelemetryEvidence | None,
    clarify_turns: int,
    rules: RuleSet,
) -> Draft:
    if slots.topic == "lamp":
        return _lamp_draft(slots, evidence, clarify_turns, rules)
    if slots.topic in ("no_start", "battery"):
        return _no_start_draft(slots, vehicle_facts, evidence, rules)
    if slots.topic == "tire":
        draft = _graded("TPMS_LOW", rules, ("TRI-02", "TRI-03"))
        return {**draft, "next_action": "SELF_HELP_OFFERED"}
    return {"status": "completed", "next_action": "NONE", "citations": ("TRI-02",)}


def _apply_evidence(draft: Draft, evidence: TelemetryEvidence | None) -> Draft:
    """BR5.7：按车况来源补齐 status、reason 和 TRI-03。"""
    if evidence is None:
        return draft
    updated = {**draft, "citations": _merge(draft["citations"], ("TRI-03",))}
    if evidence.source == "historical":
        return {**updated, "status": "unavailable", "reason": "STALE"}
    if evidence.source == "none":
        reason = evidence.reason if evidence.reason in ("STALE", "RATE_LIMITED") else "RATE_LIMITED"
        return {**updated, "status": "unavailable", "reason": reason}
    return updated


def _apply_consent(draft: Draft, topic: str | None, consent: bool) -> Draft:
    """BR5.5：涉及车况的问题未授权时，提示授权并继续按手册分诊。"""
    if consent or topic not in TELEMETRY_TOPICS:
        return draft
    citations = _merge(draft["citations"], ("TRI-02", "TRI-03"))
    return {**draft, "status": "needs_input", "reason": "CONSENT_REQUIRED", "citations": citations}


def _red_draft(code: str) -> Draft:
    """BR5.6 转 BR4.3、BR4.4：红线结果，本回合不再读取车况。"""
    return {
        "status": "completed",
        "risk_level": "RED",
        "symptom_code": code,
        "safety_interrupt": True,
        "next_action": "ROADSIDE_OFFERED",
        "citations": ("TRI-01",),
    }


def _assess(
    slots: SafetySlots,
    vehicle_facts: Mapping[str, Any],
    evidence: TelemetryEvidence | None,
    clarify_turns: int,
    rules: RuleSet,
) -> tuple[Draft, bool]:
    consent = vehicle_facts.get("telemetry_consent") is True
    usable = evidence if consent else None
    red_code = _red_lamp_code(usable, rules)
    if red_code is not None:
        return _red_draft(red_code), False
    draft = _base_draft(slots, vehicle_facts, usable, clarify_turns, rules)
    if draft.get("risk_level") == "RED":
        return _red_draft(draft["symptom_code"]), False
    low_tire = _low_tire(vehicle_facts, usable, rules)
    if low_tire is not None:
        draft = {**draft, "low_tire": low_tire}
    if consent:
        draft = _apply_evidence(draft, usable)
    else:
        draft = _apply_consent(draft, slots.topic, consent)
    return draft, telemetry_required(slots.topic, consent, safety_hit=False)


def triage(
    slots: SafetySlots,
    vehicle_facts: Mapping[str, Any],
    evidence: TelemetryEvidence | None,
    clarify_turns: int,
    rules: RuleSet,
    turn_id: str,
    *,
    lexicon_version: str | None = None,
) -> TriageAssessment:
    """对一个未命中红线的回合做分诊。

    vehicle_facts 是 U2 的车辆档案（读取 powertrain、telemetry_consent、recommended_tire_bar）；
    evidence 为 None 表示尚未读取车况；clarify_turns 是 Session 中已追问的轮数；
    lexicon_version 由调用方传入，随结果一起返回（BR1.2）。
    """
    draft, required = _assess(slots, vehicle_facts, evidence, clarify_turns, rules)
    return TriageAssessment.model_validate(
        {
            **draft,
            "turn_id": turn_id,
            "telemetry_required": required,
            "rule_version": rules.version,
            "lexicon_version": lexicon_version,
        }
    )
