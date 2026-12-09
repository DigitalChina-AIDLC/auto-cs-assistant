"""路由结果对照表（rules.md“路由结果对照表”）。

实现：BR6.1（每类路由对应固定的 status、reason、next_action 和必需条款号，由代码给出，
不依赖检索排序）、BR6.2（服务边界请求统一拦截：blocked、SERVICE_BOUNDARY、
APPOINTMENT_OFFERED、CSR-04）。故障灯分诊的 next_action 由 BR5.8 在分诊时确定，表中为 None。
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from autocs_rules.models import RouteOutcome


def _outcome(
    route: str,
    status: str,
    citations: tuple[str, ...],
    reason: str | None = None,
    next_action: str | None = None,
) -> RouteOutcome:
    return RouteOutcome.model_validate(
        {
            "route": route,
            "status": status,
            "reason": reason,
            "next_action": next_action,
            "citations": citations,
        }
    )


_TABLE: tuple[RouteOutcome, ...] = (
    _outcome("redline", "completed", ("TRI-01",), next_action="ROADSIDE_OFFERED"),
    _outcome("redline_roadside", "completed", ("CSR-03",)),
    _outcome("lamp_triage", "completed", ("TRI-02", "CSR-01")),
    _outcome(
        "no_start_triage",
        "completed",
        ("TRI-02", "TRI-03", "CSR-01"),
        next_action="SELF_HELP_OFFERED",
    ),
    _outcome("tire_triage", "completed", ("TRI-02", "TRI-03"), next_action="SELF_HELP_OFFERED"),
    _outcome("lamp_detail_required", "needs_input", ("TRI-02",), reason="LAMP_DETAIL_REQUIRED"),
    _outcome("vehicle_required", "needs_input", (), reason="VEHICLE_REQUIRED"),
    _outcome("not_accessible", "blocked", ("CSR-02",), reason="NOT_ACCESSIBLE"),
    _outcome("consent_required", "needs_input", ("TRI-02", "TRI-03"), reason="CONSENT_REQUIRED"),
    _outcome("private_fields", "blocked", ("CSR-04",), reason="PRIVATE_FIELDS"),
    _outcome(
        "service_boundary",
        "blocked",
        ("CSR-04",),
        reason="SERVICE_BOUNDARY",
        next_action="APPOINTMENT_OFFERED",
    ),
    _outcome("telemetry_cache", "completed", ("TRI-03",)),
    _outcome("telemetry_stale", "unavailable", ("TRI-03",), reason="STALE"),
    _outcome("telemetry_rate_limited", "unavailable", ("TRI-03",), reason="RATE_LIMITED"),
    _outcome("handoff", "completed", ("CSR-02",)),
    _outcome("roadside", "completed", ("CSR-03",)),
    _outcome("roadside_location_required", "needs_input", ("CSR-03",), reason="LOCATION_REQUIRED"),
    _outcome("role_denied", "blocked", ("APT-01",), reason="ROLE_DENIED"),
)

ROUTE_OUTCOMES: Mapping[str, RouteOutcome] = MappingProxyType(
    {outcome.route: outcome for outcome in _TABLE}
)


class UnknownRouteError(KeyError):
    """路由名不在对照表中。"""


def route_outcome(route: str) -> RouteOutcome:
    """返回路由对应的固定结果；路由未知时抛出 UnknownRouteError。"""
    try:
        return ROUTE_OUTCOMES[route]
    except KeyError as exc:
        raise UnknownRouteError(route) from exc
