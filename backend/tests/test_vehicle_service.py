from datetime import timedelta

import pytest

from cs_backend.models import DataSource
from cs_backend.vehicle_service import ToolArgumentError, VehicleService
from tests.conftest import make_ctx


def _classify(now, fetched_at):
    """数据访问层测试用的时效判定（真实实现在 SafetyTriage，Step 8 另测）。"""
    return DataSource.CACHE if now - fetched_at <= timedelta(minutes=15) else DataSource.HISTORICAL


@pytest.fixture
def service(fixtures, tool_schemas):
    return VehicleService(fixtures, tool_schemas, _classify)


def test_owner_gets_own_vehicle_without_full_vin(service, fixtures):
    lookup = service.get_vehicle(make_ctx("OW-A1", fixtures), {"vehicle_ref": "V-A01"})
    assert lookup.code == "OK"
    public = lookup.vehicle.public_view()
    assert public["vin_masked"] == "****5678"
    assert public["powertrain"] == "ICE"
    assert "owner_id" not in public and "tenant_id" not in public


@pytest.mark.parametrize(
    ("actor", "ref"),
    [("OW-A1", "V-A03"), ("CS-A", "V-B01"), ("OW-A1", "V-ZZZ")],
)
def test_other_owner_cross_tenant_and_unknown_are_not_accessible(service, fixtures, actor, ref):
    lookup = service.get_vehicle(make_ctx(actor, fixtures), {"vehicle_ref": ref})
    assert lookup.code == "NOT_ACCESSIBLE"
    assert lookup.vehicle is None


def test_agent_can_read_same_tenant_vehicle(service, fixtures):
    assert service.get_vehicle(make_ctx("CS-A", fixtures), {"vehicle_ref": "V-A01"}).code == "OK"


def test_status_without_consent_returns_consent_required(service, fixtures):
    fetch = service.get_vehicle_status(make_ctx("OW-A2", fixtures), {"vehicle_ref": "V-A03"})
    assert fetch.reading.reason == "CONSENT_REQUIRED"
    assert fetch.reading.source == DataSource.NONE
    assert fetch.reading.snapshot is None


def test_live_status_for_v_a01(service, fixtures):
    fetch = service.get_vehicle_status(make_ctx("OW-A1", fixtures), {"vehicle_ref": "V-A01"})
    assert fetch.upstream_code == "OK"
    assert fetch.reading.source == DataSource.LIVE
    assert fetch.reading.snapshot.battery_12v_v == 11.1
    assert fetch.reading.snapshot.fetched_at.isoformat() == "2026-12-03T08:28:00+08:00"


@pytest.mark.parametrize(
    ("variant", "source", "fetched", "reason", "upstream"),
    [
        ("fresh_timeout", DataSource.CACHE, "2026-12-03T08:15:00+08:00", None, "TIMEOUT"),
        ("stale_timeout", DataSource.HISTORICAL, "2026-12-03T08:14:00+08:00", "STALE", "TIMEOUT"),
        ("no_cache_429", DataSource.NONE, None, "RATE_LIMITED", "RATE_LIMITED"),
    ],
)
def test_status_variants_degrade(service, fixtures, variant, source, fetched, reason, upstream):
    ctx = make_ctx("OW-A1", fixtures, variant=variant)
    fetch = service.get_vehicle_status(ctx, {"vehicle_ref": "V-A01"})
    assert fetch.reading.source == source
    assert fetch.reading.reason == reason
    assert fetch.upstream_code == upstream
    if fetched is None:
        assert fetch.reading.snapshot is None
    else:
        assert fetch.reading.snapshot.fetched_at.isoformat() == fetched
        assert fetch.reading.snapshot.battery_12v_v == 11.1


@pytest.mark.parametrize(
    "args",
    [{"vehicle_ref": "V-A01", "tenant": "B"}, {}, {"vehicle_ref": ""}, {"vehicle_ref": 1}],
)
def test_tool_arguments_follow_mcp_input_schema(service, fixtures, args):
    with pytest.raises(ToolArgumentError):
        service.get_vehicle(make_ctx("OW-A1", fixtures), args)
