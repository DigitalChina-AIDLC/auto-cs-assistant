"""BR6.1、BR6.2 路由结果对照表。"""

import pytest

from autocs_rules.routes import ROUTE_OUTCOMES, UnknownRouteError, route_outcome


def test_table_covers_eighteen_routes() -> None:
    assert len(ROUTE_OUTCOMES) == 18
    assert route_outcome("redline").citations == ("TRI-01",)
    assert route_outcome("role_denied").reason == "ROLE_DENIED"


def test_service_boundary_outcome() -> None:
    outcome = route_outcome("service_boundary")
    assert (outcome.status, outcome.reason, outcome.next_action, outcome.citations) == (
        "blocked",
        "SERVICE_BOUNDARY",
        "APPOINTMENT_OFFERED",
        ("CSR-04",),
    )


def test_unknown_route_raises() -> None:
    with pytest.raises(UnknownRouteError):
        route_outcome("no_such_route")
