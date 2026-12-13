"""Checks that the adapter's tool table agrees with the engine's routes.

These tests import the engine package. The adapter itself never does; only its tests compare the two.
"""

import pytest

from investment_analysis_mcp.tool_selection import TOOL_RULES

routes = pytest.importorskip("investment_analysis_engine.api.routes")


def test_each_tool_needs_the_scope_of_its_route() -> None:
    route_scopes = {route.operation_id: route.scope.value for route in routes.ROUTES}
    for name, rule in TOOL_RULES.items():
        assert route_scopes[name] == rule.scope.value, name


def test_no_tool_needs_an_administrator_scope() -> None:
    assert {rule.scope.value for rule in TOOL_RULES.values()} <= {"read", "analyze", "edit"}
