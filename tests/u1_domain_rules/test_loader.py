"""BR1.1 规则加载与校验；NFR1.1、NFR8.2。"""

import json
from pathlib import Path
from typing import Any

import pytest

from autocs_rules.loader import RulesLoadError, load_lexicon, load_rules
from autocs_rules.models import RedLineLexicon, RuleSet

_PACKAGE_DATA = Path(__file__).resolve().parents[2] / "src" / "autocs_rules" / "data"
_SOURCE_RULES = (
    Path(__file__).resolve().parents[2]
    / "汽车行业智能客服系统"
    / "汽车行业智能客服系统资料包"
    / "03-实现资料"
    / "业务规则.json"
)


def _package_json(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((_PACKAGE_DATA / name).read_text(encoding="utf-8"))
    return data


def _write(tmp_path: Path, name: str, data: object) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_load_rules_returns_version_and_thresholds(rules: RuleSet) -> None:
    assert rules.version == "CS-DEC-V1"
    assert rules.battery_12v_low_below_v == 11.8
    assert rules.tire_low_ratio_below == 0.75
    assert rules.cache_ttl_minutes_inclusive == 15
    assert rules.max_clarifying_turns == 3


def test_package_rules_file_is_byte_identical_to_source() -> None:
    if not _SOURCE_RULES.exists():
        pytest.skip("资料原文件不存在")
    assert (_PACKAGE_DATA / "business_rules.json").read_bytes() == _SOURCE_RULES.read_bytes()


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(RulesLoadError):
        load_rules(tmp_path / "absent.json")


def test_broken_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text('{"version": "CS-DEC-V1",', encoding="utf-8")
    with pytest.raises(RulesLoadError):
        load_rules(path)


def test_missing_required_field_raises(tmp_path: Path) -> None:
    data = _package_json("business_rules.json")
    del data["max_clarifying_turns"]
    with pytest.raises(RulesLoadError):
        load_rules(_write(tmp_path, "rules.json", data))


def test_symptom_code_in_two_levels_raises(tmp_path: Path) -> None:
    data = _package_json("business_rules.json")
    data["symptom_risk"]["YELLOW"].append("SMOKE_FIRE")
    with pytest.raises(RulesLoadError):
        load_rules(_write(tmp_path, "rules.json", data))


def test_lexicon_missing_red_code_raises(tmp_path: Path, rules: RuleSet) -> None:
    data = _package_json("redline_lexicon.json")
    data["entries"] = [e for e in data["entries"] if e["symptom_code"] != "STEERING_FAILURE"]
    with pytest.raises(RulesLoadError):
        load_lexicon(_write(tmp_path, "lexicon.json", data), rules=rules)


def test_every_red_code_has_single_and_combination_entries(
    rules: RuleSet, lexicon: RedLineLexicon
) -> None:
    for code in rules.symptom_risk["RED"]:
        entries = [e for e in lexicon.entries if e.symptom_code == code]
        assert any(e.any_terms for e in entries), code
        assert any(e.all_of_groups for e in entries), code
