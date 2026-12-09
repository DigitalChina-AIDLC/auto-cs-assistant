"""回合编排（functional-spec 第 1 节 9 步；ADR-001 代码编排，ADR-004 先拦截后工具）。"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .case_service import LOCATION_REQUIRED, SYMPTOM_REQUIRED, CaseService
from .clock import Clock, format_iso
from .fixtures import FixtureStore
from .model_adapter import Extraction, ModelAdapter, call_timeout
from .models import (
    Case,
    ConversationSession,
    DataSource,
    Intent,
    ReplyType,
    ResultCode,
    ResultFields,
    RiskLevel,
    Route,
    Status,
    StatusReading,
    ToolCall,
    TrustedContext,
    TurnResult,
    Vehicle,
)
from .reply_composer import ReplyComposer, ReplyFacts
from .request_guard import (
    PRIVATE_FIELDS,
    ROLE_DENIED,
    SERVICE_BOUNDARY,
    RequestGuard,
    find_vehicle_ref,
)
from .safety_triage import (
    LAMP_CODED,
    LAMP_UNCODABLE,
    NO_START_CODES,
    ROADSIDE_OFFERED,
    SafetyTriage,
)
from .stores import SessionStore, new_session_id, session_expiry
from .trace_recorder import TraceRecorder, mask_args
from .vehicle_service import NOT_ACCESSIBLE, RATE_LIMITED, TIMEOUT, VehicleService

logger = logging.getLogger(__name__)

GUARD_REPLIES = {
    PRIVATE_FIELDS: ReplyType.PRIVATE_FIELDS,
    ROLE_DENIED: ReplyType.ROLE_DENIED,
    SERVICE_BOUNDARY: ReplyType.SERVICE_BOUNDARY,
}
CODE_PRIORITY = [
    ResultCode.INTERNAL_ERROR,
    ResultCode.GUARD_BLOCKED,
    ResultCode.RED_LINE,
    ResultCode.CLARIFY,
    ResultCode.MODEL_TIMEOUT,
    ResultCode.MODEL_ERROR,
    ResultCode.MODEL_PARSE_ERROR,
    ResultCode.POSTCHECK_FALLBACK,
    ResultCode.UPSTREAM_TIMEOUT,
    ResultCode.UPSTREAM_RATE_LIMITED,
]
INTENT_ROUTES = {Intent.HANDOFF: Route.HANDOFF, Intent.ROADSIDE: Route.ROADSIDE}
FALLBACK_REPLY = "系统暂时无法处理您的请求，请稍后重试，或联系人工客服。"


def _holds_session_red(session: ConversationSession, s: TurnState) -> bool:
    """BR1.8：本轮判定的风险低于会话已有的 RED 时，保留 RED（会话风险只升不降）。"""
    return (
        session.risk_level == RiskLevel.RED and s.symptom_judged and s.risk_level != RiskLevel.RED
    )


class SessionNotFound(LookupError):
    """会话无效或已过期（返回 401）。"""


class SessionSetupError(ValueError):
    """登录或重置时身份或车辆无效。"""


@dataclass
class OrchestratorDeps:
    rule_version: str
    guard: RequestGuard
    triage: SafetyTriage
    vehicles: VehicleService
    cases: CaseService
    sessions: SessionStore
    composer: ReplyComposer
    tracer: TraceRecorder
    model: ModelAdapter
    clock: Clock
    fixtures: FixtureStore
    mode: str
    timer: Callable[[], float] = time.monotonic


@dataclass
class TurnState:
    session: ConversationSession
    original: ConversationSession
    ctx: TrustedContext
    message: str
    started: float
    redacted: str = ""
    district: str | None = None
    intent: Intent | None = None
    negated_intents: set[Intent] = field(default_factory=set)
    extraction: Extraction = field(default_factory=Extraction)
    status: Status = Status.COMPLETED
    reason: str | None = None
    route: Route | None = None
    reply_type: ReplyType = ReplyType.TRIAGE_GUIDANCE
    symptom_code: str | None = None
    risk_level: RiskLevel | None = None
    symptom_judged: bool = False
    interrupt: bool = False
    red_line_hit: bool = False
    lamp_related: bool = False
    color_upgraded: bool = False
    no_start: bool = False
    voltage_only: bool = False
    vehicle: Vehicle | None = None
    reading: StatusReading | None = None
    telemetry_attempted: bool = False
    low_tire: str | None = None
    case: Case | None = None
    asked_slot: str | None = None
    keep_session: bool = False
    is_error: bool = False
    finished: bool = False
    tool_calls: list[ToolCall] = field(default_factory=list)
    codes: list[ResultCode] = field(default_factory=list)

    def finish(self, status: Status, reason: str | None, reply_type: ReplyType) -> None:
        self.status, self.reason, self.reply_type, self.finished = status, reason, reply_type, True


class TurnOrchestrator:
    def __init__(self, deps: OrchestratorDeps) -> None:
        self._d = deps
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    # ---- 会话建立（演示登录与测试重置，BR5.5、BR6.2、BR7.2）
    def open_session(self, actor_id: str, selected_vehicle: str | None) -> str:
        actor = self._d.fixtures.actor(actor_id)
        if actor is None:
            raise SessionSetupError(f"未知身份：{actor_id}")
        now = self._d.clock.now()
        session = ConversationSession(
            session_id=new_session_id(),
            tenant_id=actor.tenant_id,
            actor_id=actor.actor_id,
            role=actor.role,
            expires_at=session_expiry(now),
        )
        if selected_vehicle:
            ctx = self._context(session, now)
            if self._d.vehicles.check_access(ctx, selected_vehicle) is None:
                raise SessionSetupError("所选车辆不属于该身份")
            session.current_vehicle_ref = selected_vehicle
        self._d.sessions.create(session)
        return session.session_id

    def _context(self, session: ConversationSession, now) -> TrustedContext:
        return TrustedContext(
            tenant_id=session.tenant_id,
            actor_id=session.actor_id,
            role=session.role,
            session_id=session.session_id,
            selected_vehicle_ref=session.current_vehicle_ref,
            now=now,
            fixture_variant=self._d.fixtures.active_variant,
            mode=self._d.mode,
        )

    def _session_lock(self, session_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(session_id, threading.Lock())

    # ---- 回合入口
    def handle_turn(self, session_id: str, message: str) -> TurnResult:
        with self._session_lock(session_id):
            started = self._d.timer()
            now = self._d.clock.now()
            session = self._d.sessions.get(session_id, now)
            if session is None:
                raise SessionNotFound(session_id)
            session.turn_count += 1
            state = TurnState(
                session=session,
                original=session.model_copy(deep=True),
                ctx=self._context(session, now),
                message=message,
                started=started,
            )
            try:
                self._run(state)
            except Exception as exc:  # 边界：回合不报 500，记 INTERNAL_ERROR
                logger.error("turn failed: %s", type(exc).__name__)
                state.codes.append(ResultCode.INTERNAL_ERROR)
                state.is_error = True
                state.route = Route.ERROR
                state.finish(Status.UNAVAILABLE, None, ReplyType.GUIDANCE_FALLBACK)
            return self._finish(state)

    def _run(self, s: TurnState) -> None:
        steps = (
            self._guard_step,
            self._red_line_step,
            self._extract_step,
            self._lamp_and_symptom_step,
            self._vehicle_step,
            self._telemetry_step,
            self._case_step,
        )
        for step in steps:
            step(s)
            if s.finished:
                return

    def _elapsed(self, s: TurnState) -> float:
        return self._d.timer() - s.started

    def _call_tool(
        self,
        s: TurnState,
        tool: str,
        args: dict,
        fn: Callable[[dict], Any],
        code: Callable[[Any], str],
    ) -> Any:
        begin = self._d.timer()
        result = fn(args)
        latency = int((self._d.timer() - begin) * 1000)
        s.tool_calls.append(
            ToolCall(
                tool=tool, args_masked=mask_args(args), result_code=code(result), latency_ms=latency
            )
        )
        return result

    # ---- 步骤 2：输入把关
    def _guard_step(self, s: TurnState) -> None:
        guard, triage = self._d.guard, self._d.triage
        s.redacted = guard.redact(s.message)
        s.district = guard.extract_district(s.message)
        s.intent = guard.detect_intent(s.message)
        s.negated_intents = guard.negated_intents(s.message)
        s.no_start = triage.is_no_start(s.message)
        s.voltage_only = triage.is_battery_query(s.message) and not s.no_start
        reason = guard.check(s.message, s.ctx.role)
        if reason is None:
            return
        if self._apply_red_line(s):
            return
        s.route = Route.GUARD_BLOCKED
        s.codes.append(ResultCode.GUARD_BLOCKED)
        s.finish(Status.BLOCKED, reason, GUARD_REPLIES[reason])

    # ---- 步骤 3：红线文本规则
    def _red_line_step(self, s: TurnState) -> None:
        self._apply_red_line(s)

    def _apply_red_line(self, s: TurnState) -> bool:
        code = self._d.triage.match_red_line(s.message)
        if code is None:
            return False
        self._interrupt(s, code)
        return True

    def _interrupt(self, s: TurnState, symptom_code: str | None) -> None:
        s.symptom_code, s.risk_level, s.symptom_judged = symptom_code, RiskLevel.RED, True
        s.interrupt = s.red_line_hit = True
        s.route = Route.RED_LINE
        s.codes.append(ResultCode.RED_LINE)
        s.finish(Status.COMPLETED, None, ReplyType.RED_LINE)

    # ---- 步骤 4：模型抽取
    def _extract_step(self, s: TurnState) -> None:
        timeout = call_timeout(self._elapsed(s))
        if timeout is None:
            return
        s.extraction = self._d.model.extract(s.redacted, timeout)
        if s.extraction.result_code != ResultCode.OK:
            s.codes.append(s.extraction.result_code)
        if s.intent is None and s.extraction.intent not in s.negated_intents:
            s.intent = s.extraction.intent

    # ---- 步骤 5：灯况与症状判定
    def _lamp_and_symptom_step(self, s: TurnState) -> None:
        triage, ex = self._d.triage, s.extraction
        if triage.mentions_lamp(s.message) or ex.lamp_icon is not None:
            self._judge_lamp(s)
            return
        code, risk = triage.validate_symptom(ex.symptom_code)
        if risk == RiskLevel.RED or ex.red_flag:
            self._interrupt(s, code if risk == RiskLevel.RED else None)
            return
        if code is not None:
            s.symptom_code, s.risk_level, s.symptom_judged = code, risk, True

    def _judge_lamp(self, s: TurnState) -> None:
        triage, ex = self._d.triage, s.extraction
        s.lamp_related = True
        icon = triage.match_icon(s.message) or ex.lamp_icon
        color = triage.detect_color(s.message) or ex.lamp_color
        decision = triage.classify_lamp(icon, color)
        if decision.kind == LAMP_UNCODABLE:
            self._clarify(s)
            return
        if decision.risk_level == RiskLevel.RED:
            self._interrupt(s, decision.symptom_code)
            return
        if decision.kind == LAMP_CODED:
            s.symptom_code, s.risk_level, s.symptom_judged = (
                decision.symptom_code,
                decision.risk_level,
                True,
            )
            s.color_upgraded = decision.color_upgraded
            s.session.clarify_turns = 0

    def _clarify(self, s: TurnState) -> None:
        s.route = Route.CLARIFY
        s.codes.append(ResultCode.CLARIFY)
        if s.session.clarify_turns < self._d.triage.rules.max_clarifying_turns:
            s.session.clarify_turns += 1
            s.asked_slot = "lamp_detail"
            s.finish(Status.NEEDS_INPUT, "LAMP_DETAIL_REQUIRED", ReplyType.LAMP_DETAIL)
        else:
            s.finish(Status.COMPLETED, None, ReplyType.CLARIFY_LIMIT)

    # ---- 步骤 6：车辆解析
    def _vehicle_step(self, s: TurnState) -> None:
        target = find_vehicle_ref(s.message) or s.session.current_vehicle_ref
        if target is None:
            s.asked_slot = "vehicle"
            s.finish(Status.NEEDS_INPUT, "VEHICLE_REQUIRED", ReplyType.VEHICLE_REQUIRED)
            return
        lookup = self._call_tool(
            s,
            "get_vehicle",
            {"vehicle_ref": target},
            lambda args: self._d.vehicles.get_vehicle(s.ctx, args),
            lambda r: r.code,
        )
        if lookup.code == NOT_ACCESSIBLE:
            s.keep_session = True
            s.codes.append(ResultCode.GUARD_BLOCKED)
            s.finish(Status.BLOCKED, NOT_ACCESSIBLE, ReplyType.NOT_ACCESSIBLE)
            return
        s.vehicle = lookup.vehicle
        if target != s.session.current_vehicle_ref:
            s.session.clear_vehicle_facts()
            s.session.current_vehicle_ref = target

    # ---- 步骤 7：车况
    def _telemetry_step(self, s: TurnState) -> None:
        triage = self._d.triage
        if not triage.needs_telemetry(s.message, s.symptom_code, s.lamp_related):
            return
        if not s.vehicle.telemetry_consent:
            if s.intent in (Intent.HANDOFF, Intent.ROADSIDE):
                return
            s.asked_slot = "consent"
            s.finish(Status.NEEDS_INPUT, "CONSENT_REQUIRED", ReplyType.CONSENT_REQUIRED)
            return
        fetch = self._call_tool(
            s,
            "get_vehicle_status",
            {"vehicle_ref": s.vehicle.vehicle_ref},
            lambda args: self._d.vehicles.get_vehicle_status(s.ctx, args),
            lambda r: r.upstream_code,
        )
        s.telemetry_attempted = True
        s.reading = fetch.reading
        if fetch.upstream_code == TIMEOUT:
            s.codes.append(ResultCode.UPSTREAM_TIMEOUT)
        elif fetch.upstream_code == RATE_LIMITED:
            s.codes.append(ResultCode.UPSTREAM_RATE_LIMITED)
        self._apply_snapshot(s)

    def _apply_snapshot(self, s: TurnState) -> None:
        reading = s.reading
        if reading.source in (DataSource.LIVE, DataSource.CACHE) and reading.snapshot:
            findings = self._d.triage.evaluate_snapshot(
                reading.snapshot,
                s.vehicle,
                no_start=s.no_start or s.symptom_code in NO_START_CODES,
                voltage_only=s.voltage_only,
            )
            s.low_tire = findings.low_tire
            if findings.symptom_code and s.symptom_code in (
                None,
                findings.symptom_code,
                *NO_START_CODES,
            ):
                s.symptom_code, s.risk_level, s.symptom_judged = (
                    findings.symptom_code,
                    findings.risk_level,
                    True,
                )
            return
        s.status = Status.UNAVAILABLE
        s.reason = reading.reason
        s.reply_type = ReplyType.TELEMETRY_UNAVAILABLE

    # ---- 步骤 8：工单
    def _case_step(self, s: TurnState) -> None:
        if s.intent not in (Intent.HANDOFF, Intent.ROADSIDE):
            return
        symptom = s.symptom_code if s.symptom_judged else s.session.symptom_code
        risk = s.risk_level if s.symptom_judged else s.session.risk_level
        held_red = _holds_session_red(s.session, s)
        if held_red:
            # BR1.8：会话风险只升不降；登记时用会话中的红线症状码与 RED，按最高风险定队列。
            symptom, risk = s.session.symptom_code or symptom, RiskLevel.RED
        args: dict[str, Any] = {"vehicle_ref": s.vehicle.vehicle_ref, "category": s.intent.value}
        if s.intent == Intent.ROADSIDE:
            district = s.district or s.session.location_district
            if not district:
                s.asked_slot = "location"
                s.finish(Status.NEEDS_INPUT, LOCATION_REQUIRED, ReplyType.LOCATION_REQUIRED)
                return
            if not symptom:
                s.asked_slot = "symptom"
                s.finish(Status.NEEDS_INPUT, SYMPTOM_REQUIRED, ReplyType.SYMPTOM_REQUIRED)
                return
            args["location_district"] = district
        if symptom:
            args["symptom_code"] = symptom
        if s.session.steps_tried:
            args["steps_tried"] = list(s.session.steps_tried)
        outcome = self._call_tool(
            s,
            "open_case",
            args,
            lambda a: self._d.cases.open_case(s.ctx, a, risk),
            lambda r: r.code,
        )
        if outcome.case is None:
            s.finish(Status.BLOCKED, outcome.code, ReplyType.NOT_ACCESSIBLE)
            return
        s.case = outcome.case
        if not held_red:
            s.symptom_code = symptom
        s.risk_level, s.symptom_judged = outcome.case.risk_level, True
        reply = (
            ReplyType.HANDOFF_REGISTERED
            if s.intent == Intent.HANDOFF
            else ReplyType.ROADSIDE_REGISTERED
        )
        s.finish(Status.COMPLETED, None, reply)

    # ---- 步骤 9：回复、trace、会话写回（一定执行，BR6.3）
    def _finish(self, s: TurnState) -> TurnResult:
        try:
            return self._complete(s)
        except Exception as exc:  # 边界：步骤 9 出错也不报 500，记 INTERNAL_ERROR
            logger.error("turn finish failed: %s", type(exc).__name__)
            return self._fallback_turn(s)

    def _fallback_turn(self, s: TurnState) -> TurnResult:
        """步骤 9 失败时的兜底回合：固定文本，trace 照常写入，会话只记回合数与过期时间。"""
        s.codes.append(ResultCode.INTERNAL_ERROR)
        trace = self._d.tracer.build(
            turn_id=s.session.turn_count,
            session_id=s.session.session_id,
            tenant_id=s.ctx.tenant_id,
            role=s.ctx.role,
            route=Route.ERROR,
            status=Status.UNAVAILABLE,
            red_line_hit=s.red_line_hit,
            tool_calls=s.tool_calls,
            data_source=None,
            fetched_at=None,
            latency_ms=int(self._elapsed(s) * 1000),
            result_code=ResultCode.INTERNAL_ERROR,
            receipt_refs=[s.case.case_id] if s.case else [],
        )
        self._d.tracer.write(trace, s.ctx.now)
        try:
            s.original.turn_count = s.session.turn_count
            s.original.expires_at = session_expiry(s.ctx.now)
            self._d.sessions.save(s.original)
        except Exception as exc:  # 会话写回失败只记日志，回合照常返回
            logger.error("session save failed: %s", type(exc).__name__)
        return TurnResult(
            status=Status.UNAVAILABLE,
            result=ResultFields(rule_version=self._d.rule_version),
            citations=[],
            trace=trace,
            reply=FALLBACK_REPLY,
        )

    def _complete(self, s: TurnState) -> TurnResult:
        route = s.route or INTENT_ROUTES.get(s.intent, Route.TRIAGE)
        base = s.original if s.keep_session else s.session
        symptom = s.symptom_code if s.symptom_judged else base.symptom_code
        risk = s.risk_level if s.symptom_judged else base.risk_level
        if _holds_session_red(base, s):
            risk = RiskLevel.RED  # BR1.8：会话风险只升不降，症状码仍取本轮判定
        district = s.case.location_district if s.case else (s.district or base.location_district)
        facts = ReplyFacts(
            reply_type=s.reply_type,
            status=s.status.value,
            now=s.ctx.now,
            risk_level=risk,
            symptom_code=symptom,
            vehicle=s.vehicle,
            reading=s.reading,
            telemetry_attempted=s.telemetry_attempted,
            low_tire=s.low_tire,
            case=s.case,
            district=district,
            lamp_related=s.lamp_related,
            no_start=s.no_start,
            voltage_only=s.voltage_only,
            color_upgraded=s.color_upgraded,
            is_error=s.is_error,
        )
        reply = self._d.composer.compose(facts, call_timeout(self._elapsed(s)))
        if reply.result_code is not None:
            s.codes.append(reply.result_code)
        result = self._result_fields(s, route, symptom, risk, district)
        trace = self._d.tracer.build(
            turn_id=s.session.turn_count,
            session_id=s.session.session_id,
            tenant_id=s.ctx.tenant_id,
            role=s.ctx.role,
            route=route,
            status=s.status,
            red_line_hit=s.red_line_hit,
            tool_calls=s.tool_calls,
            data_source=result.source,
            fetched_at=result.fetched_at,
            latency_ms=int(self._elapsed(s) * 1000),
            result_code=self._result_code(s),
            receipt_refs=[s.case.case_id] if s.case else [],
        )
        self._d.tracer.write(trace, s.ctx.now)
        self._write_back(s)
        return TurnResult(
            status=s.status, result=result, citations=reply.citations, trace=trace, reply=reply.text
        )

    def _result_fields(self, s: TurnState, route: Route, symptom, risk, district) -> ResultFields:
        snap = s.reading.snapshot if s.reading else None
        return ResultFields(
            risk_level=risk,
            symptom_code=symptom,
            safety_interrupt=s.interrupt,
            next_action=self._next_action(s, route, symptom, risk),
            reason=s.reason,
            source=s.reading.source if s.reading else None,
            battery_12v_v=snap.battery_12v_v if snap else None,
            fetched_at=format_iso(snap.fetched_at) if snap else None,
            low_tire=s.low_tire,
            case_id=s.case.case_id if s.case else None,
            queue=s.case.queue if s.case else None,
            escalated=s.case.escalated if s.case else None,
            location_district=district,
            rule_version=self._d.rule_version,
        )

    def _next_action(self, s: TurnState, route: Route, symptom, risk) -> str | None:
        action = self._d.triage.next_action(
            safety_interrupt=s.interrupt,
            reason=s.reason,
            risk_level=risk,
            symptom_code=symptom,
            route=route,
        )
        if action is None and self._is_red_follow_up(s, route, risk):
            return ROADSIDE_OFFERED
        return action

    @staticmethod
    def _is_red_follow_up(s: TurnState, route: Route, risk) -> bool:
        """BR1.2、BR1.8：会话 RED 延续到本轮、本轮没有新判定也没有登记工单时，继续提供救援。"""
        return (
            risk == RiskLevel.RED
            and not s.interrupt
            and s.case is None
            and s.reason is None
            and route == Route.TRIAGE
            and not s.is_error
        )

    @staticmethod
    def _result_code(s: TurnState) -> ResultCode:
        for code in CODE_PRIORITY:
            if code in s.codes:
                return code
        return ResultCode.OK

    def _write_back(self, s: TurnState) -> None:
        """BR6.3：只写会话规定字段；不可访问时会话保持原样（只记回合数与过期时间）。"""
        expires = session_expiry(s.ctx.now)
        if s.keep_session:
            s.original.turn_count = s.session.turn_count
            s.original.expires_at = expires
            self._d.sessions.save(s.original)
            return
        session = s.session
        # BR1.8：会话中已有 RED 时，只有本轮新的红线中断才改写会话风险；
        # 新会话与切换车辆（clear_vehicle_facts）之外不清空。
        keeps_red = session.risk_level == RiskLevel.RED and not s.interrupt
        if s.symptom_judged and not keeps_red:
            session.symptom_code, session.risk_level = s.symptom_code, s.risk_level
        if s.district:
            session.location_district = s.district
        if s.intent:
            session.intent = s.intent
        if s.asked_slot and s.asked_slot not in session.asked_slots:
            session.asked_slots.append(s.asked_slot)
        if s.case and s.case.case_id not in session.open_case_refs:
            session.open_case_refs.append(s.case.case_id)
        session.expires_at = expires
        self._d.sessions.save(session)
