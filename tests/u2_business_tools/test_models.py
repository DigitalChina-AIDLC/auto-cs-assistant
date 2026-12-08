"""数据模型与入参 schema 的测试：BR1.2、BR2.2。"""

from __future__ import annotations

from typing import Any

import pytest

from autocs_tools.models import ToolFailure, Vehicle, VehiclePublic
from autocs_tools.schemas import TOOL_DEFINITIONS, validate_args


def test_schema_constants_match_source_definitions(
    source_tools: dict[str, dict[str, Any]],
) -> None:
    source = source_tools
    for tool in TOOL_DEFINITIONS:
        assert tool["inputSchema"] == source[tool["name"]]["inputSchema"]
        assert tool["description"] == source[tool["name"]]["description"]
        assert tool["annotations"] == source[tool["name"]]["annotations"]
    assert [tool["name"] for tool in TOOL_DEFINITIONS] == [
        "get_vehicle",
        "get_vehicle_status",
        "open_case",
    ]


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("get_vehicle", {}),
        ("open_case", {"vehicle_ref": "V-A01", "category": "roadside", "risk_hint": "RED"}),
        ("open_case", {"vehicle_ref": "V-A01", "category": "repair"}),
        ("open_case", {"vehicle_ref": "V-A01", "category": "handoff", "steps_tried": "重启"}),
        ("get_vehicle_status", {"vehicle_ref": ""}),
    ],
    ids=["missing-ref", "extra-risk-hint", "bad-enum", "steps-not-array", "empty-ref"],
)
def test_invalid_arguments_are_rejected(tool: str, args: dict[str, Any]) -> None:
    with pytest.raises(ToolFailure) as caught:
        validate_args(tool, args)
    assert caught.value.error.code == "INVALID_ARGUMENT"


def test_valid_open_case_arguments_pass() -> None:
    args = {
        "vehicle_ref": "V-A04",
        "category": "roadside",
        "symptom_code": "SMOKE_FIRE",
        "location_district": "上海市浦东新区",
        "steps_tried": ["靠边停车"],
    }
    assert validate_args("open_case", args) == args


def test_vehicle_public_excludes_private_fields() -> None:
    vehicle = Vehicle(
        vehicle_ref="V-A01",
        tenant="A",
        owner_id="OW-A1",
        brand="XX",
        model="XX 轿车",
        model_year=2021,
        powertrain="ICE",
        vin_masked="****5678",
        warranty_status="整车质保期外，三电不适用",
        odometer_km=58200,
        telemetry_consent=True,
        home_store="S-PD-01",
        recommended_tire_bar=2.3,
    )
    public = vehicle.to_public().model_dump()
    assert "owner_id" not in public and "home_store" not in public and "tenant" not in public
    assert not any("phone" in name for name in public)
    assert set(public) == set(VehiclePublic.model_fields)
    assert public["vin_masked"] == "****5678"
