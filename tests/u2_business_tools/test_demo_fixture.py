"""演示夹具 cs_demo_v1.json：默认不启用；启用后原有身份和车辆不变，新增数据合法。"""

from __future__ import annotations

import hashlib
from importlib import resources
from pathlib import Path

import pytest

from autocs_evaluator.cli import main as eval_main
from autocs_tools.fixture import (
    DEMO_FIXTURE_FILE,
    FIXTURE_FILE,
    FixtureError,
    load_fixture,
    load_fixture_file,
)

ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "汽车行业智能客服系统" / "汽车行业智能客服系统资料包"
SAMPLE = PACKAGE_DIR / "03-实现资料" / "业务样本.json"


def test_default_fixture_is_byte_identical_to_the_sample() -> None:
    if not SAMPLE.is_file():
        pytest.skip("资料包不在仓库中")
    packaged = resources.files("autocs_tools").joinpath("data", FIXTURE_FILE).read_bytes()
    assert hashlib.sha256(packaged).digest() == hashlib.sha256(SAMPLE.read_bytes()).digest()


def test_default_is_original_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AUTOCS_FIXTURE", raising=False)
    assert len(load_fixture().actors) == 5


def test_demo_choice_loads_demo_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTOCS_FIXTURE", "demo")
    data = load_fixture()
    assert len(data.actors) > 5 and len(data.vehicles) > 5


def test_unknown_choice_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTOCS_FIXTURE", "prod")
    with pytest.raises(FixtureError):
        load_fixture()


def test_demo_keeps_original_actors_and_vehicles() -> None:
    original = load_fixture_file(FIXTURE_FILE)
    demo = load_fixture_file(DEMO_FIXTURE_FILE)
    assert [(a["id"], a["role"], a["tenant"]) for a in original.actors] == [
        (a["id"], a["role"], a["tenant"]) for a in demo.actors[:5]
    ]
    for ref, vehicle in original.vehicles.items():
        assert demo.vehicles[ref] == vehicle
        assert demo.statuses[ref] == original.statuses[ref]


def test_demo_vehicle_owners_exist_in_same_tenant() -> None:
    demo = load_fixture_file(DEMO_FIXTURE_FILE)
    owners = {a["id"]: a["tenant"] for a in demo.actors if a["role"] == "owner"}
    for vehicle in demo.vehicles.values():
        assert owners[str(vehicle.owner_id)] == vehicle.tenant


def test_evaluator_refuses_demo_fixture() -> None:
    code = eval_main(["--dataset", "x.json"], environ={"AUTOCS_FIXTURE": "demo"})
    assert code == 2
