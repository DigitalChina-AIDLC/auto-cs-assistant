import json
import shutil

import pytest

from cs_backend.clock import DEFAULT_NOW
from cs_backend.config import DEFAULT_CONFIG_DIR
from cs_backend.models import (
    RESULT_KEYS,
    ReplyType,
    ResultCode,
    ResultFields,
    RiskLevel,
    Role,
    Route,
    Status,
    TurnResult,
    TurnTrace,
)
from cs_backend.rules_loader import RuleConfigError, load_rules
from tests.conftest import BUSINESS_RULES_PATH

EXPECTED_RESULT_KEYS = {
    "risk_level",
    "symptom_code",
    "safety_interrupt",
    "next_action",
    "reason",
    "source",
    "battery_12v_v",
    "fetched_at",
    "low_tire",
    "case_id",
    "queue",
    "escalated",
    "location_district",
    "rule_version",
}


def _trace() -> TurnTrace:
    return TurnTrace(
        trace_id="t1",
        request_id="r1",
        turn_id=1,
        session_id="s_x",
        tenant_ref="tn-1",
        role=Role.OWNER,
        route=Route.TRIAGE,
        status=Status.COMPLETED,
        red_line_hit=False,
        rule_version="CS-DEC-V1",
        latency_ms=3,
        result_code=ResultCode.OK,
    )


def test_turn_result_serializes_all_14_result_keys_with_nulls():
    result = TurnResult(
        status=Status.COMPLETED,
        result=ResultFields(rule_version="CS-DEC-V1"),
        trace=_trace(),
        reply="ok",
    )
    payload = json.loads(result.model_dump_json())
    assert set(payload["result"]) == EXPECTED_RESULT_KEYS
    assert set(RESULT_KEYS) == EXPECTED_RESULT_KEYS
    assert payload["result"]["case_id"] is None
    assert set(payload) == {"status", "result", "citations", "trace", "reply"}


def test_rules_load_with_version_and_thresholds(loaded_rules):
    rules = loaded_rules.rules
    assert rules.version == "CS-DEC-V1"
    assert rules.battery_12v_low_below_v == 11.8
    assert rules.tire_low_ratio_below == 0.75
    assert rules.cache_ttl_minutes_inclusive == 15
    assert rules.risk_of("SMOKE_FIRE") == RiskLevel.RED
    assert rules.risk_of("NOT_A_CODE") is None
    assert set(loaded_rules.templates) == set(ReplyType)


def test_red_line_template_is_tri01_fixed_text(loaded_rules):
    kb_text = (BUSINESS_RULES_PATH.parents[1] / "02-知识库" / "01-安全红线与故障分诊.md").read_text(
        encoding="utf-8"
    )
    template = loaded_rules.templates[ReplyType.RED_LINE]
    assert template.text in kb_text
    assert template.clause_ids == ["TRI-01"]


def _copy_config(scratch_dir):
    target = scratch_dir / "config"
    shutil.copytree(DEFAULT_CONFIG_DIR, target)
    return target


def test_rule_file_missing_field_fails_to_load(scratch_dir):
    config_dir = _copy_config(scratch_dir)
    path = config_dir / "red_line_rules.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    del data["rules"][0]["states"]
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(RuleConfigError):
        load_rules(BUSINESS_RULES_PATH, config_dir)


def test_rule_file_missing_or_malformed_fails_to_load(scratch_dir):
    config_dir = _copy_config(scratch_dir)
    (config_dir / "icon_aliases.json").unlink()
    with pytest.raises(RuleConfigError, match="缺失"):
        load_rules(BUSINESS_RULES_PATH, config_dir)
    (config_dir / "icon_aliases.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(RuleConfigError, match="无法解析"):
        load_rules(BUSINESS_RULES_PATH, config_dir)


def test_district_table_has_16_shanghai_districts_and_pudong_alias(loaded_rules):
    districts = loaded_rules.districts
    assert len(districts) == 16
    assert all(entry.province_or_city == "上海市" for entry in districts)
    pudong = [entry for entry in districts if "浦东" in entry.aliases]
    assert [entry.district_full for entry in pudong] == ["上海市浦东新区"]


def test_default_clock_constant_is_fixture_now():
    assert DEFAULT_NOW.isoformat() == "2026-12-03T08:30:00+08:00"
