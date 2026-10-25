"""BDD step definitions for tests/features/mcp/agent_app_show_tools.feature."""

from __future__ import annotations

from typing import Any

import pytest
from agent_app import native, runner
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../../features/mcp/agent_app_show_tools.feature")


@pytest.fixture
def world() -> dict[str, Any]:
    return {}


@when(parsers.parse('the page reads the tool name "{name}"'))  # noqa: V103
def read_name(world: dict[str, Any], name: str) -> None:
    world["tool"] = runner.ster_tool(name)


@then(parsers.parse('it is the ster tool "{expected}"'))  # noqa: V103
def is_tool(world: dict[str, Any], expected: str) -> None:
    assert world["tool"] == expected


@given(parsers.parse('ster lists the tools "{first}", "{second}" and "{third}"'))  # noqa: V103
def listed(world: dict[str, Any], first: str, second: str, third: str) -> None:
    world["listed"] = [{"name": name} for name in (first, second, third)]


@when("the page prepares the tools of a model")  # noqa: V103
def prepare(world: dict[str, Any]) -> None:
    world["offered"] = [t["function"]["name"] for t in native.tool_definitions(world["listed"])]


@then(parsers.parse('the model is offered "{only}" only'))  # noqa: V103
def offered(world: dict[str, Any], only: str) -> None:
    assert world["offered"] == [only]
