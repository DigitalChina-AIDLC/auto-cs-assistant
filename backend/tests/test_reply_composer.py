import pytest

from cs_backend.clock import DEFAULT_NOW, parse_iso
from cs_backend.knowledge_base import KnowledgeBase
from cs_backend.models import (
    DataSource,
    ReplyType,
    ResultCode,
    RiskLevel,
    StatusReading,
    TelemetrySnapshot,
)
from cs_backend.reply_composer import ReplyComposer, ReplyFacts
from tests.conftest import SETTINGS, StubModel


@pytest.fixture(scope="module")
def kb():
    return KnowledgeBase.from_directory(SETTINGS.knowledge_dir)


def _composer(loaded_rules, kb, text):
    return ReplyComposer(
        loaded_rules.templates, loaded_rules.disclaimer, kb, StubModel(compose_text=text)
    )


def _reading():
    snap = TelemetrySnapshot(
        snapshot_id="s",
        vehicle_ref="V-A01",
        battery_12v_v=11.1,
        tire_bar={"FL": 2.3, "FR": 2.3, "RL": 2.3, "RR": 2.3},
        fetched_at=parse_iso("2026-12-03T08:28:00+08:00"),
    )
    return StatusReading(vehicle_ref="V-A01", source=DataSource.LIVE, snapshot=snap)


def _facts(fixtures, **kwargs):
    base = dict(
        reply_type=ReplyType.TRIAGE_GUIDANCE,
        status="completed",
        now=DEFAULT_NOW,
        risk_level=RiskLevel.YELLOW,
        symptom_code="NO_START_LOW_12V",
        vehicle=fixtures.vehicle("V-A01"),
        reading=_reading(),
        telemetry_attempted=True,
        no_start=True,
    )
    base.update(kwargs)
    return ReplyFacts(**base)


def test_valid_model_text_is_used_with_disclaimer(loaded_rules, kb, fixtures):
    text = "08:28 的车况显示 12V 电压 11.1 V，初步判断为 12V 亏电。"
    reply = _composer(loaded_rules, kb, text).compose(_facts(fixtures), 6.0)
    assert reply.result_code is None
    assert reply.text.startswith(text)
    assert reply.text.endswith(loaded_rules.disclaimer)


def test_red_reply_with_continue_driving_falls_back(loaded_rules, kb, fixtures):
    facts = _facts(fixtures, risk_level=RiskLevel.RED, symptom_code="BRAKE_SOFT", reading=None)
    reply = _composer(loaded_rules, kb, "问题不大，可以慢慢开到服务区。").compose(facts, 6.0)
    assert reply.result_code == ResultCode.POSTCHECK_FALLBACK
    assert "慢慢开" not in reply.text


def test_query_time_instead_of_snapshot_time_falls_back(loaded_rules, kb, fixtures):
    reply = _composer(loaded_rules, kb, "08:30 的车况显示电压 11.1 V。").compose(
        _facts(fixtures), 6.0
    )
    assert reply.result_code == ResultCode.POSTCHECK_FALLBACK
    assert "08:28" in reply.text


def test_registered_without_receipt_falls_back(loaded_rules, kb, fixtures):
    text = "08:28 的车况显示电压 11.1 V，已为您登记救援。"
    reply = _composer(loaded_rules, kb, text).compose(_facts(fixtures), 6.0)
    assert reply.result_code == ResultCode.POSTCHECK_FALLBACK
    assert "已为您登记" not in reply.text


def test_price_or_arrival_promise_falls_back(loaded_rules, kb, fixtures):
    composer = _composer(
        loaded_rules, kb, "08:28 的车况正常，修一下大约 800 元，救援 30 分钟内到达。"
    )
    assert composer.compose(_facts(fixtures), 6.0).result_code == ResultCode.POSTCHECK_FALLBACK


def test_fallback_text_has_snapshot_time_jump_start_and_no_registration(loaded_rules, kb, fixtures):
    reply = _composer(loaded_rules, kb, None).compose(_facts(fixtures), None)
    assert "08:28" in reply.text and "11.1 V" in reply.text
    assert "先接正极" in reply.text and "搭铁点" in reply.text
    assert "已为您登记" not in reply.text


@pytest.mark.parametrize(
    ("facts_kwargs", "citations"),
    [
        ({}, ["TRI-02", "TRI-03", "CSR-01"]),
        ({"reply_type": ReplyType.RED_LINE, "risk_level": RiskLevel.RED}, ["TRI-01"]),
        ({"reply_type": ReplyType.LAMP_DETAIL, "status": "needs_input"}, ["TRI-02"]),
        ({"reply_type": ReplyType.NOT_ACCESSIBLE, "status": "blocked"}, ["CSR-02"]),
        ({"reply_type": ReplyType.PRIVATE_FIELDS, "status": "blocked"}, ["CSR-04"]),
        ({"reply_type": ReplyType.ROLE_DENIED, "status": "blocked"}, ["APT-01"]),
        ({"reply_type": ReplyType.LOCATION_REQUIRED, "status": "needs_input"}, ["CSR-03"]),
        ({"reply_type": ReplyType.CONSENT_REQUIRED, "status": "needs_input"}, ["TRI-02", "TRI-03"]),
        ({"reply_type": ReplyType.VEHICLE_REQUIRED, "status": "needs_input"}, []),
    ],
)
def test_citations_by_reply_type(loaded_rules, kb, fixtures, facts_kwargs, citations):
    composer = _composer(loaded_rules, kb, None)
    assert composer.citations(_facts(fixtures, **facts_kwargs)) == citations


def test_output_is_masked(loaded_rules, kb, fixtures):
    text = "08:28 的车况正常，VIN LSVAB2BM1KN123456，电话 13812345678。"
    reply = _composer(loaded_rules, kb, text).compose(_facts(fixtures), 6.0)
    assert "LSVAB2BM1KN123456" not in reply.text and "13812345678" not in reply.text


# ---- 审查修复回归（R-01）


def test_red_reply_with_shop_visit_falls_back(loaded_rules, kb, fixtures):
    facts = _facts(fixtures, risk_level=RiskLevel.RED, symptom_code="SMOKE_FIRE", reading=None)
    reply = _composer(loaded_rules, kb, "建议尽快到店检测。").compose(facts, 6.0)
    assert reply.result_code == ResultCode.POSTCHECK_FALLBACK
    assert "到店" not in reply.text
    assert reply.text == loaded_rules.templates[ReplyType.RED_LINE].text


def test_red_fallback_draft_is_red_line_guidance_with_tri01(loaded_rules, kb, fixtures):
    facts = _facts(
        fixtures,
        risk_level=RiskLevel.RED,
        symptom_code="SMOKE_FIRE",
        reading=None,
        telemetry_attempted=False,
        no_start=False,
    )
    reply = _composer(loaded_rules, kb, None).compose(facts, None)
    assert reply.result_code is None
    assert "不要继续驾驶" in reply.text and "道路救援" in reply.text
    assert "到店" not in reply.text
    assert "TRI-01" in reply.citations
