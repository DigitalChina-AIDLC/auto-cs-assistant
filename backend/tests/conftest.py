"""公共测试夹具：可注入时钟、项目内临时目录、已加载规则。"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from cs_backend.clock import DEFAULT_NOW, FixedClock
from cs_backend.config import BACKEND_DIR, DEFAULT_CONFIG_DIR, Settings
from cs_backend.rules_loader import LoadedRules, load_rules

SETTINGS = Settings()
BUSINESS_RULES_PATH = SETTINGS.implementation_dir / "业务规则.json"
SCRATCH_ROOT = BACKEND_DIR / "logs" / "pytest"


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(DEFAULT_NOW)


@pytest.fixture
def scratch_dir(request) -> Path:
    """项目内的临时目录（backend/logs/ 已被忽略），测试结束后删除。"""
    path = SCRATCH_ROOT / request.node.name.replace("[", "_").replace("]", "_")
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True)
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture(scope="session")
def loaded_rules() -> LoadedRules:
    return load_rules(BUSINESS_RULES_PATH, DEFAULT_CONFIG_DIR)


FIXTURE_PATH = SETTINGS.implementation_dir / "业务样本.json"
TOOLS_PATH = SETTINGS.implementation_dir / "MCP工具定义.json"


def make_ctx(actor_id: str, fixtures, *, vehicle=None, variant=None, now=DEFAULT_NOW):
    """按夹具身份构造可信上下文（测试用）。"""
    from cs_backend.models import TrustedContext

    actor = fixtures.actor(actor_id)
    return TrustedContext(
        tenant_id=actor.tenant_id,
        actor_id=actor.actor_id,
        role=actor.role,
        session_id="s_" + "x" * 32,
        selected_vehicle_ref=vehicle,
        now=now,
        fixture_variant=variant,
        mode="test",
    )


@pytest.fixture
def fixtures():
    from cs_backend.fixtures import FixtureStore

    return FixtureStore(FIXTURE_PATH)


@pytest.fixture(scope="session")
def tool_schemas():
    from cs_backend.vehicle_service import ToolSchemas

    return ToolSchemas.load(TOOLS_PATH)


class StubModel:
    """ModelAdapter 桩：按消息关键词返回确定的抽取结果；生成调用默认原样返回草稿。"""

    model_id = "stub-model"

    def __init__(self, rules=None, compose_text=None, delay_s: float = 0.0, extract_code=None):
        from cs_backend.models import Intent

        self.rules = (
            rules
            if rules is not None
            else [
                (("转人工",), {"intent": Intent.HANDOFF}),
                (("救援",), {"intent": Intent.ROADSIDE}),
                (("打不着火", "搭不了电"), {"symptom_code": "NO_START_LOW_12V"}),
            ]
        )
        self.compose_text = compose_text
        self.delay_s = delay_s
        self.extract_code = extract_code
        self.extract_calls: list[tuple[str, float]] = []
        self.compose_calls: list[float] = []

    def extract(self, redacted_text, timeout_s):
        import time

        from cs_backend.model_adapter import Extraction

        self.extract_calls.append((redacted_text, timeout_s))
        if self.delay_s:
            time.sleep(self.delay_s)
        if self.extract_code is not None:
            return Extraction(result_code=self.extract_code)
        fields: dict = {}
        for keywords, values in self.rules:
            if any(word in redacted_text for word in keywords):
                for key, value in values.items():
                    fields.setdefault(key, value)
        return Extraction(**fields)

    def compose(self, request, timeout_s):
        from cs_backend.model_adapter import ComposeResult

        self.compose_calls.append(timeout_s)
        text = self.compose_text if self.compose_text is not None else request.draft
        return ComposeResult(text=text)


def build_orchestrator(model=None, clock=None, log_dir=None):
    """按真实规则、夹具与知识库组装编排器（模型用桩，不访问 AWS）。返回 (编排器, AppServices)。"""
    from cs_backend.app import build_services

    settings = Settings(app_mode="test", log_dir=log_dir)
    services = build_services(settings, model or StubModel(), clock or FixedClock(DEFAULT_NOW))
    return services.orchestrator, services
