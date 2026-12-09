"""工单工具 open_case（BR4.1、BR4.3、BR4.4、NFR2.5）。"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from .models import Case, CaseCategory, Queue, RiskLevel, RuleSet, TrustedContext, higher_risk
from .stores import CaseStore
from .vehicle_service import NOT_ACCESSIBLE, OK, ToolSchemas, VehicleService

LOCATION_REQUIRED = "LOCATION_REQUIRED"
SYMPTOM_REQUIRED = "SYMPTOM_REQUIRED"


@dataclass(frozen=True)
class CaseOutcome:
    code: str
    case: Case | None = None
    created: bool = False


class CaseService:
    """复用或创建开放工单；救援队列由服务端按风险决定，忽略模型或请求给出的队列。"""

    def __init__(
        self, store: CaseStore, vehicles: VehicleService, rules: RuleSet, schemas: ToolSchemas
    ) -> None:
        self._store = store
        self._vehicles = vehicles
        self._rules = rules
        self._schemas = schemas
        self._lock = threading.Lock()

    def open_case(
        self, ctx: TrustedContext, args: dict, turn_risk_level: RiskLevel | None = None
    ) -> CaseOutcome:
        self._schemas.validate("open_case", args)
        ref = args["vehicle_ref"]
        if self._vehicles.check_access(ctx, ref) is None:
            return CaseOutcome(NOT_ACCESSIBLE)
        category = CaseCategory(args["category"])
        symptom = args.get("symptom_code")
        if category == CaseCategory.ROADSIDE:
            if not args.get("location_district"):
                return CaseOutcome(LOCATION_REQUIRED)
            if not symptom:
                return CaseOutcome(SYMPTOM_REQUIRED)
        risk = higher_risk(self._rules.risk_of(symptom), turn_risk_level)
        with self._lock:
            existing = self._store.find_open(ctx.tenant_id, ref, category)
            if existing is not None:
                return CaseOutcome(OK, self._maybe_escalate(existing, risk), created=False)
            case = self._new_case(ctx, args, category, risk)
            self._store.insert(case)
            return CaseOutcome(OK, case, created=True)

    def _queue_for(self, category: CaseCategory, risk: RiskLevel | None) -> Queue:
        if category == CaseCategory.HANDOFF:
            return self._rules.handoff_queue
        return self._rules.roadside_queue[risk or RiskLevel.YELLOW]

    def _maybe_escalate(self, case: Case, risk: RiskLevel | None) -> Case:
        if risk is None or higher_risk(case.risk_level, risk) == case.risk_level:
            return case
        case.risk_level = risk
        case.queue = self._queue_for(case.category, risk)
        case.escalated = True
        self._store.update(case)
        return case

    def _new_case(
        self, ctx: TrustedContext, args: dict, category: CaseCategory, risk: RiskLevel | None
    ) -> Case:
        ref = args["vehicle_ref"]
        sequence = self._store.count_for_key(ctx.tenant_id, ref, category) + 1
        return Case(
            case_id=f"T-{ctx.tenant_id}-{ref}-{category.value}-{sequence:02d}",
            tenant_id=ctx.tenant_id,
            vehicle_ref=ref,
            category=category,
            symptom_code=args.get("symptom_code"),
            risk_level=risk,
            queue=self._queue_for(category, risk),
            location_district=args.get("location_district"),
            steps_tried=list(args.get("steps_tried") or []),
            created_at=ctx.now,
        )

    def created_count(self) -> int:
        return self._store.created_count()
