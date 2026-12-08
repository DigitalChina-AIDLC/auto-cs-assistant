"""车况服务的测试：BR3.1 至 BR3.6，FR4.1 至 FR4.4。"""

from __future__ import annotations

from datetime import datetime

import pytest

from autocs_tools.fixture import FixtureRun
from autocs_tools.models import ToolFailure
from autocs_tools.services.telemetry import TelemetryService

from .conftest import ContextFactory


def test_live_snapshot_carries_fetch_time_and_criteria(
    telemetry_service: TelemetryService, make_context: ContextFactory, fixture_now: datetime
) -> None:
    a01 = telemetry_service.get_status(make_context(turn_id="t1"), "V-A01", fixture_now)
    assert a01.source == "live" and a01.reason is None
    assert a01.fetched_at == datetime.fromisoformat("2026-12-03T08:28:00+08:00")
    assert a01.battery_12v_v == 11.1 and a01.battery_low is True and a01.low_tire is None
    a02 = telemetry_service.get_status(make_context(turn_id="t2"), "V-A02", fixture_now)
    assert a02.low_tire == "RL" and a02.battery_low is False


@pytest.mark.parametrize(
    ("variant", "source", "reason", "fetched_at"),
    [
        ("fresh_timeout", "cache", None, "2026-12-03T08:15:00+08:00"),
        ("stale_timeout", "historical", "STALE", "2026-12-03T08:14:00+08:00"),
        ("no_cache_429", "none", "RATE_LIMITED", None),
    ],
    ids=["CORE-14", "CORE-15", "CORE-16"],
)
def test_degradation_by_cache_age(
    run: FixtureRun,
    telemetry_service: TelemetryService,
    make_context: ContextFactory,
    fixture_now: datetime,
    variant: str,
    source: str,
    reason: str | None,
    fetched_at: str | None,
) -> None:
    run.reset(variant, fixture_now)
    snapshot = telemetry_service.get_status(make_context(), "V-A01", fixture_now)
    assert (snapshot.source, snapshot.reason) == (source, reason)
    expected = None if fetched_at is None else datetime.fromisoformat(fetched_at)
    assert snapshot.fetched_at == expected
    assert run.telemetry_attempts("turn-1") == 1


def test_same_turn_same_vehicle_reads_tbox_once(
    run: FixtureRun,
    telemetry_service: TelemetryService,
    make_context: ContextFactory,
    fixture_now: datetime,
) -> None:
    first = telemetry_service.get_status(make_context(), "V-A01", fixture_now)
    second = telemetry_service.get_status(make_context(request_id="req-2"), "V-A01", fixture_now)
    assert second == first
    assert run.telemetry_attempts("turn-1") == 1


def test_second_vehicle_in_same_turn_degrades_without_tbox(
    run: FixtureRun,
    telemetry_service: TelemetryService,
    make_context: ContextFactory,
    fixture_now: datetime,
) -> None:
    telemetry_service.get_status(make_context(turn_id="t0"), "V-A02", fixture_now)  # 写入缓存
    telemetry_service.get_status(make_context(turn_id="t1"), "V-A01", fixture_now)
    a02 = telemetry_service.get_status(make_context(turn_id="t1"), "V-A02", fixture_now)
    a04 = telemetry_service.get_status(make_context(turn_id="t1"), "V-A04", fixture_now)
    assert run.telemetry_attempts("t1") == 1
    assert a02.source == "cache" and a02.low_tire == "RL"
    assert (a04.source, a04.reason) == ("none", "RATE_LIMITED")


def test_no_consent_returns_consent_required_without_tbox(
    run: FixtureRun,
    telemetry_service: TelemetryService,
    make_context: ContextFactory,
    fixture_now: datetime,
) -> None:
    other_owner = make_context(actor_id="OW-A2", owner_id="OW-A2")
    with pytest.raises(ToolFailure) as caught:
        telemetry_service.get_status(other_owner, "V-A03", fixture_now)
    assert caught.value.error.code == "CONSENT_REQUIRED"
    assert run.telemetry_attempts("turn-1") == 0


def test_fetched_at_is_never_query_time(
    run: FixtureRun,
    telemetry_service: TelemetryService,
    make_context: ContextFactory,
    fixture_now: datetime,
) -> None:
    live = telemetry_service.get_status(make_context(turn_id="t1"), "V-A01", fixture_now)
    run.reset("fresh_timeout", fixture_now)
    telemetry_service.memo.clear()
    cached = telemetry_service.get_status(make_context(turn_id="t1"), "V-A01", fixture_now)
    assert live.fetched_at != fixture_now and cached.fetched_at != fixture_now
