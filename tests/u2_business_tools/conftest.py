"""U2 测试共用 fixture：已重置的夹具运行、车主和坐席的 ToolContext，以及 DynamoDB、SQS、
Redis、Secrets Manager 的桩客户端。桩只实现被测代码用到的调用，不访问网络。

被测模块在 fixture 函数内导入，这样各层测试可以按实现顺序单独运行。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = REPO_ROOT / "汽车行业智能客服系统" / "汽车行业智能客服系统资料包" / "03-实现资料"
MCP_TOOLS_FILE = SOURCE_DIR / "MCP工具定义.json"
FIXTURE_NOW = datetime.fromisoformat("2026-12-03T08:30:00+08:00")


class StubClientError(Exception):
    """模拟 botocore ClientError：response["Error"]["Code"] 是错误码。"""

    def __init__(self, code: str, reasons: list[str] | None = None) -> None:
        super().__init__(code)
        self.response: dict[str, Any] = {"Error": {"Code": code, "Message": code}}
        if reasons is not None:
            self.response["CancellationReasons"] = [{"Code": reason} for reason in reasons]


def _key_of(key: dict[str, Any]) -> tuple[str, str | None]:
    sk = key.get("sk")
    return key["pk"]["S"], None if sk is None else sk["S"]


class StubDynamo:
    """DynamoDB 低层客户端的桩：按 (表名, pk, sk) 保存条目。"""

    def __init__(self) -> None:
        self.tables: dict[str, dict[tuple[str, str | None], dict[str, Any]]] = {}
        self.calls: list[str] = []
        self.fail_with: str | None = None
        self.cancel_transactions = False

    def _table(self, name: str) -> dict[tuple[str, str | None], dict[str, Any]]:
        return self.tables.setdefault(name, {})

    def _start(self, operation: str) -> None:
        self.calls.append(operation)
        if self.fail_with is not None:
            raise StubClientError(self.fail_with)

    def _condition_ok(self, table: str, item: dict[str, Any], condition: str | None) -> bool:
        if condition is None:
            return True
        exists = _key_of(item) in self._table(table)
        if condition.startswith("attribute_not_exists"):
            return not exists
        raise AssertionError(f"桩不支持的条件：{condition}")

    def put_item(self, **kwargs: Any) -> dict[str, Any]:
        self._start("PutItem")
        table, item = kwargs["TableName"], kwargs["Item"]
        if not self._condition_ok(table, item, kwargs.get("ConditionExpression")):
            raise StubClientError("ConditionalCheckFailedException")
        self._table(table)[_key_of(item)] = item
        return {}

    def get_item(self, **kwargs: Any) -> dict[str, Any]:
        self._start("GetItem")
        item = self._table(kwargs["TableName"]).get(_key_of(kwargs["Key"]))
        return {} if item is None else {"Item": item}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self._start("Query")
        values = kwargs["ExpressionAttributeValues"]
        pk, prefix = values[":pk"]["S"], values[":prefix"]["S"]
        count = sum(
            1
            for item_pk, item_sk in self._table(kwargs["TableName"])
            if item_pk == pk and item_sk is not None and item_sk.startswith(prefix)
        )
        return {"Count": count}

    def update_item(self, **kwargs: Any) -> dict[str, Any]:
        self._start("UpdateItem")
        table = self._table(kwargs["TableName"])
        key = _key_of(kwargs["Key"])
        item = table.get(key)
        values = kwargs["ExpressionAttributeValues"]
        if item is None or item.get("status") != values[":open"]:
            raise StubClientError("ConditionalCheckFailedException")
        names = kwargs["ExpressionAttributeNames"]
        assignments = kwargs["UpdateExpression"].removeprefix("SET ").split(", ")
        for assignment in assignments:
            name, value = (part.strip() for part in assignment.split("="))
            item[names.get(name, name)] = values[value]
        return {}

    def transact_write_items(self, **kwargs: Any) -> dict[str, Any]:
        self._start("TransactWriteItems")
        puts = [entry["Put"] for entry in kwargs["TransactItems"]]
        reasons = [
            "None"
            if self._condition_ok(put["TableName"], put["Item"], put.get("ConditionExpression"))
            else "ConditionalCheckFailed"
            for put in puts
        ]
        if self.cancel_transactions or "ConditionalCheckFailed" in reasons:
            raise StubClientError("TransactionCanceledException", reasons)
        for put in puts:
            self._table(put["TableName"])[_key_of(put["Item"])] = put["Item"]
        return {}


class StubSqs:
    """SQS 客户端的桩：记录发出的消息；available=False 时抛出错误。"""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.available = True

    def send_message(self, **kwargs: Any) -> dict[str, Any]:
        if not self.available:
            raise StubClientError("ServiceUnavailable")
        self.sent.append(kwargs)
        return {"MessageId": f"m-{len(self.sent)}"}


class StubRedis:
    """Redis 客户端的桩：记录键和过期时间。"""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.expiry: dict[str, int] = {}
        self.available = True

    def get(self, key: str) -> str | None:
        if not self.available:
            raise ConnectionError("valkey down")
        return self.values.get(key)

    def set(self, key: str, value: str, ex: int | None = None) -> bool:
        if not self.available:
            raise ConnectionError("valkey down")
        self.values[key] = value
        if ex is not None:
            self.expiry[key] = ex
        return True


class StubSecrets:
    """Secrets Manager 客户端的桩：返回测试内生成的临时密钥。"""

    def __init__(self, secret: str) -> None:
        self.secret = secret
        self.calls = 0

    def get_secret_value(self, **kwargs: Any) -> dict[str, Any]:
        self.calls += 1
        return {"SecretString": self.secret}


@pytest.fixture
def fixture_now() -> datetime:
    return FIXTURE_NOW


@pytest.fixture(scope="session")
def source_tools() -> dict[str, dict[str, Any]]:
    """资料中 MCP工具定义.json 的工具定义，按工具名索引。"""
    import json

    assert MCP_TOOLS_FILE.is_file(), f"找不到工具定义文件：{MCP_TOOLS_FILE}"
    data = json.loads(MCP_TOOLS_FILE.read_text(encoding="utf-8"))
    return {tool["name"]: tool for tool in data["tools"]}


@pytest.fixture
def run() -> Any:
    """已重置的夹具运行，now 为 2026-12-03T08:30:00+08:00，没有变体。"""
    from autocs_tools.fixture import FixtureRun

    fixture_run = FixtureRun()
    fixture_run.reset(None, FIXTURE_NOW)
    return fixture_run


@pytest.fixture(scope="session")
def rules() -> Any:
    from autocs_rules import load_rules

    return load_rules()


@pytest.fixture
def vehicle_service(run: Any) -> Any:
    from autocs_tools.services.vehicle import VehicleService

    return VehicleService(run.vehicles)


@pytest.fixture
def telemetry_service(run: Any, vehicle_service: Any, rules: Any) -> Any:
    from autocs_tools.services.telemetry import TelemetryService

    return TelemetryService(vehicle_service, run.telemetry, run.cache, run.counter, rules)


@pytest.fixture
def case_service(run: Any, vehicle_service: Any, rules: Any) -> Any:
    from autocs_tools.services.case import CaseService

    return CaseService(vehicle_service, run.cases, run.queue, rules)


ContextFactory = Callable[..., Any]


@pytest.fixture
def make_context() -> ContextFactory:
    """按需生成 ToolContext；默认是租户 A 的车主 OW-A1。"""
    from autocs_tools.models import ToolContext

    def _make(**overrides: Any) -> Any:
        values: dict[str, Any] = {
            "actor_id": "OW-A1",
            "tenant": "A",
            "role": "owner",
            "owner_id": "OW-A1",
            "request_id": "req-1",
            "turn_id": "turn-1",
        }
        values.update(overrides)
        return ToolContext.model_validate(values)

    return _make


@pytest.fixture
def owner_context(make_context: ContextFactory) -> Any:
    return make_context()


@pytest.fixture
def agent_context(make_context: ContextFactory) -> Any:
    return make_context(actor_id="CS-A", role="agent", owner_id=None)


@pytest.fixture
def dynamo() -> StubDynamo:
    return StubDynamo()


@pytest.fixture
def sqs() -> StubSqs:
    return StubSqs()


@pytest.fixture
def redis_stub() -> StubRedis:
    return StubRedis()


@pytest.fixture
def signing_secret() -> str:
    import secrets

    return secrets.token_hex(32)


@pytest.fixture
def secrets_stub(signing_secret: str) -> StubSecrets:
    return StubSecrets(signing_secret)
