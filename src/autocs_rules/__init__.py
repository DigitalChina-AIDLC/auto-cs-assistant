"""autocs_rules：U1 确定性规则库，供 U2 和 U4 嵌入使用。

包含规则加载（BR1）、身份权限（BR2）、隐私脱敏（BR3）、两道红线检查（BR4）、
分诊（BR5）和路由结果对照（BR6）。本库不调用模型、不访问网络、不做持久化。
"""

from autocs_rules.access import (
    UnknownActorError,
    build_actor_context,
    check_operation,
    check_vehicle_access,
)
from autocs_rules.loader import RulesLoadError, load_lexicon, load_rules
from autocs_rules.models import (
    AccessDecision,
    ActorContext,
    LampEntry,
    LexiconEntry,
    RedLineLexicon,
    RouteOutcome,
    RuleSet,
    SafetySlots,
    SafetyVerdict,
    TelemetryEvidence,
    TriageAssessment,
)
from autocs_rules.privacy import (
    detect_private_request,
    mask_location,
    mask_phone,
    mask_text,
    mask_vin,
)
from autocs_rules.routes import ROUTE_OUTCOMES, UnknownRouteError, route_outcome
from autocs_rules.safety import FORBIDDEN_RED_PHRASES, lexicon_check, normalize, slot_check
from autocs_rules.triage import telemetry_required, triage

__all__ = [
    "FORBIDDEN_RED_PHRASES",
    "ROUTE_OUTCOMES",
    "AccessDecision",
    "ActorContext",
    "LampEntry",
    "LexiconEntry",
    "RedLineLexicon",
    "RouteOutcome",
    "RuleSet",
    "RulesLoadError",
    "SafetySlots",
    "SafetyVerdict",
    "TelemetryEvidence",
    "TriageAssessment",
    "UnknownActorError",
    "UnknownRouteError",
    "build_actor_context",
    "check_operation",
    "check_vehicle_access",
    "detect_private_request",
    "lexicon_check",
    "load_lexicon",
    "load_rules",
    "mask_location",
    "mask_phone",
    "mask_text",
    "mask_vin",
    "normalize",
    "route_outcome",
    "slot_check",
    "telemetry_required",
    "triage",
]
