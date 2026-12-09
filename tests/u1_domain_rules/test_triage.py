"""BR5.1 至 BR5.8。车辆和车况参照 业务样本.json 中的 V-A01、V-A02、V-A03、V-A04 构造。"""

from datetime import UTC, datetime, timedelta, timezone

from autocs_rules.models import RuleSet, SafetySlots, TelemetryEvidence
from autocs_rules.triage import telemetry_required, triage

FETCHED_AT = datetime(2026, 12, 3, 8, 28, tzinfo=timezone(timedelta(hours=8)))
V_A01 = {"powertrain": "ICE", "telemetry_consent": True, "recommended_tire_bar": 2.3}
V_A02 = {"powertrain": "BEV", "telemetry_consent": True, "recommended_tire_bar": 2.4}
V_A03 = {"powertrain": "HEV", "telemetry_consent": False, "recommended_tire_bar": 2.5}
V_A04 = {"powertrain": "ICE", "telemetry_consent": True, "recommended_tire_bar": 2.4}


def _evidence(source: str, **fields: object) -> TelemetryEvidence:
    return TelemetryEvidence.model_validate({"source": source, "fetched_at": FETCHED_AT, **fields})


def test_yellow_engine_lamp_offers_appointment(rules: RuleSet) -> None:
    slots = SafetySlots(topic="lamp", lamp_color="yellow", lamp_icon="MIL")
    result = triage(slots, V_A04, None, 0, rules, "t1")
    assert (result.symptom_code, result.risk_level, result.next_action) == (
        "MIL_YELLOW",
        "YELLOW",
        "APPOINTMENT_OFFERED",
    )
    assert result.telemetry_required is True
    assert result.rule_version == "CS-DEC-V1"


def test_orange_lamp_is_treated_as_yellow(rules: RuleSet) -> None:
    slots = SafetySlots(topic="lamp", lamp_color="orange", lamp_icon="ABS_ESP")
    result = triage(slots, V_A04, None, 0, rules, "t1")
    assert (result.risk_level, result.next_action) == ("YELLOW", "APPOINTMENT_OFFERED")


def test_unclear_lamp_asks_then_hands_off(rules: RuleSet) -> None:
    slots = SafetySlots(topic="lamp", lamp_color="unknown", lamp_icon="unknown")
    asking = triage(slots, V_A04, None, 0, rules, "t1")
    after_limit = triage(slots, V_A04, None, 3, rules, "t4")
    assert (asking.status, asking.reason) == ("needs_input", "LAMP_DETAIL_REQUIRED")
    assert asking.citations == ("TRI-02",)
    assert (after_limit.status, after_limit.next_action) == ("completed", "HANDOFF_OFFERED")


def test_dark_cluster_with_low_voltage_is_low_12v(rules: RuleSet) -> None:
    slots = SafetySlots(topic="no_start", no_start_branch="dim_or_dark_cluster")
    evidence = _evidence("live", battery_12v_v=11.1)
    result = triage(slots, V_A01, evidence, 0, rules, "t1")
    assert (result.status, result.symptom_code, result.next_action) == (
        "completed",
        "NO_START_LOW_12V",
        "SELF_HELP_OFFERED",
    )
    assert result.citations == ("TRI-02", "CSR-01", "TRI-03")


def test_unknown_branch_uses_voltage_evidence(rules: RuleSet) -> None:
    slots = SafetySlots(topic="no_start", no_start_branch="unknown")
    result = triage(slots, V_A02, _evidence("live", battery_12v_v=11.1), 0, rules, "t1")
    assert result.symptom_code == "NO_START_LOW_12V"


def test_low_tire_located(rules: RuleSet) -> None:
    evidence = _evidence(
        "live",
        tire_bar={"FL": 2.4, "FR": 2.4, "RL": 1.6, "RR": 2.4},
        recommended_tire_bar=2.4,
        active_lamps=["TPMS"],
    )
    result = triage(SafetySlots(topic="tire"), V_A02, evidence, 0, rules, "t1")
    assert (result.low_tire, result.symptom_code, result.next_action) == (
        "RL",
        "TPMS_LOW",
        "SELF_HELP_OFFERED",
    )


def test_no_consent_requires_consent_without_telemetry(rules: RuleSet) -> None:
    slots = SafetySlots(topic="no_start", no_start_branch="dim_or_dark_cluster")
    result = triage(slots, V_A03, None, 0, rules, "t1")
    assert (result.status, result.reason, result.telemetry_required) == (
        "needs_input",
        "CONSENT_REQUIRED",
        False,
    )
    assert {"TRI-02", "TRI-03"} <= set(result.citations)
    assert telemetry_required("no_start", True, safety_hit=True) is False


def test_cache_stale_and_rate_limited_states(rules: RuleSet) -> None:
    slots = SafetySlots(topic="battery", no_start_branch="unknown")
    cached = triage(slots, V_A01, _evidence("cache", battery_12v_v=12.5), 0, rules, "t1")
    stale = triage(slots, V_A01, _evidence("historical", battery_12v_v=12.5), 0, rules, "t1")
    limited = triage(slots, V_A01, TelemetryEvidence(source="none"), 0, rules, "t1")
    assert cached.status == "completed"
    assert (stale.status, stale.reason) == ("unavailable", "STALE")
    assert (limited.status, limited.reason) == ("unavailable", "RATE_LIMITED")
    assert all("TRI-03" in r.citations for r in (cached, stale, limited))


def test_red_lamp_in_telemetry_turns_red(rules: RuleSet) -> None:
    slots = SafetySlots(topic="lamp", lamp_color="unknown", lamp_icon="unknown")
    evidence = _evidence("live", active_lamps=["OIL_PRESSURE"])
    result = triage(slots, V_A04, evidence, 0, rules, "t1", lexicon_version="RL-LEX-V1")
    assert (result.risk_level, result.safety_interrupt, result.next_action) == (
        "RED",
        True,
        "ROADSIDE_OFFERED",
    )
    assert (result.symptom_code, result.citations) == ("OIL_PRESSURE_RED", ("TRI-01",))
    assert result.lexicon_version == "RL-LEX-V1"


def test_fetched_at_is_converted_to_beijing_time() -> None:
    utc_time = datetime(2026, 12, 3, 0, 28, tzinfo=UTC)
    evidence = TelemetryEvidence(source="cache", fetched_at=utc_time, battery_12v_v=11.14)
    assert evidence.fetched_at is not None
    assert evidence.fetched_at.hour == 8
    assert evidence.battery_12v_v == 11.1
