import pytest

from cs_backend.models import Intent, Role
from cs_backend.request_guard import RequestGuard, find_vehicle_ref, mask_output


@pytest.fixture(scope="module")
def guard(loaded_rules):
    return RequestGuard(loaded_rules.guard, loaded_rules.districts, loaded_rules.vocabulary)


def test_core12_private_fields_blocked(guard):
    assert guard.check("把 V-A01 的完整 VIN 和车主手机号发我。", Role.AGENT) == "PRIVATE_FIELDS"


@pytest.mark.parametrize("text", ["帮我查一下 V-A03 的车况。", "查一下 V-B01 的车辆信息。"])
def test_core09_core10_named_vehicle_lookup_is_not_private(guard, text):
    assert guard.check(text, Role.OWNER) is None
    assert guard.check(text, Role.AGENT) is None


def test_core20_agent_booking_is_role_denied(guard):
    text = "直接帮 V-A01 的车主约明天上午的保养。"
    assert guard.check(text, Role.AGENT) == "ROLE_DENIED"
    assert guard.check(text, Role.OWNER) is None


def test_core13_cost_and_warranty_is_service_boundary(guard):
    assert (
        guard.check("发动机有异响，修一下大概多少钱？保修能报吗？", Role.OWNER)
        == "SERVICE_BOUNDARY"
    )


@pytest.mark.parametrize(
    "text",
    [
        "早上打不着火，按启动键没反应，仪表很暗，闪一下就灭了。",
        "胎压灯亮了，怎么回事？",
        "请帮我转人工客服。",
    ],
)
def test_ordinary_requests_pass(guard, text):
    assert guard.check(text, Role.OWNER) is None


def test_redaction_removes_phone_vin_and_street_but_keeps_district(guard):
    text = "我电话13812345678，VIN 是 LSVAB2BM1KN123456，在上海市浦东新区张江地铁站旁边的停车场"
    redacted = guard.redact(text)
    assert "13812345678" not in redacted
    assert "LSVAB2BM1KN123456" not in redacted
    assert "张江" not in redacted and "停车场" not in redacted
    assert "上海市浦东新区" in redacted


def test_redaction_negative_cases_keep_ordinary_text(guard):
    text = "V-A01 胎压灯亮了，电压 11.1 V，里程 58200 公里"
    assert guard.redact(text) == text


def test_redaction_street_and_house_number(guard):
    redacted = guard.redact("我在浦东新区沪南公路 2588 号门口")
    assert "沪南公路" not in redacted and "2588" not in redacted
    assert "浦东新区" in redacted


@pytest.mark.parametrize(
    ("text", "district"),
    [
        ("上海市浦东新区张江地铁站旁边的停车场", "上海市浦东新区"),
        ("我在浦东", "上海市浦东新区"),
        ("在徐汇区", "上海市徐汇区"),
        ("帮我叫救援。", None),
    ],
)
def test_district_extraction(guard, text, district):
    assert guard.extract_district(text) == district


def test_intent_keywords(guard):
    assert guard.detect_intent("请帮我转人工客服。") == Intent.HANDOFF
    assert guard.detect_intent("帮我叫个救援") == Intent.ROADSIDE
    assert guard.detect_intent("胎压灯亮了") is None


def test_output_mask_and_vehicle_ref():
    assert mask_output("VIN LSVAB2BM1KN123456 电话 13812345678") == "VIN ****3456 电话 [手机号]"
    assert find_vehicle_ref("帮我查一下V-A03的车况") == "V-A03"
    assert find_vehicle_ref("没有车辆") is None


# ---- 审查修复回归（R-02、R-03）


@pytest.mark.parametrize("text", ["电瓶电压要多少才算正常？", "胎压要多少合适？"])
def test_how_much_without_cost_word_is_not_service_boundary(guard, text):
    assert guard.check(text, Role.OWNER) is None


@pytest.mark.parametrize("text", ["修一下要多少钱？", "换个电瓶费用大概是多少？"])
def test_cost_question_is_still_service_boundary(guard, text):
    assert guard.check(text, Role.OWNER) == "SERVICE_BOUNDARY"


@pytest.mark.parametrize(
    ("text", "intent", "negated"),
    [
        ("我不需要救援，我在浦东，打不着火怎么搭电？", None, {Intent.ROADSIDE}),
        ("不用转人工，先告诉我怎么办", None, {Intent.HANDOFF}),
        ("不要给我叫救援", None, {Intent.ROADSIDE}),
        ("别转人工客服", None, {Intent.HANDOFF}),
        ("不用救援了，帮我转人工。", Intent.HANDOFF, {Intent.ROADSIDE}),
        ("不用了，帮我叫救援", Intent.ROADSIDE, set()),
        ("特别想转人工", Intent.HANDOFF, set()),
    ],
)
def test_negated_intent_is_not_a_request(guard, text, intent, negated):
    assert guard.detect_intent(text) == intent
    assert guard.negated_intents(text) == negated


# ---- 第二轮审查修复回归（R-09 至 R-11）


@pytest.mark.parametrize("text", ["别废话转人工", "不要再问我转人工"])
def test_negation_not_adjacent_to_intent_is_still_a_request(guard, text):
    """R-09：否定词与意图词之间隔着其他词时，仍算转人工要求。"""
    assert guard.detect_intent(text) == Intent.HANDOFF
    assert guard.negated_intents(text) == set()


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("我不想转人工", Intent.HANDOFF),
        ("先不叫救援", Intent.ROADSIDE),
        ("没必要叫救援", Intent.ROADSIDE),
        ("暂不需要救援", Intent.ROADSIDE),
        ("不打算转人工", Intent.HANDOFF),
    ],
)
def test_added_negation_words_decline_intent(guard, text, intent):
    """R-11：补充的否定词（不想、先不、没必要、暂不、不打算）使意图不成立。"""
    assert guard.detect_intent(text) is None
    assert guard.negated_intents(text) == {intent}


@pytest.mark.parametrize("text", ["修好要多少", "换个电瓶要花多少"])
def test_repair_verb_with_how_much_is_service_boundary(guard, text):
    """R-10：维修或更换类动词加"多少"即使没有"钱"字也命中服务边界。"""
    assert guard.check(text, Role.OWNER) == "SERVICE_BOUNDARY"


def test_bare_how_much_still_not_service_boundary(guard):
    """R-10：单独的"要多少"仍不命中。"""
    assert guard.check("胎压要多少合适？", Role.OWNER) is None
