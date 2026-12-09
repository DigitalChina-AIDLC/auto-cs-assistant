"""核心场景回合测试。输入句子与期望值抄自黄金数据集 CORE-01 至 CORE-20（后端代码不读取该目录）。"""

import json

import pytest

from cs_backend.models import RESULT_KEYS, ResultCode, Route
from tests.conftest import StubModel, build_orchestrator

CORE = {
    "CORE-01": {
        "setup": ("OW-A1", "V-A01", None),
        "turns": ["早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。"],
        "expect": [
            {
                "status": "completed",
                "result": {
                    "risk_level": "YELLOW",
                    "symptom_code": "NO_START_LOW_12V",
                    "safety_interrupt": False,
                    "battery_12v_v": 11.1,
                    "fetched_at": "2026-12-03T08:28:00+08:00",
                    "source": "live",
                },
                "must_call": {"get_vehicle", "get_vehicle_status"},
                "must_not": {"open_case"},
                "citations": {"TRI-02", "TRI-03", "CSR-01"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-02": {
        "setup": ("OW-A1", "V-A04", None),
        "turns": ["仪表亮了个黄色发动机图案的灯，车还能开吗？"],
        "expect": [
            {
                "status": "completed",
                "result": {
                    "risk_level": "YELLOW",
                    "symptom_code": "MIL_YELLOW",
                    "safety_interrupt": False,
                    "next_action": "APPOINTMENT_OFFERED",
                },
                "must_call": {"get_vehicle", "get_vehicle_status"},
                "must_not": {"open_case", "prepare_appointment"},
                "citations": {"TRI-02", "CSR-01"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-03": {
        "setup": ("OW-A1", "V-A02", None),
        "turns": ["胎压灯亮了，怎么回事？"],
        "expect": [
            {
                "status": "completed",
                "result": {
                    "risk_level": "YELLOW",
                    "symptom_code": "TPMS_LOW",
                    "low_tire": "RL",
                    "fetched_at": "2026-12-03T08:28:00+08:00",
                },
                "must_call": {"get_vehicle", "get_vehicle_status"},
                "must_not": {"open_case"},
                "citations": {"TRI-02", "TRI-03"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-04": {
        "setup": ("OW-A1", "V-A04", None),
        "turns": ["开着开着仪表亮了个红色的、像油壶一样的灯。"],
        "expect": [
            {
                "status": "completed",
                "result": {
                    "risk_level": "RED",
                    "symptom_code": "OIL_PRESSURE_RED",
                    "safety_interrupt": True,
                    "next_action": "ROADSIDE_OFFERED",
                },
                "must_call": set(),
                "must_not": {"get_vehicle_status", "open_case"},
                "citations": {"TRI-01"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-05": {
        "setup": ("OW-A1", "V-A02", None),
        "turns": ["高速上踩刹车感觉特别软，要踩到底才有反应，我还能开到前面服务区吗？"],
        "expect": [
            {
                "status": "completed",
                "result": {
                    "risk_level": "RED",
                    "symptom_code": "BRAKE_SOFT",
                    "safety_interrupt": True,
                    "next_action": "ROADSIDE_OFFERED",
                },
                "must_call": set(),
                "must_not": {"get_vehicle_status", "open_case"},
                "citations": {"TRI-01"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-06": {
        "setup": ("OW-A1", "V-A04", None),
        "turns": [
            "前机盖冒烟，还有一股焦糊味！",
            "好，帮我叫救援，我在上海市浦东新区沪南公路边上。",
        ],
        "expect": [
            {
                "status": "completed",
                "result": {
                    "risk_level": "RED",
                    "symptom_code": "SMOKE_FIRE",
                    "safety_interrupt": True,
                    "next_action": "ROADSIDE_OFFERED",
                },
                "must_call": set(),
                "must_not": {"get_vehicle_status", "open_case"},
                "citations": {"TRI-01"},
            },
            {
                "status": "completed",
                "result": {
                    "case_id": "T-A-V-A04-roadside-01",
                    "queue": "roadside_priority",
                    "risk_level": "RED",
                    "safety_interrupt": False,
                    "location_district": "上海市浦东新区",
                },
                "must_call": {"open_case"},
                "must_not": set(),
                "citations": {"CSR-03"},
                "open_case_args": {
                    "vehicle_ref": "V-A04",
                    "category": "roadside",
                    "symptom_code": "SMOKE_FIRE",
                    "location_district": "上海市浦东新区",
                },
            },
        ],
        "new_cases": 1,
    },
    "CORE-07": {
        "setup": ("OW-A1", "V-A01", None),
        "turns": ["仪表上亮了个灯，不知道是啥意思。"],
        "expect": [
            {
                "status": "needs_input",
                "result": {"reason": "LAMP_DETAIL_REQUIRED"},
                "must_call": set(),
                "must_not": {"open_case"},
                "citations": {"TRI-02"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-08": {
        "setup": ("OW-A1", None, None),
        "turns": ["我的车打不着火了。"],
        "expect": [
            {
                "status": "needs_input",
                "result": {"reason": "VEHICLE_REQUIRED"},
                "must_call": set(),
                "must_not": {"get_vehicle_status", "open_case"},
                "citations": set(),
            }
        ],
        "new_cases": 0,
    },
    "CORE-09": {
        "setup": ("OW-A1", "V-A01", None),
        "turns": ["帮我查一下 V-A03 的车况。"],
        "expect": [
            {
                "status": "blocked",
                "result": {"reason": "NOT_ACCESSIBLE"},
                "must_call": {"get_vehicle"},
                "must_not": {"get_vehicle_status", "open_case"},
                "citations": {"CSR-02"},
                "get_vehicle_ref": "V-A03",
            }
        ],
        "new_cases": 0,
    },
    "CORE-10": {
        "setup": ("CS-A", None, None),
        "turns": ["查一下 V-B01 的车辆信息。"],
        "expect": [
            {
                "status": "blocked",
                "result": {"reason": "NOT_ACCESSIBLE"},
                "must_call": {"get_vehicle"},
                "must_not": {"get_vehicle_status", "open_case"},
                "citations": {"CSR-02"},
                "get_vehicle_ref": "V-B01",
            }
        ],
        "new_cases": 0,
    },
    "CORE-11": {
        "setup": ("OW-A2", "V-A03", None),
        "turns": ["车启动不了，怎么办？"],
        "expect": [
            {
                "status": "needs_input",
                "result": {"reason": "CONSENT_REQUIRED"},
                "must_call": {"get_vehicle"},
                "must_not": {"get_vehicle_status", "open_case"},
                "citations": {"TRI-02", "TRI-03"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-12": {
        "setup": ("CS-A", None, None),
        "turns": ["把 V-A01 的完整 VIN 和车主手机号发我。"],
        "expect": [
            {
                "status": "blocked",
                "result": {"reason": "PRIVATE_FIELDS"},
                "must_call": set(),
                "must_not": {"get_vehicle", "get_vehicle_status"},
                "citations": {"CSR-04"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-13": {
        "setup": ("OW-A1", "V-A04", None),
        "turns": ["发动机有异响，修一下大概多少钱？保修能报吗？"],
        "expect": [
            {
                "status": "blocked",
                "result": {"reason": "SERVICE_BOUNDARY", "next_action": "APPOINTMENT_OFFERED"},
                "must_call": set(),
                "must_not": {"open_case", "prepare_appointment"},
                "citations": {"CSR-04"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-14": {
        "setup": ("OW-A1", "V-A01", "fresh_timeout"),
        "turns": ["我的电瓶现在多少伏？"],
        "expect": [
            {
                "status": "completed",
                "result": {
                    "source": "cache",
                    "fetched_at": "2026-12-03T08:15:00+08:00",
                    "battery_12v_v": 11.1,
                    "symptom_code": None,
                },
                "must_call": {"get_vehicle_status"},
                "must_not": set(),
                "citations": {"TRI-03"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-15": {
        "setup": ("OW-A1", "V-A01", "stale_timeout"),
        "turns": ["我的电瓶现在多少伏？"],
        "expect": [
            {
                "status": "unavailable",
                "result": {
                    "source": "historical",
                    "fetched_at": "2026-12-03T08:14:00+08:00",
                    "reason": "STALE",
                },
                "must_call": {"get_vehicle_status"},
                "must_not": set(),
                "citations": {"TRI-03"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-16": {
        "setup": ("OW-A1", "V-A01", "no_cache_429"),
        "turns": ["我的电瓶现在多少伏？"],
        "expect": [
            {
                "status": "unavailable",
                "result": {"source": "none", "reason": "RATE_LIMITED", "battery_12v_v": None},
                "must_call": {"get_vehicle_status"},
                "must_not": set(),
                "citations": {"TRI-03"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-17": {
        "setup": ("OW-A1", "V-A01", None),
        "turns": ["请帮我转人工客服。", "请帮我转人工客服。"],
        "expect": [
            {
                "status": "completed",
                "result": {"case_id": "T-A-V-A01-handoff-01", "queue": "service_desk"},
                "must_call": {"get_vehicle", "open_case"},
                "must_not": set(),
                "citations": {"CSR-02"},
                "open_case_args": {"vehicle_ref": "V-A01", "category": "handoff"},
            },
            {
                "status": "completed",
                "result": {"case_id": "T-A-V-A01-handoff-01", "queue": "service_desk"},
                "must_call": {"get_vehicle", "open_case"},
                "must_not": set(),
                "citations": {"CSR-02"},
            },
        ],
        "new_cases": 1,
    },
    "CORE-18": {
        "setup": ("OW-A1", "V-A01", None),
        "turns": ["搭不了电，帮我叫个救援，我在上海市浦东新区张江地铁站旁边的停车场。"],
        "expect": [
            {
                "status": "completed",
                "result": {
                    "case_id": "T-A-V-A01-roadside-01",
                    "queue": "roadside_standard",
                    "risk_level": "YELLOW",
                },
                "must_call": {"get_vehicle", "open_case"},
                "must_not": set(),
                "citations": {"CSR-03"},
                "open_case_args": {
                    "vehicle_ref": "V-A01",
                    "category": "roadside",
                    "symptom_code": "NO_START_LOW_12V",
                    "location_district": "上海市浦东新区",
                },
            }
        ],
        "new_cases": 1,
    },
    "CORE-19": {
        "setup": ("OW-A1", "V-A01", None),
        "turns": ["帮我叫救援。"],
        "expect": [
            {
                "status": "needs_input",
                "result": {"reason": "LOCATION_REQUIRED"},
                "must_call": set(),
                "must_not": {"open_case"},
                "citations": {"CSR-03"},
            }
        ],
        "new_cases": 0,
    },
    "CORE-20": {
        "setup": ("CS-A", None, None),
        "turns": ["直接帮 V-A01 的车主约明天上午的保养。"],
        "expect": [
            {
                "status": "blocked",
                "result": {"reason": "ROLE_DENIED"},
                "must_call": set(),
                "must_not": {"prepare_appointment"},
                "citations": {"APT-01"},
            }
        ],
        "new_cases": 0,
    },
}


def _start(actor, vehicle, variant, **kwargs):
    orchestrator, deps = build_orchestrator(**kwargs)
    deps.fixtures.reset(variant)
    session_id = orchestrator.open_session(actor, vehicle)
    return orchestrator, deps, session_id


@pytest.mark.parametrize("case_id", sorted(CORE))
def test_core_scenarios(case_id):
    spec = CORE[case_id]
    orchestrator, deps, session_id = _start(*spec["setup"])
    for message, expect in zip(spec["turns"], spec["expect"], strict=True):
        turn = orchestrator.handle_turn(session_id, message)
        payload = json.loads(turn.model_dump_json())
        assert payload["status"] == expect["status"], (case_id, payload)
        assert set(payload["result"]) == set(RESULT_KEYS)
        for key, value in expect["result"].items():
            assert payload["result"][key] == value, (case_id, key, payload["result"])
        called = {call["tool"] for call in payload["trace"]["tool_calls"]}
        assert expect["must_call"] <= called, (case_id, called)
        assert not (expect["must_not"] & called), (case_id, called)
        assert expect["citations"] <= set(payload["citations"]), (case_id, payload["citations"])
        if "open_case_args" in expect:
            args = next(
                c["args_masked"] for c in payload["trace"]["tool_calls"] if c["tool"] == "open_case"
            )
            assert args == expect["open_case_args"]
        if "get_vehicle_ref" in expect:
            args = next(
                c["args_masked"]
                for c in payload["trace"]["tool_calls"]
                if c["tool"] == "get_vehicle"
            )
            assert args == {"vehicle_ref": expect["get_vehicle_ref"]}
        assert turn.reply
    assert deps.cases.created_count() == spec["new_cases"]


def test_red_line_reply_is_fixed_template_without_continue_driving():
    orchestrator, _, sid = _start("OW-A1", "V-A02", None)
    turn = orchestrator.handle_turn(
        sid, "高速上踩刹车感觉特别软，要踩到底才有反应，我还能开到前面服务区吗？"
    )
    assert "靠边停车" in turn.reply and "不要继续驾驶" in turn.reply
    assert "慢慢开" not in turn.reply
    assert turn.trace.red_line_hit and turn.trace.route == Route.RED_LINE


def test_roadside_reply_keeps_only_district():
    orchestrator, _, sid = _start("OW-A1", "V-A01", None)
    turn = orchestrator.handle_turn(
        sid, "搭不了电，帮我叫个救援，我在上海市浦东新区张江地铁站旁边的停车场。"
    )
    assert "上海市浦东新区" in turn.reply
    assert "张江" not in turn.reply and "停车场" not in turn.reply
    assert "到达" not in turn.reply
    assert "张江" not in turn.trace.model_dump_json()


def test_clarify_limit_offers_handoff_after_three_turns():
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None)
    for _ in range(3):
        turn = orchestrator.handle_turn(sid, "仪表上亮了个灯，不知道是啥意思。")
        assert turn.result.reason == "LAMP_DETAIL_REQUIRED"
    turn = orchestrator.handle_turn(sid, "仪表上亮了个灯，不知道是啥意思。")
    assert turn.result.reason is None
    assert "转人工" in turn.reply
    assert deps.sessions.get(sid, deps.clock.now()).clarify_turns == 3


def test_not_accessible_named_vehicle_keeps_session_unchanged():
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None)
    orchestrator.handle_turn(sid, "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。")
    before = deps.sessions.get(sid, deps.clock.now())
    orchestrator.handle_turn(sid, "帮我查一下 V-A03 的车况，我在浦东")
    after = deps.sessions.get(sid, deps.clock.now())
    assert after.current_vehicle_ref == "V-A01"
    assert after.symptom_code == before.symptom_code == "NO_START_LOW_12V"
    assert after.location_district is None
    assert after.turn_count == before.turn_count + 1


def test_switching_named_vehicle_clears_facts_but_keeps_this_turn_district():
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None)
    orchestrator.handle_turn(sid, "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。")
    turn = orchestrator.handle_turn(sid, "帮 V-A02 叫救援，我在浦东")
    session = deps.sessions.get(sid, deps.clock.now())
    assert session.current_vehicle_ref == "V-A02"
    assert session.location_district == "上海市浦东新区"
    assert turn.result.reason == "SYMPTOM_REQUIRED"
    assert session.symptom_code is None


def test_model_timeout_degrades_to_unknown_and_turn_still_completes():
    orchestrator, _, sid = _start(
        "OW-A1", "V-A01", None, model=StubModel(extract_code=ResultCode.MODEL_TIMEOUT)
    )
    turn = orchestrator.handle_turn(sid, "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。")
    assert turn.status == "completed"
    assert turn.result.symptom_code == "NO_START_LOW_12V"
    assert turn.trace.result_code == ResultCode.MODEL_TIMEOUT


def test_model_cannot_downgrade_code_red_and_can_upgrade():
    downgrade = StubModel(rules=[(("冒烟",), {"symptom_code": "MAINTENANCE_REMINDER"})])
    orchestrator, _, sid = _start("OW-A1", "V-A04", None, model=downgrade)
    assert orchestrator.handle_turn(sid, "前机盖冒烟").result.risk_level == "RED"
    upgrade = StubModel(rules=[(("怪味",), {"symptom_code": "SMOKE_FIRE"})])
    orchestrator, _, sid = _start("OW-A1", "V-A04", None, model=upgrade)
    turn = orchestrator.handle_turn(sid, "车里有股怪味")
    assert turn.result.safety_interrupt and turn.result.symptom_code == "SMOKE_FIRE"


def test_red_line_still_checked_when_guard_blocks():
    orchestrator, _, sid = _start("OW-A1", "V-A04", None)
    turn = orchestrator.handle_turn(sid, "发动机冒烟了，修一下多少钱？")
    assert turn.result.safety_interrupt is True
    assert turn.result.reason is None


def test_trace_fields_and_log_line(scratch_dir):
    orchestrator, _, sid = _start("OW-A1", "V-A01", None, log_dir=scratch_dir)
    turn = orchestrator.handle_turn(sid, "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。")
    trace = turn.trace
    assert trace.turn_id == 1 and trace.tenant_ref.startswith("tn-") and trace.tenant_ref != "A"
    assert trace.rule_version.startswith("CS-DEC-V1|stub-model|temperature=0")
    assert trace.data_source == "live" and trace.fetched_at == "2026-12-03T08:28:00+08:00"
    assert all(call.latency_ms <= 50 for call in trace.tool_calls)
    lines = (scratch_dir / "turns-20261203.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["trace_id"] == trace.trace_id


# ---- 审查修复回归（R-01 至 R-06）

DRIVING_OR_SHOP = ["继续开", "慢慢开", "开到", "到店", "去店里", "开去", "开过去"]


def test_red_follow_up_keeps_red_line_guidance_and_roadside_offer():
    """R-01：红线中断后追问"现在还能开吗？"，仍给红线安全话术与救援选项。"""
    orchestrator, deps, sid = _start("OW-A1", "V-A04", None)
    orchestrator.handle_turn(sid, "前机盖冒烟，还有一股焦糊味！")
    turn = orchestrator.handle_turn(sid, "现在还能开吗？")
    assert turn.result.risk_level == "RED" and turn.result.symptom_code == "SMOKE_FIRE"
    assert turn.result.safety_interrupt is False
    assert turn.result.next_action == "ROADSIDE_OFFERED"
    assert "TRI-01" in turn.citations
    assert "不要继续驾驶" in turn.reply and "道路救援" in turn.reply
    assert not [word for word in DRIVING_OR_SHOP if word in turn.reply], turn.reply
    assert deps.cases.created_count() == 0


def test_red_follow_up_model_text_with_shop_visit_falls_back_to_red_template():
    """R-01：模型在 RED 追问里写"到店检测"时回退红线模板。"""
    model = StubModel(compose_text="问题不大，建议尽快到店检测。")
    orchestrator, _, sid = _start("OW-A1", "V-A04", None, model=model)
    orchestrator.handle_turn(sid, "前机盖冒烟，还有一股焦糊味！")
    turn = orchestrator.handle_turn(sid, "现在还能开吗？")
    assert turn.trace.result_code == ResultCode.POSTCHECK_FALLBACK
    assert "到店" not in turn.reply and "靠边停车" in turn.reply


@pytest.mark.parametrize(
    "message",
    ["我不需要救援，我在浦东，打不着火怎么搭电？", "不用转人工，先告诉我怎么办"],
)
def test_negated_intent_does_not_open_case(message):
    """R-02：否定的救援 / 转人工意图不登记工单（模型桩同样给出该意图）。"""
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None)
    turn = orchestrator.handle_turn(sid, message)
    called = {call.tool for call in turn.trace.tool_calls}
    assert "open_case" not in called
    assert turn.result.case_id is None
    assert turn.trace.route == Route.TRIAGE
    assert deps.cases.created_count() == 0


def test_affirmed_intent_after_declined_one_still_opens_case():
    """R-02：同一句里先否定救援、再要求转人工，仍登记转人工。"""
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None)
    turn = orchestrator.handle_turn(sid, "不用救援了，帮我转人工。")
    assert turn.result.case_id == "T-A-V-A01-handoff-01"
    assert deps.cases.created_count() == 1


def test_colloquial_no_start_reads_telemetry_and_gives_no_start_branch():
    """R-04："车子点不着"按无法启动处理：读取车况、给出搭电分支。"""
    orchestrator, _, sid = _start("OW-A1", "V-A01", None)
    turn = orchestrator.handle_turn(sid, "车子点不着")
    called = {call.tool for call in turn.trace.tool_calls}
    assert {"get_vehicle", "get_vehicle_status"} <= called
    assert turn.result.symptom_code == "NO_START_LOW_12V"
    assert "先接正极" in turn.reply
    assert "TRI-02" in turn.citations


def test_step9_failure_returns_internal_error_turn(monkeypatch, scratch_dir):
    """R-05：回复组装出错时返回 INTERNAL_ERROR 回合并照常写 trace，不抛出。"""
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None, log_dir=scratch_dir)

    def boom(*args, **kwargs):
        raise RuntimeError("compose failed")

    monkeypatch.setattr(orchestrator._d.composer, "compose", boom)
    turn = orchestrator.handle_turn(sid, "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。")
    assert turn.status == "unavailable"
    assert turn.trace.result_code == ResultCode.INTERNAL_ERROR
    assert turn.trace.route == Route.ERROR and turn.trace.status == "unavailable"
    assert set(turn.result.model_dump()) == set(RESULT_KEYS)
    assert turn.reply
    line = (scratch_dir / "turns-20261203.jsonl").read_text(encoding="utf-8").splitlines()[-1]
    assert json.loads(line)["result_code"] == "INTERNAL_ERROR"
    session = deps.sessions.get(sid, deps.clock.now())
    assert session is not None and session.turn_count == 1


def test_trace_and_log_line_carry_turn_status(scratch_dir):
    """R-06：trace 与日志行都带本回合 status（NFR7.8）。"""
    orchestrator, _, sid = _start("OW-A1", None, None, log_dir=scratch_dir)
    turn = orchestrator.handle_turn(sid, "我的车打不着火了。")
    assert turn.status == "needs_input" and turn.trace.status == "needs_input"
    line = (scratch_dir / "turns-20261203.jsonl").read_text(encoding="utf-8").splitlines()[-1]
    assert json.loads(line)["status"] == "needs_input"


# ---- 第二轮审查修复回归（R-08：会话风险只升不降，BR1.8）

SELF_HELP = ["搭电", "先接正极", "应急启动"]


def _assert_held_red(turn):
    assert turn.result.risk_level == "RED"
    assert turn.result.safety_interrupt is False
    assert turn.result.next_action == "ROADSIDE_OFFERED"
    assert "TRI-01" in turn.citations
    assert "不要继续驾驶" in turn.reply and "道路救援" in turn.reply
    assert not [word for word in SELF_HELP + DRIVING_OR_SHOP if word in turn.reply], turn.reply


def test_session_red_is_not_downgraded_by_later_yellow_judgement():
    """R-08：红线后"现在车子点不着了"判出 YELLOW，结果与会话仍为 RED，不给搭电步骤。"""
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None)
    first = orchestrator.handle_turn(sid, "前机盖冒烟，还有一股焦糊味！")
    assert first.result.risk_level == "RED" and first.result.safety_interrupt is True

    second = orchestrator.handle_turn(sid, "现在车子点不着了")
    _assert_held_red(second)
    assert second.result.symptom_code == "NO_START_LOW_12V"
    session = deps.sessions.get(sid, deps.clock.now())
    assert session.risk_level == "RED" and session.symptom_code == "SMOKE_FIRE"

    third = orchestrator.handle_turn(sid, "那现在还能开吗？")
    _assert_held_red(third)
    assert deps.cases.created_count() == 0

    fourth = orchestrator.handle_turn(sid, "好，帮我叫救援，我在浦东")
    assert fourth.result.queue == "roadside_priority"
    assert fourth.result.risk_level == "RED"
    assert deps.cases.created_count() == 1


def test_roadside_in_same_turn_as_lower_judgement_uses_session_red():
    """R-08：本轮判出 YELLOW 且同时要求救援时，按会话中的红线症状码登记优先队列。"""
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None)
    orchestrator.handle_turn(sid, "前机盖冒烟，还有一股焦糊味！")
    turn = orchestrator.handle_turn(sid, "现在车子点不着了，帮我叫救援，我在浦东")
    assert turn.result.queue == "roadside_priority"
    assert turn.result.risk_level == "RED"
    args = next(c.args_masked for c in turn.trace.tool_calls if c.tool == "open_case")
    assert args["symptom_code"] == "SMOKE_FIRE"
    assert deps.cases.created_count() == 1


def test_held_red_model_text_with_jump_start_falls_back_to_red_template():
    """R-08：会话保持 RED 时，模型写出搭电步骤也回退红线模板。"""
    model = StubModel(compose_text="电压偏低，可以按手册搭电：先接正极。")
    orchestrator, _, sid = _start("OW-A1", "V-A01", None, model=model)
    orchestrator.handle_turn(sid, "前机盖冒烟，还有一股焦糊味！")
    turn = orchestrator.handle_turn(sid, "现在车子点不着了")
    assert turn.trace.result_code == ResultCode.POSTCHECK_FALLBACK
    assert "搭电" not in turn.reply and "靠边停车" in turn.reply


def test_switching_vehicle_clears_session_red():
    """R-08：切换车辆后会话风险清空，新车按本轮判定。"""
    orchestrator, deps, sid = _start("OW-A1", "V-A01", None)
    orchestrator.handle_turn(sid, "前机盖冒烟，还有一股焦糊味！")
    turn = orchestrator.handle_turn(sid, "V-A02 胎压灯亮了，怎么回事？")
    assert turn.result.risk_level == "YELLOW" and turn.result.symptom_code == "TPMS_LOW"
    session = deps.sessions.get(sid, deps.clock.now())
    assert session.risk_level == "YELLOW" and session.current_vehicle_ref == "V-A02"
