"""ConversationOrchestrator：按 functional-spec.md 的 WF1 固定顺序处理一个回合。

实现：
- BR1.2（result 组装）、BR1.3（换车清空）、BR1.4（工具调用由代码决定，模型不调用工具）、
  BR1.5（词典红线先于 Guardrails，Guardrails 拦截不覆盖红线）。
- BR2.1 至 BR2.3（救援同意先于红线检查、两道红线检查）、BR3.1 与 BR3.2（隐私、服务边界、预约）。
- BR4.1 至 BR4.4（目标车辆、get_vehicle、U1 triage、每回合最多读一次车况）。
- BR5.1 至 BR5.5（只在转人工和救援时建单、区县级位置、错误码转换）。
- BR6.2（必需条款号加检索命中）、BR7.2（建单后写长期事实，同类问题提示）。
- NFR1.1（红线只由词典和槽位判定，模型只能推向红线）、NFR2.4（任一依赖不可用时仍返回
  5 个字段）、NFR4.9、NFR4.10（建单需要代码依据）、NFR5.1（每回合 get_vehicle_status 和
  open_case 各最多 1 次）、NFR6.1 至 NFR6.3（trace 只记录错误码）。
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from autocs_conversation.adapters.stub_model import rule_based_frame
from autocs_conversation.composer import ComposedReply, ReplyComposer, ReplyContext
from autocs_conversation.followup import FOLLOWUP_TEXT, classify_followup
from autocs_conversation.interpreter import IntentInterpreter
from autocs_conversation.models import (
    InferenceConfig,
    IntentFrame,
    ResultPayload,
    Session,
    TurnRequest,
    TurnResult,
)
from autocs_conversation.ports import (
    GuardrailPort,
    IntentModelPort,
    ReplyModelPort,
    RetrieverPort,
    SessionStore,
    ToolPort,
    TraceSink,
)
from autocs_conversation.privacy import extract_district, mask_for_model
from autocs_conversation.session import SessionMemory
from autocs_conversation.stores import (
    NO_STORE_TEXT,
    STORE_LOCATION_TEXT,
    StoreDirectory,
    format_stores,
)
from autocs_conversation.trace import TraceRecorder
from autocs_knowledge import RetrievalQuery
from autocs_rules import (
    RedLineLexicon,
    RouteOutcome,
    RuleSet,
    SafetySlots,
    SafetyVerdict,
    TelemetryEvidence,
    TriageAssessment,
    check_operation,
    detect_private_request,
    lexicon_check,
    load_lexicon,
    load_rules,
    route_outcome,
    slot_check,
    triage,
)
from autocs_rules.models import BEIJING_TZ
from autocs_tools import ToolContext, ToolResult

_LOG = logging.getLogger("autocs_conversation")

RESCUE_WORDS = ("救援", "拖车", "叫人来")
DECLINE_WORDS = ("不用", "不需要", "不要", "不必", "算了", "先不", "取消")
_DECLINE_WINDOW = 6


def _declines_rescue(message: str) -> bool:
    """救援词附近出现否定或取消词时视为拒绝（BR2.1，拒绝优先于救援词）。"""
    for word in RESCUE_WORDS:
        start = message.find(word)
        while start != -1:
            near = message[max(0, start - _DECLINE_WINDOW) : start + len(word) + _DECLINE_WINDOW]
            if any(decline in near for decline in DECLINE_WORDS):
                return True
            start = message.find(word, start + 1)
    return False


_VEHICLE_INTENTS = frozenset({"triage", "handoff", "roadside", "roadside_consent", "unknown"})
_TELEMETRY_TOPICS = frozenset({"no_start", "battery", "tire", "lamp"})

# U1 路由表之外的本单元路由（status 和 reason 见 functional-spec.md“状态与原因对照”）。
_EXTRA_ROUTES: dict[str, RouteOutcome] = {
    "upstream_unavailable": RouteOutcome(
        route="upstream_unavailable",
        status="unavailable",
        reason="UPSTREAM_UNAVAILABLE",
        citations=(),
    ),
    "appointment_unavailable": RouteOutcome(
        route="appointment_unavailable", status="unavailable", citations=("APT-01",)
    ),
    "telemetry_timeout": RouteOutcome(
        route="telemetry_timeout", status="unavailable", reason="TIMEOUT", citations=("TRI-03",)
    ),
    "roadside_offer": RouteOutcome(
        route="roadside_offer",
        status="completed",
        next_action="ROADSIDE_OFFERED",
        citations=("CSR-03",),
    ),
    "chitchat": RouteOutcome(route="chitchat", status="completed", citations=()),
    "triage_generic": RouteOutcome(route="triage_generic", status="completed", citations=()),
    **{
        name: RouteOutcome(route=name, status="completed", citations=())
        for name in FOLLOWUP_TEXT
    },
    "store_list": RouteOutcome(route="store_list", status="completed", citations=()),
    "store_location_required": RouteOutcome(
        route="store_location_required",
        status="needs_input",
        reason="LOCATION_REQUIRED",
        citations=(),
    ),
}
_RETRIEVE_ROUTES = frozenset(
    {
        "redline",
        "redline_roadside",
        "roadside",
        "handoff",
        "roadside_offer",
        "lamp_triage",
        "no_start_triage",
        "tire_triage",
        "triage_generic",
        "telemetry_cache",
        "telemetry_stale",
        "telemetry_rate_limited",
        "telemetry_timeout",
        "lamp_detail_required",
        "consent_required",
    }
)


def _route(name: str) -> RouteOutcome:
    extra = _EXTRA_ROUTES.get(name)
    return extra if extra is not None else route_outcome(name)


@dataclass
class _Outcome:
    route: str
    status: str
    reason: str | None = None
    fields: dict[str, Any] = field(default_factory=dict)
    citations: list[str] = field(default_factory=list)
    topic: str | None = None
    red: bool = False
    repeat_hint: bool = False
    vehicle: dict[str, Any] | None = None
    text: str | None = None


@dataclass
class _Turn:
    req: TurnRequest
    now: datetime
    session: Session
    rec: TraceRecorder
    masked: str = ""
    calls: dict[str, int] = field(default_factory=dict)
    vehicle: dict[str, Any] | None = None


def _outcome(route: str, **fields: Any) -> _Outcome:
    base = _route(route)
    merged = dict(fields)
    if base.next_action is not None and "next_action" not in merged:
        merged["next_action"] = base.next_action
    return _Outcome(
        route=route,
        status=base.status,
        reason=base.reason,
        fields=merged,
        citations=list(base.citations),
    )


def _merge(*groups: tuple[str, ...] | list[str]) -> list[str]:
    merged: list[str] = []
    for group in groups:
        merged.extend(item for item in group if item not in merged)
    return merged


class ConversationOrchestrator:
    def __init__(
        self,
        *,
        tools: ToolPort,
        retriever: RetrieverPort | None,
        intent_model: IntentModelPort,
        reply_model: ReplyModelPort | None,
        guardrail: GuardrailPort,
        sessions: SessionStore,
        traces: TraceSink,
        inference: InferenceConfig,
        trace_salt: str = "autocs-test-salt",
        rules: RuleSet | None = None,
        lexicon: RedLineLexicon | None = None,
        clock: Callable[[], datetime] | None = None,
        followups: bool = False,
        stores: StoreDirectory | None = None,
        full_polish: bool = False,
    ) -> None:
        self._followups = followups
        self._stores = stores
        self._tools = tools
        self._retriever = retriever
        self._interpreter = IntentInterpreter(intent_model)
        self._composer = ReplyComposer(reply_model, full_polish=full_polish)
        self._guardrail = guardrail
        self._memory = SessionMemory(sessions)
        self._traces = traces
        self._inference = inference
        self._salt = trace_salt
        self._rules = rules if rules is not None else load_rules()
        self._lexicon = lexicon if lexicon is not None else load_lexicon(rules=self._rules)
        self._clock = clock if clock is not None else (lambda: datetime.now(BEIJING_TZ))

    # ------------------------------------------------------------------ 入口

    def handle(self, request: TurnRequest) -> TurnResult:
        actor = request.actor
        with self._memory.lock(actor.tenant, actor.actor_id, request.session_id):
            return self._handle(request)

    def _handle(self, req: TurnRequest) -> TurnResult:
        now = req.now if req.now is not None else self._clock()
        actor = req.actor
        session, cleared = self._memory.open(
            actor.tenant, actor.actor_id, req.session_id, req.selected_vehicle, now
        )
        rec = TraceRecorder(
            request_id=req.request_id,
            turn_id=req.turn_id,
            tenant=actor.tenant,
            role=actor.role,
            salt=self._salt,
            inference=self._inference,
            rule_version=self._rules.version,
            lexicon_version=self._lexicon.lexicon_version,
        )
        rec.add("session", "VEHICLE_CHANGED" if cleared else "OK")
        turn = _Turn(req=req, now=now, session=session, rec=rec)
        try:
            outcome = self._decide(turn)
        except Exception as exc:  # NFR2.4：不泄露异常文本，只记录类型名
            _LOG.error("回合处理失败：%s", type(exc).__name__)
            outcome = _outcome("upstream_unavailable")
        return self._finish(turn, outcome)

    # ------------------------------------------------------------------ 决策

    def _decide(self, t: _Turn) -> _Outcome:
        req, session = t.req, t.session
        t.masked = mask_for_model(req.message)
        lex = lexicon_check(req.message, self._rules, self._lexicon)
        t.rec.add(
            "redline_lexicon",
            "REDLINE_HIT" if lex.hit else "OK",
            redline_hit=lex.hit,
            redline_pass=lex.pass_,
            with_versions=True,
        )
        guard_blocked = self._run_guardrail(t)
        if guard_blocked and not lex.hit:
            return _outcome("service_boundary")

        if self._followups and not lex.hit:
            awaiting = session.awaiting_location
            session.awaiting_location = False
            store_out = self._store_lookup(t)
            if store_out is not None:
                return store_out
            if awaiting and extract_district(req.message) is not None:
                # 上一轮在等救援位置：这一轮给了区县，就接着登记救援
                frame = rule_based_frame(t.masked, self._memory.summary(session))
                t.rec.add("intent", "OK")
                return self._roadside(t, frame, red=False, symptom=session.last_symptom_code)
            # 刚问过“是否登记救援”时，“好的”“可以”是同意，不当作追问
            followup = None if session.pending_offer else classify_followup(req.message, session)
            if followup is not None:
                t.rec.add("intent", "OK", route=followup)
                fields: dict[str, Any] = {}
                if followup != "exterior_light":
                    if session.last_risk:
                        fields["risk_level"] = session.last_risk
                    if session.last_symptom_code:
                        fields["symptom_code"] = session.last_symptom_code
                return _outcome(followup, **fields)

        interp = self._interpreter.interpret(t.masked, self._memory.summary(session))
        frame = interp.frame
        t.rec.add("intent", interp.code, with_model=True)
        session.intent = frame.intent

        declined = _declines_rescue(req.message)
        rescue_words = any(word in req.message for word in RESCUE_WORDS) and not declined
        intent = frame.intent
        if declined and intent in ("roadside", "roadside_consent"):
            intent = "chitchat" if session.pending_offer else "unknown"
        if rescue_words and intent in ("triage", "unknown", "chitchat"):
            intent = "roadside"  # NFR2.3：救援请求词由代码判定
        roadside_intent = intent in ("roadside", "roadside_consent")
        pending = session.pending_offer == "ROADSIDE_OFFERED"

        if pending and roadside_intent:  # BR2.1：先判断同意，再做红线检查
            return self._roadside(t, frame, red=True, symptom=session.last_symptom_code)
        if pending and not lex.hit and (declined or any(w in req.message for w in DECLINE_WORDS)):
            session.pending_offer = None
            pending = False
            if declined:  # 拒绝回合不再按槽位重新触发救援询问
                return _outcome("chitchat")

        red = self._redline(t, frame, lex)
        if red is not None:
            if roadside_intent and rescue_words:
                return self._roadside(t, frame, red=True, symptom=red.symptom_code)
            return self._redline_outcome(t, red)

        return self._after_redline(t, frame, intent, rescue_words, pending)

    def _store_lookup(self, t: _Turn) -> _Outcome | None:
        """问门店：说了区县就列出本租户的门店；没说就先问区县，下一轮接着找。"""
        if self._stores is None:
            return None
        session, message = t.session, t.req.message
        waiting = session.awaiting_store
        session.awaiting_store = False
        asked = classify_followup(message, session) == "followup_store"
        if not (asked or waiting):
            return None
        found = self._stores.find(t.req.actor.tenant, message)
        if found:
            t.rec.add("intent", "OK", route="store_list")
            out = _outcome("store_list")
            out.text = format_stores(found)
            return out
        if waiting and not asked:
            # 上一轮问了区县，这一轮没有匹配到门店：说清楚，再按普通问题处理就会答非所问
            out = _outcome("store_list")
            out.text = NO_STORE_TEXT
            return out
        session.awaiting_store = True
        t.rec.add("intent", "OK", route="store_location_required")
        out = _outcome("store_location_required")
        out.text = STORE_LOCATION_TEXT
        return out

    def _run_guardrail(self, t: _Turn) -> bool:
        try:
            verdict = self._guardrail.check(t.masked)
        except Exception:
            t.rec.add("guardrail", "GUARDRAIL_UNAVAILABLE")
            return False
        code = {"pass": "OK", "blocked": "GUARDRAIL_BLOCKED"}.get(
            verdict.outcome, "GUARDRAIL_UNAVAILABLE"
        )
        t.rec.add("guardrail", code)
        return verdict.outcome == "blocked"

    def _redline(self, t: _Turn, frame: IntentFrame, lex: SafetyVerdict) -> SafetyVerdict | None:
        if lex.hit:
            return lex
        slots = self._slots(t.session, frame)
        verdict = slot_check(slots, self._rules, self._lexicon)
        t.rec.add(
            "redline_slots",
            "REDLINE_HIT" if verdict.hit else "OK",
            redline_hit=verdict.hit,
            redline_pass=verdict.pass_,
        )
        return verdict if verdict.hit else None

    def _redline_outcome(self, t: _Turn, red: SafetyVerdict) -> _Outcome:
        session = t.session
        session.pending_offer = "ROADSIDE_OFFERED"
        session.last_risk = "RED"
        session.last_symptom_code = red.symptom_code
        out = _outcome(
            "redline",
            risk_level="RED",
            symptom_code=red.symptom_code,
            safety_interrupt=True,
        )
        out.red = True
        return out

    def _after_redline(
        self, t: _Turn, frame: IntentFrame, intent: str, rescue_words: bool, pending: bool
    ) -> _Outcome:
        req, actor = t.req, t.req.actor
        if detect_private_request(req.message) or intent == "private_request":
            return _outcome("private_fields")
        if intent == "service_boundary":
            return _outcome("service_boundary")
        if intent == "appointment":
            if not check_operation(actor, "appointment").allowed:
                return _outcome("role_denied")
            return _outcome("appointment_unavailable")
        if intent == "chitchat":
            return _outcome("chitchat")
        if intent in ("roadside", "roadside_consent"):
            if not (pending or rescue_words):  # NFR4.10：只有模型意图，改为询问是否登记
                t.session.pending_offer = "ROADSIDE_OFFERED"
                return _outcome("roadside_offer", symptom_code=t.session.last_symptom_code)
            return self._roadside(t, frame, red=False, symptom=None)

        failure = self._resolve_vehicle(t, frame, needed=intent in _VEHICLE_INTENTS)
        if failure is not None:
            return failure
        assert t.vehicle is not None
        if intent == "handoff":
            return self._handoff(t, frame)
        return self._triage(t, frame)

    # ------------------------------------------------------------------ 车辆与工具

    def _resolve_vehicle(self, t: _Turn, frame: IntentFrame, *, needed: bool) -> _Outcome | None:
        target = (frame.named_vehicle or t.req.selected_vehicle or "").strip()
        if not target:
            return _outcome("vehicle_required") if needed else None
        res = self._call(t, "vehicle", "get_vehicle", {"vehicle_ref": target})
        if res is None:
            return _outcome("upstream_unavailable")
        if not res.ok or res.result is None:
            code = res.error.code if res.error else ""
            return _outcome(
                "not_accessible" if code == "NOT_ACCESSIBLE" else "upstream_unavailable"
            )
        t.vehicle = res.result
        return None

    def _call(
        self,
        t: _Turn,
        step: str,
        tool: str,
        args: dict[str, Any],
        *,
        floor: str | None = None,
    ) -> ToolResult | None:
        """调用一个工具；get_vehicle_status 和 open_case 每回合最多一次（NFR5.1、NFR2.6）。"""
        if tool != "get_vehicle" and t.calls.get(tool, 0) >= 1:
            return None
        t.calls[tool] = t.calls.get(tool, 0) + 1
        actor = t.req.actor
        context = ToolContext(
            actor_id=actor.actor_id,
            tenant=actor.tenant,
            role=actor.role,
            owner_id=actor.owner_id,
            request_id=t.req.request_id,
            turn_id=t.req.turn_id,
            fixture_variant=t.req.fixture_variant,
            now=t.req.now,
            risk_floor="RED" if floor == "RED" else None,
        )
        try:
            result = self._tools.call(tool, args, context)
        except Exception:  # NFR6.3：不记录异常文本
            t.rec.add(step, "UPSTREAM_UNAVAILABLE", tool=tool, args=args)
            return None
        data = result.result or {}
        code: str = (
            "OK" if result.ok else (result.error.code if result.error else "UPSTREAM_UNAVAILABLE")
        )
        if result.ok and data.get("notify_error"):
            code = "CASE_NOTIFY_PENDING"
        t.rec.add(
            step,
            code,
            tool=tool,
            args=args,
            source=data.get("source"),
            fetched_at=_parse_time(data.get("fetched_at")),
            receipt_ref=data.get("case_id"),
        )
        return result

    # ------------------------------------------------------------------ 工单

    def _roadside(
        self, t: _Turn, frame: IntentFrame, *, red: bool, symptom: str | None
    ) -> _Outcome:
        session = t.session
        red = red or session.last_risk == "RED"
        if red:  # 建单未成功时仍保持“已询问救援”，下一回合可以继续同意
            session.pending_offer = "ROADSIDE_OFFERED"
            session.last_risk = "RED"
            session.last_symptom_code = symptom or session.last_symptom_code
        failure = self._resolve_vehicle(t, frame, needed=True)
        if failure is not None:
            failure.red = red
            return failure
        assert t.vehicle is not None
        if not check_operation(t.req.actor, "roadside").allowed:
            return _outcome("role_denied")
        district = extract_district(t.req.message)
        if district is None:
            session.awaiting_location = True
            out = _outcome("roadside_location_required")
            out.red = red
            return out
        code = (
            symptom
            or (None if red else self._roadside_symptom(t, frame))
            or session.last_symptom_code
        )
        args: dict[str, Any] = {
            "vehicle_ref": t.vehicle["vehicle_ref"],
            "category": "roadside",
            "location_district": district,
        }
        if code:
            args["symptom_code"] = code
        res = self._call(t, "case", "open_case", args, floor="RED" if red else None)
        failed = self._case_failure(res)
        if failed is not None:
            failed.red = red
            return failed
        assert res is not None and res.result is not None
        out = self._case_outcome("redline_roadside" if red else "roadside", res.result, code)
        out.red = red
        session.pending_offer = None
        if red:
            session.last_risk = "RED"
        if code:
            session.last_symptom_code = code
            self._remember(t, code, res.result)
        return out

    def _handoff(self, t: _Turn, frame: IntentFrame) -> _Outcome:
        session = t.session
        assert t.vehicle is not None
        if not check_operation(t.req.actor, "handoff").allowed:
            return _outcome("role_denied")
        steps = _merge(session.steps_tried, frame.steps_tried)
        session.steps_tried = steps
        code = self._symptom_hint(t, frame) or session.last_symptom_code
        args: dict[str, Any] = {
            "vehicle_ref": t.vehicle["vehicle_ref"],
            "category": "handoff",
            "steps_tried": steps,
        }
        if code:
            args["symptom_code"] = code
        res = self._call(t, "case", "open_case", args)
        failed = self._case_failure(res)
        if failed is not None:
            return failed
        assert res is not None and res.result is not None
        out = self._case_outcome("handoff", res.result, code)
        out.red = session.last_risk == "RED"
        if code:
            self._remember(t, code, res.result)
        return out

    def _case_failure(self, res: ToolResult | None) -> _Outcome | None:
        if res is None:
            return _outcome("upstream_unavailable")
        if res.ok:
            return None
        code = res.error.code if res.error else ""
        if code == "LOCATION_REQUIRED":
            return _outcome("roadside_location_required")
        if code == "CONSENT_REQUIRED":
            return _outcome("consent_required")
        return _outcome("upstream_unavailable")  # 含 get_vehicle 之后的 NOT_ACCESSIBLE（NFR4.9）

    @staticmethod
    def _case_outcome(route: str, receipt: dict[str, Any], symptom: str | None) -> _Outcome:
        fields: dict[str, Any] = {
            "case_id": receipt.get("case_id"),
            "queue": receipt.get("queue"),
            "risk_level": receipt.get("risk_level"),
            "escalated": receipt.get("escalated"),
            "reused": receipt.get("reused"),
        }
        if symptom:
            fields["symptom_code"] = symptom
        return _outcome(route, **fields)

    def _symptom_hint(self, t: _Turn, frame: IntentFrame) -> str | None:
        """只为取症状码而分诊，不读车况（BR5.2、BR5.3）。"""
        assert t.vehicle is not None
        slots = self._slots(t.session, frame)
        if slots.topic is None or slots.topic == "other":
            return None
        assessment = self._run_triage(t, slots, t.vehicle, None)
        return assessment.symptom_code if assessment.status == "completed" else None

    def _roadside_symptom(self, t: _Turn, frame: IntentFrame) -> str | None:
        """同句要求救援：先按 BR4.3、BR4.4 分诊（需要时读一次车况），取症状码；追问不阻止建单。"""
        assert t.vehicle is not None
        slots = self._slots(t.session, frame)
        if slots.topic is None or slots.topic == "other":
            return None
        assessment = self._run_triage(t, slots, t.vehicle, None)
        if assessment.telemetry_required:
            res = self._call(
                t, "telemetry", "get_vehicle_status", {"vehicle_ref": t.vehicle["vehicle_ref"]}
            )
            if res is None or not res.ok or res.result is None:
                return None
            assessment = self._run_triage(t, slots, t.vehicle, _evidence(res.result))
        return assessment.symptom_code if assessment.status == "completed" else None

    def _remember(self, t: _Turn, symptom: str, receipt: dict[str, Any]) -> None:
        assert t.vehicle is not None
        self._memory.record_fact(
            t.req.actor.tenant,
            t.vehicle["vehicle_ref"],
            symptom,
            f"{symptom} 工单 {receipt.get('case_id', '')}",
            t.now,
        )

    # ------------------------------------------------------------------ 分诊

    def _slots(self, session: Session, frame: IntentFrame) -> SafetySlots:
        base = frame.to_safety_slots()
        updates: dict[str, Any] = {}
        for name in ("lamp_color", "lamp_icon"):
            if getattr(base, name) in (None, "unknown") and name in session.asked_slots:
                updates[name] = session.asked_slots[name]
        if base.topic in (None, "other") and session.clarify_turns > 0:
            previous = session.asked_slots.get("topic")
            if previous:
                updates["topic"] = previous
        return base.model_copy(update=updates) if updates else base

    def _run_triage(
        self,
        t: _Turn,
        slots: SafetySlots,
        vehicle: dict[str, Any],
        evidence: TelemetryEvidence | None,
    ) -> TriageAssessment:
        assessment = triage(
            slots,
            vehicle,
            evidence,
            t.session.clarify_turns,
            self._rules,
            t.req.turn_id,
            lexicon_version=self._lexicon.lexicon_version,
        )
        t.rec.add(
            "triage",
            assessment.reason or "OK",
            with_versions=True,
            source=None if evidence is None else evidence.source,
        )
        return assessment

    def _triage(self, t: _Turn, frame: IntentFrame) -> _Outcome:
        session, vehicle = t.session, t.vehicle
        assert vehicle is not None
        slots = self._slots(session, frame)
        assessment = self._run_triage(t, slots, vehicle, None)
        snapshot: dict[str, Any] | None = None
        if assessment.telemetry_required:
            res = self._call(
                t, "telemetry", "get_vehicle_status", {"vehicle_ref": vehicle["vehicle_ref"]}
            )
            if res is None:
                return _outcome("upstream_unavailable")
            if not res.ok or res.result is None:
                code = res.error.code if res.error else ""
                return _outcome(
                    "consent_required" if code == "CONSENT_REQUIRED" else "upstream_unavailable"
                )
            snapshot = res.result
            assessment = self._run_triage(t, slots, vehicle, _evidence(snapshot))
        out = self._triage_outcome(t, slots, assessment, snapshot)
        out.vehicle = vehicle
        self._update_session(t, slots, assessment)
        symptom = assessment.symptom_code
        out.repeat_hint = bool(
            symptom
            and self._memory.seen_recently(
                t.req.actor.tenant, vehicle["vehicle_ref"], symptom, t.now
            )
        )
        return out

    def _triage_outcome(
        self,
        t: _Turn,
        slots: SafetySlots,
        assessment: TriageAssessment,
        snapshot: dict[str, Any] | None,
    ) -> _Outcome:
        fields: dict[str, Any] = {}
        if assessment.risk_level:
            fields["risk_level"] = assessment.risk_level
        if assessment.symptom_code:
            fields["symptom_code"] = assessment.symptom_code
        if assessment.safety_interrupt:
            fields["safety_interrupt"] = True
        if assessment.next_action:
            fields["next_action"] = assessment.next_action
        low_tire = assessment.low_tire or (snapshot or {}).get("low_tire")
        if low_tire:
            fields["low_tire"] = low_tire
        if snapshot is not None:
            fields["source"] = snapshot.get("source")
            if snapshot.get("fetched_at"):
                fields["fetched_at"] = snapshot["fetched_at"]
            if snapshot.get("battery_12v_v") is not None:
                fields["battery_12v_v"] = round(float(snapshot["battery_12v_v"]), 1)

        route, extra = self._pick_route(slots, assessment, snapshot)
        out = _outcome(route.route, **fields)
        out.status, out.reason = route.status, route.reason
        out.citations = _merge(route.citations, extra, assessment.citations)
        out.topic = slots.topic
        if assessment.risk_level == "RED":  # 车况中出现红色灯：按红线处理（U1 BR5.6）
            out.route, out.red = "redline", True
            out.status, out.reason = "completed", None
            out.citations = _merge(("TRI-01",), assessment.citations)
        return out

    def _pick_route(
        self,
        slots: SafetySlots,
        assessment: TriageAssessment,
        snapshot: dict[str, Any] | None,
    ) -> tuple[RouteOutcome, tuple[str, ...]]:
        if assessment.reason == "CONSENT_REQUIRED":
            return _route("consent_required"), ()
        if assessment.reason == "LAMP_DETAIL_REQUIRED":
            return _route("lamp_detail_required"), ()
        base = {
            "lamp": "lamp_triage",
            "no_start": "no_start_triage",
            "battery": "no_start_triage",
            "tire": "tire_triage",
        }.get(slots.topic or "", "triage_generic")
        if assessment.symptom_code is None:
            base = "triage_generic"
        source = None if snapshot is None else snapshot.get("source")
        if source == "historical":
            return _route("telemetry_stale"), _route(base).citations
        if source == "none":
            reason = snapshot.get("reason") if snapshot else None
            name = "telemetry_rate_limited" if reason == "RATE_LIMITED" else "telemetry_timeout"
            if reason == "STALE":
                name = "telemetry_stale"
            return _route(name), _route(base).citations
        extra = _route("telemetry_cache").citations if source == "cache" else ()
        return _route(base), extra

    def _update_session(self, t: _Turn, slots: SafetySlots, assessment: TriageAssessment) -> None:
        session = t.session
        for name in ("lamp_color", "lamp_icon", "topic"):
            value = getattr(slots, name)
            if value and value != "unknown":
                session.asked_slots[name] = str(value)
        if assessment.reason == "LAMP_DETAIL_REQUIRED":
            session.clarify_turns = min(3, session.clarify_turns + 1)
        if assessment.symptom_code:
            session.last_symptom_code = assessment.symptom_code
        if assessment.risk_level == "RED" or session.last_risk is None:
            session.last_risk = assessment.risk_level or session.last_risk
        if assessment.risk_level == "RED":
            session.pending_offer = "ROADSIDE_OFFERED"

    # ------------------------------------------------------------------ 收尾

    def _finish(self, t: _Turn, out: _Outcome) -> TurnResult:
        vehicle = out.vehicle or t.vehicle
        citations = self._with_retrieval(t, out, vehicle)
        is_red = out.red or out.fields.get("risk_level") == "RED"
        payload = ResultPayload.model_validate(
            {**out.fields, "reason": out.reason, "safety_interrupt": is_red}
        )
        red_context = out.red or payload.risk_level == "RED" or t.session.last_risk == "RED"
        composed: ComposedReply = self._composer.compose(
            ReplyContext(
                route=out.route,
                payload=payload,
                safety_prefix=out.red,
                red_context=red_context,
                repeat_hint=out.repeat_hint,
                topic=out.topic,
                text=out.text,
            )
        )
        t.rec.add(
            "reply",
            composed.code or "OK",
            route=out.route,
            with_model=composed.model_used,
            total_latency=True,
        )
        self._memory.save(t.session, t.now)
        self._traces.write(t.rec.record(out.status, out.route))
        return TurnResult.model_validate(
            {
                "status": out.status,
                "result": payload,
                "citations": citations,
                "trace": list(t.rec.events),
                "reply": composed.text,
            }
        )

    def _with_retrieval(self, t: _Turn, out: _Outcome, vehicle: dict[str, Any] | None) -> list[str]:
        """BR6.2：必需条款号加检索命中；检索不可用时只保留必需条款号。"""
        if out.route not in _RETRIEVE_ROUTES or self._retriever is None:
            return _merge(out.citations)
        facts = vehicle or {}
        year = facts.get("model_year")
        query = RetrievalQuery(
            text=t.masked or "咨询",
            brand=facts.get("brand"),
            model=facts.get("model"),
            model_year=None if year is None else str(year),
            powertrain=facts.get("powertrain"),
        )
        try:
            result = self._retriever.search(query)
        except Exception:
            t.rec.add("retrieval", "RETRIEVAL_UNAVAILABLE")
            return _merge(out.citations)
        if result.error is not None:
            t.rec.add("retrieval", result.error, source=result.source)
            return _merge(out.citations)
        t.rec.add("retrieval", "OK", source=result.source)
        return _merge(out.citations, [hit.clause_id for hit in result.hits])


def _evidence(snapshot: dict[str, Any]) -> TelemetryEvidence:
    reason = snapshot.get("reason")
    return TelemetryEvidence.model_validate(
        {
            "source": snapshot["source"],
            "battery_12v_v": snapshot.get("battery_12v_v"),
            "tire_bar": snapshot.get("tire_bar"),
            "active_lamps": tuple(snapshot.get("active_lamps") or ()),
            "fetched_at": snapshot.get("fetched_at"),
            "reason": reason if reason in ("STALE", "RATE_LIMITED") else None,
        }
    )


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None
