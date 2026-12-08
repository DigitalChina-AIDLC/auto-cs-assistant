"""端口与适配器的测试：BR5.1、BR5.2，BR3.2 与 BR4.2 的存储层，BR4.7 的队列选择。"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import pytest

from autocs_tools.aws_adapters import (
    DynamoCaseRepository,
    DynamoTurnCounter,
    SqsCaseQueue,
    ValkeySnapshotCache,
)
from autocs_tools.config import ConfigError
from autocs_tools.fixture import (
    FixtureError,
    FixtureRun,
    InMemoryCaseRepository,
    InMemoryTurnCounter,
)
from autocs_tools.models import Case, CaseKey, CaseMessage, TelemetrySnapshot
from autocs_tools.ports import CaseRepository, StorageUnavailable, TurnCounter

from .conftest import StubDynamo, StubRedis, StubSqs

QUEUE_URLS = {
    "service_desk": "https://sqs.example/desk",
    "roadside_priority": "https://sqs.example/priority",
    "roadside_standard": "https://sqs.example/standard",
}


def _case(case_id: str = "T-A-V-A01-handoff-01") -> Case:
    return Case(
        case_id=case_id,
        tenant="A",
        vehicle_ref="V-A01",
        category="handoff",
        queue="service_desk",
        risk_level="GREEN",
        notify_pending=True,
    )


def test_reset_clears_state_and_rejects_unknown_variant(run: FixtureRun) -> None:
    run.cases.insert_open(_case())
    run.counter.claim("A", "turn-1")
    run.telemetry.read("A", "V-A01", "turn-1")
    run.reset("fresh_timeout")
    assert run.new_cases() == []
    assert run.telemetry_attempts("turn-1") == 0
    assert run.counter.claim("A", "turn-1") is True
    assert run.cache.get("A", "V-A01") is not None  # fresh_timeout 预置了 08:15 的缓存
    run.reset(None)
    assert run.cache.entries == {}
    with pytest.raises(FixtureError):
        run.reset("unknown_variant")
    run.reset("slot_taken")  # 只接受不实现
    assert run.telemetry.error is None


@pytest.mark.parametrize("backend", ["memory", "dynamo"])
def test_turn_counter_claims_once_per_turn(backend: str, dynamo: StubDynamo) -> None:
    counter: TurnCounter = (
        InMemoryTurnCounter() if backend == "memory" else DynamoTurnCounter(dynamo, "counters")
    )
    assert counter.claim("A", "turn-1") is True
    assert counter.claim("A", "turn-1") is False
    assert counter.claim("B", "turn-1") is True


def test_dynamo_turn_counter_sets_ttl_and_raises_on_outage(dynamo: StubDynamo) -> None:
    DynamoTurnCounter(dynamo, "counters", clock=lambda: 1000.0).claim("A", "turn-1")
    item = dynamo.tables["counters"][("A#turn-1", None)]
    assert item["expires_at"] == {"N": "4600"}
    dynamo.fail_with = "ProvisionedThroughputExceededException"
    with pytest.raises(StorageUnavailable):
        DynamoTurnCounter(dynamo, "counters").claim("A", "turn-2")


@pytest.mark.parametrize("backend", ["memory", "dynamo"])
def test_case_repository_keeps_one_open_case(backend: str, dynamo: StubDynamo) -> None:
    repo: CaseRepository = (
        InMemoryCaseRepository() if backend == "memory" else DynamoCaseRepository(dynamo, "cases")
    )
    key = CaseKey(tenant="A", vehicle_ref="V-A01", category="handoff")
    first_id = repo.next_case_id(key)
    assert first_id == "T-A-V-A01-handoff-01"
    stored, created = repo.insert_open(_case(first_id))
    assert created is True
    again, created_again = repo.insert_open(_case("T-A-V-A01-handoff-02"))
    assert created_again is False and again.case_id == first_id
    assert repo.find_open(key) == stored
    updated = repo.update(stored.model_copy(update={"notify_pending": False}))
    assert repo.get(key, first_id) == updated


def test_dynamo_repository_reuses_case_when_transaction_condition_fails(
    dynamo: StubDynamo,
) -> None:
    repo = DynamoCaseRepository(dynamo, "cases")
    repo.insert_open(_case())
    dynamo.calls.clear()
    existing, created = repo.insert_open(_case("T-A-V-A01-handoff-02"))
    assert created is False and existing.case_id == "T-A-V-A01-handoff-01"
    assert dynamo.calls[0] == "TransactWriteItems" and "GetItem" in dynamo.calls
    assert ("A#V-A01#handoff", "T-A-V-A01-handoff-02") not in dynamo.tables["cases"]


def test_sqs_queue_selects_url_by_queue_name(sqs: StubSqs) -> None:
    queue = SqsCaseQueue(sqs, QUEUE_URLS)
    message = CaseMessage(
        dedup_key="T-A-V-A04-roadside-01#created",
        event="created",
        case_id="T-A-V-A04-roadside-01",
        tenant="A",
        queue="roadside_priority",
        risk_level="RED",
        symptom_code="SMOKE_FIRE",
        steps_tried=(),
        location_district="上海市浦东新区",
    )
    queue.send("roadside_priority", message)
    assert sqs.sent[0]["QueueUrl"] == "https://sqs.example/priority"
    assert json.loads(sqs.sent[0]["MessageBody"])["dedup_key"].endswith("#created")
    with pytest.raises(ConfigError):
        SqsCaseQueue(sqs, {k: v for k, v in QUEUE_URLS.items() if k != "roadside_standard"})


def test_valkey_cache_key_includes_tenant(redis_stub: StubRedis, fixture_now: datetime) -> None:
    cache = ValkeySnapshotCache(redis_stub)
    snapshot = TelemetrySnapshot(vehicle_ref="V-A01", source="live", fetched_at=fixture_now)
    cache.put("A", snapshot, fixture_now)
    assert list(redis_stub.values) == ["telemetry:A:V-A01"]
    assert redis_stub.expiry["telemetry:A:V-A01"] == 24 * 3600
    entry: Any = cache.get("A", "V-A01")
    assert entry.snapshot == snapshot
    assert cache.get("B", "V-A01") is None
