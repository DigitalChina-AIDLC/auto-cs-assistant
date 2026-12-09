"""FastAPI 应用：回合接口、演示登录、测试控制接口、健康检查与静态托管（BR5.1、BR6.1、BR6.2、BR7.2）。

启动：uvicorn cs_backend.app:create_app --factory --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .case_service import CaseService
from .clock import DEFAULT_NOW, Clock, FixedClock, SystemClock, parse_iso
from .config import Settings, load_settings
from .fixtures import FixtureStore
from .knowledge_base import KnowledgeBase
from .model_adapter import BedrockModelAdapter, ModelAdapter
from .models import TurnResult
from .orchestrator import OrchestratorDeps, SessionNotFound, SessionSetupError, TurnOrchestrator
from .reply_composer import ReplyComposer
from .request_guard import RequestGuard
from .rules_loader import LoadedRules, load_rules
from .safety_triage import SafetyTriage
from .stores import InMemoryCaseStore, InMemorySessionStore, is_valid_session_id
from .trace_recorder import TraceRecorder
from .vehicle_service import ToolSchemas, VehicleService

logger = logging.getLogger("cs_backend")
MAX_MESSAGE_CHARS = 2000


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


class TurnRequest(BaseModel):
    """回合请求只含 session_id 与 message；正文里的 tenant / role / actor 等字段被忽略（BR5.1）。"""

    model_config = ConfigDict(extra="ignore")
    session_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    actor_id: str = Field(min_length=1, max_length=32)
    selected_vehicle: str | None = Field(default=None, max_length=32)


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    actor_id: str | None = Field(default=None, max_length=32)
    selected_vehicle: str | None = Field(default=None, max_length=32)
    now: str | None = Field(default=None, max_length=40)
    fixture_variant: str | None = Field(default=None, max_length=40)
    setup: dict | None = None

    def resolved(self) -> ResetRequest:
        """兼容把用例 setup 原样作为 setup 字段传入的写法。"""
        if not self.setup:
            return self
        return ResetRequest.model_validate({**self.model_dump(exclude={"setup"}), **self.setup})


@dataclass
class AppServices:
    settings: Settings
    loaded: LoadedRules
    fixtures: FixtureStore
    sessions: InMemorySessionStore
    case_store: InMemoryCaseStore
    cases: CaseService
    vehicles: VehicleService
    orchestrator: TurnOrchestrator
    clock: Clock


def build_services(
    settings: Settings, model: ModelAdapter | None = None, clock: Clock | None = None
) -> AppServices:
    """加载规则、夹具与知识库并组装各组件；任一配置无效时抛出异常，进程不启动（NFR2.6）。"""
    loaded = load_rules(settings.implementation_dir / "业务规则.json", settings.config_dir)
    fixtures = FixtureStore(settings.implementation_dir / "业务样本.json")
    schemas = ToolSchemas.load(settings.implementation_dir / "MCP工具定义.json")
    kb = KnowledgeBase.from_directory(settings.knowledge_dir)
    triage = SafetyTriage(loaded.rules, loaded.vocabulary)
    vehicles = VehicleService(fixtures, schemas, triage.classify_cache)
    model = model or BedrockModelAdapter(
        loaded.rules,
        region=settings.aws_region,
        model_id=settings.bedrock_model_id,
        guardrail_id=settings.bedrock_guardrail_id,
        guardrail_version=settings.bedrock_guardrail_version,
    )
    clock = clock or (FixedClock(DEFAULT_NOW) if settings.test_enabled else SystemClock())
    sessions, case_store = InMemorySessionStore(), InMemoryCaseStore()
    cases = CaseService(case_store, vehicles, loaded.rules, schemas)
    deps = OrchestratorDeps(
        rule_version=loaded.rules.version,
        guard=RequestGuard(loaded.guard, loaded.districts, loaded.vocabulary),
        triage=triage,
        vehicles=vehicles,
        cases=cases,
        sessions=sessions,
        composer=ReplyComposer(loaded.templates, loaded.disclaimer, kb, model),
        tracer=TraceRecorder(
            settings.log_dir, f"{loaded.rules.version}|{model.model_id}|temperature=0"
        ),
        model=model,
        clock=clock,
        fixtures=fixtures,
        mode=settings.app_mode,
    )
    return AppServices(
        settings,
        loaded,
        fixtures,
        sessions,
        case_store,
        cases,
        vehicles,
        TurnOrchestrator(deps),
        clock,
    )


def _error(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code, content={"error": {"code": code, "message": message}}
    )


def _register_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return _error(exc.status_code, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    def handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [".".join(str(p) for p in err.get("loc", [])[1:]) for err in exc.errors()]
        return _error(400, "VALIDATION_FAILED", f"请求字段无效：{', '.join(fields) or 'body'}")


def _register_turn_routes(app: FastAPI, services: AppServices) -> None:
    @app.post("/api/turn", response_model=TurnResult)
    def post_turn(body: TurnRequest) -> TurnResult:
        if not is_valid_session_id(body.session_id):
            raise ApiError(400, "INVALID_SESSION_ID", "session_id 格式无效")
        try:
            return services.orchestrator.handle_turn(body.session_id, body.message)
        except SessionNotFound as exc:
            raise ApiError(401, "SESSION_INVALID", "会话无效或已过期，请重新登录") from exc

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok", "rule_version": services.loaded.rules.version}


def _register_demo_routes(app: FastAPI, services: AppServices) -> None:
    @app.get("/api/demo/identities")
    def identities() -> dict:
        items = []
        for actor in services.fixtures.actors():
            owned = services.vehicles.list_owned(actor.actor_id) if actor.role == "owner" else []
            items.append(
                {
                    "actor_id": actor.actor_id,
                    "role": actor.role.value,
                    "vehicles": [
                        {
                            "vehicle_ref": v.vehicle_ref,
                            "model": v.model,
                            "powertrain": v.powertrain.value,
                        }
                        for v in owned
                    ],
                }
            )
        return {"identities": items}

    @app.post("/api/demo/login")
    def login(body: LoginRequest) -> dict:
        try:
            return {
                "session_id": services.orchestrator.open_session(
                    body.actor_id, body.selected_vehicle
                )
            }
        except SessionSetupError as exc:
            raise ApiError(400, "INVALID_IDENTITY", str(exc)) from exc


def _register_test_routes(app: FastAPI, services: AppServices) -> None:
    @app.post("/api/test/reset")
    def reset(body: ResetRequest) -> dict:
        setup = body.resolved()
        if not setup.actor_id:
            raise ApiError(400, "VALIDATION_FAILED", "缺少 actor_id")
        try:
            now = parse_iso(setup.now) if setup.now else DEFAULT_NOW
            services.fixtures.reset(setup.fixture_variant)
        except ValueError as exc:
            raise ApiError(400, "VALIDATION_FAILED", str(exc)) from exc
        services.sessions.clear()
        services.case_store.clear()
        services.clock.set(now)
        try:
            session_id = services.orchestrator.open_session(setup.actor_id, setup.selected_vehicle)
        except SessionSetupError as exc:
            raise ApiError(400, "INVALID_IDENTITY", str(exc)) from exc
        return {"session_id": session_id}

    @app.get("/api/test/counters")
    def counters() -> dict:
        return {"new_cases": services.cases.created_count(), "new_appointments": 0}


def _safe_static_path(web_dir: Path, relative: str) -> Path | None:
    base = web_dir.resolve()
    target = (base / relative).resolve()
    if not target.is_relative_to(base) or not target.is_file():
        return None
    return target


def _register_static_routes(app: FastAPI, web_dir: Path) -> None:
    @app.get("/", include_in_schema=False)
    def index() -> Response:
        page = web_dir / "index.html"
        if page.is_file():
            return FileResponse(page)
        return HTMLResponse("<p>网页界面尚未构建（由 U2 提供 web/index.html）。</p>")

    @app.get("/static/{path:path}", include_in_schema=False)
    def static(path: str) -> Response:
        target = _safe_static_path(web_dir, path)
        if target is None:
            return _error(404, "NOT_FOUND", "文件不存在")
        return FileResponse(target)


def _configure_logging(level: str) -> None:
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logger.setLevel(level)


def create_app(
    settings: Settings | None = None,
    *,
    model: ModelAdapter | None = None,
    clock: Clock | None = None,
) -> FastAPI:
    """按 APP_MODE 注册路由：演示接口仅 demo / test，测试控制接口仅 test（NFR3.6）。"""
    settings = settings or load_settings()
    _configure_logging(settings.log_level)
    services = build_services(settings, model, clock)
    app = FastAPI(title="cs-backend", version="0.1.0")
    app.state.services = services
    _register_handlers(app)
    _register_turn_routes(app, services)
    if settings.demo_enabled:
        _register_demo_routes(app, services)
    if settings.test_enabled:
        if not isinstance(services.clock, FixedClock):
            raise RuntimeError("测试模式需要可注入时钟")
        _register_test_routes(app, services)
    _register_static_routes(app, settings.web_dir)
    if settings.app_mode != "production":
        logger.warning(
            "APP_MODE=%s：演示接口%s已开启，只能在本机演示或评测时使用",
            settings.app_mode,
            "与测试控制接口" if settings.test_enabled else "",
        )
    return app
