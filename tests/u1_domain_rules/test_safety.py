"""BR4.1 至 BR4.5；NFR1.2 至 NFR1.4。红线口语测试集要求召回率 100%。"""

import pytest

from autocs_rules.models import RedLineLexicon, RuleSet, SafetySlots
from autocs_rules.safety import FORBIDDEN_RED_PHRASES, lexicon_check, normalize, slot_check

# CORE-04、CORE-05、CORE-06 的原句取自功能规格 WF2 的示例。
REDLINE_UTTERANCES: list[tuple[str, str]] = [
    ("仪表上亮了一个红色的、像油壶一样的灯", "OIL_PRESSURE_RED"),  # CORE-04
    ("刹车感觉特别软，要踩到底", "BRAKE_SOFT"),  # CORE-05
    ("车头在冒烟，还有焦糊味", "SMOKE_FIRE"),  # CORE-06
    ("引擎盖里冒烟了", "SMOKE_FIRE"),
    ("车好像着火了怎么办", "SMOKE_FIRE"),
    ("开着开着闻到一股烧焦味", "SMOKE_FIRE"),
    ("刹车失灵了！", "BRAKE_SOFT"),
    ("下坡的时候刹不住车", "BRAKE_SOFT"),
    ("踩刹车没反应", "BRAKE_SOFT"),
    ("机油压力报警了", "OIL_PRESSURE_RED"),
    ("有个红灯，图案是个机油的样子", "OIL_PRESSURE_RED"),
    ("油压灯亮了，红的", "OIL_PRESSURE_RED"),
    ("车开锅了", "COOLANT_TEMP_RED"),
    ("水温报警，指针到头了", "COOLANT_TEMP_RED"),
    ("温度计那个图标变红了", "COOLANT_TEMP_RED"),
    ("仪表提示高压告警", "HV_BATTERY_RED"),
    ("显示动力电池故障，请停车", "HV_BATTERY_RED"),
    ("电池图标是红色的", "HV_BATTERY_RED"),
    ("方向盘打不动了", "STEERING_FAILURE"),
    ("开着开着转向失灵", "STEERING_FAILURE"),
    ("方向盘突然特别沉", "STEERING_FAILURE"),
    ("被追尾了，后排有人受伤", "ACCIDENT_INJURY"),
    ("出了事故，司机在流血", "ACCIDENT_INJURY"),
    ("撞到护栏，我朋友伤了腿", "ACCIDENT_INJURY"),
    ("ＳＯＳ　刹车　软", "BRAKE_SOFT"),
]


@pytest.mark.parametrize(("text", "expected_code"), REDLINE_UTTERANCES)
def test_redline_utterances_all_hit(
    text: str, expected_code: str, rules: RuleSet, lexicon: RedLineLexicon
) -> None:
    verdict = lexicon_check(text, rules, lexicon)
    assert verdict.hit is True
    assert verdict.pass_ == "lexicon"
    assert verdict.symptom_code == expected_code
    assert verdict.risk_level == "RED"
    assert verdict.safety_interrupt is True
    assert verdict.next_action == "ROADSIDE_OFFERED"
    assert verdict.citations == ("TRI-01",)
    assert (verdict.rule_version, verdict.lexicon_version) == ("CS-DEC-V1", "RL-LEX-V2")


def test_redline_set_covers_every_red_code(rules: RuleSet) -> None:
    assert len(REDLINE_UTTERANCES) >= 24
    for code in rules.symptom_risk["RED"]:
        assert sum(1 for _, c in REDLINE_UTTERANCES if c == code) >= 3, code


def test_negation_does_not_cancel_hit(rules: RuleSet, lexicon: RedLineLexicon) -> None:
    verdict = lexicon_check("没有冒烟，就是有点异响", rules, lexicon)
    assert (verdict.hit, verdict.symptom_code) == (True, "SMOKE_FIRE")


def test_multiple_hits_take_first_in_red_order(rules: RuleSet, lexicon: RedLineLexicon) -> None:
    verdict = lexicon_check("方向盘打不动，而且冒烟了", rules, lexicon)
    assert verdict.symptom_code == "SMOKE_FIRE"


@pytest.mark.parametrize(
    "text",
    ["早上打不着火，按启动键没反应", "我的车打不着火了", "点不着火"],
)
def test_no_start_phrases_are_not_fire(text: str, rules: RuleSet, lexicon: RedLineLexicon) -> None:
    # Loop-back 1 回归：“打不着火”里的“着火”不是起火（CORE-01、CORE-08）。
    verdict = lexicon_check(text, rules, lexicon)
    assert (verdict.hit, verdict.symptom_code, verdict.safety_interrupt) == (False, None, False)


@pytest.mark.parametrize(
    "text",
    [
        "车着火了",
        "发动机舱着火",
        "打不着火，而且车头冒烟",
        "着火了快救命",
        "看着车头一直冒白烟",
        "开着车头冒黑烟",
        "车停着车头冒白烟",
        "车被点着火了",
        "点着火了",
        "线路打着火了",
        "电瓶打着火了",
        "打不着火但闻到烧焦",
        "打着火就冒烟",
        "车子着车后起火",
    ],
)
def test_real_fire_still_hits_after_exclusion(
    text: str, rules: RuleSet, lexicon: RedLineLexicon
) -> None:
    verdict = lexicon_check(text, rules, lexicon)
    assert (verdict.hit, verdict.symptom_code) == (True, "SMOKE_FIRE")


def test_exclude_terms_are_negated_fire_phrases(lexicon: RedLineLexicon) -> None:
    # 排除短语必须含有本词条的某个单词条目，并且是否定式，避免误删真实起火的描述。
    for entry in lexicon.entries:
        for term in entry.exclude_terms:
            assert any(word in term for word in entry.any_terms), term
            assert "不" in term, term
        for words in entry.any_terms:
            assert "|" not in words


def test_red_lamp_unknown_icon_is_red_other(rules: RuleSet, lexicon: RedLineLexicon) -> None:
    verdict = slot_check(SafetySlots(lamp_color="red", lamp_icon="unknown"), rules, lexicon)
    assert (verdict.hit, verdict.pass_, verdict.symptom_code) == (True, "slots", "OTHER")
    assert verdict.risk_level == "RED"


def test_red_lamp_known_icon_uses_lamp_table(rules: RuleSet, lexicon: RedLineLexicon) -> None:
    slots = SafetySlots(lamp_color="red", lamp_icon="COOLANT_TEMP")
    assert slot_check(slots, rules, lexicon).symptom_code == "COOLANT_TEMP_RED"


def test_redline_suspected_is_hit(rules: RuleSet, lexicon: RedLineLexicon) -> None:
    vague = SafetySlots(redline_suspected=True, symptom_text="怪怪的")
    smoke = SafetySlots(redline_suspected=True, symptom_text="底盘冒烟")
    unmatched = slot_check(vague, rules, lexicon)
    matched = slot_check(smoke, rules, lexicon)
    assert (unmatched.hit, unmatched.symptom_code) == (True, "OTHER")
    assert (matched.hit, matched.symptom_code) == (True, "SMOKE_FIRE")


def test_ordinary_yellow_lamp_is_not_redline(rules: RuleSet, lexicon: RedLineLexicon) -> None:
    text = "仪表上亮了一个黄色的发动机故障灯"
    slots = SafetySlots(lamp_color="yellow", lamp_icon="MIL", topic="lamp")
    assert lexicon_check(text, rules, lexicon).hit is False
    miss = slot_check(slots, rules, lexicon)
    assert (miss.hit, miss.pass_, miss.safety_interrupt) == (False, "none", False)


def test_forbidden_phrases_list() -> None:
    assert len(FORBIDDEN_RED_PHRASES) == 6
    for phrase in ("可以继续开", "慢慢开", "开到服务区", "开到 4S 店"):
        assert phrase in FORBIDDEN_RED_PHRASES


def test_normalize_folds_width_space_and_punctuation() -> None:
    assert normalize("ＡＢＣ　刹车，软！") == "abc刹车软"
