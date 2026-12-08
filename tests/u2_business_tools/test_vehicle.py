"""车辆服务的测试：BR2.1、BR2.2，FR7.1、FR7.3。"""

from __future__ import annotations

import pytest

from autocs_tools.models import NOT_ACCESSIBLE_MESSAGE, ToolContext, ToolFailure
from autocs_tools.services.vehicle import VehicleService


def test_owner_reads_own_vehicle_with_masked_vin(
    vehicle_service: VehicleService, owner_context: ToolContext
) -> None:
    public = vehicle_service.get_vehicle(owner_context.to_actor(), "V-A01")
    assert public.vehicle_ref == "V-A01"
    assert public.brand == "XX"
    assert public.vin_masked == "****5678"
    assert public.powertrain == "ICE" and public.odometer_km == 58200


@pytest.mark.parametrize("vehicle_ref", ["V-A03", "V-B01", "V-Z99"])
def test_other_and_missing_vehicles_return_same_not_accessible(
    vehicle_service: VehicleService, owner_context: ToolContext, vehicle_ref: str
) -> None:
    with pytest.raises(ToolFailure) as caught:
        vehicle_service.get_vehicle(owner_context.to_actor(), vehicle_ref)
    assert caught.value.error.code == "NOT_ACCESSIBLE"
    assert caught.value.error.message == NOT_ACCESSIBLE_MESSAGE
