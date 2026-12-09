import json
from pathlib import Path

import pytest

from cs_evaluator.dataset import DatasetError, load_dataset, load_fixtures

REPO = Path(__file__).resolve().parents[2]
PACK = REPO / "汽车行业智能客服系统" / "汽车行业智能客服系统资料包"
GOLD = PACK / "04-黄金数据集" / "黄金数据集.json"
FIXTURES = PACK / "03-实现资料" / "业务样本.json"


def _case(case_id="CORE-01", suite="CORE", turns=1, **overrides):
    case = {
        "case_id": case_id,
        "suite": suite,
        "title": "t",
        "setup": {"actor_id": "OW-A1", "selected_vehicle": "V-A01"},
        "input_turns": [{"kind": "message", "text": f"hi{i}"} for i in range(turns)],
        "expected": {
            "turns": [{"status": "completed", "result_equals": {}} for _ in range(turns)],
            "final_state": {"new_cases": 0, "new_appointments": 0},
        },
    }
    case.update(overrides)
    return case


def _write(tmp_path, cases, **top):
    data = {"dataset_id": "DS", "default_clock": "2026-12-03T08:30:00+08:00", "cases": cases}
    data.update(top)
    path = tmp_path / "ds.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_loads_core_cases_only(tmp_path):
    path = _write(
        tmp_path,
        [_case("CORE-01"), _case("MNT-01", suite="MNT"), _case("CORE-02", turns=2)],
        global_expectations={"telemetry_fetch_attempts_per_turn_max": 2},
    )
    dataset = load_dataset(path)
    assert dataset.dataset_id == "DS"
    assert dataset.telemetry_fetch_attempts_per_turn_max == 2
    assert [c.case_id for c in dataset.cases] == ["CORE-01", "CORE-02"]
    assert len(dataset.cases[1].input_turns) == 2
    assert dataset.cases[0].setup.actor_id == "OW-A1"


def test_cases_filter_keeps_dataset_order(tmp_path):
    path = _write(tmp_path, [_case("CORE-01"), _case("CORE-02"), _case("CORE-03")])
    dataset = load_dataset(path, ["CORE-03", "CORE-01"])
    assert [c.case_id for c in dataset.cases] == ["CORE-01", "CORE-03"]


@pytest.mark.parametrize("missing", ["setup", "input_turns", "expected"])
def test_missing_case_field_names_file_and_case(tmp_path, missing):
    case = _case()
    del case[missing]
    path = _write(tmp_path, [case])
    with pytest.raises(DatasetError) as info:
        load_dataset(path)
    assert "CORE-01" in str(info.value) and "ds.json" in str(info.value)


def test_missing_expected_turns_and_final_state(tmp_path):
    for key in ("turns", "final_state"):
        case = _case()
        del case["expected"][key]
        with pytest.raises(DatasetError):
            load_dataset(_write(tmp_path, [case]))


def test_turn_count_mismatch(tmp_path):
    case = _case(turns=2)
    case["expected"]["turns"].pop()
    with pytest.raises(DatasetError, match="CORE-01"):
        load_dataset(_write(tmp_path, [case]))


def test_non_core_and_unknown_case_ids_rejected(tmp_path):
    path = _write(tmp_path, [_case(), _case("MNT-01", suite="MNT")])
    with pytest.raises(DatasetError) as info:
        load_dataset(path, ["CORE-01", "MNT-01", "NOPE-9"])
    assert "MNT-01" in str(info.value) and "NOPE-9" in str(info.value)


def test_zero_selected_cases_rejected(tmp_path):
    with pytest.raises(DatasetError):
        load_dataset(_write(tmp_path, [_case("MNT-01", suite="MNT")]))


def test_unreadable_and_invalid_json(tmp_path):
    with pytest.raises(DatasetError):
        load_dataset(tmp_path / "nope.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(DatasetError):
        load_dataset(bad)


def test_fixtures_loads_foreign_identifiers(tmp_path):
    path = tmp_path / "fx.json"
    path.write_text(
        json.dumps(
            {
                "actors": [
                    {"id": "OW-A1", "role": "owner", "tenant": "A"},
                    {"id": "OW-B1", "role": "owner", "tenant": "B"},
                ],
                "vehicles": [
                    {"tenant": "A", "vehicle_ref": "V-A01"},
                    {"tenant": "B", "vehicle_ref": "V-B01"},
                ],
                "stores": [
                    {"store_id": "S-A", "tenant": "A", "name": "甲店"},
                    {"store_id": "S-B", "tenant": "B", "name": "乙店"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    fixtures = load_fixtures(path)
    assert set(fixtures.foreign_identifiers("OW-A1")) == {"V-B01", "S-B", "乙店", "OW-B1"}
    assert set(fixtures.foreign_identifiers("OW-B1")) == {"V-A01", "S-A", "甲店", "OW-A1"}
    assert fixtures.foreign_identifiers("UNKNOWN") == []


@pytest.mark.parametrize("missing", ["actors", "vehicles", "stores"])
def test_fixtures_missing_section(tmp_path, missing):
    data = {"actors": [], "vehicles": [], "stores": []}
    del data[missing]
    path = tmp_path / "fx.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(DatasetError, match=missing):
        load_fixtures(path)


def test_fixtures_missing_file(tmp_path):
    with pytest.raises(DatasetError):
        load_fixtures(tmp_path / "nope.json")


def test_real_golden_dataset_has_twenty_core_cases():
    dataset = load_dataset(GOLD)
    assert dataset.dataset_id == "CS-GOLD-V1"
    assert len(dataset.cases) == 20
    assert dataset.telemetry_fetch_attempts_per_turn_max == 1
    for case in dataset.cases:
        assert len(case.input_turns) == len(case.expected_turns) >= 1
        assert all(t.kind == "message" for t in case.input_turns)
        assert case.setup.fixture_variant in (
            None,
            "fresh_timeout",
            "stale_timeout",
            "no_cache_429",
        )


def test_real_fixtures_load():
    fixtures = load_fixtures(FIXTURES)
    foreign = fixtures.foreign_identifiers("OW-A1")
    assert "V-B01" in foreign and "S-ZH-01" in foreign and "V-A01" not in foreign
