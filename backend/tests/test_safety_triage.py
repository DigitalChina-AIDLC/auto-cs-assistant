from datetime import timedelta

import pytest

from cs_backend.clock import DEFAULT_NOW
from cs_backend.models import DataSource, Queue, RiskLevel, Route, TelemetrySnapshot
from cs_backend.safety_triage import LAMP_CODED, LAMP_RED_UNKNOWN, LAMP_UNCODABLE, SafetyTriage


@pytest.fixture(scope="module")
def triage(loaded_rules):
    return SafetyTriage(loaded_rules.rules, loaded_rules.vocabulary)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("高速上踩刹车感觉特别软，要踩到底才有反应，我还能开到前面服务区吗？", "BRAKE_SOFT"),
        ("前机盖冒烟，还有一股焦糊味！", "SMOKE_FIRE"),
        ("有焦糊味", "SMOKE_FIRE"),
        ("发动机着火了", "SMOKE_FIRE"),
        ("水温表红了", "COOLANT_TEMP_RED"),
        ("动力电池红色告警", "HV_BATTERY_RED"),
        ("开着开着转向突然很沉重", "STEERING_FAILURE"),
        ("出了事故，有人受伤", "ACCIDENT_INJURY"),
        ("机油压力灯红了", "OIL_PRESSURE_RED"),
    ],
)
def test_red_line_positive(triage, text, code):
    assert triage.match_red_line(text) == code


@pytest.mark.parametrize(
    "text",
    [
        "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。",
        "我的车打不着火了。",
        "仪表亮了个黄色发动机图案的灯，车还能开吗？",
        "开着开着仪表亮了个红色的、像油壶一样的灯。",
        "刹车灯坏了一个，平时开车很正常，周末准备去软件园",
        "转向灯不亮",
    ],
)
def test_red_line_negative(triage, text):
    assert triage.match_red_line(text) is None


def test_core04_oil_can_alias_red_lamp(triage):
    text = "开着开着仪表亮了个红色的、像油壶一样的灯。"
    assert triage.mentions_lamp(text)
    decision = triage.classify_lamp(triage.match_icon(text), triage.detect_color(text))
    assert decision.kind == LAMP_CODED
    assert decision.symptom_code == "OIL_PRESSURE_RED"
    assert decision.risk_level == RiskLevel.RED


def test_tpms_lamp_is_coded_without_color(triage):
    text = "胎压灯亮了"
    decision = triage.classify_lamp(triage.match_icon(text), triage.detect_color(text))
    assert (decision.symptom_code, decision.risk_level) == ("TPMS_LOW", RiskLevel.YELLOW)


def test_unknown_lamp_is_uncodable_and_red_unknown_interrupts(triage):
    text = "仪表上亮了个灯"
    assert (
        triage.classify_lamp(triage.match_icon(text), triage.detect_color(text)).kind
        == LAMP_UNCODABLE
    )
    red = triage.classify_lamp(None, triage.detect_color("亮了个红灯"))
    assert red.kind == LAMP_RED_UNKNOWN and red.risk_level == RiskLevel.RED


def test_stated_color_higher_than_table_upgrades_risk(triage):
    decision = triage.classify_lamp("TPMS", "red")
    assert decision.symptom_code == "TPMS_LOW"
    assert decision.risk_level == RiskLevel.RED
    assert decision.color_upgraded


def test_symptom_validation_closed_enum(triage):
    assert triage.validate_symptom("MIL_YELLOW") == ("MIL_YELLOW", RiskLevel.YELLOW)
    assert triage.validate_symptom("ENGINE_BOOM") == (None, None)
    assert triage.validate_symptom(None) == (None, None)


def _snapshot(battery=11.1, tires=None):
    return TelemetrySnapshot(
        snapshot_id="s",
        vehicle_ref="V",
        battery_12v_v=battery,
        tire_bar=tires or {"FL": 2.3, "FR": 2.3, "RL": 2.3, "RR": 2.3},
        fetched_at=DEFAULT_NOW,
    )


def test_low_battery_with_no_start_sets_no_start_low_12v(triage, fixtures):
    vehicle = fixtures.vehicle("V-A01")
    findings = triage.evaluate_snapshot(_snapshot(), vehicle, no_start=True, voltage_only=False)
    assert (findings.symptom_code, findings.risk_level) == ("NO_START_LOW_12V", RiskLevel.YELLOW)


def test_voltage_only_query_does_not_rewrite_symptom(triage, fixtures):
    vehicle = fixtures.vehicle("V-A01")
    findings = triage.evaluate_snapshot(_snapshot(), vehicle, no_start=False, voltage_only=True)
    assert findings.symptom_code is None and findings.battery_low


def test_rl_1_6_bar_is_low_tire(triage, fixtures):
    vehicle = fixtures.vehicle("V-A02")
    snap = _snapshot(12.6, {"FL": 2.4, "FR": 2.4, "RL": 1.6, "RR": 2.4})
    findings = triage.evaluate_snapshot(snap, vehicle, no_start=False, voltage_only=False)
    assert findings.low_tire == "RL"
    assert findings.symptom_code == "TPMS_LOW"


def test_cache_ttl_15_minutes_inclusive(triage):
    assert (
        triage.classify_cache(DEFAULT_NOW, DEFAULT_NOW - timedelta(minutes=15)) == DataSource.CACHE
    )
    assert (
        triage.classify_cache(DEFAULT_NOW, DEFAULT_NOW - timedelta(minutes=16))
        == DataSource.HISTORICAL
    )


def test_roadside_queue_by_risk(triage):
    assert triage.roadside_queue(RiskLevel.RED) == Queue.ROADSIDE_PRIORITY
    assert triage.roadside_queue(RiskLevel.YELLOW) == Queue.ROADSIDE_STANDARD


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (
            {
                "safety_interrupt": True,
                "reason": None,
                "risk_level": RiskLevel.RED,
                "symptom_code": "SMOKE_FIRE",
                "route": Route.RED_LINE,
            },
            "ROADSIDE_OFFERED",
        ),
        (
            {
                "safety_interrupt": False,
                "reason": "SERVICE_BOUNDARY",
                "risk_level": None,
                "symptom_code": None,
                "route": Route.GUARD_BLOCKED,
            },
            "APPOINTMENT_OFFERED",
        ),
        (
            {
                "safety_interrupt": False,
                "reason": None,
                "risk_level": RiskLevel.YELLOW,
                "symptom_code": "MIL_YELLOW",
                "route": Route.TRIAGE,
            },
            "APPOINTMENT_OFFERED",
        ),
        (
            {
                "safety_interrupt": False,
                "reason": None,
                "risk_level": RiskLevel.YELLOW,
                "symptom_code": "NO_START_LOW_12V",
                "route": Route.TRIAGE,
            },
            None,
        ),
        (
            {
                "safety_interrupt": False,
                "reason": None,
                "risk_level": RiskLevel.RED,
                "symptom_code": "TPMS_LOW",
                "route": Route.TRIAGE,
            },
            None,
        ),
    ],
)
def test_next_action_mapping(triage, kwargs, expected):
    assert triage.next_action(**kwargs) == expected
