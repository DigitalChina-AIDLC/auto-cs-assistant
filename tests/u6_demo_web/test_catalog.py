"""BR6.1：catalog.js 与演示夹具 cs_demo_v1.json 一致（编号、角色、租户、车型、画像）。"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL_ACTORS = ["OW-A1", "OW-A2", "CS-A", "SA-A", "OW-B1"]
ORIGINAL_VEHICLES = {"V-A01", "V-A02", "V-A03", "V-A04", "V-B01"}


def _generator() -> ModuleType:
    spec = importlib.util.spec_from_file_location("gen_demo_catalog",
                                                  ROOT / "scripts" / "gen_demo_catalog.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def fixture_data() -> Any:
    """演示页对应的是演示夹具（演示机设置 AUTOCS_FIXTURE=demo）。"""
    from autocs_tools.fixture import DEMO_FIXTURE_FILE, load_fixture_file

    return load_fixture_file(DEMO_FIXTURE_FILE)


@pytest.fixture(scope="module")
def catalog(web_dir: Path) -> dict[str, Any]:
    source = (web_dir / "catalog.js").read_text(encoding="utf-8")
    match = re.search(r"const AUTOCS_CATALOG = (\{.*?\n\});", source, re.S)
    assert match is not None
    parsed: dict[str, Any] = json.loads(match.group(1))
    return parsed


def test_catalog_file_is_generated_from_fixture(web_dir: Path) -> None:
    assert (web_dir / "catalog.js").read_text(encoding="utf-8") == _generator().render()


def test_actors_match_fixture(catalog: dict[str, Any], fixture_data: Any) -> None:
    expected = [(a["id"], a["role"], a["tenant"]) for a in fixture_data.actors]
    actual = [(a["id"], a["role"], a["tenant"]) for a in catalog["actors"]]
    assert actual == expected
    assert [a[0] for a in actual][:5] == ORIGINAL_ACTORS  # 黄金数据集依赖的身份保持不变


def test_vehicles_match_fixture(catalog: dict[str, Any], fixture_data: Any) -> None:
    expected = {v.vehicle_ref: (v.tenant, v.model) for v in fixture_data.vehicles.values()}
    actual = {v["vehicle_ref"]: (v["tenant"], v["model"]) for v in catalog["vehicles"]}
    assert actual == expected
    assert ORIGINAL_VEHICLES <= set(actual)


def test_every_actor_has_a_name_and_profile(catalog: dict[str, Any]) -> None:
    for actor in catalog["actors"]:
        assert actor["display_name"]
        assert actor["profile"]["full_name"] and actor["profile"]["city"]
        assert "A" not in actor["display_name"].split() and "车主A" not in actor["display_name"]


def test_owner_vehicles_belong_to_known_owners(catalog: dict[str, Any]) -> None:
    owners = {a["id"]: a["tenant"] for a in catalog["actors"] if a["role"] == "owner"}
    for vehicle in catalog["vehicles"]:
        assert owners[vehicle["owner_id"]] == vehicle["tenant"]
        assert vehicle["plate"] and vehicle["color"]


def test_profiles_hold_no_full_phone_numbers(catalog: dict[str, Any]) -> None:
    text = json.dumps(catalog, ensure_ascii=False)
    assert re.search(r"1[3-9]\d{9}", text) is None
